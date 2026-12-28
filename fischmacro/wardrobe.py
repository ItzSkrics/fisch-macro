"""Skins that can be chosen: the ones known from the game, and every one the macro has met on this PC.

A skin is kept as a picture of the reel at its locked start, with the bar and the fish exactly in the middle. That is all
the readers in skins.py need, so a kept skin can be used before the next reel has shown itself, and in any mode.
"""
from __future__ import annotations

import re

import numpy as np

MOST_SKINS = 24
# Which reader to try first for the skins known from pictures of the game.
READERS = {"normal": ("shape", "colours"), "lullaby": ("shape",), "aria": ("shape",), "black_fairy": ("plate",), "vampire": ("pattern", "plate")}
KNOWN = [("auto", "Automatic", "Reads the skin by itself at the start of every reel."), ("normal", "Normal", "White bar, dark track."),
         ("lullaby", "Lullaby", "Pastel bar with a star."), ("aria", "Pinion's Aria", "Light track, pastel bar."),
         ("black_fairy", "Black Fairy", "A guitar neck with a dark bar."), ("vampire", "Vampire", "Red bar with fangs around the fish.")]
OWN = re.compile(r"own_[0-9a-f]{8}")


def valid(name):
    return isinstance(name, str) and (name in {k[0] for k in KNOWN} or bool(OWN.fullmatch(name)))


def how_read(look):
    """The reader a look came from. None for the game's own look, which needs no keeping."""
    if getattr(look, "plain", False):
        return None
    return {"Shape": "shape", "Look": "colours", "Pattern": "pattern", "Plate": "plate"}.get(type(look).__name__)


def resize(strip, height, width):
    """To another size, averaging or blending as needed."""
    out = strip.astype(np.float32)
    for axis, want in ((0, height), (1, width)):
        have = out.shape[axis]
        if have == want:
            continue
        at = np.clip((np.arange(want) + 0.5) * have / want - 0.5, 0, have - 1)
        low = np.floor(at).astype(int)
        high = np.minimum(low + 1, have - 1)
        part = (at - low).reshape((-1, 1, 1) if axis == 0 else (1, -1, 1))
        out = np.take(out, low, axis) * (1 - part) + np.take(out, high, axis) * part
    return np.clip(out + 0.5, 0, 255).astype(np.uint8)


def same_skin(a, b):
    """Compares only the middle of the bar: the track is see-through, and other rods have longer bars."""
    a, b = (resize(s, 20, 500)[2:18].astype(np.int16) for s in (a, b))
    near = np.r_[215:240, 260:285]
    fish = slice(247, 253)
    return bool(np.abs(a[:, near] - b[:, near]).max(axis=2).mean() < 20 and np.abs(a[:, fish] - b[:, fish]).max(axis=2).mean() < 45)


def look_of(kept, ctx):
    """A fresh look from a kept picture, for the track as large as it is now."""
    from .skins import learn_look
    strip, how = kept
    reel, (width, height) = ctx.settings()["reel"], ctx.backend.size()
    size = (round(reel[3] * height) - round(reel[1] * height), round(reel[2] * width) - round(reel[0] * width))
    if min(size) < 6:
        return None
    here = resize(strip, *size)
    return learn_look([here, here, here], (how,))


def sample(name, h=30, w=420):
    """A small drawing of a known skin for the list, in its measured colours."""
    img = np.zeros((h, w, 3), np.uint8)
    y, x = np.mgrid[0:h, 0:w]
    u, v = x / w, y / h
    a, b = int(w * 0.29), int(w * 0.71)
    blend = lambda stops, n: np.stack([np.interp(np.linspace(0, 1, n), np.linspace(0, 1, len(stops)), [s[k] for s in stops]) for k in range(3)], axis=1)
    track, bar, fish = {"lullaby": ((52, 46, 64), [(250, 212, 200), (250, 235, 192), (222, 246, 214), (210, 240, 244)], (38, 33, 40)),
                        "aria": ((196, 188, 214), [(168, 226, 244), (188, 206, 246), (232, 196, 246)], (70, 190, 226)),
                        "vampire": ((176, 176, 178), [(205, 0, 4)] * 2, (116, 60, 38)),
                        "black_fairy": ((22, 21, 21), [(38, 38, 37), (46, 34, 33), (56, 36, 32), (40, 34, 33)], (196, 196, 200))}.get(
        name, ((22, 24, 28), [(241, 241, 241)] * 2, (67, 75, 91)))
    img[:] = track
    if name == "black_fairy":
        for k in range(5):
            img[int(h * (0.2 + 0.15 * k))] = (84, 82, 78)
        for x0 in (0, 330):
            leaf = ((np.sin(x * 0.31 + y * 0.8) + np.sin(x * 0.17 - y * 0.6)) > 0.7) & (x >= x0) & (x < x0 + 60)
            img[leaf] = (74, 98, 82)
    img[:, a:b] = blend(bar, b - a)
    if name == "black_fairy":
        img[[1, h - 2], a:b] = img[:, a:a + 2] = img[:, b - 2:b] = (86, 106, 100)
    if name == "lullaby":
        img[(np.abs(x - (a + b) / 2) + np.abs(y - h / 2)) < h * 0.36] = (32, 28, 34)
    m = w // 2 + (46 if name != "auto" else 0)
    if name == "vampire":
        tooth = np.abs(((u * 42) % 1) - 0.5) * 2
        jaw = (np.abs(x - m) < 34) & (np.abs(x - m) > 5)
        img[jaw & ((tooth > 0.2 + 1.7 * v) | (tooth > 0.2 + 1.7 * (1 - v)))] = (242, 240, 238)
    img[:, m - 2:m + 3] = fish
    return img
