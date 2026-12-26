"""Shared glyph geometry and finish pipeline for titles, cover layers and proofs."""
from dataclasses import dataclass
import json

from PIL import Image, ImageChops, ImageOps

from .effects import padding, paint
from .finishes import normalize_finish
from .stickers import PNG_PREFIX, decode_png
from .warp import normalize_warp, warp_glyph


@dataclass(frozen=True)
class Treatment:
    warp: dict
    finish: dict
    texture: Image.Image | None


def parse_effects(raw):
    if not isinstance(raw, dict) or raw.keys() - {"warp", "finish", "texture"}:
        raise ValueError("请检查变形与字效的参数名称。")
    warp = normalize_warp(raw.get("warp"))
    finish = normalize_finish(raw.get("finish"))
    texture = None
    if finish.get("material") == "外接贴图":
        src = raw.get("texture")
        if not isinstance(src, str) or len(src) > 450_000 or not src.startswith(PNG_PREFIX):
            raise ValueError("请选择一张 PNG 材质图，或改用内置材质。")
        try:
            rgba = decode_png(src)
        except ValueError as exc:
            raise ValueError("材质图片无效，请重新导入静态 PNG。") from exc
        if not rgba.getbbox():
            raise ValueError("材质图完全透明，请重新选择。")
        texture = Image.new("RGB", rgba.size, "white")
        texture.paste(rgba, mask=rgba.getchannel("A"))
    elif "texture" in raw:
        raise ValueError("自定义材质图需要选择「外接贴图」。")
    return Treatment(warp, finish, texture) if warp or finish else None


def read_effects(source):
    if source == "":
        return None
    if not isinstance(source, str) or len(source) > 460_000:
        raise ValueError("变形与字效 JSON 不能超过 460,000 个字符。")
    try:
        raw = json.loads(source)
    except (ValueError, RecursionError) as exc:
        raise ValueError("无法解析变形与字效 JSON。") from exc
    return parse_effects(raw)


def paint_lettering(glyph, em, style, rotation, width, height, effects=None):
    """Warp only the glyph. Give the finished artwork and pure mask identical transforms."""
    finish = effects.finish if effects else None
    warp_scale = 1
    if effects and effects.warp:
        glyph = warp_glyph(glyph, effects.warp)
        warp_scale = glyph.info.get("warp_scale", 1)
        em = max(1, round(em * warp_scale))
    pad = padding(style, em, finish)
    surface = (glyph.width + 2*pad) * (glyph.height + 2*pad)
    down = min(1, (6_000_000 / surface)**.5)
    if down < 1:
        glyph = glyph.resize((max(1, round(glyph.width*down)), max(1, round(glyph.height*down))),
                             Image.Resampling.LANCZOS)
        em = max(1, round(em*down))
        pad = padding(style, em, finish)
    art = paint(glyph, style, em, finish, effects.texture if effects else None)
    glyph = ImageOps.expand(glyph, pad)
    if rotation:
        art = art.rotate(-rotation, Image.Resampling.BICUBIC, expand=True)
        glyph = glyph.rotate(-rotation, Image.Resampling.BICUBIC, expand=True)
    box = ImageChops.lighter(art.getchannel("A"), glyph).getbbox()
    if box:
        art, glyph = art.crop(box), glyph.crop(box)
    scale = min(1/(down * warp_scale), width/art.width, height/art.height)
    if scale != 1:
        shape = (max(1, round(art.width*scale)), max(1, round(art.height*scale)))
        art = art.resize(shape, Image.Resampling.LANCZOS)
        glyph = glyph.resize(shape, Image.Resampling.LANCZOS)
    return art, glyph, round(em * scale, 2)
