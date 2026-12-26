"""ComfyUI V3 bindings for Loulan Artistic Words."""

from comfy_api.latest import io
from comfy.utils import ProgressBar

from .colors import normalized
from .cover_node import ArtCover
from .color_nodes import ArtPalette, ArtHarmony
from .preset_data import CUSTOM, read_style
from .composition import AUTO_STYLES, POSITIONS, Layout, get_style, library
from .effects import PRESETS, Style
from .landscape import PAPERS, landscape
from .studio import BATCH_MODES, captions, gallery, render_batch, tensor
from .svg_styles import parse_svg, save_svg, style_to_svg, svg_names
from .typography import font_names


CATEGORY = "Loulan / 楼兰艺术字"
Artwork = io.Custom("LOULAN_TEXT_STYLE")
DEFAULT_STYLE = next(iter(PRESETS))


def choices(key, label, values, default=None, **kwargs):
    if key == "font":
        kwargs["tooltip"] = "默认使用内置思源宋体。自选字体缺少的字符会用内置字体补齐。"
    return io.Combo.Input(key, display_name=label, options=values, default=default or values[0], **kwargs)


def slider(key, label, default, low=0, high=1, step=.01, advanced=True):
    return io.Float.Input(key, display_name=label, default=default, min=low, max=high, step=step, advanced=advanced)


def headline(default="风起楼兰"):
    return io.String.Input("text", display_name="文案", multiline=True, default=default, dynamic_prompts=False,
                           tooltip="支持手动换行，批量可用 {n}、{n:02}、{n:03}、{total}、{seed}。")


def canvas_color():
    return io.Color.Input("background", display_name="底色", default="#162131")


def style_out():
    return Artwork.Output(display_name="文字样式")


class ArtText(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="LoulanArtText", display_name="楼兰艺术字 · 排版合成", category=CATEGORY,
            search_aliases=["Loulan Artistic Words", "海报", "文字叠加", "透明字", "水印", "SVG 贴纸", "Emoji",
                            "PNG 贴纸", "自由变形", "立体字", "材质填充", "光影特效"],
            description="可独立出图，也可接入底图。白色遮罩区域保护原图。透明字层可直接保存 PNG。",
            inputs=[
                io.Image.Input("image", display_name="底图", optional=True),
                io.Mask.Input("protect", display_name="保护遮罩", optional=True,
                              tooltip="白色区域遮住文字，自动留白模式还会尽量避开这片区域。"),
                Artwork.Input("custom", display_name="外接样式", optional=True, tooltip="连接后优先使用此样式。"),
                headline(), choices("style", "样式", [*AUTO_STYLES, *library(), CUSTOM], DEFAULT_STYLE),
                choices("font", "字体", font_names()),
                choices("position", "位置", POSITIONS),
                io.Int.Input("size", display_name="字号上限 · 0 自动", default=0, min=0, max=4096),
                choices("direction", "书写", ["横排", "竖排"]),
                choices("mode", "文案批次", BATCH_MODES),
                io.Int.Input("width", display_name="空画布宽", default=1280, min=16, max=8192, step=8),
                io.Int.Input("height", display_name="空画布高", default=720, min=16, max=8192, step=8),
                canvas_color(),
                io.Int.Input("seed", display_name="样式种子", default=42, min=0, max=2**53-1,
                             control_after_generate=False, tooltip="随机预设与随图配色可复现，同批逐张加 1。"),
                slider("opacity", "不透明度", 1, advanced=False),
                choices("align", "行内对齐", ["居左", "居中", "居右"], "居中", advanced=True,
                        tooltip="竖排时分别对应靠上、居中、靠下。"),
                io.Boolean.Input("wrap", display_name="自动换行", default=True, advanced=True),
                slider("tracking", "字距 · em", 0, -.15, 1), slider("leading", "行距 · em", .16, 0, 2),
                slider("rotation", "顺时针角度", 0, -180, 180, 1),
                slider("x", "文字中心 X", .5, -.5, 1.5, .001), slider("y", "文字中心 Y", .5, -.5, 1.5, .001),
                *[slider(key, label+"边距", .08, 0, .99) for key, label in
                  (("left", "左"), ("top", "上"), ("right", "右"), ("bottom", "下"))],
                io.String.Input("custom_preset", display_name="我的预设 JSON", default="", optional=True,
                                advanced=True, dynamic_prompts=False, tooltip="排版台自动写入，可随工作流分享。"),
                io.String.Input("stickers_json", display_name="贴纸 JSON", default="", optional=True,
                                advanced=True, dynamic_prompts=False,
                                tooltip="在排版台粘贴 PNG、SVG 或 Emoji。贴纸随工作流保存，纯字形遮罩只保留文字。"),
                io.String.Input("effects_json", display_name="变形与字效 JSON", default="", optional=True,
                                advanced=True, dynamic_prompts=False,
                                tooltip="在排版台编辑自由变形、立体字、材质与光影。留空沿用原样式。"),
            ],
            outputs=[
                io.Image.Output(display_name="合成图"), io.Image.Output(display_name="透明字层 RGBA"),
                io.Mask.Output(display_name="含特效遮罩"), io.Mask.Output(display_name="纯字形遮罩"),
                io.String.Output(display_name="排版信息 JSON"),
            ]
        )

    @classmethod
    def execute(cls, text, style, width, height, background, seed, mode, image=None, protect=None, custom=None,
                custom_preset="", stickers_json="", effects_json="", **layout):
        label = None
        if custom is None and style == CUSTOM:
            label, custom = read_style(custom_preset)
        count = max(len(captions(text, mode)), len(image) if image is not None else 1,
                    len(protect) if protect is not None and protect.ndim == 3 else 1)
        bar = ProgressBar(count) if count > 1 else None
        return io.NodeOutput(*render_batch(text, custom or style, Layout(**layout), width, height, background,
                                           seed, mode, image, protect, bar.update_absolute if bar else None, label,
                                           stickers_json=stickers_json, effects_json=effects_json))


