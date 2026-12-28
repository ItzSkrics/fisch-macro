"""Oppressor Mode: the rod throws projectiles at the reel bar that must be parried."""
from ..parry import SpotTracker, Usual, find_spot
from ..schema import ColorDef, Setting as S, rgb
from .base import COLOURS, FishingMode, Reeler, fishing_settings


class OppressorReeler(Reeler):
    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.spots, self.usual = SpotTracker(), Usual()
        self.spot = None
        self.ended = None

    def read(self, image, now):
        s = self.settings()
        if self.look is not None:
            self.look.ignore = (self.spots.x, 0.022) if self.spots.active else None
        reel = super().read(image, now)
        self.spot = find_spot(image, reel, rgb(s["spot"]), rgb(s["glow"]), s["tolerance"], self.look,
                              self.usual if self.look is not None and not self.look.plain and not s["spot"] else None, self.spots.x)
        self.ended = self.spots.update(self.spot, now, bool(s["glow"]), s["glow_rise"] / 100) or self.ended
        return reel

    def target(self, reel, bar, now, stats):
        if self.ended:
            stats["parries" if self.ended == "pressed" else "unanswered"] += 1
            self.ended = None
        if not self.spots.active:
            return reel.fish
        # As close to the fish as possible while the bar still covers the landing spot.
        reach = bar.width / 2 * (1 - self.settings()["parry_margin"] / 100)
        return min(max(reel.fish, self.spots.x - reach), self.spots.x + reach)

    def act(self, ctx, bar, now):
        s, spot = self.settings(), self.spots
        if not (spot.active and spot.glowing and abs(bar.pos - spot.x) <= bar.width / 2 * 0.95):
            return
        if spot.pressed and (not s["parry_repeat"] or now - spot.last_press < 0.14):
            return
        spot.pressed += 1
        spot.last_press = now
        ctx.tap(s["parry_button"])

    def live(self):
        if not self.spots.active:
            return {}
        return {"spot": {"x": round(self.spots.x, 3), "w": round(self.spot.w if self.spot else 0.04, 3), "glow": self.spots.glowing}}


class OppressorMode(FishingMode):
    id = "oppressor"
    order = 30
    name = "Oppressor"
    icon = "swords"
    accent = "teal"
    summary = "For the Oppressor rod and its projectile parries."
    description = "Keeps your bar on the fish, moves it over the landing spot when a projectile comes, and parries when the spot glows. It handles the second parry the same way."
    notice = "Experimental. Spot detection hasn't been checked in the real game yet. It finds the landing spot by itself, without picking a colour."
    best_for = ("Oppressor rod", "The 75-parry quest and no-miss catches")
    simulation = {"parry": True}
    settings = fishing_settings(damping=160) + [
        S("parry_button", "Parry button", "Must match Special Action in Fisch's settings. Shift can also toggle Roblox's shift lock.",
          "choice", "right", "Parry", options=(("right", "Right click"), ("Shift", "Shift"))),
        S("glow_rise", "Glow sensitivity", "How much brighter the spot must get before it counts as glowing. Lower it if parries come late or never, raise it if they come too early. Not used once you pick a glow colour.",
          "number", 18, "Parry", 5, 100, 1, "%"),
        S("parry_repeat", "Press again while glowing", "Presses once more if the spot is still glowing after a parry press.",
          "toggle", True, "Parry"),
        S("parry_margin", "Edge safety", "Keeps the landing spot away from the bar's edges, as a share of the bar.",
          "number", 30, "Parry", 0, 60, 1, "%"),
    ]
    colours = COLOURS[:3] + [
        ColorDef("spot", "Landing spot", "Only needed if automatic detection picks the wrong thing.", None, required=False),
        ColorDef("glow", "Glowing spot", "Only needed if parries come at the wrong time.", None, required=False),
    ] + COLOURS[3:]
    stats = FishingMode.stats + (("parries", "Parries pressed"), ("unanswered", "Spots not pressed"))
    reeler = OppressorReeler


MODE = OppressorMode()
