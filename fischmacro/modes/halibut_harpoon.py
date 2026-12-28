"""Halibut Harpoon Mode: volleys of harpoons land on marked spots; each counts if the bar covers it and the fish."""
from ..harpoons import find_marks
from ..learn import learn_marks
from ..schema import ColorDef, RegionDef
from ._targets import TargetReeler
from .base import COLOURS, REEL_REGION, SHAKE_REGION, FishingMode, fishing_settings


class HarpoonReeler(TargetReeler):
    area, teaches, teacher, thing = "marks_area", ("mark",), learn_marks, "harpoon marks"
    marks, needs_fish = True, True
    worth, often = 0.08, 0.0       # each one is worth little, but there are many

    def spots(self, image, s):
        return [(self.to_track(x), 0.5) for x in find_marks(image, self.colours(s, "mark"), s["tolerance"])]

    def value(self):
        return self.worth

    def count(self, hit, x, reel, bar, stats):
        stats["covered" if hit else "uncovered"] += 1

    def live(self):
        return {"marks": [round(t.x, 3) for t in self.tracker.things[:40]]}


class HalibutHarpoonMode(FishingMode):
    id = "halibut_harpoon"
    order = 40
    name = "Halibut Harpoon"
    icon = "anchor"
    accent = "coral"
    summary = "For the Halibut Harpoon in rod mode."
    description = "Keeps the fish inside your bar, and moves along so that each harpoon that can be reached lands on it too. It learns how long the marks stand there before their harpoon comes. Use it with the rod, not the harpoon gun."
    notice = "Experimental. Not checked in the real game yet. It learns the harpoon marks during your first catches."
    best_for = ("Halibut Harpoon rod", "The 15-harpoon weight bonus")
    simulation = {"harpoons": True, "width": 0.40}
    settings = fishing_settings(damping=160)
    regions = [REEL_REGION, RegionDef("marks_area", "Marks area", "Where the exclamation marks appear, from the left end of the reel bar to its right end.",
                                      (0.3010, 0.7400, 0.6990, 0.8380)), SHAKE_REGION]
    colours = COLOURS[:3] + [ColorDef("mark", "Exclamation mark", "The colour of the marks that show where harpoons land. Learned by itself.", None, required=False)] + COLOURS[3:]
    stats = FishingMode.stats + (("covered", "Harpoons covered"), ("uncovered", "Not covered"))
    reeler = HarpoonReeler


MODE = HalibutHarpoonMode()
