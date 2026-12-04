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


def components(mask: np.ndarray) -> list[np.ndarray]:
    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    found: list[np.ndarray] = []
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
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = cy + dy, cx + dx
                if ny < 0 or nx < 0 or ny >= height or nx >= width:
                    continue
                if seen[ny, nx] or not mask[ny, nx]:
                    continue
                seen[ny, nx] = True
                queue.append((ny, nx))
        blob = np.zeros_like(mask)
        for cy, cx in cells:
            blob[cy, cx] = True
        found.append(blob)
    found.sort(key=lambda blob: int(blob.sum()), reverse=True)
    return found


def dilate_square(mask: np.ndarray, radius: int) -> np.ndarray:
    if radius <= 0:
        return mask
    from numpy.lib.stride_tricks import sliding_window_view

    values = mask.astype(np.uint8)
    wide = np.pad(values, ((0, 0), (radius, radius)), constant_values=0)
    horizontal = sliding_window_view(wide, radius * 2 + 1, axis=1).max(axis=-1)
    tall = np.pad(horizontal, ((radius, radius), (0, 0)), constant_values=0)
    vertical = sliding_window_view(tall, radius * 2 + 1, axis=0).max(axis=-1)
    return vertical.astype(bool)


def erode_square(mask: np.ndarray, radius: int) -> np.ndarray:
    return ~dilate_square(~mask, radius)


def binary_close(mask: np.ndarray, radius: int) -> np.ndarray:
    """Bridge the pom to the cap and seal notches in the shadowed edge."""
    if radius <= 0:
        return mask
    return erode_square(dilate_square(mask, radius), radius)


def fill_holes(mask: np.ndarray) -> np.ndarray:
    """Anything not reachable from the border is inside the hat, shadow included."""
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
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = y + dy, x + dx
            if ny < 0 or nx < 0 or ny >= height or nx >= width:
                continue
            if mask[ny, nx] or outside[ny, nx]:
                continue
            outside[ny, nx] = True
            queue.append((ny, nx))
    return ~outside


def smooth_mask(mask: np.ndarray, radius: float, threshold: int = 128) -> np.ndarray:
    blurred = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    blurred = blurred.filter(ImageFilter.GaussianBlur(radius))
    return np.asarray(blurred) > threshold


def channel_stats(rgb: np.ndarray):
    red = rgb[:, :, 0].astype(np.int16)
    green = rgb[:, :, 1].astype(np.int16)
    blue = rgb[:, :, 2].astype(np.int16)
    mx = np.maximum(np.maximum(red, green), blue)
    mn = np.minimum(np.minimum(red, green), blue)
    sat = (mx.astype(np.float32) - mn) / np.maximum(mx, 1)
    return red, green, blue, mx, mn, sat


def hue_sat_val(rgb: np.ndarray):
    """Hue in degrees, saturation and value in 0..1."""
    col = rgb.astype(np.float32) / 255.0
    mx = col.max(axis=2)
    mn = col.min(axis=2)
    delta = mx - mn
    sat = np.divide(delta, mx, out=np.zeros_like(mx), where=mx > 1e-6)
    hue = np.zeros_like(mx)
    # Which channel is max decides the hue sector.
    r, g, b = col[:, :, 0], col[:, :, 1], col[:, :, 2]
    mask = delta > 1e-6
    red_max = mask & (mx == r)
    green_max = mask & (mx == g) & ~red_max
    blue_max = mask & ~red_max & ~green_max
    hue[red_max] = ((g[red_max] - b[red_max]) / delta[red_max]) % 6
    hue[green_max] = ((b[green_max] - r[green_max]) / delta[green_max]) + 2
    hue[blue_max] = ((r[blue_max] - g[blue_max]) / delta[blue_max]) + 4
    hue = hue * 60.0
    return hue, sat, mx


def dominant_hues(hue: np.ndarray, sat: np.ndarray, val: np.ndarray, mask: np.ndarray) -> list[float]:
    confident = mask & (sat > 0.45) & (val > 0.25)
    samples = hue[confident]
    if samples.size < 30:
        return []
    bins = np.floor(samples / 15.0).astype(np.int32) % 24
    counts = np.bincount(bins, minlength=24)
    peaks: list[float] = []
    for index, count in enumerate(counts):
        if count < counts.max() * 0.22:
            continue
        if count >= counts[(index - 1) % 24] and count >= counts[(index + 1) % 24]:
            peaks.append(index * 15.0 + 7.5)
    if not peaks:
        peaks.append(int(counts.argmax()) * 15.0 + 7.5)
    return peaks


