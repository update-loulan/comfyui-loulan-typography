"""Batch and contact sheet helpers shared by the ComfyUI nodes."""
import json
import re

import numpy as np
from PIL import Image, ImageDraw, ImageOps
import torch

from .colors import normalized, luminance
from .composition import Layout, compose
from .stickers import read_stickers
from .treatments import read_effects
from .typography import rasterize


BATCH_MODES = ["整段", "逐行", "空行分段"]


def captions(text, mode):
    if mode == "整段":
        return [text]
    parts = text.splitlines() if mode == "逐行" else re.split(r"\n\s*\n", text.replace("\r\n", "\n"))
    return [p.strip() for p in parts if p.strip()] or [""]


def expand_text(text, index, total, seed):
    return (text.replace("{n}", str(index+1)).replace("{n:02}", f"{index+1:02d}")
            .replace("{n:03}", f"{index+1:03d}").replace("{total}", str(total)).replace("{seed}", str(seed)))


def tensor(image):
    return torch.from_numpy(np.asarray(image, dtype=np.float32) / 255).unsqueeze(0)


def bitmap(frame):
    array = frame.detach().to(device="cpu", dtype=torch.float32).numpy()
    return Image.fromarray(np.rint(np.clip(array, 0, 1) * 255).astype(np.uint8))


def blend(background, rgba):
    """Source-over in float32, preserving untouched input pixels including RGBA."""
    alpha = rgba[..., 3:]
    src = rgba[..., :3]
    if background.shape[-1] == 3:
        return background + (src - background) * alpha
    original_alpha = background[..., 3:]
    out_alpha = alpha + original_alpha * (1 - alpha)
    rgb = background[..., :3]
    rgb = rgb + (src - rgb) * (alpha / out_alpha.clamp_min(1e-12))
    return torch.cat((rgb, out_alpha), dim=-1)


def render_batch(text, style, layout, width, height, background, seed=0, mode="整段",
                 image=None, protect=None, progress=None, style_label=None, stickers_json="", effects_json=""):
    stickers = read_stickers(stickers_json)
    effects = read_effects(effects_json)
    strings = captions(text, mode)
    if image is not None:
        if image.ndim != 4 or image.shape[-1] not in (3, 4):
            raise ValueError("底图需要 BHWC 格式的 RGB 或 RGBA 图像。")
        _, height, width, channels = image.shape
    else:
        channels = 3
    if protect is not None:
        if protect.ndim == 2:
            protect = protect.unsqueeze(0)
        if protect.ndim != 3:
            raise ValueError("保护遮罩需要 BHW 或 HW 格式。")
    lengths = [len(strings), 1 if image is None else len(image), 1 if protect is None else len(protect)]
    count = max(lengths)
    if any(n not in (1, count) for n in lengths):
        raise ValueError(f"文案、底图、遮罩各有 {lengths} 份。请保持数量相同，或只提供一份以重复使用。")
    base = None if image is not None else Image.new("RGB", (width, height), normalized(background))
    blank = tensor(base)[0] if base is not None else None
    if image is not None and len(image) == 1:
        base = bitmap(image[0])
    shared_mask = bitmap(protect[0]) if protect is not None and len(protect) == 1 else None
    composite = torch.empty((count, height, width, channels), dtype=torch.float32, device="cpu")
    layers = torch.empty((count, height, width, 4), dtype=torch.float32, device="cpu")
    glyphs = torch.empty((count, height, width), dtype=torch.float32, device="cpu")
    info = []
    for i in range(count):
        canvas = blank if image is None else image[i % len(image)].detach().to("cpu", torch.float32)
        bg = base if base is not None else bitmap(canvas)
        mask = bitmap(protect[i]) if protect is not None and len(protect) > 1 else shared_mask
        phrase = expand_text(strings[i % len(strings)], i, count, seed+i)
        layer, glyph, meta = compose(bg, phrase, style, layout, seed+i, mask, stickers=stickers, effects=effects)
        layers[i] = tensor(layer)[0]
        glyphs[i] = tensor(glyph)[0]
        if stickers:
            left, top, right, bottom = layer.getbbox() or (0, 0, 0, 0)
        else:
            x, y, w, h = meta["box"]
            left, top, right, bottom = max(0, x), max(0, y), max(0, x+w), max(0, y+h)
        region = (slice(top, bottom), slice(left, right))
        composite[i].copy_(canvas)
        composite[i][region] = blend(canvas[region], layers[i][region])
        if style_label:
            meta['style'] = style_label
        info.append(meta)
        if progress:
            progress(i+1)
    return composite, layers, layers[..., 3].contiguous(), glyphs, json.dumps(info, ensure_ascii=False)


def gallery(names, text, font, columns, card_width, background, image=None, progress=None):
    if not names:
        raise ValueError("当前没有可用的 SVG 样式，请先在 SVG 目录中添加模板。")
    cols = min(len(names), columns)
    rows = (len(names) + cols - 1) // cols
    w, h = card_width, round(card_width * .51)
    gap, bar = round(w * .035), round(w * .13)
    sheet = Image.new("RGB", (gap + cols*(w+gap), gap + rows*(h+bar+gap)), "#101116")
    draw = ImageDraw.Draw(sheet)
    bg = Image.new("RGB", (w,h), normalized(background)) if image is None else ImageOps.fit(
        bitmap(image[0]).convert("RGB"), (w,h), Image.Resampling.LANCZOS)
    dark = luminance(bg.resize((1,1)).getpixel((0,0))) < .18
    cards = []
    for i, name in enumerate(names):
        panel = bg
        if image is None and (name, bool(dark)) in (("纯黑", True), ("纯白", False)):
            panel = Image.new("RGB", bg.size, "#E6E2DC" if dark else "#171A20")
        art, _, _ = compose(panel, text, name, Layout(font=font, size=round(h*.62), wrap=False))
        card = Image.alpha_composite(panel.convert("RGBA"), art).convert("RGB")
        cards.append(tensor(card))
        x, y = gap + (i % cols)*(w+gap), gap + (i // cols)*(h+bar+gap)
        sheet.paste(card, (x, y))
        draw.rectangle((x,y+h,x+w-1,y+h+bar-1), fill="#23262D")
        for offset, title, color in ((.04, f"{i+1:02d}", "#E8B774"), (.15, name, "#F6F6F4")):
            try:
                tag, _ = rasterize(title, font, round(.8*w), round(bar*.62), size=round(bar*.42), wrap=False)
            except ValueError:
                # Some display fonts contain only Latin glyphs. Names remain in the list output.
                continue
            sheet.paste(color, (x+round(w*offset), y+h+(bar-tag.height)//2,
                                x+round(w*offset)+tag.width, y+h+(bar-tag.height)//2+tag.height), tag)
        if progress:
            progress(i+1)
    return tensor(sheet), torch.cat(cards), "\n".join(names)
