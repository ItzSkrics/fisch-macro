"""Lullaby Mode: click when the metronome's pendulum is over a lit section, and never in between."""
from ..dial import Dial, dial_area
from ..metronome import Pendulum, Planner
from ..schema import Setting as S
from .base import FishingMode, Reeler, fishing_settings

GRACE = 1.0                                # the game ignores clicks for the first 1.2 seconds of a reel


class LullabyReeler(Reeler):
    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.swing, self.planner, self.started = Pendulum(mode.tempo), Planner(), None
        self.dial = Dial()

    def region(self):
        """One screenshot with both the metronome and the reel bar below it."""
        reel = self.settings()["reel"]
        a = dial_area(reel)
        return [min(a[0], reel[0]), a[1], max(a[2], reel[2]), reel[3]]

    def read(self, image, now):
        s, whole = self.settings(), self.region()
        reel, box = s["reel"], dial_area(s["reel"])
        h, w = image.shape[:2]
        fx = lambda v: round((v - whole[0]) / (whole[2] - whole[0]) * w)
        fy = lambda v: round((v - whole[1]) / (whole[3] - whole[1]) * h)
        x, sections = self.dial.read(image[fy(box[1]):fy(box[3]), fx(box[0]):fx(box[2])], reel, box, now)
        self.swing.update(x, sections, now)
        return self.read_track(image[fy(reel[1]):fy(reel[3]), fx(reel[0]):fx(reel[2])], s)

    def _grace(self, now):
        if self.started is None:
            self.started = now if self.fresh else now - 9
        return now - self.started < GRACE

    def steer(self, hold, target, reel, bar, now, stats):
        s = self.settings()
        if s["beat_button"] != "left" or not hasattr(bar, "model"):
            return hold
        if self._grace(now) or bar.locked:
            return self.planner._set(False, now)           # nothing moves yet, and early clicks don't count
        if not (self.swing.known and self.swing.seen(now)):
            return self._few_clicks(target, bar, now)
        hold, click = self.planner.step(self.swing, bar, target, now, s["beat_margin"] / 100, s["only_on_beat"])
        if click:
            stats["beats" if click == "beat" else "off_beat"] += 1
        return hold

    def _few_clicks(self, target, bar, now):
        """While the metronome is still unknown every click may cost progress, so swing in long, lazy arcs."""
        down, slack = self.planner.held, bar.width * 0.22
        pos, vel = bar.ahead(now)
        if down and bar.rest(now) >= target + slack * 0.6:
            down = False
        elif not down and pos <= target - slack * 0.5 and vel < 0:
            down = True
        return self.planner._set(down, now)

    def act(self, ctx, bar, now):
        s = self.settings()
        if s["beat_button"] == "left" or self._grace(now) or not self.swing.known or not self.swing.seen(now):
            return
        when = now + (bar.model["delay"] if hasattr(bar, "model") else s["game_delay"] / 1000)
        if not self.swing.used and self.swing.surely_over(when - 0.004, when + 0.012, max(0.2, s["beat_margin"] / 100)):
            self.swing.used = True
            ctx.stats["beats"] += 1
            ctx.tap(s["beat_button"])

    def finish(self, ctx, seconds):
        self.mode.tempo = self.swing.tempo or self.mode.tempo
        if self.swing.tempo:
            ctx.trace(f"metronome: one swing takes {6.2832 / self.swing.tempo[0]:.2f}s, {len(self.swing.sections)} lit sections")
        elif seconds > 5:
            ctx.trace(f"metronome: {len(self.swing.t)} sightings, {len(self.swing.sections)} lit sections, beat {self.swing.beat}")

    def live(self):
        w = self.swing
        if not w.x:
            return {}
        over = any(a <= w.x[-1] <= b for a, b in w.sections)
        return {"metronome": {"x": round(w.x[-1], 3), "sections": [[round(a, 3), round(b, 3)] for a, b in w.sections[:12]],
                              "on": over, "known": w.known, "tempo": round(6.2832 / w.wave[0], 2) if w.wave else w.beat and round(w.beat, 2)}}


class LullabyMode(FishingMode):
    id = "lullaby"
    order = 50
    name = "Lullaby"
    icon = "metronome"
    accent = "rose"
    summary = "For the Lullaby rod and its metronome."
    description = "Plans every click a moment ahead so it lands on a lit section and also keeps your bar on the fish. A click off the beat costs progress, so it only does that to save a fish. Pick your buff with Q in the game."
    notice = "The metronome is read the way it looks on real pictures of the rod. If it misses beats for you, record a reel in Calibration."
    best_for = ("Lullaby rod", "Keeping your buff up for the group")
    simulation = {"metronome": True, "width": 0.55}
    settings = fishing_settings(damping=160) + [
        S("beat_button", "Metronome click", "The button that counts as a metronome click. With left click the same presses also steer your bar.",
          "choice", "left", "Metronome", options=(("left", "Left click"), ("right", "Right click"), ("Shift", "Shift"))),
        S("only_on_beat", "Only click on the beat", "For quests where you can't miss a beat. It never clicks off the beat, so a slow metronome can lose fish. When off, it clicks off the beat only to save a fish.",
          "toggle", False, "Metronome", when=("beat_button", "left")),
        S("beat_margin", "Beat safety", "Stays away from the edges of a lit section, as a share of the section. Raise it if clicks land just outside.",
          "number", 20, "Metronome", 0, 45, 1, "%"),
    ]
    stats = FishingMode.stats + (("beats", "Beats clicked"), ("off_beat", "Off-beat clicks"))
    reeler = LullabyReeler
    tempo = None                   # the swing of the last reel, so the next one starts in time


MODE = LullabyMode()
