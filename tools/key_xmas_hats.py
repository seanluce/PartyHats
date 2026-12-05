#!/usr/bin/env python3
"""Turn the painted Santa-hat sheet into the four Christmas textures.

The source is a 1024x1024 JPEG: four hats in a 2x2 grid on flat magenta.
JPEG does not keep that magenta pure, so the key is a color distance with a
soft ramp, not an exact #FF00FF test. Fringe pixels borrow the nearest clean
hat color and are despilled so the white fur does not stay pink.

Hats already flop to the viewer's left, the same way the party cones do after
their 30 degree tilt, so this does not rotate them again.

Run from the repo root:

  python3 tools/key_xmas_hats.py
"""

from __future__ import annotations

import os
from collections import deque

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, "PartyHats", "media")
SHEET = os.path.join(ROOT, "tools", "xmas_hats_sheet.jpg")
OUT = 128

# Background cluster in the JPEG sits about 13-20 away from pure magenta.
KEY_LO = 22.0
KEY_HI = 108.0
MAGENTA = np.array([255.0, 0.0, 255.0], dtype=np.float32)

# christmas style order in PartyHats.lua: red, green, striped, gold.
HATS = (
    ("xmas_red_white", 0, 0),
    ("xmas_green_white", 0, 1),
    ("xmas_elf", 1, 0),
    ("xmas_gold_white", 1, 1),
)

# Name text is 14px at the addon's fallback. Default scale is 0.75 and the
# texture's opaque fraction is treated as 0.90, so the frame is ~12px.
NAME_HEIGHT = 14.0
VISIBLE = 0.90
DEFAULT_SCALE = 0.75
TILT_NUDGE = 0.12
BOTTOM_INSET = 0.08


def save_tga(img: Image.Image, path: str) -> None:
    img.save(path, format="TGA")
    with open(path, "rb") as handle:
        header = handle.read(18)
    origin = (header[17] >> 4) & 0x03
    if origin != 0:
        raise SystemExit(f"{path} TGA origin is {origin}, expected bottom-left (0)")
    if header[2] != 2 or header[16] != 32:
        raise SystemExit(f"{path} is not an uncompressed 32-bit TGA")


def magenta_distance(rgb: np.ndarray) -> np.ndarray:
    return np.sqrt(((rgb.astype(np.float32) - MAGENTA) ** 2).sum(axis=2))


