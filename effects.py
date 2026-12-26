"""Paint an antialiased glyph mask. Linear measurements are percentages of one em."""
from dataclasses import dataclass
from itertools import pairwise
from math import ceil, cos, radians, sin

import numpy as np
from PIL import Image, ImageChops, ImageColor, ImageFilter, ImageOps
from scipy.ndimage import distance_transform_edt

if __package__:
    from . import finishes
else:
    import finishes


@dataclass(frozen=True)
class Style:
    fill: tuple[str, ...] = ("#ffffff",)
    angle: float = 90
    stroke: tuple[str, ...] = ("#000000",)
    stroke_width: float = 0
    shadow: str = "#00000099"
    shadow_x: float = 0
    shadow_y: float = 0
    shadow_blur: float = 0
    glow: str = "#ffffff"
    glow_blur: float = 0
    inner: str = "#00000099"
    inner_x: float = 0
    inner_y: float = 0
    inner_blur: float = 0
    depth: float = 0
    side: str = "#000000"
    stops: tuple[float, ...] = ()
    stroke_stops: tuple[float, ...] = ()


PRESETS = {
    "鎏金夜宴": Style(
        fill=("#FFFBD9", "#FFEA92", "#DD8A24", "#FFCF51", "#FFF9CA", "#EAA736"),
        stops=(0, .18, .46, .5, .74, 1),
        stroke=("#FCDB79", "#773909", "#FFDB63", "#863B10"), stroke_width=1.2,
        inner="#A8490877", inner_y=-1, inner_blur=.7, depth=2, side="#763209",
        shadow="#220B00DA", shadow_y=4, shadow_blur=3, glow="#FFB12355", glow_blur=5),
    "青瓷流光": Style(
        fill=("#F6FFE6", "#A3FFDE", "#2AB6AC"), angle=70,
        stroke=("#113A43", "#0F605A"), stroke_width=1.5,
        inner="#FFFFFFBC", inner_y=1.5, inner_blur=.6,
        shadow="#052E38CA", shadow_y=3.5, shadow_blur=2.7),
    "落日汽水": Style(
        fill=("#FFD45E", "#FF6449", "#F73466"), angle=76,
        stroke=("#FFF1CD",), stroke_width=2.6, depth=4, side="#3E245B",
        shadow="#22053588", shadow_y=2, shadow_blur=2),
    "霓虹海岸": Style(
        fill=("#FFFFFF", "#22FDFF", "#2877FF"), angle=80,
        stroke=("#39F9FF", "#FF8AFF", "#F137FF"), stroke_width=1.3,
        glow="#F029FF", glow_blur=6, shadow="#773BFFBF", shadow_y=2, shadow_blur=2.3),
    "朱砂印": Style(
        fill=("#FE462B", "#BC110C"), angle=108, inner="#780B0477", inner_y=1.3, inner_blur=1,
        stroke=("#940D0A",), stroke_width=.8),
    "奶油桃": Style(
        fill=("#FFE3D9", "#FF908B"), stroke=("#FFF5ED",), stroke_width=2.7,
        inner="#FA525D77", inner_y=-2, inner_blur=1.1,
        shadow="#9B3843BB", shadow_y=4, shadow_blur=2),
    "蓝莓软糖": Style(
        fill=("#8F94FF", "#CAADFF", "#7C54F6", "#4A33B4"), stops=(0, .23, .47, 1),
        stroke=("#F3EEFF", "#B1C8FF"), stroke_width=2.2, depth=3.7, side="#482493",
        inner="#F5F4FFDD", inner_y=1.5, inner_blur=1, shadow_y=2, shadow_blur=3),
    "铬银": Style(
        fill=("#8EABC3", "#FFFFFF", "#85AFD5", "#344563", "#E3F5FF", "#FEFFFF", "#8498B0"),
        stops=(0, .2, .46, .49, .76, .9, 1),
        stroke=("#FFFFFF", "#536488", "#FFFFFF"), stroke_width=1,
        depth=1.8, side="#283549", shadow_y=3, shadow_blur=2),
    "薄荷灯牌": Style(
        fill=("#09473D", "#09342F"), stroke=("#AEFFE0",), stroke_width=1.45,
        glow="#00FF94", glow_blur=4, inner="#00F7A7A0", inner_blur=1.75),
    "漫画黄": Style(
        fill=("#FFF959", "#FFB40B"), angle=68, stroke=("#211829",), stroke_width=3,
        depth=3.8, side="#211829", inner="#FFFBD5CC", inner_y=1.5),
    "电影白": Style(
        fill=("#FFFEF7",), shadow="#050919CE", shadow_y=2.3, shadow_blur=2.8),
    "墨与纸": Style(
        fill=("#303230", "#141716"), stroke=("#F3E7CF",), stroke_width=1.8,
        shadow="#32282480", shadow_x=1, shadow_y=2.5, shadow_blur=1),
    "星云紫": Style(
        fill=("#61E2FF", "#8C78FF", "#F877FB"), angle=20,
        stroke=("#DDCEFF",), stroke_width=.8, glow="#7621EFA0", glow_blur=5),
    "黑金铭牌": Style(
        fill=("#3E362F", "#100E0B"), stroke=("#FFDB81", "#AB7528", "#FFF2AE", "#CD8B23"),
        stroke_width=1.7, shadow="#100B07C8", shadow_y=3, shadow_blur=3),
    "纯白": Style(),
    "纯黑": Style(fill=("#000000",)),
}


