"""Lullaby metronome logic.

Rules this is built on: a click while the pendulum is over a lit section is a hit, a click anywhere else costs 5%
progress, more clicks within the same pass are free, and not clicking costs nothing. With left click, every click
also moves the bar. So the pendulum's swing is predicted, and the next two holds are planned together.
"""
import numpy as np

from .vision import match, runs


def read_metronome(area, pendulum, section, tol):
    """Returns (pendulum x or None, [(left, right), ...]) as fractions of the area's width."""
    h, w = area.shape[:2]
    if not h or not w:
        return None, []
    column = match(area, pendulum, tol).sum(axis=0)
    spans = [s for s in runs(column >= 2, max_gap=2) if s[1] - s[0] <= w * 0.15]
    x = None
    if spans:
        s, e = max(spans, key=lambda r: column[r[0]:r[1]].sum())
        x = (s + e) / 2 / w
    lit = [s for s in runs(match(area, section, tol).sum(axis=0) >= 2, max_gap=2)]
    if spans:                              # the pendulum hides part of the section it is over
        joined = []
        for r in lit:
            if joined and joined[-1][1] <= s + 3 and r[0] >= e - 3 and r[0] - joined[-1][1] <= (e - s) + 6:
                joined[-1][1] = r[1]
            else:
                joined.append(r)
        lit = joined
    return x, [(a / w, b / w) for a, b in lit if b - a >= w * 0.01]


