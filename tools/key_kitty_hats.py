#!/usr/bin/env python3
"""Key the kitty beanie render into the kitty-style textures.

art/kitty_wide.jpg is three beanies on a green screen, left to right: purple,
teal, and gold ears. Gold is the leader hat. The thin dark band under the hem
is part of the drawing, so this does not cut it away.

All three keep one scale and one hem, then sit in the 128 art square. The 512
game texture puts the hem center at the canvas center, matching the kitty row
in PartyHats.lua.

Run from the repo root:

  python3 tools/key_kitty_hats.py
"""

from __future__ import annotations

import math
import os
from collections import deque

import numpy as np
from PIL import Image

from key_xmas_hats import OUT, bleed_color, dilate, erode, fill_holes, largest_component, save_tga, smoothstep
from style_fit import measure_base, shift_art

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, "media")
ART = os.path.join(ROOT, "art")

# Soft ramp around the sampled green. JPEG greens sit well away from the fleece.
KEY_LO = 18.0
KEY_HI = 72.0

# Fit inside the 128 square with a little room to line the hems up.
FIT = 116
BOTTOM = 124
PAD = 512
NAMES = ("kitty_purple", "kitty_teal", "kitty_gold")


def sample_screen(rgb: np.ndarray) -> np.ndarray:
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]], axis=0)
    return np.median(border, axis=0).astype(np.float32)


def green_distance(rgb: np.ndarray, screen: np.ndarray) -> np.ndarray:
    return np.sqrt(((rgb.astype(np.float32) - screen) ** 2).sum(axis=2))


def despill_green(rgb: np.ndarray) -> np.ndarray:
    """Cap green at the stronger of red and blue.

    A green-screen rim on dark fleece is extra G. Teal and gold ears already
    have a high red or blue channel, so this leaves those colors in place.
    """
    color = rgb.astype(np.float32).copy()
    limit = np.maximum(color[:, :, 0], color[:, :, 2])
    color[:, :, 1] = np.minimum(color[:, :, 1], limit)
    return color


def components(mask: np.ndarray, min_area: int = 1) -> list[np.ndarray]:
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    found: list[np.ndarray] = []
    ys, xs = np.nonzero(mask)
    for y, x in zip(ys.tolist(), xs.tolist()):
        if seen[y, x]:
            continue
        stack = [(y, x)]
        seen[y, x] = True
        cells: list[tuple[int, int]] = []
        while stack:
            cy, cx = stack.pop()
            cells.append((cy, cx))
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                ny, nx = cy + dy, cx + dx
                if ny < 0 or nx < 0 or ny >= height or nx >= width:
                    continue
                if mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    stack.append((ny, nx))
        if len(cells) < min_area:
            continue
        blob = np.zeros_like(mask)
        for cy, cx in cells:
            blob[cy, cx] = True
        found.append(blob)
    return found


def extract_rgba(rgb: np.ndarray, screen: np.ndarray) -> np.ndarray:
    dist = green_distance(rgb, screen)
    alpha = smoothstep(KEY_LO, KEY_HI, dist)
    # Solid seeds sit well clear of the green. Grow them to catch the ears.
    seeds = components(dist >= 90.0, min_area=400)
    if not seeds:
        raise SystemExit("kitty segmentation failed")
    seeds.sort(key=lambda blob: int(blob.sum()), reverse=True)
    body = seeds[0]
    reach = dilate(body, 18)
    for blob in seeds[1:]:
        area = int(blob.sum())
        if int((blob & reach).sum()) > area * 0.25:
            body |= blob
    solid = fill_holes(body)
    keep = dilate(solid, 6)
    alpha = np.where(keep, np.maximum(alpha, solid.astype(np.float32)), 0.0)
    alpha = np.maximum(alpha, solid.astype(np.float32))

    # Despill every kept pixel. The fleece edge is green even where alpha is high.
    color = despill_green(rgb.astype(np.float32))
    clean = erode(solid, 3) & (dist > 110.0)
    if int(clean.sum()) > 500:
        borrowed = bleed_color(color, clean, steps=16)
        rim = (alpha > 0) & ~erode(solid, 2)
        color[rim] = borrowed[rim]

    out = np.zeros(rgb.shape[:2] + (4,), dtype=np.float32)
    out[:, :, :3] = color
    out[:, :, 3] = alpha * 255.0
    out[:, :, :3][out[:, :, 3] < 4] = 0
    out[:, :, 3][out[:, :, 3] < 4] = 0
    return out


def tight_crop(rgba: np.ndarray, pad: int = 2) -> np.ndarray:
    ys, xs = np.nonzero(rgba[:, :, 3] > 8)
    if len(xs) == 0:
        raise SystemExit("empty kitty cutout")
    top = max(int(ys.min()) - pad, 0)
    left = max(int(xs.min()) - pad, 0)
    bottom = min(int(ys.max()) + pad + 1, rgba.shape[0])
    right = min(int(xs.max()) + pad + 1, rgba.shape[1])
    return rgba[top:bottom, left:right]


def thirds(rgb: np.ndarray) -> list[np.ndarray]:
    """Purple, teal, then gold, left to right."""
    width = rgb.shape[1]
    cut = width // 3
    return [rgb[:, :cut], rgb[:, cut : cut * 2], rgb[:, cut * 2 :]]


