"""Everything that has to be hit besides the fish: following all of it at once, and steering so that the most is hit.

`Tracker` follows notes, items, rocks and marks, any number at a time, and says where and when each one lands.
`Steerer` then looks two seconds ahead. It works out, for every place and speed the bar could have, how good the rest of
the way can be when all targets and the fish are counted together, using the bar's own measured push. The button that
leads to the better future is the one to use now. So it knows by itself when two targets fit under the bar at once,
when to leave early for a far one, and when to turn back.
"""
from __future__ import annotations
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Thing:
    x: float
    y: float                               # its lowest edge: 0 at the top of the area, 1 at the bar
    seen: float
    born: float
    vx: float = 0.0
    vy: float = 0.0
    count: int = 1
    hit: bool = False                      # the bar was under it when it came down
    path: list = field(default_factory=list)

    def at(self, now):
        dt = min(now - self.seen, 0.3)
        return self.x + self.vx * dt, self.y + self.vy * dt


class Tracker:
    """Follows everything that falls, drifts or just stands there."""
    FADES = 0.72                           # below this part of the way down it may fade out before it lands

    def __init__(self, speed=1.0, life=(1.2,), drops=False):
        self.things: list[Thing] = []
        self.speed = speed                 # of falling things, in areas per second
        self.lives = list(life)            # how long marks that don't fall stood there before they landed
        self.drops = drops                 # whatever shows up falls, so its landing can be told from the first picture
        self.fell = 0                      # once things were seen falling, whatever stands still isn't a target
        self.total, self.notice = 0, 0.8   # how many so far, and how long before landing they are first seen

    def recall(self, saved):
        """Starts with what earlier reels showed. It comes from a file, so it is checked."""
        if not isinstance(saved, dict):
            return
        ok = lambda v, lo, hi: isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi
        if ok(saved.get("speed"), 0.1, 6):
            self.speed = saved["speed"]
        if ok(saved.get("notice"), 0.05, 4):
            self.notice = saved["notice"]
        if ok(saved.get("fell"), 0, 9):
            self.fell = saved["fell"]
        lives = [v for v in saved.get("lives") or [] if ok(v, 0.1, 10)] if isinstance(saved.get("lives"), list) else []
        self.lives = lives or self.lives

    def memory(self):
        return {"speed": round(self.speed, 3), "notice": round(self.notice, 3), "fell": min(9, self.fell), "lives": [round(v, 2) for v in self.lives[-25:]]}

    def update(self, blobs, now):
        """blobs: [(x, y of the lowest edge)]. Returns [(x, thing)] of what reached the bar since the last picture."""
        pairs = []
        for i, t in enumerate(self.things):
            x, y = t.at(now)
            if t.count < 3 and not t.vy:
                y += self.speed * 0.5 * (now - t.seen)
            for j, b in enumerate(blobs):
                dx, dy = abs(b[0] - x), abs(b[1] - y)
                reach = 0.03 + 0.6 * (now - t.seen)
                if dx < reach and dy < 0.04 + (1.6 * self.speed if t.count < 3 else 0.7 * abs(t.vy) + 0.2) * (now - t.seen):
                    pairs.append((dx * 2 + dy, i, j))
        used_t, used_b = set(), set()
        for _, i, j in sorted(pairs):                                 # closest pairs first, each thing and blob once
            if i in used_t or j in used_b:
                continue
            used_t.add(i); used_b.add(j)
            self._move(self.things[i], *blobs[j], now)
        for j, b in enumerate(blobs):
            if j not in used_b:
                self.things.append(Thing(b[0], b[1], now, now, path=[(now, b[0], b[1])]))
        out, keep = [], []
        for t in self.things:
            gone = now - t.seen
            if self.falls(t):
                if self.eta(t, now) <= -0.03:
                    self._count(t)
                    self.fell += 1
                    out.append((self.place(t), t))
                elif gone < 0.12 or (t.y > self.FADES and gone < 0.6):
                    keep.append(t)
            elif gone > 0.08:
                if t.seen - t.born > 0.15 and abs(t.vy) < 0.05 and self.fell < 2:       # a mark: when it goes, its harpoon has landed
                    self.lives = [*self.lives[-60:], t.seen - t.born]
                    self._count(t)
                    out.append((t.x, t))
            else:
                keep.append(t)
        self.things = keep
        return out

    def _count(self, t):
        self.total += 1
        self.notice += (min(4.0, t.seen - t.born) - self.notice) * 0.15

    def _move(self, t, x, y, now):
        t.path = [p for p in t.path if now - p[0] < 0.4][-24:] + [(now, x, y)]
        t.x, t.y, t.seen, t.count = x, y, now, t.count + 1
        if len(t.path) >= 3 and t.path[-1][0] - t.path[0][0] > 0.03:
            p = np.array(t.path)
            s = p[:, 0] - p[:, 0].mean()
            spread = (s * s).sum()
            t.vy = float((s * p[:, 2]).sum() / spread)
            recent = p[p[:, 0] > now - 0.2]                           # sideways it may turn around, so only the latest counts
            if len(recent) >= 3:
                q = recent[:, 0] - recent[:, 0].mean()
                vx = float((q * recent[:, 1]).sum() / max(1e-9, (q * q).sum()))
                t.vx = vx if abs(vx) > 0.04 else 0.0
            if t.count >= 5 and t.vy > 0.15:
                self.speed += (t.vy - self.speed) * 0.1

    @staticmethod
    def falls(t):
        return t.count >= 3 and t.vy > 0.12 and t.path[-1][2] - t.path[0][2] > 0.012

    def eta(self, t, now):
        return (1 - t.y) / max(t.vy, 0.12) - (now - t.seen)

    def place(self, t, ahead=0.0):
        """Where it lands. Bounces off the ends, as it can't leave the track."""
        x = t.x + t.vx * min(1.2, max(0.0, (1 - t.y) / max(t.vy, 0.12)))
        x = x % 2
        return float(2 - x if x > 1 else x)

    def coming(self, now, marks=False):
        """[(x, seconds until it lands, how unsure that moment is)], soonest first. With marks, also what just stands there."""
        out = []
        for t in self.things:
            if self.falls(t):
                eta = self.eta(t, now) + 0.03             # it counts a moment after its edge touches the bar
                out.append((self.place(t), max(0.0, eta), 0.035 + 0.03 * eta + (0.03 if t.count < 6 else 0)))
            elif self.drops and now - t.born < 0.15 and t.y < 0.8 and t.count <= 4:
                eta = (1 - t.y) / max(0.12, self.speed) - (now - t.seen)
                out.append((t.x, max(0.0, eta), 0.08 + 0.05 * eta))
            elif marks and self.fell < 2 and t.count >= 2 and abs(t.vy) < 0.05:
                age = now - t.born
                left = [v - age for v in self.lives if v > age] or [0.12]
                out.append((t.x, max(0.05, float(np.median(left))), max(0.05, float(np.std(left)) if len(left) > 2 else 0.45)))
        return sorted(out, key=lambda v: v[1])


