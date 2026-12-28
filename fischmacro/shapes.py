"""Finds and reads reels by shape alone, for bars and tracks of any colour.

The track is see-through, so its colour depends on what is behind it. The bar and the fish marker aren't: they look
the same wherever they are. So the bar is remembered as a picture and searched for again, icons and gradients included.
The whole display is centred, which is how it is told apart from scenery: its edges come in mirrored pairs.
"""
from __future__ import annotations

import numpy as np

from .vision import Reel, runs

PER_BAR = 19.15                            # track length divided by bar height, the same at every size
PROGRESS = 0.5396                          # length of the progress bar, as a share of the track
MARKER = 0.0115                            # width of the fish marker, as a share of the track


def _steps(img, d):
    """How much each pixel differs from the one 2d to the right of it, centred: strong at upright edges."""
    a, b = img[:, :-2 * d], img[:, 2 * d:]
    out = np.zeros(img.shape[:2], np.uint8)
    out[:, d:-d] = np.maximum(a, b).__sub__(np.minimum(a, b)).max(axis=2)
    return out


def _tall(flags, high):
    """Share of True values in a window of `high` rows around every row."""
    high = max(3, int(round(high)))
    total = np.concatenate((np.zeros((1, flags.shape[1]), np.int32), np.cumsum(flags, axis=0, dtype=np.int32)))
    out = np.zeros(flags.shape, np.float32)
    first = high // 2
    count = flags.shape[0] - high + 1
    if count > 0:
        out[first:first + count] = (total[high:] - total[:-high]) / high
    return out