def fit_square(crops: list[np.ndarray]) -> list[np.ndarray]:
    """One scale, aspect ratio kept, each hem's lowest pixel on the same row."""
    scale = FIT / max(max(crop.shape[0], crop.shape[1]) for crop in crops)
    fitted = []
    for crop in crops:
        height = max(1, int(round(crop.shape[0] * scale)))
        width = max(1, int(round(crop.shape[1] * scale)))
        image = Image.fromarray(np.clip(crop, 0, 255).astype(np.uint8), mode="RGBA")
        image = image.resize((width, height), Image.Resampling.LANCZOS)
        canvas = np.zeros((OUT, OUT, 4), dtype=np.float32)
        arr = np.asarray(image).astype(np.float32)
        opaque = np.nonzero(arr[:, :, 3] > 8)
        if len(opaque[0]) == 0:
            raise SystemExit("kitty hat vanished while fitting")
        content_bottom = int(opaque[0].max())
        content_left = int(opaque[1].min())
        content_right = int(opaque[1].max())
        top = BOTTOM - content_bottom
        left = (OUT - (content_right - content_left + 1)) // 2 - content_left
        if top < 0 or left < 0 or top + height > OUT or left + width > OUT:
            raise SystemExit(f"kitty content {width}x{height} does not fit in {OUT}")
        canvas[top : top + height, left : left + width] = arr
        fitted.append(canvas)
    return fitted


def despill_art(canvas: np.ndarray) -> np.ndarray:
    """Lanczos blending puts a little green back on the fleece edge."""
    out = canvas.copy()
    out[:, :, :3] = despill_green(out[:, :, :3])
    return out


def pad_pivot(canvas: np.ndarray, pivot: tuple[int, int]) -> Image.Image:
    paste_x = PAD // 2 - pivot[0]
    paste_y = PAD // 2 - pivot[1]
    plate = np.zeros((PAD, PAD, 4), dtype=np.float32)
    plate[paste_y : paste_y + OUT, paste_x : paste_x + OUT] = canvas
    image = Image.fromarray(np.clip(plate, 0, 255).astype(np.uint8), mode="RGBA")
    check = np.asarray(image)
    src = np.clip(np.round(canvas[pivot[1], pivot[0]]), 0, 255).astype(np.int16)
    got = check[PAD // 2, PAD // 2].astype(np.int16)
    if np.max(np.abs(src - got)) > 1:
        raise SystemExit(f"pivot pixel mismatch {src} vs {got}")
    return image


def hole_count(alpha: np.ndarray) -> int:
    solid = alpha > 128
    height, width = solid.shape
    outside = np.zeros_like(solid)
    queue: deque[tuple[int, int]] = deque()
    for x in range(width):
        for y in (0, height - 1):
            if not solid[y, x]:
                outside[y, x] = True
                queue.append((y, x))
    for y in range(height):
        for x in (0, width - 1):
            if not solid[y, x] and not outside[y, x]:
                outside[y, x] = True
                queue.append((y, x))
    while queue:
        y, x = queue.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < height and 0 <= nx < width and not solid[ny, nx] and not outside[ny, nx]:
                outside[ny, nx] = True
                queue.append((ny, nx))
    return int((~solid & ~outside).sum())


def main() -> None:
    os.makedirs(MEDIA, exist_ok=True)
    rgb = np.asarray(Image.open(os.path.join(ART, "kitty_wide.jpg")).convert("RGB"))
    screen = sample_screen(rgb)
    crops = [tight_crop(extract_rgba(band, screen)) for band in thirds(rgb)]
    fitted = [despill_art(canvas) for canvas in fit_square(crops)]
    bases = [measure_base(canvas) for canvas in fitted]
    # Pivot is the hem center: the middle of the brim, on its lowest pixel.
    pivot_x = int(round(float(np.median([base.cx for base in bases]))))
    pivot_y = int(round(float(np.median([base.cy for base in bases]))))
    aligned = []
    for name, canvas, base in zip(NAMES, fitted, bases):
        moved = shift_art(canvas, pivot_x - int(round(base.cx)), pivot_y - int(round(base.cy)))
        aligned.append(moved)
        again = measure_base(moved)
        ys, xs = np.nonzero(moved[:, :, 3] > 40)
        print(
            f"{name}: hem x {again.x0}-{again.x1} center ({again.cx:.1f},{again.cy:.1f}) "
            f"bbox {xs.max() - xs.min() + 1}x{ys.max() - ys.min() + 1}"
        )
    for name, canvas in zip(NAMES, aligned):
        color = canvas[:, :, :3]
        alpha = canvas[:, :, 3]
        if hole_count(alpha):
            raise SystemExit(f"{name} has interior holes")
        fringe = (alpha > 16) & (color[:, :, 1] > np.maximum(color[:, :, 0], color[:, :, 2]) + 8)
        if int(fringe.sum()):
            raise SystemExit(f"{name} still has a green fringe")
        image = pad_pivot(canvas, (pivot_x, pivot_y))
        save_tga(image, os.path.join(MEDIA, name + ".tga"))
    print(f"shared hem pivot ({pivot_x}, {pivot_y})")
    print("wrote", ", ".join(name + ".tga" for name in NAMES))


if __name__ == "__main__":
    main()
