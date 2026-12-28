"""Reads Lullaby's round metronome: a half circle above the middle of the reel bar, with a hand that swings over a dark
ring. Some stretches of the ring are lit. Sizes were measured on a real picture; colours aren't needed.

Positions are given as 0 to 1, from the far left of the half circle to the far right.
"""
from __future__ import annotations

import numpy as np

from .shapes import PER_BAR
from .vision import runs

# All as a share of the track's length, measured on video.
RADIUS, BELOW = 0.203, 0.024               # the ring's outside, and how far its centre lies under the middle of the bar
HINGE = 0.0116                             # the hand turns around a point a little higher than that
REACHED = 6.5                              # degrees: a lit part at the side counts this much before the hand gets to its paint
SPAN = 180.0                               # from lying flat on the left to lying flat on the right
ANGLES = np.arange(-90, 91, 1.0)
RING = np.linspace(0.80, 0.96, 5)
TIP = np.linspace(1.06, 1.31, 6)
INSIDE = np.linspace(0.44, 0.70, 5)
RADII = np.concatenate((INSIDE, RING, TIP))
_RING = slice(len(INSIDE), len(INSIDE) + len(RING))


def dial_area(reel, aspect):
    """The part of the window with the metronome, worked out from the length of the reel bar. aspect: window width / height."""
    x0, y0, x1, y1 = reel
    mid, long = (x0 + x1) / 2, (x1 - x0) * aspect        # the track's length, counted in window heights
    high = long / PER_BAR
    pivot = (y0 + y1) / 2 + BELOW * long
    reach = 1.36 * RADIUS
    return [mid - reach * (x1 - x0), max(0.0, pivot - reach * long), mid + reach * (x1 - x0), (y0 + y1) / 2 - high * 0.55]


class Dial:
    KEEP, EVERY = 6.0, 0.07

    def __init__(self):
        self.times, self.kept = [], []
        self.usual, self.sections, self.settled = None, [], -9.0
        self.last = None
        self.shape = None

    def _sample(self, image, reel, box, aspect):
        h, w = image.shape[:2]
        if self.shape != (h, w):
            x0, y0, x1, y1 = reel
            long = (x1 - x0) * aspect
            below = np.full(len(RADII), HINGE)
            below[_RING] = BELOW
            pivot = ((y0 + y1) / 2 + below[:, None] * long - box[1]) / (box[3] - box[1]) * h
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

    def read(self, image, reel, box, now, aspect):
        """(position of the hand or None, [(from, to), ...] of the lit stretches)."""
        if image.shape[0] < 40 or image.shape[1] < 80:
            return None, []
        ring = self._sample(image, reel, box, aspect)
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
        """Bright stretches of the dark ring. The outermost part of the ring is behind the reel bar, so a stretch that
        reaches that far simply goes on."""
        ok = self.ok[_RING]
        light = np.where(ok, self.usual[_RING].max(axis=2), np.nan).astype(float)
        seen = np.flatnonzero(ok.sum(axis=0) >= 2)
        if len(seen) < 100:
            return []
        value = np.nanmedian(light[:, seen], axis=0)
        dark, bright = np.percentile(value, 12), np.percentile(value, 97)
        if bright - dark < 45 or dark > 110:
            return []
        level = (dark + bright) / 2
        out = []
        for a, b in runs(value > level, 1):
            if not 4 <= b - a <= 110:
                continue
            left = a - self._part(value, a - 1, a, level) if a > 1 else -90
            right = b - 1 + self._part(value, b, b - 1, level) if b < len(value) - 1 else len(value) + 90
            low, high = self._for_hand(ANGLES[seen[0]] + left), self._for_hand(ANGLES[seen[0]] + right)
            if a <= 1 and high < -40:
                high += REACHED
            if b >= len(value) - 1 and low > 40:
                low -= REACHED
            out.append((max(-0.02, float(0.5 + low / SPAN)), min(1.02, float(0.5 + high / SPAN))))
        return out

    @staticmethod
    def _for_hand(angle):
        """The hand's angle when it points at this place on the ring."""
        if abs(angle) >= 89:
            return angle + np.sign(angle) * 5
        t, r = np.radians(angle), 0.88 * RADIUS
        return float(np.degrees(np.arctan2(r * np.sin(t), r * np.cos(t) - BELOW + HINGE)))

    @staticmethod
    def _part(value, dark, light, level):
        rise = value[light] - value[dark]
        return float(np.clip((value[light] - level) / rise, 0, 1)) if rise > 0 else 0.5

    def _hand(self, ring, now):
        """The hand hides every radius at the same angle; icons and the fish hide only a few."""
        off = np.minimum(np.abs(ring - self.usual).max(axis=2), 70).astype(np.float32)
        ok = self.ok.copy()
        ok[_RING] = False                  # a lit part flashes as a whole while the hand is over it, so that says nothing
        off[~ok] = 0
        there = off > 22
        kernel = 5
        total = np.cumsum(np.concatenate((np.zeros((len(RADII), 1)), there), axis=1), axis=1)
        n = len(ANGLES)
        a, b = np.clip(np.arange(n) - kernel, 0, n), np.clip(np.arange(n) + kernel + 1, 0, n)
        share = (total[:, b] - total[:, a]) / (b - a)
        solid = np.where(ok, share, 0)
        count = np.maximum(4, ok.sum(axis=0))
        hits = (solid >= 0.45).sum(axis=0) / count                      # over how many radii something is there
        score = hits + 0.6 * solid.sum(axis=0) / count
        if self.last is not None and now - self.last[1] < 0.35:
            gap = np.abs(ANGLES - self.last[0])
            score = score - np.clip(gap - 35, 0, 60) * 0.01
        i = int(score.argmax())
        if hits[i] < 0.62:
            return None
        lo, hi = max(0, i - 13), min(n, i + 14)
        weight = np.where(there[:, lo:hi] & ok[:, lo:hi], off[:, lo:hi], 0)
        # The middle of what is covered, for each radius; the middle one of those is not fooled by an icon.
        sums = weight.sum(axis=1)
        use = sums > 60
        if use.sum() < 3:
            return None
        middles = (weight[use] * ANGLES[lo:hi]).sum(axis=1) / sums[use]
        x = float(np.median(middles))
        self.last = (x, now)
        return x
