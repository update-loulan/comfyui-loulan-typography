"""Small, deterministic colour studies used by layout and palette nodes."""
import colorsys
import csv
import json
import math
import re
import unicodedata

import numpy as np
from PIL import Image, ImageColor, ImageDraw

from .effects import Style


def hex_color(rgb):
    # Match the picker’s half-up RGB rounding, even at floating-point hue boundaries.
    return "#%02X%02X%02X" % tuple(int(c + .500000001) for c in rgb[:3])


def _component(text, maximum):
    if not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)%?", text):
        raise ValueError(f"无效的颜色分量 {text[:18]}。")
    limit = 100 if text.endswith("%") else maximum
    value = float(text.removesuffix("%"))
    if not 0 <= value <= limit:
        raise ValueError(f"颜色分量 {text[:18]} 超出 0 到 {limit} 的范围。")
    return value / limit


def normalized(value):
    """Resolve a literal color in sRGB. CMYK percentages are unprofiled."""
    if not isinstance(value, str) or not 0 < len(value.strip()) <= 256:
        raise ValueError("请输入有效的颜色。")
    value = unicodedata.normalize("NFKC", value.strip())
    if re.fullmatch(r"(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", value):
        value = "#" + value

    match = re.fullmatch(r"(rgb|hsl|hsv|hsb|cmyk)\s*(?:\(([^()]*)\)|[:\s]\s*(.+))", value, re.I)
    if match or re.fullmatch(r"[0-9.%+\-,\s]+", value):
        model = match[1].lower() if match else "rgb"
        body = (match[2] or match[3] or "") if match else value
        parts = re.split(r"\s*,\s*|\s+", body.strip())
        if len(parts) != (4 if model == "cmyk" else 3):
            raise ValueError(f"{model.upper()} 分量数不正确。")
        if model == "rgb":
            channels = [_component(p, 255) for p in parts]
        elif model == "cmyk":
            c, m, y, k = [_component(p, 100) for p in parts]
            channels = [(1-ink) * (1-k) for ink in (c, m, y)]
        else:
            h = _component(parts[0].lower().removesuffix("deg").removesuffix("°"), 360)
            s, v = [_component(p, 100) for p in parts[1:]]
            channels = colorsys.hls_to_rgb(h, v, s) if model == "hsl" else colorsys.hsv_to_rgb(h, s, v)
        return hex_color([c * 255 for c in channels])

    try:
        rgb = ImageColor.getrgb(value)
        if any(c < 0 or c > 255 for c in rgb):
            raise ValueError
        return hex_color(rgb)
    except ValueError:
        raise ValueError(f"无法识别「{value[:64]}」。请填写 HEX、RGB、HSL、HSV、CMYK，或先在色库中定义此色号。") from None


def _key(name):
    return " ".join(unicodedata.normalize("NFKC", name).split()).casefold()


def resolve_color(value, lookup):
    if not isinstance(value, str):
        raise ValueError("色值应为文本。")
    return lookup.get(_key(value)) or normalized(value)


def _entry(row):
    if isinstance(row, dict):
        return row.get("name", ""), row.get("hex", row.get("value"))
    if not isinstance(row, str):
        raise ValueError("每项应为颜色文本或带 name 与 hex 的对象。")
    if len(row) > 1024:
        raise ValueError("单行过长，请检查分隔符。")
    row = row.strip().replace("，", ",")
    if "=" in row:
        return row.split("=", 1)
    if "\t" in row:
        fields = row.split("\t")
        if len(fields) == 4:
            return fields[0], ",".join(fields[1:])
        if len(fields) == 2:
            return fields
    if "," in row and not re.match(r"^(?:rgb|hsl|hsv|hsb|cmyk)\s*[( :]", row, re.I):
        fields = next(csv.reader([row], skipinitialspace=True))
        if len(fields) == 4:
            return fields[0], ",".join(fields[1:])
        if len(fields) == 2:
            return fields
    split = re.fullmatch(r"(.+?)\s+(#[0-9A-Fa-f]+)", row)
    return (split[1], split[2]) if split else ("", row)


def parse_swatches(source, lookup=None, limit=256):
    """Preserve ordering and repeated chips. Use the caller's own spot-color table."""
    if isinstance(source, str):
        source = source.lstrip("\ufeff").strip()
        if source.startswith(("[", "{")):
            try:
                source = json.loads(source)
            except (ValueError, RecursionError):
                raise ValueError("色卡 JSON 格式不正确。") from None
        else:
            source = [line for line in source.splitlines() if line.strip()]
            if source and re.fullmatch(r"(?:name|code|名称|色号)\s*[, \t]\s*(?:hex|value|色值|r,g,b)", source[0], re.I):
                source.pop(0)
    if isinstance(source, dict):
        source = [{"name": k, "hex": v} for k, v in source.items()]
    if not isinstance(source, list):
        raise ValueError("请逐行填写颜色，或导入 JSON 数组或色号映射表。")
    if len(source) > limit:
        raise ValueError(f"数量超过上限 {limit} 色。")
    entries = []
    for i, row in enumerate(source, 1):
        try:
            name, value = _entry(row)
            if not isinstance(name, str) or len(name.strip()) > 128:
                raise ValueError("色名应为 128 个字符以内的文本。")
            color = resolve_color(value, lookup or {})
            if not name.strip() and lookup and _key(value) in lookup:
                name = value
            entries.append({"name": name.strip(), "hex": color})
        except (ValueError, csv.Error) as exc:
            raise ValueError(f"第 {i} 色：{exc}") from exc
    return entries


