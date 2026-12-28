"""Self-tuning bar control.

Three things are learned while fishing and remembered per mode:
  1. how the bar moves  - its push to each side and the game's reaction time (BarModel.fit)
  2. how early to brake - by trying two settings in turns during the same reel (BrakeTuner)
  3. how it went        - time on the fish, average distance, and whether the fish was caught
"""
from __future__ import annotations
from collections import deque

import numpy as np

DEFAULTS = {"push": 2.4, "fall": 2.4, "delay": 0.05, "brake": 1.1, "fit": 0.0, "reels": 0}


def clean(learned):
    """Learned values come from a file, so make sure they are sane."""
    limits = {"push": (0.4, 14), "fall": (0.4, 14), "delay": (0, 0.25), "brake": (0.5, 3.5), "fit": (0, 1), "reels": (0, 1e9)}
    out = dict(DEFAULTS)
    for key, (lo, hi) in limits.items():
        v = (learned or {}).get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi:
            out[key] = float(v)
    return out


def fit_motion(t, x, half, presses):
    """Works out push, fall and delay from what the bar did after each press. None when the data can't tell.

    Uses x(t+h) - 2x(t) + x(t-h), which equals the acceleration weighted over that window. That stays
    accurate even when the button changes many times a second.
    """
    if len(t) < 60 or len(presses) < 6:
        return None
    t, x, half = np.asarray(t), np.asarray(x), np.asarray(half)
    h = 0.12
    mid = t[(t > t[0] + h) & (t < t[-1] - h)]
    at = lambda q: np.interp(q, t, x)
    near = lambda q: np.interp(q, t, np.minimum(x - half, 1 - half - x))
    dense = np.interp(mid, t[1:], np.diff(t)) < 0.06
    free = np.minimum.reduce([near(mid + d) for d in np.linspace(-h, h, 7)]) > 0.015   # walls bounce, so leave them out
    mid = mid[dense & free]
    if len(mid) < 40:
        return None
    second = (at(mid + h) - 2 * at(mid) + at(mid - h))
    grid = np.arange(-h, h + 1e-9, h / 12)
    kernel = np.maximum(0, h - np.abs(grid)); kernel *= h * h / kernel.sum()
    when = np.array([p[0] for p in presses]); state = np.array([p[1] for p in presses], float)
    best = None
    for delay in np.arange(0, 0.201, 0.01):
        q = mid[:, None] + grid[None, :] - delay
        i = np.searchsorted(when, q, side="right") - 1
        held = np.where(i >= 0, state[np.maximum(i, 0)], 0.0)
        up = held @ kernel
        A = np.stack([up, -(h * h - up)], axis=1)
        sol, *_ = np.linalg.lstsq(A, second, rcond=None)
        miss = ((A @ sol - second) ** 2).sum()
        if best is None or miss < best[0]:
            best = (miss, delay, sol)
    total = (second ** 2).sum()
    fit = 1 - best[0] / total if total > 0 else 0
    push, fall = best[2]
    if fit < 0.55 or not (0.4 <= push <= 14 and 0.4 <= fall <= 14):
        return None
    return {"push": float(push), "fall": float(fall), "delay": float(best[1]), "fit": float(fit)}


class BrakeTuner:
    """Compares two brake strengths in alternating seconds of real play and keeps the better one."""
    SLOT, SLOTS = 1.0, 14

    def __init__(self, brake):
        self.best, self.step, self.up = brake, 1.22, True
        self.scores = ([], [])
        self.arm, self.slot_end, self.sum, self.n = 0, None, 0.0, 0

    def trial(self):
        return min(3.5, max(0.5, self.best * (self.step if self.up else 1 / self.step)))

    @property
    def brake(self):
        return self.trial() if self.arm else self.best

    def feed(self, cost, now):
        if self.slot_end is None:
            self.slot_end = now + self.SLOT
        self.sum += cost; self.n += 1
        if now < self.slot_end:
            return
        if self.n > 5:
            self.scores[self.arm].append(self.sum / self.n)
        self.arm, self.slot_end, self.sum, self.n = 1 - self.arm, now + self.SLOT, 0.0, 0
        a, b = map(np.array, self.scores)
        if min(len(a), len(b)) < self.SLOTS:
            return
        noise = np.sqrt(a.var() / len(a) + b.var() / len(b)) + 1e-9
        if a.mean() - b.mean() > noise:
            self.best = self.trial()
        else:
            self.up = not self.up
            self.step = max(1.07, 1 + (self.step - 1) * 0.8)
        self.scores = ([], [])

    def new_reel(self):
        self.slot_end, self.sum, self.n = None, 0.0, 0


