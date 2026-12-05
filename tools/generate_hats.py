#!/usr/bin/env python3
"""Generate PartyHats textures.

Hand-painted, WoW-icon-style hats on a transparent power-of-two canvas.
Every hat is drawn upright, then tilted 30 degrees counterclockwise around
the same seat point so a single leader-overlay lines up with every pom.

Outputs (128x128, 32-bit TGA, straight alpha):

  party_red_gold, party_teal_white, party_purple_orange, party_green_yellow
  xmas_red_white, xmas_green_white, xmas_elf, xmas_gold_white
  leader_overlay, sparkle, confetti

Run from the repo root:

  python3 tools/generate_hats.py
"""

from __future__ import annotations

import math
import os
from typing import Iterable, Sequence

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEDIA = os.path.join(ROOT, "PartyHats", "media")

# Author large, downsample so the 128px game texture stays smooth.
CANVAS = 1200
OUT = 128
TILT = 30.0  # degrees counterclockwise; tip swings to the viewer's left

# Shared geometry. The pom sits on TIP; the hat rests on PIVOT.
TIP = (480, 168)
PIVOT = (480, 700)
BASE_L = (210, 760)
BASE_R = (790, 760)
BASE_Y = 760

OUTLINE = (58, 32, 24, 255)
RESAMPLE = Image.Resampling.BICUBIC
DOWNSAMPLE = Image.Resampling.LANCZOS

# Party cones: stripe, stripe, pom. Christmas: body, optional stripe, white trim.
SPECS = [
    {
        "file": "party_red_gold",
        "kind": "party",
        "c1": (198, 40, 36),
        "c2": (246, 196, 48),
        "pom": (214, 46, 40),
    },
    {
        "file": "party_teal_white",
        "kind": "party",
        "c1": (18, 148, 154),
        "c2": (248, 252, 252),
        "pom": (16, 132, 140),
    },
    {
        "file": "party_purple_orange",
        "kind": "party",
        "c1": (132, 48, 176),
        "c2": (242, 132, 34),
        "pom": (236, 118, 28),
    },
    {
        "file": "party_green_yellow",
        "kind": "party",
        "c1": (30, 148, 52),
        "c2": (250, 214, 46),
        "pom": (28, 138, 48),
    },
    {
        "file": "xmas_red_white",
        "kind": "santa",
        "body": (186, 28, 34),
    },
    {
        "file": "xmas_green_white",
        "kind": "santa",
        "body": (18, 124, 54),
    },
    {
        "file": "xmas_elf",
        "kind": "elf",
        "c1": (186, 28, 34),
        "c2": (20, 138, 48),
    },
    {
        "file": "xmas_gold_white",
        "kind": "santa",
        "body": (214, 154, 36),
        "sheen": (255, 226, 140),
    },
]


def clamp(v: int) -> int:
    return 0 if v < 0 else 255 if v > 255 else v


