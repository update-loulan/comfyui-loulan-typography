"""Editable magazine layouts. All geometry is relative to the final trim size."""
import json
from pathlib import Path
import random
import re

import numpy as np
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageOps
from scipy.ndimage import binary_propagation

from .stickers import MAX_JSON, MAX_STICKERS, PLACEMENT, paint_sticker, validate_sticker
from .effects import Style
from .treatments import Treatment, paint_lettering, parse_effects
from .typography import rasterize


TEXT = {
    "masthead": ("刊名", "AURELLE"), "subtitle": ("副标题", "THE STYLE ISSUE"),
    "issue": ("期号", "NO. 08   /   2026"), "left": ("左栏标题", "NEW\nSHAPES"),
    "left_note": ("左栏说明", "The quiet art\nof dressing"),
    "right": ("右栏标题", "SOFT\nPOWER"), "right_note": ("右栏说明", "One look,\nmany lives"),
    "feature": ("主标题", "Daydream"), "kicker": ("引题", "THE PORTRAIT EDIT"),
    "footer": ("页脚", "FASHION    /    DESIGN    /    CULTURE"),
}
FACES = ("font", "body_font", "accent_font")
PAINTS = ("ink", "accent", "paper")
RATIOS = {"原图": None, "3:4": .75, "4:5": .8, "2:3": 2/3, "1:1": 1.}
MODES = ["原图", "白底扩版", "铺满裁切"]
BUILTINS = json.loads((Path(__file__).parent / "config/covers.json").read_text(encoding="utf-8"))
CATALOG = json.loads((Path(__file__).parent / "config/cover_catalog.json").read_text(encoding="utf-8"))
HEX = re.compile(r"#[0-9a-fA-F]{6}")
LIMITS = {**PLACEMENT, "tracking": (-.15, 1)}


def template_for(name, seed, source=""):
    if name == "随机版式":
        name = random.Random(seed).choice(list(BUILTINS))
    if name in BUILTINS:
        return BUILTINS[name], list(BUILTINS).index(name)
    if name != "自定义版式" or not isinstance(source, str) or not source:
        raise ValueError("请在封面工作室中选择或导入版式。")
    if len(source) > MAX_JSON:
        raise ValueError("封面版式 JSON 不能超过 1,500,000 个字符。")
    try:
        design = json.loads(source)
    except (ValueError, RecursionError) as exc:
        raise ValueError("无法解析封面版式 JSON。") from exc
    if (not isinstance(design, dict) or not isinstance(design.get("name"), str)
            or not 1 <= len(design["name"].strip()) <= 60
            or not isinstance(design.get("blocks"), list) or len(design["blocks"]) > 40
            or not all(isinstance(design.get(k), str) and HEX.fullmatch(design[k]) for k in PAINTS)):
        raise ValueError("版式需有名称、三种色值和不超过 40 个图层。")
    sticker_count = 0
    for i, block in enumerate(design["blocks"], 1):
        if not isinstance(block, dict):
            raise ValueError(f"图层 {i} 应为对象。")
        if "effects" in block and block.get("field") not in (*TEXT, "literal"):
            raise ValueError(f"图层 {i} 的变形与字效仅适用于文字。")
        if block.get("field") == "sticker":
            sticker_count += 1
            if sticker_count > MAX_STICKERS:
                raise ValueError("每张封面最多 12 张贴纸。")
            validate_sticker(block)
            continue
        for key, (lo, hi) in LIMITS.items():
            v = block.get(key, 0 if key in ("tracking", "angle") else None)
            if type(v) not in (int, float) or not lo <= v <= hi:
                raise ValueError(f"请检查图层 {i} 的 {key} 范围。")
        color = block.get("color", "ink")
        if (block.get("field") not in (*TEXT, "literal", "line", "box", "code")
                or block.get("face", "font") not in FACES
                or block.get("align", "left") not in ("left", "center", "right")
                or not isinstance(color, str) or (color not in PAINTS and not HEX.fullmatch(color))
                or not isinstance(block.get("text", ""), str) or len(block.get("text", "")) > 512
                or not all(isinstance(block.get(k, False), bool) for k in ("behind", "stretch", "metal", "shadow"))):
            raise ValueError(f"请检查图层 {i} 的类型、颜色、文字与样式。")
    return design, -1