def hue_close(hue: np.ndarray, peak: float, limit: float) -> np.ndarray:
    delta = np.abs(hue - peak)
    delta = np.minimum(delta, 360.0 - delta)
    return delta < limit


def hat_mask(rgb: np.ndarray, scale: int = 1) -> np.ndarray:
    """Filled silhouette of the hat, not a per-pixel cut of the dark folds.

    Saturated cloth and bright fur seed the mask. The drooping tip and the pom
    are separate blobs when a shadow splits them, so nearby hat blobs are
    unioned in. A close then bridges the remaining notch and hole-fill keeps
    every interior shadow.
    """
    height = rgb.shape[0]
    red, green, blue, mx, mn, sat = channel_stats(rgb)
    # Neon name under the cuff. The green cap itself is darker than this.
    name = (green > 160) & (green > red + 40) & (green > blue + 40) & (red < 140)
    white = (mn > 148) & (mx > 168) & ((mx - mn) < 48) & ~name
    # Shaded side of the pom is gray, not bright white.
    pale = (mn > 95) & (mx > 115) & ((mx - mn) < 40) & ~name
    cloth = (sat > 0.30) & (mx > 52) & ~name
    seed = (white | cloth) & ~name
    blobs = components(seed)
    if not blobs:
        raise SystemExit("no hat pixels")
    # The body owns the white cuff. Foliage has no fur.
    kept = max(blobs, key=lambda blob: int((blob & white).sum()))
    body_ys, body_xs = np.nonzero(kept)
    # The drooping tip and pom stay near the body. Distant red/green does not.
    margin = int(round(36 * scale))
    window = np.zeros_like(kept)
    window[
        max(int(body_ys.min()) - margin, 0) : min(int(body_ys.max()) + margin, kept.shape[0]),
        max(int(body_xs.min()) - margin, 0) : min(int(body_xs.max()) + margin, kept.shape[1]),
    ] = True
    reach = dilate_square(kept, int(round(18 * scale))) & window
    speck = int(10 * scale * scale)
    for blob in blobs:
        area = int(blob.sum())
        if area < speck:
            continue
        overlap = int((blob & reach).sum())
        # A hat part lies mostly inside the reach. A foliage mass only clips the edge.
        if overlap > area * 0.45 and area < int(2500 * scale * scale):
            kept |= blob
    # Grow the pom into its gray shaded half, without swallowing the jungle.
    pom_reach = dilate_square(kept & white, int(round(5 * scale)))
    kept |= pale & pom_reach & ~cloth
    # Bridge the shadow bay, then fill anything the outline encloses.
    kept = binary_close(kept, int(round(11 * scale)))
    kept = fill_holes(kept)
    white_ys = np.nonzero(white & kept)[0]
    if len(white_ys):
        cut = min(int(white_ys.max()) + int(round(4 * scale)), height)
        below = np.zeros_like(kept)
        below[cut:, :] = True
        # Fur tufts may hang past the cut. The green name may not.
        kept[below & ~white & ~pale] = False
    # Round off stair-steps, then keep the hat and drop anything that broke off.
    kept = smooth_mask(kept, radius=1.7 * scale, threshold=128)
    kept = largest_component(kept)
    kept = fill_holes(kept)
    # A hard smooth can nip the pom. Put back any white blob still touching it.
    pom_near = dilate_square(kept, int(round(6 * scale)))
    for blob in components(white & ~name):
        if int(blob.sum()) < speck:
            continue
        if np.any(blob & pom_near):
            kept |= blob
    kept = fill_holes(kept)
    kept = drop_below_cuff(kept, white, scale)
    # The bay under the droop is open at the bottom, so close() leaves it.
    kept = fill_horizontal_gaps(kept, int(round(26 * scale)))
    kept = fill_holes(kept)
    kept = smooth_mask(kept, radius=1.3 * scale, threshold=128)
    kept = largest_component(kept)
    kept = fill_holes(kept)
    return kept


