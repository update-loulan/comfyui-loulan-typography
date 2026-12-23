import importlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
colors = importlib.import_module(f"{ROOT.name}.colors")
landscape = importlib.import_module(f"{ROOT.name}.landscape")
composition = importlib.import_module(f"{ROOT.name}.composition")
sys.path.pop(0)


class ColorTests(unittest.TestCase):
    def test_palette_ignores_clear_pixels(self):
        img = Image.new("RGBA", (28, 28), (255, 0, 0, 0))
        img.paste((0, 255, 0, 255), (0, 0, 10, 10))
        report = colors.analyze(img)
        self.assertEqual(report["colors"], [("#00FF00", 1.0)])
        self.assertAlmostEqual(report["brightness"], 1.)
        self.assertAlmostEqual(report["saturation"], 1.)
        self.assertTrue(json.dumps(report))

    def test_dark_and_light_inks(self):
        for base in ("#000000", "#FFFFFF"):
            ink = colors.contrast_style(colors.analyze(Image.new("RGB", (1, 1), base)))
            self.assertNotEqual(ink.fill[0], base)

    def test_hue_and_card(self):
        base = colors.normalized("f00")
        schemes = colors.harmony(base)
        self.assertEqual(schemes[0], "#00FFFF")
        self.assertEqual(schemes[2], "#00FF00")
        self.assertEqual(len(set(schemes)), 5)
        card = colors.color_card([base, *schemes], wheel=True, selected=schemes[0])
        self.assertEqual(card.size, (960, 432))
        with self.assertRaises(ValueError):
            colors.normalized("rgb(300, 400, 500)")

    def test_configuration(self):
        mapping = json.loads(composition.COLOR_MAP.read_text(encoding="utf-8"))["color_style_mapping"]
        for family, names in mapping.items():
            for name in names:
                self.assertIn(name, composition.library(), family)
        with patch.object(composition, "COLOR_MAP") as file:
            file.read_text.return_value = '{"color_style_mapping":{"red":["纯黑"]}}'
            name, _ = composition.choose_style("随图配色", Image.new("RGB", (10, 10), "red"), 4)
            self.assertEqual(name, "纯黑")


class PaperTests(unittest.TestCase):
    def test_repeatable_foregrounds(self):
        for name in landscape.PAPERS:
            args = name, 256, 192, 27, .55, .66, .3, .1, 2
            first, mask = landscape.landscape(*args)
            again, second = landscape.landscape(*args)
            self.assertEqual(first.tobytes(), again.tobytes())
            self.assertEqual(mask.tobytes(), second.tobytes())
            self.assertEqual(mask.getextrema(), (0, 255))
            self.assertEqual(first.size, mask.size)

    def test_sunless_paper(self):
        img, _ = landscape.landscape("纸上朱砂", 192, 384, 9, .5, .5, .2, 0, 0)
        other, _ = landscape.landscape("纸上朱砂", 192, 384, 10, .5, .5, .2, 0, 0)
        self.assertNotEqual(img.tobytes(), other.tobytes())
