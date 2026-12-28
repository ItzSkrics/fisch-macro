"""Finds the round SHAKE button, and nothing else.

One click beside it pulls the line back in, so white letters alone aren't enough: the game also writes names and
catch messages in white. The button is a dark disc with a thin light ring just inside its edge and one short line of
letters across the middle. All of that is checked, whatever its size and whatever is behind it.
"""
import numpy as np

SMALLEST, BIGGEST = 0.034, 0.090           # radius of the ring, as a share of the window's height
_TURNS = np.linspace(0, 2 * np.pi, 64, endpoint=False)
_COS, _SIN = np.cos(_TURNS), np.sin(_TURNS)
_kernels = {}


def _handy(v):
    """The next size that transforms quickly."""
    return min(a * 2 ** int(np.ceil(np.log2(v / a))) for a in (1, 3, 5, 9, 15))


def _circles(shape, scale):
    """Circles of every size to compare the picture with, prepared once per window size."""
    key = (shape, round(scale))
    if key not in _kernels:
        if len(_kernels) > 6:
            _kernels.clear()
        H, W = (_handy(v + scale * 0.05) for v in shape)      # circles that wrap round land outside the picture
        yy, xx = np.minimum(np.arange(H), H - np.arange(H))[:, None], np.minimum(np.arange(W), W - np.arange(W))[None]
        far = np.hypot(yy, xx)
        out = []
        radii = np.arange(scale * SMALLEST / 2 - 3, scale * BIGGEST / 2 + 4.5, 1.5)
        for r in radii:
            ring = (np.abs(far - r) < 1.0).astype(np.float32)
            out.append(np.fft.rfft2(ring / ring.sum()).astype(np.complex64))
        _kernels[key] = (H, W), np.stack(out), radii
    return _kernels[key]


def find_button(image, window_height):
    """image: part of the window. Returns (x, y, radius) as fractions of the image's width, height and height."""
    step = max(1, round(window_height / 720))
    small = image[::step, ::step]
    H, W = small.shape[:2]
    if H < 60 or W < 60:
        return None
    grey = small.min(axis=2).astype(np.int16)          # how white, not how bright: red or blue behind it stays dark
    scale = window_height / step
    # Thin light lines in any direction.
    n = max(2, int(round(scale * 0.0045)))
    core = grey[n:-n, n:-n]
    thin = np.zeros(core.shape, bool)
    for dy, dx in ((0, n), (n, 0), (n, n), (n, -n)):
        one = grey[n + dy:H - n + dy, n + dx:W - n + dx]
        two = grey[n - dy:H - n - dy, n - dx:W - n - dx]
        thin |= core - np.maximum(one, two) > 9
    h, w = thin.shape[0] // 2, thin.shape[1] // 2
    lines = thin[:h * 2, :w * 2].reshape(h, 2, w, 2).any(axis=(1, 3))
    size, circles, radii = _circles((h, w), scale)
    marks = np.fft.rfft2(lines.astype(np.float32), size).astype(np.complex64)
    seen = np.stack([np.fft.irfft2(marks * c, size)[:h, :w] for c in circles]).astype(np.float32)
    # How much of a circle is there, less what is there anyway a little further in and out.
    score = seen[2:-2] - 0.5 * (seen[:-4] + seen[4:])
    best_r = score.argmax(axis=0)
    score = score.max(axis=0)
    best = None
    for _ in range(6):
        y, x = divmod(int(score.argmax()), w)
        if score[y, x] < 0.25:
            break
        found = _ring(grey, y * 2 + n, x * 2 + n, float(radii[2 + best_r[y, x]] * 2), n)
        if found and (best is None or found[0] > best[0]):
            best = found
        near = max(2, int(scale * 0.006))
        score[max(0, y - near):y + near + 1, max(0, x - near):x + near + 1] = 0
    if best is None:
        return None
    _, y, x, r = best
    return x / W, y / H, r / H


def _ring(grey, y, x, about, n):
    """The exact circle, or None when there is no thin ring with dark on both sides and letters across it."""
    H, W = grey.shape
    radii = np.arange(max(6.0, about - 4) - n, about + 5 + n, 1.0)
    best = None
    for reach, move in ((4, 2), (1, 1)):                         # roughly, then exactly
        cy, cx = (v.ravel() for v in np.meshgrid(np.arange(y - reach, y + reach + 1, move), np.arange(x - reach, x + reach + 1, move), indexing="ij"))
        # brightness on every circle: centre x radius x angle
        py = np.rint(cy[:, None, None] + radii[None, :, None] * _SIN).astype(np.int32)
        px = np.rint(cx[:, None, None] + radii[None, :, None] * _COS).astype(np.int32)
        out = (py < 0) | (py >= H) | (px < 0) | (px >= W)
        ring = grey[np.clip(py, 0, H - 1), np.clip(px, 0, W - 1)].astype(np.float32)
        ring[out] = np.nan
        k = 1
        lit = np.fmax(np.fmax(ring[:, n - k:-n - k], ring[:, n:-n]), ring[:, n + k:len(radii) - n + k])
        inner, outer = ring[:, :-2 * n], ring[:, 2 * n:]
        good = (lit - inner > 11) & (lit - outer > 8)
        share = good.mean(axis=2)
        # A ring of even strength; half a ring is the edge of something else.
        halves = np.minimum(np.minimum(good[..., :32].mean(axis=2), good[..., 32:].mean(axis=2)),
                            np.minimum(good[..., 16:48].mean(axis=2), np.concatenate((good[..., :16], good[..., 48:]), axis=2).mean(axis=2)))
        k = int(share.argmax())
        c, ri = divmod(k, share.shape[1])
        y, x, best = int(cy[c]), int(cx[c]), (float(share[c, ri]), float(halves[c, ri]), float(radii[n:-n][ri]))
    share, half, r = best
    if share < 0.72 or half < 0.5:
        return None
    # Between letters and ring it is dark and empty, in the middle there are letters.
    def disc(lo, hi, flat):
        yy, xx = np.mgrid[max(0, int(y - r)):min(H, int(y + r) + 1), max(0, int(x - r)):min(W, int(x + r) + 1)]
        far, up = np.hypot(yy - y, xx - x) / r, np.abs(yy - y) / r
        keep = (far >= lo) & (far <= hi) & ((up < 0.3) if flat else (up > 0.42))
        return grey[yy[keep], xx[keep]]
    empty, line = disc(0, 0.84, False), disc(0, 0.8, True)
    if len(empty) < 20 or len(line) < 20:
        return None
    ground = float(np.median(empty))
    top = float(np.percentile(line, 98))                         # the letters; a name shining through is duller
    if ground > 165 or top < ground + 45 or (empty > ground + 0.7 * (top - ground)).mean() > 0.12:
        return None
    white = (line > ground + 45).mean()
    if not 0.05 <= white <= 0.6:
        return None
    return share, y, x, r
