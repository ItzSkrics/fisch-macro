"""Rods that reward how you click: many quick clicks, or long holds."""
import numpy as np

from ..schema import Setting as S
from .base import FishingMode, Reeler, fishing_settings


class RapidReeler(Reeler):
    """Every press and every release pays while the fish is on the bar, so never leave the button alone."""

    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.held, self.changed = False, -9.0

    def steer(self, hold, target, reel, bar, now, stats):
        pace = self.settings()["click_pace"] / 1000
        on = reel.left < reel.fish < reel.right
        since = now - self.changed
        if hold == self.held and on and since >= pace * 1.6:
            hold = not hold                # a short opposite tap; the steering corrects for it
        elif hold != self.held and since < pace * 0.8:
            hold = self.held
        if hold != self.held:
            self.held, self.changed = hold, now
            stats["clicks"] += on
        return hold


class HoldReeler(Reeler):
    """Something is released after each long enough hold. Plans holds that swing the bar around the fish."""

    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.held, self.changed, self.until = False, -9.0, None

    def _set(self, held, now):
        if held != self.held:
            self.held, self.changed = held, now
        return held

    def _swing(self, bar, target, wait, length, now):
        """Largest distance from the target when it waits, holds for `length`, then lets go."""
        m = bar.model
        pos, vel = bar.ahead(now)
        half, worst = bar.width / 2, 0.0
        for a, span in ((-m["fall"], wait), (m["push"], length), (-m["fall"], None)):
            span = max(0.0, vel / m["fall"]) if span is None else span
            for _ in range(max(1, int(span / 0.03))):
                dt = span / max(1, int(span / 0.03))
                pos += vel * dt + a * dt * dt / 2
                vel += a * dt
                if not half <= pos <= 1 - half:
                    pos, vel = min(max(pos, half), 1 - half), 0.0
                worst = max(worst, abs(pos - target))
        return worst

    def steer(self, hold, target, reel, bar, now, stats):
        s = self.settings()
        length = s["hold_time"] / 1000
        if not hasattr(bar, "model") or bar.locked:
            return self._set(hold, now)
        half = bar.width / 2
        if self.until:
            slipping = reel.fish < bar.pos - half * 0.92
            if now < self.until and not slipping:
                return True
            stats["holds"] += now >= self.until
            self.until = None
            return self._set(False, now)
        if self.held:
            return self._set(hold, now)
        waits = np.arange(0, 0.36, 0.04)
        costs = [self._swing(bar, target, w, length + 0.03, now) for w in waits]
        best = int(np.argmin(costs))
        if costs[best] <= half * 0.86:
            if best == 0:
                self.until = now + length + 0.03
                return self._set(True, now)
            return False                   # a better moment is coming: keep falling towards it
        return self._set(hold, now)        # no room for a long hold here, so just stay on the fish


RAPID = FishingMode(
    id="requiem", name="Requiem", order=80, icon="click", accent="violet", best_for=("Requiem rod",), summary="Clicks as fast as it helps.",
    description="Every press and release counts for this rod while the fish is on the bar. It keeps clicking quickly in a rhythm that still holds the bar on the fish.",
    notice="Experimental. Not checked in the real game yet.", reeler=RapidReeler, simulation={"clicks": True},
    settings=fishing_settings() + [S("click_pace", "Click pace", "Time between a press and a release. Lower clicks faster; too low and the game misses clicks.",
                                     "number", 35, "Clicking", 20, 200, 1, "ms")],
    stats=FishingMode.stats + (("clicks", "Clicks on the fish"),))


def holding(id, name, order, hold, text, why, **more):
    return FishingMode(id=id, name=name, order=order, best_for=(f"{name} rod",), description=text, reeler=HoldReeler,
                       notice="Experimental. Not checked in the real game yet.", simulation={"holds": 0.5, "width": 0.50},
                       settings=fishing_settings(auto_tune=True) + [S("hold_time", "Hold time", why, "number", hold, "Holding", 200, 3500, 10, "ms")],
                       stats=FishingMode.stats + (("holds", "Full holds"),), **more)


MODES = [
    RAPID,
    holding("santas_wishkeeper", "Santa's Wishkeeper", 81, 550,
            "Holds just long enough to fill the sack with a present, then lets go so it lands on your bar. It swings around the fish and only does this when the fish allows it.",
            "A present is added after half a second of holding.", icon="gift", accent="rose", summary="Drops presents onto your bar."),
    holding("lemonade_serenade", "Lemonade Serenade", 82, 550,
            "Squeezes just long enough for a drop, then lets go so it lands on your bar. It swings around the fish and only does this when the fish allows it.",
            "A drop is added after about half a second of squeezing.", icon="citrus", accent="coral", summary="Drops lemonade onto your bar."),
    holding("cupids_bow", "Cupid's Bow", 83, 900,
            "Charges the meter with a long hold and lets go while the fish is on the bar.",
            "How long the meter needs to be nearly full. Adjust it until it lets go above 80%.", icon="heart", accent="rose", summary="Charges shots with long holds."),
    holding("maelstrom", "Maelstrom", 84, 900,
            "Charges the meter with a long hold and lets go while the fish is on the bar.",
            "How long the meter needs to be nearly full. Adjust it until it lets go above 80%.", icon="waves", accent="teal", summary="Charges with long holds."),
]
