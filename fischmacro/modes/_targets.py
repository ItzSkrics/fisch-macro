"""Shared by the rods with something to hit besides the fish: notes, harpoons, items, and rocks to stay clear of."""
from ..autotune import DEFAULTS
from ..schema import Setting as S
from ..targets import Steerer, Tracker
from ._areas import AreaReeler


def reach_setting(things, group):
    return S("reach", f"When {things} and the fish are apart", f"Go for all leaves the fish for a moment when the catch can take it. Stay on fish only takes {things} that fit in the bar together with the fish.",
             "choice", "all", group, options=(("all", "Go for all"), ("fish", "Stay on fish")))


class TargetReeler(AreaReeler):
    """Follows every target at once and lets the Steerer choose the button from the first target on."""
    worth = 1.0                    # what a hit is worth, next to one whole second of being off the fish costing 0.24
    brave = 0.35                   # how much of that is left when the fish is nearly lost
    sign = 1                       # -1: stay clear of them
    marks = False                  # targets may also just stand there until they land
    drops = False                  # everything that shows up here falls, so don't wait to see it move
    needs_fish = False             # a hit only counts with the fish in the bar too
    often = 0.6                    # new ones per second, until it was measured

    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.tracker, self.steerer, self.landed = Tracker(drops=self.drops), Steerer(), []
        self.now, self.aim, self.seen, self.first, self.known, self.leaving = 0.0, None, 0, None, False, False

    def spots(self, image, s):
        """[(x on the track, lowest edge)] of what is in the area now."""
        raise NotImplementedError

    def count(self, hit, x, reel, bar, stats):
        """One target landed."""

    def read_area(self, image, s, now):
        self.now = now
        self.first = now if self.first is None else self.first
        spots = [(x, y) for x, y in self.spots(image, s) if -0.02 <= x <= 1.02]
        self.landed += self.tracker.update(spots, now)

    def value(self):
        """What a hit is worth now. A nearly lost fish comes first."""
        p = 0.35 if self.progress is None else self.progress
        return self.worth * min(1.0, max(self.brave, (p - 0.05) / 0.22))

    def fear(self):
        """The closer the fish is to getting away, the more every moment off it counts."""
        return 1.0 if self.progress is None else 1 + self.FEAR * min(1.0, max(0.0, (0.22 - self.progress) / 0.15))

    FEAR = 2.0

    def target(self, reel, bar, now, stats):
        self.fish = reel.fish
        fine = not self.needs_fish or reel.left <= reel.fish <= reel.right
        under = lambda x: abs(x - bar.pos) <= bar.width / 2 and fine
        for t in self.tracker.things:      # it doesn't touch the bar for just one instant
            if self.tracker.falls(t) and self.tracker.eta(t, now) < 0.025:
                t.hit = t.hit or under(self.tracker.place(t))
        for x, t in self.landed:
            self.count(t.hit or under(x), x, reel, bar, stats)
        self.seen += len(self.landed)
        self.landed = []
        self.coming = self.tracker.coming(now, self.marks)
        return reel.fish

    def follow_fish(self):
        """False when the fish comes along by itself."""
        return True

    def reach(self, s):
        """True if it may leave the fish for a moment."""
        return s.get("reach", "all") == "all"

    def steer(self, hold, target, reel, bar, now, stats):
        self.leaving = False
        if self.first is None or bar.pos is None or getattr(bar, "locked", False) or bar.width >= 0.96:
            return hold
        model = getattr(bar, "model", None)
        if model is not None and not model["fit"]:
            if not self.coming:
                return hold                # how the bar moves isn't known yet, so only leave the usual way for a target
        push, fall, delay = (model[k] for k in ("push", "fall", "delay")) if model else self.by_hand()
        pos, vel = bar.ahead(now) if model else (bar.pos + bar.vel * delay, bar.vel)
        s, worth = self.settings(), self.value()
        targets = [(x, max(0.0, eta - delay), unsure, self.sign) for x, eta, unsure in self.coming]
        watched = max(1.0, now - self.first)
        often = (self.often * 6 + self.tracker.total) / (6 + watched) if self.sign > 0 else 0.0
        held = self.steerer.choose(pos, vel, bar.width, push, fall, reel.fish if self.follow_fish() else None, targets,
                                   worth=worth, rate=0.24 * self.fear(), often=min(2.0, often), notice=self.tracker.notice - delay,
                                   needs_fish=self.needs_fish or not self.reach(s))
        self.leaving = True
        if abs(self.steerer.gain) < 8e-4 * max(worth, 0.3):       # it makes no difference, so don't press for nothing
            return self.was if self.was is not None else held
        self.was = held
        return held

    was = None

    def by_hand(self):
        """Without self-tuning: the bar's speed follows from the crossing time."""
        s = self.settings()
        push = min(9.0, max(0.4, 4 / (s["cross_time"] / 1000) ** 2)) if "cross_time" in s else DEFAULTS["push"]
        return push, push, s["game_delay"] / 1000

    def act(self, ctx, bar, now):
        super().act(ctx, bar, now)
        if not self.known:                 # what earlier reels showed about how fast they fall and how long marks stay
            self.known = True
            self.tracker.recall(ctx.learned(self.mode.id).get("targets"))

    def finish(self, ctx, seconds):
        self.sightings = self.seen         # colours that nothing ever lands in are the wrong ones
        super().finish(ctx, seconds)
        if self.seen >= 3:
            ctx.learn(self.mode.id, {"targets": self.tracker.memory()})

    def live(self):
        shown = [{"x": round(x, 3), "y": round(min(1, max(0, 1 - eta / 1.2)), 3), "aim": i == 0} for i, (x, eta, _) in enumerate(self.coming[:8])]
        return {"notes": shown}

    coming = ()
