"""Measure a hat's base from texture alpha and turn that into style-fit numbers.

The base is the longest smooth run of the bottom contour (the brim or hem that
touches the head). y grows downward, matching the 128 art. Party is the
reference: other styles are scaled, turned, and nudged so their base center
and base angle land on the party's.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

ALPHA = 40
# The party brim rises about 26px from its low corner to its high tip.
# A feather or a loose string sits well above that.
BASE_RISE = 32
PIVOT_X_FRACTION = 2.0 / 3.0


@dataclass
class Base:
    x0: int
    x1: int
    cx: float
    cy: float
    angle: float
    length: float
    pivot_x: int
    pivot_y: int
    contour: np.ndarray


def bottom_contour(art: np.ndarray, alpha_cut: float = ALPHA) -> np.ndarray:
    alpha = art[:, :, 3]
    contour = np.full(art.shape[1], -1, dtype=np.int16)
    for x in range(art.shape[1]):
        ys = np.nonzero(alpha[:, x] > alpha_cut)[0]
        if len(ys):
            contour[x] = int(ys.max())
    return contour


def measure_base(art: np.ndarray, rise: int = BASE_RISE) -> Base:
    """Base line of one 128 (or any) art canvas. y grows downward.

    The base is the widest run of the bottom contour that stays within
    `rise` pixels of the lowest opaque pixel. That is the brim or hem, not
    a feather, pom, or string sitting higher up.
    """
    contour = bottom_contour(art)
    valid = contour >= 0
    if not valid.any():
        raise SystemExit("no opaque base")
    lowest = int(contour[valid].max())
    band = valid & (contour >= lowest - rise)
    best = None
    start = None
    for x, on in enumerate(band.tolist()):
        if not on:
            start = None
            continue
        if start is None:
            start = x
        if best is None or x - start > best[1] - best[0]:
            best = (start, x)
    if best is None:
        raise SystemExit("no opaque base")
    x0, x1 = best
    xs = np.arange(x0, x1 + 1, dtype=np.float64)
    ys = contour[x0 : x1 + 1].astype(np.float64)
    slope, intercept = np.polyfit(xs, ys, 1)
    angle = math.degrees(math.atan2(float(slope), 1.0))
    cx = (x0 + x1) / 2.0
    cx_i = int(round(cx))
    cx_i = min(max(cx_i, x0), x1)
    cy = float(contour[cx_i])
    y_start = float(slope * x0 + intercept)
    y_end = float(slope * x1 + intercept)
    length = float(math.hypot(x1 - x0, y_end - y_start))
    pivot_x = int(round(x0 + (x1 - x0) * PIVOT_X_FRACTION))
    pivot_x = min(max(pivot_x, x0), x1)
    pivot_y = int(contour[pivot_x])
    return Base(x0, x1, cx, cy, angle, length, pivot_x, pivot_y, contour)


def shift_art(art: np.ndarray, dx: int, dy: int) -> np.ndarray:
    """Move pixels by dx right and dy down. Opaque pixels must stay on the canvas."""
    out = np.zeros_like(art)
    height, width = art.shape[:2]
    src_x0 = max(0, -dx)
    src_x1 = min(width, width - dx)
    src_y0 = max(0, -dy)
    src_y1 = min(height, height - dy)
    if src_x1 <= src_x0 or src_y1 <= src_y0:
        raise SystemExit("style shift pushed the hat off the canvas")
    moved = art[src_y0:src_y1, src_x0:src_x1]
    lost = art.copy()
    lost[src_y0:src_y1, src_x0:src_x1] = 0
    if int((lost[:, :, 3] > 8).sum()):
        raise SystemExit(f"style shift {(dx, dy)} clipped opaque pixels")
    out[src_y0 + dy : src_y1 + dy, src_x0 + dx : src_x1 + dx] = moved
    return out
