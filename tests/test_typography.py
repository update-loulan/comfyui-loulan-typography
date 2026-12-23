import unittest
from unittest.mock import patch

from typography import DEFAULT_FONT, font_names, rasterize


class FontTests(unittest.TestCase):
    def test_missing_font_is_not_a_path(self):
        self.assertEqual(font_names()[0], DEFAULT_FONT)
        with self.assertRaisesRegex(ValueError, "字体"):
            rasterize("abc", "../../hidden.ttf", 200, 100)

    @patch("typography._catalog", return_value={})
    def test_empty_font_directory(self, _catalog):
        with self.assertRaisesRegex(ValueError, "fonts"):
            rasterize("abc", "自动", 200, 100)

    def test_whitespace_means_no_ink(self):
        mask, info = rasterize("  \r\n\t", "自动", 4, 5)
        self.assertIsNone(mask.getbbox())
        self.assertEqual((info["lines"], info["size"]), ([], 0))


class LayoutTests(unittest.TestCase):
    font = DEFAULT_FONT
    def test_wrapping_keeps_words_together(self):
        mask, info = rasterize("Hello World", self.font, 384, 640)
        self.assertEqual(info["lines"], ["Hello", "World"])
        self.assertEqual(mask.mode, "L")
        self.assertEqual(mask.getbbox(), (0, 0, *mask.size))
        self.assertLessEqual(mask.width, 384)
        self.assertLessEqual(mask.height, 640)

    def test_cap_spacing_and_blank_lines(self):
        text = "ART\r\n\r\nTYPE"
        a, info = rasterize(text, self.font, 800, 500, size=60, wrap=False)
        b, _ = rasterize(text, self.font, 800, 500, size=60, wrap=False, tracking=.25, leading=.5)
        self.assertEqual(info["lines"], ["ART", "", "TYPE"])
        self.assertEqual(info["size"], 60)
        self.assertGreater(b.width, a.width)
        self.assertGreater(b.height, a.height)

    def test_vertical_columns_read_right_to_left(self):
        mask, info = rasterize("M\nMMM", self.font, 500, 500, size=60, direction="竖排", align="居左")
        self.assertEqual(info["lines"], ["M", "MMM"])
        bottom = mask.crop((0, mask.height // 2, mask.width, mask.height))
        self.assertLessEqual(bottom.getbbox()[2], mask.width // 2 + 1)

    def test_wrap_off_and_small_antialiased_text(self):
        mask, info = rasterize("Loulan Type Studio", self.font, 130, 220, wrap=False)
        self.assertEqual(info["lines"], ["Loulan Type Studio"])
        self.assertLessEqual(mask.width, 130)
        self.assertTrue(any(mask.histogram()[1:255]))

    def test_alignment(self):
        left, _ = rasterize("A\nAAAA", self.font, 500, 250, size=80, align="居左")
        right, _ = rasterize("A\nAAAA", self.font, 500, 250, size=80, align="居右")
        self.assertLess(left.crop((0, 0, left.width, left.height // 2)).getbbox()[2], left.width // 2)
        self.assertGreater(right.crop((0, 0, right.width, right.height // 2)).getbbox()[0], right.width // 2)

    @unittest.skipUnless(any("msyhbd.ttc" in f for f in font_names()), "Windows fixture")
    def test_widescreen_chinese_titles(self):
        font = next(name for name in font_names() if "msyhbd.ttc" in name)
        for text, lengths in (("风起楼兰", [4]), ("楼兰艺术字", [3, 2]), ("你好我的朋友", [3, 3]),
                              ("海风吹过那座山", [4, 3])):
            with self.subTest(text=text):
                mask, info = rasterize(text, font, 1076, 604)
                self.assertEqual(list(map(len, info["lines"])), lengths)
                self.assertEqual("".join(info["lines"]), text)
                self.assertLessEqual(mask.width, 1076)
                self.assertLessEqual(mask.height, 604)

    def test_legacy_workflows_render_with_bundled_font(self):
        original, _ = rasterize("风起楼兰 2026", DEFAULT_FONT, 640, 240)
        for label in ("自动", "行楷优先", "宋体优先", "请选择字体"):
            mask, info = rasterize("风起楼兰 2026", label, 640, 240)
            self.assertEqual(info["font"], DEFAULT_FONT)
            self.assertEqual(mask.tobytes(), original.tobytes())

    def test_no_system_font_substitution_for_unavailable_glyph(self):
        with self.assertRaisesRegex(ValueError, "缺少"):
            rasterize("😀", DEFAULT_FONT, 320, 160)

    def test_only_missing_characters_use_bundled_font(self):
        latin = [f for f in font_names() if f.lower().endswith(("(ariblk.ttf)", "(cambriab.ttf)", "(dejavusans.ttf)"))]
        if not latin:
            self.skipTest("Requires a Latin-only font")
        for label in latin:
            with self.subTest(font=label):
                title, info = rasterize("风起楼兰", label, 640, 240)
                expected, _ = rasterize("风起楼兰", DEFAULT_FONT, 640, 240)
                self.assertEqual(title.tobytes(), expected.tobytes())
                self.assertEqual(info["fallbacks"], [DEFAULT_FONT])
                roman, info = rasterize("TYPE", label, 600, 120)
                self.assertEqual(info["fallbacks"], [])
                serif, _ = rasterize("TYPE", DEFAULT_FONT, 600, 120)
                self.assertNotEqual(roman.tobytes(), serif.tobytes())
                for direction, tracking in (("横排", 0), ("横排", .08), ("竖排", .08)):
                    mask, info = rasterize("TYPE 楼兰", label, 320, 320, tracking=tracking, direction=direction)
                    self.assertEqual(info["font"], label)
                    self.assertEqual(info["fallbacks"], [DEFAULT_FONT])
                    self.assertTrue(mask.getbbox())
