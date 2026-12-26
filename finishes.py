"""Optional, CPU-only surface treatments. Coordinates follow the image's clockwise angles."""
import re
from dataclasses import replace
from math import ceil, cos, radians, sin

import numpy as np
from PIL import Image, ImageColor, ImageFilter, ImageOps
from scipy.ndimage import (
    distance_transform_edt,
    gaussian_filter,
    map_coordinates,
    maximum_filter1d,
)

MATERIALS = ("原样", "鎏金", "拉丝银", "幻彩", "大理石", "棉纸", "外接贴图")
DEFAULT_FINISH = {
    "material": "原样", "mix": 100, "scale": 100,
    "depth": 0, "direction": 45, "side": "#825026",
    "bevel": 0, "light": 225, "specular": 0,
    "glow": 0, "glow_color": "#FFCC66",
    "shadow": 0, "shadow_blur": 0, "shadow_color": "#130D24B3",
}
_LIMITS = {
    "mix": ("材质混合", 0, 100), "scale": ("纹理尺度", 25, 400),
    "depth": ("立体厚度", 0, 30), "direction": ("延伸方向", 0, 360),
    "bevel": ("倒角宽度", 0, 10), "light": ("光源方向", 0, 360),
    "specular": ("高光强度", 0, 100), "glow": ("外发光", 0, 20),
    "shadow": ("投影距离", 0, 30), "shadow_blur": ("投影模糊", 0, 20),
}
_COLORS = {"side": "侧面颜色", "glow_color": "发光颜色", "shadow_color": "投影颜色"}


def normalize_finish(raw: dict | None) -> dict:
    if raw is None:
        return {}
    if not isinstance(raw, dict) or not DEFAULT_FINISH.keys() >= raw.keys():
        raise ValueError("字效应为对象，请检查材质与光影参数名称。")
    result = {**DEFAULT_FINISH, **raw}
    if not isinstance(result["material"], str) or result["material"] not in MATERIALS:
        raise ValueError("请从字效面板中选择有效的材质。")
    for key, (label, low, high) in _LIMITS.items():
        value = result[key]
        if type(value) not in (int, float) or not low <= value <= high:
            raise ValueError(f"{label}应为 {low} 到 {high} 之间的数值。")
    for key, label in _COLORS.items():
        value = result[key]
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", value):
            raise ValueError(f"{label}应为 #RRGGBB 或 #RRGGBBAA。")
        result[key] = value.upper()
    return {} if result == DEFAULT_FINISH else result


def _vector(angle):
    return round(cos(radians(angle)), 10), round(sin(radians(angle)), 10)


def style_with_effects(style, finish):
    """Only enabled effects supersede the preset. Reuse its padding and compositing."""
    values = {}
    if finish["depth"]:
        values.update(depth=finish["depth"], side=finish["side"])
    if finish["glow"]:
        values.update(glow_blur=finish["glow"], glow=finish["glow_color"])
    if finish["shadow"] or finish["shadow_blur"]:
        x, y = _vector(finish["light"])
        values.update(shadow_x=-x * finish["shadow"], shadow_y=-y * finish["shadow"],
                      shadow_blur=finish["shadow_blur"], shadow=finish["shadow_color"])
    return replace(style, **values) if values else style


def _texture(texture, size, scale):
    """Centre-cover on the actual ink rectangle. Mirror smaller copies at their seams."""
    if not isinstance(texture, Image.Image) or not min(texture.size):
        raise ValueError("使用外接贴图时，请连接有效的贴图图像。")
    w, h = size
    factor = max(w/texture.width, h/texture.height)
    zoom = factor * max(1, scale)
    x, y = (texture.width - w/zoom) / 2, (texture.height - h/zoom) / 2
    box = (max(0, x), max(0, y), min(texture.width, texture.width-x), min(texture.height, texture.height-y))
    u, v = (max(1, round(dim * min(1, scale))) for dim in size)
    crop = texture.resize((u, v), Image.Resampling.LANCZOS, box=box).convert("RGB")
    if crop.size == size:
        return crop
    result = Image.new("RGB", size)
    x, y = (w-u)//2, (h-v)//2
    for j in range(-ceil(y/v), ceil((h-y)/v)):
        row = ImageOps.flip(crop) if j % 2 else crop
        other = ImageOps.mirror(row)
        for i in range(-ceil(x/u), ceil((w-x)/u)):
            result.paste(other if i % 2 else row, (x + i*u, y + j*v))
    return result


