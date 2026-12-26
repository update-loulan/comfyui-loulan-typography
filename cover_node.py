"""V3 adapter and in-memory previews for magazine covers."""
import asyncio
from base64 import b64decode
from io import BytesIO
import json

from aiohttp import web
from comfy_api.latest import io
from comfy.utils import ProgressBar
from PIL import Image
import torch

from .covers import BUILTINS, CATALOG, MODES, RATIOS, TEXT, draw_cover
from .studio import bitmap, tensor
from .typography import UNSET, font_names


class ArtCover(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        fonts = font_names()
        others = ["同主字体", *[font for font in fonts if font != UNSET]]
        return io.Schema(
            node_id="LoulanArtCover", display_name="楼兰艺术字 · 杂志封面", category="Loulan / 楼兰艺术字",
            description="接入图片即可运行。在封面工作室按分类或景别浏览 100 套人像版式，可选用示例文案。白底人物可用白底扩版，其他照片可接白色主体遮罩。",
            search_aliases=["杂志", "时尚海报", "Magazine Cover", "Loulan Cover", "SVG 贴纸", "Emoji", "PNG 贴纸", "立体字"],
            inputs=[
                io.Image.Input("image", display_name="模特图"),
                io.Mask.Input("protect", display_name="主体遮罩", optional=True,
                              tooltip="白色为前景，仅遮挡指定在人物后方的图层。白底扩版时也可用作抠图遮罩。"),
                io.Combo.Input("layout", display_name="封面版式", options=[*BUILTINS, "随机版式", "自定义版式"],
                               default=next(iter(BUILTINS))),
                io.Int.Input("seed", display_name="版式种子", default=42, min=0, max=2**53-1, control_after_generate=False),
                io.Combo.Input("font", display_name="主字体", options=fonts, default=fonts[0],
                               tooltip="默认使用内置思源宋体。自选字体缺少的字符会用内置字体补齐。"),
                io.Combo.Input("body_font", display_name="正文字体", options=others, default=others[0]),
                io.Combo.Input("accent_font", display_name="强调字体", options=others, default=others[0]),
                io.Combo.Input("framing", display_name="底图适配", options=MODES, default="原图"),
                io.Combo.Input("ratio", display_name="画幅比例", options=list(RATIOS), default="3:4"),
                io.Float.Input("zoom", display_name="人物缩放", min=.4, max=2, step=.01, default=1),
                io.Float.Input("shift_x", display_name="横移", min=-1, max=1, step=.005, default=0),
                io.Float.Input("shift_y", display_name="纵移", min=-1, max=1, step=.005, default=0),
                io.Boolean.Input("barcode", display_name="显示装饰条码", default=True),
                *[io.String.Input(key, display_name=label, default=text, dynamic_prompts=False,
                                  multiline="\n" in text) for key, (label,text) in TEXT.items()],
                io.String.Input("template_json", display_name="自定义版式 JSON", default="", advanced=True,
                                dynamic_prompts=False, tooltip="封面工作室的修改会嵌入工作流。"),
            ],
            outputs=[io.Image.Output(display_name="封面"), io.Image.Output(display_name="透明版面 RGBA"),
                     io.Mask.Output(display_name="版面遮罩"), io.String.Output(display_name="版式信息 JSON")]
        )

    @classmethod
    def execute(cls, image, seed, protect=None, **options):
        if protect is not None:
            if protect.ndim == 2:
                protect = protect.unsqueeze(0)
            if len(protect) not in (1,len(image)):
                raise ValueError("主体遮罩请提供一份，或与模特图数量相同。")
        results, overlays, reports = [], [], []
        bar = ProgressBar(len(image))
        for i, frame in enumerate(image):
            mask = None if protect is None else bitmap(protect[i % len(protect)])
            poster, layer, report = draw_cover(bitmap(frame), protect=mask, seed=seed+i, **options)
            results.append(tensor(poster))
            overlays.append(tensor(layer))
            reports.append(report)
            bar.update_absolute(i+1)
        rgba = torch.cat(overlays)
        return io.NodeOutput(torch.cat(results), rgba, rgba[..., 3].contiguous(), json.dumps(reports, ensure_ascii=False))


def cover_proof(payload, validate):
    options = validate(payload, ArtCover)
    if any(len(options[key]) > 512 for key in TEXT):
        raise ValueError("封面工作室每个文案框最多预览 512 字。")
    photo = payload.get("photo")
    if photo is not None:
        if not isinstance(photo, str) or not photo.startswith("data:image/jpeg;base64,"):
            raise ValueError("请使用 JPEG 缩略图。")
        with Image.open(BytesIO(b64decode(photo.split(",", 1)[1], validate=True)), formats=["JPEG"]) as src:
            if max(src.size) > 1024:
                raise ValueError("请使用最长边不超过 1024 的预览图。")
            source = src.convert("RGB")
    else:
        source = Image.new("RGB", (600,800), "white")
    poster, _, info = draw_cover(source, **options)
    buffer = BytesIO()
    poster.save(buffer, format="PNG", compress_level=2)
    return buffer.getvalue(), {key: info[key] for key in ("index", "width", "height")}


def register_cover_routes(routes, validate):
    slots = asyncio.Semaphore(2)

    @routes.get("/loulan-art/covers")
    async def covers(request):
        return web.json_response(BUILTINS)

    @routes.get("/loulan-art/cover-catalog")
    async def cover_catalog(request):
        return web.json_response(CATALOG)

    @routes.post("/loulan-art/cover-proof")
    async def proof(request):
        if request.content_type != "application/json" or not 0 < (request.content_length or 0) <= 4_000_000:
            raise web.HTTPBadRequest(text="请提供 4 MB 以内的 JSON 预览参数。")
        try:
            values = await request.json()
            async with slots:
                content, meta = await asyncio.to_thread(cover_proof, values, validate)
        except (ValueError, OSError, RecursionError, Image.DecompressionBombError) as exc:
            raise web.HTTPBadRequest(text=str(exc)[:180].encode("utf-8","replace").decode()) from exc
        return web.Response(body=content, content_type="image/png",
                            headers={"X-Loulan-Cover": json.dumps(meta), "Cache-Control": "no-store"})
