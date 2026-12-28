"""Finds the reel bar anywhere on the screen by its shape, so nobody has to calibrate it.

What it looks for: a solid, light bar on a long dark track that is centred in the window, with a thin
fish marker on it. Colours are measured from what is found, not assumed.
"""
from __future__ import annotations
from dataclasses import dataclass

import numpy as np

from .vision import runs

SEARCH = [0.12, 0.60, 0.88, 0.98]          # part of the window worth searching
TRACK_PER_BAR = 19.15                      # track length divided by bar height, the same at every size


@dataclass
class Layout:
    reel: list                             # track area, as fractions of the window
    bar: str | None
    fish: str | None

    def values(self):
        x0, y0, x1, y1 = self.reel
        out = {"reel": self.reel}
        if self.bar:
            out["bar"] = self.bar
        if self.fish:
            out["fish"] = self.fish
        # Extra areas sit above the track, with the same left and right ends.
        for key, tall in (("notes_area", 0.58), ("marks_area", 0.10)):
            out[key] = [x0, round(max(0.0, y0 - tall), 5), x1, round(y0 - 0.005, 5)]
        return out


def _hex(colour):
    return "#%02X%02X%02X" % tuple(int(round(float(c))) for c in colour)


def _light_bars(img):
    """Solid light rectangles with the proportions of the player's bar, largest first."""
    small = img[::2, ::2]
    light = (small.min(axis=2) >= 215) & (small.max(axis=2) - small.min(axis=2) <= 14)
    width = small.shape[1]
    need = max(12, int(width * 0.08))
    rows = np.flatnonzero(light.sum(axis=1) >= need * 0.7)
    spans = {}
    for y in rows.tolist():
        s, e = max(runs(light[y], max_gap=int(width * 0.045)), key=lambda r: r[1] - r[0])
        if e - s >= need:
            spans[y] = (s, e)
    found, block = [], []
    for y in [*sorted(spans), None]:
        if block and (y is None or y - block[-1] > 1 or abs(spans[y][0] - spans[block[-1]][0]) > 3
                      or abs(spans[y][1] - spans[block[-1]][1]) > 3):
            if len(block) >= 4:
                s = int(np.median([spans[b][0] for b in block]))
                e = int(np.median([spans[b][1] for b in block]))
                fill = light[block[0]:block[-1] + 1, s:e].mean()
                if fill > 0.75 and 1.5 < (e - s) / len(block) < 22:
                    found.append((s * 2, block[0] * 2, e * 2, (block[-1] + 1) * 2))
            block = []
        if y is not None:
            block.append(y)
    return sorted(found, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))


def _exact_rows(img, left, top, right, bottom):
    """The bar was found on a half-size picture; settle its top and bottom to the pixel."""
    a, b = max(0, top - 3), min(img.shape[0], bottom + 3)
    light = (img[a:b, left + 4:right - 4].min(axis=2) >= 215).mean(axis=1) >= 0.5
    spans = runs(light)
    if not spans:
        return top, bottom
    s, e = max(spans, key=lambda r: r[1] - r[0])
    return a + s, a + e