# Sampling a fixed lattice in em units keeps the texture continuous across tiles
# and independent of mask padding, processing order and the global random state.
_LATTICE = np.random.default_rng(416).standard_normal((256, 256), dtype=np.float32)


def _noise(x, y):
    return map_coordinates(_LATTICE, np.broadcast_arrays(y, x), order=1, mode="grid-wrap")


def _palette(stops, colors):
    rgb = [ImageColor.getrgb("#" + color) for color in colors.split()]
    ramp = np.linspace(0, 1, 2049)
    return np.stack([np.interp(ramp, stops, c) for c in zip(*rgb)], axis=-1).astype(np.float32)


_GOLD = _palette(
    (0, .12, .22, .30, .39, .445, .46, .51, .69, .82, .86, .95, 1),
    "BE6D15 F3B84C FFF3AC FFFFEB F2BF55 B56413 7D370F B46010 F2B63E FFE996 FFFFF1 ECA539 BE6D15")
_SILVER = _palette(
    (0, .14, .24, .36, .49, .515, .56, .72, .84, .91, 1),
    "8497B3 C8D9E6 FFFFFF D5E3ED 93AAC1 3B495F 667C93 DCEBF6 FFFFFF C6D3E3 8497B3")
_PEARL = _palette(
    (0, .13, .28, .41, .52, .65, .81, .94, 1),
    "8669F0 6598FF 69F4FF BFFFE1 FFF5A7 FFA7C5 F783F9 BB9AFF 8669F0")


def _material(name, x, y):
    if name == "鎏金":
        t = .56 + .21*x + .97*y + .026*np.sin(x*4.6+y*3) + .003*_noise(x*30, y*22)
        grain = _noise(x*220, y*253)*7 + _noise(x*48, y*65)*3
        return _GOLD[np.rint((t % 1)*2048).astype(np.int32)] + grain[..., None]
    if name == "拉丝银":
        t = .52 + .115*x + 1.04*y + .033*np.sin(3*x + y*2)
        brush = _noise(x*9, y*258)*18 + _noise(x*43, y*507)*10
        return _SILVER[np.rint((t % 1)*2048).astype(np.int32)] + brush[..., None]
    if name == "幻彩":
        wave = .08*np.sin(x*5 - y*3) + .036*np.sin(x*7 + y*11)
        t = .43 + x*.63 + y*.57 + wave
        shine = np.cos((x*.66 + y*.31 + wave*.35)*12)
        glint = np.maximum(0, shine)**8*76 + _noise(x*285, y*240)*6
        return _PEARL[np.rint((t % 1)*2048).astype(np.int32)] + glint[..., None]
    if name == "大理石":
        clouds = _noise(x*4, y*4) + .42*_noise(x*10, y*10)
        fracture = .16*clouds + .027*_noise(x*26, y*26) + .01*_noise(x*67, y*67)
        t = x*1.7 + y*1.22 + fracture
        vein = np.abs((t + .5) % 1 - .5)
        fine = np.abs((t*1.68 - y*.86 + .5) % 1 - .5)
        tone = clouds*9 + _noise(x*236, y*236)*4
        tone -= 55*np.exp(-vein*15) + 91*np.exp(-vein*84) + 46*np.exp(-fine*66)
        return tone[..., None] + np.array([234, 240, 243], np.float32)
    # Cotton stock: broad uneven pulp, two crossing fibre directions and small flecks.
    tooth = _noise(x*108, y*116)
    pulp = _noise(x*13, y*13)*8 + _noise(x*32, y*40)*6
    fibres = _noise(x*36 + y*15, y*270)*10 + _noise(x*224, y*29 - x*17)*7
    grain = pulp + fibres + tooth*10 - np.maximum(0, tooth-1.26)*66
    return grain[..., None] + np.array([229, 203, 162], np.float32)


