"""Frame-local typesetting. Coordinates are measured in output pixels."""
from dataclasses import dataclass
import json
from pathlib import Path
import random

import numpy as np
from PIL import Image, ImageColor, ImageOps, ImageChops

from .colors import analyze, color_family, contrast_style, hsv, luminance
from .effects import PRESETS, Style, padding, paint
from .stickers import paint_sticker
from .svg_styles import load_svg, svg_names
from .typography import DEFAULT_FONT, rasterize


COLOR_MAP = Path(__file__).with_name("config") / "style_color_mapping.json"
ANCHORS = ["左上", "上中", "右上", "左中", "居中", "右中", "左下", "下中", "右下"]
POSITIONS = ["居中", "自动留白", "自由定位", *[a for a in ANCHORS if a != "居中"]]
AUTO_STYLES = ["智能反差", "随图配色", "随机预设"]


def library():
    return [*PRESETS, *svg_names()]


def get_style(name):
    if name in PRESETS:
        return PRESETS[name]
    try:
        return load_svg(name)
    except (OSError, ValueError) as exc:
        raise ValueError(f"无法加载样式 {name}，{exc}") from exc


def choose_style(name, bg, seed):
    if name == "随机预设":
        name = random.Random(seed).choice(list(PRESETS))
    if name == "智能反差":
        return name, contrast_style(analyze(bg))
    if name == "随图配色":
        report = analyze(bg)
        family = color_family(report["dominant"])
        if COLOR_MAP.is_file():
            config = json.loads(COLOR_MAP.read_text(encoding="utf-8-sig"))
            mapping = config.get("color_style_mapping") if isinstance(config, dict) else None
            if not isinstance(mapping, dict):
                raise ValueError("请检查 style_color_mapping.json 中的 color_style_mapping。")
            pool = mapping.get(family, [])
            if not isinstance(pool, list) or not all(isinstance(label, str) for label in pool):
                raise ValueError(f"请将 {family} 对应的样式写成名称列表。")
            if pool:
                label = random.Random(seed).choice(pool)
                return label, get_style(label)
        hue, sat, _ = hsv(report["dominant"])

        def score(item):
            colors = PRESETS[item].fill
            h, s, _ = hsv(max(colors, key=lambda c: hsv(c)[1]))
            distance = abs(h - hue)
            light = float(np.mean([luminance(ImageColor.getrgb(c)[:3]) for c in colors]))
            return abs(light - report["luminance"]) - 1.2 * min(distance, 1 - distance) * sat - .28 * abs(sat - s)

        name = random.Random(seed).choice(sorted(PRESETS, key=score, reverse=True)[:3])
    return name, get_style(name)


@dataclass(frozen=True)
class Layout:
    font: str = DEFAULT_FONT
    size: int = 0
    direction: str = "横排"
    align: str = "居中"
    tracking: float = 0
    leading: float = 0.16
    wrap: bool = True
    rotation: float = 0
    position: str = "居中"
    x: float = .5
    y: float = .5
    left: float = .08
    top: float = .08
    right: float = .08
    bottom: float = .08
    opacity: float = 1

    def bounds(self, width, height):
        x0, y0 = round(width*self.left), round(height*self.top)
        x1, y1 = width-round(width*self.right), height-round(height*self.bottom)
        if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
            raise ValueError("安全区没有可用空间，请减小边距。左右、上下边距之和都应小于 1。")
        return x0, y0, x1, y1


def _quiet_area(background, protection, space, block):
    """Search a low-resolution integral image for a quiet, unmasked rectangle."""
    x0, y0, x1, y1 = space
    bw, bh = block
    w, h = x1-x0, y1-y0
    sample = background.crop(space).convert("L")
    sample.thumbnail((256, 256), Image.Resampling.BOX)
    data = np.asarray(sample, dtype=np.float32) / 255
    dx = np.abs(np.diff(data, axis=1, prepend=data[:, :1]))
    dy = np.abs(np.diff(data, axis=0, prepend=data[:1, :]))
    cost = dx + dy
    if protection is not None:
        avoid = protection.crop(space).resize(sample.size, Image.Resampling.BOX)
        cost += np.asarray(avoid, dtype=np.float32) * (10 / 255)
    integral = np.pad(cost, ((1, 0), (1, 0))).cumsum(0, dtype=np.float64).cumsum(1)
    u, v = max(1, round(bw*sample.width/w)), max(1, round(bh*sample.height/h))
    scores = (integral[v:, u:] - integral[v:, :-u] - integral[:-v, u:] + integral[:-v, :-u]) / (u*v)
    rows, cols = scores.shape
    # Break ties towards the centre of the bottom edge on featureless backgrounds.
    scores += .001 * ((np.arange(cols) - (cols-1)/2)**2 / cols**2 + 1 - np.arange(rows)[:, None] / rows)
    y, x = np.unravel_index(np.argmin(scores), scores.shape)
    return (float(x)/(cols-1) if cols > 1 else .5, float(y)/(rows-1) if rows > 1 else 1.)


