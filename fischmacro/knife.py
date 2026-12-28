"""Black Fairy's Soul Judgement: a knife hangs over the reel and a line slides along it, from either end to the middle.

Measured on video: the knife hangs in the middle of the window and pops up every 5 to 8 seconds. The line needs about
0.65 seconds to the hole in the middle, at a steady speed, and pays most when the button is pressed as it is over it.
The line is black with a green cap that sticks out above the knife. Nothing else on the knife looks like that.
"""
from __future__ import annotations

import numpy as np

from .vision import runs

SPEED = 0.176                              # window widths per second
HOLE = 0.0135                              # half the width of the hole, in window widths
AT = 0.5                                   # where the hole is


def knife_area(aspect):
    """The part of the window to watch. The display grows with the window's width; its middle sits at the same height."""
    tall = 0.047 * aspect
    return [0.335, 0.572 - tall, 0.665, 0.572 + tall * 0.75]


def find_line(img, area):
    """Where the line is, as a fraction of the window's width, or None."""
    h, n = img.shape[:2]
    whole = n / (area[2] - area[0])                    # the window's width in pixels
    low, high = img.min(axis=2), img.max(axis=2)
    dark = high < 26
    enough = dark.sum(axis=0) >= whole * 0.013
    best = None
    for a, b in runs(enough, 1):
        if not whole * 0.0016 <= b - a <= whole * 0.0085:
            continue
        core = dark[:, a:b].mean(axis=1) > 0.6
        piece = max(runs(core, max(2, int(whole * 0.003))), key=lambda r: r[1] - r[0], default=None)
        if not piece or piece[1] - piece[0] < whole * 0.013:
            continue
        top = img[max(0, int(piece[0] - whole * 0.020)):piece[0], a:b].astype(np.int16).mean(axis=1)
        if len(top) < whole * 0.006:
            continue
        green = (top[:, 1] - top[:, 2] > 11) & (top[:, 1] >= top[:, 0] - 1) & (top[:, 1] > 60)
        # Right beside it there is no green cap; a plant or grass would go on.
        side = max(2, int(whole * 0.004))
        rows = slice(max(0, int(piece[0] - whole * 0.020)), piece[0])
        around = np.concatenate((img[rows, max(0, a - 2 * side):max(1, a - side)], img[rows, b + side:b + 2 * side]), axis=1).astype(np.int16)
        spread = ((around[..., 1] - around[..., 2] > 11) & (around[..., 1] > around[..., 0])).mean() if around.size else 1
        score = green.sum() / (whole * 0.010) - spread
        if green.sum() >= whole * 0.004 and (best is None or score > best[0]):
            best = (score, (a + b) / 2)
    return None if best is None or best[0] < 0.25 else float(area[0] + best[1] / whole)


class Line:
    """Follows the line and says when it will be over the hole."""

    def __init__(self):
        self.seen = []                     # (time, place)
        self.done_until = -9.0
        self.pressed = None

    def add(self, x, now):
        if self.seen and now - self.seen[-1][0] > 0.35:
            self.seen = []
        if x is None:
            return
        if self.seen:
            t, before = self.seen[-1]
            step = abs(x - before)
            if step > 0.02 + 0.45 * (now - t):         # a jump: it is another knife, or it wasn't the line
                self.seen = []
        self.seen = [*self.seen[-20:], (now, x)]

    def arrives(self):
        """When it gets there, or None while that isn't certain."""
        if len(self.seen) < 3 or self.seen[-1][0] - self.seen[0][0] < 0.05:
            return None
        t, x = np.array(self.seen).T
        side = np.sign(AT - x[-1])
        t, x = t[-8:], x[-8:]                          # while the knife pops up everything on it moves
        speed, _ = np.polyfit(t - t[-1], x, 1)
        if not 0.45 * SPEED < speed * side < 1.9 * SPEED:
            return None
        known = 0.5 * speed * side + 0.5 * SPEED if len(t) < 6 else speed * side
        middle = float(np.median(x + (t[-1] - t) * speed))
        return float(t[-1] + (AT - middle) * side / known)
