#!/usr/bin/env python3
"""Cut the four Santa hats out of the mockup screenshot.

The mockup is the 1280x720 jungle scene. Coordinates below are the 1024x576
boxes the user marked, scaled up. Each hat is segmented off the dark foliage
and the name text is dropped. The screenshot pose is kept: party-hat tilt is
baked into those textures, and these hats already lean that way. Rotating
them again would not match the mockup.
"""

from __future__ import annotations

import math
import os
from collections import deque

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, "PartyHats", "media")
MOCKUP_CANDIDATES = [
    os.path.join(ROOT, "tools", "partyhats_xmas_mockup.jpg"),
    "/home/ubuntu/.cursor/projects/agent-repos-tmp-04fd52f215235840/uploads/partyhats_xmas_mockup_6b19.jpg",
    "/home/ubuntu/.cursor/projects/agent-repos-tmp-04fd52f215235840/assets/partyhats_xmas_mockup.jpg",
]
OUT = 128
# Same counterclockwise lean baked into the party cones.
TILT = 30.0
OUTLINE = (48, 28, 22, 255)

# Boxes on a 1024x576 frame: (x0, y0, x1, y1)
BOXES_1024 = {
    "xmas_red_white": (255, 88, 325, 140),
    "xmas_green_white": (415, 88, 485, 140),
    "xmas_elf": (555, 88, 625, 140),
    "xmas_gold_white": (700, 88, 770, 140),
}


def find_mockup() -> str:
    for path in MOCKUP_CANDIDATES:
        if os.path.isfile(path):
            return path
    raise SystemExit("mockup jpg not found")


def largest_component(mask: np.ndarray) -> np.ndarray:
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    best: list[tuple[int, int]] = []
    ys, xs = np.nonzero(mask)
    for y, x in zip(ys.tolist(), xs.tolist()):
        if seen[y, x]:
            continue
        queue = deque([(y, x)])
        seen[y, x] = True
        cells: list[tuple[int, int]] = []
        while queue:
            cy, cx = queue.popleft()
            cells.append((cy, cx))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = cy + dy, cx + dx
                    if ny < 0 or nx < 0 or ny >= height or nx >= width:
                        continue
                    if seen[ny, nx] or not mask[ny, nx]:
                        continue
                    seen[ny, nx] = True
                    queue.append((ny, nx))
        if len(cells) > len(best):
            best = cells
    out = np.zeros_like(mask)
    for y, x in best:
        out[y, x] = True
    return out


def hat_mask(rgb: np.ndarray) -> np.ndarray:
    """Grow the hat out from the white fur and pom.

    Cloth stays connected to that white, including the green cap and the elf
    stripes. The name is a separate bright-green line under a dark gap, so the
    flood never reaches it. Jungle pixels are too dark to cross.
    """
    red = rgb[:, :, 0].astype(np.int16)
    green = rgb[:, :, 1].astype(np.int16)
    blue = rgb[:, :, 2].astype(np.int16)
    mx = np.maximum(np.maximum(red, green), blue)
    mn = np.minimum(np.minimum(red, green), blue)
    white = (mn > 168) & (mx > 185)
    sat = (mx - mn) / np.maximum(mx, 1)
    # Saturated cloth, or the white trim. Flat gray background cannot cross.
    passable = white | ((sat > 0.16) & (mx > 68))
    height, width = white.shape
    seen = np.zeros_like(white, dtype=bool)
    mask = np.zeros_like(white, dtype=bool)
    queue: deque[tuple[int, int]] = deque()
    ys, xs = np.nonzero(white)
    for y, x in zip(ys.tolist(), xs.tolist()):
        queue.append((y, x))
        seen[y, x] = True
        mask[y, x] = True
    while queue:
        y, x = queue.popleft()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                ny, nx = y + dy, x + dx
                if ny < 0 or nx < 0 or ny >= height or nx >= width:
                    continue
                if seen[ny, nx] or not passable[ny, nx]:
                    continue
                seen[ny, nx] = True
                mask[ny, nx] = True
                queue.append((ny, nx))
    mask = largest_component(mask)
    # The character name sits under the cuff. Drop that neon green, not the cap.
    white_ys = np.nonzero(white & mask)[0]
    if len(white_ys):
        fur_bottom = int(white_ys.max())
        below = np.zeros_like(mask)
        below[min(fur_bottom + 2, height):, :] = True
        name = below & (green > 140) & (green > red + 28) & (green > blue + 28)
        mask = mask & ~name
        mask = largest_component(mask)
    return mask