def locate(img, area=SEARCH):
    """`img` is a screenshot of `area` of the window. Returns a Layout, or None when no reel is showing."""
    H, W = img.shape[:2]
    if H < 40 or W < 200:
        return None
    centre = (0.5 - area[0]) / (area[2] - area[0]) * W
    for left, top, right, bottom in _light_bars(img):
        top, bottom = _exact_rows(img, left, top, right, bottom)
        high = bottom - top
        band = img[top + round(high * 0.25):bottom - round(high * 0.25), :]
        if band.shape[0] < 2:
            continue
        column = np.median(band, axis=0)
        dark = column.max(axis=1) <= 62
        half = high * TRACK_PER_BAR / 2
        a, b = max(0, round(centre - half)), min(W, round(centre + half))
        if left < a - high * 0.4 or right > b + high * 0.4:
            continue                       # sticks out of where the track would be
        beside = np.concatenate((dark[a + 3:max(a + 3, left - 2)], dark[right + 2:max(right + 2, b - 3)]))
        if beside.size < high or beside.mean() < 0.86:
            continue
        # The rows directly around the track must be lighter or different somewhere, or it's just a dark screen;
        # the exact ends come from the darkness itself when it stops close to the expected place.
        def end(expected, step):
            for d in range(0, int(half * 0.06)):
                for x in (expected + d, expected - d):
                    if 2 <= x < W - 2 and dark[x - 2 * step] and not dark[x] and not dark[min(W - 1, max(0, x + step))]:
                        return x
            return None
        l, r = end(a, -1), end(b, 1)
        if l is not None and r is not None and abs((l + r) / 2 - centre) <= max(3, W * 0.004):
            a, b = l + 1, r
        elif l is not None and abs((centre - l) - half) < half * 0.03:
            a, b = l + 1, round(2 * centre - l)
        bar = np.median(band[:, left + 4:right - 4].reshape(-1, 3), axis=0)
        fish = _fish(img[top + 2:bottom - 2, a:b], bar)
        y0, y1 = top + high * 0.14, bottom - high * 0.14
        scale = lambda x, y: (area[0] + x / W * (area[2] - area[0]), area[1] + y / H * (area[3] - area[1]))
        (x0, y0), (x1, y1) = scale(a, y0), scale(b, y1)
        return Layout([round(v, 5) for v in (x0, y0, x1, y1)], _hex(bar), fish)
    return None


def _fish(track, bar):
    """Colour of the thin upright line that crosses the whole track."""
    column = np.median(track, axis=0)
    steady = np.abs(track.astype(np.int16) - column).max(axis=2).__le__(12).mean(axis=0) >= 0.9
    odd = (np.abs(column - bar).max(axis=1) > 60) & (column.max(axis=1) > 62) & steady
    width = track.shape[1]
    spans = [s for s in runs(odd, max_gap=1) if 2 <= s[1] - s[0] <= max(4, width * 0.02)]
    if not spans:
        return None
    s, e = max(spans, key=lambda r: r[1] - r[0])
    return _hex(np.median(column[s:e], axis=0))


def _dark(img):
    """Empty progress: near black, or a deep glow of the skin's colour."""
    top = img.max(axis=2)
    return (top <= 75) | ((top <= 110) & (img.astype(np.uint16).sum(axis=2) <= 130))


def reel_from_progress(img, area=SEARCH):
    """Decorated skins hide the bar, but the catch progress bar below it stays simple: white, then dark, exactly centred.
    It always sits at the same place under the track, so it tells where the track is."""
    H, W = img.shape[:2]
    centre = (0.5 - area[0]) / (area[2] - area[0]) * W
    c = int(round(centre))
    white, dark = img.min(axis=2) >= 200, _dark(img)
    rows = {}
    for y in np.flatnonzero(dark[:, c] | white[:, c]).tolist():
        run = next((r for r in runs(white[y] | dark[y], max(2, round(W * 0.006))) if r[0] <= c < r[1]), None)
        if not run or not W * 0.14 <= run[1] - run[0] <= W * 0.5 or abs((run[0] + run[1]) / 2 - centre) > max(2.5, W * 0.004):
            continue
        filled = next((r for r in runs(white[y, run[0]:run[1]], 1)), None)
        if filled and filled[0] <= 4 and 5 <= filled[1] - filled[0] < run[1] - run[0] and white[y, run[0] + filled[1]:run[1]].mean() < 0.02:
            rows[y] = run
    best, block = None, []
    for y in [*sorted(rows), None]:
        if block and (y is None or y - block[-1] > 1 or abs(rows[y][0] - rows[block[-1]][0]) > 3):
            long = np.median([rows[b][1] - rows[b][0] for b in block])
            if 0.008 <= len(block) / long <= 0.06 and (best is None or len(block) > len(best)):
                best = block
            block = []
        if y is not None:
            block.append(y)
    if not best:
        return None
    long = float(np.median([rows[b][1] - rows[b][0] for b in best])) / 0.5396     # measured on a real picture
    high = long / TRACK_PER_BAR
    y = (best[0] + best[-1] + 1) / 2 - high * 1.426
    if y - high < 0:
        return None
    sx, sy = (area[2] - area[0]) / W, (area[3] - area[1]) / H
    return Layout([round(v, 5) for v in (area[0] + (centre - long / 2) * sx, area[1] + (y - high * 0.36) * sy, area[0] + (centre + long / 2) * sx, area[1] + (y + high * 0.36) * sy)], None, None)


