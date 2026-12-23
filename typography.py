"""Discover installed fonts and fit a block of type to a pixel rectangle."""

import os
import sys
import unicodedata
from functools import cache
from itertools import accumulate, groupby
from math import ceil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features


_LOCAL = Path(__file__).resolve().parent / "fonts"
_NAMES = {
    "Microsoft YaHei": "微软雅黑", "Microsoft JhengHei": "微软正黑体",
    "DengXian": "等线", "SimHei": "黑体", "SimSun": "宋体",
    "KaiTi": "楷体", "FangSong": "仿宋", "STXingkai": "华文行楷",
    "STZhongsong": "华文中宋", "STCaiyun": "华文彩云", "STHupo": "华文琥珀",
    "STLiti": "华文隶书", "STKaiti": "华文楷体", "STXinwei": "华文新魏",
    "STFangsong": "华文仿宋", "STXihei": "华文细黑", "STSong": "华文宋体",
}
DEFAULT_FONT = "内置 · 思源宋体 CN SemiBold"
_BUNDLED = _LOCAL / "SourceHanSerifCN-SemiBold.otf"
UNSET = "请选择字体"  # Accepted by ComfyUI when opening v1.1.0 workflows.


def _directories():
    yield _LOCAL
    if sys.platform == "win32":
        if "LOCALAPPDATA" in os.environ:
            yield Path(os.environ["LOCALAPPDATA"]) / "Microsoft/Windows/Fonts"
        yield Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    elif sys.platform == "darwin":
        yield from (Path.home() / "Library/Fonts", Path("/Library/Fonts"), Path("/System/Library/Fonts"))
    else:
        yield Path.home() / ".fonts"
        yield Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "fonts"
        for directory in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":"):
            if directory:
                yield Path(directory) / "fonts"


@cache
def _catalog():
    fonts = {}
    for root in _directories():
        for path in sorted(root.rglob("*")):
            if path.suffix.lower() not in (".ttf", ".otf", ".ttc", ".otc") or not path.is_file():
                continue
            if not path.resolve().is_relative_to(root.resolve()):
                continue
            # A collection can include distinct regional faces for the same script.
            for index in range(64 if path.suffix.lower() in (".ttc", ".otc") else 1):
                try:
                    face = ImageFont.FreeTypeFont(path, 32, index=index)
                except OSError:
                    break
                try:
                    face.getmask("\u0378")
                except OSError:
                    continue  # A font can load but have unusable glyph references.
                family, style = face.getname()
                label = f"{_NAMES.get(family, family)} {style} ({path.name})"
                if path == _BUNDLED:
                    label = DEFAULT_FONT
                elif root == _LOCAL:
                    label = "本地 · " + label
                fonts.setdefault(label, (path, index))
    return dict(sorted(fonts.items(), key=lambda entry: (not entry[0].startswith("本地 · "), entry[0].casefold())))


def font_names() -> list[str]:
    return [DEFAULT_FONT, *(name for name in _catalog() if name != DEFAULT_FONT), UNSET]


def _load_face(name, needed):
    fonts = _catalog()
    if name not in fonts:
        if name == DEFAULT_FONT:
            raise ValueError(f"找不到内置字体，请恢复 fonts/{_BUNDLED.name} 并重启 ComfyUI。")
        raise ValueError("当前字体不可用，请在字体列表中重新选择。")
    path, index = fonts[name]
    try:
        face = ImageFont.FreeTypeFont(path, 32, index=index)
        missing = bytes(face.getmask("\u0378"))
        return face, {ch for ch in needed if bytes(face.getmask(ch)) == missing}
    except OSError as exc:
        raise ValueError(f"无法读取字体 {name}，请重新选择。") from exc


