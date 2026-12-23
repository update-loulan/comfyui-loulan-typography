"""Portable JSON presets are embedded in workflows and validated again on render."""
from dataclasses import asdict
import json
import re

from .effects import Style


CUSTOM = "我的预设"
_HEX = re.compile(r"#[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?")


def _color(x):
    return isinstance(x, str) and _HEX.fullmatch(x)


def read_style(source):
    if not isinstance(source, str) or len(source) > 16384 or not source.strip():
        raise ValueError("请在排版台的预设工坊选择或制作一个预设。")
    try:
        obj = json.loads(source)
    except (ValueError, RecursionError) as exc:
        raise ValueError("自定义预设 JSON 格式无效。") from exc
    if not isinstance(obj, dict) or not isinstance(obj.get("name"), str) or not 1 <= len(obj["name"].strip()) <= 60 or re.search(r"[\x00-\x1f]", obj["name"]):
        raise ValueError("请填写 1 到 60 字的预设名称。")
    fields = asdict(Style())
    data = obj.get("style")
    if not isinstance(data, dict) or "fill" not in data or not fields.keys() >= data.keys():
        raise ValueError("预设需包含有效的 style 与 fill 字段。")
    for key, value in data.items():
        if key in ("fill", "stroke"):
            valid = isinstance(value, list) and 1 <= len(value) <= 64 and all(_color(c) for c in value)
        elif key in ("stops", "stroke_stops"):
            group = "fill" if key == "stops" else "stroke"
            colors = data.get(group, fields[group])
            valid = (isinstance(value, list) and isinstance(colors, (tuple, list))
                     and len(value) in (0, len(colors))
                     and all(type(x) in (int, float) and 0 <= x <= 1 for x in value) and value == sorted(value))
        elif isinstance(fields[key], str):
            valid = _color(value)
        else:
            low, high = (-360, 360) if key == "angle" else (-60, 60) if key.endswith(("_x", "_y")) else (0, 25)
            valid = type(value) in (int, float) and low <= value <= high
        if not valid:
            raise ValueError(f"预设中的 {key} 参数无效。")
        fields[key] = tuple(value) if isinstance(value, list) else value
    return obj["name"].strip(), Style(**fields)
