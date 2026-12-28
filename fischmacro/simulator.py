"""A stand-in for the game: draws the minigame as pixels and reacts to mouse and keys.

Used by Practice run and by the tests. The macro sees only the drawn picture, exactly as with Roblox.
It approximates the game's feel; it is not a copy of its physics.
"""
import functools
import math
import random
import threading
import numpy as np

COLOURS = {"fish": "#434B5B", "bar": "#F1F1F1", "bar_off": "#6E161A", "shake_colour": "#FFFFFF",
           "note": "#F2C14E", "note_alt": None, "mark": "#FF4D4D"}
LAYOUT = {"reel": [0.30, 0.840, 0.70, 0.8771], "notes_area": [0.30, 0.26, 0.70, 0.838], "shake": [0.2, 0.1, 0.8, 0.74],
          "marks_area": [0.30, 0.76, 0.70, 0.835]}
ITEMS = ((90, 200, 120), (235, 120, 60), (70, 130, 240), (240, 210, 70), (200, 80, 200))
FROM = 0.30                                # where notes and items appear, in window heights
_rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _alone(method):
    """The macro may press keys on one thread while it takes a picture on another."""
    @functools.wraps(method)
    def run(self, *args):
        with self.lock:
            return method(self, *args)
    return run


# The Lullaby rod's modes, measured on video: seconds per full swing, and the lit parts of the half circle in degrees.
SONGS = {
    "resistant": (1.58, ((-91, -54), (-8.5, 8.5), (54, 91))),
    "quickening": (0.79, ((-91, 1.5),)),
    "strengthening": (1.58, ((-8.5, 8.5),)),
    "fortuitous": (0.79, ((-1.5, 91),)),
    "prismatic": (0.73, ((-91, -54), (54, 91))),
}