def _lettering(text, style, layout, width, height):
    swap = 45 < abs(layout.rotation) % 180 < 135
    box_w, box_h = (height, width) if swap else (width, height)
    glyph, data = rasterize(text, layout.font, box_w, box_h, size=layout.size, direction=layout.direction,
                            align=layout.align, tracking=layout.tracking, leading=layout.leading, wrap=layout.wrap)
    em = data["size"]
    if em == 0:
        return Image.new("RGBA", (1, 1)), glyph, data
    # Include the whole treatment in the fit. Bound scratch space for very large posters.
    pad = padding(style, em)
    surface = (glyph.width + 2*pad) * (glyph.height + 2*pad)
    down = min(1, (6_000_000 / surface)**.5)
    if down < 1:
        glyph = glyph.resize((max(1, round(glyph.width*down)), max(1, round(glyph.height*down))),
                             Image.Resampling.LANCZOS)
        em = max(1, round(em*down))
        pad = padding(style, em)
    art = paint(glyph, style, em)
    glyph = ImageOps.expand(glyph, pad)
    if layout.rotation:
        art = art.rotate(-layout.rotation, Image.Resampling.BICUBIC, expand=True)
        glyph = glyph.rotate(-layout.rotation, Image.Resampling.BICUBIC, expand=True)
    box = ImageChops.lighter(art.getchannel("A"), glyph).getbbox()
    if box:
        art, glyph = art.crop(box), glyph.crop(box)
    scale = min(1/down, width/art.width, height/art.height)
    if scale != 1:
        shape = (max(1, round(art.width*scale)), max(1, round(art.height*scale)))
        art = art.resize(shape, Image.Resampling.LANCZOS)
        glyph = glyph.resize(shape, Image.Resampling.LANCZOS)
    data["size"] = round(em * scale, 2)
    return art, glyph, data


def compose(background: Image.Image, text: str, style: str | Style, layout: Layout,
            seed=0, protection: Image.Image | None = None, *, stickers=()):
    """Return straight RGBA artwork, pure glyph mask and JSON-compatible placement data."""
    free = layout.position == "自由定位"
    bounds = (0, 0, *background.size) if free else layout.bounds(*background.size)
    left, top, right, bottom = bounds
    width, height = right - left, bottom - top
    if protection is not None:
        protection = protection.convert("L").resize(background.size, Image.Resampling.BILINEAR)
    if isinstance(style, str):
        sample = background.crop(bounds) if style in ("智能反差", "随图配色") else None
        label, effect = choose_style(style, sample, seed)
    else:
        label, effect = "外接样式", style
    art, glyphs, meta = _lettering(text, effect, layout, width, height)
    if free:
        x, y = layout.x, layout.y
    elif layout.position == "自动留白":
        x, y = _quiet_area(background, protection, bounds, art.size)
    else:
        row, col = divmod(ANCHORS.index(layout.position), 3)
        x, y = col / 2, row / 2
    def origin():
        if free:
            return round(x*width - art.width/2), round(y*height - art.height/2)
        return left + round((width-art.width)*x), top + round((height-art.height)*y)

    ox, oy = origin()
    if style == "智能反差":
        area = (max(0, ox), max(0, oy), min(background.width, ox+art.width), min(background.height, oy+art.height))
        ink = effect
        if area[0] < area[2] and area[1] < area[3]:
            ink = contrast_style(analyze(background.crop(area)))
        if ink != effect:
            art, glyphs, meta = _lettering(text, ink, layout, width, height)
            ox, oy = origin()
        meta["ink"] = ink.fill[0]
    layer = Image.new("RGBA", background.size)
    if layout.opacity != 1:
        art.putalpha(art.getchannel("A").point(lambda v: v * layout.opacity))
    if stickers:
        for block in stickers:
            if block.get("behind"):
                paint_sticker(layer, block)
        layer.alpha_composite(art, (ox, oy))
        for block in stickers:
            if not block.get("behind"):
                paint_sticker(layer, block)
        meta["stickers"] = [{k: v for k, v in b.items() if k != "png"} for b in stickers]
    else:
        layer.paste(art, (ox, oy))
    if protection is not None:
        layer.putalpha(ImageChops.multiply(layer.getchannel("A"), ImageOps.invert(protection)))
    mask = Image.new("L", background.size)
    mask.paste(glyphs, (ox, oy))
    meta.update(style=label, seed=seed, text=text, bounds=bounds, box=(ox, oy, *art.size), x=x, y=y)
    return layer, mask, meta
