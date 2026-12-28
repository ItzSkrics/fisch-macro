"""Plays a four-lane music game: notes move along lanes towards a line, and each lane has a key.

Nothing about its look is known beforehand. The lanes, the direction, the speed, the note colours and the
line are worked out from how the notes move, so any skin of the game should do.
"""
from __future__ import annotations

import numpy as np

from .learn import _by_colour, moving_blobs
from .vision import match, runs


class Lanes:
    def __init__(self, xs, width, speed, line, colours, down):
        self.xs, self.width, self.speed, self.line = xs, width, speed, line
        self.colours, self.down = colours, down
        self.backdrop = None               # how the empty game looks, to recognise it at once next time
        self.done = [-9.0] * 4             # when the latest pressed note of each lane reaches the line

    def area(self, box):
        """The part of the window that has to be watched: the lanes, a little before and past the line."""
        w, h = box[2] - box[0], box[3] - box[1]
        reach = 0.42
        y0, y1 = (self.line - reach, self.line + 0.03) if self.down else (self.line - 0.03, self.line + reach)
        x0, x1 = self.xs[0] - self.width, self.xs[3] + self.width
        self.part = [max(0.0, x0), max(0.0, y0), min(1.0, x1), min(1.0, y1)]
        a, b, c, d = self.part
        return [box[0] + a * w, box[1] + b * h, box[0] + c * w, box[1] + d * h]

    def showing(self, image):
        """Is this game on screen again? Compares with the backdrop; a few notes in front don't matter."""
        small = image[::8, ::8].astype(np.int16)
        if self.backdrop is None or small.shape != self.backdrop.shape:
            return False
        return (np.abs(small - self.backdrop).max(axis=2) < 22).mean() > 0.7

    def remember(self, image):
        small = image[::8, ::8].astype(np.int16)
        self.backdrop = small if self.backdrop is None or small.shape != self.backdrop.shape else np.median(
            np.stack((self.backdrop, small, self.last)), axis=0).astype(np.int16)
        self.last = small

    def due(self, image, now, ahead):
        """Lanes whose next note reaches the line within `ahead` seconds."""
        h, w = image.shape[:2]
        x0, y0, x1, y1 = self.part
        mask = np.zeros((h, w), bool)
        for c in self.colours:
            mask |= match(image, c, 28)
        out, seen = [], 0
        for lane, x in enumerate(self.xs):
            mid, half = (x - x0) / (x1 - x0) * w, self.width * 0.3 / (x1 - x0) * w
            rows = mask[:, max(0, int(mid - half)):int(mid + half) + 1].mean(axis=1) >= 0.5
            for a, b in runs(rows, 2):
                front = y0 + (b if self.down else a) / h * (y1 - y0)
                eta = (self.line - front if self.down else front - self.line) / self.speed
                if eta < -0.05:
                    continue
                seen += 1
                if eta <= ahead and now + eta > self.done[lane] + 0.07:
                    self.done[lane] = now + eta
                    out.append(lane)
        return out, seen


def note_tracks(blobs, times, sign, slow=0.12, fast=2.6):
    """Links blobs that move at a steady speed. Works on seconds, not frames, because pictures of a real screen
    never arrive evenly: there are gaps whenever the PC or the macro was busy."""
    open_, done = [], []
    for i in sorted({b[0] for b in blobs}):
        now, new = times[i], [b for b in blobs if b[0] == i]
        taken = set()
        for tr in sorted(open_, key=len, reverse=True):          # long tracks know their speed, so they choose first
            last = tr[-1]
            gap = now - times[last[0]]
            if gap > 0.5:
                open_ = [t for t in open_ if t is not tr]
                done.append(tr)
                continue
            pace = (last[2] - tr[0][2]) / (times[last[0]] - times[tr[0][0]]) if len(tr) > 1 else None
            best = None
            for k, b in enumerate(new):
                if k in taken or abs(b[1] - last[1]) > 0.012:
                    continue
                step = (b[2] - last[2]) * sign
                if not slow * gap <= step <= fast * gap:
                    continue
                off = step if pace is None else abs(b[2] - last[2] - pace * gap)
                if (pace is None or off < 0.012 + 0.1 * abs(pace) * gap) and (best is None or off < best[0]):
                    best = (off, k)
            if best:
                taken.add(best[1])
                tr.append(new[best[1]])
        open_ = open_ + [[b] for k, b in enumerate(new) if k not in taken]
    return done + open_


