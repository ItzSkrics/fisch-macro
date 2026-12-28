"""Pinion's Aria note logic: follow each falling note, and decide where the bar should be."""
from __future__ import annotations
from dataclasses import dataclass
from math import sqrt

LINGER = 0.06      # stay under a note this long after its front edge reaches the bar


@dataclass
class Note:
    x: float
    y: float
    seen: float
    vy: float = 0.0
    first_y: float = 0.0
    first_t: float = 0.0


class NoteTracker:
    """y is the note's front (lowest) edge: 0 at the top of the notes area, 1 at the bar."""

    def __init__(self, default_speed=0.8):
        self.notes: list[Note] = []
        self.speed = default_speed
        self.measured = False

    def update(self, blobs, now):
        """Match blobs to known notes. Returns the notes that reached the bar."""
        free = list(blobs)
        for n in sorted(self.notes, key=lambda n: -n.y):
            expect = n.y + (n.vy or self.speed) * (now - n.seen)
            near = [b for b in free if abs(b.x - n.x) < 0.05 and -0.06 < b.y - n.y < 0.5]
            if not near:
                continue
            b = min(near, key=lambda b: abs(b.y - expect))
            free.remove(b)
            n.x += (b.x - n.x) * 0.5
            n.y, n.seen = b.y, now
            if now - n.first_t > 0.08 and b.y > n.first_y:
                n.vy = (b.y - n.first_y) / (now - n.first_t)
                self.speed += (n.vy - self.speed) * (0.2 if self.measured else 1)
                self.measured = True
        for b in free:
            self.notes.append(Note(b.x, b.y, now, 0.0, b.y, now))

        landed, keep = [], []
        for n in self.notes:
            if self.eta(n, now) <= -LINGER:
                landed.append(n)
            elif now - n.seen < 0.35 or (n.y > 0.75 and n.vy):
                keep.append(n)            # near the bar a note may fade out before it lands
        self.notes = keep
        # A stationary match is scenery, and one frame isn't evidence of a note.
        return [n for n in landed if n.vy > 0.05]

    def eta(self, n, now):
        return (1 - n.y) / max(n.vy or self.speed, 0.05) - (now - n.seen)

    def upcoming(self, now):
        moving = [n for n in self.notes if n.vy > 0.05 or now - n.first_t < 0.3]
        return sorted(moving, key=lambda n: self.eta(n, now))


def plan(fish, bar_pos, width, notes, *, margin, cross_time, lead, priority, resonance, far=9):
    """Return (target, note_we_are_going_for).

    notes: [(x, eta)] soonest first. margin: fraction of the bar kept as safety at each edge.
    cross_time: seconds the bar needs to cross the whole track.
    """
    reach = width / 2 * (1 - margin)
    if resonance:                          # the fish follows the bar, so only notes matter
        if notes:
            return notes[0][0], 0
        return 0.5, None                   # the middle is closest to wherever the next note falls
    for i, (x, eta) in enumerate(notes):
        # Closest spot to the fish that still catches this note.
        spot = min(max(fish, x - reach), x + reach)
        keeps_fish = abs(spot - fish) <= reach
        if not keeps_fish and (priority == "fish" or abs(spot - fish) - reach > far):
            continue
        travel = sqrt(abs(spot - bar_pos)) * cross_time     # the bar speeds up, then brakes
        if eta <= travel + lead:
            return spot, i
        break
    return fish, None
