"""Tranquility Mode: the reel is a four-lane music game instead of a bar."""
from ..lanes import find_rings
from ..schema import Setting as S
from .base import FishingMode, fishing_settings


def appears(ctx, mode, memory):
    """Called again and again while waiting for a bite."""
    if ctx.now() < memory.get("next", 0):
        return None
    memory["next"] = ctx.now() + 0.08
    width, height = ctx.backend.size()
    return find_rings(ctx.grab([0.0, 0.0, 1.0, 1.0]), width / height)


def play(ctx, mode, rings):
    ctx.phase("Playing the notes")
    area, began = rings.area(), ctx.now()
    pressed, lit = 0, {}
    while True:
        s = ctx.settings()
        image = ctx.grab(area)
        now = ctx.now()
        if not rings.showing(image, now):
            break
        due = rings.due(image, now, s["press_early"] / 1000 + 0.008)
        if due:
            ctx.keys([s[f"lane_{i + 1}"] for i in due])
            pressed += len(due)
            ctx.stats["notes"] += len(due)
        lit.update({i: now for i in due})
        ctx.live({"lanes": True, "due": [i for i, t in lit.items() if now - t < 0.15]})      # long enough to be seen
        ctx.sleep(0.002)
    ctx.live(None)
    ctx.trace(f"music {ctx.now() - began:.1f}s, {pressed} notes, speed {rings.speed or 0:.2f}, line {rings.line:.3f}")


KEYS = [S(f"lane_{i + 1}", f"Lane {i + 1} key", "Must match the key in Fisch's settings.", "key", k, "Music game") for i, k in enumerate("DFJK")]

MODE = FishingMode(
    id="tranquility", name="Tranquility Rod", order=55, icon="piano", accent="violet", best_for=("Tranquility Rod",),
    summary="Plays the four-lane music game.",
    description="This rod replaces the reel with a music game. The macro finds the four rings, reads the falling notes and presses their keys in time. If a normal reel shows up instead, it plays that.",
    notice="Built from real pictures of the music game. The four keys below must match Menu, Preferences, Rhythm Game Keybinds in Fisch.", simulation={"lanes": True},
    settings=[s for s in fishing_settings() if s.key != "skin"] + KEYS + [
        S("press_early", "Press early by", "Makes up for the game's reaction time. Raise it if your hits come late.", "number", 40, "Music game", 0, 200, 5, "ms")],
    stats=FishingMode.stats + (("notes", "Notes played"),), appears=appears, play=play)
