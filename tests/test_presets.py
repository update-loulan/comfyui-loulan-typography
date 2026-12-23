from dataclasses import asdict
import importlib
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
effects = importlib.import_module(f"{ROOT.name}.effects")
presets = importlib.import_module(f"{ROOT.name}.preset_data")
has_comfy = importlib.util.find_spec("comfy_api") is not None
if has_comfy:
    nodes = importlib.import_module(f"{ROOT.name}.art_nodes")
    preview = importlib.import_module(f"{ROOT.name}.preview")
    studio = importlib.import_module(f"{ROOT.name}.studio")
sys.path.pop(0)


def preset(style, name="试样"):
    return json.dumps({"name": name, "style": style}, ensure_ascii=False)


class PresetTests(unittest.TestCase):
    def test_all_builtins_round_trip(self):
        for name, style in effects.PRESETS.items():
            with self.subTest(name=name):
                self.assertEqual(presets.read_style(preset(asdict(style), name)), (name, style))

    def test_defaults_colors_and_hard_gradient_edges(self):
        style = {"fill": ["#FF000099", "#11AABB", "#818285"], "stops": [0, .5, .5],
                 "stroke": ["#FFFFFF", "#000000"], "stroke_stops": [0, 1], "shadow_x": -14.5}
        name, result = presets.read_style(preset(style, "  硬边  "))
        self.assertEqual(name, "硬边")
        self.assertEqual(result.stops, (0, .5, .5))
        self.assertEqual(result.fill[0], "#FF000099")
        self.assertEqual(result.stroke_stops, (0, 1))
        self.assertEqual(result.shadow_x, -14.5)
        self.assertEqual(result.angle, effects.Style().angle)

    def test_malformed_document(self):
        valid = {"fill": ["#AABBCC"]}
        for source in ("", "{}", "{", None, "[]", "x"*16385, preset(None),
                       preset(valid, " "), preset(valid, "a"*61), preset(valid, 0), preset({})):
            with self.subTest(source=str(source)[:75]), self.assertRaises(ValueError):
                presets.read_style(source)

    def test_invalid_fields(self):
        for bad in (
            {"fill": []}, {"fill": ["#ABC"]}, {"fill": "#ABCDEF"}, {"fill": ["#ABCDEF"]*65},
            {"stroke": ["#ABCDEF", 5]}, {"shadow": "tomato"}, {"extra": True},
            {"stops": [1, 0]}, {"stops": [0, 1.01]}, {"stops": [0, True]}, {"stops": [.2]},
            {"stroke_stops": [0, 1]}, {"angle": 361}, {"depth": -1}, {"stroke_width": True},
            {"shadow_y": -61}, {"inner_blur": float("nan")}, {"glow_blur": float("inf")},
        ):
            with self.subTest(data=bad), self.assertRaises(ValueError):
                presets.read_style(preset({"fill": ["#000000", "#FFFFFF"], **bad}))


@unittest.skipUnless(has_comfy, "Run with ComfyUI on PYTHONPATH to test the V3 nodes")
class PresetNodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        font = nodes.font_names()[0]
        cls.args = dict(text="ART", style=presets.CUSTOM, font=font, width=256, height=144,
                        background="#142334", seed=8, mode="整段")

    def test_embedded_and_external_styles_render_identical_layers(self):
        defaults = {item.id: item.default for item in nodes.ArtStyle.GET_SCHEMA().inputs if not item.optional}
        style = nodes.ArtStyle.execute(**defaults).args[0]
        recipe = preset(asdict(style), "自定义渐变")
        embedded = nodes.ArtText.execute(**self.args, custom_preset=recipe).args
        external = nodes.ArtText.execute(**self.args, custom=style, custom_preset="invalid").args
        self.assertTrue(embedded[2].any())
        self.assertEqual(json.loads(embedded[4])[0]["style"], "自定义渐变")
        for first, second in zip(embedded[:4], external[:4]):
            self.assertTrue(first.equal(second))
        png, _ = preview.preview(dict(**self.args, custom_preset=recipe))
        with Image.open(BytesIO(png)) as proof:
            self.assertEqual(proof.tobytes(), studio.bitmap(embedded[1][0]).tobytes())

    def test_invalid_json_only_checked_for_active_custom_preset(self):
        with self.assertRaises(ValueError):
            nodes.ArtText.execute(**self.args, custom_preset="invalid")
        standard = dict(self.args, style=next(iter(effects.PRESETS)))
        output = nodes.ArtText.execute(**standard, custom_preset="invalid").args
        self.assertTrue(output[2].any())
