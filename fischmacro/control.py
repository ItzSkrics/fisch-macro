"""Decides when to hold the mouse button. Holding pushes the bar right, releasing lets it fall left."""


class BarController:
    """Manual tuning: uses the Braking and Game delay settings as they are."""

    def __init__(self, settings=lambda: {"damping": 120, "game_delay": 50}):
        self.settings = settings
        self.on = self.frames = 0
        self.pos = self.t = None
        self.vel = 0.0
        self.width = 0.25

    def observe(self, left, right, now):
        pos = (left + right) / 2
        self.width += (right - left - self.width) * (1.0 if self.pos is None else 0.3)
        if self.pos is not None and now > self.t:
            dt = now - self.t
            if dt < 0.25:
                self.vel += ((pos - self.pos) / dt - self.vel) * min(1, dt / 0.03)
            else:
                self.vel = 0.0
        self.pos, self.t = pos, now

    @property
    def lead(self):
        s = self.settings()
        return (s["damping"] + s["game_delay"]) / 1000

    def rest(self, now):
        return min(max(self.pos + self.vel * self.lead, 0), 1)

    def pressed(self, down, now):
        pass

    def score(self, fish, target, now, tune=True):
        self.frames += 1
        self.on += abs(fish - self.pos) <= self.width / 2

    @property
    def on_fish(self):
        return self.on / self.frames if self.frames else 0.0

    def coast(self, now):
        pass

    def refine(self, now):
        pass

    def finish(self):
        return None

    def hold(self, target, now):
        if self.pos is None:
            return False
        half = self.width / 2
        target = min(max(target, half), 1 - half) if self.width < 1 else 0.5
        return target - (self.pos + self.vel * self.lead) > 0
