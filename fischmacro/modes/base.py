"""What a mode is, plus the settings every fishing mode shares."""
from __future__ import annotations
from ..schema import ColorDef, RegionDef, Setting as S
from ..vision import find_reel
from ..schema import rgb


def fishing_settings(**defaults):
    """Shared cast/shake/reel settings. Pass key=value to change a default for one mode."""
    items = [
        S("auto_find", "Find everything by itself", "Finds the reel bar on your screen and learns the colours, so calibration isn't needed. Turn off to use your own calibration.",
          "toggle", True, "Automatic"),
        S("auto_tune", "Tune reeling by itself", "Measures how your bar moves and how fast the game reacts, then keeps improving after every reel. Turn off to set Braking and Game delay yourself.",
          "toggle", True, "Automatic"),
        S("skin", "Skin", "How your reel bar looks. Automatic reads any skin by itself.", "skin", "auto", "Skin"),
        S("cast_hold", "Cast hold time", "How long the mouse is held before releasing the cast. Longer casts go further. Not used while Always perfect cast is on.",
          "number", 700, "Casting", 100, 3000, 10, "ms"),
        S("cast_settle", "Wait after cast", "Pause after releasing, so the bobber can land before looking for the SHAKE button. Not used when shaking with Enter.",
          "number", 900, "Casting", 0, 5000, 50, "ms"),
        S("recast_delay", "Wait before next cast", "Pause after a reel ends. Raise this if casts start while the catch message is still showing.",
          "number", 1500, "Casting", 0, 10000, 100, "ms"),
        S("shake_method", "Shake method", "Click finds the round SHAKE button and clicks only that. Navigation presses Enter every 20 ms instead, and needs Roblox UI navigation on (press \\ in game). Counts for every mode.",
          "choice", "click", "Shaking", options=(("click", "Click the prompt"), ("navigation", "Press Enter"))),
        S("shake_interval", "Shake interval", "How often it looks for the SHAKE button to click.",
          "number", 120, "Shaking", 20, 1000, 10, "ms", when=("shake_method", "click")),
        S("shake_ignore_static", "Ignore bright scenery", "Skips white things that were there before the cast. Only used when the round SHAKE button isn't recognised.",
          "toggle", True, "Shaking", when=("shake_method", "click")),
        S("bite_timeout", "Give up after", "Casts again if no fish bites within this time. Without a SHAKE button it already casts again sooner.",
          "number", 30, "Shaking", 5, 120, 1, "s"),
        S("damping", "Braking", "How early the bar slows down before its target. Raise it if the bar overshoots, lower it if it feels sluggish.",
          "number", 120, "Reeling", 0, 600, 5, "ms", when=("auto_tune", False)),
        S("game_delay", "Game delay", "How long the game takes to react to a click. Raise this on a laggy connection or low frame rate.",
          "number", 50, "Reeling", 0, 300, 5, "ms", when=("auto_tune", False)),
        S("reel_lost", "Reel finished after", "The reel counts as over once the bar has been gone for this long.",
          "number", 700, "Reeling", 200, 3000, 50, "ms"),
        S("max_failed", "Stop after failed casts", "Stops with an error after this many casts in a row with no bite, so it never runs broken for hours.",
          "number", 6, "Recovery", 1, 50, 1, "casts"),
        S("requip", "Re-equip rod after a failed cast", "Presses the rod's slot key after a failed cast. If the rod was already out this puts it away, and the next failure brings it back.",
          "toggle", False, "Recovery"),
        S("rod_slot", "Rod slot", "The hotbar key your rod is on.",
          "key", "1", "Recovery", when=("requip", True)),
        S("tolerance", "Colour tolerance", "How far a pixel may be from the picked colour and still count. Raise it if things aren't found, lower it if scenery is picked up.",
          "number", 20, "Detection", 0, 60, 1),
    ]
    unknown = set(defaults) - {s.key for s in items}
    if unknown:
        raise KeyError(f"No shared setting called {unknown}")
    from dataclasses import replace
    return [replace(s, default=defaults[s.key]) if s.key in defaults else s for s in items]