def fill_horizontal_gaps(mask: np.ndarray, max_gap: int) -> np.ndarray:
    """Close a concavity that opens sideways, which a hole-fill cannot see.

    The shadow between the drooping tip and the cuff is background all the way
    to the outside, so it is not an enclosed hole. Filling short gaps along a
    row bridges that bay without joining the hat to distant foliage.
    """
    out = mask.copy()
    for y in range(mask.shape[0]):
        xs = np.nonzero(mask[y])[0]
        for left, right in zip(xs[:-1], xs[1:]):
            gap = int(right - left - 1)
            if 0 < gap <= max_gap:
                out[y, left + 1 : right] = True
    return out


def drop_below_cuff(mask: np.ndarray, white: np.ndarray, scale: int) -> np.ndarray:
    """Drop cloth that hangs under the cuff. The pom is the higher white blob."""
    blobs = [blob for blob in components(white & mask) if int(blob.sum()) > 24 * scale * scale]
    if not blobs:
        return mask
    cuff = max(blobs, key=lambda blob: float(np.nonzero(blob)[0].mean()))
    cut = int(np.nonzero(cuff)[0].max()) + int(round(3 * scale))
    if cut >= mask.shape[0]:
        return mask
    out = mask.copy()
    # Fur tufts may cross the cut. Other pixels under the cuff are the name or a drip.
    out[cut:] = white[cut:] & mask[cut:]
    return out


