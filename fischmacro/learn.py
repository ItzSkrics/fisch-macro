"""Learns what notes, harpoon marks and the metronome look like, from how they move during a reel.

Scenery is taken out by comparing every frame with the usual look of each pixel. What remains is grouped
into blobs, and the blobs' movement decides: notes fall, marks pop up and stay, a pendulum swings.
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
    return sorted(groups, key=lambda g: -len(g[1]))[:12]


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


def learn_notes(frames, times):
    """Falling at a steady speed, straight down, over a good part of the area."""
    blobs, _ = moving_blobs(frames)
    best = (0, None)
    for colour, group in _by_colour(blobs):
        falls = 0
        for tr in _tracks([b for b in group if b[3] < 0.12], times, 0.02, (0.001, 0.3)):
            if len(tr) < 5 or tr[-1][2] - tr[0][2] < 0.35:
                continue
            t, y = np.array([times[b[0]] for b in tr]), np.array([b[2] for b in tr])
            line = np.polyval(np.polyfit(t, y, 1), t)
            falls += ((y - line) ** 2).sum() < 0.03 * ((y - y.mean()) ** 2).sum()
        if falls > best[0]:
            best = (falls, colour)
    return {"note": _hex(best[1])} if best[0] >= 2 else {}


def learn_marks(frames, times):
    """Many narrow upright signs of one colour, on one line, that appear and then stay put."""
    blobs, _ = moving_blobs(frames)
    best = (0, None)
    for colour, group in _by_colour(blobs):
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


def learn_items(frames, times):
    """Things that fall onto the bar, or appear around it for a while. They may come in two colours."""
    blobs, _ = moving_blobs(frames)
    good = []
    for colour, group in _by_colour(blobs):
        small = [b for b in group if b[3] < 0.12 and b[4] < 0.4]
        falls = [tr for tr in _tracks(small, times, 0.025, (0.004, 0.3)) if len(tr) >= 5 and tr[-1][2] - tr[0][2] > 0.3
                 and np.ptp([b[1] for b in tr]) < 0.05]
        pops = [tr for tr in _tracks(small, times, 0.003, (-0.012, 0.012)) if len(tr) >= 6 and times[tr[-1][0]] - times[tr[0][0]] < 6]
        spread = np.ptp([tr[0][1] for tr in pops]) if pops else 0
        if len(falls) >= 2 or (len(pops) >= 4 and spread > 0.25):
            good.append((len(falls) * 2 + len(pops), colour))
    good.sort(key=lambda g: -g[0])
    return dict(zip(("item", "item_alt"), (_hex(g[1]) for g in good[:2])))


def learn_metronome(frames, times):
    """One narrow thing sweeping from side to side at one height; the sections are the bright blocks behind it."""
    blobs, usual = moving_blobs(frames)
    found = None
    for colour, group in _by_colour(blobs):
        narrow = [b for b in group if b[3] < 0.08]
        for tr in _tracks(narrow, times, 0.2, (-0.08, 0.08)):
            x = np.array([b[1] for b in tr])
            if len(tr) < 0.35 * len(frames) or np.ptp(x) < 0.3:
                continue
            turns = np.count_nonzero(np.diff(np.sign(np.diff(x[::2]))))
            if turns >= 1 and (found is None or len(tr) > found[0]):
                found = (len(tr), colour, np.median([b[2] - b[4] for b in tr]), np.median([b[2] for b in tr]))
    if not found:
        return {}
    H, W = usual.shape[:2]
    band = usual[int(found[2] * H):max(int(found[2] * H) + 3, int(found[3] * H))]
    options = []
    seen = set()
    for c in band.reshape(-1, 3)[::3]:
        key = tuple((c // 24).tolist())
        if key in seen or c.max() < 110:
            continue
        seen.add(key)
        same = np.abs(band - c).max(axis=2) <= 16
        blocks = [r for r in runs(same.sum(axis=0) >= max(2, band.shape[0] * 0.2), 2) if 0.02 <= (r[1] - r[0]) / W <= 0.3]
        if 1 <= len(blocks) <= 9:
            solid = np.mean([same[:, a:b].any(axis=0).mean() for a, b in blocks])
            options.append((float(c.max()) + float(c.max() - c.min()) + 40 * solid, c))
    if not options:
        return {}
    return {"pendulum": _hex(found[1]), "section": _hex(max(options, key=lambda o: o[0])[1])}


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
        if self.busy or len(self.frames) < 45 or now < self.next_try:
            return
        self.next_try, self.busy = now + 2.5, True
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