def _tiles(bounds, step=384):
    left, top, right, bottom = bounds
    for y in range(top, bottom, step):
        for x in range(left, right, step):
            yield x, y, min(x+step, right), min(y+step, bottom)


def _bevel(mask, box, radius, light):
    """Approximate a rounded edge from the subpixel contour and its inward distance."""
    x, y, right, bottom = box
    border = ceil(radius) + 5
    x0, y0 = max(0, x-border), max(0, y-border)
    sample = mask.crop((x0, y0, min(mask.width, right+border), min(mask.height, bottom+border)))
    alpha = np.pad(np.asarray(sample, np.float32) / 255, 1)
    inside = alpha >= .5
    distance = distance_transform_edt(inside).astype(np.float32)
    distance += alpha - .5 - inside
    np.minimum(distance, radius, out=distance)
    height = distance * (1 - distance * (.5/radius))
    dy, dx = np.gradient(gaussian_filter(height, .72))
    area = np.s_[y-y0+1:bottom-y0+1, x-x0+1:right-x0+1]
    return np.clip(-1.65*(dx[area]*light[0] + dy[area]*light[1]), -1, 1)


def finish_face(fill, mask, unit, finish, texture):
    """Modify the face RGB in tiles, retaining both the preset and glyph alpha."""
    name, mix, scale = finish["material"], finish["mix"]/100, finish["scale"]/100
    bevel, spec = finish["bevel"]*unit, finish["specular"]/100
    if not (bevel or spec or (name != "原样" and mix)):
        return
    bounds = mask.getbbox()
    if not bounds:
        return
    left, top, right, bottom = bounds
    photo = None
    if name == "外接贴图" and mix:
        photo = _texture(texture, (right-left, bottom-top), scale)
    lx, ly = _vector(finish["light"])
    period = max(1, unit*100*scale)
    for box in _tiles(bounds):
        x0, y0, x1, y1 = box
        if not mask.crop(box).getbbox():
            continue
        x = (np.arange(x0, x1, dtype=np.float32) - (left+right-1)/2) / period
        y = (np.arange(y0, y1, dtype=np.float32)[:, None] - (top+bottom-1)/2) / period
        tile = np.array(fill.crop(box))
        rgb = tile[..., :3].astype(np.float32)
        if name != "原样" and mix:
            if photo is None:
                surface = _material(name, x, y)
            else:
                surface = np.asarray(photo.crop((x0-left, y0-top, x1-left, y1-top)), np.float32)
            rgb += (np.clip(surface, 0, 255) - rgb)*mix
        if bevel or spec:
            edge = _bevel(mask, box, max(1, bevel or 2*unit), (lx, ly))
            lit = np.maximum(0, edge)
            if bevel:
                weight = min(1, bevel)
                rgb *= 1 + np.minimum(0, edge)[..., None] * (.63*weight)
                rgb += (255 - rgb) * lit[..., None] * (.58*weight)
            if spec:
                stripe = np.abs((x*lx + y*ly + .32) % 1 - .5)
                highlight = .44*np.exp(-(stripe/.062)**2) + lit**7
                rgb += highlight[..., None] * (185*spec)
        tile[..., :3] = np.rint(np.clip(rgb, 0, 255)).astype(np.uint8)
        fill.paste(Image.fromarray(tile), box)


