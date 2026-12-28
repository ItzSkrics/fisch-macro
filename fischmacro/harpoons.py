"""Halibut Harpoon logic: find the exclamation marks and cover as many as possible without losing the fish."""
from .vision import find_notes


def find_marks(area, colours, tol):
    """x positions (0..1) of exclamation marks. A mark's line and dot count once; touching marks are split up."""
    xs = []
    for b in find_notes(area, colours, tol, min_width=0.003, max_width=0.7):
        pieces = max(1, round(b.w / 0.02)) if b.w > 0.03 else 1
        for i in range(pieces):
            x = b.x + b.w * ((i + 0.5) / pieces - 0.5)
            if all(abs(x - other) > 0.008 for other in xs):
                xs.append(x)
    return sorted(xs)


class MarkTracker:
    def __init__(self):
        self.marks = []                    # [x, first seen, last seen]

    def update(self, xs, now):
        """Returns the marks that just disappeared, which is when their harpoon landed."""
        free = list(xs)
        for m in self.marks:
            near = min(free, key=lambda x: abs(x - m[0]), default=None)
            if near is not None and abs(near - m[0]) < 0.012:
                free.remove(near)
                m[0], m[2] = near, now
        self.marks += [[x, now, now] for x in free]
        gone = [m for m in self.marks if now - m[2] > 0.08]
        self.marks = [m for m in self.marks if now - m[2] <= 0.08]
        return [m[0] for m in gone if m[2] - m[1] > 0.15]


def best_target(fish, marks, width, margin, now, avoid=False):
    """Bar centre that keeps the fish safely inside and covers the most marks, oldest (soonest) first.
    With avoid, it covers as few as possible instead."""
    half = width / 2
    if half >= 0.5:
        return 0.5
    fit = lambda c: min(max(c, half), 1 - half)
    fish_reach, reach = half * (1 - margin), half * 0.94
    lo, hi = fish - fish_reach, fish + fish_reach
    spots = {fit(fish), fit(lo), fit(hi)} | {fit(min(max(m[0] + d, lo), hi)) for m in marks for d in ((-half * 1.08, half * 1.08) if avoid else (-reach, reach))}
    def score(c):
        covered = sum(1 + min(now - m[1], 1.5) for m in marks if abs(m[0] - c) <= (half * 1.03 if avoid else reach))
        if avoid:
            covered = -covered
        return covered - abs(c - fish) * 0.5       # when it makes no difference, stay near the fish
    return max(spots, key=score)
