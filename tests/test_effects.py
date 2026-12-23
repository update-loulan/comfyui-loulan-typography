import unittest

from PIL import Image, ImageOps

from effects import PRESETS, Style, padding, paint


class EffectsTest(unittest.TestCase):
    def test_plain_mask_preserves_antialiasing(self):
        mask = Image.frombytes("L", (5, 1), bytes([0, 37, 121, 200, 255]))
        art = paint(mask, Style(), 100)
        self.assertEqual(art.getchannel("A"), mask)
        self.assertEqual(art.getpixel((1, 0)), (255, 255, 255, 37))

    def test_gradient_stops_angle_and_alpha(self):
        mask = Image.new("L", (5, 5), 255)
        colors = ("#FF0000", "#00FF0080", "#0000FF")
        for angle, midpoint in [(0, (1, 0)), (90, (0, 1)), (180, (3, 0)), (-90, (0, 3)), (45, (1, 1))]:
            with self.subTest(angle=angle):
                style = Style(fill=colors, angle=angle, stops=(0, .25, 1))
                self.assertEqual(paint(mask, style, 100).getpixel(midpoint), (0, 255, 0, 128))
        with self.assertRaises(ValueError):
            paint(mask, Style(fill=colors, stops=(0, 1)), 100)

    def test_inner_shadow_stays_inside(self):
        mask = Image.new("L", (32, 32), 255)
        mask.putpixel((12, 12), 0)
        style = Style(inner="#000000", inner_y=3, inner_blur=1)
        p = padding(style, 100)
        art = paint(mask, style, 100)
        self.assertEqual(art.getchannel("A"), ImageOps.expand(mask, p))
        self.assertLess(art.getpixel((p+16, p))[0], 30)
        self.assertEqual(art.getpixel((p+16, p+20)), (255, 255, 255, 255))

    def test_outline_does_not_bleed_through_translucent_fill(self):
        mask = Image.new("L", (16, 16), 255)
        style = Style(fill=("#FF000080",), stroke=("#0000FF",), stroke_width=4)
        p = padding(style, 100)
        art = paint(mask, style, 100)
        self.assertEqual(art.getpixel((p, p)), (255, 0, 0, 128))
        self.assertEqual(art.getpixel((p-2, p+8)), (0, 0, 255, 255))

    def test_shadow_offset_does_not_wrap(self):
        style = Style(shadow="#11003380", shadow_x=-7, shadow_y=2)
        p = padding(style, 100)
        art = paint(Image.new("L", (1, 1), 255), style, 100)
        self.assertEqual(art.getpixel((p-7, p+2)), (17, 0, 51, 128))
        self.assertEqual(art.getbbox(), (p-7, p, p+1, p+3))

    def test_extrusion_is_continuous_and_scales_with_em(self):
        style = Style(side="#0000FF", depth=5)
        for em in (100, 200):
            p = padding(style, em)
            art = paint(Image.new("L", (1, 1), 255), style, em)
            for k in range(1, em // 20 + 1):
                self.assertEqual(art.getpixel((p+k, p+k)), (0, 0, 255, 255))
            self.assertEqual(art.getpixel((p+k+1, p+k+1))[-1], 0)

    def test_invisible_paint_does_not_cast_a_shadow(self):
        style = Style(fill=("#00000000",), glow_blur=2, depth=3, shadow_y=2)
        self.assertIsNone(paint(Image.new("L", (19, 42), 255), style, 100).getbbox())

    def test_all_presets_fit_their_declared_bounds(self):
        mask = Image.new("L", (121, 24), 255)
        for name, style in PRESETS.items():
            for em in (32, 100, 250):
                with self.subTest(name=name, em=em):
                    p = padding(style, em)
                    art = paint(mask, style, em)
                    self.assertEqual(art.mode, "RGBA")
                    self.assertEqual(art.size, (121 + 2*p, 24 + 2*p))
                    self.assertEqual(art.getpixel((p+10, p+10))[-1], 255)
                    x0, y0, x1, y1 = art.getbbox()
                    if p:
                        self.assertGreater(min(x0, y0, art.width-x1, art.height-y1), 0)
            self.assertIsNone(paint(Image.new("L", (24, 24)), style, 100).getbbox())
