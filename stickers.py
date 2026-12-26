"""Raster stickers shared by the type and cover editors. No SVG or URLs are evaluated."""
from base64 import b64decode
from io import BytesIO
import json
import math
import struct
import zlib

from PIL import Image, ImageChops, ImageOps


MAX_JSON = 1_500_000
MAX_STICKERS = 12
PNG_PREFIX = "data:image/png;base64,"
PLACEMENT = {"x": (-1, 1.5), "y": (-1, 1.5), "w": (.001, 1.5), "h": (.001, 1.5),
             "angle": (-180, 180)}


def validate_sticker(block):
    if not isinstance(block, dict) or block.get("field") != "sticker" or block.get("kind") not in ("svg", "emoji", "png"):
        raise ValueError("贴纸类型应为 SVG、Emoji 或 PNG。")
    label = block.get("label")
    if not isinstance(label, str) or not label.strip() or len(label) > 64:
        raise ValueError("贴纸名称应为 1 到 64 个字符。")
    if not isinstance(block.get("behind", False), bool):
        raise ValueError("请检查贴纸的前后层级。")
    for key, (low, high) in {**PLACEMENT, "opacity": (0, 1)}.items():
        value = block.get(key, {"angle": 0, "opacity": 1}.get(key))
        if type(value) not in (float, int) or not low <= value <= high:
            raise ValueError(f"贴纸的 {key} 超出范围。")
    png = block.get("png")
    if not isinstance(png, str) or len(png) > 450_000 or not png.startswith(PNG_PREFIX):
        raise ValueError("请使用工作室生成的 PNG 贴纸，每张最多 450,000 个字符。")


def read_stickers(source):
    if source == "":
        return []
    if not isinstance(source, str) or len(source) > MAX_JSON:
        raise ValueError("贴纸 JSON 不能超过 1,500,000 个字符。")
    try:
        blocks = json.loads(source)
    except (ValueError, RecursionError) as exc:
        raise ValueError("无法解析贴纸 JSON。") from exc
    if not isinstance(blocks, list) or len(blocks) > MAX_STICKERS:
        raise ValueError("贴纸应为列表，每张画布最多 12 张贴纸。")
    for block in blocks:
        validate_sticker(block)
    return blocks


def decode_png(png):
    try:
        raw = b64decode(png[len(PNG_PREFIX):], validate=True)
        # Check dimensions before Pillow opens any ancillary chunks.
        if not raw.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
            raise ValueError("Invalid PNG header")
        width, height = struct.unpack(">II", raw[16:24])
        if min(width, height) < 1 or max(width, height) > 1536:
            raise ValueError("Invalid PNG size")
        with Image.open(BytesIO(raw), formats=["PNG"]) as src:
            if src.size != (width, height) or src.is_animated:
                raise ValueError("Expected a static PNG")
            src.verify()
        with Image.open(BytesIO(raw), formats=["PNG"]) as src:
            return src.convert("RGBA")
    except (ValueError, OSError, SyntaxError, struct.error, zlib.error, Image.DecompressionBombError) as exc:
        raise ValueError("贴纸图片无效，请重新导入。仅支持最长边不超过 1536 像素的静态 PNG。") from exc


def paint_sticker(layer, block, protection=None):
    """Fit inside the unrotated box, then rotate clockwise around its centre."""
    src = decode_png(block["png"])
    if block["kind"] == "png" and not src.getbbox():
        raise ValueError("这张 PNG 完全透明，请检查图层可见性后重新导出。")
    opacity = block.get("opacity", 1)
    if opacity == 0:
        return
    width, height = layer.size
    cx = (block["x"] + block["w"] / 2) * width
    cy = (block["y"] + block["h"] / 2) * height
    scale = min(block["w"] * width / src.width, block["h"] * height / src.height)
    w, h = max(1, round(src.width * scale)), max(1, round(src.height * scale))
    angle = math.radians(block.get("angle", 0))
    c, s = math.cos(angle), math.sin(angle)
    dx, dy = (abs(c) * w + abs(s) * h) / 2, (abs(s) * w + abs(c) * h) / 2
    left, right = max(0, math.floor(cx - dx)), min(width, math.ceil(cx + dx))
    top, bottom = max(0, math.floor(cy - dy)), min(height, math.ceil(cy + dy))
    if left >= right or top >= bottom:
        return
    if scale < 1:
        src = src.resize((w, h), Image.Resampling.LANCZOS)
    # Inverse-map only the visible pixels, in strips, so large rotated stickers
    # with bleed never allocate an intermediate image larger than the canvas.
    src = src.convert("RGBa")
    a, b = c * src.width / w, s * src.width / w
    d, e = -s * src.height / h, c * src.height / h
    rows = max(1, 1_000_000 // (right - left))
    for y in range(top, bottom, rows):
        end = min(bottom, y + rows)
        inverse = (a, b, src.width / 2 + a * (left - cx) + b * (y - cy),
                   d, e, src.height / 2 + d * (left - cx) + e * (y - cy))
        art = src.transform((right - left, end - y), Image.Transform.AFFINE, inverse,
                            Image.Resampling.BICUBIC).convert("RGBA")
        # Apply opacity after resampling to retain the original RGB at low alpha.
        if opacity < 1:
            art.putalpha(art.getchannel("A").point(lambda alpha: round(alpha * opacity)))
        if protection is not None:
            clip = ImageOps.invert(protection.crop((left, y, right, end)))
            art.putalpha(ImageChops.multiply(art.getchannel("A"), clip))
        layer.alpha_composite(art, (left, y))