class AutoController:
    """Predicts the bar through the game's delay, and switches the button exactly when it must start braking."""

    def __init__(self, learned=None, tuner=None, fresh=False):
        self.locked = fresh                # a new reel is locked at first: the bar stays put whatever you press
        self.model = clean(learned)
        self.tuner = tuner or BrakeTuner(self.model["brake"])
        self.tuner.new_reel()
        self.pos = self.t = None
        self.vel, self.width = 0.0, 0.25
        self.presses = deque(maxlen=4000)
        self.track = []                    # t, pos, half width
        self.on = self.frames = 0
        self.error = 0.0
        self.refined = -9.0
        self.rest_at = self.locked_from = None

    # --- watching ----------------------------------------------------------------------
    def pressed(self, down, now):
        if not self.presses or self.presses[-1][1] != down:
            self.presses.append((now, down))

    def _travel(self, pos, vel, start, end):
        """Moves the model from start to end, using the presses that take effect in between."""
        m, down = self.model, False
        steps = []
        for t, d in reversed(self.presses):
            if t + m["delay"] <= start:
                down = d
                break
            if t + m["delay"] < end:
                steps.append((t + m["delay"], d))
        for t, d in [*reversed(steps), (end, None)]:
            dt = t - start
            a = m["push"] if down else -m["fall"]
            pos += vel * dt + 0.5 * a * dt * dt
            vel += a * dt
            start, down = t, d
        return pos, vel

    def observe(self, left, right, now):
        seen = (left + right) / 2
        if self.locked:
            self.rest_at = seen if self.rest_at is None else self.rest_at
            self.locked_from = now if self.locked_from is None else self.locked_from
            if abs(seen - self.rest_at) < 0.006 and now - self.locked_from < 2.6:
                self.width = right - left
                self.pos, self.vel, self.t = seen, 0.0, now
                return
            self.locked = False
        self.width += (right - left - self.width) * (1.0 if self.pos is None else 0.3)
        half = self.width / 2
        if self.pos is None or now - self.t > 0.25 or now <= self.t:
            self.pos, self.vel = seen, 0.0
        else:
            dt = now - self.t
            guess, vel = self._travel(self.pos, self.vel, self.t, now)
            off = seen - guess
            gain = min(1.0, dt / 0.03)
            self.pos = guess + off * (0.5 + 0.5 * gain)
            self.vel = vel + off / dt * 0.22 * gain
            if (left < 0.006 and self.vel < 0) or (right > 0.994 and self.vel > 0) or half >= 0.5:
                self.vel = 0.0
        self.t = now
        self.track.append((now, seen, half))

    def coast(self, now):
        """The bar is hidden for a moment: carry on from where it should be."""
        if self.pos is not None and now > self.t and not self.locked:
            pos, self.vel = self._travel(self.pos, self.vel, self.t, now)
            half = self.width / 2
            self.pos, self.t = min(max(pos, half), 1 - half) if half < 0.5 else 0.5, now

    def refine(self, now):
        """During the very first reel, don't wait for the end to learn how the bar moves."""
        if not self.track or self.model["reels"] or now - self.track[0][0] < 2.5 or now < self.refined + 1.5:
            return
        self.refined = now
        found = fit_motion(*zip(*self.track), list(self.presses))
        if found and found["fit"] > 0.9:
            self.model.update(found)

    def score(self, fish, target, now, tune=True):
        if self.locked:
            return
        half = max(self.width / 2, 0.02)
        self.frames += 1
        self.on += abs(fish - self.pos) <= half
        miss = min(abs(target - self.pos) / half, 2.5)
        self.error += miss
        if tune:
            self.tuner.feed(miss + (1.0 if abs(fish - self.pos) > half else 0.0), now)

    # --- deciding ----------------------------------------------------------------------
    def ahead(self, now):
        if self.locked:
            return self.pos, 0.0
        return self._travel(self.pos, self.vel, self.t, now + self.model["delay"])

    def rest(self, now):
        """Where the bar would come to a stop if it started braking now."""
        pos, vel = self.ahead(now)
        return min(max(pos + vel * abs(vel) / (2 * self.model["fall" if vel > 0 else "push"]), 0), 1)

    def hold(self, target, now):
        half = self.width / 2
        if self.pos is None:
            return False
        target = min(max(target, half), 1 - half) if self.width < 1 else 0.5
        pos, vel = self.ahead(now)
        stop = vel * abs(vel) / (2 * self.model["fall" if vel > 0 else "push"])
        # Deliberately ignores the fish's own speed: fish turn around so abruptly that following it costs more than it gains.
        return target - pos - stop * self.tuner.brake - vel * 0.015 > 0

    @property
    def cross_time(self):
        """Seconds to cross the whole track: full push, then full brake."""
        m = self.model
        return (2 * (1 / m["push"] + 1 / m["fall"])) ** 0.5

    # --- learning ----------------------------------------------------------------------
    def finish(self):
        """After a reel: returns what was learned, to be remembered."""
        m = dict(self.model)
        found = fit_motion(*zip(*self.track), list(self.presses)) if len(self.track) > 60 else None
        if found:
            share = max(0.25, 1 / (m["reels"] + 1))          # the first reel counts most, later ones refine it
            share *= min(1, max(0.1, (found["fit"] - 0.75) / 0.2))      # a reel that explains little teaches little
            # Much clearer than everything before: take most of it at once instead of creeping there over 50 catches.
            share = max(share, min(0.85, (found["fit"] - m["fit"]) * 1.2))
            for key in ("push", "fall", "delay", "fit"):
                m[key] += (found[key] - m[key]) * share
        m["brake"] = self.tuner.best
        m["reels"] += 1
        return {k: round(v, 4) for k, v in m.items()}

    @property
    def on_fish(self):
        return self.on / self.frames if self.frames else 0.0

    @property
    def distance(self):
        return self.error / self.frames if self.frames else 0.0