def mix(a: Sequence[int], b: Sequence[int], t: float) -> tuple[int, int, int]:
    return tuple(clamp(int(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def lighten(rgb: Sequence[int], t: float) -> tuple[int, int, int]:
    return mix(rgb, (255, 255, 255), t)


def darken(rgb: Sequence[int], t: float) -> tuple[int, int, int]:
    return mix(rgb, (42, 22, 16), t)


def bezier(p0, p1, p2, p3, n: int = 28) -> list[tuple[float, float]]:
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1.0 - t
        x = u**3 * p0[0] + 3 * u**2 * t * p1[0] + 3 * u * t**2 * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u**2 * t * p1[1] + 3 * u * t**2 * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def ribbon(centerline: Sequence[tuple[float, float]], widths: Sequence[float]) -> list[tuple[float, float]]:
    left = []
    right = []
    last = len(centerline) - 1
    for i, (x, y) in enumerate(centerline):
        if i == 0:
            dx = centerline[1][0] - x
            dy = centerline[1][1] - y
        elif i == last:
            dx = x - centerline[i - 1][0]
            dy = y - centerline[i - 1][1]
        else:
            dx = centerline[i + 1][0] - centerline[i - 1][0]
            dy = centerline[i + 1][1] - centerline[i - 1][1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        w = widths[i]
        left.append((x + nx * w, y + ny * w))
        right.append((x - nx * w, y - ny * w))
    return left + list(reversed(right))


def new_canvas() -> Image.Image:
    return Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))


def mask_canvas() -> Image.Image:
    return Image.new("L", (CANVAS, CANVAS), 0)


def poly_mask(points: Iterable[tuple[float, float]]) -> Image.Image:
    mask = mask_canvas()
    ImageDraw.Draw(mask).polygon(list(points), fill=255)
    return mask


def tint(mask: Image.Image, rgb: Sequence[int]) -> Image.Image:
    img = Image.new("RGBA", mask.size, (rgb[0], rgb[1], rgb[2], 255))
    img.putalpha(mask)
    return img


def cone_points() -> list[tuple[float, float]]:
    """Straight party cone with a slightly bowed brim."""
    pts = [TIP, BASE_L]
    steps = 10
    for i in range(1, steps):
        t = i / steps
        x = BASE_L[0] + (BASE_R[0] - BASE_L[0]) * t
        y = BASE_Y + math.sin(t * math.pi) * 22
        pts.append((x, y))
    pts.append(BASE_R)
    return pts


# End of the Christmas cone. Same base as the party hat; only the top third
# leaves the center line. The pom sits here, and the leader star is registered
# onto this point when the texture is fitted.
DROOP_TIP = (630, 205)


def quad(p0, p1, p2, n: int = 14) -> list[tuple[float, float]]:
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1.0 - t
        x = u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0]
        y = u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def santa_points() -> list[tuple[float, float]]:
    """Party-cone footprint with the top third bent to the right.

    The lower two thirds are the same taper as the striped cone. The bend is
    only above that, so the hat stays tall and pointed instead of a round blob.
    """
    y0, y1 = TIP[1], BASE_Y
    y_join = y0 + (y1 - y0) * 0.34
    t = (y_join - y0) / (y1 - y0)
    left_j = (TIP[0] + (BASE_L[0] - TIP[0]) * t + 10, y_join)
    right_j = (TIP[0] + (BASE_R[0] - TIP[0]) * t + 16, y_join)
    left_ctrl = ((left_j[0] + DROOP_TIP[0]) / 2 + 36, (left_j[1] + DROOP_TIP[1]) / 2 - 10)
    right_ctrl = ((right_j[0] + DROOP_TIP[0]) / 2 + 28, (right_j[1] + DROOP_TIP[1]) / 2 + 6)
    left_upper = quad(DROOP_TIP, left_ctrl, left_j)
    right_upper = quad(right_j, right_ctrl, DROOP_TIP)
    base = []
    steps = 10
    for i in range(steps + 1):
        u = i / steps
        x = BASE_L[0] + (BASE_R[0] - BASE_L[0]) * u
        y = BASE_Y + math.sin(u * math.pi) * 22
        base.append((x, y))
    return left_upper + base + right_upper


def integrated_cuff(cone_mask: Image.Image) -> Image.Image:
    """Slim white band cut from the cone's own base, not a separate oval."""
    band = mask_canvas()
    top = BASE_Y - 62
    ImageDraw.Draw(band).rectangle((0, top, CANVAS, CANVAS), fill=255)
    return ImageChops.multiply(cone_mask, band)


def stripe_mask(spacing: int = 78, thickness: int = 36, angle: float = -34.0) -> Image.Image:
    mask = mask_canvas()
    draw = ImageDraw.Draw(mask)
    rad = math.radians(angle)
    dx, dy = math.cos(rad), math.sin(rad)
    px, py = -dy, dx
    reach = CANVAS * 1.6
    for i in range(-40, 40):
        cx = CANVAS / 2 + px * spacing * i
        cy = CANVAS / 2 + py * spacing * i
        draw.line(
            [(cx - dx * reach, cy - dy * reach), (cx + dx * reach, cy + dy * reach)],
            fill=255,
            width=thickness,
        )
    return mask


def shade(body: Image.Image, mask: Image.Image, light: float = 0.42, dark: float = 0.38) -> Image.Image:
    """Upper-left light, lower-right shadow, masked to the cloth."""
    grad = Image.linear_gradient("L").resize((CANVAS, CANVAS))
    # linear_gradient is black at the top. Rotate so the bright side is upper-left.
    grad = grad.rotate(40, resample=RESAMPLE, expand=False)

    light_img = Image.new("RGBA", (CANVAS, CANVAS), (255, 255, 255, 0))
    light_a = grad.point(lambda p: int(p / 255 * light * 255))
    light_img.putalpha(ImageChops.multiply(light_a, mask))

    dark_img = Image.new("RGBA", (CANVAS, CANVAS), (48, 18, 16, 0))
    inv = ImageChops.invert(grad)
    dark_a = inv.point(lambda p: int(p / 255 * dark * 255))
    dark_img.putalpha(ImageChops.multiply(dark_a, mask))

    out = Image.alpha_composite(body, light_img)
    return Image.alpha_composite(out, dark_img)


def with_outline(mask: Image.Image, body: Image.Image, radius: int = 15) -> Image.Image:
    ring = mask.filter(ImageFilter.MaxFilter(radius))
    outlined = Image.alpha_composite(tint(ring, OUTLINE[:3]), body)
    return outlined


def draw_pom(
    base: Image.Image,
    color: Sequence[int],
    radius: float = 58,
    center: tuple[float, float] | None = None,
    simple: bool = False,
) -> Image.Image:
    overlay = new_canvas()
    draw = ImageDraw.Draw(overlay)
    cx, cy = center or TIP
    if simple:
        grow = 7
        draw.ellipse((cx - radius - grow, cy - radius - grow, cx + radius + grow, cy + radius + grow), fill=OUTLINE)
        draw.ellipse((cx - radius, cy - radius, cx + radius, cy + radius), fill=color + (255,))
        draw.ellipse(
            (cx - radius * 0.55, cy - radius * 0.62, cx - radius * 0.05, cy - radius * 0.12),
            fill=lighten(color, 0.55) + (255,),
        )
        return Image.alpha_composite(base, overlay)
    spots = [
        (0.00, 0.02, 1.00),
        (-0.46, 0.12, 0.70),
        (0.50, 0.08, 0.68),
        (-0.12, -0.50, 0.64),
        (0.22, -0.46, 0.60),
        (0.10, 0.52, 0.62),
        (-0.48, -0.28, 0.52),
        (0.46, -0.30, 0.50),
        (-0.22, 0.36, 0.48),
    ]
    for ox, oy, scale in spots:
        rr = radius * scale
        box = (cx + ox * radius - rr, cy + oy * radius - rr, cx + ox * radius + rr, cy + oy * radius + rr)
        grow = 8
        draw.ellipse((box[0] - grow, box[1] - grow, box[2] + grow, box[3] + grow), fill=OUTLINE)
    for ox, oy, scale in spots:
        rr = radius * scale * 0.86
        # Underside of each tuft is a little darker; the top tufts stay bright.
        col = darken(color, 0.18) if oy > 0.15 else lighten(color, 0.08)
        box = (cx + ox * radius - rr, cy + oy * radius - rr, cx + ox * radius + rr, cy + oy * radius + rr)
        draw.ellipse(box, fill=col + (255,))
    hr = radius * 0.28
    hx, hy = cx - radius * 0.22, cy - radius * 0.34
    draw.ellipse((hx, hy, hx + hr * 2, hy + hr * 1.7), fill=lighten(color, 0.62) + (255,))
    return Image.alpha_composite(base, overlay)


def cuff_mask(cx: float, cy: float, rx: float, ry: float) -> Image.Image:
    """A thick fur cuff. A few large tufts, one shared outline, readable when tiny."""
    mask = mask_canvas()
    draw = ImageDraw.Draw(mask)
    draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
    bumps = 5
    for i in range(bumps):
        t = i / (bumps - 1)
        x = (cx - rx + ry * 0.4) + t * (rx * 2 - ry * 0.8)
        rad = ry * 0.95
        draw.ellipse((x - rad, cy + ry * 0.15 - rad * 0.15, x + rad, cy + ry * 0.35 + rad), fill=255)
    soft = mask.filter(ImageFilter.GaussianBlur(2))
    return soft.point(lambda p: 255 if p > 80 else 0)


def draw_string(base: Image.Image) -> Image.Image:
    """Thin elastic under the brim. Thick enough to survive the downsample."""
    overlay = new_canvas()
    draw = ImageDraw.Draw(overlay)
    p0 = (BASE_L[0] + 36, BASE_Y - 8)
    p1 = (380, BASE_Y + 52)
    p2 = (620, BASE_Y + 52)
    p3 = (BASE_R[0] - 36, BASE_Y - 8)
    pts = bezier(p0, p1, p2, p3, 40)
    dark = (32, 20, 16, 255)
    mid = (110, 82, 64, 255)
    for x, y in pts:
        draw.ellipse((x - 13, y - 13, x + 13, y + 13), fill=dark)
    for x, y in pts:
        draw.ellipse((x - 6, y - 6, x + 6, y + 6), fill=mid)
    for x, y in (p0, p3):
        draw.ellipse((x - 16, y - 16, x + 16, y + 16), fill=OUTLINE)
        draw.ellipse((x - 9, y - 9, x + 9, y + 9), fill=mid)
    return Image.alpha_composite(base, overlay)


def paint_cloth(mask: Image.Image, c1: Sequence[int], c2: Sequence[int] | None, spacing: int, thickness: int) -> Image.Image:
    body = tint(mask, c1)
    if c2 is not None:
        stripes = ImageChops.multiply(mask, stripe_mask(spacing, thickness))
        body = Image.composite(tint(stripes, c2), body, stripes)
    return shade(body, mask)


def draw_spec(spec: dict) -> Image.Image:
    kind = spec["kind"]
    # Christmas hats use the party cone's base and taper. The top third bends
    # aside. The elf hat is that same cone with stripes.
    if kind in ("santa", "elf"):
        cloth_mask = poly_mask(santa_points())
        fur = integrated_cuff(cloth_mask)
        if kind == "elf":
            c1, c2 = spec["c1"], spec["c2"]
            spacing, thickness = 110, 52
        else:
            c1, c2 = spec["body"], None
            spacing, thickness = 110, 52
        outline_radius = 15
    else:
        cloth_mask = poly_mask(cone_points())
        fur = None
        c1 = spec["c1"]
        c2 = spec["c2"]
        spacing, thickness = 110, 52
        outline_radius = 27

    if fur is not None:
        # Keep the colored cloth out of the cuff so the fur reads as a band.
        cloth_mask = ImageChops.multiply(cloth_mask, ImageChops.invert(fur))
        silhouette = ImageChops.lighter(cloth_mask, fur)
    else:
        silhouette = cloth_mask

    cloth = paint_cloth(cloth_mask, c1, c2, spacing, thickness)
    if kind == "santa" and spec.get("sheen"):
        cloth = shade(cloth, cloth_mask, light=0.55, dark=0.20)
        streak = mask_canvas()
        ImageDraw.Draw(streak).polygon(
            [(430, 240), (590, 190), (650, 420), (470, 470)],
            fill=255,
        )
        streak = ImageChops.multiply(streak.filter(ImageFilter.GaussianBlur(16)), cloth_mask)
        shine = tint(streak, spec["sheen"])
        sr, sg, sb, sa = shine.split()
        shine = Image.merge("RGBA", (sr, sg, sb, sa.point(lambda p: int(p * 0.55))))
        cloth = Image.alpha_composite(cloth, shine)

    img = with_outline(silhouette, cloth, radius=outline_radius)
    if fur is not None:
        fur_img = shade(tint(fur, (250, 250, 252)), fur, light=0.18, dark=0.12)
        img = Image.alpha_composite(img, fur_img)
    if kind == "party":
        img = draw_string(img)
        img = draw_pom(img, spec["pom"], radius=86)
    else:
        img = draw_pom(img, (250, 252, 255), radius=52, center=DROOP_TIP, simple=True)
    return img


def star_points(cx: float, cy: float, outer: float, inner: float, n: int = 5) -> list[tuple[float, float]]:
    pts = []
    for i in range(n * 2):
        ang = -math.pi / 2 + i * math.pi / n
        r = outer if i % 2 == 0 else inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def draw_leader() -> Image.Image:
    """Small gold pom, a star, and a faint halo. Drawn on TIP before the shared tilt.

    The charm stays inside the pom so the crop does not slice the glow into a hard disc.
    """
    img = new_canvas()
    cx, cy = TIP
    glow = new_canvas()
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((cx - 78, cy - 78, cx + 78, cy + 78), fill=(255, 200, 70, 80))
    glow = glow.filter(ImageFilter.GaussianBlur(14))
    r, g, b, a = glow.split()
    glow = Image.merge("RGBA", (r, g, b, a.point(lambda p: int(p * 0.40))))
    img = Image.alpha_composite(img, glow)

    draw = ImageDraw.Draw(img)
    pr = 48
    draw.ellipse((cx - pr - 7, cy - pr - 7, cx + pr + 7, cy + pr + 7), fill=(120, 72, 16, 255))
    draw.ellipse((cx - pr, cy - pr, cx + pr, cy + pr), fill=(236, 176, 42, 255))
    draw.ellipse((cx - 18, cy - 26, cx + 10, cy - 2), fill=(255, 236, 170, 230))

    outer, inner = 34, 14
    draw.polygon(star_points(cx, cy - 2, outer + 6, inner + 3), fill=(110, 64, 12, 255))
    draw.polygon(star_points(cx, cy - 4, outer, inner), fill=(255, 204, 64, 255))
    draw.polygon(star_points(cx, cy - 8, outer * 0.48, inner * 0.42), fill=(255, 246, 210, 255))
    return img


def draw_sparkle() -> Image.Image:
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    c = size / 2
    # Soft disc, then a four-point star. White so the addon can tint it.
    draw.ellipse((c - 10, c - 10, c + 10, c + 10), fill=(255, 255, 255, 90))
    rays = [(0, -1), (1, 0), (0, 1), (-1, 0)]
    for dx, dy in rays:
        draw.polygon(
            [
                (c + dx * 30, c + dy * 30),
                (c + dy * 5, c - dx * 5),
                (c - dy * 5, c + dx * 5),
            ],
            fill=(255, 255, 255, 235),
        )
    draw.ellipse((c - 5, c - 5, c + 5, c + 5), fill=(255, 255, 255, 255))
    return img


def draw_confetti() -> Image.Image:
    """A small paper scrap. Tinted in-game with SetVertexColor."""
    size = 32
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((7, 4, 25, 27), radius=3, fill=(255, 255, 255, 255))
    draw.polygon([(16, 4), (25, 4), (25, 27), (16, 27)], fill=(236, 236, 236, 255))
    draw.rounded_rectangle((7, 4, 25, 27), radius=3, outline=(80, 60, 40, 180), width=1)
    return img


def rotate_point(x: float, y: float, angle: float) -> tuple[float, float]:
    """Forward map matching PIL Image.rotate (positive angle is CCW, y grows down)."""
    rad = math.radians(angle)
    cos, sin = math.cos(rad), math.sin(rad)
    dx, dy = x - PIVOT[0], y - PIVOT[1]
    # PIL samples with the inverse rotation, which moves content CCW on screen.
    return (PIVOT[0] + dx * cos + dy * sin, PIVOT[1] - dx * sin + dy * cos)


def tilt(img: Image.Image) -> Image.Image:
    return img.rotate(TILT, resample=RESAMPLE, expand=False, center=PIVOT, fillcolor=(0, 0, 0, 0))


def union_bbox(images: Iterable[Image.Image]) -> tuple[int, int, int, int]:
    boxes = [im.getbbox() for im in images if im.getbbox()]
    l = min(b[0] for b in boxes)
    t = min(b[1] for b in boxes)
    r = max(b[2] for b in boxes)
    b = max(b[3] for b in boxes)
    return l, t, r, b


def defringe(im: Image.Image) -> Image.Image:
    """Give transparent texels the outline color so resizing does not halo."""
    alpha = im.getchannel("A")
    solid = Image.new("RGBA", im.size, OUTLINE)
    flat = Image.composite(im, solid, alpha)
    blurred = flat.filter(ImageFilter.GaussianBlur(1.2))
    spread = Image.composite(flat, blurred, alpha.point(lambda p: 255 if p > 40 else 0))
    sr, sg, sb, _ = spread.split()
    return Image.merge("RGBA", (sr, sg, sb, alpha))


def pom_source(name: str) -> tuple[float, float]:
    for spec in SPECS:
        if spec["file"] == name and spec["kind"] != "party":
            return DROOP_TIP
    return TIP


def place_all(images: dict[str, Image.Image], overlay: Image.Image) -> tuple[dict[str, Image.Image], Image.Image, float]:
    """Fit every hat to 128 and park its pom on the same pixel as the leader star.

    Party and Christmas poms are different points before the tilt. Registering
    them here keeps one overlay correct for both silhouettes.
    """
    party = images["party_red_gold"]
    party_pom = rotate_point(*TIP, TILT)
    bb = party.getbbox()
    scale = 112.0 / (bb[3] - bb[1])
    mid_x = (bb[0] + bb[2]) / 2.0
    dest_x = 64 - (mid_x - party_pom[0]) * scale
    dest_y = 122 - (bb[3] - party_pom[1]) * scale
    dest = (dest_x, dest_y)

    def fit(im: Image.Image, pom: tuple[float, float]) -> Image.Image:
        rp = rotate_point(*pom, TILT)
        clean = defringe(im)
        # output -> input
        inv = 1.0 / scale
        matrix = (inv, 0, rp[0] - dest[0] * inv, 0, inv, rp[1] - dest[1] * inv)
        return clean.transform((OUT, OUT), Image.Transform.AFFINE, matrix, resample=RESAMPLE, fillcolor=(0, 0, 0, 0))

    small = {name: fit(im, pom_source(name)) for name, im in images.items()}
    small_overlay = fit(overlay, TIP)
    sample_bb = small["party_red_gold"].getbbox()
    fraction = (sample_bb[3] - sample_bb[1]) / OUT
    return small, small_overlay, fraction


def save_tga(img: Image.Image, path: str) -> None:
    img.save(path, format="TGA")
    with open(path, "rb") as handle:
        header = handle.read(18)
    # Image descriptor bits 5-4 are the origin. 0 means bottom-left, which WoW expects.
    origin = (header[17] >> 4) & 0x03
    if origin != 0:
        raise SystemExit(f"{path} TGA origin is {origin}, expected bottom-left (0)")
    if header[2] != 2 or header[16] != 32:
        raise SystemExit(f"{path} is not an uncompressed 32-bit TGA")


def contact_sheet(hats: dict[str, Image.Image], overlay: Image.Image, fraction: float) -> Image.Image:
    """Preview on a dark ground, plus a fake nameplate at the default scale."""
    cell = 150
    label_h = 18
    cols = 4
    rows = 3
    sheet = Image.new("RGBA", (cols * cell, rows * (cell + label_h) + 80), (18, 28, 22, 255))
    draw = ImageDraw.Draw(sheet)
    names = [spec["file"] for spec in SPECS if spec["file"] in hats]

    def paste_hat(name: str, col: int, row: int, with_leader: bool) -> None:
        x = col * cell + (cell - OUT) // 2
        y = row * (cell + label_h) + 8
        checker = Image.new("RGBA", (OUT, OUT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(checker)
        for gy in range(0, OUT, 8):
            for gx in range(0, OUT, 8):
                if (gx // 8 + gy // 8) % 2 == 0:
                    cd.rectangle((gx, gy, gx + 8, gy + 8), fill=(40, 56, 44, 255))
                else:
                    cd.rectangle((gx, gy, gx + 8, gy + 8), fill=(24, 36, 28, 255))
        composed = Image.alpha_composite(checker, hats[name])
        if with_leader:
            composed = Image.alpha_composite(composed, overlay)
        sheet.alpha_composite(composed, (x, y))
        draw.text((col * cell + 8, y + OUT + 2), name.replace("_", " "), fill=(236, 228, 200, 255))

    for i, name in enumerate(names):
        paste_hat(name, i % cols, i // cols, with_leader=False)
    # Leader treatment on one cone and one Santa hat.
    if "party_red_gold" in hats:
        paste_hat("party_red_gold", 0, 2, with_leader=True)
    if "xmas_red_white" in hats:
        paste_hat("xmas_red_white", 1, 2, with_leader=True)
    draw.text((8, 2 * (cell + label_h) + 8 + OUT + 2), "leader on red/gold", fill=(255, 214, 96, 255))
    draw.text((cell + 8, 2 * (cell + label_h) + 8 + OUT + 2), "leader on santa", fill=(255, 214, 96, 255))

    # Default-scale hats perched on the left edge of a fake nameplate.
    y0 = rows * (cell + label_h) + 8
    name_h = 16
    frame = max(8, int(round(name_h * 0.75 / fraction)))
    draw.text((8, y0), f"default scale 0.75, name {name_h}px, frame {frame}px, fill {fraction:.2f}", fill=(220, 210, 180, 255))
    for i, name in enumerate(n for n in ("party_red_gold", "party_teal_white", "xmas_red_white", "xmas_elf") if n in hats):
        bx = 16 + i * 180
        by = y0 + 28
        draw.rounded_rectangle((bx, by, bx + 150, by + 22), radius=3, fill=(12, 12, 12, 255), outline=(40, 80, 30, 255))
        draw.text((bx + 28, by + 6), "Party member", fill=(80, 220, 80, 255))
        small = hats[name].resize((frame, frame), DOWNSAMPLE)
        sheet.alpha_composite(small, (bx - frame // 2, by - frame + 4))
    return sheet


def verify_tilt() -> None:
    """The tip marker must land left of the pivot after a positive rotation."""
    probe = new_canvas()
    ImageDraw.Draw(probe).ellipse((TIP[0] - 6, TIP[1] - 6, TIP[0] + 6, TIP[1] + 6), fill=(255, 0, 0, 255))
    moved = tilt(probe)
    bb = moved.getbbox()
    if bb is None:
        raise SystemExit("tilt check failed: tip was clipped")
    cx = (bb[0] + bb[2]) / 2
    if cx >= PIVOT[0]:
        raise SystemExit(f"tilt went the wrong way: tip x {cx:.1f} is not left of {PIVOT[0]}")
    print(f"tilt check: tip moved to x={cx:.1f} (pivot {PIVOT[0]}), {TILT:.0f} deg CCW")


def main() -> None:
    os.makedirs(MEDIA, exist_ok=True)
    verify_tilt()
    # Christmas hats are keyed from tools/xmas_hats_sheet.jpg by tools/key_xmas_hats.py.
    hats = {spec["file"]: draw_spec(spec) for spec in SPECS if not spec["file"].startswith("xmas_")}
    overlay = draw_leader()
    tilted = {name: tilt(im) for name, im in hats.items()}
    small, small_overlay, fraction = place_all(tilted, tilt(overlay))

    for name, img in small.items():
        if img.size != (OUT, OUT):
            raise SystemExit(f"{name} is {img.size}, expected {OUT}x{OUT}")
        bb = img.getbbox()
        fill = (bb[3] - bb[1]) / OUT
        print(f"{name}: opaque height {fill:.3f} of the frame, bottom gap {OUT - bb[3]}px")
        save_tga(img, os.path.join(MEDIA, name + ".tga"))

    save_tga(small_overlay, os.path.join(MEDIA, "leader_overlay.tga"))
    save_tga(draw_sparkle(), os.path.join(MEDIA, "sparkle.tga"))
    save_tga(draw_confetti(), os.path.join(MEDIA, "confetti.tga"))
    print(f"visible-height fraction (use in PartyHats.lua): {fraction:.3f}")

    preview = contact_sheet(small, small_overlay, fraction)
    preview_path = "/tmp/partyhats_preview.png"
    preview.convert("RGB").save(preview_path, "PNG")
    print(f"wrote textures to {MEDIA}")
    print(f"wrote {preview_path}")


if __name__ == "__main__":
    main()
