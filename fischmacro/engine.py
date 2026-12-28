"""Runs a mode on its own thread and owns its status, counters and log."""
import secrets
import threading
import time
import traceback

from .fishing import Interrupted, MacroError, fish_forever
from .wardrobe import MOST_SKINS, READERS, how_read, look_of, same_skin


class _Stop(Exception):
    pass


class RealClock:
    instant = False                # True for test clocks, where background work must not take time
    now = staticmethod(time.perf_counter)
    sleep = staticmethod(time.sleep)


class Context:
    """What a mode may do: look at the window, use mouse and keys, report progress."""

    def __init__(self, engine, backend, settings, clock):
        self.engine, self.backend, self.settings, self.clock = engine, backend, settings, clock
        self.stats = engine.stats
        self.static = None
        self.held = False
        self.blocked = 0
        self.unseen = 0                    # casts in a row whose meter could not be seen
        self.found = None                  # window size the reel bar was found at, this run
        self.searched = -9.0
        self.unframed = None
        self.placed = -9.0                 # when the reel bar was last measured
        self.empty = 0                     # casts in a row without a reel
        self.outline = 0                   # how much of the reel's outline can always be seen, see shapes.framed
        self.tuner = None
        self.blind = 0
        self.look = None                   # how the reel bar looked last time, see skins.py
        self.skin_told = None
        self.memory = engine.memory
        self.buttons = 0                   # SHAKE buttons recognised this run
        self.guessing = 0                  # 1: guessing worked without them, -1: it didn't
        self.misses = 0                    # pictures kept of casts without a bite
        self.wait = 0.0                    # the longest wait for a button or a bite
        self.rest = 0.0                    # extra time after a catch, when casts right after one fail

    def now(self):
        return self.clock.now()

    def check(self):
        """Honour stop and pause. Called constantly, so both feel instant."""
        e = self.engine
        if e._stop.is_set():
            raise _Stop
        limit = e.limit_minutes()
        if limit and self.now() - e.started_at - e.paused_for > limit * 60:
            e.log("success", f"Session limit of {limit} minutes reached.")
            raise _Stop
        focused = self.backend.focused()
        if focused and not e._pause.is_set():
            return
        self.mouse(False)
        began = self.now()
        lost_focus = not focused and not e._pause.is_set()
        if lost_focus and not e.auto_resume():
            e._pause.set()
            lost_focus = False
        previous = e.phase
        e._set("paused", "Click into Roblox to continue" if lost_focus else "Paused")
        while not e._stop.is_set() and (e._pause.is_set() or not self.backend.focused()):
            if not e._pause.is_set():
                e._set("paused", "Click into Roblox to continue")
            self.clock.sleep(0.05)
        e.paused_for += self.now() - began
        if e._stop.is_set():
            raise _Stop
        e._set("running", previous)
        self.live(None)
        raise Interrupted

    def sleep(self, seconds):
        end = self.now() + seconds
        while True:
            self.check()
            left = end - self.now()
            if left <= 0:
                return
            self.clock.sleep(min(left, 0.03))

    def grab(self, region):
        self.check()
        return self.backend.grab(region)

    def mouse(self, down):
        if down != self.held:
            self.backend.mouse(down)
            self.held = down

    def move(self, x, y):
        self.check()
        self.backend.move(x, y)

    def click(self, x, y):
        self.move(x, y)
        self.sleep(0.02)
        self.mouse(True)
        self.sleep(0.03)
        self.mouse(False)

    def key(self, name):
        self.check()
        self.backend.key(name)

    def tap(self, button):
        """A quick press of the right mouse button or a key, without letting go of the left button."""
        self.check()
        if button == "right":
            self.backend.right_click()
        else:
            self.backend.key(button)

    def keys(self, names):
        self.check()
        self.backend.keys(names)

    def phase(self, text):
        self.engine._set("running", text)

    def live(self, data):
        self.engine.live = data

    def learned(self, key):
        return self.memory.learned(key)

    @property
    def aspect(self):
        width, height = self.backend.size()
        return width / height

    @property
    def sure(self):
        """The place of the reel bar was proven by a whole reel, in a window of this size."""
        return self.learned("shared").get("window") == list(self.backend.size())

    def learn(self, key, values):
        self.memory.learn(key, values)

    def forget(self, key, names):
        self.memory.forget(key, names)

    def caught(self, seconds, on_fish, landed):
        """One finished reel. landed: True, False, or None when the progress bar couldn't be read."""
        self.engine.on_catch({"seconds": round(seconds, 1), "on": round(on_fish, 3), "landed": landed})

    def missed(self):
        """Keeps a picture of a cast without a bite, so the reason can be looked at afterwards."""
        if not self.clock.instant and self.misses < 3:
            self.misses += 1
            self.engine.on_miss(self.grab([0.0, 0.0, 1.0, 1.0]).copy())

    def trace(self, text):
        """Goes to the log file only."""
        self.engine.trace(text)

    prefer = ()                    # which way of reading a reel to try first

    def wear(self, mode):
        """The skin chosen for this mode: (readers to try first, function giving its saved look for the current track or None)."""
        skin = self.settings().get("skin", "auto")
        self.prefer = READERS.get(skin, ())
        kept = self.memory.skin(skin)
        if kept:
            self.prefer = (kept[1],)
        return self.prefer, lambda: look_of(kept, self) if kept else None

    def log(self, level, text):
        self.engine.log(level, text)