def color(key, label, default, advanced=False):
    return io.Color.Input(key, display_name=label, default=default, advanced=advanced)


def dimension(key, label, default, offset=False, advanced=True):
    return slider(key, label + " %", default, -20 if offset else 0, 20 if offset else 15, .1, advanced)


def with_alpha(colour, opacity):
    return normalized(colour) + f"{round(opacity * 255):02X}"


class ArtStyle(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="LoulanArtStyle", display_name="楼兰艺术字 · 样式设计", category=CATEGORY,
            search_aliases=["Loulan Style", "描边", "渐变", "立体"],
            description="尺寸按字号百分比计算，设为 0 可关闭效果。接到排版合成或 SVG 试样与收藏。",
            inputs=[
                choices("fill_mode", "填充方式", ["渐变", "纯色", "镂空"]),
                color("fill", "填充起色", "#FFF5C9"), color("end", "填充止色", "#F2984B"),
                slider("angle", "渐变角度", 90, -180, 180, 1, False),
                color("stroke", "描边", "#592532"),
                dimension("stroke_width", "描边宽度", 2, advanced=False),
                color("side", "立体侧面", "#A5372C"),
                dimension("depth", "立体厚度", 4, advanced=False),
                color("shadow", "阴影", "#110C22"),
                slider("shadow_opacity", "阴影浓度", .65, advanced=False),
                dimension("shadow_x", "阴影横移", 1, True), dimension("shadow_y", "阴影纵移", 7, True),
                dimension("shadow_blur", "阴影模糊", 3),
                io.Boolean.Input("stroke_gradient", display_name="渐变描边", default=False, advanced=True),
                color("stroke_end", "描边止色", "#E07A4A", True),
                slider("stroke_opacity", "描边浓度", 1),
                color("glow", "外发光", "#FEAA3C", True), slider("glow_opacity", "发光浓度", .7),
                dimension("glow_blur", "发光范围", 0),
                color("inner", "内阴影", "#963A29", True), slider("inner_opacity", "内阴影浓度", .5),
                dimension("inner_x", "内阴影横移", 0, True), dimension("inner_y", "内阴影纵移", 1, True),
                dimension("inner_blur", "内阴影模糊", 1),
                *[io.String.Input(key, display_name=label, optional=True, force_input=True)
                  for key, label in (("ink_hex", "覆盖填充色"), ("edge_hex", "覆盖描边色"), ("shade_hex", "覆盖阴影色"))],
            ], outputs=[style_out(), io.String.Output(display_name="SVG 源码")]
        )

    @classmethod
    def execute(cls, fill_mode, fill, end, angle, stroke, stroke_width, side, depth, shadow, shadow_opacity,
                shadow_x, shadow_y, shadow_blur, stroke_gradient, stroke_end, stroke_opacity, glow, glow_opacity,
                glow_blur, inner, inner_opacity, inner_x, inner_y, inner_blur, ink_hex=None, edge_hex=None, shade_hex=None):
        start = normalized(ink_hex or fill)
        fills = {"纯色": (start,), "渐变": (start, normalized(end)), "镂空": ("#00000000",)}
        outline = (edge_hex or stroke, stroke_end) if stroke_gradient else (edge_hex or stroke,)
        style = Style(fill=fills[fill_mode], angle=angle, stroke=tuple(with_alpha(c, stroke_opacity) for c in outline),
                      stroke_width=stroke_width, side=normalized(side), depth=depth,
                      shadow=with_alpha(shade_hex or shadow, shadow_opacity), shadow_x=shadow_x, shadow_y=shadow_y,
                      shadow_blur=shadow_blur, glow=with_alpha(glow, glow_opacity), glow_blur=glow_blur,
                      inner=with_alpha(inner, inner_opacity), inner_x=inner_x, inner_y=inner_y, inner_blur=inner_blur)
        return io.NodeOutput(style, style_to_svg(style))


