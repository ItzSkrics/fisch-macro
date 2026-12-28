"""Reads the reel bar in any skin: solid, gradient, patterned, dark, or on a track that isn't dark.

Every reel starts locked: the bar is centred and still, with the fish line exactly in the middle. That makes
it possible to learn what is bar, track and fish line from the first pictures, without knowing any colours.
"""
from __future__ import annotations

import numpy as np

from .plates import learn_plate
from .shapes import learn_shape
from .vision import Reel, runs

TRACK, BAR, FISH, OTHER = 0, 1, 2, 3
_AXIS = np.arange(32) * 8 + 4
_CUBE = np.stack(np.meshgrid(_AXIS, _AXIS, _AXIS, indexing="ij"), axis=-1).reshape(-1, 3).astype(np.int32)


def _palette(pixels, most=6, reach=22):
    """The main colours of some pixels, commonest first."""
    pixels = pixels.reshape(-1, 3).astype(np.int32)
    if len(pixels) > 4000:
        pixels = pixels[::len(pixels) // 4000]
    found, total = [], max(1, len(pixels))
    while len(pixels) and len(found) < most:
        keys, count = np.unique((pixels >> 4) @ np.array([256, 16, 1]), return_counts=True)
        top = keys[count.argmax()]
        near = pixels[((pixels >> 4) @ np.array([256, 16, 1])) == top]
        colour = np.median(near, axis=0)
        close = np.abs(pixels - colour).max(axis=1) <= reach
        if close.sum() < total * 0.04:
            break
        found.append(colour)
        pixels = pixels[~close]
    return found


def _distance(palette):
    return np.min([np.abs(_CUBE - c).max(axis=1) for c in palette], axis=0)


class Look:
    """What one reel looks like. Reads positions from a picture of the track."""

    def __init__(self, bar, track, fish, width):
        self.bar, self.track, self.fish, self.width = bar, track, fish, width
        d_bar, d_track = _distance(bar), _distance(track)
        lut = np.full(len(_CUBE), OTHER, np.uint8)
        lut[(d_track <= 34) & (d_track <= d_bar)] = TRACK
        lut[(d_bar <= 34) & (d_bar < d_track)] = BAR
        if fish is not None:
            d_fish = np.abs(_CUBE - fish).max(axis=1)
            lut[(d_fish <= 18) & (d_fish <= d_bar) & (d_fish <= d_track)] = FISH
        self.lut = lut
        self.last_fish, self.last_left = 0.5, 0.5 - width / 2
        self.change = (0.0, 0)             # a new bar width, and for how many pictures it has been seen
        self.lost = 0

    def classes(self, strip):
        s = strip >> 3
        return self.lut[(s[..., 0].astype(np.uint16) << 10) | (s[..., 1].astype(np.uint16) << 5) | s[..., 2]]

    def read(self, strip):
        kind = self.classes(strip)
        n = kind.shape[1]
        share = [(kind == k).mean(axis=0) for k in (TRACK, BAR, FISH, OTHER)]
        out = Reel()

        # Fish: a thin line over the full height, preferably near where it just was.
        lines = [r for r in runs(share[FISH] >= 0.6, 1) if r[1] - r[0] <= max(4, n * 0.02)]
        if lines:
            s, e = max(lines, key=lambda r: share[FISH][r[0]:r[1]].mean() - 0.8 * abs((r[0] + r[1]) / 2 / n - self.last_fish))
            out.fish = self.last_fish = (s + e) / 2 / n

        # Bar: a block of the expected width that isn't track. Effects and the fish may cover parts of it.
        w = max(3, round(self.width * n))
        value = share[BAR] + share[FISH] * 0.2 + share[OTHER] * 0.45 - share[TRACK]
        total = np.concatenate(([0.0], np.cumsum(value)))
        block = total[w:] - total[:-w]
        a = int(block.argmax())
        solid = share[TRACK] < 0.5
        if out.fish is not None and not (a <= out.fish * n <= a + w):
            solid = solid & ~(np.abs(np.arange(n) - out.fish * n) <= n * 0.012)       # the line alone isn't bar
        spans = [r for r in runs(solid, max(2, int(n * 0.012))) if r[1] - r[0] >= n * 0.04]
        if spans:
            s, e = max(spans, key=lambda r: min(r[1], a + w) - max(r[0], a))
            off = (e - s) - w
            if abs(off) <= max(2, n * 0.02):
                a, w = s, e - s                           # clean edges: use them as they are
                self.change = (0.0, 0)
            elif s < a + w and e > a:
                # Some rods grow or shrink the bar while reeling: believe it once it stays that way.
                seen, times = self.change
                size = (e - s) / n
                self.change = (size, times + 1) if abs(size - seen) < 0.012 else (size, 1)
                if self.change[1] >= 10 and 0.04 <= size <= 0.97:
                    self.width, a, w = size, s, e - s
        inside, beside = slice(a, a + w), np.r_[0:max(0, a - 2), min(n, a + w + 2):n]
        filled = 1 - share[TRACK][inside].mean()
        empty = share[TRACK][beside].mean() if len(beside) >= n * 0.05 else 1.0
        if filled >= 0.6 and empty >= 0.5 and (share[BAR][inside].mean() >= 0.25 or out.fish is not None):
            out.left, out.right, out.sure = a / n, (a + w) / n, True
            self.last_left = out.left
        else:
            out.fish = out.fish if empty >= 0.5 else None
        return out

    @property
    def plain(self):
        """The game's own look: a white bar on a dark track."""
        return bool(self.bar[0].min() >= 215 and self.track[0].max() <= 62)

    def describe(self):
        return "bar " + " ".join(_hex(c) for c in self.bar[:3]) + ", track " + " ".join(_hex(c) for c in self.track[:2])


def _off(strip, profile):
    """How far each column is from a pattern (one colour per row), 0 to 90."""
    return np.minimum(np.abs(strip.astype(np.int16) - profile[:, None]).max(axis=2), 90).mean(axis=0)


class Pattern:
    """A decorated skin. Knows how bar and track are shaded from top to bottom and what the fish marker looks like, and
    treats everything else (fangs, flowers, chains, glow) as something lying in front."""

    def __init__(self, bar, track, marker, mask, width, covered):
        self.bar, self.track, self.marker, self.mask = bar.astype(np.int16), track.astype(np.int16), marker.astype(np.int16), mask
        self.width, self.covered = width, covered         # covered: decoration that always lies over that part of the track
        self.dim = [np.round(self.bar * k).astype(np.int16) for k in (0.45, 0.65, 0.82)]      # the bar turns darker without the fish
        self.last_fish, self.change = 0.5, (0.0, 0)
        self.plain = False

    def fish_cost(self, strip):
        """How badly the marker fits at each column."""
        h, n = strip.shape[:2]
        k = self.mask.shape[1]
        half = k // 2
        wide = np.pad(strip.astype(np.int16), ((0, 0), (half, half), (0, 0)), mode="edge")
        cost = np.zeros(n, np.float32)
        for i in range(k):
            rows = self.mask[:, i]
            if rows.any():
                cost += np.minimum(np.abs(wide[rows, i:i + n] - self.marker[rows, i][:, None]).max(axis=2), 70).sum(axis=0)
        return cost / self.mask.sum()

    def hides(self, x, n):
        if len(self.covered) != n:
            return False
        at = int(min(n - 1, max(0, x * n)))
        near = self.covered[max(0, at - round(n * 0.03)):at + round(n * 0.03) + 1]
        return (at < n * 0.12 or at > n * 0.88) and bool(near.any())

    def classes(self, strip):
        """Per pixel: track, bar or something else, for modes that look for extra things on the track."""
        s = strip.astype(np.int16)
        track, bar = (np.abs(s - p[:, None]).max(axis=2) for p in (self.track, self.bar))
        return np.where(np.minimum(track, bar) > 40, OTHER, np.where(track < bar, TRACK, BAR)).astype(np.uint8)

    def columns(self, strip):
        track = _off(strip, self.track)
        bar = _off(strip, self.bar)
        dim = np.min([_off(strip, d) for d in self.dim], axis=0) + 5
        bar = np.minimum(bar, dim)
        return (track < 30) & (track < bar), (bar < 30) & (bar < track)

    def read(self, strip):
        out = Reel()
        if strip.shape[0] != len(self.track):
            return out
        n = strip.shape[1]
        cost = self.fish_cost(strip)
        near = cost + 45 * np.abs((np.arange(n) + 0.5) / n - self.last_fish)
        x = int(near.argmin())
        if cost[x] < 26:
            out.fish = self.last_fish = (x + 0.5) / n
        elif self.hides(self.last_fish, n):
            out.fish = self.last_fish                      # it went behind the decoration at the end of the track
        is_track, is_bar = self.columns(strip)
        value = np.where(is_track, -1.0, np.where(is_bar, 1.0, 0.4))
        if len(self.covered) == n:
            value[self.covered & ~is_track & ~is_bar] = 0.0
            value[self.covered & is_bar] = 0.0             # red flowers aren't a red bar
        w = max(3, round(self.width * n))
        total = np.concatenate(([0.0], np.cumsum(value)))
        block = total[w:] - total[:-w]
        a = int(np.flatnonzero(block >= block.max() - 1e-6).mean())
        # Settle the ends on real edges: track on one side, bar on the other.
        gap = max(2, round(n * 0.014))
        reach = max(3, round(n * 0.03))
        def edge(x, side):
            best = None
            for d in range(-reach, reach + 1):
                e = x + d
                out_, in_ = (slice(max(0, e - gap - 3), max(0, e - gap // 2)), slice(e + gap // 2, e + gap + 3)) if side < 0 else (slice(e + gap // 2, e + gap + 3), slice(max(0, e - gap - 3), max(0, e - gap // 2)))
                if is_track[out_].size and is_bar[in_].size and is_track[out_].mean() > 0.6 and is_bar[in_].mean() > 0.6:
                    if best is None or abs(d) < abs(best - x):
                        best = e
            return best
        def exact(e, side):
            """Between the last column that is track and the first that is bar."""
            lo, hi = max(0, e - gap - 3), min(n, e + gap + 3)
            t, b = np.flatnonzero(is_track[lo:hi]), np.flatnonzero(is_bar[lo:hi])
            if not len(t) or not len(b):
                return e
            return lo + ((t.max() + 1 + b.min()) / 2 if side < 0 else (b.max() + 1 + t.min()) / 2)
        left, right = edge(a, -1), edge(a + w, 1)
        left, right = (None if left is None else exact(left, -1)), (None if right is None else exact(right, 1))
        width = self.width * n
        if left is not None and right is not None:
            size = (right - left) / n
            if abs(size - self.width) > 0.012:
                seen, times = self.change
                self.change = (size, times + 1) if abs(size - seen) < 0.01 else (size, 1)
                if self.change[1] >= 10 and 0.04 <= size <= 0.97:
                    self.width = size
            else:
                self.change = (0.0, 0)
        elif left is not None:
            right = left + width
        elif right is not None:
            left = right - width
        else:
            left, right = float(a), float(a + w)
        inside = np.zeros(n, bool)
        inside[max(0, int(left)):max(1, int(right))] = True
        beside = ~inside & (~self.covered if len(self.covered) == n else True)
        if is_track[inside].mean() <= 0.3 and (is_bar[inside].mean() >= 0.2 and (beside.sum() < n * 0.04 or is_track[beside].mean() >= 0.35) or beside.sum() >= n * 0.1 and is_track[beside].mean() >= 0.6):
            out.left, out.right, out.sure = max(0.0, left / n), min(1.0, right / n), True
        else:
            out.fish = None
        return out

    def describe(self):
        middle = len(self.bar) // 2
        return f"decorated, bar {_hex(self.bar[middle])}, track {_hex(self.track[middle])}, fish {_hex(np.median(self.marker[self.mask], axis=0))}"


def learn_pattern(strips):
    """Look of a decorated reel in its locked start."""
    if len(strips) < 2 or strips[0].shape[0] < 8 or strips[0].shape[1] < 160:
        return None
    stack = np.stack(strips)
    if np.abs(stack.astype(np.int16) - stack[0]).max(axis=3).mean() > 9:
        return None
    still = np.median(stack, axis=0)
    h, n = still.shape[:2]
    c = (n - 1) / 2

    # The fish marker: whatever stands upright exactly in the middle, however it is shaped.
    k = max(7, round(n * 0.036)) | 1
    first = int(round(c)) - k // 2
    patch = still[:, first:first + k]
    core = np.median(patch[:, k // 2 - 1:k // 2 + 2], axis=1)
    alike = np.abs(patch - core[:, None]).max(axis=2) < 36
    mask = np.zeros_like(alike)
    for y in range(h):
        run = next((r for r in runs(alike[y]) if r[0] <= k // 2 < r[1]), None)
        if run and run[1] - run[0] < k - 1:
            mask[y, run[0]:run[1]] = True
    rows = mask.any(axis=1)
    if rows.mean() < 0.6 or mask.sum() < h * 1.2:
        return None
    xs = np.nonzero(mask)[1]
    if abs(xs.mean() - (c - first)) > max(1.6, n * 0.005):
        return None

    # The bar: the same distance left and right of the middle, everything beyond it is track.
    d = max(2, n // 220)
    smooth = np.stack([[np.convolve(still[y, :, z], np.ones(d) / d, "valid") for z in range(3)] for y in range(h)]).transpose(0, 2, 1)
    step = np.minimum(np.abs(smooth[:, d:] - smooth[:, :-d]).max(axis=2), 90).mean(axis=0)
    at = np.arange(len(step)) + d - 0.5
    halves = np.arange(max(6, n * 0.05), n * 0.46, 1.0)
    strength = np.minimum(np.interp(c - halves, at, step), np.interp(c + halves, at, step))
    margin, best = round(n * 0.075), None
    for i in np.argsort(-strength)[:60]:
        half = halves[i]
        if strength[i] < 9:
            break
        left, right = round(c - half), round(c + half) + 1
        skip = max(2, round(n * 0.012))
        sides = [np.arange(min(margin, max(0, left - skip - 6)), left - skip), np.arange(right + skip, max(n - margin, min(n, right + skip + 6)))]
        if min(len(x) for x in sides) < 5:
            continue
        ends = [np.median(still[:, x], axis=1) for x in sides]
        if np.abs(ends[0] - ends[1]).max(axis=1).mean() > 24:
            continue
        outer, inner = np.concatenate(sides), np.r_[left + skip:round(c) - k, round(c) + k:right - skip]
        track, bar = np.median(still[:, outer], axis=1), np.median(still[:, inner], axis=1)
        apart = np.abs(track - bar).max(axis=1).mean()
        if apart < 26:
            continue
        t, b = _off(still, track), _off(still, bar)
        is_track, is_bar = (t < 30) & (t < b), (b < 30) & (b < t)
        fits = is_track[outer].mean() + is_bar[inner].mean() - 1.5 * is_track[inner].mean() - 1.5 * is_bar[outer].mean()
        hem = np.r_[left + skip:left + 3 * skip, right - 3 * skip:right - skip]            # the bar's own ends must be bar
        rim = np.r_[max(0, left - 3 * skip):left - skip, right + skip:right + 3 * skip]     # and right next to it there must be track
        if is_track[rim].mean() < 0.6:
            continue
        if is_track[outer].mean() < 0.75 or is_bar[hem].mean() < 0.6 or is_track[inner].mean() > 0.12 or is_bar[outer].mean() > 0.1:
            continue
        if best is None or fits + strength[i] / 400 > best[0]:
            covered = np.zeros(n, bool)
            covered[np.r_[0:max(0, left - skip), min(n, right + skip):n]] = True
            covered &= ~is_track
            best = (fits + strength[i] / 400, bar, track, half, covered)
    if best is None:
        return None
    _, bar, track, half, covered = best
    look = Pattern(bar, track, patch, mask, 2 * half / n, covered)
    cost = look.fish_cost(still)
    others = np.abs(np.arange(n) - c) > max(4, n * 0.02)
    others &= ~covered
    if cost[~others].min() > 14 or cost[others].min() < cost[~others].min() + 7:
        return None                        # the marker can't be told from the rest
    seen = look.read(np.clip(still, 0, 255).astype(np.uint8))
    ok = seen.visible and abs((seen.left + seen.right) / 2 - 0.5) < 0.015 and abs(seen.fish - 0.5) < 0.012
    return look if ok else None


def _hex(c):
    return "#%02X%02X%02X" % tuple(int(round(float(v))) for v in c)


class Watch:
    """Keeps the latest few pictures of the track and learns the look as soon as they show a locked start."""

    def __init__(self, prefer=()):
        self.strips, self.last, self.prefer = [], -9.0, prefer

    def add(self, strip, now):
        if self.strips and strip.shape != self.strips[0].shape:
            self.strips = []
        if now - self.last < 0.025:
            return None
        self.last = now
        self.strips = [*self.strips[-2:], strip.copy()]
        return learn_look(self.strips, self.prefer) if len(self.strips) == 3 else None


def _mirror_edges(column):
    """Half width of a centred block with a clear edge on both sides at the same distance, and its strength."""
    n = len(column)
    c = (n - 1) / 2
    d = max(2, n // 260)
    smooth = np.stack([np.convolve(column[:, k], np.ones(d) / d, "valid") for k in range(3)], axis=1)
    step = np.abs(smooth[d:] - smooth[:-d]).max(axis=1)       # step[i]: change between i..i+d and i+d..i+2d
    at = np.arange(len(step)) + d - 0.5
    best = (0.0, 0.0)
    for half in np.arange(max(4, n * 0.035), n * 0.475, 1.0):
        left, right = np.interp(c - half, at, step), np.interp(c + half, at, step)
        strength = min(left, right) - 0.25 * abs(left - right)
        if strength > best[1]:
            best = (half, strength)
    return best


def learn_look(strips, prefer=()):
    """The look of a reel in its locked start, plain or decorated. None when these pictures don't show one.
    prefer: readers to try first, for a skin that was chosen by hand."""
    readers = {"shape": learn_shape, "colours": learn_colours, "pattern": learn_pattern, "plate": learn_plate}
    for name in prefer:
        look = readers[name](strips)
        if look is not None:
            return look
    shape = learn_shape(strips)
    if shape is not None:
        return shape
    look = learn_colours(strips)
    if look is not None and look.plain:
        return look
    pattern = learn_pattern(strips)
    if pattern is not None and pattern.covered.mean() > 0.02:
        return pattern                     # fangs and flowers lie on it, and those move by themselves
    plate = learn_plate(strips)            # the whole bar as a picture: the surest one, if the bar has any picture to it
    if plate is not None:
        return plate
    # Colours alone read every simple skin best. With decorations lying on the track they get confused.
    return look if look is not None else pattern


def learn_colours(strips):
    """Look of a reel in its locked start, from a few pictures of the track. None when this isn't one."""
    if not strips or strips[0].shape[0] < 6 or strips[0].shape[1] < 120:
        return None
    stack = np.stack(strips)
    if len(strips) > 1 and np.abs(stack.astype(np.int16) - stack[0]).max(axis=3).mean() > 9:
        return None                        # it moves, so it isn't locked
    still = np.median(stack, axis=0)
    h, n = still.shape[:2]
    middle = still[h // 5:h - h // 5]
    column = np.median(middle, axis=0)

    # The fish line: thin, exactly in the middle, over the full height.
    c = (n - 1) / 2
    near = max(3, round(n * 0.012))
    a, b = round(c - near), round(c + near) + 1
    around = np.median(np.concatenate((middle[:, a - near:a], middle[:, b:b + near]), axis=1).reshape(-1, 3), axis=0)
    apart = np.abs(middle[:, a:b].astype(np.int16) - around).max(axis=2) > 18
    line = [r for r in runs(apart.mean(axis=0) >= 0.8, 0) if r[1] - r[0] <= max(4, n * 0.016)]
    if not line:
        return None
    s, e = min(line, key=lambda r: abs((r[0] + r[1]) / 2 + a - 0.5 - c))
    if abs((s + e) / 2 + a - 0.5 - c) > max(1.5, n * 0.004):
        return None
    core = middle[:, a + s:a + e]
    fish = np.median(core.reshape(-1, 3), axis=0)

    half, strength = _mirror_edges(column)
    if strength < 13:
        return None
    left, right = round(c - half), round(c + half) + 1
    inner = np.concatenate((middle[:, left + 2:a + s - 1], middle[:, a + e + 1:right - 2]), axis=1)
    outer = [middle[:, 2:left - 2], middle[:, right + 2:n - 2]]
    if min(o.shape[1] for o in outer) < 3:
        return None
    ends = [np.median(o.reshape(-1, 3), axis=0) for o in outer]
    if np.abs(ends[0] - ends[1]).max() > 26:
        return None                        # the track looks the same on both sides; scenery rarely does
    outer = np.concatenate(outer, axis=1)
    bar, track = _palette(inner), _palette(outer)
    if not bar or not track:
        return None
    # A colour that both have can't tell them apart.
    own = [b for b in bar if min(np.abs(b - t).max() for t in track) > 14]
    if not own:
        return None
    look = Look(own, track, fish, (right - left) / n)
    seen = look.read(np.clip(still, 0, 255).astype(np.uint8))
    ok = seen.visible and abs((seen.left + seen.right) / 2 - 0.5) < 0.012 and abs(seen.fish - 0.5) < 0.012
    return look if ok else None
