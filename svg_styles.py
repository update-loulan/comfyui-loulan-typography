"""Import SVG paint attributes. Geometry is never executed or saved verbatim."""
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from PIL import ImageColor

from .effects import Style


_DIRECTORY = Path(__file__).resolve().parent / "SVG"
_LIMIT = 2 * 1024 * 1024
_SHAPES = {"text", "tspan", "use", "path", "rect", "circle", "ellipse", "polygon", "polyline", "line"}
_ELEMENTS = _SHAPES | {
    "svg", "title", "desc", "defs", "g", "symbol", "clipPath", "mask", "linearGradient",
    "stop", "filter", "feDropShadow", "feOffset", "feGaussianBlur", "feColorMatrix",
    "feComposite", "feFlood", "feBlend", "feMerge", "feMergeNode", "feMorphology",
}
_URL = re.compile(r"url\(\s*['\"]?#([^\s'\")]+)['\"]?\s*\)", re.I)
_EXTRA = ("angle", "shadow", "shadow_x", "shadow_y", "shadow_blur", "glow", "glow_blur",
          "inner", "inner_x", "inner_y", "inner_blur", "side", "depth")


def _number(value):
    value = str(value).strip()
    if len(value) > 64:
        raise ValueError("SVG 数值过长。")
    x = float(value.removesuffix("px").removesuffix("%"))
    if not math.isfinite(x) or abs(x) > 1e9:
        raise ValueError("SVG 参数超出有效范围。")
    return x / 100 if value.endswith("%") else x


def _length(value, em, signed=False):
    # Font units are converted to percent of an em. Limit the raster padding.
    value = str(value).strip()
    x = _number(value) * (100 if value.endswith("%") else 100 / em)
    return min(60, max(-60, x)) if signed else min(25, max(0, x))


def _byte(x):
    return round(min(1, max(0, x)) * 255)


def _color(value, opacity=1):
    value = value.strip()
    if value in ("transparent", "none"):
        return "#00000000"
    if opacity == 1 and re.fullmatch(r"#[a-fA-F0-9]{6}(?:[a-fA-F0-9]{2})?", value):
        return value
    if value.lower().startswith("rgba(") and value.endswith(")"):
        channels, _, alpha = value[5:-1].rpartition(",")
        opacity *= _number(alpha)
        value = f"rgb({channels})"
    r, g, b, a = ImageColor.getcolor(value, "RGBA")
    if not all(0 <= x <= 255 for x in (r, g, b, a)):
        raise ValueError("SVG 色值必须在 0 到 255 之间。")
    alpha = _byte(a / 255 * opacity)
    return f"#{r:02X}{g:02X}{b:02X}" + (f"{alpha:02X}" if alpha < 255 else "")


def _document(source):
    if len(source) > _LIMIT or len(source.encode("utf-8")) > _LIMIT:
        raise ValueError("SVG 模板不能超过 2 MB。")
    if "\x00" in source or re.search(r"<!\s*(?:DOCTYPE|ENTITY)|<\?(?!xml\s)", source, re.I):
        raise ValueError("不支持 XML 实体、DTD 或处理指令。")
    if source.count("<") > 8192:
        raise ValueError("SVG 模板元素过多。")
    try:
        root = ET.fromstring(source.strip())
    except ET.ParseError as exc:
        raise ValueError(f"SVG 格式错误，{exc}") from exc

    ids = {}
    for i, element in enumerate(root.iter()):
        element.tag = element.tag.removeprefix("{http://www.w3.org/2000/svg}")
        if i >= 4096:
            raise ValueError("SVG 模板元素过多。")
        if element.tag not in _ELEMENTS:
            raise ValueError(f"不支持此 SVG 元素 {element.tag[:64]}。")
        attrs = element.attrib
        inline = attrs.pop("style", "")
        for rule in inline.split(";"):
            key, sep, value = rule.partition(":")
            if sep:
                attrs[key.strip()] = value.strip()
        for key, value in attrs.items():
            key = key.rsplit("}", 1)[-1].lower()
            if (key.startswith("on") or key in {"base", "src"} or (key == "href" and not value.startswith("#"))
                    or ("url(" in value.lower() and not _URL.fullmatch(value))):
                raise ValueError("SVG 模板仅支持本地引用，禁止事件和外部链接。")
        if "id" in attrs:
            ids[attrs["id"]] = element
    if root.tag != "svg":
        raise ValueError("根元素必须是 svg。")
    return root, ids