def usual_place(aspect):
    """Where Fisch always puts the track: the same share of the window on every screen measured so far."""
    high = 0.4042 * aspect / TRACK_PER_BAR
    return Layout([0.2979, round(0.8590 - high * 0.36, 5), 0.7021, round(0.8590 + high * 0.36, 5)], None, None)


# --- progress bar -----------------------------------------------------------------------
def progress_area(reel, aspect):
    """Where the catch progress bar is, worked out from the track. aspect: window width / height."""
    x0, y0, x1, y1 = reel
    mid, length = (x0 + x1) / 2, x1 - x0
    bar_high = length * aspect / TRACK_PER_BAR                  # as a fraction of the window's height
    y = (y0 + y1) / 2 + bar_high * 1.426
    return [mid - length * 0.266, y - bar_high * 0.18, mid + length * 0.266, y + bar_high * 0.18]


def read_progress(strip):
    """0..1, or None when no progress bar is there."""
    if not strip.size:
        return None
    # Only the middle rows: at night the scenery above and below looks like an empty bar.
    high, everything = strip.shape[0], strip
    strip = strip[round(high * 0.3):max(round(high * 0.3) + 1, round(high * 0.7))]
    white, dark = strip.min(axis=2) >= 200, _dark(strip)
    values = []
    for row in np.flatnonzero((white | dark).mean(axis=1) >= 0.93):
        spans = runs(white[row], max_gap=2)
        if not spans:
            values.append(0.0)
        elif spans[0][0] <= 3 and not white[row, spans[0][1]:].any() if spans[0][1] < white.shape[1] else spans[0][0] <= 3:
            values.append(spans[0][1] / white.shape[1])
    if values and max(values) > 0:
        return max(values)
    coloured = _coloured_progress(strip)               # no white in it: empty, or filled with a dark colour
    if coloured is None:
        coloured = _thin_progress(everything)
    return coloured if coloured is not None else 0.0 if values else None


def _thin_progress(strip):
    """Some skins have a thinner one that lies a little higher: a few rows, lit up to one point and black after it."""
    top = strip.max(axis=2).astype(np.int16)
    n = top.shape[1]
    found = []
    for row in top:
        lit = row >= 85
        spans = runs(lit, max(2, n // 100))
        if not spans or spans[0][0] > max(4, n * 0.02):
            continue
        end = spans[0][1]
        rest = row[end + max(2, n // 100):]
        if end >= 3 and (len(rest) < 4 or (np.median(rest) <= 45 and (rest < 60).mean() > 0.95)):
            found.append(end / n)
    if len(found) < 2 or np.ptp(found) > 0.05:
        return None
    return float(np.median(found))


def _coloured_progress(strip):
    """The same for a skin's own colours, or with a stripe sliding over it: a light part that changes slowly, then one
    clear step to something darker."""
    n = strip.shape[1]
    if n < 80:
        return None
    line = np.median(strip, axis=0).astype(np.float32)
    k = max(3, n // 80)
    total = np.concatenate((np.zeros((1, 3), np.float32), np.cumsum(line, axis=0)))
    mean = (total[k:] - total[:-k]) / k
    drop = mean[:-k].max(axis=1) - mean[k:].max(axis=1)            # at column i + k
    if not len(drop) or drop.max() < 45:
        return None
    at = int(np.flatnonzero(drop >= max(45, drop.max() * 0.6))[-1])            # the last clear step: a stripe has one too
    at = at + int(drop[at - min(at, 2 * k):at + 1].argmax()) - min(at, 2 * k) + k
    left, right = line[2:max(4, at - 2)], line[at + 2:]
    lit, rest = np.median(left.max(axis=1)), np.median(right.max(axis=1)) if len(right) else 0
    if lit < (150 if rest > 45 else 85) or (len(right) and np.median(right.max(axis=1)) > np.median(left.max(axis=1)) - 40):
        return None
    return at / n if (np.abs(np.diff(left, axis=0)).max(axis=1) < 14).mean() > 0.85 else None
