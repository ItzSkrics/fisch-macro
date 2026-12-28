"""Lets go of the cast exactly when the white bar is inside the green cap.

Measured on video: the white goes up and down at a steady speed, about 0.8 seconds per round, so it is inside the green
for some 26 thousandths of a second. That is far too short to react to. So the whole up and down is fitted to what was
seen so far, and the button is let go ahead of the top by exactly the time a click needs to get through.
After letting go the white stops, and the meter jumps up in size, turns pink and shrinks away.

The cast meter is a thin upright bar next to the character: white fills it from the bottom over a dark track, and
the top few percent are green. Where it is and how big it looks depends on the camera, so it is found by its shape
and by the fact that it wasn't there a moment ago.
"""
from dataclasses import dataclass

import numpy as np

from .vision import runs

AREA = [0.14, 0.04, 0.86, 0.94]
WAIT = 2.2                         # give up looking for the meter after this long
LONGEST = 6.0                      # and stop waiting for a good moment after this long


@dataclass
class Meter:
    """In pixels of the picture it was found in: the bar's sides, its foot, and where the green starts and ends."""
    left: float
    right: float
    foot: float
    cap: float                     # lower edge of the green
    top: float                     # upper edge of the green

    def box(self, area, shape):
        """The strip to watch, as part of the window, and the same meter in that strip's own pixels."""
        h, w = shape[:2]
        wide, tall = self.right - self.left, self.foot - self.top
        x0, x1 = max(0, int(self.left - wide)), min(w, int(self.right + wide) + 1)
        y0, y1 = max(0, int(self.top - tall * 0.05)), min(h, int(self.foot + tall * 0.04) + 1)
        fx, fy = (area[2] - area[0]) / w, (area[3] - area[1]) / h
        box = [area[0] + x0 * fx, area[1] + y0 * fy, area[0] + x1 * fx, area[1] + y1 * fy]
        return box, Meter(self.left - x0, self.right - x0, self.foot - y0, self.cap - y0, self.top - y0)


    def around(self, area, shape):
        """The same with room for the meter to jump up in size after letting go."""
        h, w = shape[:2]
        wide, tall = self.right - self.left, self.foot - self.top
        x0, x1 = max(0, int(self.left - 1.6 * wide)), min(w, int(self.right + 1.6 * wide) + 1)
        y0, y1 = max(0, int(self.top - tall * 0.55)), min(h, int(self.foot + tall * 0.55) + 1)
        fx, fy = (area[2] - area[0]) / w, (area[3] - area[1]) / h
        return ([area[0] + x0 * fx, area[1] + y0 * fy, area[0] + x1 * fx, area[1] + y1 * fy],
                Meter(self.left - x0, self.right - x0, self.foot - y0, self.cap - y0, self.top - y0))


def _white(p):
    return (p[..., 0] > 200) & (p[..., 1] > 200) & (p[..., 2] > 200)


def _green(p):
    r, g, b = (p[..., i].astype(np.int16) for i in range(3))
    return (g > r + 16) & (g > b + 16)


def _at(picture, x, y, half):
    """Middle colours of the bar, row by row."""
    return np.median(picture[y[0]:y[1], max(0, int(x - half)):int(x + half) + 1], axis=1)


def find_meter(before, now):
    """A thin new white column with a green cap above it, or None."""
    if before is None or before.shape != now.shape:
        return None
    H, W = now.shape[:2]
    new = _white(now) & (np.abs(now.astype(np.int16) - before).max(axis=2) > 26)
    count = new.sum(axis=0)
    best = None
    for a, b in runs(count >= max(4, H * 0.012), 2):
        if b - a > W * 0.035:
            continue                                   # too wide to be the meter
        middle = (a + b) / 2
        column = new[:, a:b].mean(axis=1) > 0.5
        for y0, y1 in runs(column, 4):
            wide = b - a
            # Look up from the white: first the dark track, then the green cap, all with the same sides.
            reach = max(0, int(y1 - 48 * wide))
            up = _green(_at(now, middle, (reach, y0), wide * 0.2))
            near = [g for g in runs(up, 2) if g[1] - g[0] >= 2]
            for g0, g1 in reversed(near):              # the lowest green one first
                top, cap = reach + g0, reach + g1
                tall = y1 - top
                if not (12 <= tall / wide <= 46 and 0.012 <= (cap - top) / tall <= 0.12):
                    continue
                here = now[top:cap, a:b].reshape(-1, 3).astype(np.int16)
                was = before[top:cap, a:b].reshape(-1, 3).astype(np.int16)
                if np.abs(here - was).max(axis=1).mean() < 14:
                    continue                           # green scenery that was there all along
                fit = abs(tall / wide - 25)
                if best is None or fit < best[0]:
                    best = (fit, Meter(a, b, y1, cap, top))
                break
    return best[1] if best else None