class Simulator:
    W, H = 1280, 720

    def __init__(self, clock, aria=False, seed=None, delay=0.05, bites=True, lockout=1.0, parry=False,
                 harpoons=False, metronome=False, width=0.30, swing=None, song="resistant", push=None, fall=None, scenery=None, skin=None,
                 cast_speed=2.44, cast_curve=False, cast_at=(0.60, 0.24, 8, 190), items=False, rocks=False, ability=False, clicks=False, holds=0, lanes=False, prompt="round", messages=True, measured=False, calm=0.9,
                 note_speed=0.6, note_gap=None, item_speed=0.35, item_gap=(0.8, 1.6), drift=0.0, item_colours=2, note_miss=0.05, judge=False, judge_speed=0.176):
        self.lock = threading.RLock()
        self.items_on, self.rocks, self.ability, self.clicks, self.hold_need = items, rocks, ability, clicks, holds
        self.items, self.next_item, self.boost_at, self.uses, self.held_since = [], 0.0, -9.0, 0, None
        self.possible, self.got = 0, 0               # targets the bar could have reached from where it was, and how many of those it hit
        self.note_miss = note_miss
        self.judge, self.judge_speed, self.knife, self.next_knife, self.edge = judge, judge_speed, None, 0.0, 0
        self.item_colours = 1 if rocks else item_colours
        self.lanes, self.missed_at = lanes, -9.0
        self.note_speed, self.note_gap = note_speed, note_gap      # window heights per second, as measured on video; seconds between notes
        self.item_speed, self.item_gap, self.drift = item_speed, item_gap, drift      # drift: sideways, track lengths per second
        self.measured, self.calm = measured, calm    # move like the recording of a real reel; calm is Resilience
        self.prompt_look, self.messages, self.landed_at = prompt, messages, -99.0      # the last catch, for its message
        self.cancelled, self.recasts = False, 0      # a click beside the prompt pulls the line in
        self.cast_speed, self.cast_curve, self.cast_at = cast_speed, cast_curve, cast_at      # fills per second; x, y, width, height
        self.casts, self.cast_shown = [], None
        self.skin = skin or {}             # bar, track, fish, off: colours that replace the usual ones
        self.clock, self.aria, self.rng = clock, aria, random.Random(seed)
        self.delay, self.bites, self.lockout = delay, bites, lockout
        self.free_at = 0.0
        self.parry, self.spot, self.stray = parry, None, 0
        self.harpoons, self.metronome, self.full_width = harpoons, metronome, width
        self.swing, self.lit = swing or SONGS[song][0], SONGS[song][1]
        self.marks, self.last_section, self.off_beat = [], None, 0
        self.chances, self.was_over = 0, None        # how often the hand came over a lit part
        self.ray_at, self.stunned_fish = 0.0, 0.0
        self.scenery = scenery             # optional pictures to play behind the display
        self.push, self.fall = push or (3.4 if aria else 2.2), fall or push or (3.4 if aria else 2.2)
        self.shift = (0.0, 0.0)            # moves the whole reel display, for testing the search
        self.t = clock.now()
        self.queue, self.down, self.cursor = [], False, (0.5, 0.5)
        self.state, self.pressed_at = "idle", 0
        self.caught = self.lost = self.hits = self.misses = 0
        self.focus = True
        self.history = []

    # --- the interface the engine uses -------------------------------------------------
    def size(self):
        return self.W, self.H

    def focused(self):
        return self.focus

    @_alone
    def mouse(self, down):
        self._advance()
        self.queue.append((self.clock.now() + self.delay, down))

    def move(self, x, y):
        self.cursor = (x, y)

    @_alone
    def key(self, name, each=0.02):
        self._advance()
        if name == "Shift":
            self.right_click()
        if name == "Enter" and self.state == "shake":
            self._shaken()

    def left_is_down(self):
        return True

    @_alone
    def keys(self, names):
        """Music game: each key hits the note nearest the line in its lane."""
        self._advance()
        for name in names:
            lane = "DFJK".find(name)
            near = [n for n in self.items if n[0] == lane and abs(n[1] - self.t - self.delay) < 0.09]
            if self.state == "reel" and near:
                self.items.remove(min(near, key=lambda n: abs(n[1] - self.t)))
                self.hits += 1
                self.progress += 0.02
            else:
                self.stray += 1

    @_alone
    def right_click(self):
        self._advance()
        if self.state == "reel" and self.ability and self.t - self.boost_at >= 10:
            self.boost_at, self.uses = self.t, self.uses + 1
        if self.state == "reel" and self.judge:
            self.queue.append((self.clock.now() + self.delay, "right"))        # takes as long as any other click
            return
        if self.state != "reel" or not self.spot:
            return
        x, lands, second = self.spot
        if lands - 0.35 <= self.t and abs(x - self.pos) <= self.width / 2:
            self.hits += 1
            self.progress += 0.10 if second else 0.25
            self.spot = None if second else (self.rng.uniform(0.08, 0.92), self.t + 1.3, True)
        else:
            self.stray += 1

    def knife_at(self):
        """Where the line is, in window widths. It comes from either end, at a steady speed."""
        side, since = self.knife[0], self.t - self.knife[1]
        return 0.5 + side * (0.125 - self.judge_speed * max(0.0, since - 0.07))

    def _judge(self):
        """Black Fairy: the middle of the knife pays 55% and stuns the fish, anywhere else 10%."""
        if not self.knife or self.knife[2]:
            self.stray += 1
            return
        if abs(self.knife_at() - 0.5) <= 0.0135:
            self.hits += 1
            self.progress += 0.55
            self.stunned_fish = self.t + 4
        else:
            self.misses += 1
            self.progress += 0.10
        self.knife[2] = self.t

    def parry_buttons(self):
        return [False, False]

    @_alone
    def grab(self, region):
        self._advance()
        x0, y0, x1, y1 = region
        X0, Y0, X1, Y1 = round(x0 * self.W), round(y0 * self.H), round(x1 * self.W), round(y1 * self.H)
        self.origin = (X0, Y0)
        img = np.empty((Y1 - Y0, X1 - X0, 3), np.uint8)
        split = max(0, min(img.shape[0], round(0.5 * self.H) - Y0))
        img[:split] = (92, 140, 168)
        img[split:] = (24, 66, 92)
        if self.scenery is not None:
            img[:] = self.scenery[int(self.t * 20) % len(self.scenery)][Y0:Y1, X0:X1]
        self._rect(img, 100, 90, 420, 130, (255, 255, 255))      # a bright cloud, to fool the shake finder
        self._draw_cast(img)
        if self.messages:
            self._draw_messages(img)
        if self.state == "shake":
            self._draw_shake(img)
        elif self.state == "reel":
            self._draw_reel(img)
        return img

    # --- drawing -----------------------------------------------------------------------
    def _rect(self, img, x0, y0, x1, y1, colour):
        ox, oy = self.origin
        x0, x1, y0, y1 = (max(0, int(round(v))) for v in (x0 - ox, x1 - ox, y0 - oy, y1 - oy))
        img[y0:y1, x0:x1] = colour

    def _draw_shake(self, img):
        cx, cy = self.prompt[0] * self.W, self.prompt[1] * self.H
        if self.prompt_look == "round":
            return self._draw_button(img, cx, cy)
        self._rect(img, cx - 55, cy - 55, cx + 55, cy + 55, (30, 32, 38))
        for i in range(5):                                       # five letter-like strokes
            x = cx - 38 + i * 16
            self._rect(img, x, cy - 10, x + 4, cy + 10, (255, 255, 255))
            self._rect(img, x, cy - 2, x + 11, cy + 2, (255, 255, 255))

    def _draw_button(self, img, cx, cy):
        """As in Fisch: a dark see-through disc, a thin light ring just inside it, thin letters in the middle."""
        ox, oy = self.origin
        big = self.H * 0.061
        x0, x1 = max(0, int(cx - big - 2 - ox)), min(img.shape[1], int(cx + big + 3 - ox))
        y0, y1 = max(0, int(cy - big - 2 - oy)), min(img.shape[0], int(cy + big + 3 - oy))
        if x0 >= x1 or y0 >= y1:
            return
        yy, xx = np.mgrid[y0:y1, x0:x1]
        far = np.hypot(xx + 0.5 + ox - cx, yy + 0.5 + oy - cy)
        part = img[y0:y1, x0:x1].astype(np.float32)
        part[far <= big] *= 0.38
        ring = np.clip(1.2 - np.abs(far - big * 0.92), 0, 1)[..., None] * 0.6
        part = part * (1 - ring) + 225 * ring
        img[y0:y1, x0:x1] = part.astype(np.uint8)
        self._text(img, cx, cy, big * 1.36, big * 0.36, 5, (250, 250, 250), thin=True)

    def _text(self, img, cx, cy, width, height, letters, colour, thin=False):
        """Something with the density and shape of a line of white letters."""
        step = width / letters
        t = max(1.0, height * (0.11 if thin else 0.2))
        for i in range(letters):
            x, kind = cx - width / 2 + i * step, (i * 7 + letters) % 5
            if kind == 3 and not thin:
                continue                                         # a space
            self._rect(img, x, cy - height / 2, x + t, cy + height / 2, colour)
            if kind != 2:
                self._rect(img, x + step * 0.62, cy - height / 2, x + step * 0.62 + t, cy + height / 2, colour)
            self._rect(img, x, cy - t / 2, x + step * 0.66, cy + t / 2, colour)

    def _draw_messages(self, img):
        """What Fisch writes in white: your name above your head, and after a catch the news about it, line by line."""
        W, H, since = self.W, self.H, self.t - self.landed_at
        self._text(img, 0.5 * W + 3 * math.sin(self.t * 1.7), 0.38 * H + 4 * math.sin(self.t), 0.085 * W, 0.024 * H, 11, (255, 255, 255))
        for after, y, wide in ((0.3, 0.765, 0.22), (2.4, 0.735, 0.14), (3.4, 0.705, 0.26)):
            if after <= since < 7:
                self._text(img, 0.5 * W, y * H, wide * W, 0.022 * H, int(wide * 150), (255, 255, 255))
        if 2.0 <= since < 6:
            self._text(img, 0.5 * W, (0.33 - 0.02 * since) * H, 0.09 * W, 0.024 * H, 11, (255, 255, 255))

    def blend(self, img, a, b, c, d, colour, alpha):
        ox, oy = self.origin
        a, c, b, d = (max(0, int(round(v))) for v in (a - ox, c - ox, b - oy, d - oy))
        part = img[b:d, a:c]
        if part.size:
            part[:] = (part * (1 - alpha) + np.array(colour) * alpha).astype(np.uint8)

    def _draw_lanes(self, img):
        self.blend(img, 0, 0, self.W, self.H, (0, 0, 4), 0.72)
        colours = ((74, 226, 226), (140, 108, 255), (232, 226, 140), (250, 118, 190))
        r = 0.0345 * self.W
        for i, c in enumerate(colours):
            x = (0.304 + 0.126 * i) * self.W
            self.blend(img, x - 0.054 * self.W, 0, x + 0.054 * self.W, self.H, c, 0.10)
            self._circle(img, x, 0.88 * self.H, r, c, None)
        for lane, lands in self.items:
            x, y = (0.304 + 0.126 * lane) * self.W, (0.88 - (lands - self.t) * 0.62) * self.H
            c = colours[lane]
            self._circle(img, x, y, r, c, tuple(int(v * 0.6) for v in c))
        if int(self.t * 2) % 3 == 0:
            self._text(img, 0.49 * self.W, 0.38 * self.H, 0.12 * self.W, 0.045 * self.H, 7, (20, 240, 180))

    def _circle(self, img, cx, cy, r, ring, fill):
        ox, oy = self.origin
        a, b, c, d = max(0, int(cx - r - ox)), max(0, int(cy - r - oy)), min(img.shape[1], int(cx + r - ox) + 1), min(img.shape[0], int(cy + r - oy) + 1)
        if a >= c or b >= d:
            return
        yy, xx = np.mgrid[b:d, a:c]
        far = np.hypot(xx + ox + 0.5 - cx, yy + oy + 0.5 - cy) / r
        part = img[b:d, a:c]
        if fill:
            part[far < 0.84] = fill
        part[(far >= 0.82) & (far <= 1)] = ring

    def _draw_reel(self, img):
        if self.lanes:
            return self._draw_lanes(img)
        x0, y0, x1, y1 = LAYOUT["reel"]
        L, T, R, B = x0 * self.W, y0 * self.H, x1 * self.W, y1 * self.H
        span = R - L
        if self.metronome:
            self._draw_dial(img, (L + R) / 2, (T + B) / 2, span)
        self._rect(img, L, T, R, B, self.skin.get("track", (22, 24, 30)))
        high = B - T
        P, Q, y = L + 0.231 * span, R - 0.231 * span, (T + B) / 2 + high * 1.426
        self._rect(img, P, y - high * 0.13, Q, y + high * 0.13, (20, 23, 27))
        self._rect(img, P, y - high * 0.13, P + (Q - P) * max(0, min(1, self.progress)), y + high * 0.13, (255, 255, 255))
        inside = abs(self.fish - self.pos) <= self.width / 2
        l, w = L + (self.pos - self.width / 2) * span, self.width * span
        colour = self.skin.get("bar", _rgb(COLOURS["bar"])) if inside else self.skin.get("off", _rgb(COLOURS["bar_off"]))
        if isinstance(colour, list):                             # several colours side by side, like a gradient
            for k, c in enumerate(colour):
                self._rect(img, l + w * k / len(colour), T, l + w * (k + 1) / len(colour), B, c)
        else:
            self._rect(img, l, T, l + w, B, colour)
        if self.spot:
            glow = self.t >= self.spot[1] - 0.35
            p = L + self.spot[0] * span
            self._rect(img, p - 11, T, p + 11, B, (226, 96, 255) if glow else (128, 52, 150))
        for x, lands in self.marks:
            p, y = L + x * span, 0.775 * self.H
            self._rect(img, p - 3, y, p + 3, y + 16, _rgb(COLOURS["mark"]))
            self._rect(img, p - 3, y + 20, p + 3, y + 26, _rgb(COLOURS["mark"]))
        for x, y, _, colour, _ in self.items:
            p, q = L + x * span, (FROM + y * (0.838 - FROM)) * self.H
            self._rect(img, p - 9, q - 16, p + 9, q, colour)
        f = L + self.fish * span
        self._rect(img, f - 2, T, f + 2, B, self.skin.get("fish", _rgb(COLOURS["fish"])))
        if self.skin.get("decorated"):
            self._decorate(img, L, T, span, high, inside)
        top = FROM * self.H
        for x, y, _ in self.notes:
            px, py = L + x * span, top + y * (T - top)
            self._rect(img, px - 8, py - 7, px + 8, py + 7, _rgb(COLOURS["note"]))
            self._rect(img, px + 5, py - 24, px + 8, py, _rgb(COLOURS["note"]))

    def _decorate(self, img, L, T, span, high, inside):
        """A skin with everything on it: shaded metal, teeth around a pointed fish marker, flowers over the ends."""
        ox, oy = self.origin
        H, W = img.shape[:2]
        rows, x = np.arange(int(T), int(T + high)), np.arange(W) + ox
        rows = rows[(rows >= oy) & (rows < oy + H)]
        track, bar, teeth, fish, flower = (np.array(self.skin[k], np.float32) for k in ("track", "bar", "teeth", "fish", "flower"))
        at = (x - L) / span
        for y in rows.tolist():
            v = (y - T) / high
            light = 0.62 + 0.38 * math.sin(math.pi * (0.15 + 0.8 * v)) + (0.16 if 0.5 < v < 0.68 else 0)
            line = np.where((at >= 0)[:, None], track * light, img[y - oy])
            on = np.abs(at - self.pos) <= self.width / 2
            line[on] = bar * light * (1 if inside else 0.5)
            line[on & (np.abs(np.abs(at - self.pos) - self.width / 2) < 0.007)] = (30, 22, 26)
            away = (self.fish if self.skin["decorated"] == "fish" else self.pos)
            tooth = np.abs(((at - away) * 55) % 1 - 0.5) * 2                       # pointed teeth from above and below
            jaw = (np.abs(at - away) < 0.085) & (np.abs(at - away) > 0.014)
            line[jaw & ((tooth > 0.25 + 1.6 * v) | (tooth > 0.25 + 1.6 * (1 - v)))] = teeth
            line[np.abs(at - self.fish) < 0.008 - 0.004 * v] = fish * (0.85 + 0.3 * light)
            line[(at >= 0) & (np.minimum(at, 1 - at) < 0.045)] = flower * (0.7 + 0.3 * math.sin(v * 9))
            line[at > 1] = img[y - oy][at > 1]
            img[y - oy] = np.clip(line, 0, 255)

    def _draw_dial(self, img, cx, y, long):
        """The Lullaby metronome as on a real picture: a half circle around a point just under the middle of the bar."""
        ox, oy = self.origin
        cy, R = y + 0.024 * long, 0.203 * long
        a, b, c, d = int(cx - R * 1.4 - ox), int(cy - R * 1.4 - oy), int(cx + R * 1.4 - ox), int(cy - oy)
        a, b, c, d = max(0, a), max(0, b), min(img.shape[1], c), min(img.shape[0], d)
        if a >= c or b >= d:
            return
        yy, xx = np.mgrid[b:d, a:c]
        dx, dy = xx + ox + 0.5 - cx, cy - (yy + oy + 0.5)
        r, th = np.hypot(dx, dy) / R, np.degrees(np.arctan2(dx, dy))
        part = img[b:d, a:c]
        glow = (r > 1) & (r < 1.38)
        part[glow] = (part[glow] * 0.5 + np.stack((150 + 60 * np.sin(th[glow] / 9), 150 + 50 * np.cos(th[glow] / 14), np.full(glow.sum(), 235)), axis=1) * 0.5).astype(np.uint8)
        moon = r < 0.76
        part[moon] = (205 + 26 * np.sin(dx[moon] / 19) * np.cos(dy[moon] / 23))[:, None].astype(np.uint8)
        part[(r >= 0.76) & (r <= 1)] = (8, 8, 10)
        now = self.angle()
        for zone in self.lit:                                    # a lit part turns white while the hand is over it
            low, high = zone
            part[(r >= 0.76) & (r <= 1.0) & (th > low) & (th < high)] = (250, 246, 240) if self.over() == zone else (214, 202, 192)
        dy = dy - 0.0124 * long                                  # the hand turns around a point a little higher than the ring's centre
        # The hand: a white cone with black lines from near the middle to outside the ring, and a small diamond on its tip.
        t = math.radians(now)
        along, side = (dx * math.sin(t) + dy * math.cos(t)) / R, (dx * math.cos(t) - dy * math.sin(t)) / R
        wide = 0.20 - 0.115 * along
        hand = (along > 0.25) & (along < 1.13) & (np.abs(side) < wide)
        line = (np.abs(np.abs(side) - wide * 0.72) < 0.02) | ((np.sin(along * 21) > 0.55) & (np.abs(side) < wide * 0.6))
        part[hand] = np.where(line[hand][:, None], (22, 20, 24), (244, 243, 240)).astype(np.uint8)
        tip = np.abs(along - 1.24) + np.abs(side) < 0.09
        part[tip] = np.where((np.abs(along - 1.24) + np.abs(side) < 0.05)[tip][:, None], (22, 20, 24), (250, 250, 250)).astype(np.uint8)

    def over(self):
        """The lit part the hand counts as being over. The ones at the sides count a little before the hand gets there."""
        a = self.angle()
        return next((z for z in self.lit if (z[0] if abs(z[0]) != 54 else 48) <= a <= (z[1] if abs(z[1]) != 54 else -48)), None)

    def angle(self):
        """The hand moves at a steady speed and turns around at 80 degrees on both sides."""
        u = self.t / self.swing % 1
        return 80 * (4 * abs(u - 0.5) - 1)

    # --- behaviour ---------------------------------------------------------------------
    def _advance(self):
        now = self.clock.now()
        if now - self.t > 10:          # e.g. paused for a while
            self.t = now - 10
        while self.t < now:
            step = min(1 / 240, now - self.t)
            self.t += step
            if step < 1e-9:
                break
            while self.queue and self.queue[0][0] <= self.t:
                self._button(self.queue.pop(0)[1])
            if self.state == "wait" and self.t >= self.ready and self.bites:
                self._prompt()
            elif self.state == "reel":
                self._physics(step)

    def _button(self, down):
        if down == "right":
            return self._judge() if self.state == "reel" else None
        if self.clicks and self.state == "reel" and down != self.down and self.unlocked:
            on = abs(self.fish - self.pos) <= self.width / 2
            self.hits += on
            self.progress += 0.002 if on else 0
        if down and not self.down:
            self.pressed_at, self.cancelled = self.t, False
            if self.metronome and self.state == "reel" and self.t - self.hooked > 1.2:
                over = self.over()
                if over is not None:
                    # Clicking again within the same pass is allowed, but only the first one pays.
                    if self.last_section is None or self.last_section[0] != over or self.t - self.last_section[1] > self.swing * 0.3:
                        self.hits += 1
                        self.progress += 0.01
                        self.width = min(0.9, self.width + 0.005)
                    self.last_section = (over, self.t)
                else:
                    self.off_beat += 1
                    self.progress -= 0.05
            if self.state == "shake" and math.hypot((self.cursor[0] - self.prompt[0]) * 16, (self.cursor[1] - self.prompt[1]) * 9) < 0.55:
                self._shaken()
            elif self.state in ("wait", "shake"):                # anywhere else: the line comes back in
                self.state, self.cancelled, self.recasts = "idle", True, self.recasts + 1
        elif self.down and not down and self.state == "idle" and not self.cancelled and self.t - self.pressed_at > 0.09 and self.t >= self.free_at:
            self.casts.append(self.cast_level())
            self.cast_shown = (self.casts[-1], self.t + 0.27)
            self.state, self.ready, self.shakes = "wait", self.t + 0.5, 3
        self.down = down

    def cast_level(self):
        """Goes up and down for as long as the mouse is held, one step per picture of the game."""
        p = (int(self.t * 60) / 60 - self.pressed_at) * self.cast_speed % 2
        p = max(0.0, p)
        p = 2 - p if p > 1 else p
        return 0.5 - 0.5 * math.cos(math.pi * p) if self.cast_curve else p

    def _draw_cast(self, img):
        """Measured on video. After letting go it stops, jumps up in size, turns pink and shrinks away."""
        holding = self.down and self.state == "idle" and not self.cancelled and self.t >= self.free_at
        if not holding and not (self.cast_shown and self.t < self.cast_shown[1]):
            return
        full, size, white, dark = self.cast_level() if holding else self.cast_shown[0], 1.0, (246, 246, 244), 0.45
        if not holding:
            since = self.t - self.cast_shown[1] + 0.27
            size = 1.42 * max(0.0, 1 - (since / 0.27) ** 4)
            white, dark = (255, 214, 209), 0.6
        w, h = self.cast_at[2] * size, self.cast_at[3] * size
        if w < 1.5:
            return
        x, y = self.cast_at[0] * self.W + self.cast_at[2] / 2 - w / 2, self.cast_at[1] * self.H + self.cast_at[3] / 2 - h / 2
        ox, oy = self.origin
        a, b, c, d = (max(0, int(round(v))) for v in (x - ox, x + w - ox, y - oy, y + h - oy))
        img[c:d, a:b] = (img[c:d, a:b] * dark).astype(np.uint8)
        self._rect(img, x, y + h * (1 - full), x + w, y + h, white)
        green = max(0, int(round(y + h * 0.032 - oy)))
        img[c:green, a:b] = (img[c:green, a:b] * 0.3 + np.array((62, 178, 70)) * 0.7).astype(np.uint8)

    def _prompt(self):
        self.state = "shake"
        self.prompt = (self.rng.uniform(0.28, 0.72), self.rng.uniform(0.22, 0.66))

    def _shaken(self):
        self.shakes -= 1
        if self.shakes > 0:
            self._prompt()
            return
        self.state = "reel"
        self.pos, self.vel, self.width = 0.5, 0.0, self.full_width
        self.unlocked, self.ray_at, self.last_section = False, 0.0, None
        self.items, self.next_item, self.boost_at, self.held_since = [], self.t + 2.2, -9.0, None
        self.hooked, self.marks, self.next_volley = self.t, [], self.t + 0.3
        self.fish, self.goal, self.swim, self.next_goal = 0.5, 0.5, 0.25, self.t + 0.6
        self.progress, self.notes, self.next_note, self.gap, self.run = 0.3 if self.lanes else 0.06, [], self.t + 0.8, 2.0, 0
        self.spot, self.next_spot, self.stunned = None, self.t + 0.5, 0.0
        self.knife, self.next_knife, self.stunned_fish = None, self.t + (self.rng.uniform(2.4, 5) if self.judge else 0), 0.0

    def _swim(self):
        """As measured: it shoots off and slows down. A new movement every 2 to 5.1 x Resilience seconds, lasting 1.3 to 3.5 x."""
        a, b, at, long = self.tween
        self.fish = a + (b - a) * (1 - (1 - min(1.0, (self.t - at) / long)) ** 3)
        if self.t - self.moved < self.rng.uniform(2, 5.1) * self.calm:
            return
        step = self.rng.choice((-1, 1)) * self.rng.uniform(0.25, 1) * (0.17 + 0.4 / (1 + self.calm * 1.6))
        to = self.fish + step if 0.03 < self.fish + step < 0.97 else self.fish - step
        self.tween, self.moved = [self.fish, max(0.03, min(0.97, to)), self.t, self.rng.uniform(1.3, 3.5) * self.calm], self.t

    def _could(self, x, seconds):
        """Can the bar still get to x, if it goes there at full speed from a moment after x shows up?"""
        t, ends = max(0.0, seconds - self.delay - 0.08), []
        for a in (self.push, -self.fall):
            pos, vel = self.pos, self.vel
            for _ in range(int(t / 0.02)):
                vel = max(-1.6, min(1.6, vel + a * 0.02))
                pos += vel * 0.02
                if not self.width / 2 <= pos <= 1 - self.width / 2:
                    pos, vel = min(max(pos, self.width / 2), 1 - self.width / 2), 0.0
            ends.append(pos)
        return ends[1] - self.width / 2 <= x <= ends[0] + self.width / 2

    def _tally(self, could, hit):
        self.possible += could
        self.got += could and hit

    def _song(self, dt):
        if self.t >= self.next_item:
            for lane in self.rng.sample(range(4), 1 if self.rng.random() < 0.85 else 2):
                self.items.append((lane, self.t + 1.15))
            self.next_item = self.t + self.rng.choice((0.2, 0.3, 0.4))
        for n in [n for n in self.items if self.t - n[1] > 0.1]:
            self.items.remove(n)
            self.misses += 1
            self.progress -= 0.012
        if self.progress >= 1 or self.progress <= 0:
            self.caught += self.progress >= 1
            self.lost += self.progress <= 0
            self.landed_at = self.t
            self.items, self.state, self.free_at = [], "idle", self.t + self.lockout

    def _physics(self, dt):
        if self.lanes:
            return self._song(dt)
        if self.t - self.hooked < 1.2 or not self.unlocked:      # the bar and the fish are locked at first
            if self.measured:
                since = min(1.65, self.t - self.hooked)
                self.progress = 0.185 * (1 - math.exp(-1.7 * since)) / (1 - math.exp(-1.7 * 1.65))
                self.unlocked = since >= 1.65
                self.tween = [0.5, 0.5, self.t, 1.0]             # from, to, start, how long
                self.moved = self.t - 2 * self.calm + 0.15
                return
            self.progress += 0.12 * dt
            self.unlocked = self.t - self.hooked >= 1.2 and self.progress >= 0.2
            self.next_goal = max(self.next_goal, self.t + 0.1)
            self.next_volley = max(self.next_volley, self.t + 0.3)
            self.next_note = max(self.next_note, self.t + 0.5)
            self.next_spot = max(self.next_spot, self.t + 0.5)
            return
        self.vel += (self.push if self.down else -self.fall) * dt
        self.vel = max(-1.6, min(1.6, self.vel))
        if self.parry:
            if self.spot and self.t > self.spot[1]:
                self.misses += 1
                self.spot, self.stunned = None, self.t + 2
                self.progress *= 0.88
            if not self.spot and self.t >= self.next_spot:
                self.spot, self.next_spot = (self.rng.uniform(0.08, 0.92), self.t + 1.4, False), self.t + self.rng.uniform(8, 15)
            if self.t < self.stunned:
                self.vel = 0.0
        self.pos += self.vel * dt
        half = self.width / 2
        if self.pos < half or self.pos > 1 - half:
            self.pos = min(max(self.pos, half), 1 - half)
            self.vel *= -0.35
        resonance = self.aria and self.run >= 7
        if self.t >= self.next_goal:
            self.goal, self.swim = self.rng.uniform(0.06, 0.94), self.rng.uniform(0.15, 0.5)
            self.next_goal = self.t + self.rng.uniform(0.5, 1.6)
        goal = self.pos if resonance else self.goal
        if self.metronome and self.over() != self.was_over:
            self.was_over = self.over()
            self.chances += self.was_over is not None
        if self.metronome:                 # a Moonlight Ray throws the fish to the middle of the bar now and then
            if self.t >= self.ray_at:
                if self.ray_at:
                    self.fish, self.stunned_fish = self.pos, self.t + 0.5
                    self.progress += 0.05
                self.ray_at = self.t + self.swing * self.rng.uniform(2, 4)
            if self.t < self.stunned_fish:
                goal = self.fish
        if self.judge:
            if self.knife and (self.t - self.knife[2] > 0.4 if self.knife[2] else self.knife_at() * self.knife[0] < 0.5 * self.knife[0] - 0.125):
                self.edge += not self.knife[2]                   # it ran out without a press
                self.knife, self.next_knife = None, self.t + self.rng.uniform(4.4, 7.4)
            if not self.knife and self.t >= self.next_knife:
                self.knife, self.next_knife = [self.rng.choice((-1, 1)), self.t, 0.0], 1e9
            if self.t < self.stunned_fish:
                goal = self.fish
                self.tween = [self.fish, self.fish, self.t, 1.0]
        speed = 1.5 if resonance else self.swim
        if self.measured and goal is self.goal and self.t >= self.stunned_fish:
            self._swim()
        else:
            self.fish += max(-speed * dt, min(speed * dt, goal - self.fish))
            if self.measured:
                self.tween = [self.fish, self.fish, self.t, 1.0]
        on = abs(self.fish - self.pos) <= half
        self.history.append(on)
        away = -0.127 if self.aria else -0.072 if self.parry or self.harpoons or self.metronome else -0.12      # Pinion's Aria: measured on video
        self.progress += (away if not on else 0.072 if self.aria or self.parry or self.harpoons or self.metronome else 0.12) * dt
        if self.items_on:
            if self.t >= self.next_item:
                self.items.append([self.rng.uniform(0.06, 0.94), 0.0, self.drift * self.rng.choice((-1, 1)) if self.drift else 0.0, ITEMS[self.rng.randrange(self.item_colours)], None])
                n = self.items[-1]
                n[4] = self._could(n[0], (0.838 - FROM) / self.item_speed) or bool(self.drift)
                self.next_item = self.t + self.rng.uniform(*self.item_gap)
            for n in self.items:
                n[1] += self.item_speed / (0.838 - FROM) * dt
                n[0] += n[2] * dt
                if not 0.05 < n[0] < 0.95 or (self.drift and self.rng.random() < 0.5 * dt):
                    n[0], n[2] = min(0.95, max(0.05, n[0])), -n[2]        # turns around, at the ends and now and then in between
            for n in [n for n in self.items if n[1] >= 1]:
                self.items.remove(n)
                touched = abs(n[0] - self.pos) <= half
                self._tally(n[4], touched != self.rocks)
                self.hits += touched != self.rocks
                self.misses += touched == self.rocks
                self.progress += (-0.08 if self.rocks else 0.03) if touched else 0
        if self.ability and self.t - self.boost_at < 6 and on:
            self.progress += 0.02 * dt
        if self.hold_need:
            if self.down and self.held_since is None:
                self.held_since = self.t
            elif not self.down and self.held_since is not None:
                if self.t - self.held_since >= self.hold_need:
                    self.hits += on
                    self.progress += 0.05 if on else 0.01
                self.held_since = None
        if self.harpoons:
            if self.t >= self.next_volley:
                self.next_volley = self.t + 5
                self.marks += [(self.rng.uniform(0.02, 0.98), self.t + 0.9 + self.rng.uniform(0, 1.5)) for _ in range(self.rng.randint(15, 35))]
            for m in [m for m in self.marks if self.t >= m[1]]:
                self.marks.remove(m)
                if on and abs(m[0] - self.pos) <= half:
                    self.hits += 1; self.progress += 0.01
                else:
                    self.misses += 1
        if self.aria:
            if self.t >= self.next_note:
                x = self.rng.uniform(0.08, 0.92)
                self.notes.append([x, 0.0, self._could(x, (0.838 - FROM) / self.note_speed)])
                self.gap = self.note_gap or max(1.0, self.gap - 0.12)
                self.next_note = self.t + self.gap
            for n in self.notes:
                n[1] += self.note_speed / (0.838 - FROM) * dt
            for n in [n for n in self.notes if n[1] >= 1]:
                self.notes.remove(n)
                self._tally(n[2], abs(n[0] - self.pos) <= half)
                if abs(n[0] - self.pos) <= half:
                    self.hits += 1; self.run += 1; self.progress += 0.03
                else:
                    self.misses += 1; self.run = 0; self.progress -= self.note_miss; self.missed_at = self.t
        if self.progress >= 1 or self.progress <= 0:
            self.caught += self.progress >= 1
            self.lost += self.progress <= 0
            self.landed_at = self.t
            self.state, self.free_at = "idle", self.t + self.lockout   # catch message
