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


def find_spot(strip, reel, spot_colour, glow_colour, tol, look=None, usual=None, near=None):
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
        if usual is not None:
            odd |= usual.on_track(strip, reel)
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
    if usual is not None:
        odd[:, usual.explains(odd.mean(axis=0) >= 0.3, reel, near is not None)] = False
    spans = [s for s in runs(odd.mean(axis=0) >= 0.3, max_gap=max(2, int(width * 0.015))) if width * 0.008 <= s[1] - s[0] <= width * (0.3 if usual is None else 0.13)]
    if not spans:
        return None
    same = lambda r: near is not None and abs((r[0] + r[1]) / 2 / width - near) < 0.03
    s, e = max(spans, key=lambda r: (same(r), odd[:, r[0]:r[1]].sum()))              # rather the one that is followed already
    here, block = odd[:, s:e], strip[:, s:e]
    high = block.max(axis=2).astype(float)
    power = float((high + high - block.min(axis=2))[here].mean() / 2)
    return Spot((s + e) / 2 / width, (e - s) / width, power,
                bool(glowing is not None and glowing[:, s:e].mean() >= 0.2))


class Usual:
    """What a decorated skin always shows: fangs that go with the fish, flowers at the ends, something on the bar.
    A landing spot goes with none of them."""
    BINS = 300

    def __init__(self):
        self.with_fish = np.zeros(2 * self.BINS, np.float32)
        self.with_bar = np.zeros(2 * self.BINS, np.float32)
        self.fixed = np.zeros(self.BINS, np.float32)
        self.count = 0
        self.ground = self.seen = None     # how the empty track looks, column by column

    def on_track(self, strip, reel):
        """Pixels beside the bar that don't look like the track did there a moment ago."""
        n = strip.shape[1]
        line = np.median(strip, axis=0).astype(np.float32)
        if self.ground is None or len(self.ground) != n:
            self.ground, self.seen = line.copy(), np.zeros(n, bool)
        free, pad = np.ones(n, bool), int(n * 0.02)
        if reel.left is None:
            free[:] = False
        else:
            free[max(0, int(reel.left * n) - pad):int(reel.right * n) + pad] = False
        if reel.fish is not None:
            free[max(0, int(reel.fish * n) - pad):int(reel.fish * n) + pad] = False
        off = np.abs(line - self.ground).max(axis=1)
        new = free & ~self.seen
        self.ground[new] = line[new]
        self.seen |= new
        self.ground[free] += (line[free] - self.ground[free]) * np.where(off[free] < 30, 0.15, 0.004)[:, None]
        out = np.zeros(strip.shape[:2], bool)
        look = np.flatnonzero(free & self.seen & (off > 36))
        out[:, look] = np.abs(strip[:, look].astype(np.float32) - self.ground[look]).max(axis=2) > 36
        return out

    def explains(self, columns, reel, busy=False):
        """The columns that are odd as always. Learns from every picture, but not while a spot is followed: the bar waits over it."""
        n, B = len(columns), self.BINS
        at = (np.arange(B) + 0.5) / B
        here = columns[(at * n).astype(int)]
        known = self.fixed > 0.6
        self.count += 1
        if self.count <= 25:               # no spot comes this early in a reel
            self.fixed += (here - self.fixed) * max(0.1, 1 / self.count)
        for memory, x in ((self.with_fish, reel.fish), (self.with_bar, reel.left)):
            if x is None:
                continue
            place = np.arange(B) - int(round(x * B)) + B
            known = known | (memory[place] > 0.55)
            if busy and self.count > 25:
                continue
            memory[place] += (here - memory[place]) * max(0.02, 1 / self.count)
        wide = known | np.r_[known[1:], False] | np.r_[False, known[:-1]]
        return wide[np.minimum(B - 1, np.arange(n) * B // n)]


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
