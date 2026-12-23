"""ComfyUI color cards, an interactive harmony picker and a bounded preview API."""
import asyncio
from base64 import b64decode
from dataclasses import replace
from io import BytesIO
import json

from aiohttp import web
from comfy_api.latest import io
import numpy as np
from PIL import Image, ImageColor

from .colors import (analyze, color_card, color_library, color_stats, contrast_style, harmony,
                     parse_swatches, resolve_color)
from .effects import Style
from .studio import bitmap, tensor


CATEGORY = "Loulan / 楼兰艺术字"
SOURCES = ["图像取色", "自定义色卡"]
SCHEMES = ["互补色", "类似色", "三等分色", "分裂互补色", "单色调"]
ROLES = {"main": "主色", "secondary": "辅助色", "ink": "填充色", "edge": "描边色", "shade": "阴影色"}


def _library_input():
    return io.String.Input("library", display_name="自定义色号库", default="", optional=True,
                           multiline=True, dynamic_prompts=False, advanced=True,
                           tooltip="每行填 色号 = #RRGGBB。潘通、RAL 等色号仅匹配你提供的色库。")


def _style_output():
    return io.Custom("LOULAN_TEXT_STYLE").Output(display_name="文字样式")


def _palette(source, image, count, colors, library, roles):
    manual = source == "自定义色卡"
    if manual:
        _, lookup = color_library(library)
        entries = parse_swatches(colors, lookup)
        if not entries:
            raise ValueError("请先打开色卡编辑器导入或填写颜色。")
        chips = [item["hex"] for item in entries]
        # Each chip has equal weight in a user-authored card, including repeated chips.
        report = color_stats(np.array([ImageColor.getrgb(c) for c in chips], dtype=np.uint8))
        report["colors"] = [(chip, 1 / len(chips)) for chip in chips]
    elif source == "图像取色":
        if image is None:
            raise ValueError("请连接图像，或切换至「自定义色卡」并添加颜色。")
        report = analyze(bitmap(image[0]), count)
        chips = [chip for chip, _ in report["colors"]]
        entries = [{"name": "", "hex": chip} for chip in chips]
    else:
        raise ValueError("请选择图像取色或自定义色卡。")

    def pick(role, fallback):
        index = roles[role]
        if type(index) is not int or not 0 <= index <= len(chips):
            raise ValueError(f"{ROLES[role]}序号超出范围，当前共 {len(chips)} 色，设为 0 可自动选择。")
        return chips[index-1] if index else fallback

    main = pick("main", chips[0])
    other = next((c for c in chips if c != main), main)
    if not manual and not roles["main"]:
        other = report["secondary"]
    secondary = pick("secondary", other)
    report.update(dominant=main, secondary=secondary, swatches=entries, source=source)
    style = contrast_style(report)
    ink = pick("ink", main if manual else style.fill[0])
    edge = pick("edge", secondary if manual else style.stroke[0])
    shade_default = chips[2] if len(chips) > 2 else secondary
    shade = pick("shade", shade_default if manual else style.shadow[:7])
    report.update(fill=ink, stroke=edge, shadow=shade)
    style = replace(style, fill=(ink,), stroke=(edge,), shadow=shade + style.shadow[7:])
    return report, style, color_card(chips)


class ArtPalette(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="LoulanArtPalette", display_name="楼兰艺术字 · 画面取色", category=CATEGORY,
            search_aliases=["Loulan Palette", "智能拾色", "颜色分析", "自定义色卡", "色库"],
            description="提取首图配色，或导入、自制色卡。可指定主色、辅助色和三个文字颜色。序号从 1 开始，0 自动。",
            inputs=[
                io.Image.Input("image", display_name="图像", optional=True),
                io.Int.Input("count", display_name="提取色数", default=6, min=2, max=16),
                io.Combo.Input("source", display_name="色卡来源", options=SOURCES, default=SOURCES[0], optional=True),
                io.String.Input("colors", display_name="自定义色卡", default="", optional=True,
                                multiline=True, dynamic_prompts=False,
                                tooltip="每行一个 HEX、RGB、HSL、HSV、CMYK 或自定义色号，最多 256 色。"),
                _library_input(),
                *[io.Int.Input(key, display_name=f"{title}序号 · 0 自动", default=0, min=0, max=256,
                               optional=True, advanced=True) for key, title in ROLES.items()],
            ],
            outputs=[_style_output(), io.Image.Output(display_name="色卡"),
                     *[io.String.Output(display_name=label) for label in ROLES.values()],
                     io.Float.Output(display_name="平均明度"), io.Float.Output(display_name="平均饱和度"),
                     io.String.Output(display_name="颜色报告 JSON")]
        )

    @classmethod
    def execute(cls, image=None, count=6, source="图像取色", colors="", library="",
                main=0, secondary=0, ink=0, edge=0, shade=0):
        roles = dict(main=main, secondary=secondary, ink=ink, edge=edge, shade=shade)
        report, style, card = _palette(source, image, count, colors, library, roles)
        return io.NodeOutput(style, tensor(card), report["dominant"], report["secondary"], report["fill"],
                             report["stroke"], report["shadow"], report["brightness"], report["saturation"],
                             json.dumps(report, ensure_ascii=False))