def _choose_fonts(font, text):
    needed = {ch for ch in text if unicodedata.category(ch)[0] in "LNPS"}
    primary, absent = _load_face(font, needed)
    if not absent:
        return (primary,), set()
    if font != DEFAULT_FONT:
        fallback, missing = _load_face(DEFAULT_FONT, absent)
        if not missing:
            return (primary, fallback), absent
        absent = missing
    raise ValueError(f"可用字体缺少「{''.join(sorted(absent)[:8])}」，请改选包含这些字符的字体。")


def _clusters(line):
    groups = []
    for ch in line:
        if groups and (unicodedata.category(ch).startswith("M") or ch == "\u200d"
                       or groups[-1].endswith("\u200d") or "\U0001f3fb" <= ch <= "\U0001f3ff"):
            groups[-1] += ch
        else:
            groups.append(ch)
    return groups


def _break_at(a, b):
    if a in "（《〈【〔「『“‘([{" or b in "，。！？、；：）》〉】〕」』”’…,.;:!?)]}":
        return False
    return not (a.isalnum() and b.isalnum() and unicodedata.east_asian_width(a) not in "WF"
                and unicodedata.east_asian_width(b) not in "WF")


def _wrap(cells, lengths, gap, limit):
    """Balance titles at the narrowest measure preserving the fitted line count."""
    widths = list(accumulate((length + gap for length in lengths), initial=0))
    if widths[-1] - gap <= limit:
        return [cells]
    breaks = []
    for i in range(1, len(cells) + 1):
        if i == len(cells) or _break_at(cells[i - 1][0], cells[i][0]):
            previous = breaks[-1] if breaks else 0
            if i - previous > 20:  # allow long, unbroken strings to split
                breaks.extend(range(previous + 1, i))
            breaks.append(i)

    def split(measure):
        result = []
        start = last = 0
        for end in breaks:
            if last > start and not cells[end - 1].isspace() and widths[end] - widths[start] - gap > measure:
                line = cells[start:last]
                while line and line[-1].isspace():
                    line.pop()
                result.append(line)
                start = last
            last = end
        result.append(cells[start:])
        return result

    rows = split(limit)
    if len(rows) > 1:
        low, high = 0, limit
        while high - low > 1:
            mid = (high + low) // 2
            candidate = split(mid)
            if len(candidate) > len(rows):
                low = mid
            else:
                rows, high = candidate, mid
    return rows


def _layout(paragraphs, selected, size, width, height, vertical, align, tracking, leading, wrap):
    fonts, absent = selected
    faces = [font.font_variant(size=size) for font in fonts]

    def face_for(cell):
        return faces[1] if absent and not absent.isdisjoint(cell) else faces[0]

    gap = size * tracking
    lines = []
    for cells in paragraphs:
        if wrap and cells:
            lengths = [size if vertical else face_for(c).getlength(c) for c in cells]
            lines.extend(_wrap(cells, lengths, gap, height if vertical else width))
        else:
            lines.append(cells)

    # Position every run on a shared baseline. Keeping natural runs intact
    # preserves the font's own kerning and shaping when tracking is zero.
    pieces = []
    for cells in lines:
        if vertical or tracking:
            runs = ((face_for(cell), cell) for cell in cells)
        else:
            runs = ((face, "".join(group)) for face, group in groupby(cells, face_for))
        row = []
        pen = 0
        for face, string in runs:
            l, t, r, b = face.getbbox(string, anchor="ls")
            if vertical:
                # Ideographs with sparse ink (一, 二) share the same baseline
                # as square characters. Latin glyphs sit upright in the cell.
                ref = (face.getbbox("国", anchor="ls") if unicodedata.east_asian_width(string[0]) in "WF"
                       and string[0].isalpha() else (l, t, r, b))
                x, y = -round((l + r) / 2), round(pen - (ref[1] + ref[3]) / 2)
                pen += size + gap
            else:
                x, y = round(pen), 0
                pen += face.getlength(string) + gap
            if b > t:
                row.append((x + l, y + t, x + r, y + b, x, y, face, string))
        pieces.append(row)

    ink = [piece for row in pieces for piece in row]
    if not ink:
        return 0, 0, [], []
    cross, along = (0, 1) if vertical else (1, 0)
    span = max(p[cross + 2] for p in ink) - min(p[cross] for p in ink)
    pitch = max(size, span) + leading * size
    positioned = []
    for i, row in enumerate(pieces):
        if not row:
            continue
        start = min(p[along] for p in row)
        end = max(p[along + 2] for p in row)
        shift = -round(start + (end - start) * align)
        step = round(i * pitch)
        dx, dy = (-step, shift) if vertical else (shift, step)
        for l, t, r, b, x, y, face, string in row:
            positioned.append((l + dx, t + dy, r + dx, b + dy, x + dx, y + dy, face, string))
    left = min(p[0] for p in positioned)
    top = min(p[1] for p in positioned)
    w = max(p[2] for p in positioned) - left
    h = max(p[3] for p in positioned) - top
    draws = [(x - left, y - top, face, s) for _, _, _, _, x, y, face, s in positioned]
    return w, h, draws, ["".join(line) for line in lines]


