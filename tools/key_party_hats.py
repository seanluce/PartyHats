#!/usr/bin/env python3
"""Key the painted party cones into the party-style textures.

party_hats_sheet_v2.jpg is a 2x2 grid. party_hat_gold.jpg is the leader cone.
Both sit on a pink magenta (around #F000A0), and JPEG shifts that color, so
the key uses the sampled background rather than pure #FF00FF.

The cones already lean left, the same way the Christmas hats flop, so they
are not rotated again.

Run from the repo root:

  python3 tools/key_party_hats.py
"""

from __future__ import annotations

import os
from collections import deque

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from key_xmas_hats import (
    OUT,
    bleed_color,
    dilate,
    erode,
    fill_holes,
    largest_component,
    save_tga,
    smoothstep,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, "PartyHats", "media")
SHEET = os.path.join(ROOT, "tools", "party_hats_sheet_v2.jpg")
GOLD = os.path.join(ROOT, "tools", "party_hat_gold.jpg")

# Distance ramp around the sampled background cluster.
KEY_LO = 10.0
KEY_HI = 78.0

# Closest existing filename for each quadrant: red/yellow, teal/white,
# orange/purple, green/yellow.
QUADS = (
    ("party_red_gold", 0, 0),
    ("party_teal_white", 0, 1),
    ("party_purple_orange", 1, 0),
    ("party_green_yellow", 1, 1),
)


def sample_screen(rgb: np.ndarray) -> np.ndarray:
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]], axis=0)
    return np.median(border, axis=0).astype(np.float32)


