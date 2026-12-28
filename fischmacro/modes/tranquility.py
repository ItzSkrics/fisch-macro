"""Tranquility Mode: the reel is a four-lane music game instead of a bar."""
import numpy as np

from ..lanes import learn_lanes
from ..learn import Watcher
from ..schema import Setting as S
from .base import FishingMode, fishing_settings

BOX = [0.22, 0.05, 0.78, 0.97]             # where the music game can be


def appears(ctx, mode, memory):
    """Called again and again while waiting for a bite."""
    known = ctx.lanes
    if known and known.showing(ctx.grab(known.area(BOX))):
        return known
    watcher = memory.setdefault("watcher", Watcher())
    end = ctx.now() + 0.2
    while ctx.now() < end and not (known and known.showing(ctx.grab(known.area(BOX)))):
        watcher.add(ctx.grab(BOX), ctx.now())
        if len(watcher.frames) > 1 and (np.abs(watcher.frames[-1].astype(np.int16) - watcher.frames[-2]).max(axis=2) > 40).mean() > 0.2:
            watcher.frames, watcher.times = watcher.frames[-1:], watcher.times[-1:]      # the game just opened: forget the scenery
        ctx.sleep(0.01)
    if len(watcher.frames) < 26 or ctx.now() < memory.get("next", 0):
        return None
    memory["next"] = ctx.now() + 0.6
    watcher.frames, watcher.times = watcher.frames[-60:], watcher.times[-60:]
    lanes = learn_lanes(watcher.frames, watcher.times)
    if lanes and not memory.get("told"):
        memory["told"] = True
        ctx.log("success", "Found the music lanes.")
    return lanes


def play(ctx, mode, lanes):
    ctx.phase("Playing the notes")
    ctx.lanes, looked = lanes, 0
    area = lanes.area(BOX)
    last_note = began = ctx.now()
    pressed, lit = 0, {}
    while True:
        s = ctx.settings()
        image = ctx.grab(area)
        now = ctx.now()
        waiting = 8 if not looked and lanes.showing(image) else 2.5      # songs can start with a pause
        if now - last_note > waiting:
            break
        due, seen = lanes.due(image, now, s["press_early"] / 1000 + 0.008)
        if seen:
            last_note = now
            if looked < 40:
                looked += 1
                lanes.remember(image)
        if due:
            keys = [s[f"lane_{i + 1}"] for i in due]
            ctx.keys(keys)
            pressed += len(keys)
            ctx.stats["notes"] += len(keys)
        lit.update({i: now for i in due})
        ctx.live({"lanes": True, "due": [i for i, t in lit.items() if now - t < 0.15]})      # long enough to be seen
        ctx.sleep(0.002)
    ctx.live(None)
    ctx.trace(f"music {ctx.now() - began:.1f}s, {pressed} notes, speed {lanes.speed:.2f}, line {lanes.line:.3f}")


KEYS = [S(f"lane_{i + 1}", f"Lane {i + 1} key", "Must match the key in Fisch's settings.", "key", k, "Music game") for i, k in enumerate("DFJK")]

MODE = FishingMode(
    id="tranquility", name="Tranquility Rod", order=55, icon="piano", accent="violet", best_for=("Tranquility Rod",),
    summary="Plays the four-lane music game.",
    description="This rod replaces the reel with a music game. The macro finds the four lanes, reads the notes and presses their keys in time. The first notes of the first song are spent on learning.",
    notice="Experimental. Not checked in the real game yet.", simulation={"lanes": True},
    settings=[x for x in fishing_settings() if x.group not in ("Automatic", "Reeling", "Detection")
              ] + [x for x in fishing_settings() if x.key in ("auto_find", "auto_tune", "tolerance", "reel_lost", "damping", "game_delay")] + KEYS + [
        S("press_early", "Press early by", "Makes up for the game's reaction time. Raise it if your hits come late.", "number", 40, "Music game", 0, 200, 5, "ms")],
    stats=(("casts", "Casts"), ("notes", "Notes played")), appears=appears, play=play)