class ArtSVG(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="LoulanArtSVG", display_name="楼兰艺术字 · SVG 试样与收藏", category=CATEGORY,
            search_aliases=["Loulan SVG", "样式导入", "样式保存"],
            description="外接样式优先，其次是粘贴的 SVG，最后是下拉选项。只有选择保存才会写入新文件。",
            inputs=[
                Artwork.Input("custom", display_name="外接样式", optional=True),
                choices("style", "模板", library()),
                io.String.Input("source", display_name="粘贴 SVG", multiline=True, default="", dynamic_prompts=False),
                choices("action", "操作", ["仅试样", "保存新模板"]),
                io.String.Input("name", display_name="新模板名", default="我的样式"),
                headline(), choices("font", "试样字体", font_names()), canvas_color(),
            ], outputs=[io.Image.Output(display_name="试样图"), style_out(), io.String.Output(display_name="SVG 源码"),
                        io.String.Output(display_name="来源 / 文件名")]
        )

    @classmethod
    def execute(cls, style, source, action, name, text, font, background, custom=None):
        effect = custom or (parse_svg(source) if source.strip() else get_style(style))
        label = "外接样式" if custom else ("粘贴的 SVG" if source.strip() else style)
        svg = style_to_svg(effect)
        proof = render_batch(text, effect, Layout(font=font), 960, 440, background)[0]
        if action == "保存新模板":
            label = save_svg(name, svg)
        return io.NodeOutput(proof, effect, svg, label)


class ArtGallery(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="LoulanArtGallery", display_name="楼兰艺术字 · 样式图鉴", category=CATEGORY,
            search_aliases=["Loulan Gallery", "样式对比"],
            description="一次比较多款样式。可选底图将居中裁剪至卡片比例。编号从 1 开始，批次索引从 0 开始。",
            inputs=[
                io.Image.Input("image", display_name="参考底图", optional=True), headline(),
                choices("font", "字体", font_names()), choices("group", "样式库", ["内置", "SVG", "全部"]),
                io.Int.Input("columns", display_name="每行张数", default=4, min=1, max=8),
                io.Int.Input("card_width", display_name="卡片宽度", default=384, min=192, max=1024, step=16),
                canvas_color(),
            ],
            outputs=[io.Image.Output(display_name="编号总览"), io.Image.Output(display_name="无标签批次"),
                     io.String.Output(display_name="样式清单")]
        )

    @classmethod
    def execute(cls, text, font, group, columns, card_width, background, image=None):
        names = {"内置": list(PRESETS), "SVG": svg_names(), "全部": library()}[group]
        progress = ProgressBar(len(names))
        return io.NodeOutput(*gallery(names, text, font, columns, card_width, background, image, progress.update_absolute))


class ArtPaper(io.ComfyNode):
    @classmethod
    def define_schema(cls):
        return io.Schema(
            node_id="LoulanArtPaper", display_name="楼兰艺术字 · 山水海报底图", category=CATEGORY,
            description="无需模型，按种子绘制层叠山景。将前景遮罩接入排版合成的保护遮罩，可让文字藏入山间。",
            search_aliases=["Loulan Paper", "海报背景", "山水"],
            inputs=[
                choices("paper", "画纸", list(PAPERS)),
                io.Int.Input("width", display_name="宽", default=1280, min=64, max=4096, step=8),
                io.Int.Input("height", display_name="高", default=720, min=64, max=4096, step=8),
                io.Int.Input("seed", display_name="山形种子", default=27, min=0, max=2**53-1, control_after_generate=False),
                slider("horizon", "远山高度位置", .59, .25, .85, advanced=False),
                slider("sun_x", "日月横向", .76, advanced=False),
                slider("sun_y", "日月纵向", .39, advanced=False),
                slider("sun_size", "日月半径比例", .12, 0, .5, advanced=False),
                slider("grain", "纸面颗粒", 3, 0, 15, .5, False),
            ], outputs=[io.Image.Output(display_name="海报底图"), io.Mask.Output(display_name="前景遮罩")]
        )

    @classmethod
    def execute(cls, **options):
        paper, foreground = landscape(**options)
        return io.NodeOutput(tensor(paper), tensor(foreground))


NODES = [ArtText, ArtCover, ArtGallery, ArtStyle, ArtSVG, ArtPalette, ArtHarmony, ArtPaper]
