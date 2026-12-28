"""Reads Lullaby's round metronome: a half circle above the middle of the reel bar, with a hand that swings over a dark
ring. Some stretches of the ring are lit. Sizes were measured on a real picture; colours aren't needed.

Positions are given as 0 to 1, from the far left of the half circle to the far right.
"""
from __future__ import annotations

import numpy as np

from .shapes import PER_BAR
from .vision import runs

RADIUS, BELOW = 0.203, 0.024               # as a share of the track's length: the ring's outside, and how far the hinge is under the bar's middle
SPAN = 160.0                               # degrees that are read
ANGLES = np.arange(-80, 81, 1.0)
RING = np.linspace(0.80, 0.96, 5)
TIP = np.linspace(1.04, 1.20, 4)
INSIDE = np.linspace(0.46, 0.72, 5)
RADII = np.concatenate((INSIDE, RING, TIP))
_RING = slice(len(INSIDE), len(INSIDE) + len(RING))


def dial_area(reel):
    """The part of the window with the metronome, worked out from the reel bar."""
    x0, y0, x1, y1 = reel
    mid, high = (x0 + x1) / 2, (y1 - y0) / 0.72
    long = high * PER_BAR                  # the track's length, counted in window heights
    pivot = (y0 + y1) / 2 + BELOW * long
    reach = 1.27 * RADIUS
    return [mid - reach * (x1 - x0), max(0.0, pivot - reach * long), mid + reach * (x1 - x0), (y0 + y1) / 2 - high * 0.55]


class Dial:
    KEEP, EVERY = 6.0, 0.07

    def __init__(self):
        self.times, self.kept = [], []
        self.usual, self.sections, self.settled = None, [], -9.0
        self.last = None
        self.shape = None

    def _sample(self, image, reel, box):
        h, w = image.shape[:2]
        if self.shape != (h, w):
            x0, y0, x1, y1 = reel
            high = (y1 - y0) / 0.72
            long = high * PER_BAR
            pivot = ((y0 + y1) / 2 + BELOW * long - box[1]) / (box[3] - box[1]) * h
            r = RADII[:, None] * RADIUS
            t = np.radians(ANGLES)[None]
            px = w / 2 + r * np.sin(t) * (x1 - x0) / (box[2] - box[0]) * w
            py = pivot - r * np.cos(t) * long / (box[3] - box[1]) * h
            ok = (px >= 1) & (px < w - 2) & (py >= 1) & (py < h - 2)
            self.at = (np.clip(py, 0, h - 2).astype(int), np.clip(px, 0, w - 2).astype(int))
            self.ok, self.shape = ok, (h, w)
            self.usual, self.times, self.kept = None, [], []
        y, x = self.at
        near = image[y, x].astype(np.int16) + image[y + 1, x] + image[y, x + 1] + image[y + 1, x + 1]
        return near >> 2

    def read(self, image, reel, box, now):
        """(position of the hand or None, [(from, to), ...] of the lit stretches)."""
        if image.shape[0] < 40 or image.shape[1] < 80:
            return None, []
        ring = self._sample(image, reel, box)
        if not self.times or now - self.times[-1] >= self.EVERY:
            self.times.append(now); self.kept.append(ring)
            while now - self.times[0] > self.KEEP:
                del self.times[0], self.kept[0]
        if len(self.kept) >= 6 and now - self.settled > (0.25 if self.times[-1] - self.times[0] < 3 else 1.0):
            self.settled = now
            step = max(1, len(self.kept) // 30)
            self.usual = np.median(np.stack(self.kept[::step]), axis=0).astype(np.int16)
            self.sections = self._lit()
        if self.usual is None:
            return None, []
        x = self._hand(ring, now)
        return (None if x is None else 0.5 + x / SPAN), self.sections

    def _lit(self):
        """Bright stretches of the dark ring."""
        light = np.where(self.ok[_RING], self.usual[_RING].max(axis=2), 0).astype(float)
        value = np.median(light, axis=0)
        seen = self.ok[_RING].all(axis=0)
        if seen.sum() < 60:
            return []
        dark, bright = np.percentile(value[seen], 15), value[seen].max()
        if bright - dark < 45 or dark > 110:
            return []
        level = (dark + bright) / 2
        on = (value > level) & seen
        if not 0.02 < on.mean() < 0.7:
            return []
        out = []
        for a, b in runs(on, 1):
            if 4 <= b - a <= 70:
                left = a - self._part(value, a - 1, a, level) if a else a
                right = b - 1 + self._part(value, b, b - 1, level) if b < len(value) else b - 1
                out.append((0.5 + (ANGLES[0] + left) / SPAN, 0.5 + (ANGLES[0] + right) / SPAN))
        return out

    @staticmethod
    def _part(value, dark, light, level):
        rise = value[light] - value[dark]
        return float(np.clip((value[light] - level) / rise, 0, 1)) if rise > 0 else 0.5

    def _hand(self, ring, now):
        """The hand hides every radius at the same angle; icons and the fish hide only a few."""
        off = np.minimum(np.abs(ring - self.usual).max(axis=2), 70).astype(np.float32)
        off[~self.ok] = 0
        half = np.array([(0.20 - 0.115 * r) / r for r in RADII])       # half its width at each radius, in radians
        there = off > 22
        kernel = 5
        total = np.cumsum(np.concatenate((np.zeros((len(RADII), 1)), there), axis=1), axis=1)
        n = len(ANGLES)
        a, b = np.clip(np.arange(n) - kernel, 0, n), np.clip(np.arange(n) + kernel + 1, 0, n)
        share = (total[:, b] - total[:, a]) / (b - a)
        solid = np.where(self.ok, share, 0)
        count = np.maximum(1, self.ok.sum(axis=0))
        hits = (solid >= 0.45).sum(axis=0) / count                      # over how many radii something is there
        score = hits + 0.6 * solid.sum(axis=0) / count
        if self.last is not None and now - self.last[1] < 0.35:
            gap = np.abs(ANGLES - self.last[0])
            score = score - np.clip(gap - 20, 0, 60) * 0.01
        i = int(score.argmax())
        if hits[i] < 0.62:
            return None
        lo, hi = max(0, i - 13), min(n, i + 14)
        weight = np.where(there[:, lo:hi] & self.ok[:, lo:hi], off[:, lo:hi], 0)
        # The middle of what is covered, for each radius; the middle one of those is not fooled by an icon.
        sums = weight.sum(axis=1)
        use = sums > 60
        if use.sum() < 4:
            return None
        middles = (weight[use] * ANGLES[lo:hi]).sum(axis=1) / sums[use]
        x = float(np.median(middles))
        self.last = (x, now)
        return x
