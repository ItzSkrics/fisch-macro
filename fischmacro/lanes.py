"""Plays Tranquility's music game: four coloured rings in a row, and filled rings falling onto them, one key per lane.

The look was measured on a real picture. Where the rings are, how large they are, and how fast the notes fall are
worked out on screen, so any window size and scroll speed will do.
"""
from __future__ import annotations

import numpy as np

from .vision import match, runs

COLOURS = ((76, 226, 228), (134, 104, 247), (232, 227, 148), (246, 112, 186))        # cyan, purple, yellow, pink
AROUND = np.linspace(0, 2 * np.pi, 32, endpoint=False)
RING = 0.91                                # middle of the ring's thickness, as a share of its radius


class Rings:
    REACH = 0.55                           # how much of the window above the rings is watched

    def __init__(self, xs, radius, line, aspect):
        self.xs, self.radius, self.line = xs, radius, line           # window fractions; the radius counts in widths
        self.tall = radius * aspect                                  # the same radius, counted in window heights
        self.down = line > 0.5
        self.speed, self.samples, self.before = None, [], None
        self.notes = [[], [], [], []]                                # per lane: when each note lands, and whether it was played
        self.gone = None

    def area(self):
        a = self.line - self.REACH if self.down else self.line - 1.25 * self.tall
        b = self.line + 1.25 * self.tall if self.down else self.line + self.REACH
        self.box = [max(0.0, self.xs[0] - 1.2 * self.radius), max(0.0, a), min(1.0, self.xs[3] + 1.2 * self.radius), min(1.0, b)]
        return self.box

    def _y(self, v, h):
        return self.box[1] + v / h * (self.box[3] - self.box[1])

    def showing(self, image, now):
        """False once the rings have been gone for a second."""
        h, w = image.shape[:2]
        seen = 0
        for x, colour in zip(self.xs, COLOURS):
            px = (x + np.sin(AROUND) * self.radius * RING - self.box[0]) / (self.box[2] - self.box[0]) * w
            py = (self.line + np.cos(AROUND) * self.tall * RING - self.box[1]) / (self.box[3] - self.box[1]) * h
            spots = image[np.clip(py, 0, h - 1).astype(int), np.clip(px, 0, w - 1).astype(int)]
            seen += match(spots[None], colour, 60).mean() > 0.5
        if seen >= 2:                      # a ring can flash in another colour when it is hit
            self.gone = None
            return True
        self.gone = self.gone or now
        return now - self.gone < 1.0

    def _falling(self, image):
        """Per lane, the middles of the notes that aren't touching their ring yet."""
        h, w = image.shape[:2]
        size = 2 * self.tall / (self.box[3] - self.box[1]) * h       # height of a note in pixels
        out = []
        for x, colour in zip(self.xs, COLOURS):
            m = (x - self.box[0]) / (self.box[2] - self.box[0]) * w
            half = max(1, int(size * 0.06))
            strip = np.median(image[:, max(0, int(m) - half):int(m) + half + 1], axis=1)
            # Down its middle, a note crosses its own outline twice. The filling is see-through, so it isn't used.
            line = match(strip[None].astype(np.uint8), colour, 48)[0]
            lines = [(a + b) / 2 for a, b in runs(line, 1) if size * 0.03 <= b - a <= size * 0.3]
            if self.down:
                lines.reverse()
            found = []
            while lines:
                front = lines.pop(0)
                back = next((q for q in lines if abs(abs(q - front) - size * RING) < size * 0.07), None)
                if back is not None:
                    lines.remove(back)
                    found.append(self._y((front + back) / 2, h))
            sign = 1 if self.down else -1
            out.append([(self.line - y) * sign for y in found if (self.line - y) * sign > 2.1 * self.tall])
        return out                         # distances still to go

    def _measure(self, falling, now):
        if self.before and 0.004 < now - self.before[1] < 0.12:
            for old, new in zip(*(self.before[0], falling)):
                for d in new:
                    steps = [o - d for o in old if o - d > 0]
                    if steps:
                        self.samples.append(min(steps) / (now - self.before[1]))
        self.before = falling, now
        self.samples = self.samples[-60:]
        if len(self.samples) >= 6:
            usual = float(np.median(self.samples))
            if np.mean(np.abs(np.array(self.samples) - usual) < usual * 0.3) > 0.6:
                self.speed = usual if self.speed is None or len(self.samples) < 30 else self.speed + (usual - self.speed) * 0.1

    def due(self, image, now, ahead):
        """Lanes whose key has to be pressed now."""
        falling = self._falling(image)
        self._measure(falling, now)
        if not self.speed:
            return []
        out = []
        for lane, notes in enumerate(self.notes):
            for d in falling[lane]:
                lands = now + d / self.speed
                same = min(notes, key=lambda n: abs(n[0] - lands), default=None)
                if same and abs(same[0] - lands) < 0.05:
                    if not same[1]:
                        same[0] += (lands - same[0]) * 0.35
                else:
                    notes.append([lands, False, 0])
                    same = notes[-1]
                same[2] += 1
            for n in notes:
                if not n[1] and n[2] >= 2 and n[0] - now <= ahead:
                    n[1] = True
                    if n[0] - now > -0.12:
                        out.append(lane)
            self.notes[lane] = [n for n in notes if now - n[0] < 1]
        return out


def find_rings(image, aspect):
    """Looks for the four rings on a picture of the whole window. aspect: window width / height."""
    step = max(1, image.shape[1] // 640)
    small = image[::step, ::step]
    h, w = small.shape[:2]
    masks, xs, sizes = [], [], []
    for colour in COLOURS:
        mask = match(small, colour, 34)
        spans = [r for r in runs(mask.sum(axis=0) >= 2, 2) if 0.025 < (r[1] - r[0]) / w < 0.12]
        if not spans:
            return None
        s, e = max(spans, key=lambda r: mask[:, r[0]:r[1]].sum())
        masks.append(mask); xs.append((s + e) / 2 / w); sizes.append((e - s) / w)
    gaps, radius = np.diff(xs), float(np.median(sizes)) / 2
    if gaps.min() <= 2 * radius or np.ptp(gaps) > gaps.mean() * 0.12 or np.ptp(sizes) > 0.35 * radius * 2:
        return None
    ys = np.arange(h)[:, None]
    tall = radius * aspect
    least, hollow = np.ones(h), np.ones(h)
    for mask, x in zip(masks, xs):
        px = np.clip(((x + np.sin(AROUND) * radius * RING) * w), 0, w - 1).astype(int)
        py = ys + np.round(np.cos(AROUND) * tall * RING * h).astype(int)
        good = (py >= 0) & (py < h)
        near = np.zeros((h, len(AROUND)), bool)
        for dx in (-1, 0, 1):
            near |= mask[np.clip(py, 0, h - 1), np.clip(px + dx, 0, w - 1)] & good
        least = np.minimum(least, near.mean(axis=1))
    y = int(least.argmax())
    if least[y] < 0.62:
        return None
    rows = np.flatnonzero(least >= least[y] - 0.02)
    rows = rows[np.abs(rows - y) <= 2]
    return Rings(xs, radius, float(rows.mean() + 0.5) / h, aspect)
