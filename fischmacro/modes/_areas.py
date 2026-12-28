"""Shared by modes that watch a second area besides the reel bar."""
import numpy as np

from ..learn import Watcher
from ..schema import rgb
from .base import Reeler


class AreaReeler(Reeler):
    """Takes one screenshot that covers the reel bar and `area`, then reads them separately.

    When `teaches` colours aren't known yet, it watches the reel and learns them with `teacher`.
    """
    area = ""                      # settings key of the extra area
    teaches = ()                   # colour keys that can be learned
    also = ()                      # what else is learned along with them
    teacher = None                 # function(frames, times) -> {key: colour}
    guesses = False                # it can already see them without having learned them
    thing = ""                     # what the user calls it

    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        s = settings()
        self.watcher = Watcher() if s["auto_find"] and not all(s[k] for k in self.teaches) else None
        self.sightings = 0

    def region(self):
        a, b = self.settings()["reel"], self.settings()[self.area]
        return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]

    def crop(self, image, box):
        whole = self.region()
        h, w = image.shape[:2]
        fx = lambda v: round((v - whole[0]) / (whole[2] - whole[0]) * w)
        fy = lambda v: round((v - whole[1]) / (whole[3] - whole[1]) * h)
        return image[fy(box[1]):fy(box[3]), fx(box[0]):fx(box[2])]

    def to_track(self, x):
        """Position in the extra area -> position along the reel track."""
        a, b = self.settings()["reel"], self.settings()[self.area]
        return (b[0] + x * (b[2] - b[0]) - a[0]) / (a[2] - a[0])

    def read(self, image, now):
        s = self.settings()
        extra = self.crop(image, s[self.area])
        if self.watcher:
            self.watcher.add(extra, now)
        if self.guesses or all(s[k] for k in self.teaches):
            self.read_area(extra, s, now)
        return self.read_track(self.crop(image, s["reel"]), s)

    def read_area(self, image, s, now):
        raise NotImplementedError

    def keep(self, ctx, found):
        if not found:
            return False
        self.watcher = None
        ctx.learn(self.mode.id, found)
        named = [v for v in found.values() if isinstance(v, str)] + list(found.get("more", ()))
        ctx.log("success", f"Learned what the {self.thing} look like: {', '.join(named)}.")
        return True

    def act(self, ctx, bar, now):
        if self.watcher:
            self.watcher.learn_meanwhile(type(self).teacher, now, inline=ctx.clock.instant)
            self.keep(ctx, self.watcher.found)

    def finish(self, ctx, seconds):
        s = self.settings()
        if not s["auto_find"]:
            return
        if self.watcher:
            found = {}
            try:
                found = self.watcher.learn(type(self).teacher)
            except (ValueError, IndexError, np.linalg.LinAlgError) as e:
                ctx.trace(f"learning failed: {type(e).__name__}: {e}")     # never worth stopping the fishing for
            if not self.keep(ctx, found) and seconds > 4:
                ctx.log("info", f"Still learning what the {self.thing} look like. It fishes like Normal until then.")
        elif seconds > 5 and set(self.teaches) <= set(ctx.learned(self.mode.id)):
            # A learned colour that never shows up was probably wrong: start over.
            ctx.blind = 0 if self.sightings else ctx.blind + 1
            if ctx.blind >= 3:
                ctx.blind = 0
                ctx.forget(self.mode.id, (*self.teaches, *self.also))
                ctx.log("warning", f"No {self.thing} seen for three catches, so it will learn them again.")

    @staticmethod
    def colours(s, *keys):
        return [rgb(s[k]) for k in keys]