def padding(style: Style, em: int, finish=None) -> int:
    """Include the full footprint of Pillow's three-pass Gaussian approximation."""
    finish = finishes.normalize_finish(finish)
    if finish:
        style = finishes.style_with_effects(style, finish)
    offset = max(abs(style.shadow_x), abs(style.shadow_y))
    reach = style.stroke_width + max(3 * style.glow_blur,
                                     style.depth + offset + 3 * style.shadow_blur)
    extent = max(reach, 3 * style.inner_blur)
    return ceil(extent * em / 100) + 3 if extent > 0 else 0


def _gradient(size, colors, stops, angle, pad):
    if len(colors) == 1:
        return Image.new("RGBA", size, colors[0])
    rgba = [ImageColor.getcolor(color, "RGBA") for color in colors]
    if not stops:
        stops = np.linspace(0, 1, len(colors))
    if len(stops) != len(colors) or any(a > b for a, b in pairwise(stops)):
        raise ValueError("渐变位置须与颜色一一对应并按升序排列。")
    ramp = np.linspace(0, 1, 4097)
    table = np.stack([np.interp(ramp, stops, channel) for channel in zip(*rgba)], axis=-1)
    table = table.round().astype(np.uint8)

    w, h = size
    dx, dy = round(cos(radians(angle)), 10), round(sin(radians(angle)), 10)
    span = abs(dx) * (w - 2*pad - 1) + abs(dy) * (h - 2*pad - 1)
    if not span:
        return Image.new("RGBA", size, colors[0])
    x = (np.arange(w if dx else 1, dtype=np.float32) - (w-1)/2) * dx
    y = (np.arange(h if dy else 1, dtype=np.float32) - (h-1)/2) * dy
    result = Image.new("RGBA", (len(x), len(y)))
    for start in range(0, len(y), 256):
        t = (x + y[start:start+256, None]) * (4096 / span) + 2048
        indices = np.rint(np.clip(t, 0, 4096)).astype(np.int32)
        result.paste(Image.fromarray(table[indices]), (0, start))
    return result if result.size == size else result.resize(size, Image.Resampling.NEAREST)