def locate_mirrored(img, area):
    """Where the track may be, best first, as [x0, y0, x1, y1] fractions of the window. `img` shows `area` of the window."""
    H, W = img.shape[:2]
    centre = (0.5 - area[0]) / (area[2] - area[0]) * W
    c = int(round(centre))
    whole = W / (area[2] - area[0])
    far = min(c, W - c, int(whole * 0.30)) - 3
    if far < 100 or H < 60:
        return []
    small = img[::2]
    edge = _steps(small[:, c - far - 2:c + far + 2], 1)
    wide = np.maximum(np.maximum(edge[:, 1:-1], edge[:, :-2]), edge[:, 2:])
    middle = far + 1
    pairs = np.minimum(wide[:, middle - 1::-1][:, :far], wide[:, middle:middle + far]) >= 8        # column k: half a length of k
    options = []
    for half in range(int(whole * 0.11), far, 2):
        high = 2 * half / PER_BAR / 2      # height of the bar, in rows of the half-height picture
        if high < 5:
            continue
        track = _tall(pairs[:, max(0, half - 1):half + 2], high * 0.7).max(axis=1)
        if track.max() < 0.8:
            continue
        k = int(round(half * PROGRESS))
        progress = _tall(pairs[:, k - 2:k + 3], max(3, high * 0.2)).max(axis=1)
        down = int(round(high * 1.426))
        near = max(1, int(round(high * 0.12)))
        below = np.max([np.concatenate((progress[down + j:], np.zeros(down + j, np.float32))) for j in range(-near, near + 1)], axis=0)
        bar = _tall(pairs[:, int(half * 0.05):int(half * 0.96)], high * 0.8).max(axis=1)
        # Usually the progress bar proves it. White on white it can't be seen; then the bar has to be centred too.
        proof = (below >= 0.75) | ((bar >= 0.9) & (track >= 0.9))
        score = np.where((track >= 0.8) & proof, track + below + bar, 0)
        top = score.max()
        if top:
            rows = np.flatnonzero(score >= top - 1e-6)
            options.append((float(top), half, float(rows[len(rows) // 2]) * 2 + 1, high * 2))
    out = []
    sx, sy = (area[2] - area[0]) / W, (area[3] - area[1]) / H
    for _, half, y, high in sorted(options, reverse=True):
        if len(out) == 3 or any(abs(half - o[0]) < half * 0.03 for o in out):
            continue
        out.append((half, y, high))
    found = []
    for half, y, high in out:
        half, y = _settle(img, centre, half, y, high)
        found.append([round(v, 5) for v in (area[0] + (centre - half) * sx, area[1] + (y - high * 0.36) * sy,
                                            area[0] + (centre + half) * sx, area[1] + (y + high * 0.36) * sy)])
    return found


def frame_area(reel, aspect):
    """The part of the window with the ends of the track and of the progress bar under it. aspect: window width / height."""
    x0, y0, x1, y1 = reel
    high, extra = (x1 - x0) * aspect / PER_BAR, (x1 - x0) * 0.02
    mid = (y0 + y1) / 2
    return [max(0.0, x0 - extra), mid - high * 0.5, min(1.0, x1 + extra), min(1.0, mid + high * 1.62)]


def framed(img, reel, aspect):
    """How much of the display's outline is there: 1 for the ends of the track, 1 for the ends of the progress bar.
    Everything else on it changes, moves or gets covered; these four edges stay for as long as the reel is on."""
    H, W = img.shape[:2]
    x0, y0, x1, y1 = frame_area(reel, aspect)
    if H < 12 or W < 100:
        return 0
    half, mid = (reel[2] - reel[0]) / 2, (reel[0] + reel[2]) / 2
    high = (reel[2] - reel[0]) * aspect / PER_BAR / (y1 - y0) * H
    row = ((reel[1] + reel[3]) / 2 - y0) / (y1 - y0) * H
    found = 0
    for share, y, tall in ((1.0, row, 0.62), (PROGRESS, row + 1.426 * high, 0.17)):
        a, b = max(0, int(round(y - tall * high / 2))), max(2, int(round(y + tall * high / 2)) + 1)
        both = []
        for side in (-1, 1):
            x = int(round((mid + side * half * share - x0) / (x1 - x0) * W))
            near = max(3, int(W * 0.004))
            piece = _steps(img[a:b, max(0, x - near - 2):x + near + 3], 1)
            if piece.shape[1] < 4 or not piece.shape[0]:
                return 0
            best = (np.maximum(piece[:, 1:], piece[:, :-1]) >= 9).mean(axis=0).max()
            both.append(best >= 0.8)
        found += all(both)
    return found


def _settle(img, centre, half, y, high):
    """Exact ends of the track, and its exact middle row."""
    band = img[max(0, int(y - high * 0.3)):int(y + high * 0.3)]
    line = np.mean(_steps(band, 1).clip(0, 60), axis=0)
    options = np.arange(half - 4, half + 4.1, 0.5)
    at = np.arange(len(line)) + 0.5
    strength = [min(np.interp(centre - o, at, line), np.interp(centre + o, at, line)) for o in options]
    half = float(options[int(np.argmax(strength))])
    # The rows over which the ends are visible are the rows of the track.
    x = [int(centre - half), int(centre + half)]
    a, b = max(0, int(y - high * 0.8)), int(y + high * 0.8)
    edge = np.minimum(*[_steps(img[a:b, max(0, q - 4):q + 5], 1).max(axis=1) for q in x]) >= 8
    # At the start of a reel the bar's own ends are mirrored too. They stand out more than those of a see-through track.
    c, far = int(round(centre)), int(half * 0.96)
    wide = _steps(img[a:b, c - far - 2:c + far + 3], 1)
    wide = np.maximum(np.maximum(wide[:, 1:-1], wide[:, :-2]), wide[:, 2:])
    pairs = np.minimum(wide[:, far + 1::-1][:, :far], wide[:, far + 1:][:, :far]) >= 14
    share = pairs.sum(axis=0) / high
    k = int(share[int(half * 0.08):].argmax()) + int(half * 0.08)
    if share[k] >= 0.85:
        ends = max(runs(pairs[:, k], 1), key=lambda q: q[1] - q[0])
        if 0.85 * high <= ends[1] - ends[0] <= 1.12 * high:
            return half, a + (ends[0] + ends[1]) / 2
    spans = [q for q in runs(edge, 2) if q[0] - high * 0.3 <= y - a <= q[1] + high * 0.3]
    if not spans:
        return half, y
    s, e = max(spans, key=lambda q: q[1] - q[0])
    return half, a + (s + e) / 2 if high * 0.6 <= e - s <= high * 1.1 else y


def _even(line):
    """A row of colours without anything narrow that stands out of it."""
    k = max(3, len(line) // 4) | 1
    padded = np.pad(line, ((k // 2, k // 2), (0, 0)), mode="edge")
    return np.float32(np.median(np.lib.stride_tricks.sliding_window_view(padded, k, axis=0), axis=2))


def _columns(strip):
    """One colour per column. A mean, because icons on the bar then count in proportion."""
    return strip[::2].mean(axis=0, dtype=np.float32)


class Shape:
    """One reel, remembered as a picture of its bar and the colours of its marker from top to bottom."""
    STEP = 3
    ignore = None                  # (place, half width) of something that lies on it, set by a mode

    def __init__(self, bar, fish, thick, width):
        self.bar, self.fish, self.thick, self.width = bar, fish, thick, width        # bar: colours along it, 0 to 1
        # How the bar looks while the fish isn't on it. The usual one is known, others are learned when they are seen.
        self.offs = [np.tile(np.float32((110, 22, 26)), (len(bar), 1))] if bar.min() >= 215 else []
        self.last_fish, self.last_left = 0.5, 0.5 - width / 2
        self.change, self.strange = (0.0, 0), []
        self.missing = 0

    @property
    def plain(self):
        """The game's own look."""
        return bool(self.bar.min() >= 215 and np.abs(np.median(self.fish, axis=0) - (67, 75, 91)).max() <= 20)

    def picture(self, bar, count):
        at = (np.arange(count) + 0.5) / count * len(bar) - 0.5
        return np.stack([np.interp(at, np.arange(len(bar)), bar[:, k]) for k in range(3)], axis=1).astype(np.float32)

    def classes(self, strip):
        """Per pixel: track, bar or something else, for modes that look for extra things on the track."""
        n = strip.shape[1]
        a, w = int(self.last_left * n), max(3, int(self.width * n))
        out = np.zeros(strip.shape[:2], np.uint8)
        a, b = max(0, a), min(n, a + w)
        part = strip[:, a:b].astype(np.float32)
        off = np.min([np.abs(part - self.picture(p, w)[None, :b - a]).max(axis=2) for p in [self.bar, *self.offs]], axis=0)
        if (off < 40).mean() < 0.5:                    # it has just changed its colour: compare it with itself
            off = np.abs(part - _even(np.median(part, axis=0))[None]).max(axis=2)
        out[:, a:b] = np.where(off < 40, 1, 3)
        return out

    def find_fish(self, strip):
        n = strip.shape[1]
        k = max(2, int(round(self.thick * n)))
        fish = self.fish
        if len(fish) != strip.shape[0]:
            fish = fish[(np.arange(strip.shape[0]) * len(fish) // strip.shape[0])]
        off = np.minimum(np.abs(strip[::2].astype(np.int16) - fish[::2, None]).max(axis=2), 70).mean(axis=0, dtype=np.float32)
        total = np.concatenate(([0.0], np.cumsum(off, dtype=np.float64)))
        inner = (total[k:] - total[:-k]) / k                          # cost of a marker starting at each column
        m = len(inner)
        # What is beside it must look different, or it's a wide dark patch and not a line. Some markers have a soft
        # glow, so the most different place within twice its width counts, not the first pixel next to it.
        reach = max(4, int(round(2.4 * k)))
        soft = np.concatenate((np.full(reach, 45.0), (off[:-1] + off[1:]) / 2, np.full(reach + k, 45.0)))
        top = np.lib.stride_tricks.sliding_window_view(soft, reach).max(axis=1)
        left, right = top[:m], top[reach + k:reach + k + m]
        alone = np.minimum(left, right) - inner
        x = (np.arange(m) + k / 2) / n
        cost = inner + np.clip(24 - alone, 0, 40) + 45 * np.minimum(np.abs(x - self.last_fish), 0.4)
        i = int(cost.argmin())
        near = np.abs(np.arange(m) - i) <= max(1, k // 3)
        if inner[i] > (36 if alone[i] > 18 else 24) or (alone[i] < 6 and abs(x[i] - self.last_fish) > 0.03):
            return None
        weight = np.clip(inner[i] + 12 - inner[near], 0, None)
        return float((x[near] * weight).sum() / weight.sum())

    def _fit(self, line, skip, bar, near=None):
        """Best place for the bar's picture: (left edge in columns, cost)."""
        n, s = len(line), self.STEP
        w = max(6, self.width * n)
        coarse = line[:n // s * s].reshape(-1, s, 3).mean(axis=1)
        use = ~skip[:n // s * s].reshape(-1, s).any(axis=1)
        k = max(3, int(round(w / s)))
        if k >= len(coarse):
            return 0.0, 0.0
        pic = self.picture(bar, k)
        view = np.lib.stride_tricks.sliding_window_view(coarse, k, axis=0).transpose(0, 2, 1)
        off = np.minimum(np.abs(view - pic).max(axis=2), 70)
        seen = np.lib.stride_tricks.sliding_window_view(use, k)
        cost = (off * seen).sum(axis=1) / np.maximum(1, seen.sum(axis=1))
        # More bar right outside its ends means it lies further to that side, whatever glows on it.
        q, places = max(2, len(coarse) // 45), len(cost)
        for end, first in ((pic[0], -3 * q), (pic[-1], k)):
            same = np.concatenate(([0], np.cumsum((np.abs(coarse - end).max(axis=1) < 20) & use)))
            x = np.arange(places) + first
            cost = cost + 16 * np.minimum(1, (same[np.clip(x + 3 * q, 0, len(coarse))] - same[np.clip(x, 0, len(coarse))]) / q)
        if near is not None:
            cost = cost + 30 * np.abs(np.arange(len(cost)) * s / n - near)
        i = int(cost.argmin())
        # Finer, one column at a time.
        W = int(round(w))
        pic = self.picture(bar, W)
        best = (float(i * s), 1e9)
        for a in range(max(0, i * s - s - 1), min(n - W, i * s + s + 1) + 1):
            use = ~skip[a:a + W]
            c = np.minimum(np.abs(line[a:a + W] - pic).max(axis=1), 70)[use]
            c = float(c.mean()) if len(c) else 1e9
            if c < best[1]:
                best = (float(a), c)
        return best

    def _edges(self, line, left):
        """Left and right end of the bar where the picture really changes, close to where the bar was found."""
        n = len(line)
        d = max(2, n // 350)
        step = np.zeros(n + 1, np.float32)
        smooth = np.concatenate((np.zeros((1, 3), np.float32), np.cumsum(line, axis=0)))
        mean = (smooth[d:] - smooth[:-d]) / d
        step[d:n + 1 - d] = np.abs(mean[d:] - mean[:-d]).max(axis=1)
        out = []
        for x in (left, left + self.width * n):
            reach = max(4, int(n * 0.022))
            a, b = max(d, int(x) - reach), min(n + 1 - d, int(x) + reach + 1)
            if b - a < 3:
                out.append(None)
                continue
            piece = step[a:b]
            i = int(piece.argmax())
            out.append(a + i if piece[i] >= 12 else None)
        return out

    def read(self, strip):
        out = Reel()
        n = strip.shape[1]
        if n < 100 or strip.shape[0] < 4:
            return out
        out.fish = self.find_fish(strip)
        line = _columns(strip)
        skip = np.zeros(n, bool)
        for f in {out.fish, self.last_fish if out.fish is None else out.fish}:
            if f is not None:
                skip[max(0, int((f - self.thick * 1.7) * n)):int((f + self.thick * 1.7) * n) + 2] = True
        if self.ignore:                    # something a mode knows about lies there
            skip[max(0, int((self.ignore[0] - self.ignore[1]) * n)):int((self.ignore[0] + self.ignore[1]) * n) + 1] = True
        left, cost = self._fit(line, skip, self.bar)
        if cost > 17:                      # it may have changed its colour because the fish isn't on it
            other = None
            for bar in self.offs + [self.bar * k for k in (0.8, 0.65, 0.45)]:
                a, c = self._fit(line, skip, bar, self.last_left)
                if other is None or c < other[1]:
                    other = (a, c)
            if other[1] < min(cost - 4, 17):
                left, cost = other
            elif cost > 24:
                left, cost = self._by_edges(line, skip)
        reach = 0.07 + 0.03 * self.missing
        if abs(left / n - self.last_left) > reach and self.missing < 8:
            # A bar can't jump. If there still are two ends where it just was, it only changed its colour, and what fits
            # better somewhere else is a piece of the track.
            here = self._by_edges(line, skip, reach + 0.02)
            if here[1] < 24:
                left, cost = here
            elif cost > 9:                 # not sure: better none for a moment than a wrong one, the bar's own motion goes on
                cost = 99.0
        if cost > 24:
            self.missing += 1
            out.fish = out.fish if self.missing < 12 else None
            return out
        self.missing = 0
        width = self.width * n
        a, b = self._edges(line, left)
        fish = None if out.fish is None else out.fish * n
        clear = lambda e: e is not None and (fish is None or abs(e - fish) > n * 0.02)
        if clear(a) and clear(b):
            size = (b - a) / n
            if abs(size - self.width) > 0.006:
                seen, times = self.change
                self.change = (size, times + 1) if abs(size - seen) < 0.006 else (size, 1)
                if self.change[1] >= 8 and 0.04 <= size <= 0.97:
                    self.width, self.change = size, (0.0, 0)         # some rods grow or shrink the bar while reeling
            else:
                self.change = (0.0, 0)
                left, width = float(a), float(b - a)
        out.left, out.right, out.sure = max(0.0, left / n), min(1.0, (left + width) / n), True
        self.last_left = out.left
        if out.fish is not None:
            self.last_fish = out.fish
        return out

    def like(self, other):
        """The same skin again: takes over how it looks without the fish, which can't be seen at the start of a reel."""
        if isinstance(other, Shape) and other.offs and np.abs(self.bar - other.bar).max(axis=1).mean() < 20:
            self.offs = list(other.offs)

    def _by_edges(self, line, skip, within=None):
        """The bar has a colour never seen before: find it by its two ends, then remember this look as well."""
        n, w = len(line), self.width * len(line)
        d = max(2, n // 350)
        step = np.zeros(n + 1, np.float32)
        step[d:n + 1 - d] = [np.abs(line[i:i + d].mean(axis=0) - line[i - d:i].mean(axis=0)).max() for i in range(d, n + 1 - d)]
        hidden = np.concatenate((skip, [False]))
        W = int(round(w))
        if W >= n:
            return 0.0, 99.0
        # One end may be behind the marker; the other one then has to do.
        step = np.minimum(step, 40)        # clear is clear: a glaring edge of something else isn't better proof
        a, b = step[:n - W], step[W:n]
        ha, hb = hidden[:n - W], hidden[W:n]
        both = np.where(ha & ~hb, b * 0.65, np.where(hb & ~ha, a * 0.65, np.minimum(a, b)))
        away = np.abs(np.arange(len(both)) / n - self.last_left)
        both = both - 60 * away - 900 * np.maximum(0, away - 0.02 - 0.02 * self.missing)       # it can't have gone far
        if within is not None:
            both[away > within] = -1
        i = int(both.argmax())
        if both[i] < 16:
            self.strange = []
            return 0.0, 99.0
        self.strange.append(self._cut(line, i, W))
        if len(self.strange) >= 6:
            look, self.strange = np.float32(np.median(self.strange, axis=0)), []
            even = _even(look)                         # something small that lay on it just then isn't part of its look
            odd = np.abs(look - even).max(axis=1) > 34
            odd[:len(look) // 16 + 1] = odd[-(len(look) // 16) - 1:] = False
            look[odd] = even[odd]
            self.offs = [o for o in self.offs if np.abs(o - look).max(axis=1).mean() > 14][-3:] + [look]
        return float(i), 10.0

    def _cut(self, line, a, w):
        at = a + (np.arange(len(self.bar)) + 0.5) / len(self.bar) * w - 0.5
        return np.stack([np.interp(at, np.arange(len(line)), line[:, k]) for k in range(3)], axis=1)

    def describe(self):
        spots = [self.bar[int(len(self.bar) * q)] for q in (0.05, 0.3, 0.7, 0.95)]
        return "by shape, bar " + " ".join("#%02X%02X%02X" % tuple(int(round(float(v))) for v in c) for c in spots) + \
            ", fish #%02X%02X%02X" % tuple(int(v) for v in self.fish[len(self.fish) // 2])


def learn_shape(strips):
    """The look of a reel in its locked start: the bar is centred and still, with the marker exactly in its middle."""
    if len(strips) < 2 or strips[0].shape[0] < 8 or strips[0].shape[1] < 160:
        return None
    stack = np.stack(strips)
    still = np.median(stack, axis=0).astype(np.float32)
    h, n = still.shape[:2]
    c = (n - 1) / 2

    # The marker: solid, over the full height, exactly in the middle, and unlike what is around it.
    k = max(2, int(round(MARKER * n)))
    a = int(round(c - (k - 1) / 2))
    core = still[:, a + (k > 4):a + k - (k > 4)]
    fish = np.median(core, axis=1)         # one colour per row: some markers fade from one colour into another
    if (np.abs(core - fish[:, None]).max(axis=2) <= 34).mean() < 0.9:
        return None

    # The bar's ends: upright edges over the full height, at the same distance left and right.
    d = max(1, n // 700)
    edge = _steps(still.astype(np.uint8), d)
    line = np.minimum(edge, 70).mean(axis=0)
    solid = (edge >= 9).mean(axis=0)
    halves = np.arange(max(6, int(n * 0.045)), int(n * 0.488))
    l, r = np.round(c - halves).astype(int), np.round(c + halves + 0.01).astype(int)
    best = lambda q, x: np.maximum(np.maximum(q[x], q[np.clip(x - 1, 0, n - 1)]), q[np.clip(x + 1, 0, n - 1)])
    strength = np.minimum(best(line, l), best(line, r))
    full = np.minimum(best(solid, l), best(solid, r)) >= 0.85
    for i in np.argsort(-np.where(full, strength, 0))[:12]:
        if not full[i] or strength[i] < 11:
            break
        half = _exact(line, c, halves[i])
        left, right = c - half + 0.5, c + half + 0.5
        found = _build(still, stack, fish, k, left, right)
        if found:
            return found
    return None


def _exact(line, c, half):
    at = np.arange(half - 2, half + 2.1, 0.5)
    x = np.arange(len(line))
    value = [np.interp(c - q, x, line) + np.interp(c + q, x, line) for q in at]
    top = np.flatnonzero(np.array(value) >= max(value) - 0.5)
    return float(at[top].mean())


def _build(still, stack, fish, k, left, right):
    h, n = still.shape[:2]
    a, b = int(round(left)) + 2, int(round(right)) - 2
    if b - a < 8 * k or a < 4 or b > n - 4:
        return None
    inner = still[:, a:b]
    middle = np.median(inner, axis=0)
    # A bar is the same from top to bottom, apart from an icon or two, and it hides the moving world behind it.
    even = (np.abs(inner - middle).max(axis=2) <= 16).mean(axis=0) >= 0.7
    if even.mean() < 0.72:
        return None
    if np.abs(stack[:, :, a:b].astype(np.int16) - inner.astype(np.int16)).max(axis=3).mean() > 7:
        return None
    # Its colours change slowly along it, and differ from what is next to it.
    smooth = np.abs(np.diff(middle[even], axis=0)).max(axis=1)
    if (smooth > 14).mean() > 0.06:
        return None
    line = _columns(still)
    gap = max(3, n // 150)
    for e, side in ((int(round(left)), -1), (int(round(right)), 1)):
        out_ = line[max(0, e - 2 * gap):max(1, e - 2)] if side < 0 else line[e + 2:e + 2 * gap]
        in_ = line[e + 2:e + 2 * gap] if side < 0 else line[max(0, e - 2 * gap):e - 2]
        if not len(out_) or np.abs(np.median(out_, axis=0) - np.median(in_, axis=0)).max() < 14:
            return None
    # The bar's colours without the marker: under it goes what lies beside it, or the icon that sits there.
    c = (n - 1) / 2
    count = 160
    keep = np.abs(np.arange(n) - c) > k * 1.2
    around = np.flatnonzero(keep & (np.abs(np.arange(n) - c) < k * 3))
    if (np.abs(np.median(still[:, around], axis=1) - fish).max(axis=1) >= 12).mean() < 0.5:
        return None                        # no line there, just more of the same
    at = left + (np.arange(count) + 0.5) / count * (right - left) - 0.5
    known = np.flatnonzero(keep & (np.arange(n) >= left + 1) & (np.arange(n) <= right - 2))
    bar = np.stack([np.interp(at, known, line[known, q]) for q in range(3)], axis=1)
    look = Shape(bar, fish.astype(np.int16), k / n, (right - left) / n)
    seen = look.read(np.clip(still, 0, 255).astype(np.uint8))
    ok = seen.visible and abs((seen.left + seen.right) / 2 - 0.5) < 0.012 and abs(seen.fish - 0.5) < 0.012
    look.change, look.missing = (0.0, 0), 0
    return look if ok else None
