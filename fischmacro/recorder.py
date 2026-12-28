"""Records one real reel as small pictures, so detection can be tuned to how the game really looks."""
import json
import threading
import time
import zipfile

from .png import png

AREA = [0.27, 0.62, 0.73, 0.93]            # the reel bar and a little above and below it
FPS, SECONDS, WAIT = 20, 25, 90


class Recorder:
    def __init__(self, backend, path, reel_visible, log):
        self.backend, self.path, self.reel_visible, self.log = backend, path, reel_visible, log
        self.state = None                  # None | waiting | recording
        self._cancel, self._force = threading.Event(), threading.Event()
        self._thread = None

    def start(self):
        self._cancel.clear(); self._force.clear()
        self.state = "waiting"
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def start_now(self):
        """Record even though the reel bar isn't recognised."""
        self._force.set()

    def cancel(self):
        self._cancel.set()

    def _run(self):
        try:
            end = time.monotonic() + WAIT
            while not self._force.is_set() and not self._seen():
                if self._cancel.is_set():
                    return self.log("info", "Recording cancelled.")
                if time.monotonic() > end:
                    return self.log("warning", "No reel bar showed up, so nothing was recorded. Check Calibration, then try again.")
                time.sleep(0.05)
            self.state = "recording"
            self._record()
        except Exception as e:
            self.log("error", f"Recording failed: {e}")
        finally:
            self.state = None

    def _seen(self):
        return self.backend.focused() and self.reel_visible()

    def _record(self):
        began = last_reel = time.monotonic()
        buttons, count = [], 0
        temp = self.path.with_suffix(".tmp")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(temp, "w", zipfile.ZIP_STORED) as z:
            while not self._cancel.is_set():
                now = time.monotonic()
                if now - began > SECONDS or (now - last_reel > 1.5 and not self._force.is_set()) or not self.backend.focused():
                    break
                if self.reel_visible():
                    last_reel = now
                image = self.backend.grab(AREA)
                step = 2 if image.shape[1] > 900 else 1
                ms = round((now - began) * 1000)
                buttons.append([ms, *self.backend.parry_buttons()])
                z.writestr(f"{ms:06d}.png", png(image[::step, ::step].copy()))
                count += 1
                time.sleep(max(0, 1 / FPS - (time.monotonic() - now)))
            z.writestr("info.json", json.dumps({"area": AREA, "right_click_shift_down": buttons}))
        temp.replace(self.path)
        self.log("success", f"Recorded {count} pictures of a reel. Tell Claude it's ready.")
