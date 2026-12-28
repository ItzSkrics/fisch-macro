"""Black Fairy: Soul Judgement. A line slides along a knife above the reel, and pays most when pressed over the hole in the middle."""
from ..knife import Line, find_line, knife_area
from ..schema import Setting as S
from .base import FishingMode, Reeler, fishing_settings


class JudgeReeler(Reeler):
    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.line, self.lag = Line(), None
        self.pressed_at = -9.0
        self.before = None                 # progress when it pressed, until the result is known
        self.sees = None

    def region(self):
        a, b = self.settings()["reel"], knife_area(self.aspect)
        return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]

    def crop(self, image, box):
        whole = self.region()
        h, w = image.shape[:2]
        fx = lambda v: round((v - whole[0]) / (whole[2] - whole[0]) * w)
        fy = lambda v: round((v - whole[1]) / (whole[3] - whole[1]) * h)
        return image[fy(box[1]):fy(box[3]), fx(box[0]):fx(box[2])]

    def read(self, image, now):
        area = knife_area(self.aspect)
        self.sees = None
        if now - self.pressed_at > 1.0:    # after a hit there are flashes, and the next knife takes five seconds
            self.sees = find_line(self.crop(image, area), area)
            self.line.add(self.sees, now)
        return self.read_track(self.crop(image, self.settings()["reel"]), self.settings())

    def act(self, ctx, bar, now):
        s = self.settings()
        if self.lag is None:               # how late the game shows a click, learned from steering the bar
            self.lag = ctx.learned(self.mode.id).get("delay") or ctx.learned("normal").get("delay") or 0.06
        if self.before is not None and self.progress is not None and now - self.pressed_at > 0.35:
            gain = self.progress - self.before
            if gain > 0.22 or (self.before > 0.5 and self.progress > 0.93):
                ctx.stats["centre"] += 1
                self.before = None
            elif now - self.pressed_at > 1.1:
                ctx.trace(f"judgement: gained {gain:.2f}, not the centre")
                self.before = None
        when = self.line.arrives()
        if when is None:
            return
        left = when + s["judge_shift"] / 1000 - self.lag - ctx.now()
        if left > 0.03:
            return
        while left > 0:                    # the next picture would come too late, so only the clock from here
            ctx.clock.sleep(left - 0.004 if left > 0.006 else 0)
            left = when + s["judge_shift"] / 1000 - self.lag - ctx.now()
        if left > -0.05:                   # later than this it would only touch the edge; that still pays a little
            self.before = self.progress
        ctx.tap(s["ability_button"])
        self.pressed_at = ctx.now()
        self.line = Line()
        ctx.stats["judged"] += 1

    def final_progress(self, progress, now):
        """A hit in the centre can finish a catch between two pictures of the progress bar."""
        if progress is not None and progress > 0.4 and 0 <= now - self.pressed_at < 0.9:
            return 1.0
        return progress

    def live(self):
        return {} if self.sees is None else {"knife": round((self.sees - 0.5) / 0.165 * 0.5 + 0.5, 3)}


class BlackFairyMode(FishingMode):
    id = "black_fairy"
    order = 35
    name = "Black Fairy"
    icon = "swords"
    accent = "rose"
    summary = "For the Black Fairy rod and its Soul Judgement knife."
    description = "Keeps your bar on the fish. When the knife appears, it follows the line that slides along it and presses the moment it is over the hole in the middle, for 55% progress and a stunned fish."
    notice = "New. Built from real video of the rod, but not played in the real game yet."
    best_for = ("Black Fairy rod", "The 188 knife hits for its mastery")
    simulation = {"judge": True, "width": 0.42}
    settings = fishing_settings(damping=160) + [
        S("ability_button", "Judgement button", "Must match Special Action in Fisch's settings. Shift can also toggle Roblox's shift lock.",
          "choice", "right", "Soul Judgement", options=(("right", "Right click"), ("Shift", "Shift"), ("F", "F"))),
        S("judge_shift", "Press later or earlier", "Moves the press. Only needed if it keeps hitting beside the hole.",
          "number", 0, "Soul Judgement", -80, 80, 5, "ms"),
    ]
    stats = FishingMode.stats + (("judged", "Knives pressed"), ("centre", "Centre hits seen"))
    reeler = JudgeReeler


MODE = BlackFairyMode()