def _white_matte(image):
    # Only remove light areas connected to the page border, keeping white details inside the figure.
    floor = np.asarray(image).min(axis=-1)
    light = floor > 219
    seed = np.zeros_like(light)
    seed[[0, -1], :] = light[[0, -1], :]
    seed[:, [0, -1]] |= light[:, [0, -1]]
    border = binary_propagation(seed, mask=light)
    alpha = np.where(border, np.clip((249. - floor) * 8.5, 0, 255), 255)
    return Image.fromarray(alpha.astype(np.uint8)).filter(ImageFilter.GaussianBlur(.65))


def frame(source, protect, paper, framing, ratio, zoom, shift_x, shift_y):
    w, h = source.size
    if RATIOS[ratio]:
        aspect = RATIOS[ratio]
        w, h = max(source.size) * aspect, max(source.size)
        w = max(1, round(w))
    alpha = source.getchannel("A") if source.mode == "RGBA" else None
    rgb = source.convert("RGB")
    if protect is not None:
        protect = protect.convert("L").resize(source.size, Image.Resampling.BILINEAR)
    cutout = framing == "白底扩版"
    if cutout:
        if protect is None:
            protect = alpha if alpha is not None and alpha.getextrema()[0] < 255 else _white_matte(rgb)
        alpha = protect
    fit = max if framing == "铺满裁切" else min
    scale = fit(w / rgb.width, h / rgb.height) * zoom * (.89 if cutout else 1)
    size = (max(1, round(rgb.width*scale)), max(1, round(rgb.height*scale)))
    origin = (round((w-size[0])/2 + w*shift_x), round((h-size[1])/2 + h*(shift_y + (.041 if cutout else 0))))
    board = Image.new("RGB", (w, h), paper)
    mask = Image.new("L", (w, h))
    # Transform directly into the trim rectangle to bound memory for panoramas.
    rect = (max(0, origin[0]), max(0, origin[1]), min(w, origin[0]+size[0]), min(h, origin[1]+size[1]))
    if rect[2] > rect[0] and rect[3] > rect[1]:
        src = tuple(max(0., min(rgb.size[i%2], (p-origin[i%2])*rgb.size[i%2]/size[i%2])) for i,p in enumerate(rect))
        def place(part):
            return part.resize((rect[2]-rect[0], rect[3]-rect[1]), Image.Resampling.LANCZOS, box=src)
        board.paste(place(rgb), rect, place(alpha) if alpha is not None else None)
        if protect is not None or alpha is not None:
            mask.paste(place(protect if protect is not None else alpha), rect)
    return board, mask


def _bars(w, h, color):
    """Decorative, non-encoded printer's mark."""
    out = Image.new("RGBA", (w, h), "#FFFFFF")
    draw = ImageDraw.Draw(out)
    rng = random.Random(92)
    x = .055
    while x < .94:
        x1 = min(.945, x + rng.choice([1, 1, 2, 3]) / 116)
        draw.rectangle((round(w*x), round(h*.08), max(round(w*x), round(w*x1)-1),
                        round(h*(.9 if x < .1 or x > .90 else .79))), fill=color)
        x = x1 + rng.choice([1, 2, 2, 3]) / 116
    return out