def feather(mask: np.ndarray) -> np.ndarray:
    hard = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    # One-pixel soft edge. The interior stays solid.
    soft = hard.filter(ImageFilter.GaussianBlur(0.7))
    alpha = np.asarray(soft).astype(np.float32)
    alpha = np.clip(alpha * 1.15, 0, 255)
    alpha[mask] = np.maximum(alpha[mask], 230)
    # Fully transparent well outside the hat.
    alpha[~mask & (alpha < 28)] = 0
    return alpha.astype(np.uint8)


def defringe(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Replace background-colored edge pixels with the nearest hat color."""
    filled = rgb.copy()
    opaque = mask.copy()
    # A few dilation steps pull interior color into the feather ring.
    ys, xs = np.nonzero(mask)
    height, width = mask.shape
    for _ in range(3):
        grow = np.zeros_like(mask)
        ny, nx = ys, xs
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                yy = np.clip(ny + dy, 0, height - 1)
                xx = np.clip(nx + dx, 0, width - 1)
                grow[yy, xx] = True
        new = grow & ~opaque
        # Copy color from an already-opaque neighbor, preferring the one above
        # the pixel so the dark jungle under the fur does not bleed upward.
        sources = [(-1, 0), (0, -1), (0, 1), (1, 0), (-1, -1), (-1, 1)]
        for y, x in zip(*np.nonzero(new)):
            for dy, dx in sources:
                sy, sx = y + dy, x + dx
                if 0 <= sy < height and 0 <= sx < width and opaque[sy, sx]:
                    filled[y, x] = filled[sy, sx]
                    break
        opaque = grow
        ys, xs = np.nonzero(opaque)
    return filled


def cuff_angle(rgb: np.ndarray, mask: np.ndarray) -> float:
    red = rgb[:, :, 0].astype(np.int16)
    green = rgb[:, :, 1].astype(np.int16)
    blue = rgb[:, :, 2].astype(np.int16)
    white = mask & (np.minimum(np.minimum(red, green), blue) > 175)
    white = largest_component(white)
    ys, xs = np.nonzero(white)
    if len(xs) < 20:
        return 0.0
    pts = np.stack([xs, ys], axis=1).astype(np.float64)
    # The cuff is the wide lower mass. Drop the pom, which sits higher.
    cutoff = np.percentile(pts[:, 1], 55)
    cuff = pts[pts[:, 1] >= cutoff]
    if len(cuff) < 15:
        cuff = pts
    mean = cuff.mean(axis=0)
    centered = cuff - mean
    cov = centered.T @ centered / len(cuff)
    _, vecs = np.linalg.eigh(cov)
    axis = vecs[:, 1]
    return math.degrees(math.atan2(axis[1], axis[0]))


def rotate_rgba(im: Image.Image, angle: float) -> Image.Image:
    return im.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(0, 0, 0, 0))


def pom_is_above(im: Image.Image) -> bool:
    arr = np.asarray(im)
    alpha = arr[:, :, 3]
    red, green, blue = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    white = (alpha > 160) & (red > 180) & (green > 180) & (blue > 180)
    ys, xs = np.nonzero(white)
    if len(ys) < 10:
        return True
    # Two blobs: the higher centroid should be the pom after uprighting.
    mid = np.median(ys)
    return ys.min() < mid - 2


def fit_square(im: Image.Image) -> Image.Image:
    arr = np.asarray(im)
    alpha = arr[:, :, 3]
    ys, xs = np.nonzero(alpha > 12)
    if len(xs) == 0:
        raise SystemExit("empty hat")
    pad = 4
    l, t = max(int(xs.min()) - pad, 0), max(int(ys.min()) - pad, 0)
    r, b = min(int(xs.max()) + pad + 1, im.width), min(int(ys.max()) + pad + 1, im.height)
    crop = im.crop((l, t, r, b))
    side = max(crop.width, crop.height)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2), crop)
    scaled = square.resize((OUT, OUT), Image.Resampling.LANCZOS)
    return scaled.filter(ImageFilter.UnsharpMask(radius=0.8, percent=35, threshold=3))


def extract_one(src: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:
    pad = 30
    l = max(box[0] - pad, 0)
    t = max(box[1] - pad, 0)
    r = min(box[2] + pad, src.width)
    b = min(box[3] + pad, src.height)
    crop = src.crop((l, t, r, b)).convert("RGB")
    rgb = np.asarray(crop)
    mask = hat_mask(rgb)
    if mask.sum() < 40:
        raise SystemExit(f"segmentation failed for box {box}")
    color = defringe(rgb, mask)
    alpha = feather(mask)
    rgba = np.dstack([color, alpha])
    hat = Image.fromarray(rgba, mode="RGBA")
    # The screenshot pose is the one to keep. Party-hat tilt is already baked
    # into those textures, and these mockup hats already lean the same way.
    # A second 30 degree turn lays them on their side.
    return fit_square(hat)


def save_tga(img: Image.Image, path: str) -> None:
    img.save(path, format="TGA")
    with open(path, "rb") as handle:
        header = handle.read(18)
    origin = (header[17] >> 4) & 0x03
    if origin != 0 or header[2] != 2 or header[16] != 32:
        raise SystemExit(f"{path} is not a bottom-left 32-bit uncompressed TGA")


def preview(hats: dict[str, Image.Image], path: str) -> None:
    names = list(BOXES_1024)
    cell = OUT
    gap = 16
    label_h = 18
    cols = len(names)
    width = gap + cols * (cell + gap)
    row_h = label_h + cell + 8
    sheet = Image.new("RGB", (width, 8 + row_h * 4), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    backgrounds = [
        ((18, 28, 22), "dark 1x"),
        ((236, 232, 220), "light 1x"),
    ]
    for row, (bg, caption) in enumerate(backgrounds):
        y0 = 8 + row * row_h
        for col, name in enumerate(names):
            x = gap + col * (cell + gap)
            tile = Image.new("RGBA", (cell, cell), bg + (255,))
            tile.alpha_composite(hats[name])
            sheet.paste(tile.convert("RGB"), (x, y0 + label_h))
            fill = (230, 220, 190) if bg[0] < 40 else (40, 40, 40)
            draw.text((x, y0), f"{name.replace('xmas_', '')} {caption}", fill=fill)
    # 3x rows
    scale = 3
    big_w = gap + cols * (cell * scale + gap)
    big_h = 8 + (label_h + cell * scale + 8) * 2
    big = Image.new("RGB", (big_w, big_h), (24, 24, 24))
    bdraw = ImageDraw.Draw(big)
    for row, (bg, caption) in enumerate(backgrounds):
        y0 = 8 + row * (label_h + cell * scale + 8)
        for col, name in enumerate(names):
            x = gap + col * (cell * scale + gap)
            grown = hats[name].resize((cell * scale, cell * scale), Image.Resampling.NEAREST)
            tile = Image.new("RGBA", grown.size, bg + (255,))
            tile.alpha_composite(grown)
            big.paste(tile.convert("RGB"), (x, y0 + label_h))
            fill = (230, 220, 190) if bg[0] < 40 else (40, 40, 40)
            bdraw.text((x, y0), f"{name.replace('xmas_', '')} {caption.replace('1x', '3x')}", fill=fill)
    # Stack 1x over 3x.
    full = Image.new("RGB", (max(sheet.width, big.width), sheet.height + big.height), (24, 24, 24))
    full.paste(sheet, (0, 0))
    full.paste(big, (0, sheet.height))
    full.save(path, "PNG")


def main() -> None:
    src = Image.open(find_mockup()).convert("RGB")
    sx = src.width / 1024.0
    sy = src.height / 576.0
    os.makedirs(MEDIA, exist_ok=True)
    hats: dict[str, Image.Image] = {}
    for name, (x0, y0, x1, y1) in BOXES_1024.items():
        box = (int(round(x0 * sx)), int(round(y0 * sy)), int(round(x1 * sx)), int(round(y1 * sy)))
        hat = extract_one(src, box)
        if hat.size != (OUT, OUT):
            raise SystemExit(f"{name} is {hat.size}")
        save_tga(hat, os.path.join(MEDIA, name + ".tga"))
        hats[name] = hat
        alpha = np.asarray(hat)[:, :, 3]
        print(f"{name}: box {box}, opaque {(alpha > 16).mean():.2f}")
    preview_path = "/tmp/xmas_extract_preview.png"
    preview(hats, preview_path)
    print(f"wrote {preview_path}")


if __name__ == "__main__":
    main()
