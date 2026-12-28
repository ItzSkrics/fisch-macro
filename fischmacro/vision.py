"""Everything the macro knows about the game comes from here: plain screenshots in, positions out.

Pure functions on RGB arrays (height, width, 3). No game memory, files or network traffic.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np


@dataclass
class Reel:
    fish: float | None = None      # centre of the fish marker, 0..1 along the track
    left: float | None = None      # edges of the player's bar, 0..1
    right: float | None = None
    sure: bool = False             # the bar has its proper colour, so this really is a reel

    @property
    def visible(self):
        return self.fish is not None and self.left is not None


@dataclass
class Blob:
    x: float
    y: float
    w: float
    h: float


def match(img, colour, tol):
    """True where every channel is within `tol` of `colour`."""
    lo = np.clip(np.array(colour) - tol, 0, 255).astype(np.uint8)
    hi = np.clip(np.array(colour) + tol, 0, 255).astype(np.uint8)
    return ((img >= lo) & (img <= hi)).all(axis=2)


def runs(flags, max_gap=0):
    """[(start, end)) spans of True values, joining spans separated by <= max_gap."""
    padded = np.concatenate(([0], flags.astype(np.int8), [0]))
    edges = np.flatnonzero(np.diff(padded))
    out = []
    for start, end in zip(edges[::2].tolist(), edges[1::2].tolist()):
        if out and start - out[-1][1] <= max_gap:
            out[-1][1] = end
        else:
            out.append([start, end])
    return out


def find_reel(strip, fish, bars, tol):
    """Locate the fish marker and the player's bar in the reel strip."""
    result = Reel()
    width = strip.shape[1]
    if not width or not strip.shape[0]:
        return result

    # The marker is a thin upright line. Anything wide is scenery of a similar colour: over something bright, the
    # see-through track gets nearly the same grey, so the closest match is tried first.
    for near in sorted({min(8, tol), tol}):
        cover = match(strip, fish, near).mean(axis=0)
        spans = [s for s in runs(cover >= 0.4, max_gap=2) if s[1] - s[0] <= max(4, width * 0.025)]
        if spans:
            s, e = max(spans, key=lambda r: cover[r[0]:r[1]].mean() * min(1, (r[1] - r[0]) / (width * 0.008)))
            result.fish = (s + e) / 2 / width
            break

    mask = np.zeros(strip.shape[:2], bool)
    for colour in bars:
        if colour:
            mask |= match(strip, colour, tol)
    # The marker and the arrows sit on top of the bar, so bridge small gaps.
    spans = runs(mask.mean(axis=0) >= 0.45, max_gap=int(width * 0.05))
    s, e = max(spans, key=lambda r: r[1] - r[0]) if spans else (0, 0)
    result.sure = e - s >= width * 0.03
    if not result.sure and result.fish is not None:
        s, e = flat_bar(strip)
    if e - s >= width * 0.03 and on_track(strip, s, e):
        result.left, result.right = s / width, e / width
    return result


def on_track(strip, s, e):
    """The bar lies on a dark track. Stone, snow and clouds don't have one around them."""
    width = strip.shape[1]
    beside = np.concatenate((strip[:, :max(0, s - 2)], strip[:, e + 2:]), axis=1)
    if beside.shape[1] < width * 0.06:
        return True                        # the bar fills the track, so there is nothing to compare with
    return (np.median(beside, axis=0).max(axis=1) <= 84).mean() >= 0.6


def flat_bar(strip):
    """Fallback when the bar isn't its usual colour: the widest plain, bright grey block on the track."""
    middle = np.median(strip, axis=0).astype(np.int16)             # one colour per column
    plain = (np.abs(strip.astype(np.int16) - middle).max(axis=2) <= 10).mean(axis=0) >= 0.6
    grey = middle.max(axis=1) - middle.min(axis=1) <= 26
    bright = middle.min(axis=1) >= 70
    width = strip.shape[1]
    best = (0, 0)
    for s, e in runs(plain & grey & bright, max_gap=int(width * 0.05)):
        inside = middle[s:e][(plain & grey & bright)[s:e]]
        same = (np.abs(inside - np.median(inside, axis=0)).max(axis=1) <= 10).mean()
        if e - s >= width * 0.08 and same > 0.8 and e - s > best[1] - best[0]:
            best = (s, e)
    return best


def find_notes(area, colours, tol, min_width=0.008, max_width=0.16):
    """Find falling notes. Returned x/y are fractions of the notes area."""
    small = area[::2, ::2]
    h, w = small.shape[:2]
    if not h or not w:
        return []
    mask = np.zeros((h, w), bool)
    for colour in colours:
        if colour:
            mask |= match(small, colour, tol)
    found = []
    for y0, y1 in runs(mask.any(axis=1), max_gap=2):
        for x0, x1 in runs(mask[y0:y1].any(axis=0), max_gap=2):
            ys = np.flatnonzero(mask[y0:y1, x0:x1].any(axis=1))
            bw, bh = (x1 - x0) / w, (ys[-1] - ys[0] + 1) / h
            pixels = mask[y0:y1, x0:x1].sum()
            if min_width <= bw <= max_width and pixels >= 6:
                found.append(Blob((x0 + x1) / 2 / w, (y0 + ys[0] + y0 + ys[-1] + 1) / 2 / h, bw, bh))
    return found


def find_shake(area, colour, tol, ignore=None):
    """Find the SHAKE prompt: the densest patch of its text colour. Returns (x, y) or None."""
    mask = match(area[::2, ::2], colour, tol)
    if ignore is not None and ignore.shape == mask.shape:
        mask &= ~ignore
    h, w = mask.shape
    cell = max(4, w // 40)
    gh, gw = h // cell, w // cell
    if gh < 3 or gw < 3:
        return None
    grid = mask[:gh * cell, :gw * cell].reshape(gh, cell, gw, cell).sum(axis=(1, 3))
    total = np.zeros((gh + 1, gw + 1), np.int64)
    total[1:, 1:] = grid.cumsum(0).cumsum(1)
    k = 3
    windows = total[k:, k:] - total[:-k, k:] - total[k:, :-k] + total[:-k, :-k]
    gy, gx = np.unravel_index(windows.argmax(), windows.shape)
    if windows[gy, gx] < (cell * k) ** 2 * 0.04:
        return None
    ys, xs = np.nonzero(mask[gy * cell:(gy + k) * cell, gx * cell:(gx + k) * cell])
    return (gx * cell + xs.mean()) / w, (gy * cell + ys.mean()) / h


def static_mask(area, colour, tol):
    """Pixels that already have the prompt colour before casting (clouds, UI), grown slightly."""
    m = match(area[::2, ::2], colour, tol)
    g = m.copy()
    g[2:] |= m[:-2]; g[:-2] |= m[2:]
    g2 = g.copy()
    g2[:, 2:] |= g[:, :-2]; g2[:, :-2] |= g[:, 2:]
    return g2
