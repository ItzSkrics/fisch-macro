"""Lets go of the cast exactly when the white bar is inside the green cap.

The cast meter is a thin upright bar next to the character: white fills it from the bottom over a dark track, and
the top few percent are green. Where it is and how big it looks depends on the camera, so it is found by its shape
and by the fact that it wasn't there a moment ago.
"""
from dataclasses import dataclass

import numpy as np

from .vision import runs

AREA = [0.14, 0.04, 0.86, 0.94]
WAIT = 2.2                         # give up looking for the meter after this long
LONGEST = 7.0                      # and stop waiting for a good moment after this long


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


class Rise:
    """Predicts when the white reaches the middle of the green."""

    def __init__(self, m, rest=None):
        self.rest = rest                               # how long half full to the green took in earlier perfect casts
        self.half = None                               # when it was half full this time
        self.green = (m.foot - m.cap) / (m.foot - m.top)
        self.aim = (self.green + 1) / 2
        self.points = []
        self.speed = 0.0

    def add(self, t, value):
        if self.points and value < self.points[-1][1] - 0.012:
            self.points = []                           # on its way down, or starting over
            self.speed, self.half = 0.0, None
        if self.points and self.points[-1][1] < 0.5 <= value:
            (t0, y0), (t1, y1) = self.points[-1], (t, value)
            self.half = t0 + (0.5 - y0) / (y1 - y0) * (t1 - t0)
        if self.points and value >= self.green - 0.004:
            return                                     # behind the green it can't be read exactly
        if not self.points or t - self.points[-1][0] >= 0.012:      # on a fast PC pictures come much quicker than that
            self.points = (self.points + [(t, value)])[-9:]

    def arrives(self):
        """When it will be there, or None while that is unknown."""
        if len(self.points) < 4 or self.points[-1][1] - self.points[0][1] < 0.03:
            return None
        t, y = np.array(self.points).T
        at = t[-1]
        x = t - at
        line = np.polyfit(x, y, 1)
        self.speed = float(line[0])
        if self.speed <= 0.05:
            return None
        when = (self.aim - line[1]) / line[0]
        if len(x) >= 7:                                # it may slow down towards the top
            curve = np.polyfit(x, y, 2)
            rest = lambda c: ((np.polyval(c, x) - y) ** 2).sum()
            if rest(curve) < rest(line) * 0.35 and rest(line) > len(x) * 0.0015 ** 2:
                a, b, c = curve[0], curve[1], curve[2] - self.aim
                inside = b * b - 4 * a * c
                if inside >= 0 and abs(a) > 1e-6:
                    roots = [r for r in ((-b + np.sqrt(inside)) / (2 * a), (-b - np.sqrt(inside)) / (2 * a)) if r > 0]
                    when = min(roots) if roots else when
                elif a < 0:
                    when = -b / (2 * a)                # it turns just short of the middle: that is the best moment
        when = float(at + when)
        if self.rest and self.half and abs(self.half + self.rest - when) < 0.07:
            when = 0.25 * when + 0.75 * (self.half + self.rest)       # steadier than the last few pictures
        return when


def perfect_hold(ctx, before, pressed, delay):
    """Holds until the right moment and lets go. Returns True (in the green), False, or None if it couldn't be seen."""
    known = ctx.learned("cast")
    lag = known.get("lag", delay)
    m = box = rise = None
    checked, lost, costs = False, pressed, []
    while True:
        now = ctx.now()
        if not checked and now - pressed > 0.2:
            checked = True
            if not ctx.backend.left_is_down():
                return "blocked"
        if m is None and now - pressed > LONGEST:
            ctx.mouse(False)
            return None
        if m is None:
            picture = ctx.grab(AREA)
            found = find_meter(before, picture)
            if found:
                box, m = found.box(AREA, picture.shape)
                rise, lost = Rise(m, known.get("rest")), now
            elif now - pressed > max(WAIT, 2.5 * known.get("time", 0)):
                ctx.mouse(False)
                return None
            else:
                ctx.sleep(0.002)
            continue
        value = level(ctx.grab(box), m)
        began, now = now, ctx.now()                    # the picture shows the moment it was finished
        costs = (costs + [now - began])[-15:]
        if value is not None:
            rise.add(now, value)
            lost = now
        elif now - lost > 0.25:                        # the camera or the character moved: look for it again
            m = None
            continue
        elif now - pressed > LONGEST:
            ctx.mouse(False)
            return None
        when = rise.arrives()
        if when is not None:
            left = when - lag - ctx.now()
            if left < max(0.022, 1.9 * sorted(costs)[len(costs) * 3 // 4] + 0.004):
                while left > 0:                        # the last stretch: no more pictures, only the clock
                    ctx.clock.sleep(min(left, 0.002))
                    left = when - lag - ctx.now()
                if left > -0.012:
                    break
                rise.points = rise.points[-1:]         # too late for this one; wait for the next rise
        if now - pressed > LONGEST:
            ctx.mouse(False)
            return None
        ctx.sleep(0.001)
    ctx.mouse(False)
    return _judge(ctx, box, m, rise, ctx.now(), lag, pressed)


def _judge(ctx, box, m, rise, released, lag, pressed):
    """Watches where the white stops, and corrects the timing for the next cast."""
    speed, seen = rise.speed, []
    while ctx.now() - released < 0.35:
        value = level(ctx.grab(box), m)
        now = ctx.now()
        if value is None:
            break
        seen.append((now, value))
        ctx.sleep(0.004)
    good = [v for t, v in seen if t - released < lag + 0.12]
    if len(good) < 2 or speed <= 0:
        return True if good and good[-1] >= rise.green - 0.01 else None
    settled = abs(good[-1] - good[-2]) < 0.006
    if not settled and ctx.now() - released >= 0.34:
        return None                                    # it keeps moving after the release, so it tells nothing
    step = (seen[-1][0] - seen[0][0]) / max(1, len(seen) - 1)
    stop = good[-1] + (0 if settled else speed * step / 2)
    peak = max(good)
    edge = rise.green - 0.75 / (m.foot - m.top)        # three quarters of a pixel
    if stop >= edge:
        result, wrong = True, 0.0
    elif peak >= edge or peak > good[-1] + 0.02:
        result, wrong = False, (1 - stop + (1 - rise.aim)) / speed      # it had turned round: too late
    else:
        result, wrong = False, -(rise.aim - stop) / speed               # stopped short: too early
    run = ctx.learned("cast").get("run", 0)            # perfect casts in a row
    if wrong and run < 2:                              # after a good run, one miss is a hiccup, not wrong timing
        lag = min(0.16, max(0.0, lag + max(-0.03, min(0.03, wrong * 0.5))))
    extra = {}
    if result and rise.half:
        took = released + lag - rise.half
        extra["rest"] = round(took if not rise.rest or abs(took - rise.rest) > 0.07 else rise.rest + 0.3 * (took - rise.rest), 4)
    ctx.learn("cast", {**extra, "lag": round(lag, 4), "time": round(released - pressed, 3), "run": min(9, run + 1) if result else 0})
    ctx.trace(f"cast stopped at {stop:.3f} (green from {rise.green:.3f}), speed {speed:.2f}, lag {lag * 1000:.0f} ms, {'perfect' if result else 'missed'}")
    return result