def color_library(source):
    entries = parse_swatches(source, limit=4096)
    lookup = {}
    for entry in entries:
        key = _key(entry["name"])
        if not key:
            raise ValueError("色库每项都需命名，例如「品牌蓝 = #123ABC」。无名称的颜色请导入色卡。")
        if key in lookup and lookup[key] != entry["hex"]:
            raise ValueError(f"色号「{entry['name']}」对应多个不同色值，请先消除冲突。")
        lookup[key] = entry["hex"]
    return entries, lookup


def luminance(rgb):
    s = np.asarray(rgb, np.float32) / 255
    return np.where(s <= 0.04045, s / 12.92, ((s + 0.055) / 1.055) ** 2.4) @ [0.2126, 0.7152, 0.0722]


def hsv(color):
    return colorsys.rgb_to_hsv(*(c / 255 for c in ImageColor.getrgb(color)[:3]))


def tint(hue, saturation, value):
    return hex_color([255 * c for c in colorsys.hsv_to_rgb(hue % 1, saturation, value)])


def color_family(color):
    hue, saturation, value = hsv(color)
    if value < .14:
        return "black"
    if saturation < .12:
        return "white" if value > .86 else "gray"
    angle = hue * 360
    if 12 <= angle < 50 and value < .62:
        return "brown"
    for end, name in [(15, "red"), (42, "orange"), (70, "yellow"), (160, "green"),
                      (196, "cyan"), (256, "blue"), (300, "purple"), (346, "pink")]:
        if angle < end:
            return name
    return "red"


def harmony(color):
    h, s, v = hsv(color)
    return [tint(h + angle / 360, s, v) for angle in (180, 30, 120, 150)] + [
        tint(h, s, v * 0.62 if v > 0.6 else 0.4 + v * 0.6)
    ]


def color_stats(rgb):
    top = rgb.max(axis=1).astype(np.float32)
    sat = (top - rgb.min(axis=1)) / np.maximum(top, 1)
    return dict(brightness=float(top.mean() / 255), saturation=float(sat.mean()),
                luminance=float(luminance(rgb).mean()))


def analyze(image, count=6):
    """Quantize a small representative sample. Transparent pixels carry no colour."""
    sample = image.copy()
    sample.thumbnail((224, 224), Image.Resampling.BOX)
    pixels = np.asarray(sample.convert("RGBA")).reshape(-1, 4)
    rgb = pixels[pixels[:, 3] > 12, :3]
    if not len(rgb):
        rgb = np.zeros((1, 3), np.uint8)
    pal = Image.fromarray(rgb[:, None, :]).quantize(count, dither=Image.Dither.NONE)
    lookup = pal.getpalette()
    colors = []
    for n, i in sorted(pal.getcolors(), reverse=True):
        colors.append((hex_color(lookup[3*i:3*i+3]), round(n / len(rgb), 5)))
    main = colors[0][0]
    main_rgb = np.array(ImageColor.getrgb(main))
    secondary = next((c for c, _ in colors[1:] if np.linalg.norm(main_rgb - ImageColor.getrgb(c)) > 65),
                     harmony(main)[-1])
    return dict(dominant=main, secondary=secondary, colors=colors, **color_stats(rgb))


def contrast_style(report):
    """Tint near-black and near-white inks with the source hue."""
    hue, sat, _ = hsv(report["dominant"])
    light = tint(hue, sat * 0.09, 1)
    dark = tint(hue, sat * 0.52, 0.098)
    ink, edge = (light, dark) if report["luminance"] < 0.179 else (dark, light)
    return Style(fill=(ink,), stroke=(edge,), stroke_width=2.2, shadow=dark + "70",
                 shadow_x=0, shadow_y=2.5, shadow_blur=2)


def color_card(colors, *, wheel=False, selected=None):
    """Font-free swatches; exact names, values and roles are in the report."""
    result = Image.new("RGB", (960, 432), "#14171D")
    draw = ImageDraw.Draw(result)
    start = 16
    if wheel:
        selected = selected or colors[1]
        cx, cy = 205, 216
        for angle in range(360):
            draw.arc((cx-165, cy-165, cx+165, cy+165), angle-90, angle-88,
                     tint(angle/360, .74, .98), width=52)
        disk = (cx-96, cy-96, cx+96, cy+96)
        draw.ellipse(disk, fill=colors[0])
        draw.pieslice(disk, -90, 90, fill=selected)
        for color in (colors[0], selected):
            h, s, _ = hsv(color)
            if s:
                x = cx + 139 * math.sin(h * math.tau)
                y = cy - 139 * math.cos(h * math.tau)
                draw.ellipse((x-12, y-12, x+12, y+12), fill=color, outline="white", width=3)
        start = 404
    n = len(colors)
    rows = 2 if wheel else max(1, round(math.sqrt(n * .42)))
    cols = math.ceil(n / rows)
    w, h = (944 - start) / cols, 400 / rows
    gap = min(8, int(w / 9))
    for i, color in enumerate(colors):
        x = start + i % cols * w
        y = 16 + i // cols * h
        rect = (round(x+gap/2), round(y+gap/2), round(x+w-gap/2), round(y+h-gap/2))
        draw.rounded_rectangle(rect, radius=gap, fill=color)
        if wheel and color == selected:
            draw.rounded_rectangle(rect, radius=gap, outline="#FFF8E9", width=3)
    return result
