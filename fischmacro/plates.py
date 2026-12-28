"""Reads reels whose bar is a detailed picture, also when it is about as dark as the track, like Black Fairy's guitar neck.

The bar hides what is behind it, so it looks the same everywhere. While the reel is still locked the bar is cut out
as a picture, every row of it, and from then on it is searched for as a whole.
"""
from __future__ import annotations

import numpy as np

from .vision import Reel, runs

X, Y = 3, 2                                # pixels taken together in the first, rough search


def _small(img):
    h, n = img.shape[0] // Y * Y, img.shape[1] // X * X
    return img[:h, :n].astype(np.float32).reshape(h // Y, Y, n // X, X, 3).mean(axis=(1, 3))


def _uprights(img, d):
    """Per column: over how much of the height there is an upright edge, 0 to 1, and how strong it is."""
    img = img.astype(np.int16)
    step = np.zeros(img.shape[:2], np.int16)
    step[:, d:-d] = np.abs(img[:, 2 * d:] - img[:, :-2 * d]).max(axis=2)
    return (step >= 9).mean(axis=0), np.minimum(step, 60).mean(axis=0)


class Plate:
    plain = False
    ignore = None                  # (place, half width) of something that lies on it, set by a mode

    def __init__(self, bar, marker, mask):
        self.bar, self.marker, self.mask = bar.astype(np.int16), marker.astype(np.int16), mask
        self.width = None                  # share of the track, set once the track's length is known
        self.others = []                   # how the bar looks at other moments, e.g. glowing
        self.last_fish, self.last_left = 0.5, None
        self.hidden = self.missing = 0
        self.strange = []
        # The marker lay over the middle of the bar when it was cut out, so that part isn't known.
        w, k = bar.shape[1], marker.shape[1]
        self.known = np.ones(w, bool)
        self.known[max(0, w // 2 - k // 2 - 2):w // 2 + k // 2 + 3] = False
        self.rough = [self._rough(self.bar)]

    def _rough(self, bar):
        n = bar.shape[1] // X * X
        return _small(bar), self.known[:n].reshape(-1, X).all(axis=1)

    # --- the fish ----------------------------------------------------------------------
    def fish_cost(self, strip):
        n, k = strip.shape[1], self.mask.shape[1]
        wide = np.pad(strip.astype(np.int16), ((0, 0), (k // 2, k // 2), (0, 0)), mode="edge")
        cost = np.zeros(n, np.float32)
        for i in range(k):
            rows = self.mask[:, i]
            if rows.any():
                cost += np.minimum(np.abs(wide[rows, i:i + n] - self.marker[rows, i][:, None]).max(axis=2), 80).sum(axis=0)
        return cost / self.mask.sum()

    def find_fish(self, strip):
        n = strip.shape[1]
        if not self.hidden:                # usually it is still close to where it was
            a, b = max(0, int((self.last_fish - 0.08) * n)), min(n, int((self.last_fish + 0.08) * n))
            cost = self.fish_cost(strip[:, a:b])
            x = int(cost.argmin())
            if cost[x] < 18 and 2 < x < b - a - 3:
                return (a + x + 0.5) / n
        cost = self.fish_cost(strip)
        near = cost + 40 * np.minimum(np.abs((np.arange(n) + 0.5) / n - self.last_fish), 0.5)
        x = int(near.argmin())
        return (x + 0.5) / n if cost[x] < 30 else None

    # --- the bar -----------------------------------------------------------------------
    def _place(self, strip, hide, near=True):
        """(left edge in pixels, cost) of the best place for the bar's picture. hide: pixels something lies in front of."""
        n, w = strip.shape[1], self.bar.shape[1]
        first = 0
        if near:                           # it can't have gone far since the last picture
            first = max(0, int((self.last_left - 0.12) * n)) // X * X
            until = min(n, int((self.last_left + 0.12) * n) + w)
            if until - first < w + 4 * X:
                first, until = max(0, until - w - 8 * X) // X * X, until
            a, cost = self._place(strip[:, first:until], hide[first:until], False) if until - first > w + X else (0, 99.0)
            return (a + first, cost) if cost < 11 else self._place(strip, hide, False)
        small = _small(strip)
        use = ~hide[:small.shape[1] * X].reshape(-1, X).any(axis=1)
        best = (0, 99.0, 0)
        for which, (pic, known) in enumerate(self.rough):
            k = pic.shape[1]
            if k > small.shape[1]:
                continue
            view = np.lib.stride_tricks.sliding_window_view(small, k, axis=1).transpose(1, 0, 3, 2)      # places, rows, columns, rgb
            seen = np.lib.stride_tricks.sliding_window_view(use, k) & known
            off = np.minimum(np.abs(view - pic).max(axis=3), 45).mean(axis=1)
            cost = (off * seen).sum(axis=1) / np.maximum(1, seen.sum(axis=1))
            i = int(cost.argmin())
            if cost[i] < best[1]:
                best = (i * X, float(cost[i]), which)
        a0, _, which = best
        bar = self.bar if which == 0 else self.others[which - 1]
        rows, exact = strip[::2].astype(np.int16), (a0, 99.0)
        for a in range(max(0, a0 - X), min(n - w, a0 + X) + 1):
            see = self.known & ~hide[a:a + w]
            if see.sum() > w * 0.4:
                c = float(np.minimum(np.abs(rows[:, a:a + w][:, see] - bar[::2][:, see]).max(axis=2), 45).mean())
                if c < exact[1]:
                    exact = (a, c)
        return exact

    def _by_ends(self, strip, hide):
        """Its picture changed, for example because it glows: find it by its two upright ends, and remember this look too."""
        n, w = strip.shape[1], self.bar.shape[1]
        share, _ = _uprights(strip, 1)
        share = np.maximum(share, np.maximum(np.r_[share[1:], 0], np.r_[0, share[:-1]]))
        a, b = share[:n - w].copy(), share[w - 1:n - 1].copy()
        ha, hb = hide[:n - w], hide[w - 1:n - 1]
        both = np.where(ha & ~hb, b * 0.85, np.where(hb & ~ha, a * 0.85, np.minimum(a, b)))
        away = np.abs(np.arange(len(both)) / n - self.last_left)
        both = both - 1.5 * away - 12 * np.maximum(0, away - 0.02 - 0.02 * self.missing)
        i = int(both.argmax())
        if both[i] < 0.6:
            self.strange = []
            return None
        self.strange.append(strip[:, i:i + w].copy())
        if len(self.strange) >= 5:
            look = np.median(self.strange, axis=0).astype(np.int16)
            self.others, self.strange = [*self.others[-2:], look], []
            self.rough = [self.rough[0], *map(self._rough, self.others)]
        return i

    def read(self, strip):
        out = Reel()
        n = strip.shape[1]
        if strip.shape[0] != self.bar.shape[0] or n <= self.bar.shape[1]:
            return out
        self.width = self.bar.shape[1] / n
        if self.last_left is None:
            self.last_left = 0.5 - self.width / 2
        out.fish = self.find_fish(strip)
        at = (self.last_fish if out.fish is None else out.fish) * n
        hide = np.abs(np.arange(n) + 0.5 - at) <= self.mask.shape[1] / 2 + 2
        if self.ignore:
            hide[max(0, int((self.ignore[0] - self.ignore[1]) * n)):int((self.ignore[0] + self.ignore[1]) * n) + 1] = True
        a, cost = self._place(strip, hide, self.missing == 0)
        if cost > 15 or abs(a / n - self.last_left) > 0.09 + 0.03 * self.missing:
            b = self._by_ends(strip, hide)
            if b is not None:
                a, cost = b, 10.0
        if cost > 22:
            self.missing += 1
            out.fish = out.fish if self.missing < 12 else None
            return out
        self.missing = 0
        out.left, out.right, out.sure = a / n, (a + self.bar.shape[1]) / n, True
        self.last_left = out.left
        if out.fish is not None:
            self.last_fish, self.hidden = out.fish, 0
        elif self.hidden < 250:                            # behind smoke or a flash; it is stunned then, so it stays there
            self.hidden += 1
            out.fish = self.last_fish
        return out

    def like(self, other):
        if isinstance(other, Plate) and other.bar.shape == self.bar.shape and np.abs(other.bar - self.bar).max(axis=2).mean() < 12:
            self.others = list(other.others)
            self.rough = [self.rough[0], *map(self._rough, self.others)]

    def classes(self, strip):
        """Per pixel: track, bar or something else, for modes that look for extra things on the track."""
        n, w = strip.shape[1], self.bar.shape[1]
        a = int(round((self.last_left or 0) * n))
        out = np.zeros(strip.shape[:2], np.uint8)
        piece = strip[:, a:a + w].astype(np.int16)
        off = np.min([np.abs(piece - p[:, :piece.shape[1]]).max(axis=2) for p in [self.bar, *self.others]], axis=0)
        out[:, a:a + piece.shape[1]] = np.where(off < 40, 1, 3)
        return out

    def describe(self):
        c = np.median(self.bar.reshape(-1, 3), axis=0)
        return "by its picture, bar #%02X%02X%02X" % tuple(int(v) for v in c)


def learn_plate(strips):
    """The look of a reel in its locked start, from a few pictures of the track. None when this isn't one."""
    if len(strips) < 2 or strips[0].shape[0] < 12 or strips[0].shape[1] < 200:
        return None
    stack = np.stack(strips)
    if np.abs(stack.astype(np.int16) - stack[0]).max(axis=3).mean() > 9:
        return None                        # it moves, so it isn't locked
    still = np.median(stack, axis=0).astype(np.int16)
    h, n = still.shape[:2]
    c = (n - 1) / 2

    # The marker: what stands upright in the middle, and is clearly lighter or darker than what is beside it.
    k = max(7, round(n * 0.020)) | 1
    first = int(round(c)) - k // 2
    patch = still[:, first:first + k]
    beside = np.concatenate((still[:, first - 3 * k:first - k], still[:, first + 2 * k:first + 4 * k]), axis=1)
    usual = np.median(beside, axis=1)
    if np.abs(np.median(beside[:, :2 * k], axis=(0, 1)) - np.median(beside[:, 2 * k:], axis=(0, 1))).max() > 40:
        return None                        # the marker stands on one bar, so it looks alike on both sides
    apart = np.abs(patch - usual[:, None]).max(axis=2)
    mask = np.zeros((h, k), bool)
    for y in range(h):                     # one piece per row, around where the marker was in the row above
        row = [r for r in runs(apart[y] > 34, 0) if r[1] - r[0] <= k - 1]
        if row:
            s, e = min(row, key=lambda r: abs((r[0] + r[1]) / 2 - k / 2))
            mask[y, s:e] = True
    if mask.any(axis=1).mean() < 0.7 or mask.sum() < h:
        return None

    share, strong = _uprights(still.astype(np.uint8), 1)
    share = np.maximum(share, np.maximum(np.r_[share[1:], 0], np.r_[0, share[:-1]]))
    halves = np.arange(int(n * 0.06), int(n * 0.46))
    left, right = np.round(c - halves).astype(int), np.round(c + halves).astype(int)
    both = np.minimum(share[left], share[right])
    best = None
    for i in np.argsort(-both, kind="stable")[:14]:
        if both[i] < 0.8:
            break
        a, b = left[i] - 1, right[i] + 2
        if a < 4 or b > n - 4:
            continue
        out = max(6, int(n * 0.03))        # beyond both ends there is the same track
        ends = [np.median(still[:, q].reshape(-1, 3), axis=0) for q in (slice(max(0, a - out), a - 1), slice(b + 1, b + out))]
        if np.abs(ends[0] - ends[1]).max() > 34:
            continue
        look = Plate(still[:, a:b], patch, mask)
        hide = np.abs(np.arange(n) - c) <= k / 2 + 2
        small = _small(still)
        pic, known = look.rough[0]
        w = pic.shape[1]
        view = np.lib.stride_tricks.sliding_window_view(small, w, axis=1).transpose(1, 0, 3, 2)
        use = np.lib.stride_tricks.sliding_window_view(~hide[:small.shape[1] * X].reshape(-1, X).any(axis=1), w) & known
        cost = (np.minimum(np.abs(view - pic).max(axis=3), 45).mean(axis=1) * use).sum(axis=1) / np.maximum(1, use.sum(axis=1))
        away = np.abs(np.arange(len(cost)) * X - a) > n * 0.03
        clear = float(cost[away].min()) if away.any() else 0.0           # how badly it fits everywhere else
        value = clear * both[i] + 0.004 * (b - a)
        if clear >= 5 and (best is None or value > best[0]):
            best = (value, look)
    if best is None:
        return None
    look = best[1]
    cost = look.fish_cost(still.astype(np.uint8))
    far = np.abs(np.arange(n) - c) > n * 0.02
    if cost[~far].min() > 6 or cost[far].min() < 14:
        return None                        # the marker can't be told from the rest
    seen = look.read(still.astype(np.uint8))
    ok = seen.visible and abs((seen.left + seen.right) / 2 - 0.5) < 0.012 and abs(seen.fish - 0.5) < 0.014
    return look if ok else None
