"""Lullaby metronome logic.

Rules this is built on: a click while the pendulum is over a lit section is a hit, a click anywhere else costs 5%
progress, more clicks within the same pass are free, and not clicking costs nothing. With left click, every click
also moves the bar. So the pendulum's swing is predicted, and the next two holds are planned together.
"""
import numpy as np


def zigzag(u):
    """Steady speed to one side and back again: -1 to 1 to -1 while u goes from 0 to 1."""
    return 1 - 4 * np.abs(np.mod(u, 1) - 0.5)


def smooth(u):
    return -np.cos(2 * np.pi * u)


class Pendulum:
    """Learns the swing and predicts where the hand will be. In the game it moves at a steady speed and turns around at the
    ends; a smooth swing is tried as well. Until one of them fits, only the latest movement counts."""
    KEEP = 5.0

    @staticmethod
    def allowed(beat):
        """How far off, on average, a swing may be to be believed. A picture can be a game frame old, and in the fast
        songs the hand moves 7 degrees in one."""
        return 0.007 + 0.009 * 1.76 / beat

    def __init__(self, tempo=None):
        self.t, self.x = [], []
        self.sections = []
        self.wave = None                   # (shape, seconds per swing, middle, reach, moment at which it is at the far left)
        self.tempo = tempo                 # (shape, seconds, middle, reach) of the last reel: then only the moment is unknown
        self.fitted = -9.0
        self.inside, self.used = None, False       # the section it is over, and whether that pass got its click
        self.wrong = 0

    def update(self, x, sections, now):
        if sections:
            self.sections = sections
        if x is None:
            return
        if self.wave and abs(float(self.at(now)) - x) > 0.03 + 0.022 * self.speed:
            self.wrong += 1
            if self.wrong <= 2:
                return                                              # one odd reading, e.g. something flew past
        else:
            self.wrong = 0
        self.t.append(now); self.x.append(x)
        while self.t[-1] - self.t[0] > self.KEEP:
            del self.t[0], self.x[0]
        if self.wrong > 4:                                          # the song changed: start over
            self.t, self.x, self.wave, self.tempo, self.wrong = self.t[-3:], self.x[-3:], None, None, 0
        over = next((k for k, (a, b) in enumerate(self.sections) if a - 0.004 <= x <= b + 0.004), None)
        if over != self.inside:
            self.inside = over
            self.used = False
        if now - self.fitted > (0.08 if self.wave is None else 0.25) and len(self.t) > 7:
            self.fitted = now
            self._fit()

    @staticmethod
    def _solve(shape, beats, moments, t, x):
        """Middle, reach and error for every combination of a swing length and a starting moment (as a share of it)."""
        u = (t[None, None, :] / beats[:, None, None]) - moments[None, :, None]
        w = shape(u)
        mw, mx = w.mean(axis=2), x.mean()
        reach = ((w - mw[..., None]) * (x - mx)).sum(axis=2) / np.maximum(1e-9, ((w - mw[..., None]) ** 2).sum(axis=2))
        middle = mx - reach * mw
        error = np.abs(middle[..., None] + reach[..., None] * w - x).mean(axis=2)
        # It swings about evenly around the top, nearly down to the bar on both sides.
        error = error + 0.5 * np.clip(np.abs(middle - 0.5) - 0.03, 0, None) + 0.5 * np.clip(np.abs(reach - 0.42) - 0.07, 0, None)
        return middle, reach, error

    def _fit(self):
        t, x = np.array(self.t), np.array(self.x)
        t0, span = t[-1], t[-1] - t[0]
        if len(t) > 90:
            t, x = t[-90 * max(1, len(t) // 90)::max(1, len(t) // 90)], x[-90 * max(1, len(t) // 90)::max(1, len(t) // 90)]
        t = t - t0
        if self.wave is None and self.tempo and span > 0.12:
            # Same swing as last time: just find where in it we are.
            shape, beat, middle, reach = self.tempo
            moments = np.linspace(0, 1, 240, endpoint=False)
            miss = np.abs(middle + reach * shape(t[None] / beat - moments[:, None]) - x).mean(axis=1)
            k = int(miss.argmin())
            if miss[k] < self.allowed(beat) and np.ptp(x) > 0.03:
                self.wave = (shape, beat, middle, reach, t0 + moments[k] * beat)
            elif span > 0.8:
                self.tempo = None          # another song with another tempo
            return
        if span < 0.45 or np.ptp(x) < 0.15 or len(t) < 9:
            return
        best = None
        for shape in ((self.wave[0],) if self.wave else (zigzag, smooth)):
            if self.wave:
                _, beat, _, _, at = self.wave
                beats, moments = beat * np.linspace(0.985, 1.015, 13), None
                share = ((at - t0) / beat) % 1
                moments = share + np.linspace(-0.03, 0.03, 13)
            else:
                beats, moments = np.geomspace(0.5, min(6.0, max(0.8, span * 1.7)), 60), np.linspace(0, 1, 48, endpoint=False)
            for _ in range(4):
                middle, reach, error = self._solve(shape, beats, moments, t, x)
                i, j = np.unravel_index(int(np.where(reach > 0, error, 9).argmin()), error.shape)
                found = (float(error[i, j]) * (1.25 if shape is smooth else 1), shape, float(beats[i]), float(middle[i, j]), float(reach[i, j]), float(moments[j]))
                db = beats[i] * (beats[1] / beats[0] - 1) if len(beats) > 1 else 0
                dm = moments[1] - moments[0]
                beats, moments = np.linspace(beats[i] - db, beats[i] + db, 11), np.linspace(moments[j] - dm, moments[j] + dm, 11)
            if best is None or found[0] < best[0]:
                best = found
        error, shape, beat, middle, reach, share = best
        # A short stretch fits many swings, so it needs a turning point and most of a swing.
        if error < self.allowed(beat) and (self.wave or span > beat * 0.62):
            self.wave = (shape, beat, middle, reach, t0 + share * beat)
            self.tempo = (shape, beat, middle, reach)
        elif error > 2.5 * self.allowed(beat):
            self.wave = None

    @property
    def known(self):
        return self.wave is not None and bool(self.sections)

    def seen(self, now):
        return bool(self.t) and now - self.t[-1] < 0.35

    def at(self, t):
        """Position at one or many moments."""
        t = np.asarray(t, float)
        if self.wave:
            shape, beat, middle, reach, moment = self.wave
            return middle + reach * shape((t - moment) / beat)
        if len(self.t) < 3:
            return np.full(t.shape, np.nan)
        k = max(0, len(self.t) - 5)
        speed = (self.x[-1] - self.x[k]) / max(1e-3, self.t[-1] - self.t[k])
        return np.where(np.abs(t - self.t[-1]) > 0.35, np.nan, self.x[-1] + speed * (t - self.t[-1]))

    @property
    def speed(self):
        return 4 * self.wave[3] / self.wave[1] if self.wave else 1.2

    def _inner(self, margin):
        """The sections without their edges. Half a frame of doubt on both sides, more for narrow ones."""
        for a, b in self.sections:
            pad = min((b - a) * 0.42, max((b - a) * margin * 0.5, 0.020 * self.speed))
            yield (a + pad if a > 0 else a - 1), (b - pad if b < 1 else b + 1)

    def surely_over(self, start, end, margin):
        """Will it be over a lit section for all of this short stretch?"""
        if len(self.t) < 4 or not self.seen(start):
            return False
        x = self.at([start, (start + end) / 2, end])
        return any(np.all((x >= a) & (x <= b)) for a, b in self._inner(margin))

    def over(self, t, margin):
        """Which moments have the hand safely over a lit section."""
        x = self.at(t)
        out = np.zeros(np.shape(x), bool)
        for a, b in self._inner(margin):
            out |= (x >= a) & (x <= b)
        return out


class Planner:
    """Chooses when to press and how long to hold, by trying a few hundred plans on the measured bar physics.

    Everything is counted in progress, so a hit, a misclick and time off the fish can be compared fairly.
    """
    STEP, AHEAD = 0.03, 1.7
    HIT, MISCLICK, RATE = 0.16, 0.085, 0.24       # RATE: 12% gained per second on the fish, or 12% lost off it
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
