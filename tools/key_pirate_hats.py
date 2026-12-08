"""Key the pirate tricorn render into the pirate-style textures.

The source is one JPEG on a green screen, three hats left to right: red plume
with gold trim, teal plume with silver trim, and the captain's hat (gold trim,
skull and crossbones, white plume). The first two cycle across party members.
The captain is the leader hat.

The captain's red brim lining is cut away so the bottom edge is the front of
the black brim, with a 2px ramp. The member hats already end on that front
edge. All three keep one scale and one base pivot, then sit in the 512 game
texture the same way the other styles do.

Run from the repo root:

  python3 tools/key_pirate_hats.py
"""

from __future__ import annotations

import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from key_kitty_hats import (  # noqa: E402
    despill_green,
    extract_rgba,
    hole_count,
    pad_pivot,
    sample_screen,
    tight_crop,
)
from key_xmas_hats import OUT, bleed_color, fill_holes, save_tga  # noqa: E402
from style_fit import measure_base, shift_art  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, "media")
ART = os.path.join(ROOT, "art")

# Left to right on art/pirate_hats.jpg. Gold is the leader only.
HATS = ("pirate_red", "pirate_teal", "pirate_gold")
# Leave room to nudge each hat onto the shared pivot without clipping.
FIT = 108
BOTTOM = 124


def thirds(rgb: np.ndarray) -> list[np.ndarray]:
    width = rgb.shape[1]
    cut = width // 3
    return [rgb[:, :cut], rgb[:, cut : cut * 2], rgb[:, cut * 2 :]]


def lining_mask(canvas: np.ndarray) -> np.ndarray:
    """Red underside of the captain's brim. Gold braid stays (it has green)."""
    red = canvas[:, :, 0]
    green = canvas[:, :, 1]
    blue = canvas[:, :, 2]
    alpha = canvas[:, :, 3]
    height = canvas.shape[0]
    lower = np.arange(height)[:, None] > height * 0.62
    return (alpha > 80) & (red > 35) & (red > green * 3 + 8) & (red > blue * 3 + 8) & (green < 70) & lower


def lining_lip(canvas: np.ndarray) -> np.ndarray:
    """Top of the red lining in each column. NaN where there is no lining."""
    mask = lining_mask(canvas)
    lip = np.full(canvas.shape[1], np.nan, dtype=np.float64)
    for x in range(canvas.shape[1]):
        ys = np.nonzero(mask[:, x])[0]
        if len(ys) >= 3:
            lip[x] = float(ys.min())
    # Drop spikes against a local median, then fill gaps along the brim.
    xs = np.nonzero(np.isfinite(lip))[0]
    if len(xs) < 40:
        raise SystemExit("could not find the captain's red brim lining")
    clean = lip.copy()
    for x in xs:
        window = lip[max(0, x - 15) : x + 16]
        window = window[np.isfinite(window)]
        if len(window) >= 5 and abs(lip[x] - float(np.median(window))) > 8:
            clean[x] = np.nan
    known = np.nonzero(np.isfinite(clean))[0]
    if len(known) < 40:
        raise SystemExit("captain brim lip was too noisy to fit")
    filled = clean.copy()
    gaps = np.nonzero(~np.isfinite(filled))[0]
    inside = gaps[(gaps > known[0]) & (gaps < known[-1])]
    filled[inside] = np.interp(inside, known, clean[known])
    # Light 9px average so the cut follows the brim instead of JPEG steps.
    smooth = filled.copy()
    for x in range(int(known[0]), int(known[-1]) + 1):
        window = filled[max(int(known[0]), x - 4) : min(int(known[-1]) + 1, x + 5)]
        window = window[np.isfinite(window)]
        if len(window):
            smooth[x] = float(window.mean())
    return smooth


def cut_lining(canvas: np.ndarray, lip: np.ndarray) -> np.ndarray:
    """Drop the red underside. A 2px ramp keeps the front brim anti-aliased."""
    out = canvas.copy()
    height = out.shape[0]
    xs = np.nonzero(np.isfinite(lip))[0]
    for x in xs:
        # The detected lip is the first red pixel. Step above it so the
        # red line itself is removed and the black brim is the bottom edge.
        edge = float(lip[x]) - 2.0
        for y in range(max(0, int(np.floor(edge)) - 2), height):
            dist = (y + 0.5) - (edge - 1.0)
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