def rasterize(text: str, font: str, width: int, height: int, *, size: int = 0,
              direction: str = "横排", align: str = "居中", tracking: float = 0,
              leading: float = 0.16, wrap: bool = True) -> tuple[Image.Image, dict]:
    """Return a tightly cropped L mask and the fitted text metrics. Spacing is in em."""
    if width < 1 or height < 1:
        raise ValueError("文字区域必须至少为 1 × 1 像素。")
    text = text.replace("\r\n", "\n").replace("\r", "\n").expandtabs(4).strip()
    # BASIC renders invisible controls as empty boxes in fonts without their
    # own glyphs for variation selectors and joiners.
    if not features.check_feature("raqm"):
        text = "".join(ch for ch in unicodedata.normalize("NFC", text)
                       if unicodedata.category(ch) != "Cf" and ch not in "\ufe0e\ufe0f").strip()
    if not text:
        return Image.new("L", (1, 1)), {"font": font, "fallbacks": [], "size": 0, "lines": []}
    if font in (UNSET, "自动", "宋体优先", "行楷优先"):
        font = DEFAULT_FONT
    selected = _choose_fonts(font, text)
    paragraphs = [_clusters(line.strip()) for line in text.split("\n")]
    vertical = direction == "竖排"
    factor = {"居左": 0, "居中": 0.5, "居右": 1}[align]

    def fit(low, high, wrapping):
        best = None
        while low <= high:
            px = (low + high) // 2
            scale = 3 if px < 20 else 2 if px < 40 else 1
            w, h, draws, lines = _layout(paragraphs, selected, px * scale, width * scale,
                                        height * scale, vertical, factor, tracking, leading, wrapping)
            if w <= width * scale and h <= height * scale:
                best = px, scale, w, h, draws, lines
                low = px + 1
            else:
                high = px - 1
        return best

    best = fit(1, min(size or 16384, 16384, 4 * (width if vertical else height)), wrap)
    if not best:
        raise ValueError("文字区域过小，请扩大区域、缩短文案或启用换行。")
    # Small gains in type size rarely justify breaking a title across more rows.
    if wrap and len(best[-1]) > len(paragraphs):
        best = fit(ceil(best[0] / 1.18), best[0], False) or best
    px, scale, w, h, draws, lines = best
    mask = Image.new("L", (w, h))
    draw = ImageDraw.Draw(mask)
    for x, y, face, string in draws:
        draw.text((x, y), string, font=face, fill=255, anchor="ls")
    if scale > 1:
        mask = mask.resize((max(1, round(w / scale)), max(1, round(h / scale))), Image.Resampling.LANCZOS)
    bounds = mask.getbbox()
    if not bounds:
        raise ValueError("字体没有可见字形，请更换字体或调整文字大小。")
    fallbacks = [DEFAULT_FONT] if selected[1] else []
    return mask.crop(bounds), {"font": font, "fallbacks": fallbacks, "size": px, "lines": lines}