def unmix_screen(rgb: np.ndarray, screen: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Pull a sampled screen color out of a straight blend.

    The clean channel is the one the background barely contains (green, for
    this pink magenta). A pixel is only treated as screen spill when every
    strong screen channel is elevated, so a red or gold stripe is not erased.
    """
    color = rgb.astype(np.float32)
    screen = np.asarray(screen, dtype=np.float32)
    clean_i = int(np.argmin(screen))
    reference = color[:, :, clean_i]
    blend = np.ones(color.shape[:2], dtype=np.float32)
    found = False
    for channel, level in enumerate(screen.tolist()):
        if channel == clean_i or level < 80.0:
            continue
        found = True
        denom = max(level - float(screen[clean_i]), 1.0)
        share = np.clip((color[:, :, channel] - reference) / denom, 0.0, 0.92)
        blend = np.minimum(blend, share)
    if not found:
        blend = np.zeros_like(blend)
    scale = np.maximum(1.0 - blend, 1e-3)
    recovered = np.empty_like(color)
    for channel in range(3):
        recovered[:, :, channel] = np.clip(
            (color[:, :, channel] - blend * float(screen[channel])) / scale, 0, 255
        )
    return recovered, blend * 255.0


def components(mask: np.ndarray) -> list[np.ndarray]:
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
        blob = np.zeros_like(mask)
        for cy, cx in cells:
            blob[cy, cx] = True
        found.append(blob)
    return found


def extract_hat(rgb: np.ndarray, screen: np.ndarray) -> Image.Image:
    dist = np.sqrt(((rgb.astype(np.float32) - screen) ** 2).sum(axis=2))
    recovered, spill = unmix_screen(rgb, screen)
    alpha = smoothstep(KEY_LO, KEY_HI, dist)
    seeds = components(dist >= 95.0)
    if not seeds:
        raise SystemExit("hat segmentation failed")
    body = max(seeds, key=lambda blob: int(blob.sum()))
    reach = dilate(body, 14)
    for blob in seeds:
        area = int(blob.sum())
        if area < 80:
            continue
        if int((blob & reach).sum()) > area * 0.4:
            body |= blob
    solid = fill_holes(body)
    keep = dilate(solid, 8)
    alpha = np.where(keep, np.maximum(alpha, solid.astype(np.float32)), 0.0)
    clean = solid & (spill < 16.0) & (dist > 110.0)
    clean = erode(clean, 2)
    if int(clean.sum()) < 800:
        clean = solid & (spill < 16.0)
    borrowed = bleed_color(recovered, clean, steps=20)
    # Interior paint stays, including purple stripes that share a channel with
    # the pink screen. Only the outer rim borrows a clean neighbor.
    color = rgb.astype(np.float32).copy()
    rim = ~erode(solid, 3)
    color[rim & (alpha > 0)] = borrowed[rim & (alpha > 0)]
    alpha = np.maximum(alpha, solid.astype(np.float32))

    ys, xs = np.nonzero(alpha > 0.04)
    if len(xs) == 0:
        raise SystemExit("empty hat")
    pad = 16
    top = max(int(ys.min()) - pad, 0)
    left = max(int(xs.min()) - pad, 0)
    bottom = min(int(ys.max()) + pad + 1, rgb.shape[0])
    right = min(int(xs.max()) + pad + 1, rgb.shape[1])
    color = color[top:bottom, left:right]
    alpha = alpha[top:bottom, left:right]

    side = max(color.shape[0], color.shape[1])
    canvas = np.zeros((side, side, 4), dtype=np.float32)
    # The ruffle is the bottom of the cone. Seat it near the bottom of the frame.
    y = side - color.shape[0]
    x = (side - color.shape[1]) // 2
    canvas[y : y + color.shape[0], x : x + color.shape[1], :3] = color
    canvas[y : y + color.shape[0], x : x + color.shape[1], 3] = alpha * 255.0

    premul = canvas.copy()
    premul[:, :, :3] *= premul[:, :, 3:4] / 255.0
    resized = Image.fromarray(np.clip(premul, 0, 255).astype(np.uint8), mode="RGBA")
    resized = resized.resize((OUT, OUT), Image.Resampling.LANCZOS)
    out = np.asarray(resized).astype(np.float32)
    coverage = out[:, :, 3:4]
    straight = np.zeros_like(out)
    known = coverage[:, :, 0] > 1.0
    straight[:, :, :3][known] = out[:, :, :3][known] * (255.0 / coverage[:, :, 0][known])[:, None]
    straight[:, :, 3] = out[:, :, 3]
    rest, residual = unmix_screen(straight[:, :, :3], screen)
    edge = (straight[:, :, 3] > 4) & (straight[:, :, 3] < 240) & (residual >= 12.0)
    straight[:, :, :3][edge] = rest[edge]
    straight[:, :, 3][straight[:, :, 3] < 4] = 0
    straight[:, :, :3][straight[:, :, 3] < 4] = 0
    return Image.fromarray(np.clip(straight, 0, 255).astype(np.uint8), mode="RGBA")


def screen_fringe(img: Image.Image, screen: np.ndarray) -> int:
    arr = np.asarray(img).astype(np.float32)
    dist = np.sqrt(((arr[:, :, :3] - screen) ** 2).sum(axis=2))
    return int(((arr[:, :, 3] > 24) & (dist < 70)).sum())


def enclosed_holes(alpha: np.ndarray) -> int:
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


def composite(img: Image.Image, rgb: tuple[int, int, int], size: int) -> Image.Image:
    hat = img.resize((size, size), Image.Resampling.LANCZOS)
    tile = Image.new("RGBA", hat.size, rgb + (255,))
    tile.alpha_composite(hat)
    return tile.convert("RGB")


def zoom_edge(img: Image.Image, box: tuple[int, int, int, int], scale: int = 5) -> Image.Image:
    crop = img.crop(box)
    grown = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.NEAREST)
    tile = Image.new("RGBA", grown.size, (0, 229, 229, 255))
    tile.alpha_composite(grown)
    return tile.convert("RGB")


def party_row(hats: list[Image.Image], names: list[str], font: ImageFont.ImageFont) -> Image.Image:
    """Four nameplates. The first hat is the leader."""
    hat_px = 78
    bar_w, bar_h = 168, 16
    plate_w, plate_h = 230, 130
    row = Image.new("RGBA", (4 * plate_w, plate_h), (0, 0, 0, 0))
    for i, (hat, name) in enumerate(zip(hats, names)):
        plate = Image.new("RGBA", (plate_w, plate_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(plate)
        bar_x, bar_y = 40, 78
        fill = (255, 209, 64, 255) if i == 0 else (230, 230, 230, 255)
        draw.rectangle((bar_x - 1, bar_y - 1, bar_x + bar_w + 1, bar_y + bar_h + 1), fill=(0, 0, 0, 255))
        draw.rectangle((bar_x, bar_y, bar_x + bar_w, bar_y + bar_h), fill=(24, 24, 24, 255))
        draw.rectangle((bar_x, bar_y, bar_x + int(bar_w * 0.82), bar_y + bar_h), fill=(38, 168, 46, 255))
        draw.text((bar_x + 82, bar_y - 20), name, font=font, fill=fill)
        icon = hat.resize((hat_px, hat_px), Image.Resampling.LANCZOS)
        plate.alpha_composite(icon, (bar_x - 8, bar_y - hat_px + 8))
        row.alpha_composite(plate, (i * plate_w, 0))
    return row


def build_preview(party: dict[str, Image.Image], path: str) -> None:
    dark = (0x20, 0x20, 0x20)
    light = (0xD0, 0xD0, 0xD0)
    order = [name for name, _, _ in QUADS] + ["party_gold"]
    labels = {
        "party_red_gold": "red / yellow",
        "party_teal_white": "teal / white",
        "party_purple_orange": "orange / purple",
        "party_green_yellow": "green / yellow",
        "party_gold": "gold leader",
    }
    font = ImageFont.truetype("/usr/share/fonts/truetype/macos/Inter-Regular.ttf", 16)
    small = ImageFont.truetype("/usr/share/fonts/truetype/macos/Inter-Regular.ttf", 14)
    gap = 14
    shown = 200
    zoom = 36
    zoom_px = zoom * 5
    col_w = shown * 2 + gap
    width = gap + len(order) * (col_w + gap)
    tex_top = gap + 22 + 18 + shown
    zoom_top = tex_top + gap + 22
    groups_top = zoom_top + zoom_px + gap
    group_h = 130
    height = groups_top + 22 + group_h + 10 + 22 + group_h + gap
    sheet = Image.new("RGB", (width, height), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    draw.text((gap, gap), "Party cones, 128 textures shown larger. Left #202020, right #d0d0d0.", fill=(230, 230, 230), font=small)
    y = gap + 22
    for col, name in enumerate(order):
        x = gap + col * (col_w + gap)
        draw.text((x, y), labels[name], fill=(240, 220, 170), font=small)
        sheet.paste(composite(party[name], dark, shown), (x, y + 18))
        sheet.paste(composite(party[name], light, shown), (x + shown + gap, y + 18))
        hat = party[name]
        opaque = np.asarray(hat)[:, :, 3] > 20
        ys, xs = np.nonzero(opaque)
        tip = (
            int(np.clip(xs.mean() - zoom / 2, 0, OUT - zoom)),
            int(ys.min()),
            int(np.clip(xs.mean() - zoom / 2, 0, OUT - zoom)) + zoom,
            int(ys.min()) + zoom,
        )
        base_y = max(int(ys.max()) - zoom + 1, 0)
        base_x = int(np.clip(xs.mean() - zoom / 2, 0, OUT - zoom))
        base = (base_x, base_y, base_x + zoom, base_y + zoom)
        zy = zoom_top
        sheet.paste(zoom_edge(hat, tip), (x, zy))
        sheet.paste(zoom_edge(hat, base), (x + zoom_px + 8, zy))
    draw.text((gap, zoom_top - 20), "Nearest zoom of the pom and the ruffle on cyan.", fill=(230, 230, 230), font=small)

    xmas_names = ["xmas_gold_white", "xmas_red_white", "xmas_green_white", "xmas_elf"]
    xmas = []
    for name in xmas_names:
        xmas.append(Image.open(os.path.join(MEDIA, name + ".tga")).convert("RGBA"))
    party_group = [
        party["party_gold"],
        party["party_red_gold"],
        party["party_teal_white"],
        party["party_purple_orange"],
    ]
    y = groups_top
    draw.text((gap, y), "Party style. Leader in gold, then the other cones.", fill=(230, 230, 230), font=small)
    y += 20
    row = party_row(party_group, ["Leader", "Red", "Teal", "Orange"], font)
    sheet.paste(row, (gap, y), row)
    y += row.height + 8
    draw.text((gap, y), "Christmas style. Leader in gold, then red, green, and striped.", fill=(230, 230, 230), font=small)
    y += 20
    row = party_row(xmas, ["Leader", "Red", "Green", "Striped"], font)
    sheet.paste(row, (gap, y), row)
    sheet.save(path, "PNG")


def key_one(rgb: np.ndarray, screen: np.ndarray, name: str) -> Image.Image:
    hat = extract_hat(rgb, screen)
    if hat.size != (OUT, OUT):
        raise SystemExit(f"{name} is {hat.size}")
    fringe = screen_fringe(hat, screen)
    holes = enclosed_holes(np.asarray(hat)[:, :, 3])
    if fringe:
        raise SystemExit(f"{name} still has {fringe} pixels of background color")
    if holes:
        raise SystemExit(f"{name} has {holes} interior holes")
    alpha = np.asarray(hat)[:, :, 3]
    ys, xs = np.nonzero(alpha > 16)
    save_tga(hat, os.path.join(MEDIA, name + ".tga"))
    print(
        f"{name}: screen {tuple(int(v) for v in screen)} "
        f"opaque {(alpha > 16).mean():.2f} bbox {xs.min()},{ys.min()}-{xs.max()},{ys.max()} "
        f"fringe {fringe} holes {holes}"
    )
    return hat


def main() -> None:
    os.makedirs(MEDIA, exist_ok=True)
    sheet = np.asarray(Image.open(SHEET).convert("RGB"))
    if sheet.shape[0] != 1024 or sheet.shape[1] != 1024:
        raise SystemExit(f"expected a 1024 sheet, got {sheet.shape}")
    screen = sample_screen(sheet)
    height, width = sheet.shape[:2]
    hats: dict[str, Image.Image] = {}
    for name, row, col in QUADS:
        y0, y1 = row * height // 2, (row + 1) * height // 2
        x0, x1 = col * width // 2, (col + 1) * width // 2
        hats[name] = key_one(sheet[y0:y1, x0:x1], screen, name)
    gold = np.asarray(Image.open(GOLD).convert("RGB"))
    hats["party_gold"] = key_one(gold, sample_screen(gold), "party_gold")
    preview = "/tmp/party_key_preview.png"
    build_preview(hats, preview)
    print(f"wrote {preview}")


if __name__ == "__main__":
    main()