def repair_colors(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Keep interior shadows, but don't leave them so crushed they read as holes.

    Pixels with no real hue (near-black jungle) take the nearest cloth color.
    Dark cloth is then lifted, preserving its hue, until it is visibly cloth.
    Shaded fur is lifted toward white so the pom stays a full round ball.
    """
    color = rgb.astype(np.float32).copy()
    hue, sat, val = hue_sat_val(np.clip(color, 0, 255).astype(np.uint8))
    peaks = dominant_hues(hue, sat, val, mask)
    match = np.zeros(mask.shape, dtype=bool)
    for peak in peaks:
        match |= hue_close(hue, peak, 28.0)
    good = mask & match & (sat > 0.40) & (val > 0.28)
    if int(good.sum()) < 40:
        return rgb
    dist = np.full(mask.shape, 9999, np.int16)
    borrowed = np.zeros_like(color)
    queue: deque[tuple[int, int]] = deque()
    ys, xs = np.nonzero(good)
    for y, x in zip(ys.tolist(), xs.tolist()):
        dist[y, x] = 0
        borrowed[y, x] = color[y, x]
        queue.append((y, x))
    height, width = mask.shape
    while queue:
        y, x = queue.popleft()
        step = int(dist[y, x]) + 1
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = y + dy, x + dx
            if ny < 0 or nx < 0 or ny >= height or nx >= width:
                continue
            if not mask[ny, nx] or dist[ny, nx] <= step:
                continue
            dist[ny, nx] = step
            borrowed[ny, nx] = borrowed[y, x]
            queue.append((ny, nx))
    # Near-black has no hue. Scaling it amplifies JPEG noise into bright specks.
    crushed = mask & (val < 0.12) & (dist < 80)
    color[crushed] = borrowed[crushed] * 0.80
    hue, sat, val = hue_sat_val(np.clip(color, 0, 255).astype(np.uint8))
    fur = mask & (sat < 0.20) & (val > 0.58)
    floor = 0.44
    dark = mask & ~fur & (val < floor)
    scale = floor / np.maximum(val, 1e-3)
    color[dark] *= scale[dark, None]
    # Shaded fur only, and only next to fur that is already bright. Cloth
    # highlights are low-saturation too, and must not be pulled to white.
    bright_fur = mask & (sat < 0.16) & (val > 0.72)
    fur_zone = dilate_square(bright_fur, 8) & mask
    fur_dark = fur_zone & (sat < 0.28) & (val < 0.78)
    target = np.array([234.0, 232.0, 228.0], dtype=np.float32)
    amount = np.clip((0.78 - val) / 0.78, 0, 1) * 0.7
    color[fur_dark] = color[fur_dark] * (1 - amount[fur_dark, None]) + target * amount[fur_dark, None]
    return np.clip(color, 0, 255).astype(np.uint8)


def feather(mask: np.ndarray, radius: float = 0.8) -> np.ndarray:
    hard = Image.fromarray((mask.astype(np.uint8) * 255), mode="L")
    # About one final pixel of softness. radius is in the working image's pixels.
    soft = hard.filter(ImageFilter.GaussianBlur(radius))
    alpha = np.asarray(soft).astype(np.float32)
    alpha = np.clip(alpha * 1.15, 0, 255)
    alpha[mask] = np.maximum(alpha[mask], 230)
    # Fully transparent well outside the hat.
    alpha[~mask & (alpha < 28)] = 0
    return alpha.astype(np.uint8)


def bleed_colors(rgb: np.ndarray, known: np.ndarray, steps: int) -> np.ndarray:
    """Spread trusted hat colors into neighboring pixels."""
    color = rgb.copy()
    trusted = known.copy()
    for _ in range(steps):
        for axis, shift in ((0, 1), (0, -1), (1, 1), (1, -1)):
            src_known = np.roll(trusted, shift, axis=axis)
            src_color = np.roll(color, shift, axis=axis)
            if axis == 0 and shift == 1:
                src_known[0, :] = False
            elif axis == 0 and shift == -1:
                src_known[-1, :] = False
            elif axis == 1 and shift == 1:
                src_known[:, 0] = False
            else:
                src_known[:, -1] = False
            take = ~trusted & src_known
            color[take] = src_color[take]
            trusted |= take
    return color


def inpaint_foreign(rgb: np.ndarray, mask: np.ndarray, scale: int) -> np.ndarray:
    """Replace jungle pixels inside the silhouette with the nearest hat color.

    Real cloth shadows share the cap hue, so they stay. Background that the
    close enclosed (and the mixed pixels on the outer pixel or two) do not,
    and those get the color of the nearest fur or cloth.
    """
    hue, sat, val = hue_sat_val(rgb)
    peaks = dominant_hues(hue, sat, val, mask)
    match = np.zeros(mask.shape, dtype=bool)
    for peak in peaks:
        match |= hue_close(hue, peak, 24.0)
    cloth = mask & match & (sat > 0.34)
    white = mask & (sat < 0.20) & (val > 0.58)
    # Don't sample the contaminated outer ring. Interior cloth and fur only.
    ring = max(2, int(round(1.6 * scale)))
    interior = erode_square(mask, ring)
    source = (cloth | white) & interior
    if int(source.sum()) < 80:
        source = (cloth | white) & mask
    if not source.any():
        source = mask
    # The notch can be ~20 source pixels deep, which is 80px at 4x.
    return bleed_colors(rgb, source, steps=int(36 * scale))


def defringe(rgb: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Replace background-colored edge pixels with the nearest hat color."""
    filled = rgb.copy()
    opaque = mask.copy()
    # A few dilation steps pull interior color into the feather ring.
    ys, xs = np.nonzero(mask)
    height, width = mask.shape
    for _ in range(12):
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
    # Padding is in the 4x working image. ~8 final pixels of margin.
    pad = 32
    l, t = max(int(xs.min()) - pad, 0), max(int(ys.min()) - pad, 0)
    r, b = min(int(xs.max()) + pad + 1, im.width), min(int(ys.max()) + pad + 1, im.height)
    crop = im.crop((l, t, r, b))
    side = max(crop.width, crop.height)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2), crop)
    # Lanczos downsample of a hard mask is about a 1px feather at 128.
    scaled = square.resize((OUT, OUT), Image.Resampling.LANCZOS)
    rgba = np.asarray(scaled).copy()
    soft = Image.fromarray(rgba[:, :, 3], mode="L").filter(ImageFilter.GaussianBlur(0.8))
    alpha = np.asarray(soft).astype(np.int16)
    alpha[rgba[:, :, 3] > 210] = 255
    alpha[alpha < 6] = 0
    rgba[:, :, 3] = np.clip(alpha, 0, 255).astype(np.uint8)
    return Image.fromarray(rgba, mode="RGBA")