def smoothstep(edge0: float, edge1: float, value: np.ndarray) -> np.ndarray:
    t = np.clip((value - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def largest_component(mask: np.ndarray) -> np.ndarray:
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    best: list[tuple[int, int]] = []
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
        if len(cells) > len(best):
            best = cells
    out = np.zeros_like(mask)
    for y, x in best:
        out[y, x] = True
    return out


def fill_holes(mask: np.ndarray) -> np.ndarray:
    """Opaque silhouette: every pixel not reachable from the border."""
    height, width = mask.shape
    outside = np.zeros_like(mask, dtype=bool)
    queue: deque[tuple[int, int]] = deque()
    for x in range(width):
        for y in (0, height - 1):
            if not mask[y, x] and not outside[y, x]:
                outside[y, x] = True
                queue.append((y, x))
    for y in range(height):
        for x in (0, width - 1):
            if not mask[y, x] and not outside[y, x]:
                outside[y, x] = True
                queue.append((y, x))
    while queue:
        y, x = queue.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if ny < 0 or nx < 0 or ny >= height or nx >= width:
                continue
            if not mask[ny, nx] and not outside[ny, nx]:
                outside[ny, nx] = True
                queue.append((ny, nx))
    return ~outside


def erode(mask: np.ndarray, radius: int) -> np.ndarray:
    out = mask.copy()
    height, width = mask.shape
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dy * dy + dx * dx > radius * radius:
                continue
            shifted = np.roll(np.roll(mask, -dy, axis=0), -dx, axis=1)
            if dy > 0:
                shifted[-dy:, :] = False
            elif dy < 0:
                shifted[:-dy, :] = False
            if dx > 0:
                shifted[:, -dx:] = False
            elif dx < 0:
                shifted[:, :-dx] = False
            out &= shifted
    return out


def dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    out = mask.copy()
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dy * dy + dx * dx > radius * radius:
                continue
            shifted = np.roll(np.roll(mask, dy, axis=0), dx, axis=1)
            if dy > 0:
                shifted[:dy, :] = False
            elif dy < 0:
                shifted[dy:, :] = False
            if dx > 0:
                shifted[:, :dx] = False
            elif dx < 0:
                shifted[:, dx:] = False
            out |= shifted
    return out


def bleed_color(rgb: np.ndarray, known: np.ndarray, steps: int) -> np.ndarray:
    """Copy the nearest clean color into the magenta fringe."""
    color = rgb.astype(np.float32).copy()
    height, width = known.shape
    dist = np.full((height, width), 9999, dtype=np.int16)
    queue: deque[tuple[int, int]] = deque()
    ys, xs = np.nonzero(known)
    for y, x in zip(ys.tolist(), xs.tolist()):
        dist[y, x] = 0
        queue.append((y, x))
    while queue:
        y, x = queue.popleft()
        step = int(dist[y, x]) + 1
        if step > steps:
            continue
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if ny < 0 or nx < 0 or ny >= height or nx >= width:
                continue
            if dist[ny, nx] <= step:
                continue
            dist[ny, nx] = step
            color[ny, nx] = color[y, x]
            queue.append((ny, nx))
    return color


def unmix(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Remove a magenta screen from a straight blend.

    Observed = (1-t)*paint + t*magenta. Magenta is (255, 0, 255), so green is
    the clean channel and t is the extra red and blue sitting above it.
    White fur comes back white. Red, green, and gold paint are left alone,
    because their blue channel is not high.
    """
    color = rgb.astype(np.float32)
    red, green, blue = color[:, :, 0], color[:, :, 1], color[:, :, 2]
    spill = np.maximum(0.0, np.minimum(red, blue) - green)
    blend = np.clip(spill / 255.0, 0.0, 0.92)
    scale = 1.0 - blend
    recovered = np.empty_like(color)
    recovered[:, :, 0] = np.clip((red - blend * 255.0) / scale, 0, 255)
    recovered[:, :, 1] = np.clip(green / scale, 0, 255)
    recovered[:, :, 2] = np.clip((blue - blend * 255.0) / scale, 0, 255)
    return recovered, spill


def extract_quadrant(rgb: np.ndarray, dist: np.ndarray) -> Image.Image:
    recovered, spill = unmix(rgb)
    alpha = smoothstep(KEY_LO, KEY_HI, dist)
    body = largest_component(dist >= 175.0)
    if int(body.sum()) < 1000:
        raise SystemExit("hat segmentation failed")
    solid = fill_holes(body)
    # The soft edge lives a few pixels outside the clean core.
    keep = dilate(solid, 8)
    alpha = np.where(keep, np.maximum(alpha, solid.astype(np.float32)), 0.0)
    # Sample paint from inside the rim. The outer pixels are still mixed with
    # magenta even when the spill test looks almost clean.
    clean = solid & (spill < 16.0) & (dist > 140.0)
    clean = erode(clean, 2)
    if int(clean.sum()) < 800:
        clean = solid & (spill < 16.0)
    borrowed = bleed_color(recovered, clean, steps=20)
    color = recovered.copy()
    color[spill >= 12.0] = borrowed[spill >= 12.0]
    holes = solid & (spill >= 12.0)
    color[holes] = borrowed[holes]
    alpha = np.maximum(alpha, solid.astype(np.float32))

    ys, xs = np.nonzero(alpha > 0.04)
    if len(xs) == 0:
        raise SystemExit("empty hat")
    pad = 14
    top = max(int(ys.min()) - pad, 0)
    left = max(int(xs.min()) - pad, 0)
    bottom = min(int(ys.max()) + pad + 1, rgb.shape[0])
    right = min(int(xs.max()) + pad + 1, rgb.shape[1])
    color = color[top:bottom, left:right]
    alpha = alpha[top:bottom, left:right]

    # Wider than tall. Seat the cuff near the bottom of the square, like the
    # party hats, and leave the spare transparent space above the tip.
    side = max(color.shape[0], color.shape[1])
    canvas = np.zeros((side, side, 4), dtype=np.float32)
    y = side - color.shape[0]
    x = (side - color.shape[1]) // 2
    canvas[y : y + color.shape[0], x : x + color.shape[1], :3] = color
    canvas[y : y + color.shape[0], x : x + color.shape[1], 3] = alpha * 255.0

    # Premultiply so Lanczos does not blend the old magenta back into the edge.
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
    rest, residual = unmix(straight[:, :, :3])
    straight[:, :, :3][residual >= 12.0] = rest[residual >= 12.0]
    straight[:, :, 3][straight[:, :, 3] < 4] = 0
    straight[:, :, :3][straight[:, :, 3] < 4] = 0
    return Image.fromarray(np.clip(straight, 0, 255).astype(np.uint8), mode="RGBA")


def pink_count(img: Image.Image) -> int:
    arr = np.asarray(img)
    red = arr[:, :, 0].astype(np.int16)
    green = arr[:, :, 1].astype(np.int16)
    blue = arr[:, :, 2].astype(np.int16)
    alpha = arr[:, :, 3]
    spill = np.minimum(red, blue) - green
    pink = (alpha > 16) & (spill > 22) & (red > 140) & (blue > 120) & (green < 200)
    return int(pink.sum())


def composite(img: Image.Image, rgb: tuple[int, int, int], size: int | None = None) -> Image.Image:
    hat = img if size is None else img.resize((size, size), Image.Resampling.LANCZOS)
    tile = Image.new("RGBA", hat.size, rgb + (255,))
    tile.alpha_composite(hat)
    return tile.convert("RGB")


def zoom_edge(img: Image.Image, box: tuple[int, int, int, int], bg: tuple[int, int, int], scale: int = 6) -> Image.Image:
    crop = img.crop(box)
    grown = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.NEAREST)
    tile = Image.new("RGBA", grown.size, bg + (255,))
    tile.alpha_composite(grown)
    return tile.convert("RGB")


def nameplate(img: Image.Image, who: str, font: ImageFont.ImageFont) -> Image.Image:
    """A Classic-style plate with the hat at the addon's default scale."""
    hat_px = (NAME_HEIGHT / VISIBLE) * DEFAULT_SCALE
    bar_w, bar_h = 132, 12
    width, height = 210, 48
    plate = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(plate)
    bar_x, bar_y = 46, 28
    draw.text((bar_x, 8), who, font=font, fill=(255, 209, 64, 255))
    draw.rounded_rectangle((bar_x - 1, bar_y - 1, bar_x + bar_w + 1, bar_y + bar_h + 1), radius=1, fill=(0, 0, 0, 255))
    draw.rectangle((bar_x, bar_y, bar_x + bar_w, bar_y + bar_h), fill=(24, 24, 24, 255))
    draw.rectangle((bar_x, bar_y, bar_x + int(bar_w * 0.82), bar_y + bar_h), fill=(38, 168, 46, 255))
    size = max(8, int(round(hat_px)))
    hat = img.resize((size, size), Image.Resampling.LANCZOS)
    x = int(round(bar_x + size * TILT_NUDGE - size * 0.15))
    y = int(round(bar_y - size + size * BOTTOM_INSET))
    plate.alpha_composite(hat, (x, y))
    return plate


def build_preview(hats: dict[str, Image.Image], path: str) -> None:
    names = [name for name, _, _ in HATS]
    dark = (0x20, 0x20, 0x20)
    light = (0xD0, 0xD0, 0xD0)
    cyan = (0, 229, 229)
    gap = 16
    shown = 256  # 128 texture, drawn 2x so the sheet is readable
    zoom = 40
    zoom_scale = 5
    zoom_px = zoom * zoom_scale
    small = ImageFont.truetype("/usr/share/fonts/truetype/macos/Inter-Regular.ttf", 15)
    labels = ("Red", "Green", "Striped", "Gold")
    plates = [nameplate(hats[name], label, small) for name, label in zip(names, labels)]
    mag = 4
    big_w = plates[0].width * mag
    big_h = plates[0].height * mag
    col_w = shown * 2 + gap
    width = gap + len(names) * (col_w + gap)
    width = max(width, gap + 2 * (big_w + gap))
    tex_h = 22 + shown
    zoom_h = 22 + zoom_px
    plate_h = 22 + plates[0].height + 8 + 2 * (big_h + gap)
    height = gap + tex_h + gap + zoom_h + gap + plate_h + gap
    sheet = Image.new("RGB", (width, height), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)

    y = gap
    draw.text((gap, y), "128 textures, shown 2x. Left #202020, right #d0d0d0.", fill=(230, 230, 230), font=small)
    y += 22
    for col, name in enumerate(names):
        x = gap + col * (col_w + gap)
        draw.text((x, y - 2), name.replace("xmas_", ""), fill=(240, 220, 170), font=small)
        sheet.paste(composite(hats[name], dark, shown), (x, y + 18))
        sheet.paste(composite(hats[name], light, shown), (x + shown + gap, y + 18))

    y += shown + gap
    draw.text((gap, y), "Nearest zoom of the tip and the cuff on cyan. Magenta fringe would show up pink.", fill=(230, 230, 230), font=small)
    y += 22
    for col, name in enumerate(names):
        hat = hats[name]
        opaque = np.asarray(hat)[:, :, 3] > 20
        ys, xs = np.nonzero(opaque)
        tip = (int(xs.min()), int(ys.min()), int(xs.min()) + zoom, int(ys.min()) + zoom)
        # The white pom sits on the left, lower than the cloth tip.
        white = opaque & (np.asarray(hat)[:, :, :3].min(axis=2) > 170)
        wy, wx = np.nonzero(white)
        if len(wx):
            pom_i = int(wx.argmin())
            px, py = int(wx[pom_i]), int(wy[pom_i])
            pom = (max(px - 6, 0), max(py - 8, 0), max(px - 6, 0) + zoom, max(py - 8, 0) + zoom)
            pom = (min(pom[0], OUT - zoom), min(pom[1], OUT - zoom), min(pom[0], OUT - zoom) + zoom, min(pom[1], OUT - zoom) + zoom)
        else:
            pom = tip
        cuff_y = max(int(ys.max()) - zoom + 1, 0)
        cuff_x = int(np.clip(int(xs.mean()) - zoom // 2, 0, OUT - zoom))
        cuff = (cuff_x, cuff_y, cuff_x + zoom, cuff_y + zoom)
        x = gap + col * (col_w + gap)
        sheet.paste(zoom_edge(hat, pom, cyan, zoom_scale), (x, y))
        sheet.paste(zoom_edge(hat, cuff, cyan, zoom_scale), (x + zoom_px + gap, y))

    y += zoom_px + gap
    draw.text((gap, y), "Nameplate at default scale 0.75 (hat about 12px), then those same pixels at 4x.", fill=(230, 230, 230), font=small)
    y += 22
    x = gap
    for plate in plates:
        sheet.paste(plate, (x, y), plate)
        x += plate.width + gap
    y += plates[0].height + 8
    for i, plate in enumerate(plates):
        big = plate.resize((big_w, big_h), Image.Resampling.NEAREST)
        col = i % 2
        row = i // 2
        sheet.paste(big, (gap + col * (big_w + gap), y + row * (big_h + gap)), big)
    sheet.save(path, "PNG")


def main() -> None:
    if not os.path.isfile(SHEET):
        raise SystemExit(f"missing {SHEET}")
    sheet = Image.open(SHEET).convert("RGB")
    if sheet.size != (1024, 1024):
        raise SystemExit(f"expected 1024x1024, got {sheet.size}")
    rgb = np.asarray(sheet)
    dist = magenta_distance(rgb)
    height, width = dist.shape
    os.makedirs(MEDIA, exist_ok=True)
    hats: dict[str, Image.Image] = {}
    for name, row, col in HATS:
        y0, y1 = row * height // 2, (row + 1) * height // 2
        x0, x1 = col * width // 2, (col + 1) * width // 2
        hat = extract_quadrant(rgb[y0:y1, x0:x1], dist[y0:y1, x0:x1])
        if hat.size != (OUT, OUT):
            raise SystemExit(f"{name} is {hat.size}")
        pink = pink_count(hat)
        if pink:
            raise SystemExit(f"{name} still has {pink} pink fringe pixels")
        alpha = np.asarray(hat)[:, :, 3]
        if alpha[0].any() or alpha[:, 0].any() or alpha[:, -1].any():
            raise SystemExit(f"{name} touches the canvas edge")
        save_tga(hat, os.path.join(MEDIA, name + ".tga"))
        hats[name] = hat
        opaque = alpha > 16
        ys, xs = np.nonzero(opaque)
        print(
            f"{name}: opaque {opaque.mean():.2f} "
            f"bbox {xs.min()},{ys.min()}-{xs.max()},{ys.max()} pink {pink}"
        )
    preview = "/tmp/xmas_key_preview.png"
    build_preview(hats, preview)
    print(f"wrote {preview}")


if __name__ == "__main__":
    main()