def level(strip, m):
    """How full the meter is: 0 at the foot, 1 at the top of the green. None when the meter isn't there."""
    foot = int(round(m.foot))
    rows = _at(strip, (m.left + m.right) / 2, (0, min(len(strip), foot + 1)), max(0.6, (m.right - m.left) * 0.2))
    white = _white(rows)
    green = _green(rows[max(0, int(m.top)):max(1, int(np.ceil(m.cap)))])
    pieces = [p for p in runs(white, 3) if p[1] >= foot - max(4, (m.foot - m.top) * 0.03)]
    if not pieces:
        return 0.0 if green.mean() > 0.4 else None
    edge = pieces[-1][0]
    if green.mean() < 0.25 and edge > m.cap + 2:
        return None                                    # something white, but no green above it any more
    return float((m.foot - edge) / (m.foot - m.top))


def stopped(strip, m):
    """How full the meter is after letting go, whatever size it has by then. m: the meter as it was, in the strip's pixels.
    Returns (level, how much bigger it is than before) or None."""
    wide, tall = m.right - m.left, m.foot - m.top
    middle = (m.left + m.right) / 2
    rows = _at(strip, middle, (0, len(strip)), max(0.6, wide * 0.2)).astype(np.int16)
    light = (rows[:, 0] > 222) & (rows.min(axis=1) > 165)                     # white, or pink from the glow
    found = [r for r in runs(light, 2) if r[1] - r[0] >= tall * 0.03]
    if not found:
        return None
    edge, foot = max(found, key=lambda r: r[1] - r[0])
    line = strip[min(len(strip) - 1, (edge + foot) // 2)].astype(np.int16)
    across = (line[:, 0] > 222) & (line.min(axis=1) > 165)
    side = next((r for r in runs(across, 0) if r[0] <= middle <= r[1]), None)
    size = (side[1] - side[0]) / wide if side else 1.0
    caps = [g for g in runs(_green(rows), 1) if g[1] <= edge + 2 and g[1] - g[0] >= 2 and 0.4 * tall < foot - g[0] < 2.4 * tall]
    if caps:
        top = caps[-1][0]
        return min(1.0, (foot - edge) / (foot - top)), (foot - top) / tall
    if edge > 2 and 0.6 < size < 2.4 and foot - edge > 0.96 * tall * size:
        return 1.0, size                               # so full that it hides the green
    return None                                        # partly outside the window, or something else


def _wave(p):
    """1 at whole numbers, 0 halfway between them, straight lines in between."""
    p = np.abs(p) % 1
    return 1 - 2 * np.minimum(p, 1 - p)


class Wave:
    """Fits the steady up and down to everything seen, and says when the next tops come."""
    SLOWEST, FASTEST = 3.2, 0.5

    def __init__(self, period=None):
        self.known = period
        self.t, self.v, self.every = [], [], 0.008
        self.period = self.top = None
        self.error = 1.0

    def add(self, t, value):
        if self.t and t - self.t[-1] < self.every:
            return
        self.t.append(t); self.v.append(value)
        if len(self.t) > 100:                          # a slow meter: keep all of it, but half as densely
            self.t, self.v, self.every = self.t[::2], self.v[::2], self.every * 2

    def fit(self):
        t, v = np.array(self.t), np.array(self.v)
        t0 = t[-1]
        t = t - t0
        span = -t[0]
        if len(t) < 5:
            return False
        if self.known and span < 0.7 * self.known:     # not much seen yet: it goes like it always did
            periods = self.known * np.linspace(0.97, 1.03, 7)
        else:
            periods = np.geomspace(self.FASTEST, self.SLOWEST, 70)
        best = None
        phases = np.linspace(0, 1, 40, endpoint=False)
        for _ in range(4):                             # coarse first, then finer around the best
            off = _wave(t[None, None] / periods[:, None, None] - phases[None, :, None]) - v
            miss = np.minimum(np.abs(off), 0.15).mean(axis=2)
            i, j = np.unravel_index(int(miss.argmin()), miss.shape)
            best = (float(miss[i, j]), float(periods[i]), float(phases[j]))
            dp = (periods[1] / periods[0] - 1) if len(periods) > 1 else 0.01
            df = phases[1] - phases[0]
            periods = best[1] * (1 + np.linspace(-dp, dp, 7))
            if self.known and span < 0.7 * self.known:
                periods = np.clip(periods, 0.97 * self.known, 1.03 * self.known)
            phases = best[2] + np.linspace(-df, df, 9)
        self.error, self.period = best[0], best[1]
        self.top = t0 + best[2] * best[1]
        return self.sure(span)

    def sure(self, span):
        if self.known and len(self.t) >= 6 and span >= 0.10 and self.error < 0.03:
            return True
        return span >= 0.8 * self.period and len(self.t) >= 12 and self.error < 0.04

    def steady(self):
        """The length of a round, for the next casts. Only a long look can improve what is known."""
        span = self.t[-1] - self.t[0]
        if not self.known or (span > 0.7 * self.known and abs(self.period - self.known) > 0.08 * self.known):
            return round(self.period, 4)
        return round(self.known + (0.3 * (self.period - self.known) if span > 0.9 * self.known else 0), 4)

    def next_top(self, after):
        return self.top + np.ceil((after - self.top) / self.period) * self.period


def best_lag(seen, usual):
    """How long a click takes until the white stops, from the latest casts together.

    seen: [how long before the top it let go, how far from the top the white stopped, both in seconds, latest last].
    A cast alone can't tell whether it was too early or too late. Two of them can, and one odd reading changes nothing."""
    lag = np.arange(0.0, 0.2001, 0.001)
    score = -0.5 * ((lag - usual) / 0.03) ** 2
    for age, (ahead, gap, room) in enumerate(reversed(seen)):
        off = np.abs(np.abs(lag - ahead) - gap)
        if room:                                       # in the green: anywhere in there is as likely
            off = np.maximum(0, np.abs(lag - ahead) - room) + 0.3 * np.abs(lag - ahead)
        score += 0.88 ** age * 2.2 * np.log(np.exp(-0.5 * (off / 0.007) ** 2) + 0.03)
    good = lag[score >= score.max() - 0.25]            # the middle of all that fit about as well
    near = good[np.abs(good - lag[score.argmax()]) < 0.02]
    return float(near.mean())


def perfect_hold(ctx, before, pressed, delay):
    """Holds until the right moment and lets go. Returns True (in the green), False, or None if it couldn't be seen."""
    known = ctx.learned("cast")
    lag = best_lag(known.get("seen") or [], min(0.13, max(0.03, delay)))
    m = box = wave = None
    checked, lost, costs, fitted = False, pressed, [], None
    while True:
        now = ctx.now()
        if not checked and now - pressed > 0.2:
            checked = True
            if not ctx.backend.left_is_down():
                return "blocked"
        if now - pressed > LONGEST:
            ctx.mouse(False)
            return None
        if m is None:
            picture = ctx.grab(AREA)
            found = find_meter(before, picture)
            if found:
                box, m = found.box(AREA, picture.shape)
                around = found.around(AREA, picture.shape)
                wave, lost = Wave(known.get("period")), ctx.now()
            elif now - pressed > WAIT:
                ctx.mouse(False)
                return None
            else:
                ctx.sleep(0.002)
            continue
        value = level(ctx.grab(box), m)
        began, now = now, ctx.now()                    # the picture shows the moment it was finished
        costs = (costs + [now - began])[-15:]
        if value is None:
            if now - lost > 0.25:                      # the camera or the character moved: look for it again
                m = None
            continue
        lost = now
        wave.add(now, value)
        if wave.t[-1] != fitted:
            ready, fitted = wave.fit(), wave.t[-1]
        if not ready:
            ctx.sleep(0.001)
            continue
        spare = max(0.018, 1.6 * sorted(costs)[len(costs) * 3 // 4] + 0.008)
        when = wave.next_top(ctx.now() + lag) - lag
        if when - ctx.now() < spare:                   # the last stretch: no more pictures, only the clock
            while (left := when - ctx.now()) > 0:
                ctx.clock.sleep(left - 0.004 if left > 0.006 else 0)       # the last bit without sleeping: that isn't exact
            break
        ctx.sleep(0.001)
    released = ctx.now()
    ctx.mouse(False)
    return _judge(ctx, around, wave, released, m, lag, pressed)


def _judge(ctx, around, wave, released, m, lag, pressed):
    """Watches where the white stopped, and remembers it for the timing of the next casts."""
    box, old = around
    seen, green = [], (m.foot - m.cap) / (m.foot - m.top)
    while ctx.now() - released < 0.32:
        value = stopped(ctx.grab(box), old)
        if value:
            seen.append((ctx.now() - released, *value))
        ctx.sleep(0.004)
    grown = [v for _, v, size in seen if size > 1.10]                          # once it changed its size, the white stands still
    still = [b[1] for a, b in zip(seen, seen[1:]) if b[0] > lag + 0.02 and abs(a[1] - b[1]) < 0.006 and abs(b[2] - 1) < 0.04]
    values = grown if len(grown) >= 2 else still
    if len(values) < 2:
        ctx.trace(f"cast: couldn't see where it stopped ({len(seen)} pictures), round {wave.period:.2f}s, lag {lag * 1000:.0f} ms")
        ctx.learn("cast", {"period": wave.steady(), "time": round(released - pressed, 3)})
        return None if not seen else False
    stop = float(np.median(values))
    result = stop >= green - 1.2 / (m.foot - m.top)
    ahead = float(wave.next_top(released + lag - 0.25 * wave.period) - released)
    gap, room = (1 - stop) * wave.period / 2, (1 - green) * wave.period / 2
    history = [*(ctx.learned("cast").get("seen") or []), [round(ahead, 4), round(gap, 4), round(room, 4) if result else 0]][-12:]
    ctx.learn("cast", {"seen": history, "period": wave.steady(), "time": round(released - pressed, 3)})
    ctx.trace(f"cast stopped at {stop:.3f} (green from {green:.3f}), round {wave.period:.2f}s, fit {wave.error:.3f}, lag {lag * 1000:.0f} ms, {'perfect' if result else 'missed'}")
    return bool(result)
