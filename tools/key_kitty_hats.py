#!/usr/bin/env python3
"""Key the kitty beanie renders into the kitty-style textures.

The sources are JPEGs on a green screen (not pure #00FF00). Two party-member
beanies share kitty_purple_teal.jpg. The leader is the right hat in
kitty_red_gold.jpg; the red-ear hat on the left of that sheet is unused.

All three keep the same pixel scale and the same hem line, then sit in the
128 art square the other hats use. The 512 game texture puts the hem pivot
(one-third in from the right) at the canvas center, matching PartyHats.lua.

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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, "media")
ART = os.path.join(ROOT, "art")

# Soft ramp around the sampled green. JPEG greens sit well away from the fleece.
KEY_LO = 18.0
KEY_HI = 72.0

# 128-art layout. The hem rests on this row, same idea as the cone ruffle.
HEM_Y = 118
# Content height inside the 128 square. Shorter than the party cone (~119)
# so the beanie reads as a beanie at the shared default scale.
CONTENT_H = 110
PAD = 512
PIVOT_X_FRACTION = 2.0 / 3.0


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


def halves(rgb: np.ndarray) -> list[np.ndarray]:
    """The sheets are two beanies side by side, left then right."""
    width = rgb.shape[1]
    mid = width // 2
    return [rgb[:, :mid], rgb[:, mid:]]


def fit_square(crops: list[np.ndarray]) -> tuple[list[np.ndarray], dict]:
    """One scale, one hem line, aspect ratio kept."""
    heights = [crop.shape[0] for crop in crops]
    scale = CONTENT_H / max(heights)
    fitted = []
    for crop in crops:
        height = max(1, int(round(crop.shape[0] * scale)))
        width = max(1, int(round(crop.shape[1] * scale)))
        image = Image.fromarray(np.clip(crop, 0, 255).astype(np.uint8), mode="RGBA")
        image = image.resize((width, height), Image.Resampling.LANCZOS)
        canvas = np.zeros((OUT, OUT, 4), dtype=np.float32)
        arr = np.asarray(image).astype(np.float32)
        top = HEM_Y + 1 - height
        if top < 0:
            raise SystemExit(f"kitty content {height}px does not fit above hem {HEM_Y}")
        left = (OUT - width) // 2
        canvas[top : top + height, left : left + width] = arr
        fitted.append(canvas)
    # Shared hem span from the widest fitted hat, then the pivot.
    x0, x1, y_hem = hem_span(fitted)
    pivot_x = int(math.floor(x0 + (x1 - x0) * PIVOT_X_FRACTION + 0.5))
    info = {"x0": x0, "x1": x1, "y": y_hem, "pivot": (pivot_x, y_hem)}
    return fitted, info


def opening_edge(canvas: np.ndarray) -> np.ndarray:
    """Y of the first interior pixel in each column. NaN where there is no opening."""
    rgb = canvas[:, :, :3]
    alpha = canvas[:, :, 3]
    lum = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
    edge = np.full(canvas.shape[1], np.nan, dtype=np.float32)
    for x in range(canvas.shape[1]):
        for y in range(96, canvas.shape[0]):
            if alpha[y, x] > 160 and lum[y, x] < 22.0:
                edge[x] = y
                break
    return edge


def smooth_edge(edges: list[np.ndarray]) -> np.ndarray:
    """One gentle curve, shared so every beanie ends on the same hem."""
    stack = np.vstack(edges)
    known = np.isfinite(stack).any(axis=0)
    curve = np.full(stack.shape[1], np.nan, dtype=np.float32)
    xs = np.nonzero(known)[0]
    if len(xs) < 8:
        raise SystemExit("could not find the beanie opening")
    ys = np.nanmedian(stack[:, xs], axis=0)
    # Quadratic fit: the front lip is a shallow arch, higher in the middle.
    coef = np.polyfit(xs.astype(np.float32), ys, 2)
    fitted = np.polyval(coef, xs.astype(np.float32))
    curve[xs] = fitted
    return curve


def cut_opening(canvas: np.ndarray, curve: np.ndarray) -> np.ndarray:
    """Drop the dark interior. A 2px ramp keeps the front hem anti-aliased."""
    out = canvas.copy()
    height, width = out.shape[:2]
    xs = np.nonzero(np.isfinite(curve))[0]
    for x in xs:
        lip = float(curve[x])
        for y in range(max(0, int(math.floor(lip)) - 2), height):
            # 0 at one pixel above the interior, 1 two pixels below that.
            dist = (y + 0.5) - (lip - 1.0)
            if dist <= 0.0:
                continue
            if dist >= 2.0:
                out[y, x, :] = 0.0
            else:
                keep = 1.0 - dist / 2.0
                out[y, x, 3] *= keep
                if out[y, x, 3] < 4.0:
                    out[y, x, :] = 0.0
    return out


def hem_span(fitted: list[np.ndarray]) -> tuple[int, int, int]:
    """Bottom edge of the beanie body, ignoring a one-pixel fringe."""
    spans = []
    bottoms = []
    for canvas in fitted:
        alpha = canvas[:, :, 3]
        ys, xs = np.nonzero(alpha > 24)
        bottoms.append(int(ys.max()))
        # The hem is the wide band near the bottom, not a stray ear pixel.
        band = alpha > 24
        row = int(ys.max())
        while row > 0 and int(band[row].sum()) < 20:
            row -= 1
        cols = np.nonzero(band[row])[0]
        # Walk up a few rows and take the widest, which is the hem.
        best = cols
        for look in range(row, max(row - 8, 0), -1):
            cols = np.nonzero(band[look])[0]
            if len(cols) > len(best):
                best = cols
        spans.append((int(best.min()), int(best.max())))
    x0 = min(span[0] for span in spans)
    x1 = max(span[1] for span in spans)
    return x0, x1, max(bottoms)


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
    purple_teal = np.asarray(Image.open(os.path.join(ART, "kitty_purple_teal.jpg")).convert("RGB"))
    red_gold = np.asarray(Image.open(os.path.join(ART, "kitty_red_gold.jpg")).convert("RGB"))
    # Left-to-right: purple, teal. Leader sheet: ignore red (left), keep gold (right).
    crops = {
        "kitty_purple": tight_crop(extract_rgba(halves(purple_teal)[0], sample_screen(purple_teal))),
        "kitty_teal": tight_crop(extract_rgba(halves(purple_teal)[1], sample_screen(purple_teal))),
        "kitty_gold": tight_crop(extract_rgba(halves(red_gold)[1], sample_screen(red_gold))),
    }
    names = list(crops)
    fitted, _ = fit_square(list(crops.values()))
    curve = smooth_edge([opening_edge(canvas) for canvas in fitted])
    fitted = [cut_opening(canvas, curve) for canvas in fitted]
    xs = np.nonzero(np.isfinite(curve))[0]
    x0, x1 = int(xs[0]), int(xs[-1])
    pivot_x = int(math.floor(x0 + (x1 - x0) * PIVOT_X_FRACTION + 0.5))
    # Last solid pixel of the new hem, not the first interior pixel.
    solid_y = []
    for canvas in fitted:
        col = np.nonzero(canvas[:, pivot_x, 3] > 128)[0]
        solid_y.append(int(col.max()))
    pivot_y = int(round(sum(solid_y) / len(solid_y)))
    info = {"x0": x0, "x1": x1, "y": pivot_y, "pivot": (pivot_x, pivot_y)}
    print(
        f"hem x {x0}-{x1} lip {curve[xs[0]]:.1f}..{curve[pivot_x]:.1f}..{curve[xs[-1]]:.1f} "
        f"pivot {info['pivot']} fraction {PIVOT_X_FRACTION:.3f}"
    )
    for name, canvas in zip(names, fitted):
        alpha = canvas[:, :, 3]
        if hole_count(alpha):
            raise SystemExit(f"{name} has interior holes")
        ys, xs = np.nonzero(alpha > 16)
        print(
            f"{name}: 128 bbox {xs.min()},{ys.min()}-{xs.max()},{ys.max()} "
            f"opaque {(alpha > 16).mean():.2f}"
        )
        image = pad_pivot(canvas, info["pivot"])
        save_tga(image, os.path.join(MEDIA, name + ".tga"))
    print("wrote", ", ".join(name + ".tga" for name in names))


if __name__ == "__main__":
    main()
