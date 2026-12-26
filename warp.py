"""Warp the unpainted text once, keeping outlines and shadows in output space."""

from math import ceil

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates, spline_filter


_SQUARE = [[0, 0], [1, 0], [1, 1], [0, 1]]
_MAX_PIXELS = 6_000_000
_MAX_SIDE = 32768


def normalize_warp(raw: dict | None) -> dict:
    """Validate normalized screen coordinates and discard inactive transforms."""
    if raw is None:
        return {}
    if not isinstance(raw, dict) or raw.keys() - {"corners", "arc", "wave", "waves", "shear"}:
        raise ValueError("请检查文字变形的参数格式。")

    amounts = {}
    for key, label in (("arc", "弧度"), ("wave", "波幅"), ("shear", "倾斜")):
        value = raw.get(key, 0)
        if type(value) not in (int, float) or not -1 <= value <= 1:
            raise ValueError(f"文字变形的{label}应在 -1 到 1 之间。")
        amounts[key] = value
    waves = raw.get("waves", 2)
    if type(waves) is not int or not 1 <= waves <= 6:
        raise ValueError("文字变形的波数应为 1 到 6 的整数。")

    corners = raw.get("corners", _SQUARE)
    if not isinstance(corners, list) or len(corners) != 4:
        raise ValueError("文字变形需要左上、右上、右下、左下四个角点。")
    for point in corners:
        if (not isinstance(point, list) or len(point) != 2
                or not all(type(v) in (float, int) and -.5 <= v <= 1.5 for v in point)):
            raise ValueError("文字变形的每个角点需要两个 -0.5 到 1.5 之间的坐标。")
    for i, (x, y) in enumerate(corners):
        ax, ay = corners[i - 2]
        bx, by = corners[i - 1]
        if (bx - ax) * (y - by) - (by - ay) * (x - bx) < .0001:
            raise ValueError("文字变形的四角须顺时针围成凸四边形，请避免交叉、重叠或共线。")
    if corners == _SQUARE and not any(amounts.values()):
        return {}
    return dict(corners=[p.copy() for p in corners], waves=waves, **amounts)


def _inverse(corners):
    """Map the destination quadrilateral back to a unit square."""
    # In homogeneous coordinates TL + BR = TR + BL. Solve for the three
    # relative weights, then use the weighted edges as the two basis vectors.
    tl, tr, br, bl = np.column_stack((corners, np.ones(4)))
    right, _, left = np.linalg.solve(np.column_stack((tr, -br, bl)), tl)
    return np.linalg.inv(np.column_stack((right * tr - tl, left * bl - tl, tl)))


def _sample(source, inverse, x, y):
    (a, b, c), (d, e, f), (g, h, i) = inverse
    z = g*x + h*y + i
    # A perspective horizon may cross the *bounding box* outside the quad.
    inside = z > 0
    z[~inside] = 1
    u, v = (a*x + b*y + c) / z, (d*x + e*y + f) / z
    inside &= (0 <= u) & (u < 1) & (0 <= v) & (v < 1)
    # Coordinates refer to outer edges. The first pixel centre lies at 0.5.
    coords = (v * source.shape[0] - .5, u * source.shape[1] - .5)
    samples = map_coordinates(source, coords, order=1, mode="nearest")
    samples[~inside] = 0
    return samples


def _scale(width, height):
    return min(1, _MAX_SIDE / max(width, height), (_MAX_PIXELS / (width * height)) ** .5)


def _prefilter(mask, corners, density, slope):
    # When both opposite edges shrink severely, even the supersample grid
    # can skip entire strokes. Low-pass those axes before projection.
    dx, dy = np.abs(corners - np.roll(corners, -1, axis=0)).T
    spans = (dx * (1 + slope) + dy) * density
    limits = max(spans[0], spans[2]), max(spans[1], spans[3])
    scale = _scale(*mask.size)
    size = tuple(max(1, min(round(n * scale), ceil(limit))) for n, limit in zip(mask.size, limits))
    if size != mask.size:
        mask = mask.resize(size, Image.Resampling.BILINEAR, reducing_gap=3)
    # Averaging bilinear samples over one pixel produces a quadratic B-spline.
    # Prefilter once so a tiny warp preserves fine strokes at their original
    # sharpness. Keep signed values until after coverage has been averaged.
    return spline_filter(np.asarray(mask), order=2, output=np.float32, mode="reflect")


def warp_glyph(mask: Image.Image, warp: dict | None) -> Image.Image:
    """Apply perspective, rightward slant, upward arch and sine waves in that order."""
    warp = normalize_warp(warp)
    if not warp or not mask.getbbox():
        return mask

    unit = min(mask.size)
    corners = np.array(warp["corners"], dtype=float)
    corners[:, 0] += warp["shear"] * unit / mask.width * (.5 - corners[:, 1])
    corners *= mask.size
    inverse = _inverse(corners)
    arc, wave = unit * warp["arc"], unit * warp["wave"] / 2
    left, top = corners.min(axis=0)
    right, bottom = corners.max(axis=0)
    top -= max(0, arc) + abs(wave)
    bottom += max(0, -arc) + abs(wave)

    # Keep the original coordinates even if a poster needs a smaller work
    # surface. The compositor restores the scale together with the style.
    scale = _scale(right - left, bottom - top)
    width, height = ceil((right - left) * scale), ceil((bottom - top) * scale)
    out = np.empty((height, width), dtype=np.uint8)
    # Invert the vertical displacement and the homography in the same pass.
    # Supersample in strips to bound the temporary coordinate arrays.
    n = 4 if width * height <= 64_000 else 2
    frequency = 2 * np.pi * warp["waves"]
    slope = (4 * abs(arc) + frequency * abs(wave)) / (right - left)
    source = _prefilter(mask, corners, scale * n, slope)
    # Anchor the grid at the left and top edges. Centring the fractional
    # remainder would shift text by half a pixel for an infinitesimal arc.
    dx = min(1 / scale, right - left)
    dy = min(1 / scale, bottom - top)
    x = left + (np.arange(width*n) + .5) * (dx/n)
    u = (x - left) / (right - left)
    shift = 4*arc*u*(1-u) + wave*np.sin(frequency*u)
    rows = max(1, 262144 // (width*n*n))
    for start in range(0, height, rows):
        end = min(height, start + rows)
        y = top + (np.arange(start*n, end*n) + .5) * (dy/n)
        samples = _sample(source, inverse, x, y[:, None] + shift)
        coverage = samples.reshape(end-start, n, width, n).mean(axis=(1, 3))
        out[start:end] = np.rint(coverage).clip(0, 255)

    result = Image.fromarray(out)
    bounds = result.getbbox()
    if not bounds:
        raise ValueError("变形后的文字过小，请放大文字或拉开四角。")
    result = result.crop(bounds)
    if scale < 1:
        result.info["warp_scale"] = float(scale)
    return result
