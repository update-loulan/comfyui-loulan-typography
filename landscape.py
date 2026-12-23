"""Procedural poster paper with a separate silhouette for foreground occlusion."""
import numpy as np
from PIL import Image, ImageDraw, ImageColor


# Zenith, horizon, sun, distant mountains, near mountains, foreground
PAPERS = {
    "敦煌晚照": ("#67264B", "#FFAF58", "#FFF2BD", "#E8753C", "#9E3B30", "#280F26"),
    "青绿千山": ("#68ACA1", "#F8EAC3", "#FFF1D5", "#9CCAB1", "#15706E", "#072E3D"),
    "星夜远山": ("#070D2F", "#996DA5", "#FFEDCD", "#6F528F", "#2F3870", "#080E28"),
    "纸上朱砂": ("#D0C6AE", "#F6EEDB", "#CA4435", "#C6BDA4", "#787A6B", "#212B26"),
}


def _ridge(rng, x, roughness):
    heights = np.zeros_like(x)
    for n in (5, 11, 25, 59, 131, 313, 701, 1553):
        heights += np.interp(x, np.linspace(0, 1, n), rng.uniform(-1, 1, n)) * (5/n)**roughness
    return heights


def landscape(paper, width, height, seed, horizon, sun_x, sun_y, sun_size, grain):
    rng = np.random.default_rng(seed)
    top, mist, sun, far, near, front = [np.array(ImageColor.getrgb(c), np.float32) for c in PAPERS[paper]]
    x = np.linspace(0, 1, width, dtype=np.float32)
    y = np.linspace(0, 1, height, dtype=np.float32)
    edge = min(width, height)
    radius = sun_size * edge
    result = np.empty((height, width, 3), np.uint8)
    # Use strips so a 4K backdrop doesn't need multiple full-size float canvases.
    for start in range(0, height, 192):
        ys = y[start:start+192, None]
        gradient = np.minimum(1, ys / horizon)[..., None]
        sky = top + gradient * (mist - top)
        if radius:
            distance = np.hypot((x-sun_x)*width, (ys-sun_y)*height)
            halo = np.exp(-distance / (radius * 1.6))[..., None] * (.12 if paper == "纸上朱砂" else .4)
            disk = np.clip(radius + .5 - distance, 0, 1)[..., None]
            sky = sky + (sun - sky) * (halo + (1 - halo) * disk)
        result[start:start+len(ys)] = np.clip(sky, 0, 255)
    canvas = Image.fromarray(result)
    draw = ImageDraw.Draw(canvas, "RGBA")
    if radius and paper != "纸上朱砂":
        cx, cy = width*sun_x, height*sun_y
        r = radius * 1.22
        draw.ellipse((cx-r, cy-r, cx+r, cy+r), outline=(255, 242, 218, 90), width=max(1, edge//1000))
    if paper == "星夜远山":
        for px, py, strength in rng.random((round(width*height/2600), 3)):
            px, py = px*width, py*height*horizon
            if (px-width*sun_x)**2 + (py-height*sun_y)**2 > radius**2:
                draw.point((px, py), fill=(250,235,215,round(195*strength+20)))
    else:
        for i in range(34):
            px = rng.uniform(-.15, 1) * width
            py = (horizon-rng.random()**1.6*.4) * height
            length = rng.uniform(.05,.33)*width
            draw.polygon([(px,py), (px+length,py-edge*.004), (px+.35*length,py-edge*rng.uniform(.004,.013))],
                         fill=(255,244,220,int(rng.integers(8,33))))
    result = np.asarray(canvas).copy()
    # Use a separate stream so star counts never change the silhouettes.
    rng = np.random.default_rng(np.random.SeedSequence([seed, 1]))
    ridges = []
    for i in range(7):
        t = i / 6
        color = far + (near - far)*min(t*2,1) + (front - near)*max(t*2-1,0)
        line = horizon + t*.36 - .075
        amp = (.07 + t*.056) * min(1, width/height)
        ridge = line + amp * _ridge(rng, x, .74)
        if i >= 4:
            slope = x if i % 2 else 1-x
            ridge += (.3 - slope**2) * (.28 if i < 6 else .39)
        ridge *= height
        ridges.append(ridge)
        shade = color + (mist - color)*(.28*(1-t))
        for start in range(max(0, int(ridge.min())), height, 192):
            z = np.arange(start, min(height, start+192), dtype=np.float32)[:,None] - ridge
            mask = np.clip(z+.5, 0, 1)[..., None]
            fog = np.clip(z/(height*.17), 0, 1)[..., None]
            panel = result[start:start+len(z)]
            panel[:] = panel + (color + (shade-color)*fog - panel)*mask
    if grain:
        for start in range(0, height, 192):
            strip = result[start:start+192]
            noise = rng.standard_normal((*strip.shape[:2],1), dtype=np.float32) * grain
            strip[:] = np.clip(strip + noise + .5, 0, 255)
    contour = np.minimum(ridges[-1], ridges[-2])
    depth = np.clip(np.arange(height, dtype=np.float32)[:,None]-contour+.5, 0, 1)
    return Image.fromarray(result), Image.fromarray((depth * 255).astype(np.uint8))
