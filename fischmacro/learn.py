"""Learns what notes, harpoon marks and other extras look like, from how they move during a reel.

Scenery is taken out by comparing every frame with the usual look of each pixel. What remains is grouped
into blobs, and the blobs' movement decides: notes fall, marks pop up and stay.
"""
from __future__ import annotations
import threading
from collections import defaultdict

import numpy as np

from .vision import runs


def _hex(c):
    return "#%02X%02X%02X" % tuple(int(round(float(v))) for v in c)


def _boxes(mask):
    """Rectangles around separate things in the mask: split by rows, columns, then rows again."""
    for y0, y1 in runs(mask.any(axis=1), 1):
        for x0, x1 in runs(mask[y0:y1].any(axis=0), 1):
            for a, b in runs(mask[y0:y1, x0:x1].any(axis=1), 1):
                yield x0, y0 + a, x1, y0 + b


def moving_blobs(frames):
    """[(frame index, x, y front, w, h, colour)] for things that aren't part of the scenery."""
    stack = np.stack(frames)
    H, W = stack.shape[1:3]
    usual = np.median(stack[::max(1, len(stack) // 25)], axis=0).astype(np.int16)
    out = []
    for i, frame in enumerate(stack):
        mask = np.abs(frame.astype(np.int16) - usual).max(axis=2) > 48
        if mask.mean() > 0.35:
            continue                       # the whole picture changed, e.g. a flash
        for x0, y0, x1, y1 in _boxes(mask):
            here = mask[y0:y1, x0:x1]
            if here.sum() < 5 or x1 - x0 > W * 0.2:
                continue
            pixels = frame[y0:y1, x0:x1][here]
            colour = np.median(pixels, axis=0)
            if (np.abs(pixels - colour).max(axis=1) < 30).mean() < 0.5:
                continue                   # a patchwork isn't a sign or a note
            m = 2 + (x1 - x0) // 2
            ring = usual[max(0, y0 - m):y1 + m, max(0, x0 - m):x1 + m].reshape(-1, 3)
            if (np.abs(ring - colour).max(axis=1) <= 22).mean() > 0.35:
                continue                   # scenery showing through where a sign usually is, not a sign
            out.append((i, (x0 + x1) / 2 / W, y1 / H, (x1 - x0) / W, (y1 - y0) / H, colour))
    return out, usual


def _by_colour(blobs):
    groups = []
    for b in blobs:
        for g in groups:
            if np.abs(g[0] - b[5]).max() < 26:
                g[1].append(b)
                g[0] += (b[5] - g[0]) / len(g[1])
                break
        else:
            groups.append([b[5].copy(), [b]])
    return sorted(groups, key=lambda g: -len(g[1]))[:30]


def _tracks(blobs, times, dx, dy):
    """Links blobs of neighbouring frames whose step is within dx and dy=(low, high)."""
    open_, done = [], []
    frames = defaultdict(list)
    for b in blobs:
        frames[b[0]].append(b)
    for i in sorted(frames):
        free = list(frames[i])
        for tr in list(open_):
            last = tr[-1]
            if i - last[0] > 3:
                open_.remove(tr); done.append(tr)
                continue
            near = [b for b in free if abs(b[1] - last[1]) <= dx and dy[0] <= b[2] - last[2] <= dy[1]]
            if near:
                b = min(near, key=lambda b: abs(b[1] - last[1]) + abs(b[2] - last[2]))
                free.remove(b); tr.append(b)
        open_ += [[b] for b in free]
    return done + open_


def _fall_speed(tr, times, least, perfect=False):
    """Speed of something that really falls: steadily, over a good part of the area, and without changing its shape."""
    if len(tr) < 5 or tr[-1][2] - tr[0][2] < least:
        return None
    t, y = np.array([times[b[0]] for b in tr]), np.array([b[2] for b in tr])
    inner = [b for b in tr if b[2] - b[4] > 0.02 and b[2] < 0.97] or tr        # at the ends of the area it is cut off
    wide, high = np.array([b[3] for b in inner]), np.array([b[4] for b in inner])
    if wide.std() > 0.25 * wide.mean() or high.std() > 0.3 * high.mean():
        return None
    speed, start = np.polyfit(t, y, 1)
    off = ((y - speed * t - start) ** 2).sum() / ((y - y.mean()) ** 2).sum()
    if perfect:                            # so clean that it needs no second one
        return off < 0.002 and len(tr) >= 11 and y[-1] - y[0] > 0.55 and wide.std() < 0.12 * wide.mean()
    return speed if off < 0.03 else None


def learn_notes(frames, times):
    """Falling at a steady speed, straight down, over a good part of the area."""
    blobs, _ = moving_blobs(frames)
    best = (0, None)
    for colour, group in _by_colour(blobs):
        if colour.max() < 130:
            continue                       # notes glow
        falls = sum((_fall_speed(tr, times, 0.35) is not None) + bool(_fall_speed(tr, times, 0.35, True))
                    for tr in _tracks([b for b in group if b[3] < 0.12], times, 0.02, (0.001, 0.3)))
        if falls > best[0]:
            best = (falls, colour)
    return {"note": _hex(best[1])} if best[0] >= 2 else {}


def learn_marks(frames, times):
    """Many narrow upright signs of one colour, on one line, that appear and then stay put."""
    blobs, _ = moving_blobs(frames)
    best = (0, None)
    for colour, group in _by_colour(blobs):
        if colour.max() < 150:
            continue                       # an exclamation mark is there to be seen
        signs = [tr for tr in _tracks([b for b in group if b[3] < 0.03], times, 0.004, (-0.02, 0.02))
                 if len(tr) >= 4 and times[tr[-1][0]] - times[tr[0][0]] < 4]
        if len(signs) < 6:
            continue
        height = np.median([tr[0][2] for tr in signs])
        level = [tr for tr in signs if abs(tr[0][2] - height) < 0.12]
        spread = np.ptp([tr[0][1] for tr in level]) if level else 0
        if spread > 0.3 and len(level) > best[0]:
            best = (len(level), colour)
    return {"mark": _hex(best[1])} if best[0] >= 6 else {}


def _is_text(colour):
    """Names over heads and all of the game's messages are white, and their letters come and go like items do."""
    return colour.min() > 185 and np.ptp(colour) < 26


def learn_items(frames, times):
    """Things that fall onto the bar. Only when nothing falls: things that appear around it for a while.
    They may come in two colours."""
    blobs, _ = moving_blobs(frames)
    falling, standing = [], []
    for colour, group in _by_colour(blobs):
        small = [b for b in group if b[3] < 0.12 and b[4] < 0.4]
        falls = []
        for tr in _tracks(small, times, 0.05, (0.002, 0.3)):
            speed = _fall_speed(tr, times, 0.3)
            if speed is not None:
                falls += [speed] * (2 if _fall_speed(tr, times, 0.3, True) else 1)
        if falls:
            falling.append((len(falls), colour, falls))
        elif not _is_text(colour):
            pops = [tr for tr in _tracks(small, times, 0.003, (-0.012, 0.012)) if len(tr) >= 6 and times[tr[-1][0]] - times[tr[0][0]] < 6]
            places = {round(tr[0][1] / 0.03) for tr in pops}
            if len(places) >= 4 and np.ptp([tr[0][1] for tr in pops]) > 0.25:
                standing.append((len(pops), colour))
    # Two clean falls at the same speed prove it, also when each has a colour of its own.
    speeds = [v for g in falling for v in g[2]]
    usual = max(speeds, key=lambda v: sum(abs(v - w) < 0.25 * v for w in speeds), default=0)
    falling = [g for g in falling if any(abs(v - usual) < 0.25 * usual for v in g[2])]
    if sum(abs(v - usual) < 0.25 * usual for v in speeds) < 2:
        falling = []
    good = sorted(falling or standing, key=lambda g: -g[0])
    found = dict(zip(("item", "item_alt"), (_hex(g[1]) for g in good[:2])))
    if falling:
        found["more"] = [_hex(g[1]) for g in good[2:6]]        # fruit and presents come in many colours
    return found


class Watcher:
    """Collects small copies of the area during a reel, for learning afterwards."""
    EVERY, MOST = 0.06, 170

    def __init__(self):
        self.frames, self.times = [], []
        self.found, self.busy, self.next_try = {}, False, 0.0

    def add(self, image, now):
        if self.times and now - self.times[-1] < self.EVERY:
            return
        if image.size:
            if len(self.frames) >= self.MOST and not self.busy:
                del self.frames[:self.MOST // 3], self.times[:self.MOST // 3]
            step = max(1, image.shape[1] // 500)
            small = image[::step, ::step].copy()
            if self.frames and small.shape != self.frames[0].shape:
                self.frames, self.times = [], []       # the reel bar was located anew, so start over
            self.frames.append(small)
            self.times.append(now)

    def learn(self, method):
        if len(self.frames) < 25:
            return {}
        return method(self.frames, self.times)

    def learn_meanwhile(self, method, now, inline=False):
        """Tries to learn in the background every few seconds, without holding up the reeling."""
        if self.busy or len(self.frames) < 30 or now < self.next_try:
            return
        self.next_try, self.busy = now + 1.2, True
        frames, times = list(self.frames), list(self.times)

        def work():
            try:
                self.found = method(frames, times)
            except (ValueError, IndexError, np.linalg.LinAlgError):
                self.found = {}
            finally:
                self.busy = False
        if inline:
            work()
        else:
            threading.Thread(target=work, daemon=True).start()