def _wheel(base, second, scheme, lookup):
    base = resolve_color(base, lookup)
    derived = harmony(base)
    if scheme == "自定义":
        selected = resolve_color(second, lookup)
    elif scheme in SCHEMES:
        selected = derived[SCHEMES.index(scheme)]
    else:
        raise ValueError("未知配色方案。")
    return dict(base=base, second=selected, scheme=scheme, schemes=derived)


class ArtHarmony(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="LoulanArtHarmony", display_name="楼兰艺术字 · 配色轮", category=CATEGORY,
            search_aliases=["Loulan Color Wheel", "色轮", "自选颜色"],
            description="在色轮上选择基色。可套用五种配色方案，也可在自定义模式下独立选择渐变终色。",
            inputs=[
                io.String.Input("base", display_name="基色 / 色号", default="#FF7459", dynamic_prompts=False),
                io.Combo.Input("scheme", display_name="渐变配色", options=[*SCHEMES, "自定义"], default=SCHEMES[0]),
                io.String.Input("second", display_name="自定义终色", default="#59E4FF", dynamic_prompts=False,
                                optional=True),
                _library_input(),
            ],
            outputs=[_style_output(), io.Image.Output(display_name="配色轮"),
                     *[io.String.Output(display_name=s) for s in SCHEMES],
                     io.String.Output(display_name="基色 HEX"), io.String.Output(display_name="终色 HEX"),
                     io.String.Output(display_name="配色报告 JSON")]
        )

    @classmethod
    def execute(cls, base, scheme, second="#59E4FF", library=""):
        _, lookup = color_library(library)
        report = _wheel(base, second, scheme, lookup)
        base, selected, colors = report["base"], report["second"], report["schemes"]
        style = Style(fill=(base, selected), angle=60, stroke=("#161929",), stroke_width=2,
                      shadow="#080B1988", shadow_y=4, shadow_blur=2)
        card = color_card([base, *colors], wheel=True, selected=selected)
        return io.NodeOutput(style, tensor(card), *colors, base, selected, json.dumps(report, ensure_ascii=False))


def _sample(data, count):
    prefix = "data:image/png;base64,"
    if (type(count) is not int or not 2 <= count <= 16 or not isinstance(data, str)
            or not data.startswith(prefix) or len(data) > 400_000):
        raise ValueError("请提供不超过 224 × 224 的 PNG 缩略图，提取色数为 2 至 16。")
    raw = b64decode(data[len(prefix):], validate=True)
    if len(raw) < 24 or any(not 1 <= int.from_bytes(raw[i:i+4], "big") <= 224 for i in (16, 20)):
        raise ValueError("色卡缩略图尺寸无效。")
    with Image.open(BytesIO(raw), formats=("PNG",)) as image:
        if max(image.size) > 224:
            raise ValueError("色卡缩略图过大。")
        return [{"name": "", "hex": c} for c, _ in analyze(image, count)["colors"]]


def color_preview(payload):
    if not isinstance(payload, dict):
        raise ValueError("请使用 JSON 对象提交配色。")
    library, lookup = color_library(payload.get("library", ""))
    if "sample" in payload:
        colors = _sample(payload["sample"], payload.get("count", 6))
    else:
        colors = parse_swatches(payload.get("colors", ""), lookup)
    result = dict(colors=colors, library=library)
    if "base" in payload:
        scheme = payload.get("scheme", "自定义" if payload.get("second") else SCHEMES[0])
        result.update(_wheel(payload["base"], payload.get("second", ""), scheme, lookup))
    return result


def register_color_routes(routes):
    slots = asyncio.Semaphore(2)

    @routes.post("/loulan-art/colors")
    async def colors(request):
        if request.content_type != "application/json" or not 0 < (request.content_length or 0) <= 1_048_576:
            raise web.HTTPBadRequest(text="请使用 1 MiB 以内的 JSON 配色参数。")
        try:
            data = await request.json()
            async with slots:
                result = await asyncio.to_thread(color_preview, data)
        except (ValueError, OSError, RecursionError) as exc:
            message = str(exc)[:240].encode("utf-8", "replace").decode()
            raise web.HTTPBadRequest(text=message) from exc
        return web.json_response(result, headers={"Cache-Control": "no-store"})
