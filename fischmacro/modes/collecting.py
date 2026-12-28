"""Rods that drop things to catch, or to stay away from, while reeling."""
from ..learn import Watcher, learn_items
from ..schema import ColorDef, RegionDef, rgb
from ._targets import TargetReeler, reach_setting
from ..vision import find_notes
from .base import COLOURS, REEL_REGION, SHAKE_REGION, FishingMode, fishing_settings


class CollectReeler(TargetReeler):
    area, teaches, teacher = "notes_area", ("item",), learn_items
    also = ("item_alt", "more", "looks")
    marks = True                   # some may lie there instead of falling
    KEEP_WATCHING = 4              # catches during which it looks out for more colours

    def __init__(self, mode, settings):
        super().__init__(mode, settings)
        self.thing = mode.thing
        if mode.avoid:
            self.sign, self.worth = -1, 0.3

    more = ()

    def spots(self, image, s):
        colours = [*self.colours(s, "item", "item_alt"), *map(rgb, self.more)]
        return [(self.to_track(b.x), b.y + b.h / 2) for b in find_notes(image, colours, s["tolerance"])]

    def act(self, ctx, bar, now):
        if not self.known:
            known = ctx.learned(self.mode.id)
            self.more = [c for c in known.get("more") or [] if rgb(c)]
            if self.watcher is None and self.settings()["auto_find"] and known.get("item") and known.get("looks", 0) < self.KEEP_WATCHING:
                self.watcher = Watcher()
        super().act(ctx, bar, now)

    def keep(self, ctx, found):
        """Colours add up: a presents rod may drop its blue ones only later."""
        if not found:
            return False
        known = ctx.learned(self.mode.id)
        have = [c for c in (known.get("item"), known.get("item_alt"), *(known.get("more") or [])) if c]
        near = lambda a, b: max(abs(x - y) for x, y in zip(rgb(a), rgb(b))) < 30
        new = [c for c in (found.get("item"), found.get("item_alt"), *found.get("more", ())) if c and not any(near(c, h) for h in have)]
        if have and "more" not in found:
            return False                   # only what falls may be added to something already known
        self.watcher.found = {}
        if new:
            every = (have + new)[:8]
            ctx.learn(self.mode.id, {"item": every[0], **({"item_alt": every[1]} if len(every) > 1 else {}), "more": every[2:]})
            self.more = every[2:]
            ctx.log("success", f"Learned what the {self.thing} look like: {', '.join(new)}.")
        return True

    def finish(self, ctx, seconds):
        super().finish(ctx, seconds)
        known = ctx.learned(self.mode.id)
        if known.get("item") and seconds > 4 and known.get("looks", 0) < self.KEEP_WATCHING:
            ctx.learn(self.mode.id, {"looks": known.get("looks", 0) + 1})

    def count(self, hit, x, reel, bar, stats):
        stats["good" if hit != self.mode.avoid else "bad"] += 1


class CollectMode(FishingMode):
    avoid = False
    thing = "items"
    accent = "coral"
    icon = "gift"
    reeler = CollectReeler
    simulation = {"items": True, "width": 0.45}
    settings = fishing_settings(damping=160) + [reach_setting("items", "Items")]
    regions = [REEL_REGION, RegionDef("notes_area", "Items area", "From where the items appear down to the top edge of the reel bar.",
                                      (0.3010, 0.2600, 0.6990, 0.8360)), SHAKE_REGION]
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
