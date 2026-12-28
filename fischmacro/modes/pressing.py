"""Rods whose ability is fired with a button while reeling. No timing on screen to read: it presses when it's ready."""
from ..schema import Setting as S
from .base import FishingMode, Reeler, fishing_settings


class PressReeler(Reeler):
    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.started = self.last = None

    def act(self, ctx, bar, now):
        s = self.settings()
        if self.started is None:
            self.started = now if self.fresh else now - 60
        safe = bar.pos is not None and abs(self.fish - bar.pos) < bar.width * 0.4
        due = now - self.started >= s["first_press"] and (self.last is None or now - self.last >= s["press_every"])
        if due and safe:                   # the tap takes a moment, so not while the fish is slipping away
            self.last = now
            ctx.stats["presses"] += 1
            ctx.tap(s["ability_button"])

    def target(self, reel, bar, now, stats):
        self.fish = reel.fish
        return reel.fish


def press_settings(first, every, why):
    return fishing_settings() + [
        S("ability_button", "Ability button", "Must match Special Action in Fisch's settings. Shift can also toggle Roblox's shift lock.",
          "choice", "right", "Ability", options=(("right", "Right click"), ("Shift", "Shift"))),
        S("first_press", "First press after", "Seconds into the reel before the first press.", "number", first, "Ability", 1.2, 30, 0.1, "s"),
        S("press_every", "Press again every", why, "number", every, "Ability", 0.5, 60, 0.5, "s"),
    ]


class PressMode(FishingMode):
    accent = "teal"
    icon = "zap"
    reeler = PressReeler
    simulation = {"ability": True, "width": 0.40}
    stats = FishingMode.stats + (("presses", "Ability used"),)
    notice = "Experimental. The timing comes from the wiki and hasn't been checked in the real game yet."


MODES = [
    PressMode(id="xorcist", name="xorcist", order=70, best_for=("xorcist rod",), summary="Spends your Static at the right moments.",
              description="Follows the fish and uses 25% Static for a burst of progress speed as soon as enough has built up.",
              settings=press_settings(2.0, 10.5, "Static grows by 2.5% per second and a press spends 25%, so about every 10 seconds.")),
    PressMode(id="dutchmans_rod", name="Dutchman's Rod", order=71, icon="ghost", best_for=("Dutchman's Rod",), summary="Launches your stored ghost fish.",
              description="Follows the fish and fires Spectral Barrage while you have fish stored. Pressing without any stored does nothing.",
              settings=press_settings(1.6, 2.5, "One stored fish is launched per press. You can store up to 5.")),
]