def extract_one(src: Image.Image, box: tuple[int, int, int, int]) -> Image.Image:
    # Wide pad so a drooping tip that starts outside the marked box is included.
    pad = 96
    l = max(box[0] - pad, 0)
    t = max(box[1] - pad, 0)
    r = min(box[2] + pad, src.width)
    b = min(box[3] + pad, src.height)
    crop = src.crop((l, t, r, b)).convert("RGB")
    # Mask at 4x so the contour can be smoothed, then fit_square brings it to 128.
    scale = 4
    big = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.LANCZOS)
    rgb = np.asarray(big)
    mask = hat_mask(rgb, scale=scale)
    if mask.sum() < 40:
        raise SystemExit(f"segmentation failed for box {box}")
    if mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any():
        raise SystemExit(f"hat touches the crop edge for box {box}; widen the pad")
    color = inpaint_foreign(rgb, mask, scale)
    color = repair_colors(color, mask)
    color = defringe(color, mask)
    # Hard mask here. fit_square feathers about one pixel after the downsample.
    alpha = np.where(mask, 255, 0).astype(np.uint8)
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


def preview(hats: dict[str, Image.Image], originals: dict[str, Image.Image], path: str) -> None:
    names = list(BOXES_1024)
    cell = OUT
    gap = 12
    label = 16
    scale = 3
    # Each column: original crop, extract on dark, extract on light, at 3x.
    col_w = cell * scale
    width = gap + len(names) * (col_w * 3 + gap * 3)
    height = gap + label + col_w + gap
    sheet = Image.new("RGB", (width, height), (32, 32, 32))
    draw = ImageDraw.Draw(sheet)
    headers = ("mockup", "extract dark", "extract light")
    for col, name in enumerate(names):
        x0 = gap + col * (col_w * 3 + gap * 3)
        draw.text((x0, 4), name.replace("xmas_", ""), fill=(240, 230, 200))
        original = originals[name].resize((col_w, col_w), Image.Resampling.LANCZOS)
        sheet.paste(original, (x0, label))
        for i, bg in enumerate(((12, 22, 16), (236, 232, 220))):
            grown = hats[name].resize((col_w, col_w), Image.Resampling.LANCZOS)
            tile = Image.new("RGBA", grown.size, bg + (255,))
            tile.alpha_composite(grown)
            sheet.paste(tile.convert("RGB"), (x0 + (i + 1) * (col_w + gap), label))
        for i, text in enumerate(headers):
            draw.text((x0 + i * (col_w + gap), label + col_w + 2), text, fill=(180, 180, 180))
    # 1x strip under a second canvas stacked below via a taller image.
    strip_h = label + cell + 20
    full = Image.new("RGB", (sheet.width, sheet.height + strip_h), (32, 32, 32))
    full.paste(sheet, (0, 0))
    d2 = ImageDraw.Draw(full)
    y = sheet.height + 4
    d2.text((gap, y), "1x on dark then light", fill=(240, 230, 200))
    y += 16
    x = gap
    for name in names:
        for bg in ((12, 22, 16), (236, 232, 220)):
            tile = Image.new("RGBA", (cell, cell), bg + (255,))
            tile.alpha_composite(hats[name])
            full.paste(tile.convert("RGB"), (x, y))
            x += cell + 4
        x += 16
    full.save(path, "PNG")


def main() -> None:
    src = Image.open(find_mockup()).convert("RGB")
    sx = src.width / 1024.0
    sy = src.height / 576.0
    os.makedirs(MEDIA, exist_ok=True)
    hats: dict[str, Image.Image] = {}
    originals: dict[str, Image.Image] = {}
    for name, (x0, y0, x1, y1) in BOXES_1024.items():
        box = (int(round(x0 * sx)), int(round(y0 * sy)), int(round(x1 * sx)), int(round(y1 * sy)))
        originals[name] = src.crop(box)
        hat = extract_one(src, box)
        if hat.size != (OUT, OUT):
            raise SystemExit(f"{name} is {hat.size}")
        save_tga(hat, os.path.join(MEDIA, name + ".tga"))
        hats[name] = hat
        alpha = np.asarray(hat)[:, :, 3]
        print(f"{name}: box {box}, opaque {(alpha > 16).mean():.2f}")
    preview_path = "/tmp/xmas_extract_preview.png"
    preview(hats, originals, preview_path)
    print(f"wrote {preview_path}")


if __name__ == "__main__":
    main()
