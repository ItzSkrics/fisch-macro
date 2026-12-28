"""Everything the interface can ask for. Knows nothing about HTML."""
import base64
import collections
import sys
import threading
import time

from . import APP_NAME, VERSION, simulator, update
from .config import APP_SETTINGS, KEYBINDS, Config, DECK
from .explain import ABOUT
from .engine import Engine, Memory, RealClock
from .fishing import MacroError
from .harpoons import find_marks
from .fishing import STANDARD_BAR, STANDARD_FISH
from .locate import SEARCH, Layout, locate
from .shapes import locate_mirrored
from .modes import load_modes
from .png import png
from .recorder import Recorder
from .rods import rod_list
from .wardrobe import KNOWN, OWN, sample
from .schema import InvalidValue, rgb


FULL, MINI = (1240, 820), (360, 226)


class App:
    def __init__(self, folder=None, backend=None):
        self.modes = load_modes()
        self.events = collections.deque(maxlen=300)
        self.event_id = 0
        self.lock = threading.RLock()
        self.picture = None                # last calibration screenshot (RGB array)
        self.picture_id = 0
        self.capture_at = None
        self.config = Config(self.modes, folder)
        self.update, self.restart = None, False      # a newer version that is ready; start again after closing
        self.window = None                 # set by the desktop shell when it can stay on top
        self.backend = backend
        if backend is None and sys.platform == "win32":
            from .windows import Hotkeys, WindowsBackend
            self.backend = WindowsBackend()
            Hotkeys(self.hotkeys, self.hotkey).start()
        self.engine = Engine(self.log, on_phase=lambda status, phase: self._to_file(f"{status}: {phase}"), limit_minutes=lambda: self.config.data["app"]["session_limit"],
                             auto_resume=lambda: self.config.data["app"]["auto_resume"])
        self.engine.trace = lambda text: self._to_file(f"debug: {text}")
        self.engine.on_catch = self.catch
        self.engine.on_miss = self.keep_miss
        self.catches = collections.deque(maxlen=60)      # finished reels since the app was opened
        self.catch_id = 0
        self.recorder = None
        if self.config.notice:
            self.log("warning", self.config.notice)

    def catch(self, info):
        with self.lock:
            self.catch_id += 1
            self.catches.append({"id": self.catch_id, "time": time.time(), "practice": self.engine.practice, **info})
        if info["landed"] is not None and not self.engine.practice:
            self.config.count(info["landed"])

    def keep_miss(self, picture):
        """last-miss.png shows what was on screen when a cast got no bite."""
        if self.engine.practice:
            return

        def write():
            try:
                self.config.path.with_name("last-miss.png").write_bytes(png(picture))
            except OSError:
                pass                       # only for looking at later
        threading.Thread(target=write, daemon=True).start()

    def watch_updates(self, every=1800):
        """Looks for a newer version now and then while the app is open. Installing waits for the next start."""
        def look():
            while True:
                time.sleep(every)
                if self.config.data["app"]["auto_update"]:
                    found = update.newer()
                    if found and found != self.update:
                        self.update = found
                        self.log("info", f"Version {found} is ready. It installs the next time you start the app.")
        threading.Thread(target=look, daemon=True).start()

    def update_now(self):
        if not self.window:
            raise MacroError("Close the app and start it again to update.")
        self.engine.stop()
        self.restart = True
        threading.Timer(0.3, self.window.destroy).start()      # after this answer has reached the page

    def mini(self, on):
        """Shrinks the window to a small strip in the corner of the screen, on top of the game."""
        if not self.window:
            raise MacroError("The mini view needs the app window. It isn't available in the Edge fallback.")
        if on:
            self.window.on_top = True
            self.window.resize(*MINI)
            if self.backend and self.backend.available():
                self.backend.tuck(APP_NAME)    # bottom left of the game: outside everything the macro looks at
        else:
            self.window.on_top = self.config.data["app"]["on_top"]
            self.window.resize(*FULL)
            if self.backend:
                self.backend.tuck(APP_NAME, back=True)

    def log(self, level, text):
        with self.lock:
            self.event_id += 1
            self.events.append({"id": self.event_id, "time": time.time(), "level": level, "text": text})
            self._to_file(f"{level}: {text}")

    def _to_file(self, line):
        """Keeps the last runs on this PC, so a problem can be looked at afterwards."""
        try:
            path = self.config.path.with_name("activity.log")
            path.parent.mkdir(parents=True, exist_ok=True)
            fresh = path.exists() and path.stat().st_size > 300_000
            with open(path, "w" if fresh else "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {VERSION} {line}\n")
        except OSError:
            pass                           # a missing log must never stop the app

    # --- what the interface reads ------------------------------------------------------
    def boot(self):
        return {"name": APP_NAME, "version": VERSION, "modes": [m.to_json() for m in self.modes.values()],
                "app_settings": [s.to_json() for s in APP_SETTINGS if s.key != "on_top" or self.window],
                "keybinds": [{**k, "about": ABOUT.get(f"key:{k['key']}")} for k in KEYBINDS], "rods": rod_list(), "skins": [{"id": i, "name": n, "about": t} for i, n, t in KNOWN], "deck": DECK, "can_run": self.backend is not None, "can_mini": self.window is not None, "config": self.config.snapshot(),
                "folder": str(self.config.path.parent)}

    def state(self, since=0):
        e = self.engine
        with self.lock:
            events = [x for x in self.events if x["id"] > since]
        left = self.capture_at and max(0, self.capture_at - time.time())
        return {"status": e.status, "phase": e.phase, "error": e.error, "active": e.active, "practice": e.practice,
                "run_mode": e.mode_id, "stats": dict(e.stats), "live": e.live, "elapsed": e.elapsed(), "events": events,
                "update": self.update, "roblox": bool(self.backend and self.backend.available()),
                "missing": self.config.active.missing(self.config.effective(self.config.active.id)),
                "found": bool(self.config.learned("shared")), "tuned": self.config.learned(self.config.active.id),
                "picture": self.picture_id, "catches": list(self.catches), "totals": self.config.data["totals"], "capture_in": left, "recording": self.recorder.state if self.recorder else None}

    # --- running -----------------------------------------------------------------------
    def start(self):
        if self.engine.active:
            if self.engine._pause.is_set():
                self.engine.pause()
            return
        mode = self.config.active
        if self.backend is None:
            raise MacroError("Fishing needs Windows with Roblox open. You can still use Practice run here.")
        missing = mode.missing(self.config.effective(mode.id))
        if missing:
            raise MacroError(f"{mode.name} needs one more thing: pick the {' and '.join(missing).lower()} colour in Calibration.")
        if not self.backend.available():
            raise MacroError("Roblox isn't open. Start Fisch, then try again.")
        app = self.config.data["app"]

        def prepare():
            if app["focus_roblox"]:
                self.backend.focus()
            for left in range(app["start_delay"], 0, -1):
                self.engine._set("running", f"Starting in {left}")
                if self.engine._stop.wait(1):
                    return
        self.engine.start(mode, self.backend, lambda: self._running(mode.id), prepare=prepare, memory=self.config)
        self.log("success", f"{mode.name} mode started.")

    def _running(self, mode_id):
        """What the macro works with: the mode's settings plus the app settings that change how it fishes."""
        return {**self.config.effective(mode_id), "perfect_cast": self.config.data["app"]["perfect_cast"]}

    def practice(self):
        mode = self.config.active
        # The bar's push and the fish's way of moving come from a recording of a real reel, the delay from your own catches.
        delay = min(0.12, max(0.03, self.config.learned(mode.id).get("delay", 0.05)))
        sim = simulator.Simulator(RealClock(), **{"width": 0.45, "push": 1.41, **mode.simulation, "measured": True, "delay": delay})
        memory = Memory()                  # starts from nothing and keeps nothing, so you can watch it learn
        known = {**simulator.LAYOUT, **simulator.COLOURS}

        def settings():
            values = dict(self.config.values(mode.id))
            values["perfect_cast"] = self.config.data["app"]["perfect_cast"]
            return memory.apply(values, mode.id) if values["auto_find"] else {**values, **known}
        self.engine.start(mode, sim, settings, practice=True, memory=memory)
        self.log("info", f"Practice run started in {mode.name} mode. Nothing is sent to Roblox.")

    def pause(self):
        self.engine.pause()

    def stop(self):
        self.engine.stop()

    def hotkeys(self):
        """[(action, key)]: your own keys, and the fixed ones for a Stream Deck."""
        pairs = list(self.config.data["keybinds"].items())
        return pairs + [(a, k) for a, k in DECK.items() if self.config.data["app"]["stream_deck"] and k not in self.config.data["keybinds"].values()]

    def hotkey(self, action):
        try:
            if action == "stop":
                self.stop()
            elif action == "pause":
                if self.engine.active:
                    self.pause()
            elif action == "start":
                self.start()
            elif action == "capture":
                if self.recorder and self.recorder.state == "waiting":
                    self.recorder.start_now()
                else:
                    self._take_picture()
        except (MacroError, InvalidValue) as e:
            self.log("error", str(e))
        except Exception as e:             # the hotkey thread must survive, or Emergency stop dies with it
            self.log("error", f"That hotkey failed: {type(e).__name__}: {e}")

    # --- settings ----------------------------------------------------------------------
    def _saved(self, text=None, level="success"):
        if text:
            self.log(level, text)
        return self.config.snapshot()

    def set_mode(self, mode):
        if mode not in self.modes:
            raise InvalidValue("That mode doesn't exist.")
        if mode == self.config.data["active_mode"]:
            return self.config.snapshot()
        self.engine.stop()
        self.config.set_active(mode)
        return self._saved(f"Switched to {self.modes[mode].name} mode.")

    def set_value(self, mode, key, value):
        self.config.set_mode_value(mode, key, value)
        chosen = self.modes[mode]
        if key in {d.key for d in (*chosen.regions, *chosen.colours)} and self.config.values(mode)["auto_find"]:
            self.config.keep_found(mode, key)
            return self._saved(f"{chosen.name} now uses your own calibration. Automatic finding is off for this mode.", "info")
        return self._saved()

    def set_app(self, key, value):
        self.config.set_app(key, value)
        if key == "on_top" and self.window:
            self.window.on_top = value
        return self._saved()

    # --- how the app looks -------------------------------------------------------------
    def set_look(self, look):
        self.config.set_look(look)
        return self.config.data["look"]

    def add_fish_picture(self, name, data):
        try:
            content = base64.b64decode(data, validate=True)
        except (ValueError, TypeError):
            raise InvalidValue("That picture can't be used. Try another one.") from None
        return {"id": self.config.add_picture(name, content), "config": self.config.snapshot()}

    def delete_fish_picture(self, picture):
        self.config.delete_picture(picture)
        return self.config.snapshot()

    def skin_picture(self, name):
        """What a skin looks like, for the list."""
        kept = self.config.skin_strip(name) if OWN.fullmatch(name) else None
        return kept if kept is not None else sample(name) if any(name == k[0] for k in KNOWN) else None

    def rename_skin(self, skin, name):
        self.config.rename_skin(skin, name)
        return self.config.snapshot()

    def delete_skin(self, skin):
        self.config.delete_skin(skin)
        return self._saved("Skin deleted.")

    def set_keybind(self, action, key):
        self.config.set_keybind(action, key)
        label = next(k["label"] for k in KEYBINDS if k["key"] == action)
        return self._saved(f"{label} is now {key}." if key else f"{label} has no key now.")

    def reset(self, scope, mode=None):
        self.config.reset(scope, mode)
        if scope == "app" and self.window:
            self.window.on_top = False
        what = {"app": "App settings", "keybinds": "Keybinds", "settings": "Mode settings", "calibration": "Calibration", "learned": ""}[scope]
        return self._saved(f"{what} reset to defaults." if what else "Forgotten. It learns again from the next catch.")

    def copy_calibration(self, source, target):
        copied = self.config.copy_calibration(source, target)
        return self._saved(f"Copied {len(copied)} calibration values from {self.modes[source].name}.")

    def save_profile(self, mode, name):
        return self._saved(f"Profile “{self.config.save_profile(mode, name)}” saved.")

    def load_profile(self, mode, name):
        self.config.load_profile(mode, name)
        return self._saved(f"Profile “{name}” loaded.")

    def delete_profile(self, mode, name):
        self.config.delete_profile(mode, name)
        return self._saved(f"Profile “{name}” deleted.", "info")

    def clear_log(self):
        with self.lock:
            self.events.clear()

    # --- calibration -------------------------------------------------------------------
    def capture(self, delay=0):
        if self.backend is None:
            raise MacroError("Taking a picture needs Windows with Roblox open.")
        if not self.backend.available():
            raise MacroError("Roblox isn't open. Start Fisch, then try again.")
        if self.capture_at:
            raise MacroError("A picture is already on its way.")
        delay = min(max(float(delay), 0), 30)
        self.capture_at = time.time() + delay
        threading.Thread(target=self._capture_later, args=(delay,), daemon=True).start()

    def record(self):
        """Films the next reel. Works while you fish by hand, which shows when a parry should happen."""
        from .vision import find_reel
        if self.backend is None or not self.backend.available():
            raise MacroError("Roblox isn't open. Start Fisch, then try again.")
        if self.recorder and self.recorder.state:
            return self.recorder.cancel()
        mode_id = self.config.active.id

        def reel_visible():
            s = self.config.effective(mode_id)
            return find_reel(self.backend.grab(s["reel"]), rgb(s["fish"]), (rgb(s["bar"]), rgb(s["bar_off"])), s["tolerance"]).visible
        self.recorder = Recorder(self.backend, self.config.path.parent / "last-reel.zip", reel_visible, self.log)
        self.recorder.start()
        self.log("info", f"Waiting for a reel. Switch to Roblox and catch a fish by hand. If it doesn't start by itself, press {self.config.data['keybinds']['capture'] or 'the picture key'}.")

    def _capture_later(self, delay):
        time.sleep(delay)
        try:
            self._take_picture()
        except Exception as e:
            self.log("error", str(e))
        finally:
            self.capture_at = None

    def _take_picture(self):
        if self.backend is None or not self.backend.available():
            raise MacroError("Roblox isn't open. Start Fisch, then try again.")
        if not self.backend.focused():
            raise MacroError("Roblox wasn't in front, so no picture was taken. Click into the game and try again.")
        image = self.backend.grab([0, 0, 1, 1]).copy()
        with self.lock:
            self.picture, self.picture_id = image, self.picture_id + 1
        self.log("success", "Calibration picture taken.")
        try:                               # kept on this PC, so a problem can be looked at later
            self.config.path.parent.mkdir(parents=True, exist_ok=True)
            (self.config.path.parent / "last-picture.png").write_bytes(png(image))
        except OSError as e:
            self.log("warning", f"The picture couldn't be saved to disk: {e.strerror or e}")

    def check_picture(self, mode):
        """Runs the real detection on the calibration picture, using the saved calibration."""
        from .vision import find_notes, find_reel, find_shake
        if self.picture is None:
            raise MacroError("Take a picture first.")
        image = self.picture
        h, w = image.shape[:2]
        crop = lambda b: image[round(b[1] * h):round(b[3] * h), round(b[0] * w):round(b[2] * w)]
        if self.config.values(mode)["auto_find"]:
            layout = locate(crop(SEARCH))
            for box in [] if layout else locate_mirrored(crop(SEARCH), SEARCH):      # something bright behind it
                if find_reel(crop(box), STANDARD_FISH, (STANDARD_BAR,), 20).visible:
                    layout = Layout(box, None, None)
                    break
            if layout:
                self.config.learn("shared", layout.values())
        s = self.config.effective(mode)
        reel = find_reel(crop(s["reel"]), rgb(s["fish"]), (rgb(s["bar"]), rgb(s["bar_off"])), s["tolerance"])
        out = {"fish": reel.fish, "bar": None if reel.left is None else [reel.left, reel.right],
               "shake": None if reel.visible else find_shake(crop(s["shake"]), rgb(s["shake_colour"]), s["tolerance"])}
        if "notes_area" in s:
            out["notes"] = [{"x": b.x, "y": b.y, "w": b.w, "h": b.h}
                            for b in find_notes(crop(s["notes_area"]), (rgb(s["note"]), rgb(s["note_alt"])), s["tolerance"])][:20]
        if s.get("mark"):
            out["marks"] = find_marks(crop(s["marks_area"]), [rgb(s["mark"])], s["tolerance"])[:40]
        return out
