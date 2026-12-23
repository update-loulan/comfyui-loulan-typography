import importlib
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image
import torch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
studio = importlib.import_module(f"{ROOT.name}.studio")
sys.path.pop(0)
Layout, compose = studio.Layout, studio.compose
from typography import font_names

FONT = font_names()[0]


class CompositionTests(unittest.TestCase):
    def test_rotated_effects_inside_margins(self):
        layout = Layout(font=FONT, rotation=-27, position="右下", left=.1, top=.2, right=.15, bottom=.1)
        layer, glyph, meta = compose(Image.new("RGB", (300, 200)), "ART", "霓虹海岸", layout)
        self.assertEqual(meta["bounds"], (30, 40, 255, 180))
        x, y, w, h = meta["box"]
        self.assertEqual((x + w, y + h), (255, 180))
        for mask in (layer.getchannel("A"), glyph):
            l, t, r, b = mask.getbbox()
            self.assertTrue(30 <= l < r <= 255 and 40 <= t < b <= 180)
        self.assertNotEqual(layer.getchannel("A").tobytes(), glyph.tobytes())

    def test_quarter_turn_uses_portrait_height(self):
        layout = Layout(font=FONT, rotation=90, wrap=False)
        _, glyph, _ = compose(Image.new("RGB", (100, 380)), "LOULAN", "纯白", layout)
        l, t, r, b = glyph.getbbox()
        self.assertGreater(b - t, 240)
        self.assertLess(r - l, 90)

    def test_auto_position_avoids_texture_and_protection(self):
        pixels = np.zeros((128, 240), dtype=np.uint8)
        pixels[::2, :120] = 255
        layout = Layout(font=FONT, size=24, position="自动留白")
        image = Image.fromarray(pixels).convert("RGB")
        _, _, meta = compose(image, "A", "纯白", layout)
        self.assertGreaterEqual(meta["box"][0], 120)
        protect = Image.new("L", image.size)
        protect.paste(255, (120, 0, 240, 128))
        _, _, meta = compose(image, "A", "纯白", layout, protection=protect)
        x, _, w, _ = meta["box"]
        self.assertLessEqual(x + w, 120)

    def test_seeded_styles_repeat(self):
        for style in ("随机预设", "随图配色", "智能反差"):
            args = Image.new("RGB", (120, 64), "#90563D"), "Art", style, Layout(font=FONT)
            first, _, info = compose(*args, seed=98)
            again, _, repeat = compose(*args, seed=98)
            self.assertEqual(info, repeat)
            self.assertEqual(first.tobytes(), again.tobytes())

    def test_free_placement_bleeds_beyond_even_invalid_margins(self):
        for x, y in [(0, 0), (1, 1), (.9, .1), (.5, .04), (-.1, .5)]:
            layout = Layout(font=FONT, position="自由定位", left=.8, right=.8, top=.3, x=x, y=y, wrap=False)
            out, rgba, mask, _, info = studio.render_batch("COVER", "纯白", layout, 290, 512, "#000000")
            l, t, w, h = json.loads(info)[0]["box"]
            self.assertAlmostEqual(l+w/2, x*290, delta=.51)
            self.assertAlmostEqual(t+h/2, y*512, delta=.51)
            torch.testing.assert_close(out, studio.blend(torch.zeros_like(out), rgba))
            self.assertGreater(float(mask.max()), .1)

    def test_invalid_margins(self):
        with self.assertRaisesRegex(ValueError, "边距"):
            Layout(font=FONT, left=.7, right=.3).bounds(128, 128)


class StudioTests(unittest.TestCase):
    def test_batch_templates_and_json(self):
        image = torch.full((1, 72, 164, 3), .234567)
        calls = []
        result, layer, alpha, glyph, info = studio.render_batch(
            "{n}/{total} {n:02}\n\n{n:03} {seed}", "纯白", Layout(font=FONT), 16, 16, "#000000",
            seed=41, mode="空行分段", image=image, progress=calls.append)
        self.assertEqual(result.shape, (2, 72, 164, 3))
        self.assertEqual(layer.shape, (2, 72, 164, 4))
        self.assertEqual(alpha.shape, (2, 72, 164))
        self.assertTrue(torch.equal(layer[..., 3], alpha))
        self.assertTrue(torch.equal(alpha, glyph))
        self.assertTrue(torch.equal(result[alpha == 0], image.expand_as(result)[alpha == 0]))
        entries = json.loads(info)
        self.assertEqual([(e["text"], e["seed"]) for e in entries], [("1/2 01", 41), ("002 42", 42)])
        self.assertEqual(calls, [1, 2])

    def test_protection_and_opacity_preserve_raw_glyph(self):
        masks = torch.stack((torch.zeros(24, 48), torch.ones(24, 48)))
        out, _, alpha, glyph, _ = studio.render_batch(
            "A", "纯白", Layout(font=FONT, opacity=.5), 128, 64, "#000000", protect=masks)
        self.assertTrue(torch.equal(glyph[0], glyph[1]))
        self.assertGreater(glyph.max().item(), .9)
        torch.testing.assert_close(alpha[0], glyph[0] * .5, atol=1/255, rtol=0)
        self.assertFalse(alpha[1].any())
        self.assertFalse(out[1].any())

    def test_disagreeing_batch_lengths(self):
        for key, batch in (("image", torch.zeros(3, 16, 16, 3)), ("protect", torch.zeros(3, 16, 16))):
            with self.assertRaises(ValueError):
                studio.render_batch("A\nB", "纯白", Layout(font=FONT), 16, 16, "#000000", mode="逐行", **{key: batch})

    def test_straight_alpha_over_rgba(self):
        base = torch.tensor([[[0., 0., 1., .5], [.2, .3, .4, 0.]]])
        layer = torch.tensor([[[1., 0., 0., .5], [1., 1., 1., 0.]]])
        expected = torch.tensor([[[2/3, 0., 1/3, .75], [.2, .3, .4, 0.]]])
        torch.testing.assert_close(studio.blend(base, layer), expected)

    def test_rgba_batch_matches_full_frame_composite(self):
        image = torch.tensor([[0., 0., 1., .5], [.2, .3, .4, 0.]])[:, None, None, :].expand(2, 64, 128, 4)
        out, layer, _, _, _ = studio.render_batch(
            "ABC", "纯白", Layout(font=FONT, size=23, position="右下"), 16, 16, "#000000", image=image)
        torch.testing.assert_close(out, studio.blend(image, layer))
        self.assertGreater(out[1, ..., 3].max().item(), .9)

    def test_blank_text_keeps_rgba(self):
        image = torch.full((2, 48, 64, 4), .123456)
        out, _, alpha, glyph, _ = studio.render_batch(
            "", "纯白", Layout(font=FONT), 16, 16, "#333333", image=image, protect=torch.ones(48, 64))
        self.assertTrue(torch.equal(out, image))
        self.assertFalse(alpha.any() or glyph.any())
