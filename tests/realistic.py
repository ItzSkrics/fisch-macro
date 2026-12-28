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
            self._draw_cast(img)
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
        if self.metronome:
            self._draw_dial(img, self.W / 2, y, L)
        if self.rod == "lullaby":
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
        elif self.rod == "guitar":
            self._guitar(img, at, l, r, f, y, k)
            fill, empty = [(96, 150, 104), (112, 166, 118)], ((8, 8, 8), 0.95)
        elif self.rod in PAINTED:
            self._painted(img, PAINTED[self.rod], y, k, inside)
            fill, empty = [(236, 236, 236)] * 2, ((16, 14, 18), 0.85)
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
        if self.knife:
            self._knife(img)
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

    def _guitar(self, img, at, l, r, f, y, k):
        """Black Fairy, as on video: a neck with strings, plants over both ends, a dark bar with a thin light edge and a cross
        in its middle, and a silver blade for the fish. A stunned fish is hidden by smoke."""
        ox, oy = self.origin
        H, W = img.shape[:2]
        T, B = int(round(y - 27 * k)), int(round(y + 27 * k))
        a, b, c, d = max(0, int(self.x0 - ox)), min(W, int(self.x0 + self.L - ox)), max(0, T - oy), min(H, B - oy)
        if a < b and c < d:
            xx, yy = np.meshgrid(np.arange(a, b) + ox, np.arange(c, d) + oy)
            u, v = (xx - self.x0) / self.L, (yy - T) / (B - T)
            part = np.empty((d - c, b - a, 3), np.float32)
            part[:] = (21, 20, 19)
            for s in range(5):                                   # the strings
                part[np.abs(v - (0.17 + 0.155 * s)) * (B - T) < 0.8 * max(1, k)] = (88, 86, 82)
            for lo, hi, c1 in ((0.0, 0.11, (62, 84, 74)), (0.74, 0.93, (76, 104, 84))):                  # plants
                leaf = (np.sin(u * 310 + v * 9) + np.sin(u * 170 - v * 13) + np.sin(v * 17)) > 0.55
                part[leaf & (u > lo) & (u < hi)] = c1
            on = (xx >= l) & (xx < r)
            w = np.clip((xx - l) / (r - l), 0, 1)                # the bar: grey with rusty clouds, over everything else
            cloud = 9 * np.sin(w * 23 + v * 3) * np.cos(v * 5 + w * 9)
            tone = np.stack((40 + 22 * np.exp(-((w - 0.36) / 0.09) ** 2) + 18 * np.exp(-((w - 0.75) / 0.13) ** 2) + cloud, 36 + cloud * 0.6, 35 + cloud * 0.6), axis=2)
            part[on] = tone[on]
            rim = on & ((np.minimum(xx - l, r - xx) < 2.6 * k) | (np.minimum(yy - T, B - yy) < 2 * k))
            part[rim] = (82, 102, 96)
            q = (xx - (l + r) / 2) / k
            part[on & (np.abs(q) < 10)] = (58, 48, 24)           # the cross
            part[on & (np.abs(q) < 33) & (v > 0.22) & (v < 0.62)] = (44, 38, 24)
            img[c:d, a:b] = np.clip(part, 0, 255).astype(np.uint8)
        if self.t < self.stunned_fish and self.t % 1.3 < 0.9:
            self.blend(img, f - 34 * k, y - 60 * k, f + 34 * k, y + 40 * k, (126, 140, 120), 0.75)
            return
        for j in range(int(-70 * k), int(36 * k)):               # the blade points down, a little slanted
            wide, lean = 9 * (1 - (j / k + 70) / 130), (j / k) * 0.045
            self._rect(img, f + (lean - wide) * k, y + j, f + lean * k, y + j + 1, (198, 198, 202))
            self._rect(img, f + lean * k, y + j, f + (lean + wide * 0.8) * k, y + j + 1, (92, 90, 94))

    def _painted(self, img, skin, y, k, inside):
        """Any other skin, from its colours; decorated ones with fangs and flowers."""
        x0, L, T, high = self.x0, self.L, y - 27 * k, 54 * k
        keep, self.skin = self.skin, skin
        self._rect(img, x0, T, x0 + L, T + high, skin["track"])
        self._rect(img, x0 + (self.pos - self.width / 2) * L, T, x0 + (self.pos + self.width / 2) * L, T + high, skin["bar"] if inside else tuple(int(v * 0.35 + r * 0.65) for v, r in zip(skin["bar"], (110, 22, 26))))
        if skin.get("decorated"):
            self._decorate(img, x0, T, L, high, inside)
        else:
            f = x0 + self.fish * L
            self._rect(img, f - 5.5 * k, T - 12 * k, f + 5.5 * k, T + high + 12 * k, skin["fish"])
        self.skin = keep

    def _knife(self, img):
        """Measured on video, at 1920 wide: 422 px of blade and handle, holes, and the line with its green cap."""
        u, cx, cy = self.W / 1920, self.W / 2, 0.5763 * self.H
        grown = min(1.0, (self.t - self.knife[1]) / 0.07)
        X, Y = lambda v: cx + v * u * grown, lambda v: cy + v * u * grown
        self._rect(img, X(-226), Y(-41), X(108), Y(41), (150, 150, 144))
        self._rect(img, X(-190), Y(-26), X(-20), Y(32), (38, 38, 34))
        self._rect(img, X(-20), Y(-26), X(100), Y(32), (122, 124, 108))
        self._rect(img, X(108), Y(-38), X(228), Y(-6), (24, 26, 22))
        self._rect(img, X(108), Y(-6), X(146), Y(34), (18, 18, 16))
        for hx, hw, hh in ((-68, 9, 6), (0, 14, 20), (68, 9, 6)):
            self._rect(img, X(hx - hw), Y(-hh), X(hx + hw), Y(hh), (96, 62, 60))
        self._rect(img, X(-34), Y(58), X(34), Y(76), (250, 250, 250))
        if self.knife[2]:
            self._circle(img, cx, cy, 92 * u, (214, 226, 190), None)
            return
        x, side = self.knife_at() * self.W, self.knife[0]
        self.blend(img, min(x, x + side * 30 * u), cy - 44 * u, max(x, x + side * 30 * u), cy + 44 * u, (150, 150, 150), 0.3)
        self._rect(img, x - 5 * u, cy - 61 * u, x + 4 * u, cy - 40 * u, (112, 128, 90))
        self._rect(img, x - 5 * u, cy - 40 * u, x + 4 * u, cy + 24 * u, (5, 4, 6))
        self._rect(img, x - 5 * u, cy + 24 * u, x + 4 * u, cy + 54 * u, (130, 126, 136))

    def _star(self, img, cx, cy, r):
        ox, oy = self.origin
        for flip in (1, -1):
            for j in range(int(-r), int(r)):
                half = (j + r) / (2 * r) * r
                y = cy + flip * (j - r * 0.05)
                self._rect(img, cx - half, y, cx + half, y + 1, (28, 24, 28))


PAINTED = {
    "red": {"bar": (200, 40, 40), "track": (24, 20, 24), "fish": (240, 220, 200)},
    "dark": {"bar": (66, 68, 78), "track": (28, 30, 36), "fish": (150, 160, 180)},
    "wood": {"bar": (250, 225, 90), "track": (120, 78, 44), "fish": (60, 40, 30)},
    "vampire": {"decorated": "fish", "bar": (205, 0, 4), "track": (200, 200, 200), "teeth": (240, 240, 238), "fish": (116, 60, 38), "flower": (120, 4, 8)},
    "frozen": {"decorated": "fish", "bar": (90, 190, 235), "track": (46, 60, 110), "teeth": (225, 245, 255), "fish": (250, 214, 90), "flower": (150, 90, 200)},
}
LOOKS = ["normal", "lullaby", "aria", "guitar", *PAINTED]
# Pinion's Aria doubles the bar's speed. A usual bar was measured at 0.66 on a real PC.
ROD = {"black_fairy": ("guitar", {"width": 0.425, "push": 0.66}), "lullaby": ("lullaby", {"width": 0.58}), "pinions_aria": ("aria", {"width": 0.30, "push": 1.32})}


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