def fit_square(crops: list[np.ndarray]) -> list[np.ndarray]:
    """One scale, aspect ratio kept, each hat's lowest pixel on the same row."""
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
            raise SystemExit("pirate hat vanished while fitting")
        content_bottom = int(opaque[0].max())
        content_left = int(opaque[1].min())
        content_right = int(opaque[1].max())
        content_width = content_right - content_left + 1
        top = BOTTOM - content_bottom
        left = (OUT - content_width) // 2 - content_left
        if top < 0 or left < 0 or top + height > OUT or left + width > OUT:
            raise SystemExit(f"pirate content {width}x{height} does not fit in {OUT}")
        canvas[top : top + height, left : left + width] = arr
        fitted.append(canvas)
    return fitted


def despill_art(canvas: np.ndarray) -> np.ndarray:
    """Lanczos blending puts a little green back. Cap it again."""
    out = canvas.copy()
    out[:, :, :3] = despill_green(out[:, :, :3])
    return out


def fill_art_holes(canvas: np.ndarray) -> np.ndarray:
    """Close pinholes left by the resize. Borrow the color next to each one."""
    solid = canvas[:, :, 3] > 128
    closed = fill_holes(solid)
    holes = closed & ~solid
    if not holes.any():
        return canvas
    out = canvas.copy()
    borrowed = bleed_color(out[:, :, :3], solid, steps=6)
    out[holes, :3] = borrowed[holes]
    out[holes, 3] = 255
    return out


def green_excess(canvas: np.ndarray) -> int:
    color = canvas[:, :, :3]
    alpha = canvas[:, :, 3] > 16
    limit = np.maximum(color[:, :, 0], color[:, :, 2])
    return int((alpha & (color[:, :, 1] > limit + 8)).sum())


def main() -> None:
    os.makedirs(MEDIA, exist_ok=True)
    rgb = np.asarray(Image.open(os.path.join(ART, "pirate_hats.jpg")).convert("RGB"))
    screen = sample_screen(rgb)
    crops = []
    for name, band in zip(HATS, thirds(rgb)):
        crop = tight_crop(extract_rgba(band, screen))
        if name == "pirate_gold":
            crop = cut_lining(crop, lining_lip(crop))
            crop = tight_crop(crop)
        crops.append(crop)
        print(f"{name}: crop {crop.shape[1]}x{crop.shape[0]} green excess {green_excess(crop)}")

    fitted = [fill_art_holes(despill_art(canvas)) for canvas in fit_square(crops)]
    bases = [measure_base(canvas) for canvas in fitted]
    pivot_x = int(round(float(np.median([base.pivot_x for base in bases]))))
    pivot_y = int(round(float(np.median([base.pivot_y for base in bases]))))
    aligned = []
    for name, canvas, base in zip(HATS, fitted, bases):
        moved = shift_art(canvas, pivot_x - base.pivot_x, pivot_y - base.pivot_y)
        aligned.append(moved)
        again = measure_base(moved)
        print(
            f"{name}: base x {again.x0}-{again.x1} center ({again.cx:.1f},{again.cy:.1f}) "
            f"angle {again.angle:+.2f} length {again.length:.2f} pivot ({again.pivot_x},{again.pivot_y})"
        )

    for name, canvas in zip(HATS, aligned):
        if hole_count(canvas[:, :, 3]):
            raise SystemExit(f"{name} has interior holes")
        if green_excess(canvas):
            raise SystemExit(f"{name} still has a green fringe")
        image = pad_pivot(canvas, (pivot_x, pivot_y))
        save_tga(image, os.path.join(MEDIA, name + ".tga"))
    print(f"shared pivot ({pivot_x}, {pivot_y})")
    print("wrote", ", ".join(name + ".tga" for name in HATS))


if __name__ == "__main__":
    main()
