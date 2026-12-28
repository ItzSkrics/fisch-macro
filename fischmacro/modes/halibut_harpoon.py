"""Halibut Harpoon Mode: volleys of harpoons land on marked spots; each counts if the bar covers it and the fish."""
from ..harpoons import MarkTracker, best_target, find_marks
from ..learn import learn_marks
from ..schema import ColorDef, RegionDef, Setting as S
from ._areas import AreaReeler
from .base import COLOURS, REEL_REGION, SHAKE_REGION, FishingMode, fishing_settings


class HarpoonReeler(AreaReeler):
    area, teaches, teacher, thing = "marks_area", ("mark",), learn_marks, "harpoon marks"

    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.tracker, self.landed, self.now = MarkTracker(), [], 0.0

    def read_area(self, image, s, now):
        self.now = now
        xs = [self.to_track(x) for x in find_marks(image, self.colours(s, "mark"), s["tolerance"])]
        self.sightings += len(xs)
        self.landed += self.tracker.update([x for x in xs if 0 <= x <= 1], now)

    def target(self, reel, bar, now, stats):
        for x in self.landed:
            covered = abs(x - bar.pos) <= bar.width / 2 and reel.left <= reel.fish <= reel.right
            stats["covered" if covered else "uncovered"] += 1
        self.landed = []
        return best_target(reel.fish, self.tracker.marks, bar.width, self.settings()["fish_margin"] / 100, now)

    def live(self):
        return {"marks": [round(m[0], 3) for m in self.tracker.marks[:40]]}


class HalibutHarpoonMode(FishingMode):
    id = "halibut_harpoon"
    order = 40
    name = "Halibut Harpoon"
    icon = "anchor"
    accent = "coral"
    summary = "For the Halibut Harpoon in rod mode."
    description = "Keeps the fish inside your bar at all times, and shifts the bar to where it also covers the most incoming harpoons. Use it with the rod, not the harpoon gun."
    notice = "Experimental. Not checked in the real game yet. It learns the harpoon marks during your first catches."
    best_for = ("Halibut Harpoon rod", "The 15-harpoon weight bonus")
    simulation = {"harpoons": True, "width": 0.40}
    settings = fishing_settings(damping=160) + [
        S("fish_margin", "Fish safety", "How far the fish must stay from the bar's edges. Lower covers more harpoons, higher is safer for the fish.",
          "number", 35, "Harpoons", 10, 100, 1, "%"),
    ]
    regions = [REEL_REGION, RegionDef("marks_area", "Marks area", "Where the exclamation marks appear, from the left end of the reel bar to its right end.",
                                      (0.3010, 0.7400, 0.6990, 0.8380)), SHAKE_REGION]
    colours = COLOURS[:3] + [ColorDef("mark", "Exclamation mark", "The colour of the marks that show where harpoons land. Learned by itself.", None, required=False)] + COLOURS[3:]
    stats = FishingMode.stats + (("covered", "Harpoons covered"), ("uncovered", "Not covered"))
    reeler = HarpoonReeler


MODE = HalibutHarpoonMode()