def learn_lanes(frames, times):
    """Works out the whole game from a few seconds of pictures, or returns None if there isn't one."""
    blobs, usual = moving_blobs(frames)
    found = []
    for colour, group in _by_colour(blobs):
        small = [b for b in group if 0.012 < b[3] < 0.2 and b[4] < 0.2]
        for sign in (1, -1):
            for tr in note_tracks(small, times, sign):
                if len(tr) < 5 or abs(tr[-1][2] - tr[0][2]) < 0.15:
                    continue
                t, y = np.array([times[b[0]] for b in tr]), np.array([b[2] for b in tr])
                speed, start = np.polyfit(t, y, 1)
                if np.abs(speed * t + start - y).max() < 0.02:
                    found.append((np.median([b[1] for b in tr]), np.median([b[3] for b in tr]), speed, y, colour, np.median([b[4] for b in tr])))
    if len(found) < 5:
        return None
    speeds = np.array([f[2] for f in found])
    down = np.median(speeds) > 0
    speed = float(np.median(np.abs(speeds)))
    found = [f for f in found if (f[2] > 0) == down and abs(abs(f[2]) - speed) < speed * 0.15]
    xs = []
    for x in sorted(f[0] for f in found):
        if xs and x - xs[-1][-1] < 0.02:
            xs[-1].append(x)
        else:
            xs.append([x])
    xs = [float(np.median(g)) for g in xs]
    if len(xs) == 3:                       # one lane may have had no notes yet: the gaps show which
        a, b = xs[1] - xs[0], xs[2] - xs[1]
        if abs(a - 2 * b) < 0.25 * b:
            xs.insert(1, xs[0] + a / 2)
        elif abs(b - 2 * a) < 0.25 * a:
            xs.insert(2, xs[1] + b / 2)
    if len(xs) != 4 or np.ptp(np.diff(xs)) > np.mean(np.diff(xs)) * 0.25:
        return None
    width = float(np.median([f[1] for f in found]))
    colours = []
    for f in found:
        if all(np.abs(f[4] - c).max() > 24 for c in colours):
            colours.append(f[4])

    # The line: four fixed marks, one per lane and all alike, near where the notes end.
    H, W = usual.shape[:2]
    gap = (xs[1] - xs[0]) / 2
    at = lambda x: usual[:, max(0, int((x - width * 0.2) * W)):int((x + width * 0.2) * W) + 1].mean(axis=1)
    contrast = np.min([np.abs(at(x) - at(x + gap)).max(axis=1) for x in xs], axis=0)
    ends = [f[3][-1] for f in found]
    end = float(np.percentile(ends, 85 if down else 15))       # notes that were cut off by the clip end earlier
    marks = [(a, b) for a, b in runs(contrast > 24, 2) if (b - a) / H < 0.2]
    near = [m for m in marks if abs((m[0] + m[1]) / 2 / H - end) < 0.13]
    if near:
        a, b = min(near, key=lambda m: abs((m[0] + m[1]) / 2 / H - end))
        tall = float(np.median([f[5] for f in found]))
        middle = (a + b) / 2 / H
        line = middle + tall / 2 if down else middle - tall / 2        # fronts line up with the mark's far side
    else:
        line = end
    if not down:                           # blobs report their lowest edge; going up, the front is the top
        tall = float(np.median([f[5] for f in found]))
        line = line if near else end - tall
    return Lanes(xs, width, speed, line, colours, down)
