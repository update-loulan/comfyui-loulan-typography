import base64
import importlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
colors = importlib.import_module(f"{ROOT.name}.colors")
has_comfy = importlib.util.find_spec("comfy_api") is not None
if has_comfy:
    nodes = importlib.import_module(f"{ROOT.name}.color_nodes")
sys.path.pop(0)


class SwatchTests(unittest.TestCase):
    def test_models_and_ranges(self):
        for value, expected in {
            "ABC": "#AABBCC", "rgb(255, 17, 34)": "#FF1122", "0，0，255": "#0000FF",
            "RGB 100% 0% 50%": "#FF0080", "hsl(120deg 100% 50%)": "#00FF00",
            "hsv(240°,100,100)": "#0000FF", "HSB(0, 0%, 50%)": "#808080",
            "CMYK(0%,100%,100%,0%)": "#FF0000", "CMYK(0 0 0 100)": "#000000",
        }.items():
            with self.subTest(value=value):
                self.assertEqual(colors.normalized(value), expected)
        for bad in ("", "rgb(256, 0, 0)", "hsl(180, 101%, 0)", "CMYK(0,0,0)", "HSV(0,0,nan)"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                colors.normalized(bad)

    def test_spot_codes_require_user_mapping(self):
        with self.assertRaisesRegex(ValueError, "色库"):
            colors.parse_swatches("PANTONE 123 C")
        _, lookup = colors.color_library("PANTONE 123 C = #123456\nRAL 0000 = rgb(10,11,12)")
        chips = colors.parse_swatches("pantone  123 c\n自选 = RAL 0000", lookup)
        self.assertEqual(chips, [{"name": "pantone  123 c", "hex": "#123456"},
                                 {"name": "自选", "hex": "#0A0B0C"}])
        with self.assertRaisesRegex(ValueError, "冲突"):
            colors.color_library("Brand = #abc\nBRAND = #def")

    def test_csv_json_and_roundtrip(self):
        chips = colors.parse_swatches('\ufeffname,r,g,b\n"A,B",255,0,0\n青色,0,255,255')
        self.assertEqual(chips, colors.parse_swatches('{"A,B":"#FF0000","青色":"#00FFFF"}'))
        self.assertEqual(chips, colors.parse_swatches(json.dumps(chips)))
        self.assertEqual(colors.parse_swatches("name,hex\nA,#fff")[0]["hex"], "#FFFFFF")
        with self.assertRaises(ValueError):
            colors.parse_swatches(["#fff"] * 257)

    def test_render_without_default_font(self):
        with patch("PIL.ImageFont.load_default", side_effect=AssertionError):
            panel = colors.color_card(["#FF0000"] * 256)
            wheel = colors.color_card(["#FF0000", "#00FF00"], wheel=True, selected="#00FF00")
        self.assertEqual(panel.size, (960, 432))
        self.assertEqual(wheel.getpixel((160, 216)), (255, 0, 0))
        self.assertEqual(wheel.getpixel((250, 216)), (0, 255, 0))


@unittest.skipUnless(has_comfy, "Run with ComfyUI on PYTHONPATH to test the V3 nodes")
class ColorNodeTests(unittest.TestCase):
    def test_manual_roles_and_style(self):
        data = nodes.ArtPalette.execute(
            source="自定义色卡", colors="A = #123\nB = #456\nC = #789\nD = #ABC",
            main=2, secondary=3, ink=4, edge=1, shade=3).args
        self.assertEqual(data[2:7], ("#445566", "#778899", "#AABBCC", "#112233", "#778899"))
        self.assertEqual(data[0].fill[0], data[4])
        self.assertEqual(data[0].stroke[0], data[5])
        self.assertEqual(data[0].shadow[:7], data[6])
        self.assertEqual(json.loads(data[9])["swatches"][0]["name"], "A")
        with self.assertRaisesRegex(ValueError, "序号"):
            nodes.ArtPalette.execute(source="自定义色卡", colors="#fff", ink=2)

    def test_old_image_and_wheel_outputs(self):
        image = nodes.tensor(Image.new("RGB", (16, 16), "#FF0000"))
        palette = nodes.ArtPalette.execute(image, 6).args
        self.assertEqual(palette[2], "#FF0000")
        self.assertEqual(tuple(palette[1].shape), (1, 432, 960, 3))
        wheel = nodes.ArtHarmony.execute(palette[2], "互补色").args
        self.assertEqual(wheel[0].fill[1], wheel[2])
        self.assertEqual(wheel[2], "#00FFFF")
        self.assertEqual(wheel[7:9], ("#FF0000", "#00FFFF"))

    def test_color_service_matches_wheel_node(self):
        data = dict(base="Pantone demo", second="hsl(240, 100%, 50%)", scheme="自定义",
                    library="PANTONE DEMO = #ffeedd")
        result = nodes.color_preview(data)
        self.assertEqual(result["second"], "#0000FF")
        outputs = nodes.ArtHarmony.execute(**data).args
        self.assertEqual(outputs[0].fill, (result["base"], result["second"]))
        self.assertEqual(list(outputs[2:7]), result["schemes"])
        self.assertEqual(nodes.color_preview({})["colors"], [])

    def test_sample_upload(self):
        def sample(width):
            stream = io.BytesIO()
            Image.new("RGB", (width, 64), "#334455").save(stream, "PNG")
            return "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode()

        self.assertEqual(nodes.color_preview({"sample": sample(224)})["colors"],
                         [{"name": "", "hex": "#334455"}])
        for value in (sample(225), "https://example.org/img.png", "data:image/png;base64,!!"):
            with self.assertRaises(ValueError):
                nodes.color_preview({"sample": value})
