"""Rods that drop things to catch, or to stay away from, while reeling."""
from ..harpoons import MarkTracker, best_target
from ..learn import learn_items
from ..schema import ColorDef, RegionDef, Setting as S
from ._areas import AreaReeler
from ..vision import find_notes
from .base import COLOURS, REEL_REGION, SHAKE_REGION, FishingMode, fishing_settings


class CollectReeler(AreaReeler):
    area, teaches, teacher = "notes_area", ("item",), learn_items

    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.thing = mode.thing
        self.tracker, self.gone = MarkTracker(), []

    def read_area(self, image, s, now):
        xs = [self.to_track(b.x) for b in find_notes(image, self.colours(s, "item", "item_alt"), s["tolerance"])]
        self.sightings += len(xs)
        self.gone += self.tracker.update([x for x in xs if 0 <= x <= 1], now)

    def target(self, reel, bar, now, stats):
        for x in self.gone:
            touched = abs(x - bar.pos) <= bar.width / 2
            stats["good" if touched != self.mode.avoid else "bad"] += 1
        self.gone = []
        return best_target(reel.fish, self.tracker.marks, bar.width, self.settings()["fish_margin"] / 100, now, self.mode.avoid)

    def live(self):
        return {"marks": [round(m[0], 3) for m in self.tracker.marks[:40]]}


class CollectMode(FishingMode):
    avoid = False
    thing = "items"
    accent = "coral"
    icon = "gift"
    reeler = CollectReeler
    simulation = {"items": True, "width": 0.45}
    settings = fishing_settings(damping=160) + [
        S("fish_margin", "Fish safety", "How far the fish must stay from the bar's edges. Lower reaches more items, higher is safer for the fish.",
          "number", 30, "Items", 10, 100, 1, "%"),
    ]
    regions = [REEL_REGION, RegionDef("notes_area", "Items area", "From where the items appear down to the top edge of the reel bar.",
                                      (0.3010, 0.4500, 0.6990, 0.8360)), SHAKE_REGION]
    colours = COLOURS[:3] + [ColorDef("item", "Item", "The main colour of the items. Learned by itself.", None, required=False),
                             ColorDef("item_alt", "Second item colour", "Only when items come in two colours.", None, required=False)] + COLOURS[3:]
    stats = FishingMode.stats + (("good", "Items caught"), ("bad", "Items missed"))


def collect(id, name, order, thing, text, **more):
    return CollectMode(id=id, name=name, order=order, thing=thing, best_for=(f"{name}" if "Rod" in name else f"{name} rod",),
                       summary=f"Catches the {thing}.", description=text,
                       notice=f"Experimental. It learns what the {thing} look like during your first catches.", **more)


MODES = [
    collect("candy_cane", "Candy Cane-Clobber", 60, "candy cane pieces",
            "Keeps the fish on the bar to charge the axe. When the axe breaks, it steers the bar over the pieces to repair it, without letting go of the fish.", icon="candy"),
    collect("starshell", "Starshell Rod", 61, "shells", "Steers the bar under the shells while keeping the fish inside.", icon="shell"),
    collect("santas_miracle", "Santa's Miracle", 62, "presents", "Steers the bar under the presents while keeping the fish inside."),
    collect("fruitline", "Fruitline", 63, "fruit", "Steers the bar under the fruit while keeping the fish inside.", icon="apple"),
    collect("igneous_rupturer", "Igneous Rupturer", 64, "rocks", "Steers the bar over the rocks for extra progress while keeping the fish inside.", icon="mountain"),
    CollectMode(id="meteoric", name="Meteoric Rod", order=65, thing="falling rocks", avoid=True, icon="flame", accent="rose",
                best_for=("Meteoric Rod",), summary="Stays clear of the rock.",
                description="Follows the fish, but moves the bar out of the way of the falling rock whenever the fish allows it.",
                notice="Experimental. It learns what the rock looks like during your first catches.",
                simulation={"items": True, "width": 0.30, "rocks": True},
                stats=FishingMode.stats + (("good", "Rocks avoided"), ("bad", "Rocks hit"))),
]
