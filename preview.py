"""Low-resolution transparent proof for the local editor. No files are written."""
import asyncio
from dataclasses import asdict
from io import BytesIO
import json

from aiohttp import web
from PIL import Image

from .cover_node import register_cover_routes
from .art_nodes import ArtText, ArtPaper, ArtStyle
from .landscape import landscape
from .effects import PRESETS
from .preset_data import CUSTOM, read_style
from .colors import normalized
from .composition import Layout, compose
from .studio import captions, expand_text
from .treatments import read_effects


def _values(payload, node=ArtText):
    if not isinstance(payload, dict):
        raise ValueError("预览参数格式错误。")
    options = {}
    for field in node.define_schema().inputs:
        if field.optional or field.io_type == 'IMAGE':
            continue
        value = payload.get(field.id, field.default)
        if field.io_type in ("COMBO", "STRING", "COLOR"):
            if not isinstance(value, str) or (field.io_type == "COMBO" and value not in field.options):
                raise ValueError(f"请检查{field.display_name}。")
        elif field.io_type == "BOOLEAN":
            if not isinstance(value, bool):
                raise ValueError("请检查自动换行选项。")
        else:
            if type(value) not in (int, float) or not field.min <= value <= field.max:
                raise ValueError(f"请检查{field.display_name}范围。")
            if field.io_type == "INT":
                value = int(value)
        options[field.id] = value
    return options


def preview(payload):
    args = _values(payload)
    width, height = args.pop("width"), args.pop("height")
    ratio = min(1, 960 / max(width, height))
    size = max(1, round(width * ratio)), max(1, round(height * ratio))
    canvas = Image.new("RGB", size, normalized(args.pop("background")))
    mask = None
    if "backdrop" in payload:
        recipe = _values(payload["backdrop"], ArtPaper)
        recipe.update(width=size[0], height=size[1])
        canvas, foreground = landscape(**recipe)
        if payload.get("paper_only"):
            buffer = BytesIO()
            canvas.save(buffer, format="PNG", compress_level=2)
            return buffer.getvalue(), {}
        if payload.get("use_foreground"):
            mask = foreground
    seed = args.pop("seed")
    style = args.pop("style")
    if "designer" in payload:
        style = ArtStyle.execute(**_values(payload["designer"], ArtStyle)).args[0]
    elif style == CUSTOM:
        _, style = read_style(payload.get("custom_preset"))
    lines = captions(args.pop("text"), args.pop("mode"))
    phrase = expand_text(lines[0], 0, len(lines), seed)
    if len(phrase) > 512:
        raise ValueError("排版台仅预览 512 字以内的文案，长文请直接运行节点。")
    if args["size"]:
        args["size"] = max(1, round(args["size"] * ratio))
    effects = read_effects(payload.get("effects_json", ""))
    layer, _, data = compose(canvas, phrase, style, Layout(**args), seed, mask, effects=effects)
    buffer = BytesIO()
    layer.save(buffer, format="PNG", compress_level=2)
    meta = {key: data[key] for key in ("box", "bounds", "x", "y")}
    meta.update(width=size[0], height=size[1], size=round(data["size"]/ratio))
    return buffer.getvalue(), meta


def register_preview(routes):
    register_cover_routes(routes, _values)
    slots = asyncio.Semaphore(2)

    @routes.get("/loulan-art/styles")
    async def styles(request):
        return web.json_response({key: asdict(style) for key, style in PRESETS.items()})

    @routes.post("/loulan-art/proof")
    async def proof(request):
        if request.content_type != "application/json" or not 0 < (request.content_length or 0) <= 512_000:
            raise web.HTTPBadRequest(text="请使用 512 KB 以内的 JSON 预览参数。")
        try:
            payload = await request.json()
            async with slots:
                png, meta = await asyncio.to_thread(preview, payload)
        except (ValueError, OSError, RecursionError) as exc:
            raise web.HTTPBadRequest(text=str(exc)[:240]) from exc
        return web.Response(body=png, content_type="image/png",
                            headers={"X-Loulan-Layout": json.dumps(meta), "Cache-Control": "no-store"})
