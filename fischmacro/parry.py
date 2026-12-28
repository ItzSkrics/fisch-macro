"""Oppressor parry logic: find the landing spot on the reel bar, and notice when it starts to glow."""
from __future__ import annotations
from dataclasses import dataclass

import numpy as np

from .vision import match, runs


@dataclass
class Spot:
    x: float                       # centre along the track, 0..1
    w: float
    power: float                   # how bright and colourful it is, 0..255
    glow: bool = False             # only set when a glow colour was picked


def find_spot(strip, reel, spot_colour, glow_colour, tol, look=None):
    """The landing spot is whatever stands out from the dark track, the grey-white bar and the fish line."""
    h, width = strip.shape[:2]
    if not h or not width:
        return None
    if glow_colour or spot_colour:
        glowing = match(strip, glow_colour, tol) if glow_colour else np.zeros((h, width), bool)
        odd = glowing | (match(strip, spot_colour, tol) if spot_colour else False)
    elif look is not None and not look.plain:
        glowing = None                     # a recoloured bar: the spot is what is neither bar, track nor fish
        odd = look.classes(strip) == 3
        if reel.fish is not None:
            odd[:, max(0, int((reel.fish - 0.01) * width)):int((reel.fish + 0.01) * width) + 1] = False
    else:
        glowing = None
        high = strip.max(axis=2).astype(np.int16)
        colourful = high - strip.min(axis=2)
        odd = (colourful >= 55) & (high >= 90)
        # A white or grey spot can only be told apart from the bar where the bar isn't.
        pale = (colourful < 55) & (high >= 110)
        pad = width * 0.01
        if reel.left is not None:
            pale[:, max(0, int(reel.left * width - pad)):int(reel.right * width + pad)] = False
        else:
            pale[:] = False
        odd |= pale
    if reel.fish is not None and reel.left is not None and not reel.left <= reel.fish <= reel.right:
        # The bar changes colour while the fish is outside. That colour is the bar, not a spot.
        a, b = int(reel.left * width), max(int(reel.left * width) + 1, int(reel.right * width))
        changed = np.median(strip[:, a:b].reshape(-1, 3), axis=0)
        odd = odd & ~(np.abs(strip.astype(np.int16) - changed).max(axis=2) <= 24)
    spans = [s for s in runs(odd.mean(axis=0) >= 0.3, max_gap=max(2, int(width * 0.015))) if width * 0.008 <= s[1] - s[0] <= width * 0.3]
    if not spans:
        return None
    s, e = max(spans, key=lambda r: odd[:, r[0]:r[1]].sum())
    here, block = odd[:, s:e], strip[:, s:e]
    high = block.max(axis=2).astype(float)
    power = float((high + high - block.min(axis=2))[here].mean() / 2)
    return Spot((s + e) / 2 / width, (e - s) / width, power,
                bool(glowing is not None and glowing[:, s:e].mean() >= 0.2))


class SpotTracker:
    """Follows one landing spot from the moment it appears until it is gone."""

    def __init__(self):
        self.x = self.first = self.seen = None
        self.base = 0.0
        self.dull = []
        self.pressed = 0
        self.last_press = -9.0
        self.glowing = False

    def update(self, spot, now, glow_known, rise):
        """Returns 'pressed' or 'skipped' when a spot has just ended, otherwise None."""
        ended = None
        moved = spot is not None and self.x is not None and abs(spot.x - self.x) > 0.08
        if self.x is not None and (moved or (spot is None and now - self.seen > 0.2)):
            if self.seen - self.first > 0.1:                 # shorter flashes are effects, not spots
                ended = "pressed" if self.pressed else "skipped"
            self.x, self.glowing = None, False
        if spot is None:
            return ended
        if self.x is None:
            self.x, self.first, self.base, self.pressed, self.dull = spot.x, now, spot.power, 0, []
        self.x += (spot.x - self.x) * 0.4
        self.seen = now
        # The usual brightness, not the lowest: the fish line passing over makes the spot look darker for a moment.
        if spot.power < self.base * 1.1 or len(self.dull) < 3:
            self.dull = [*self.dull[-40:], spot.power]
            self.base = float(np.median(self.dull))
        self.glowing = spot.glow if glow_known else spot.power >= self.base * (1 + rise)
        return ended

    @property
    def active(self):
        return self.x is not None
