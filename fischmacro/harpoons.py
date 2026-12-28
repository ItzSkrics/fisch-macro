"""Finds the exclamation marks of the Halibut Harpoon. targets.py follows them and steers."""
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