class Memory:
    """Remembers what was learned. The app replaces this with one that saves to disk."""

    def __init__(self):
        self.data, self.skins = {}, []

    def learned(self, key):
        return self.data.get(key, {})

    def learn(self, key, values):
        self.data[key] = {**self.data.get(key, {}), **values}

    def skin(self, name):
        """(picture of the track, reader) of a skin that was kept, or None."""
        return next(((s["strip"], s["how"]) for s in self.skins if s["id"] == name), None)

    def keep_skin(self, strip, look):
        """Keeps a look it hasn't seen before, so it can be chosen later. Returns its entry, or None."""
        how = how_read(look)
        if how is None or len(self.skins) >= MOST_SKINS or any(same_skin(strip, s["strip"]) for s in self.skins):
            return None
        self.skins.append({"id": f"own_{secrets.token_hex(4)}", "name": f"My skin {len(self.skins) + 1}", "how": how, "strip": strip.copy()})
        return self.skins[-1]

    def forget(self, key, names):
        self.data[key] = {k: v for k, v in self.data.get(key, {}).items() if k not in names}

    def apply(self, values, mode_id):
        """Settings with everything learned laid over them."""
        if not values.get("auto_find"):
            return values
        return {**values, **{k: v for k, v in self.learned("shared").items() if k in values},
                **{k: v for k, v in self.learned(mode_id).items() if k in values}}


class Engine:
    def __init__(self, log, on_phase=lambda status, phase: None, limit_minutes=lambda: 0, auto_resume=lambda: True):
        self.log, self.on_phase = log, on_phase
        self.limit_minutes, self.auto_resume = limit_minutes, auto_resume
        self.status, self.phase, self.error = "idle", "Ready to start", None
        self.stats, self.live, self.practice, self.mode_id = {}, None, False, None
        self.started_at = self.paused_for = 0.0
        self.ended_after = None
        self.clock = RealClock()
        self.memory, self.trace = Memory(), lambda text: None
        self.on_catch = lambda catch: None
        self.on_miss = lambda picture: None
        self._stop, self._pause = threading.Event(), threading.Event()
        self._thread = None

    @property
    def active(self):
        return self._thread is not None and self._thread.is_alive()

    def elapsed(self):
        if self.active:
            return self.clock.now() - self.started_at
        return self.ended_after or 0

    def start(self, mode, backend, settings, practice=False, clock=None, prepare=lambda: None, memory=None):
        if self.active:
            raise MacroError("The macro is already running.")
        self._stop.clear(); self._pause.clear()
        self.memory = memory or Memory()
        self.clock = clock or RealClock()
        self.stats = {key: 0 for key, _ in mode.stats}
        self.live, self.error, self.practice, self.mode_id = None, None, practice, mode.id
        self.started_at, self.paused_for, self.ended_after = self.clock.now(), 0.0, None
        self._set("running", "Starting")
        self._thread = threading.Thread(target=self._run, args=(mode, backend, settings, prepare), daemon=True)
        self._thread.start()

    def _run(self, mode, backend, settings, prepare):
        ctx = Context(self, backend, settings, self.clock)
        status, phase = "stopped", "Ready to start again"
        try:
            prepare()
            fish_forever(ctx, mode)
        except _Stop:
            self.log("info", "Practice run stopped." if self.practice else "Macro stopped.")
        except MacroError as e:
            status, phase, self.error = "error", "Stopped by an error", str(e)
            self.log("error", str(e))
        except Exception as e:                       # a bug: keep the app alive and say what broke
            traceback.print_exc()
            status, phase, self.error = "error", "Stopped by an error", f"Unexpected problem: {type(e).__name__}: {e}"
            self.log("error", self.error)
        finally:
            try:
                ctx.held = True                      # always send a release, whatever happened
                ctx.mouse(False)
            except Exception as e:
                self.log("error", f"Could not release the mouse button: {e}")
            self.live = None
            self.ended_after = self.clock.now() - self.started_at
            self._set(status, phase)

    def pause(self):
        if not self.active:
            raise MacroError("The macro isn't running.")
        if self._pause.is_set():
            self._pause.clear()
            self.log("info", "Resumed.")
        else:
            self._pause.set()
            self.log("info", "Paused.")

    def stop(self, wait=2.0):
        self._stop.set()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(wait)

    def _set(self, status, phase):
        changed = (status, phase) != (self.status, self.phase)
        self.status, self.phase = status, phase
        if changed:
            self.on_phase(status, phase)