def _foil(size, color):
    """Tint a repeatable, fine-grained reflection with the layer's own ink."""
    w, h = size
    # Work in a bounded texture and expand only once for large print layouts.
    scale = min(1, 2048 / max(size))
    u, v = max(1, round(w*scale)), max(1, round(h*scale))
    y, x = np.ogrid[0:1:complex(v), 0:1:complex(u)]
    position = x + .135*y
    value = np.interp(position, [0,.1,.23,.34,.47,.63,.74,.81,.98,1.14],
                      [92,142,68,124,85,211,122,97,182,66])
    rng = np.random.default_rng(506)
    value += rng.normal(0, 18, (v,u))
    mottling = Image.fromarray(rng.integers(0, 65, (v//4+1,u//4+1), dtype=np.uint8))
    value += np.asarray(mottling.resize((u,v), Image.Resampling.BILINEAR), dtype=np.float32)-32.
    tone = Image.fromarray(np.clip(value,0,255).astype(np.uint8))
    rgb = ImageColor.getrgb(color)
    dark = tuple(round(c*.32) for c in rgb)
    glint = tuple(round(c + (255-c)*.84) for c in rgb)
    metal = ImageOps.colorize(tone, dark, glint, mid=rgb)
    return metal.resize(size, Image.Resampling.BILINEAR) if metal.size != size else metal


def _block_image(block, text, fonts, design, w, h):
    key = block["field"]
    color = block.get("color", "ink")
    if color in PAINTS:
        color = design[color]
    angle = block.get("angle", 0)
    swap = 45 < abs(angle) < 135
    size = (h, w) if swap else (w, h)
    if key in ("line", "box"):
        art = Image.new("RGBA", size, color)
    elif key == "code":
        art = _bars(*size, "#131313")
    else:
        font = fonts[block.get("face", "font")]
        align = {"left":"居左", "center":"居中", "right":"居右"}[block.get("align", "left")]
        mask, data = rasterize(text, font, *size, tracking=block.get("tracking", 0), leading=0, wrap=False, align=align)
        if block.get("stretch"):
            mask = mask.resize(size, Image.Resampling.LANCZOS)
        if "effects" in block:
            effects = parse_effects(block["effects"])
            if effects:
                if block.get("metal") and effects.finish.get("material", "原样") == "原样":
                    effects = Treatment(effects.warp, {**effects.finish, "material": "外接贴图"},
                                        _foil(mask.size, color))
                return paint_lettering(mask, max(1, data["size"]), Style(fill=(color,)), angle, w, h, effects)[0]
        art = _foil(mask.size,color) if block.get("metal") else Image.new("RGBA", mask.size, color)
        art.putalpha(mask)
    if angle:
        art = art.rotate(-angle, Image.Resampling.BICUBIC, expand=True)
    return art


def draw_cover(source, *, layout, seed, template_json, font, body_font, accent_font, framing, ratio,
               zoom, shift_x, shift_y, barcode, protect=None, **texts):
    design, index = template_for(layout, seed, template_json)
    fonts = {k: (font if v == "同主字体" else v) for k, v in zip(FACES, (font, body_font, accent_font))}
    board, silhouette = frame(source, protect, design["paper"], framing, ratio, zoom, shift_x, shift_y)
    W, H = board.size
    layer = Image.new("RGBA", (W,H))
    for block in design["blocks"]:
        field = block["field"]
        if field == "sticker":
            paint_sticker(layer, block, silhouette if block.get("behind") else None)
            continue
        text = (block.get("text","") if field == "literal" else texts.get(field, "")).strip()
        if (field == "code" and not barcode) or (field in (*TEXT, "literal") and not text):
            continue
        x, y, w, h = (round(block[k]*d) for k,d in zip(("x","y","w","h"), (W,H,W,H)))
        w, h = max(1,w), max(1,h)
        art = _block_image(block, text, fonts, design, w, h)
        x += round((w-art.width) * {"left":0, "center":.5, "right":1}[block.get("align","left")])
        y += round((h-art.height)*.5)
        if block.get("shadow") and field in (*TEXT, "literal"):
            radius = max(1, round(min(W,H) * .004))
            pad = radius * 4
            backing = Image.new("RGBA", (art.width+2*pad, art.height+2*pad))
            shade = art.getchannel("A").point(lambda a: round(a * .6))
            backing.paste((0,0,0,255), (pad,pad+radius,pad+art.width,pad+radius+art.height), shade)
            backing.putalpha(backing.getchannel("A").filter(ImageFilter.GaussianBlur(radius)))
            backing.alpha_composite(art, (pad,pad))
            art, x, y = backing, x-pad, y-pad
        if block.get("behind"):
            clip = ImageOps.invert(silhouette.crop((x,y,x+art.width,y+art.height)))
            art.putalpha(ImageChops.multiply(art.getchannel("A"), clip))
        layer.alpha_composite(art, (x,y))
    board.paste(layer, mask=layer.getchannel("A"))
    return board, layer, {"index":index, "width":W, "height":H, "template":design, "seed":seed}