class Pendulum:
    """Learns the swing and predicts where the pendulum will be. Falls back to plain motion until it knows."""
    KEEP = 7.0

    def __init__(self, tempo=None):
        self.t, self.x = [], []
        self.sections = []
        self.wave = None                   # speed, middle, sine part, cosine part, moment
        self.tempo = tempo                 # (speed, middle, reach) of the last reel: then only the moment is unknown
        self.fitted = -9.0
        self.low, self.high = 1.0, 0.0
        self.inside, self.used = None, False       # the section it is over, and whether that pass got its click

    def update(self, x, sections, now):
        if sections:
            self.sections = sections
        if x is None:
            return
        self.t.append(now); self.x.append(x)
        while self.t[-1] - self.t[0] > self.KEEP:
            del self.t[0], self.x[0]
        over = next((k for k, (a, b) in enumerate(self.sections) if a - 0.004 <= x <= b + 0.004), None)
        if over != self.inside:
            self.inside = over
            self.used = False
        self.low, self.high = min(self.low, x), max(self.high, x)
        if now - self.fitted > (0.1 if self.wave is None else 0.3) and len(self.t) > 7:
            self.fitted = now
            self._fit()

    def _fit(self):
        t, x = np.array(self.t), np.array(self.x)
        t0 = t[-1]
        span = t0 - t[0]
        if self.tempo and self.wave is None and span > 0.12:
            # Same swing as last time: just find where in it we are.
            speed, middle, reach = self.tempo
            sx, cx = np.sin(speed * (t - t0)), np.cos(speed * (t - t0))
            phase = np.linspace(0, 2 * np.pi, 240, endpoint=False)
            guess = middle + reach * (np.cos(phase)[:, None] * sx + np.sin(phase)[:, None] * cx)
            miss = np.sqrt(((guess - x) ** 2).mean(axis=1))
            k = int(miss.argmin())
            if miss[k] < 0.012:
                self.wave = (speed, middle, reach * np.cos(phase[k]), reach * np.sin(phase[k]), t0)
            elif span > 0.8:
                self.tempo = None          # another mode with another tempo
            return
        if np.ptp(x) < 0.12 or span < 0.5 or len(t) < 15:
            return
        def miss(speed):
            A = np.stack([np.ones_like(t), np.sin(speed * (t - t0)), np.cos(speed * (t - t0))], axis=1)
            sol, *_ = np.linalg.lstsq(A, x, rcond=None)
            return np.sqrt(((A @ sol - x) ** 2).mean()), sol
        if self.wave:
            speeds = self.wave[0] * np.linspace(0.97, 1.03, 13)
        else:
            speeds = np.geomspace(max(0.6, 1.6 / span), 9.0, 70)       # periods from 0.7 to 10 seconds
        for _ in range(3):
            results = [(*miss(w), w) for w in speeds]
            error, sol, w = min(results, key=lambda r: r[0])
            step = (speeds[-1] / speeds[0]) ** (1 / (len(speeds) - 1))
            speeds = w * np.linspace(1 / step, step, 9)
        reach = float(np.hypot(sol[1], sol[2]))
        # A short stretch fits many swings, so it only counts after most of one, or with a turning point in it.
        turned = np.count_nonzero(np.diff(np.sign(np.diff(x[::4])))) > 0
        if error < 0.012 and 0.08 < reach < 0.75 and (span * w > 4.2 or (turned and span * w > 2.4)):
            self.wave = (w, sol[0], sol[1], sol[2], t0)
            self.tempo = (w, sol[0], reach)
        elif error > 0.05:
            self.wave = None                                            # the tempo changed: start over
            keep = max(0, len(self.t) - 25)
            self.t, self.x = self.t[keep:], self.x[keep:]

    @property
    def known(self):
        return self.wave is not None and bool(self.sections)

    def seen(self, now):
        return bool(self.t) and now - self.t[-1] < 0.3

    def at(self, t):
        """Position at one or many moments."""
        t = np.asarray(t, float)
        if self.wave:
            w, c, a, b, t0 = self.wave
            return c + a * np.sin(w * (t - t0)) + b * np.cos(w * (t - t0))
        if len(self.t) < 3:
            return np.full(t.shape, np.nan)
        k = max(0, len(self.t) - 5)
        speed = (self.x[-1] - self.x[k]) / max(1e-3, self.t[-1] - self.t[k])
        x = self.x[-1] + speed * (t - self.t[-1])
        return np.where((x > self.high) | (x < self.low) | (np.abs(t - self.t[-1]) > 0.35), np.nan, x)

    def surely_over(self, start, end, margin):
        """Will it be over a lit section for all of this short stretch? Uses the latest motion, not the long-term swing."""
        if len(self.t) < 4 or end - self.t[-1] > 0.3:
            return False
        k = max(0, len(self.t) - 5)
        speed = np.polyfit(np.array(self.t[k:]) - self.t[-1], self.x[k:], 1)[0]
        a, b = (self.x[-1] + speed * (q - self.t[-1]) for q in (start, end))
        return any(l + (h - l) * margin <= min(a, b) and max(a, b) <= h - (h - l) * margin for l, h in self.sections)

    def over(self, t, margin):
        """Which moments have the pendulum safely over a lit section."""
        x = self.at(t)
        out = np.zeros(np.shape(x), bool)
        for a, b in self.sections:
            pad = (b - a) * margin
            out |= (x >= a + pad) & (x <= b - pad)
        return out