def _outline(mask, radius):
    """Round expansion via Euclidean distance. Bound temporary arrays on large posters."""
    source = np.asarray(mask)
    peak = int(source.max())
    if peak == 0:
        return mask
    border = ceil(radius) + 1
    out = np.zeros_like(source)
    rows = max(256, 1_000_000 // mask.width)
    for start in range(0, mask.height, rows):
        end = min(mask.height, start + rows)
        top = max(0, start - border)
        outside = source[top:end+border] < min(128, peak)
        if outside.all():
            continue
        dist = distance_transform_edt(outside)[start-top:end-top]
        out[start:end] = np.clip((max(1, radius) + 1 - dist) * peak, 0, peak)
    expanded = Image.fromarray(out).filter(ImageFilter.GaussianBlur(.45))
    expanded = ImageChops.lighter(mask, expanded)
    return Image.blend(mask, expanded, radius) if radius < 1 else expanded


def _shift(mask, x, y):
    if int(x) == x and int(y) == y:
        result = Image.new("L", mask.size)
        result.paste(mask, (int(x), int(y)))
        return result
    return mask.transform(mask.size, Image.Transform.AFFINE, (1, 0, -x, 0, 1, -y),
                          Image.Resampling.BILINEAR)


def _extrude(mask, depth):
    # Double the accumulated run at each step instead of painting one copy per pixel.
    run = 0
    while run < depth:
        step = min(run + 1, depth - run)
        mask = ImageChops.lighter(mask, _shift(mask, step, step))
        run += step
    return mask


def _cover(image, mask):
    image.putalpha(ImageChops.multiply(mask, image.getchannel("A")))
    return image


def _tint(mask, color):
    return _cover(Image.new("RGBA", mask.size, color), mask)


def _front(face, style, unit, pad, finish, texture):
    outlined = _outline(face, style.stroke_width * unit) if style.stroke_width > 0 else face
    fill = _gradient(face.size, style.fill, style.stops, style.angle, pad)
    if finish:
        finishes.finish_face(fill, face, unit, finish, texture)
    if style.inner_x or style.inner_y or style.inner_blur:
        blurred = face.filter(ImageFilter.GaussianBlur(style.inner_blur * unit))
        shade = ImageOps.invert(_shift(blurred, style.inner_x * unit, style.inner_y * unit))
        alpha = fill.getchannel("A")
        fill = Image.alpha_composite(fill, _tint(shade, style.inner))
        fill.putalpha(alpha)
    top = _cover(fill, face)

    # Face, stroke and extrusion own disjoint fractions of an edge pixel. Summing
    # premultiplied coverage prevents both translucent seams and bleed-through.
    if outlined is not face:
        edge = _gradient(face.size, style.stroke, style.stroke_stops, style.angle, pad)
        ring = _cover(edge, ImageChops.subtract(outlined, face))
        top = ImageChops.add(top.convert("RGBa"), ring.convert("RGBa")).convert("RGBA")
    return top


def paint(mask: Image.Image, style: Style, em: int, finish=None, texture=None) -> Image.Image:
    """Return straight RGBA, with the original mask centred in symmetric padding."""
    finish = finishes.normalize_finish(finish)
    if finish:
        style = finishes.style_with_effects(style, finish)
    unit = em / 100
    pad = padding(style, em)
    face = ImageOps.expand(mask, pad) if pad else mask
    top = _front(face, style, unit, pad, finish, texture)
    depth = round(style.depth * unit)
    front_alpha = top.getchannel("A") if depth or style.glow_blur else None
    if depth:
        if finish and finish["depth"]:
            side = finishes.extruded_side(front_alpha, unit, finish)
        else:
            solid = _extrude(front_alpha, depth)
            side = _tint(ImageChops.subtract(solid, front_alpha), style.side)
        top = ImageChops.add(top.convert("RGBa"), side.convert("RGBa")).convert("RGBA")

    backdrop = None
    if style.shadow_x or style.shadow_y or style.shadow_blur:
        shadow = _shift(top.getchannel("A"), style.shadow_x * unit, style.shadow_y * unit)
        shadow = shadow.filter(ImageFilter.GaussianBlur(style.shadow_blur * unit))
        backdrop = _tint(shadow, style.shadow)
    if style.glow_blur > 0:
        glow = front_alpha.filter(ImageFilter.GaussianBlur(style.glow_blur * unit))
        light = _tint(glow, style.glow)
        backdrop = Image.alpha_composite(backdrop, light) if backdrop is not None else light
    return Image.alpha_composite(backdrop, top) if backdrop is not None else top