def _side_light(mask, light):
    """Light the contour before sweeping it, so straight walls keep their normals."""
    lx, ly = _vector(light)
    blurred = mask.filter(ImageFilter.GaussianBlur(1.15))
    tones = np.empty((mask.height, mask.width), np.uint8)
    for x, y, right, bottom in _tiles((0, 0, *mask.size)):
        tile = np.asarray(blurred.crop((x-1, y-1, right+1, bottom+1)), np.float32)
        dy, dx = np.gradient(tile)
        # A little sky and ground bounce distinguish two walls facing away from the light.
        lambert = -(dx*(lx*.48 + .10) + dy*(ly*.48 - .14)) / np.maximum(1, np.hypot(dx, dy))
        tones[y:bottom, x:right] = np.clip(155 + lambert[1:-1, 1:-1]*145, 0, 255)
    return tones


def _sweep(mask, tones, run, slope, box, phase):
    """Shear rays into rows for a linear-time trailing maximum, then undo the shear."""
    x, y, right, bottom = box
    start = max(0, x-run)
    cols = np.arange(start, right, dtype=np.int32)
    shift = np.floor((cols-(mask.shape[1]-1)/2)*slope + phase).astype(np.int32)
    shift -= shift.min()
    low = y - int(shift.max())
    rows = np.arange(low, bottom, dtype=np.int32)[:, None]
    src = mask[np.clip(rows + shift, 0, mask.shape[0]-1), cols]
    ix = np.arange(x-start, right-start, dtype=np.int32)
    iy = np.arange(y-low, bottom-low, dtype=np.int32)[:, None] - shift[ix]
    solid = maximum_filter1d(src, run+1, axis=1, origin=run//2, mode="constant")[iy, ix]
    alpha = solid - mask[y:bottom, x:right]
    # Use the nearest visible wall on each ray. Darken the far rim with depth.
    hits = np.where(src > 0, cols-start, 0)
    last = np.maximum.accumulate(hits, axis=1)[iy, ix]
    hit_y = np.clip(iy + low + shift[last], 0, mask.shape[0]-1)
    shade = tones[hit_y, last+start] * (1 - .31*(ix-last).astype(np.float32)/run)
    return alpha, shade


def extruded_side(mask, unit, finish):
    """Sweep along the dominant axis, sampling two phases for slanted contours."""
    dx, dy = _vector(finish["direction"])
    transpose = abs(dy) > abs(dx)
    if transpose:
        dx, dy = dy, dx
    run = round(abs(dx)*finish["depth"]*unit)
    if not run or not mask.getbbox():
        return Image.new("RGBA", mask.size)
    source = np.asarray(mask)
    tones = _side_light(mask, finish["light"])
    if transpose:
        source, tones = source.T, tones.T
    if dx < 0:
        source, tones = source[:, ::-1], tones[:, ::-1]
    slope = dy/abs(dx)
    phases = (.5,) if slope in (-1, 0, 1) else (.25, .75)
    *color, opacity = ImageColor.getcolor(finish["side"], "RGBA")
    rgb = np.array(color, np.float32)
    h, w = source.shape
    side = Image.new("RGBA", (w, h))
    for box in _tiles((0, 0, w, h)):
        x, y, right, bottom = box
        if not source[max(0, y-run):bottom+run, max(0, x-run):right].any():
            continue
        coverage = np.zeros((bottom-y, right-x), np.float32)
        tone = np.zeros_like(coverage)
        for phase in phases:
            alpha, shade = _sweep(source, tones, run, slope, box, phase)
            coverage += alpha
            tone += alpha*shade
        tone /= np.maximum(1, coverage)
        tile = np.empty((*tone.shape, 4), np.uint8)
        tile[..., :3] = np.clip(rgb * (tone[..., None]/155), 0, 255)
        tile[..., 3] = np.rint(coverage*(opacity/(255*len(phases))))
        side.paste(Image.fromarray(tile), box)
    if dx < 0:
        side = ImageOps.mirror(side)
    return side.transpose(Image.Transpose.TRANSPOSE) if transpose else side
