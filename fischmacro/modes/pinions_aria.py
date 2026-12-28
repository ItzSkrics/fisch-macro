"""Pinion's Aria Mode: the rod drops musical notes that must be caught with the bar while reeling."""
from ..learn import learn_notes
from ..schema import ColorDef, RegionDef, Setting as S, rgb
from ..vision import find_notes
from ._targets import TargetReeler, reach_setting
from .base import COLOURS, REEL_REGION, SHAKE_REGION, FishingMode, fishing_settings


# As measured on video of the real rod: lilac at the top, light blue at the bottom. Used until your own were learned.
USUAL = ((200, 200, 240), (189, 204, 241))


class AriaReeler(TargetReeler):
    area, teaches, teacher, thing = "notes_area", ("note",), learn_notes, "notes"
    drops = True
    brave = 0.25                   # a missed note costs progress itself, so giving up on them doesn't save the fish
    guesses = True                 # works from the first note on, before anything was learned

    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.streak = 0
        self.resonance = False

    def spots(self, image, s):
        colours = self.colours(s, "note", "note_alt")
        if s["note"]:
            blobs = find_notes(image, colours, s["tolerance"])
        else:
            blobs = find_notes(image, USUAL, max(28, s["tolerance"]), min_width=0.02, max_width=0.10)
        return [(self.to_track(b.x), b.y + b.h / 2) for b in blobs]

    def count(self, hit, x, reel, bar, stats):
        if hit:
            self.streak += 1
            stats["notes_caught"] += 1
        else:
            self.streak, self.resonance = 0, False
            stats["notes_missed"] += 1

    def keep(self, ctx, found):
        """The usual colours already find the notes: never swap them for something else that moved."""
        if found and not self.settings()["note"] and self.tracker.fell >= 2:
            near = min(max(abs(a - b) for a, b in zip(rgb(found["note"]), c)) for c in USUAL)
            if near > 30:
                self.watcher.found = {}
                return False
        return super().keep(ctx, found)

    def target(self, reel, bar, now, stats):
        s = self.settings()
        target = super().target(reel, bar, now, stats)
        stats["streak"] = self.streak
        stats["best_streak"] = max(stats["best_streak"], self.streak)
        self.resonance = bool(s["resonance"]) and (self.resonance or self.streak >= s["resonance_after"])
        return target

    def follow_fish(self):
        return not self.resonance

    def live(self):
        return {**super().live(), "streak": self.streak, "resonance": self.resonance}


class PinionsAriaMode(FishingMode):
    id = "pinions_aria"
    order = 20
    name = "Pinion's Aria"
    icon = "music"
    accent = "violet"
    summary = "For the Pinion's Aria rod and its falling notes."
    description = "Follows the fish and every falling note at once. It works out when each note lands, plans two seconds ahead, and leaves the fish only as long as a note needs. After enough catches in a row it switches to Resonance and only follows notes."
    simulation = {"aria": True}
    best_for = ("Pinion's Aria rod", "No-miss quests and mastery")
    # The rod doubles bar movement speed, so it needs more braking and a quicker reaction.
    settings = fishing_settings(damping=200) + [
        reach_setting("notes", "Notes"),
        S("cross_time", "Bar crossing time", "How long your bar needs from one end of the track to the other. A higher value makes it leave for notes earlier.",
          "number", 1100, "Notes", 200, 4000, 50, "ms", when=("auto_tune", False)),
        S("resonance", "Use Resonance", "During Resonance the fish follows your bar, so the macro aims only at notes. Turn off if it loses fish after a long streak.",
          "toggle", True, "Resonance"),
        S("resonance_after", "Resonance starts after", "Notes caught in a row before Resonance starts.",
          "number", 7, "Resonance", 1, 30, 1, "notes", when=("resonance", True)),
    ]
    regions = [REEL_REGION, RegionDef("notes_area", "Notes area", "From where notes appear down to the top edge of the reel bar.",
                                      (0.3010, 0.2600, 0.6990, 0.8360)), SHAKE_REGION]
    colours = COLOURS[:3] + [
        ColorDef("note", "Note", "The main colour of a falling note. Pick the solid part, not the glow.", None),
        ColorDef("note_alt", "Second note colour", "Only needed if notes come in two colours.", None, required=False),
    ] + COLOURS[3:]
    stats = FishingMode.stats + (("notes_caught", "Notes caught"), ("notes_missed", "Notes missed"),
                                 ("streak", "Streak"), ("best_streak", "Best streak"))
    reeler = AriaReeler


MODE = PinionsAriaMode()
