"""The simulator, drawn the way the real game looks. Sizes and colours were measured on real screenshots:
a see-through track, a marker that sticks out of it, the fish and mouse icons, the prompt text, and the reels of
Lullaby (a round metronome) and Pinion's Aria (a light track)."""
import math

import numpy as np

from fischmacro.simulator import Simulator


def backdrop(kind, W, H, seed=1):
    """Scenery with the things that caused trouble: bright players behind the reel, stripes, night, fog."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:H, 0:W + 80].astype(np.float32)
    img = np.zeros((H, W + 80, 3), np.float32)
    base = {"day": ((120, 170, 215), (40, 110, 150)), "night": ((40, 40, 75), (18, 20, 40)), "fog": ((210, 214, 220), (180, 186, 196)),
            "snow": ((190, 205, 225), (238, 242, 250)), "player": ((70, 70, 110), (105, 90, 140))}[kind]
    top = y < H * 0.5
    for k in range(3):
        img[..., k] = np.where(top, base[0][k], base[1][k])
    img += (np.sin((x * 0.5 + y * 2.2) / 14) * (14 if kind != "player" else 30))[..., None]
    img += rng.normal(0, 3, img.shape)
    if kind == "player":                                         # someone glowing white, right behind the reel
        body = (np.abs(x - W * 0.66) < W * 0.075) & (y > H * 0.35)
        img[body] = 252
        img[(np.abs(x - W * 0.42) < W * 0.03) & (y > H * 0.55)] = (45, 40, 45)
    return np.clip(img, 0, 255).astype(np.uint8)


class RealSim(Simulator):
    def __init__(self, clock, rod="normal", scene="day", size=(1920, 1080), image=None, sway=1.0, slides=True, **options):
        self.W, self.H = size
        super().__init__(clock, **{"width": 0.45, "push": 1.41, "measured": True, **options})
        self.W, self.H = size
        self.rod, self.sway, self.slides = rod, sway, slides
        self.back = image if image is not None else backdrop(scene, *size)
        self.L = 0.4042 * self.W
        self.k = self.L / 1035                                   # one pixel of the screenshot at 2560 wide
        self.x0, self.y = (self.W - self.L) / 2, 0.8591 * self.H
        self.rest = self.y                                       # where it ends up after sliding in from below

    def _scene(self, img):
        ox, oy = self.origin
        move = int(20 + 18 * self.sway * math.sin(self.t * 0.7))        # the camera and the people move a little
        lift = int(3 * self.sway * math.sin(self.t * 1.3))
        h, w = img.shape[:2]
        rows = np.clip(np.arange(oy, oy + h) + lift, 0, self.back.shape[0] - 1)
        img[:] = self.back[rows, ox + move:ox + move + w]

    def grab(self, region):
        with self.lock:
            self._advance()
            x0, y0, x1, y1 = region
            X0, Y0, X1, Y1 = round(x0 * self.W), round(y0 * self.H), round(x1 * self.W), round(y1 * self.H)
            self.origin = (X0, Y0)
            img = np.empty((Y1 - Y0, X1 - X0, 3), np.uint8)
            self._scene(img)
            if self.messages:
                self._draw_messages(img)
            if self.state == "shake":
                self._draw_shake(img)
            elif self.state == "reel":
                if self.rod == "aria":                           # the whole screen gets darker, as on the video
                    img[:] = (img * 0.55).astype(np.uint8)
                self.y = self.rest + 0.30 * self.H * math.exp(-7.1 * (self.t - self.hooked)) * self.slides
                self._draw_reel(img)
            elif self.slides and self.t - self.landed_at < 0.35:     # it slides out of the picture again
                self.y = self.rest + 0.30 * self.H * ((self.t - self.landed_at) / 0.35) ** 2
                self._draw_reel(img)
            elif self.slides and self.t - self.landed_at < 4:        # what you caught is written right where the bar was
                for i, c in enumerate(((235, 235, 235), (200, 130, 240), (235, 235, 235))):
                    self._text(img, (0.39 + 0.12 * i) * self.W, 0.853 * self.H, 0.11 * self.W, 0.02 * self.H, 13, c)
            return img

    def across(self, img, a, b, c, d, stops, alpha=1.0):
        """A colour gradient from left to right."""
        ox, oy = self.origin
        A, B, C, D = (int(round(v)) for v in (a - ox, b - oy, c - ox, d - oy))
        xs = np.arange(max(0, A), min(img.shape[1], C))
        rows = slice(max(0, B), max(0, D))
        if len(xs) and img[rows].size:
            u = (xs - A) / max(1, C - A)
            line = np.stack([np.interp(u, np.linspace(0, 1, len(stops)), [s[k] for s in stops]) for k in range(3)], axis=1)
            img[rows, xs[0]:xs[-1] + 1] = (img[rows, xs[0]:xs[-1] + 1] * (1 - alpha) + line[None] * alpha).astype(np.uint8)

    def _draw_reel(self, img):
        if self.lanes:
            return self._draw_lanes(img)
        k, L, x0, y = self.k, self.L, self.x0, self.y
        at = lambda f: x0 + f * L
        l, r, T, B = at(self.pos - self.width / 2), at(self.pos + self.width / 2), y - 27 * k, y + 27 * k
        inside, f = abs(self.fish - self.pos) <= self.width / 2, at(self.fish)
        if self.rod == "lullaby":
            self._draw_dial(img, self.W / 2, y, L)
            self.blend(img, 0, y - 36 * k, self.W, y + 45 * k, (190, 190, 235), 0.45)          # the light beam behind it
            self.blend(img, x0, y - 21 * k, x0 + L, y + 21 * k, (48, 42, 60), 0.92)
            self.across(img, l, T, r, B, [(250, 212, 200), (250, 235, 192), (222, 246, 214), (210, 240, 244)])
            self._star(img, at(self.pos), y, 24 * k)
            if self.t % 4 < 1.6 and self.t - self.hooked > 2:    # drops around the middle of the bar, from an enchantment
                for i in range(-4, 5):
                    for up in (-1, 1):
                        c = at(self.pos) + i * 27 * k
                        self._rect(img, c - 9 * k, y + up * 24 * k - 15 * k, c + 9 * k, y + up * 24 * k + 15 * k, (150, 160, 175))
                        self._rect(img, c - 7 * k, y + up * 24 * k - 13 * k, c + 7 * k, y + up * 24 * k + 13 * k, (238, 246, 250))
            for wide, much in ((19, 0.22), (15, 0.25), (11, 0.35), (8, 0.35)):                    # a soft dark glow
                self.blend(img, f - wide * k, y - 41 * k, f + wide * k, y + 38 * k, (70, 66, 60), much)
            self._rect(img, f - 5.5 * k, y - 38 * k, f + 5.5 * k, y + 36 * k, (38, 33, 40))
            self._circle(img, f, y - 96 * k, 13 * k, (246, 246, 255), (255, 255, 255))            # the white light above it
            fill, empty = [(250, 212, 200), (250, 235, 192), (222, 246, 214)], ((52, 46, 62), 0.95)
        elif self.rod == "aria":
            self.blend(img, x0, y - 21 * k, x0 + L, y + 21 * k, (208, 198, 222), 0.78)
            self._rect(img, l - 2 * k, T - 2 * k, r + 2 * k, B + 2 * k, (238, 240, 252))
            if inside:
                self.across(img, l, T, r, B, [(168, 226, 244), (188, 206, 246), (232, 196, 246)])
            else:                                                # greyish red, more so in the middle
                self.across(img, l, T, r, B, [(118, 128, 142), (176, 104, 130), (160, 100, 130)])
            if self.t - self.missed_at < 0.35:
                self.blend(img, l, T, r, B, (222, 60, 66), 0.75)
            for d, c in ((0, (70, 214, 232)), (1, (232, 130, 226))):
                self._rect(img, f - 5.5 * k, y + (-42 + 40 * d) * k, f + 5.5 * k, y + (-2 + 40 * d) * k, c)
            self._rect(img, f - 24 * k, y - 95 * k, f + 14 * k, y - 60 * k, (236, 226, 246))      # the dove
            fill, empty = [(168, 226, 244), (232, 196, 246)], ((90, 84, 104), 0.8)
        else:
            self.blend(img, x0, y - 22 * k, x0 + L, y + 22 * k, (6, 6, 8), 0.76)
            self._rect(img, l, T, r, B, (241, 241, 241))
            a = at(self.pos) + (1 if self.down else -1) * (self.width / 2 * L - 50 * k)          # the arrow
            self._rect(img, a - 18 * k, y - 3 * k, a + 18 * k, y + 3 * k, (127, 127, 127))
            self._rect(img, f - 5.5 * k, y - 44 * k, f + 5.5 * k, y + 41 * k, (67, 75, 91))
            for i in range(-18, 19, 3):                          # the fish icon
                self.blend(img, f + (i - 6) * k, y - (69 + i * 0.7 + 9) * k, f + (i - 2) * k, y - (69 + i * 0.7 - 9) * k, (130, 150, 170), 0.8)
            fill, empty = [(255, 255, 255)] * 2, ((14, 14, 18), 0.72)
        self._rect(img, self.W / 2 - 7 * k, y - 160 * k, self.W / 2 + 7 * k, y - 138 * k, (240, 240, 240) if math.sin(self.t * 6) > 0 else (190, 190, 190))
        self._text(img, self.W / 2, y - 125 * k, 170 * k, 15 * k, 18, (255, 255, 255))
        P, Q, py = self.W / 2 - 279 * k, self.W / 2 + 279 * k, y + 77 * k
        self.blend(img, P, py - 7 * k, Q, py + 7 * k, *empty)
        self.across(img, P, py - 7 * k, P + (Q - P) * max(0, min(1, self.progress)), py + 7 * k, fill)
        full = (Q - P) * max(0, min(1, self.progress))
        slide = P + (self.t * 90 * k) % (560 * k)                # a red stripe slides over the filled part
        for j in range(int(14 * k)):
            a = slide - j
            if P < a and a + 11 * k < P + full:
                self._rect(img, a, py - 7 * k + j, a + 11 * k, py - 6 * k + j, (205, 80, 66))
        self._text(img, self.W / 2, y + 118 * k, 250 * k, 22 * k, 20, (190, 200, 235))
        self._extras(img, at)

    def _extras(self, img, at):
        k = self.k
        for x, lands in self.marks:
            p = at(x)
            self._rect(img, p - 4 * k, self.y - 92 * k, p + 4 * k, self.y - 64 * k, (255, 210, 60))
            self._rect(img, p - 4 * k, self.y - 58 * k, p + 4 * k, self.y - 48 * k, (255, 210, 60))
        for x, v, _, colour, _ in (self.items if not self.lanes else []):
            p, q = at(x), 0.30 * self.H + v * (self.y - 27 * k - 0.30 * self.H)
            self._rect(img, p - 13 * k, q - 26 * k, p + 13 * k, q, colour)
        for x, v, _ in self.notes:                                  # measured on video: lilac turning light blue, with a glow
            p, q = at(x), 0.30 * self.H + v * (self.y - 27 * k - 0.30 * self.H)
            lilac, blue = (200, 200, 240), (189, 204, 241)
            for r, much in ((40, 0.10), (32, 0.14)):
                self.blend(img, p - r * k, q - (22 + r) * k, p + r * k, q - (22 - r) * k, (150, 140, 215), much)
            self._rect(img, p - 11 * k, q - 45 * k, p + 23 * k, q - 36 * k, lilac)                 # the beam, two stems, two heads
            self._rect(img, p - 11 * k, q - 45 * k, p - 6 * k, q - 4 * k, lilac)
            self._rect(img, p + 18 * k, q - 45 * k, p + 23 * k, q - 4 * k, blue)
            self._rect(img, p - 23 * k, q - 12 * k, p - 6 * k, q, blue)
            self._rect(img, p + 6 * k, q - 12 * k, p + 23 * k, q, blue)
        if self.spot:
            p = at(self.spot[0])
            self._rect(img, p - 15 * k, self.y - 22 * k, p + 15 * k, self.y + 22 * k, (226, 96, 255) if self.t >= self.spot[1] - 0.35 else (128, 52, 150))

    def _star(self, img, cx, cy, r):
        ox, oy = self.origin
        for flip in (1, -1):
            for j in range(int(-r), int(r)):
                half = (j + r) / (2 * r) * r
                y = cy + flip * (j - r * 0.05)
                self._rect(img, cx - half, y, cx + half, y + 1, (28, 24, 28))


# Pinion's Aria doubles the bar's speed. A usual bar was measured at 0.66 on a real PC.
ROD = {"lullaby": ("lullaby", {"width": 0.58}), "pinions_aria": ("aria", {"width": 0.30, "push": 1.32})}


def play(mode_id, scene="day", seconds=100, seed=1, frame=1 / 60, sim=None, rod=None, delay=0.05, **changes):
    from fischmacro.engine import Engine, Memory
    from fischmacro.modes import load_modes
    from helpers import FrameClock
    clock, mode = FrameClock(frame), load_modes()[mode_id]
    look, more = ROD.get(mode_id, ("normal", {}))
    options = {**mode.simulation, **more, **(sim or {})}
    game = RealSim(clock, rod=rod or look, scene=scene, seed=seed, delay=delay, **options)
    grab = game.grab
    game.grab = lambda region: (clock.sleep(frame), grab(region))[1]
    s, memory, logs = {**mode.defaults(), **changes}, Memory(), []
    engine = Engine(lambda level, text: logs.append((level, text)), limit_minutes=lambda: seconds / 60)
    engine.start(mode, game, lambda: memory.apply(s, mode_id), clock=clock, memory=memory)
    engine.learned = memory.data
    engine._thread.join(400)
    assert not engine.active
    return engine, game, logs