def _href(element, ids):
    ref = element.get("href") or element.get("{http://www.w3.org/1999/xlink}href")
    if ref and ref[1:] not in ids:
        raise ValueError(f"缺少 SVG 引用 {ref[:64]}。")
    return ids[ref[1:]] if ref else None


def _layers(group, ids, inherited, level=0):
    if level > 48:
        raise ValueError("SVG 分组嵌套过深。")
    for node in group:
        if node.tag != "g" and node.tag not in _SHAPES:
            continue
        attrs = inherited | node.attrib
        if node.tag == "use":
            target = _href(node, ids)
            if target is not None:
                attrs.update(target.attrib)
        if node.tag in _SHAPES:
            yield attrs
        if len(node):
            yield from _layers(node, ids, attrs, level+1)


def _paint(value, ids, opacity):
    ref = _URL.fullmatch(value)
    if not ref:
        return (_color(value, opacity),), (), None
    gradient = ids.get(ref[1])
    if gradient is None or gradient.tag != "linearGradient":
        raise ValueError(f"找不到线性渐变 {ref[1][:64]}。")
    base = _href(gradient, ids)
    attrs = gradient.attrib if base is None else base.attrib | gradient.attrib
    dx = _number(attrs.get("x2", "1")) - _number(attrs.get("x1", "0"))
    dy = _number(attrs.get("y2", "0")) - _number(attrs.get("y1", "0"))
    angle = math.degrees(math.atan2(dy, dx))
    colors, stops = [], []
    for stop in (base if base is not None and not len(gradient) else gradient):
        if stop.tag != "stop":
            continue
        alpha = opacity * _number(stop.get("stop-opacity", "1"))
        colors.append(_color(stop.get("stop-color", "black"), alpha))
        off = _number(stop.get("offset", "0"))
        stops.append(min(1, max(stops[-1] if stops else 0, off)))
    if not 1 <= len(colors) <= 64:
        raise ValueError("每个渐变需包含 1 到 64 个色标。")
    return tuple(colors), (() if attrs.get("data-even") == "1" else tuple(stops)), angle


def _filter(effect, em):
    """Recognise common Sketch offset/blur/colour-matrix chains."""
    name = effect.get("id", "").lower()
    inner = "inner" in name
    x = y = blur = 0
    color = "#000000"
    for item in effect:
        if item.tag in ("feOffset", "feDropShadow"):
            x = _length(item.get("dx", 0), em, True)
            y = _length(item.get("dy", 0), em, True)
        if item.tag in ("feGaussianBlur", "feDropShadow"):
            blur = _length(re.split(r"[,\s]", item.get("stdDeviation", "0").strip(), maxsplit=1)[0], em)
        if item.tag in ("feFlood", "feDropShadow"):
            color = _color(item.get("flood-color", "black"), _number(item.get("flood-opacity", 1)))
        if item.tag == "feComposite" and item.get("operator") == "arithmetic" and item.get("k2") == "-1":
            inner = True
        if item.tag == "feColorMatrix" and item.get("type", "matrix") == "matrix":
            values = item.get("values", "")
            if len(values) > 2048:
                raise ValueError("SVG 颜色矩阵过长。")
            matrix = [_number(v) for v in values.replace(",", " ").split()]
            if len(matrix) == 20:
                color = "#" + "".join(f"{_byte(matrix[i]):02X}" for i in (4, 9, 14, 18))
    if inner:
        return dict(inner=color, inner_x=x, inner_y=y, inner_blur=blur)
    if "glow" in name or (x == y == 0 and "shadow" not in name):
        return dict(glow=color, glow_blur=blur)
    return dict(shadow=color, shadow_x=x, shadow_y=y, shadow_blur=blur)


def parse_svg(source: str) -> Style:
    root, ids = _document(source)
    fields = {}
    for attrs in _layers(root, ids, root.attrib):
        em = max(.01, _number(attrs.get("font-size", 100)))
        opacity = _number(attrs.get("opacity", 1))
        for kind in ("fill", "stroke"):
            value = attrs.get(kind, "none")
            if value == "none":
                continue
            alpha = opacity * _number(attrs.get(kind + "-opacity", 1))
            colors, stops, angle = _paint(value, ids, alpha)
            fields[kind] = colors
            if kind == "fill":
                fields["stops"] = stops
                if angle is not None:
                    fields["angle"] = angle
            else:
                fields["stroke_stops"] = stops
                fields["stroke_width"] = _length(attrs.get("stroke-width", 1), em)
        ref = _URL.fullmatch(attrs.get("filter", ""))
        if ref:
            effect = ids.get(ref[1])
            if effect is None or effect.tag != "filter":
                raise ValueError(f"找不到 SVG 滤镜 {ref[1][:64]}。")
            fields.update(_filter(effect, em))
    if not fields:
        raise ValueError("SVG 中没有可用的文字或图形样式。")
    fields.setdefault("fill", ("#00000000",))
    for key in _EXTRA:
        value = root.get("data-" + key.replace("_", "-"))
        if value is not None:
            if key in {"shadow", "inner", "glow", "side"}:
                fields[key] = _color(value)
            elif key == "angle":
                fields[key] = _number(value)
            else:
                fields[key] = _length(value, 100, key.endswith(("_x", "_y")))
    return Style(**fields)


