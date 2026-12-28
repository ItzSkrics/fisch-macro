"""The only file that talks to Windows: screenshots, mouse, keyboard and finding the Roblox window.

It never opens the Roblox process. It asks Windows for a window's title and position, copies pixels
from the screen, and sends the same input events a mouse and keyboard would.
"""
import ctypes
import sys
import threading
import time
from ctypes import wintypes as w

import numpy as np

from .fishing import MacroError
from .keys import VK

if sys.platform == "win32":
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = w.HWND
    for name in ("IsIconic", "SetForegroundWindow", "IsWindow"):
        getattr(user32, name).argtypes = [w.HWND]
    user32.GetClientRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    user32.ClientToScreen.argtypes = [w.HWND, ctypes.POINTER(w.POINT)]
    user32.GetWindowTextW.argtypes = user32.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    user32.IsWindowVisible.argtypes = [w.HWND]
    user32.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
    user32.FindWindowW.argtypes, user32.FindWindowW.restype = [w.LPCWSTR, w.LPCWSTR], w.HWND
    user32.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
    user32.SetWindowPos.argtypes = [w.HWND, w.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    ENUM = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    user32.EnumWindows.argtypes = [ENUM, w.LPARAM]


class _Mouse(ctypes.Structure):
    _fields_ = [("dx", w.LONG), ("dy", w.LONG), ("data", w.DWORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", ctypes.c_size_t)]


class _Key(ctypes.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]


class _Union(ctypes.Union):
    _fields_ = [("mi", _Mouse), ("ki", _Key)]


class _Input(ctypes.Structure):
    _fields_ = [("type", w.DWORD), ("u", _Union)]


def exact_clock():
    """Windows normally wakes a program only every 15 ms. Half a perfect cast's window is shorter than that."""
    try:
        ctypes.WinDLL("winmm").timeBeginPeriod(1)
    except (OSError, AttributeError):
        pass


def set_dpi_aware():
    """Must run before any window opens, or coordinates are wrong on scaled displays."""
    try:
        user32.SetProcessDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except AttributeError:
        user32.SetProcessDPIAware()


def _send(item):
    if user32.SendInput(1, ctypes.byref(item), ctypes.sizeof(_Input)) != 1:
        raise MacroError("Windows blocked the mouse or key input. If Roblox runs as administrator, start this app as administrator too.")


def _text(call, hwnd):
    buf = ctypes.create_unicode_buffer(256)
    call(hwnd, buf, 256)
    return buf.value


def find_roblox():
    hits = []

    @ENUM
    def visit(hwnd, _):
        if user32.IsWindowVisible(hwnd) and _text(user32.GetWindowTextW, hwnd) == "Roblox":
            hits.append((_text(user32.GetClassNameW, hwnd) == "WINDOWSCLIENT", hwnd))
        return True

    user32.EnumWindows(visit, 0)
    return max(hits, key=lambda h: h[0])[1] if hits else None


class WindowsBackend:
    def __init__(self):
        self.hwnd = None
        self.local = threading.local()     # screen capture handles belong to one thread

    def available(self):
        if not self.hwnd or not user32.IsWindow(self.hwnd):
            self.hwnd = find_roblox()
        return self.hwnd is not None

    def _need(self):
        if not self.available():
            raise MacroError("Roblox isn't open. Start Fisch, then try again.")

    def rect(self):
        self._need()
        if user32.IsIconic(self.hwnd):
            raise MacroError("Roblox is minimised. Bring its window back, then try again.")
        r, p = w.RECT(), w.POINT(0, 0)
        user32.GetClientRect(self.hwnd, ctypes.byref(r))
        user32.ClientToScreen(self.hwnd, ctypes.byref(p))
        if r.right < 200 or r.bottom < 150:
            raise MacroError("The Roblox window is too small to read.")
        return p.x, p.y, r.right, r.bottom

    def size(self):
        return self.rect()[2:]

    def focused(self):
        self._need()
        return user32.GetForegroundWindow() == self.hwnd

    def focus(self):
        """Best effort: Windows may refuse, and then the user is asked to click into Roblox."""
        self._need()
        if user32.IsIconic(self.hwnd):
            user32.ShowWindow(self.hwnd, 9)
        user32.SetForegroundWindow(self.hwnd)

    def tuck(self, title, back=False):
        """Moves our own window to the game's bottom left corner, or back onto the middle of the screen."""
        own = user32.FindWindowW(None, title)
        if not own:
            return
        r = w.RECT()
        user32.GetWindowRect(own, ctypes.byref(r))
        width, height = r.right - r.left, r.bottom - r.top
        if back:
            x, y = (user32.GetSystemMetrics(0) - width) // 2, (user32.GetSystemMetrics(1) - height) // 2
        else:
            try:
                left, top, _, tall = self.rect()
            except MacroError:             # minimised: use the screen instead
                left, top, tall = 0, 0, user32.GetSystemMetrics(1)
            x, y = left + 10, top + tall - height - 10
        user32.SetWindowPos(own, None, max(0, x), max(0, y), 0, 0, 0x0001 | 0x0004 | 0x0010)      # keep size, order and focus

    def grab(self, region):
        import mss
        x, y, width, height = self.rect()
        x0, y0, x1, y1 = region
        box = {"left": x + round(x0 * width), "top": y + round(y0 * height),
               "width": max(1, round((x1 - x0) * width)), "height": max(1, round((y1 - y0) * height))}
        if not hasattr(self.local, "sct"):
            self.local.sct = mss.mss()
        try:
            shot = self.local.sct.grab(box)
        except mss.exception.ScreenShotError as e:
            raise MacroError(f"Couldn't read the screen: {e}") from e
        return np.frombuffer(shot.raw, np.uint8).reshape(shot.height, shot.width, 4)[:, :, 2::-1]

    def mouse(self, down):
        _send(_Input(0, _Union(mi=_Mouse(0, 0, 0, 0x0002 if down else 0x0004, 0, 0))))

    def left_is_down(self):
        return bool(user32.GetAsyncKeyState(0x01) & 0x8000)

    def keys(self, names):
        tap_keys(names)

    def right_click(self):
        for flag in (0x0008, 0x0010):
            _send(_Input(0, _Union(mi=_Mouse(0, 0, 0, flag, 0, 0))))
            time.sleep(0.02)

    def parry_buttons(self):
        """Whether right click and Shift are down. Only read while recording a reel."""
        return [bool(user32.GetAsyncKeyState(vk) & 0x8000) for vk in (0x02, 0x10)]

    def move(self, fx, fy):
        x, y, width, height = self.rect()
        user32.SetCursorPos(int(x + fx * width), int(y + fy * height))
        # Roblox only notices the cursor after a real movement event.
        _send(_Input(0, _Union(mi=_Mouse(1, 0, 0, 0x0001, 0, 0))))

    def key(self, name, each=0.02):
        """each: how long the key is down, and the pause after it."""
        scan = user32.MapVirtualKeyW(VK[name], 0)
        for flags in (0x0008, 0x0008 | 0x0002):
            _send(_Input(1, _Union(ki=_Key(0, scan, flags, 0, 0))))
            if each and not (each < 0.02 and flags & 0x0002):              # when spamming, the caller keeps the rhythm
                time.sleep(each)


def tap_keys(names):
    """Presses several keys at the same moment, for chords."""
    scans = [user32.MapVirtualKeyW(VK[n], 0) for n in names]
    for flags in (0x0008, 0x0008 | 0x0002):
        for scan in scans:
            _send(_Input(1, _Union(ki=_Key(0, scan, flags, 0, 0))))
        time.sleep(0.018)


class Hotkeys(threading.Thread):
    """Watches the chosen hotkeys everywhere, so they work while the game has focus."""

    def __init__(self, bindings, on_press):
        super().__init__(daemon=True)
        self.bindings, self.on_press = bindings, on_press

    def run(self):
        down = set()
        while True:
            for action, key in list(self.bindings()):
                state = user32.GetAsyncKeyState(VK[key]) if key else 0
                # The lowest bit: it was pressed since the last look. A Stream Deck may be quicker than this loop.
                if state & 0x8000 or (state & 1 and (action, key) not in down):
                    if (action, key) not in down:
                        self.on_press(action)
                    down.add((action, key)) if state & 0x8000 else down.discard((action, key))
                else:
                    down.discard((action, key))
            time.sleep(0.015)
