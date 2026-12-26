import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from typography import DEFAULT_FONT, rasterize
from warp import normalize_warp, warp_glyph


class WarpSettingsTests(unittest.TestCase):
    def test_identity_and_empty_masks_preserve_spacing(self):
        mask = Image.new("L", (50, 20))
        mask.putpixel((9, 12), 173)
        for settings in (None, {}, {"waves": 6},
                         dict(corners=[[0, 0], [1, 0], [1, 1], [0, 1]], arc=0, wave=0, shear=0)):
            self.assertEqual(normalize_warp(settings), {})
            self.assertIs(warp_glyph(mask, settings), mask)
        blank = Image.new("L", (1, 1))
        self.assertIs(warp_glyph(blank, {"arc": 1}), blank)

    def test_defaults_and_copy(self):
        raw = {"corners": [[-.5, 0], [1, 0], [1.5, 1], [0, 1]], "arc": -1}
        normalized = normalize_warp(raw)
        self.assertEqual(normalized, dict(raw, waves=2, wave=0, shear=0))
        self.assertEqual(normalize_warp(normalized), normalized)
        normalized["corners"][0][0] = 0
        self.assertEqual(raw["corners"][0][0], -.5)

    def test_invalid_values(self):
        for settings in ("", [], False, {"rotate": 15}, {"arc": 1.001}, {"arc": True},
                         {"wave": "1"}, {"shear": -1.1}, {"wave": float("nan")},
                         {"shear": float("inf")}, {"waves": 0}, {"waves": 7},
                         {"waves": True}, {"waves": 1.5}):
            with self.subTest(settings=settings), self.assertRaisesRegex(ValueError, "变形"):
                normalize_warp(settings)

    def test_invalid_quadrilaterals(self):
        for points in (None, [], [None] * 4, [[0, 0], [1], [1, 1], [0, 1]],
                       [[False, 0], [1, 0], [1, 1], [0, 1]],
                       [[float("nan"), 0], [1, 0], [1, 1], [0, 1]],
                       [[-.501, 0], [1, 0], [1, 1], [0, 1]],
                       [[0, 0], [0, 1], [1, 1], [1, 0]],  # reversed winding
                       [[0, 0], [1, 1], [1, 0], [0, 1]],  # crossed edges
                       [[0, 0], [1, 0], [.1, .1], [0, 1]],  # concave
                       [[0, 0], [1, 0], [.5, .50001], [0, 1]],  # nearly collinear
                       [[0, 0], [1, 0], [1, 0], [0, 1]]):
            with self.subTest(points=points), self.assertRaisesRegex(ValueError, "角"):
                normalize_warp({"corners": points})


class WarpRenderTests(unittest.TestCase):
    def test_perspective_compresses_the_far_half(self):
        mask = Image.new("L", (120, 60), 255)
        mask.paste(64, (0, 30, 120, 60))
        out = warp_glyph(mask, {"corners": [[0, 0], [1, 0], [.75, 1], [.25, 1]]})
        self.assertEqual(out.size, mask.size)
        self.assertEqual(out.getpixel((10, 1)), 255)
        self.assertEqual(out.getpixel((10, 58)), 0)
        # The halfway line in the source projects to y=40 when the far edge
        # is half the width of the near edge.
        self.assertEqual(np.count_nonzero(np.asarray(out)[:, 60] > 160), 40)

    def test_fine_strokes_survive_near_identity_and_extreme_compression(self):
        stripes = np.zeros((32, 1024), dtype=np.uint8)
        stripes[:, ::16] = 255
        mask = Image.fromarray(stripes)
        tiny = warp_glyph(mask, {"arc": .000001})
        self.assertEqual(tiny, mask.crop(mask.getbbox()))
        squeezed = warp_glyph(mask, {"corners": [[0, 0], [1/16, 0], [1/16, 1], [0, 1]]})
        self.assertEqual(squeezed.size, (64, 32))
        self.assertAlmostEqual(np.asarray(squeezed).mean(), stripes.mean(), delta=1)

    def test_arc_wave_and_shear_directions(self):
        mask = Image.new("L", (160, 40), 255)
        arch = warp_glyph(mask, {"arc": .5})
        self.assertEqual(arch.size, (160, 60))
        self.assertEqual([arch.getpixel((x, 5)) for x in (1, 80, 158)], [0, 255, 0])
        self.assertEqual(warp_glyph(mask, {"arc": -.5}), arch.transpose(Image.Transpose.FLIP_TOP_BOTTOM))
        wave = warp_glyph(mask, {"wave": 1, "waves": 2})
        self.assertEqual([wave.getpixel((x, 5)) for x in (20, 60, 100, 140)], [255, 0, 255, 0])
        slant = warp_glyph(mask, {"shear": .5})
        self.assertEqual(slant.size, (180, 40))
        self.assertEqual([slant.getpixel((x, 1)) for x in (5, 175)], [0, 255])
        self.assertEqual([slant.getpixel((x, 38)) for x in (5, 175)], [255, 0])

    def test_horizon_outside_quad_does_not_paint_stray_ink(self):
        mask = Image.new("L", (120, 120), 255)
        quad = [[.35, .45], [.45, .35], [1, .05], [.05, 1]]
        with np.errstate(all="raise"):
            out = warp_glyph(mask, {"corners": quad})
        self.assertIsNone(out.crop((0, 0, 30, 30)).getbbox())
        self.assertAlmostEqual(np.asarray(out).sum()/255, 1890, delta=2)

    def test_combined_warp_keeps_coverage_and_antialiased_edges(self):
        mask = Image.new("L", (200, 50), 255)
        warp = dict(corners=[[.1, 0], [.9, 0], [1, 1], [0, 1]], arc=-.8, wave=1, waves=3, shear=-.7)
        out = warp_glyph(mask, warp)
        self.assertEqual(out.mode, "L")
        self.assertEqual(out.getbbox(), (0, 0, *out.size))
        self.assertTrue(any(out.histogram()[1:255]))
        # Shearing and vertical displacements preserve the area of the trapezoid.
        self.assertAlmostEqual(np.asarray(out).sum()/255, 9000, delta=8)

    def test_glyphs_are_deterministic_and_leave_input_untouched(self):
        mask, _ = rasterize("风起  楼兰\nTYPE", DEFAULT_FONT, 600, 300, size=90)
        copy = mask.copy()
        settings = dict(corners=[[.2, .2], [1, 0], [1, 1], [0, 1]], arc=.4, wave=-.3, shear=.5)
        out = warp_glyph(mask, settings)
        self.assertEqual(out, warp_glyph(mask, normalize_warp(settings)))
        self.assertNotEqual(out, mask)
        self.assertEqual(mask, copy)
        self.assertEqual(out.getextrema(), (0, 255))

    @patch("warp._MAX_PIXELS", 60_000)
    def test_large_surfaces_keep_scale_and_aspect_ratio(self):
        mask = Image.new("L", (600, 400), 255)
        out = warp_glyph(mask, {"corners": [[-.5, -.5], [1.5, -.5], [1.5, 1.5], [-.5, 1.5]]})
        self.assertEqual(out.size, (300, 200))
        self.assertEqual(out.info["warp_scale"], .25)
        self.assertEqual(out.getextrema(), (255, 255))
