import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw, ImageOps

import finishes
from effects import PRESETS, Style, padding, paint
from finishes import DEFAULT_FINISH, MATERIALS, normalize_finish


class FinishTests(unittest.TestCase):
    def test_defaults_preserve_presets(self):
        mask = Image.linear_gradient("L").resize((59, 51))
        self.assertEqual(normalize_finish(None), {})
        self.assertEqual(normalize_finish(DEFAULT_FINISH), {})
        for name, style in PRESETS.items():
            with self.subTest(name=name):
                expected = paint(mask, style, 95)
                for finish in ({}, DEFAULT_FINISH, {"material": "鎏金", "mix": 0}):
                    self.assertEqual(padding(style, 95, finish), padding(style, 95))
                    self.assertEqual(paint(mask, style, 95, finish), expected)

    def test_validation_and_partial_settings(self):
        partial = {"glow": 4.2, "glow_color": "#deadbeef"}
        full = normalize_finish(partial)
        self.assertEqual(full, {**DEFAULT_FINISH, "glow": 4.2, "glow_color": "#DEADBEEF"})
        self.assertEqual(full, normalize_finish(full))
        self.assertEqual(partial["glow_color"], "#deadbeef")
        for bad in (
            "", [], 0, {"other": 1}, {"material": "custom"}, {"material": []},
            {"mix": True}, {"scale": 24}, {"depth": 31}, {"direction": -1},
            {"bevel": float("nan")}, {"specular": float("inf")}, {"light": 361},
            {"glow": "5"}, {"shadow_blur": 21}, {"shadow": -2}, {"side": "#fea"},
            {"shadow_color": "red"}, {"glow_color": 1},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                normalize_finish(bad)

    def test_materials_are_distinct_deterministic_and_retain_alpha(self):
        mask = Image.linear_gradient("L").resize((97, 89))
        style = Style(fill=("#A0405080", "#201A30"))
        base = paint(mask, style, 100)
        results = set()
        for name in MATERIALS[1:-1]:
            with self.subTest(name=name):
                f = {"material": name}
                art = paint(mask, style, 100, f)
                self.assertEqual(art, paint(mask, style, 100, f))
                self.assertEqual(art.getchannel("A"), base.getchannel("A"))
                self.assertNotEqual(art, paint(mask, style, 100, dict(f, scale=167)))
                self.assertNotEqual(art, base)
                results.add(art.tobytes())
        self.assertEqual(len(results), len(MATERIALS)-2)

    def test_texture_uses_ink_bounds_and_preserves_mix(self):
        # A square cropped from the texture's centre must have no green borders.
        texture = Image.new("RGB", (12, 4), "green")
        texture.paste((200, 80, 20), (4, 0, 8, 4))
        mask = ImageOps.expand(Image.new("L", (4, 4), 255), (6, 1, 0, 3))
        f = {"material": "外接贴图", "mix": 50}
        style = Style(fill=("#00000080",))
        art = paint(mask, style, 100, f, texture)
        self.assertEqual(art.getbbox(), mask.getbbox())
        self.assertEqual(art.crop(mask.getbbox()).getcolors(), [(16, (100, 40, 10, 128))])
        self.assertEqual(texture.getpixel((0, 0)), (0, 128, 0))
        with self.assertRaisesRegex(ValueError, "贴图"):
            paint(mask, style, 100, f)
        self.assertEqual(paint(mask, style, 100, dict(f, mix=0)), paint(mask, style, 100))

    def test_texture_zoom_and_mirroring(self):
        texture = Image.linear_gradient("L").convert("RGB")
        mask = Image.new("L", (80, 80), 255)
        f = {"material": "外接贴图"}
        small = paint(mask, Style(), 100, dict(f, scale=50), texture)
        large = paint(mask, Style(), 100, dict(f, scale=200), texture)
        self.assertEqual(small.crop((0, 0, 80, 20)), ImageOps.flip(small.crop((0, 20, 80, 40))))
        low, high = large.getchannel("R").getextrema()
        self.assertTrue(59 < low < 70 and 185 < high < 196)

    def test_extrusion_moves_clockwise_and_shades_walls(self):
        mask = Image.new("L", (23, 15), 255)
        for angle, (dx, dy) in ((0, (10, 0)), (90, (0, 10)), (180, (-10, 0)), (270, (0, -10)),
                                (45, (7, 7)), (225, (-7, -7))):
            with self.subTest(angle=angle):
                f = {"depth": 10, "direction": angle}
                p = padding(Style(), 100, f)
                art = paint(mask, Style(), 100, f)
                self.assertEqual(art.getbbox(), (p+min(dx, 0), p+min(dy, 0),
                                                 p+23+max(dx, 0), p+15+max(dy, 0)))
                self.assertEqual(art.getpixel((p, p)), (255,)*4)
                for k in range(1, max(abs(dx), abs(dy))+1):
                    self.assertEqual(art.getpixel((p + k*np.sign(dx), p + k*np.sign(dy)))[3], 255)
        f = {"depth": 10, "direction": 0, "light": 0, "side": "#60A0CE80"}
        p = padding(Style(), 100, f)
        bright = paint(mask, Style(), 100, f)
        dim = paint(mask, Style(), 100, dict(f, light=180))
        self.assertEqual(bright.getpixel((p+24, p+6))[3], 128)
        self.assertGreater(bright.getpixel((p+24, p+6))[0], bright.getpixel((p+32, p+6))[0])
        self.assertGreater(bright.getpixel((p+24, p+6))[0], dim.getpixel((p+24, p+6))[0])

    def test_bevel_and_highlight_follow_the_light(self):
        mask = Image.new("L", (41, 41), 255)
        base = Style(fill=("#606060",))
        f = {"bevel": 6, "light": 0}
        right = paint(mask, base, 100, f)
        left = paint(mask, base, 100, dict(f, light=180))
        glossy = paint(mask, base, 100, dict(f, specular=90))
        self.assertEqual(right, ImageOps.mirror(left))
        self.assertGreater(right.getpixel((40, 20))[0], right.getpixel((0, 20))[0])
        self.assertEqual(right.getpixel((20, 20)), (96, 96, 96, 255))
        self.assertGreater(glossy.getpixel((40, 20))[0], right.getpixel((40, 20))[0])
        self.assertEqual(glossy.getchannel("A"), mask)

    def test_shadow_opposes_light_and_glow_has_color(self):
        mask = Image.new("L", (10, 10), 255)
        f = {"light": 90, "shadow": 15, "shadow_color": "#FF000080", "glow": 1, "glow_color": "#0000FF"}
        p = padding(Style(), 100, f)
        art = paint(mask, Style(), 100, f)
        self.assertEqual(art.getpixel((p+5, p-12)), (255, 0, 0, 128))
        self.assertEqual(art.getpixel((p-1, p+5))[:3], (0, 0, 255))
        self.assertGreater(art.getpixel((p-1, p+5))[3], 0)

    def test_combined_effects_fit_and_empty_mask_stays_empty(self):
        style = PRESETS["鎏金夜宴"]
        mask = Image.new("L", (43, 29), 255)
        for angle in (13, 137, 201, 329):
            f = {"material": "幻彩", "depth": 30, "direction": angle, "bevel": 10, "specular": 100,
                 "glow": 20, "shadow": 30, "light": angle, "shadow_blur": 20}
            p = padding(style, 88, f)
            art = paint(mask, style, 88, f)
            self.assertEqual(art.size, (43+2*p, 29+2*p))
            l, t, r, b = art.getbbox()
            self.assertGreater(min(l, t, art.width-r, art.height-b), 0)
            self.assertIsNone(paint(Image.new("L", mask.size), style, 88, f).getbbox())

    def test_angled_walls_and_bevel_are_continuous_across_tiles(self):
        mask = Image.new("L", (176, 130))
        ImageDraw.Draw(mask).ellipse((0, 0, 175, 129), fill=255)
        f = {"material": "大理石", "depth": 17, "direction": 123, "bevel": 4, "specular": 44}
        art = paint(mask, Style(), 135, f)
        tiles = finishes._tiles
        with patch.object(finishes, "_tiles", lambda bounds: tiles(bounds, 43)):
            tiled = paint(mask, Style(), 135, f)
        self.assertEqual(art, tiled)