def style_to_svg(style: Style) -> str:
    """A portable colour sample with extra effect parameters retained in data-*."""
    root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 640 240")
    for key in _EXTRA:
        value = getattr(style, key)
        root.set("data-" + key.replace("_", "-"), _color(value) if isinstance(value, str) else str(value))
    defs = ET.SubElement(root, "defs")
    label = ET.SubElement(root, "text", x="320", y="154", style="font-size:100px;font-weight:900",
                          **{"text-anchor": "middle", "stroke-width": str(style.stroke_width),
                             "stroke-linejoin": "round", "paint-order": "stroke fill"})
    label.text = "LOULAN"
    angle = math.radians(style.angle)
    dx, dy = math.cos(angle) * .5, math.sin(angle) * .5
    for kind, colors, offsets in (("fill", style.fill, style.stops), ("stroke", style.stroke, style.stroke_stops)):
        if len(colors) == 1:
            label.set(kind, _color(colors[0]))
            continue
        gradient = ET.SubElement(defs, "linearGradient", id=kind, x1=str(.5-dx), x2=str(.5+dx),
                                 y1=str(.5-dy), y2=str(.5+dy))
        if not offsets:
            gradient.set("data-even", "1")
            offsets = [i / (len(colors) - 1) for i in range(len(colors))]
        for offset, color in zip(offsets, colors, strict=True):
            ET.SubElement(gradient, "stop", offset=str(offset), **{"stop-color": _color(color)})
        label.set(kind, f"url(#{kind})")
    shadow = ET.SubElement(defs, "filter", id="preview", x="-50%", y="-50%", width="200%", height="200%")
    for x, y, blur, color in ((style.depth, style.depth, 0, style.side),
                              (0, 0, style.glow_blur, style.glow),
                              (style.shadow_x, style.shadow_y, style.shadow_blur, style.shadow)):
        if x or y or blur:
            ET.SubElement(shadow, "feDropShadow", dx=str(x), dy=str(y), stdDeviation=str(blur),
                          **{"flood-color": _color(color)})
    if len(shadow):
        label.set("filter", "url(#preview)")
    else:
        defs.remove(shadow)
    ET.indent(root)
    return ET.tostring(root, encoding="unicode")


def _valid_name(name):
    return (re.fullmatch(r"[\w-][\w .-]{0,95}\.svg", name, re.I)
            and not re.match(r"(?:con|prn|aux|nul|(?:com|lpt)[0-9¹²³]) *\.", name, re.I))


def svg_names() -> list[str]:
    if not _DIRECTORY.is_dir() or _DIRECTORY.resolve() != _DIRECTORY:
        return []
    return sorted((p.name for p in _DIRECTORY.iterdir() if _valid_name(p.name)
                   and p.is_file() and not p.is_symlink()), key=str.casefold)


def load_svg(name: str) -> Style:
    if name not in svg_names():
        raise ValueError("请选择 SVG 目录中的有效模板。")
    with (_DIRECTORY / name).open("rb") as stream:
        source = stream.read(_LIMIT + 1)
    return parse_svg(source.decode("utf-8-sig"))


def save_svg(name: str, source: str) -> str:
    if not name.lower().endswith(".svg"):
        name += ".svg"
    if not _valid_name(name) or _DIRECTORY.resolve() != _DIRECTORY:
        raise ValueError("文件名仅支持中英文、数字、空格、点、横线和下划线，请勿使用路径或保留名。")
    # Only save the extracted style. Do not persist user-supplied XML.
    normalized = style_to_svg(parse_svg(source))
    _DIRECTORY.mkdir(exist_ok=True)
    try:
        with (_DIRECTORY / name).open("x", encoding="utf-8") as stream:
            stream.write(normalized)
    except FileExistsError:
        raise ValueError(f"模板 {name} 已存在，请换个名字。") from None
    return name