class Steerer:
    """Chooses the button by looking two seconds ahead over every place and speed the bar can have."""
    AHEAD, STEP = 2.2, 0.05
    NX, NV = 57, 41

    def __init__(self):
        self.key = None
        self.gain = 0.0                    # how much better holding is than letting go, for the log

    def _moves(self, half, push, fall):
        """Where each place and speed leads within one step, for both buttons. Only depends on the rod, so it is kept."""
        key = (round(half, 2), round(push, 1), round(fall, 1))
        if key == self.key:
            return
        self.key = key
        half, push, fall = key
        self.x = np.linspace(half, max(half + 0.02, 1 - half), self.NX)
        self.top = max(0.4, min(3.0, (2 * max(push, fall) * (self.x[-1] - self.x[0])) ** 0.5))
        # Finer around standing still, where it matters.
        s = np.linspace(-1, 1, self.NV)
        self.v = self.top * np.sign(s) * np.abs(s) ** 1.4
        X, V = np.meshgrid(self.x, self.v, indexing="ij")
        self.to = []
        for a in (push, -fall):
            x, v = self._step(X, V, a)
            self.to.append(self._corners(x.ravel(), np.clip(v, self.v[0], self.v[-1]).ravel()))

    def _step(self, x, v, a):
        """One step further. A wall stops the bar on the way, and it can use the rest of the step to get away from it."""
        dt, low, high = self.STEP, self.x[0], self.x[-1]
        x, v = np.clip(x, low, high), np.asarray(v, float)
        nx, nv = x + v * dt + 0.5 * a * dt * dt, v + a * dt
        for wall, room, speed, away in ((low, x - low, -v, a), (high, high - x, v, -a)):
            over = (nx < wall) if wall == low else (nx > wall)
            over = over | ((room < 1e-4) & (speed > 0))
            rest = dt - np.clip(room / np.maximum(speed, 1e-6), 0, dt)
            free = max(away, 0.0) * rest
            sign = 1 if wall == low else -1
            nx = np.where(over, wall + sign * 0.5 * free * rest, nx)
            nv = np.where(over, sign * free, nv)
        return nx, nv

    def _corners(self, x, v):
        fx = (x - self.x[0]) / (self.x[1] - self.x[0])
        i = np.clip(fx.astype(int) if np.ndim(fx) else int(fx), 0, self.NX - 2)
        j = np.clip(np.searchsorted(self.v, v, side="right") - 1, 0, self.NV - 2)
        p, q = np.clip(fx - i, 0, 1), np.clip((v - self.v[j]) / (self.v[j + 1] - self.v[j]), 0, 1)
        k = i * self.NV + j
        return (k, k + 1, k + self.NV, k + self.NV + 1), ((1 - p) * (1 - q), (1 - p) * q, p * (1 - q), p * q)

    @staticmethod
    def _value(field, corners):
        (a, b, c, d), (wa, wb, wc, wd) = corners
        return field[a] * wa + field[b] * wb + field[c] * wc + field[d] * wd

    def choose(self, pos, vel, width, push, fall, fish, targets, *, worth, rate, margin=0.12, often=0.0, notice=0.8, needs_fish=False):
        """True to hold. targets: [(x, seconds, unsure, sign)]; sign -1 is something to stay clear of.
        worth: a hit, in progress. rate: progress per second between being on the fish and being off it.
        often: new targets per second, which are seen `notice` seconds before they land."""
        half = min(0.48, width / 2)
        self._moves(half, push, fall)
        half = self.key[0]
        steps = int(self.AHEAD / self.STEP)
        x = self.x
        # The fish: free while it is well inside, dearer towards the edge, and it may have moved by later.
        free = fish is None                # the fish comes along with the bar, so only the targets matter
        off = np.zeros_like(x) if free else np.abs(x - fish) / half
        later = np.arange(steps)[:, None] * self.STEP
        edge = 0.82 - 0.10 * np.minimum(later, 1.0)
        each = -rate * self.STEP * (np.clip((off - edge) / 0.22, 0, 1) + 0.05 * off + 0.03 * off ** 2)
        if often:                          # wait where the next one can be reached, wherever it comes
            t = max(0.0, notice)
            right, left = (min(1.6 * t, 0.5 * a * t * t) + half * 0.9 for a in (push, fall))
            each = each + often * self.STEP * worth * (np.minimum(x + right, 0.94) - np.maximum(x - left, 0.06)) / 0.88
        times = (np.arange(steps) + 0.5) * self.STEP
        with_fish = np.clip((1.0 - off) / 0.08, 0, 1) if needs_fish else 1.0
        for tx, eta, unsure, sign in targets:
            if eta > self.AHEAD + 0.2:
                continue
            when = np.exp(-0.5 * ((times - eta) / max(unsure, self.STEP * 0.45)) ** 2)
            total = when.sum()
            if total < 1e-6:
                continue
            gap = np.abs(x - tx) / half
            if sign > 0:                   # under the bar: sure in the middle, less so at its very edge
                hit = np.clip((1.02 - gap) / max(0.02, margin), 0, 1) * with_fish
            else:
                hit = -np.clip((1.10 - gap) / 0.10, 0, 1)
            each = each + (when / total)[:, None] * hit * worth * min(1.0, 0.75 + 0.25 * (self.AHEAD - min(eta, self.AHEAD)) / self.AHEAD)
        # Backwards from the end: the best that can still be made of every place and speed.
        future = np.repeat((-rate * 0.35 * np.clip(off - 0.6, 0, 1.5))[:, None], self.NV, axis=1).ravel()
        each = np.repeat(each[:, :, None], self.NV, axis=2).reshape(steps, -1)
        for k in range(steps - 1, 0, -1):
            future = each[k] + np.maximum(self._value(future, self.to[0]), self._value(future, self.to[1]))
        out = []
        for a in (push, -fall):
            nx, nv = self._step(np.float64(pos), np.float64(vel), a)
            out.append(self._value(future, self._corners(np.float64(nx), np.clip(nv, self.v[0], self.v[-1]))))
        self.gain = float(out[0] - out[1])
        return self.gain > 0