# Starting points measured on a real Fisch screenshot. Calibration replaces them.
REEL_REGION = RegionDef("reel", "Reel bar", "The strip the fish slides along. Keep it inside the bar, from its left end to its right end.",
                        (0.3010, 0.8410, 0.6990, 0.8750))
SHAKE_REGION = RegionDef("shake", "Shake area", "Where SHAKE prompts can appear. Leave out the hotbar and menus.",
                         (0.2150, 0.0900, 0.7850, 0.7400))
COLOURS = [
    ColorDef("fish", "Fish marker", "The thin upright line that moves on the reel bar.", "#434B5B"),
    ColorDef("bar", "Your bar", "The bar you control, while the fish is inside it.", "#F1F1F1"),
    ColorDef("bar_off", "Your bar, fish outside", "Only needed if your bar changes colour when the fish leaves it.", None, required=False),
    ColorDef("shake_colour", "Shake text", "The colour of the word SHAKE.", "#FFFFFF"),
]


class Reeler:
    """Reads one frame of the reel minigame and picks a target. Modes subclass this."""

    def __init__(self, mode, settings):
        self.mode, self.settings = mode, settings

    def region(self):
        """The part of the window to screenshot each frame."""
        return self.settings()["reel"]

    aspect = 16 / 9                # window width / height
    progress = None                # how far the catch is, 0 to 1, once it could be read
    look = None                    # learned at the start of each reel, see skins.py
    track = None                   # the latest picture of the track alone

    def read_track(self, strip, s):
        self.track = strip
        if self.look is not None:
            return self.look.read(strip)
        return find_reel(strip, rgb(s["fish"]), (rgb(s["bar"]), rgb(s["bar_off"])), s["tolerance"])

    def read(self, image, now):
        return self.read_track(image, self.settings())

    def target(self, reel, bar, now, stats):
        return reel.fish

    fresh = True                   # False when joining a reel that was already going

    def steer(self, hold, target, reel, bar, now, stats):
        """Last say over the left mouse button."""
        return hold

    def act(self, ctx, bar, now):
        """Extra input a mode wants to send this frame."""

    def final_progress(self, progress, now):
        """How far the catch was at the end, if the mode knows better than the last picture."""
        return progress

    def finish(self, ctx, seconds):
        """Called once when a reel is over."""

    def live(self):
        return {}


class FishingMode:
    id = name = summary = description = icon = ""
    accent = "blue"
    order = 100
    notice = ""                    # shown on the card and dashboard, e.g. for experimental modes
    simulation: dict = {}          # options for the simulator in Practice run
    best_for: tuple = ()
    settings: list = []
    regions: list = [REEL_REGION, SHAKE_REGION]
    colours: list = COLOURS
    stats: tuple = (("casts", "Casts"), ("caught", "Caught"), ("lost", "Lost"), ("on_fish", "On the fish"))
    reeler = Reeler

    # A mode may replace the reel minigame completely. appears() returns something true once it has started.
    appears = None                 # function(ctx, mode, memory: dict)
    play = None                    # function(ctx, mode, what appears() returned)

    def __init__(self, **changes):
        for key, value in changes.items():
            if not hasattr(type(self), key):
                raise AttributeError(f"Modes have no {key}")
            setattr(self, key, value)

    def defaults(self):
        return {d.key: (list(d.default) if isinstance(d, RegionDef) else d.default)
                for d in (*self.settings, *self.regions, *self.colours)}

    def definitions(self):
        return {d.key: d for d in (*self.settings, *self.regions, *self.colours)}

    def missing(self, values):
        if values.get("auto_find"):
            return []                      # learned during the first reels
        return [c.label for c in self.colours if c.required and not values.get(c.key)]

    def to_json(self):
        return {"id": self.id, "name": self.name, "summary": self.summary, "description": self.description,
                "icon": self.icon, "accent": self.accent, "notice": self.notice, "music": bool(self.play), "best_for": list(self.best_for),
                "stats": [list(s) for s in self.stats],
                "settings": [s.to_json() for s in self.settings],
                "regions": [r.to_json() for r in self.regions],
                "colours": [c.to_json() for c in self.colours]}