class Planner:
    """Chooses when to press and how long to hold, by trying a few hundred plans on the measured bar physics.

    Everything is counted in progress, so a hit, a misclick and time off the fish can be compared fairly.
    """
    STEP, AHEAD = 0.03, 1.7
    HIT, MISCLICK, RATE = 0.07, 0.085, 0.24       # RATE: 12% gained per second on the fish, or 12% lost off it
    HOLDS = np.array([0.03, 0.09, 0.15, 0.21, 0.30, 0.39, 0.51, 0.66, 0.84, 1.05])

    def __init__(self):
        self.held, self.changed = False, -9.0

    def _set(self, held, now):
        if held != self.held:
            self.held, self.changed = held, now
        return held

    def step(self, swing, bar, target, now, margin, strict):
        """Returns (hold, 'beat' | 'off' | None)."""
        if now - self.changed < 0.028:
            return self.held, None                 # shorter presses or gaps get lost in the game
        delay = bar.model["delay"]
        pos, vel = bar.ahead(now)
        n = int(self.AHEAD / self.STEP)
        ticks = np.arange(n) * self.STEP
        safe = swing.over(now + delay + ticks, margin)
        exact = swing.surely_over(now + delay - 0.004, now + delay + 0.012, margin)
        plans, clicks, off = self._plans(safe, exact, n, strict)
        cost = self._cost(plans, pos, vel, target, bar)
        fresh = not swing.used
        cost -= self.HIT * (clicks - (0 if fresh or not exact else plans[:, 0] * (not self.held)))
        cost += off * (99.0 if strict else self.MISCLICK)
        best = int(cost.argmin())
        press = bool(plans[best, 0])
        if press == self.held:
            return press, None
        self._set(press, now)
        if not press:
            return False, None
        if exact:
            if fresh:
                swing.used = True
                return True, "beat"
            return True, None                      # a second click in the same pass: free
        return True, "off"

    def _plans(self, safe, exact, n, strict):
        """Hold patterns over the coming moments, plus how many hits and misclicks each has."""
        edges = np.flatnonzero(np.diff(np.concatenate(([0], safe.astype(np.int8), [0]))))
        windows = [(int(a), int(b)) for a, b in zip(edges[::2], edges[1::2])]
        lengths = np.maximum(1, np.round(self.HOLDS / self.STEP).astype(int))
        rows, hits, wrong = [], [], []

        def add(first, second, hit, off):
            row = np.zeros(n, bool)
            for part in (first, second):
                if part:
                    row[part[0]:part[0] + part[1]] = True
            # Beats that are still free after this plan count too, or it wouldn't matter how soon the hits come.
            last = second or first
            end = last[0] + last[1] if last else 0
            rows.append(row); hits.append(hit + 0.8 * sum(w[1] - 1 > end and w[0] > 0 for w in windows)); wrong.append(off)

        def starts(w):
            a, b = w
            return sorted({a, (a + b - 1) // 2, max(a, b - 1)})

        def follow_ups(end):
            """What can come after a hold that ends at `end`: nothing, or a hold in the next window."""
            yield None
            for w in windows:
                if w[1] - 1 > end:
                    s = max(w[0], end + 1)
                    for length in lengths[::2]:
                        yield (s, int(length))
                    return

        if self.held:
            for keep in (0, 1, 2, 3, 5, 7, 10, 14, 19, 25, 33):
                for nxt in follow_ups(keep):
                    add((0, keep) if keep else None, nxt, int(bool(nxt)), 0)
        else:
            add(None, None, 0, 0)
            begin = [s for w in windows[:3] for s in starts(w) if s > 0]
            if exact:                              # the beat is open now: waiting within it only risks missing it
                current = windows[0][1] if windows and windows[0][0] <= 1 else 2
                begin = [0] + [s for s in begin if s >= current]
            for s in begin:
                for length in lengths:
                    for nxt in follow_ups(s + int(length)):
                        add((s, int(length)), nxt, 1 + bool(nxt), 0)
            if not exact and not strict:
                for length in lengths[:7]:
                    for nxt in follow_ups(int(length)):
                        add((0, int(length)), nxt, int(bool(nxt)), 1)
        return np.array(rows), np.array(hits, float), np.array(wrong, float)

    def _cost(self, plans, pos, vel, target, bar):
        half, push, fall, dt = bar.width / 2, bar.model["push"], bar.model["fall"], self.STEP
        x, v = np.full(len(plans), pos), np.full(len(plans), vel)
        total = np.zeros(len(plans))
        low, high = half, max(half, 1 - half)
        for i in range(plans.shape[1]):
            a = np.where(plans[:, i], push, -fall)
            x += v * dt + a * dt * dt / 2
            v += a * dt
            hit = (x < low) | (x > high)
            x = np.clip(x, low, high)
            v[hit] *= -0.3
            gap = np.abs(x - target) / half
            # Off the bar costs progress. Close to the edge is risky, because the fish can move.
            worry = 1.0 - 0.35 * i / plans.shape[1]                     # the far future is less certain
            total += dt * worry * (self.RATE * np.clip((gap - 0.92) / 0.12, 0, 1) + 0.10 * np.clip(gap - 0.45, 0, 1.2) ** 2 * 4 * 0.5 + 0.012 * gap)
        return total
