"""Pinion's Aria Mode: the rod drops musical notes that must be caught with the bar while reeling."""
from ..learn import learn_notes
from ..notes import NoteTracker, plan
from ..schema import ColorDef, RegionDef, Setting as S
from ..vision import find_notes
from ._areas import AreaReeler
from .base import COLOURS, REEL_REGION, SHAKE_REGION, FishingMode, fishing_settings


class AriaReeler(AreaReeler):
    area, teaches, teacher, thing = "notes_area", ("note",), learn_notes, "notes"

    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.tracker, self.landed = NoteTracker(), []
        self.streak = 0
        self.resonance = False
        self.going_for = None
        self.now = 0.0

    def read_area(self, image, s, now):
        blobs = find_notes(image, self.colours(s, "note", "note_alt"), s["tolerance"])
        for b in blobs:
            b.x = self.to_track(b.x)
            b.y += b.h / 2
        self.sightings += len(blobs)
        self.landed = self.tracker.update([b for b in blobs if -0.02 <= b.x <= 1.02], now)
        self.now = now

    def target(self, reel, bar, now, stats):
        s = self.settings()
        for note in self.landed:
            if abs(note.x - bar.pos) <= bar.width / 2:
                self.streak += 1
                stats["notes_caught"] += 1
            else:
                self.streak, self.resonance = 0, False
                stats["notes_missed"] += 1
        self.landed = []
        stats["streak"] = self.streak
        stats["best_streak"] = max(stats["best_streak"], self.streak)
        if s["resonance"] and self.streak >= s["resonance_after"]:
            self.resonance = True
        elif not s["resonance"]:
            self.resonance = False

        coming = self.tracker.upcoming(now)
        # Where the bar will be once it has braked: it can't turn around instantly.
        cross = bar.cross_time if s["auto_tune"] else s["cross_time"] / 1000
        target, self.going_for = plan(
            reel.fish, bar.rest(now), bar.width, [(n.x, self.tracker.eta(n, now)) for n in coming],
            margin=s["note_margin"] / 100, cross_time=cross, lead=s["note_lead"] / 1000,
            priority=s["note_priority"], resonance=self.resonance,
            # A miss costs a tenth. Being away from the fish for a whole crossing costs more, which a nearly lost fish can't take.
            far=0.3 if self.progress is not None and self.progress < 0.35 else 9)
        return target

    def live(self):
        coming = self.tracker.upcoming(self.now)
        return {"notes": [{"x": round(n.x, 3), "y": round(min(1, n.y), 3), "aim": i == self.going_for}
                          for i, n in enumerate(coming[:6])],
                "streak": self.streak, "resonance": self.resonance}


class PinionsAriaMode(FishingMode):
    id = "pinions_aria"
    order = 20
    name = "Pinion's Aria"
    icon = "music"
    accent = "violet"
    summary = "For the Pinion's Aria rod and its falling notes."
    description = "Tracks the fish and the notes together. The bar leaves the fish as late as it can, catches the note, and goes back. After enough catches in a row it switches to Resonance and only follows notes."
    simulation = {"aria": True}
    best_for = ("Pinion's Aria rod", "No-miss quests and mastery")
    # The rod doubles bar movement speed, so it needs more braking and a quicker reaction.
    settings = fishing_settings(damping=200) + [
        S("note_priority", "When a note and the fish are apart", "Catch notes leaves the fish for a moment. Stay on fish only takes notes that fit in the bar together with the fish.",
          "choice", "notes", "Notes", options=(("notes", "Catch notes"), ("fish", "Stay on fish"))),
        S("cross_time", "Bar crossing time", "How long your bar needs from one end of the track to the other. A higher value makes it leave for notes earlier.",
          "number", 1100, "Notes", 200, 4000, 50, "ms", when=("auto_tune", False)),
        S("note_lead", "Early arrival", "Extra time to be in place before a note lands. Raise it if notes are missed by a hair.",
          "number", 250, "Notes", 0, 1000, 10, "ms"),
        S("note_margin", "Edge safety", "Keeps notes and fish away from the bar's edges, as a share of the bar.",
          "number", 30, "Notes", 0, 60, 1, "%"),
        S("resonance", "Use Resonance", "During Resonance the fish follows your bar, so the macro aims only at notes. Turn off if it loses fish after a long streak.",
          "toggle", True, "Resonance"),
        S("resonance_after", "Resonance starts after", "Notes caught in a row before Resonance starts.",
          "number", 7, "Resonance", 1, 30, 1, "notes", when=("resonance", True)),
    ]
    regions = [REEL_REGION, RegionDef("notes_area", "Notes area", "From where notes appear down to the top edge of the reel bar.",
                                      (0.3010, 0.4500, 0.6990, 0.8360)), SHAKE_REGION]
    colours = COLOURS[:3] + [
        ColorDef("note", "Note", "The main colour of a falling note. Pick the solid part, not the glow.", None),
        ColorDef("note_alt", "Second note colour", "Only needed if notes come in two colours.", None, required=False),
    ] + COLOURS[3:]
    stats = FishingMode.stats + (("notes_caught", "Notes caught"), ("notes_missed", "Notes missed"),
                                 ("streak", "Streak"), ("best_streak", "Best streak"))
    reeler = AriaReeler


MODE = PinionsAriaMode()
