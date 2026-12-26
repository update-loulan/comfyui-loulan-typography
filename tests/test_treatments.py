"""Exercise the same portable text effects through batch rendering and both editor proofs."""
from base64 import b64encode
import importlib
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import sys
import unittest

from PIL import Image
import torch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
covers = importlib.import_module(f"{ROOT.name}.covers")
studio = importlib.import_module(f"{ROOT.name}.studio")
has_comfy = importlib.util.find_spec("comfy_api") is not None
if has_comfy:
    nodes = importlib.import_module(f"{ROOT.name}.art_nodes")
    cover_node = importlib.import_module(f"{ROOT.name}.cover_node")
    preview = importlib.import_module(f"{ROOT.name}.preview")
sys.path.pop(0)


def png(color, size=(8, 8)):
    data = BytesIO()
    Image.new("RGBA", size, color).save(data, "PNG")
    return "data:image/png;base64," + b64encode(data.getvalue()).decode("ascii")


GOLD = {"warp": {"arc": .4}, "finish": {"material": "鎏金", "depth": 6, "bevel": 2, "glow": 4}}
TEXTURE = {"finish": {"material": "外接贴图"}, "texture": png("#00FF00")}
STICKER = dict(field="sticker", kind="png", label="蓝印", png=png("blue"), x=0, y=0, w=.1, h=.12)
TITLE = dict(field="literal", text="楼兰", x=.08, y=.25, w=.84, h=.5, align="center")


def render(**options):
    return studio.render_batch("楼兰", "纯白", studio.Layout(size=56), 320, 200, "#000000", **options)


def cover_options(*blocks):
    design = dict(name="字效试排", paper="#FFFFFF", ink="#111111", accent="#883322", blocks=blocks)
    return dict(layout="自定义版式", seed=42, template_json=json.dumps(design, ensure_ascii=False),
                font=studio.Layout().font, body_font="同主字体", accent_font="同主字体",
                framing="原图", ratio="原图", zoom=1, shift_x=0, shift_y=0, barcode=True)


class TreatmentTests(unittest.TestCase):
    def test_omitted_and_inactive_effects_keep_legacy_output(self):
        expected = render()
        inactive = {"warp": {"arc": 0}, "finish": {"material": "原样", "depth": 0}}
        for source in ("", "{}", json.dumps(inactive)):
            with self.subTest(source=source):
                actual = render(effects_json=source)
                for ref, value in zip(expected[:4], actual[:4]):
                    self.assertTrue(torch.equal(ref, value))
                self.assertEqual(expected[4], actual[4])
        photo = Image.new("RGB", (320, 200))
        title = dict(TITLE, metal=True, shadow=True)
        _, old, _ = covers.draw_cover(photo, **cover_options(title))
        _, new, _ = covers.draw_cover(photo, **cover_options(dict(title, effects=inactive)))
        self.assertEqual(new, old)

    def test_warped_glyph_excludes_finish_sticker_and_protection(self):
        _, _, plain, _, _ = render()
        _, _, warped, pure, _ = render(effects_json=json.dumps({"warp": GOLD["warp"]}))
        self.assertFalse(torch.equal(plain, warped))
        self.assertTrue(torch.equal(warped, pure))
        source = json.dumps(GOLD)
        _, _, ink, expected, _ = render(effects_json=source)
        # Fitting glow and extrusion may shift the glyph origin, but never paint into the glyph.
        a, b = studio.bitmap(pure[0]), studio.bitmap(expected[0])
        self.assertEqual(a.crop(a.getbbox()), b.crop(b.getbbox()))
        self.assertTrue((ink[expected == 0] > 0).any())
        masks = torch.stack([torch.zeros(20, 32), torch.ones(20, 32)])
        out, rgba, alpha, glyph, info = render(effects_json=source, stickers_json=json.dumps([STICKER]),
                                                protect=masks)
        self.assertTrue(torch.equal(glyph, expected.expand_as(glyph)))
        self.assertTrue(torch.equal(alpha, rgba[..., 3]))
        self.assertEqual(rgba[0, 12, 16].tolist(), [0, 0, 1, 1])
        self.assertFalse(alpha[1].any())
        torch.testing.assert_close(out, studio.blend(torch.zeros_like(out), rgba))
        self.assertEqual(json.loads(info)[0]["effects"]["warp"]["arc"], .4)
        self.assertNotIn("base64", info)

    def test_embedded_texture_fills_only_the_face(self):
        _, rgba, alpha, glyph, report = render(effects_json=json.dumps(TEXTURE))
        self.assertTrue(torch.equal(alpha, glyph))
        self.assertTrue(torch.equal(render()[3], glyph))
        opaque = rgba[..., :3][alpha == 1]
        self.assertGreater(len(opaque), 0)
        self.assertTrue((opaque == torch.tensor([0, 1, 0])).all())
        self.assertEqual(json.loads(report)[0]["effects"]["finish"]["material"], "外接贴图")
        self.assertNotIn("base64", report)

    def test_template_round_trip_and_subject_occlusion(self):
        photo = Image.new("RGB", (320, 200), "white")
        params = cover_options(dict(TITLE, effects=TEXTURE, behind=True), STICKER)
        template, _ = covers.template_for(params["layout"], params["seed"], params["template_json"])
        self.assertEqual(template, json.loads(params["template_json"]))
        params["template_json"] = json.dumps(template)
        _, layer, _ = covers.draw_cover(photo, **params)
        self.assertTrue((studio.tensor(layer) == torch.tensor([0, 1, 0, 1])).all(dim=-1).any())
        _, hidden, _ = covers.draw_cover(photo, protect=Image.new("L", photo.size, 255), **params)
        _, only_sticker, _ = covers.draw_cover(photo, **cover_options(STICKER))
        self.assertEqual(hidden, only_sticker)
        _, gold, _ = covers.draw_cover(photo, **cover_options(dict(TITLE, effects=GOLD)))
        _, plain, _ = covers.draw_cover(photo, **cover_options(TITLE))
        self.assertNotEqual(gold.getchannel("A"), plain.getchannel("A"))

    def test_malformed_json_and_invalid_effect_values(self):
        for source in (None, "{", "[]", "null", "{}" + " " * 459_999):
            with self.subTest(source=str(source)[:12]), self.assertRaises(ValueError):
                render(effects_json=source)
        for block in (STICKER, dict(field="box", x=0, y=0, w=1, h=1)):
            params = cover_options(dict(block, effects=GOLD))
            with self.subTest(field=block["field"]), self.assertRaises(ValueError):
                covers.template_for(params["layout"], params["seed"], params["template_json"])
        photo = Image.new("RGB", (64, 64))
        for bad in (
            {"unknown": 0}, {"warp": {"arc": 2}}, {"warp": {"wave": True}},
            {"finish": {"depth": -1}}, {"finish": {"material": "不存在"}},
            {"texture": png("red")}, {"finish": TEXTURE["finish"]},
            dict(TEXTURE, texture="file.png"), dict(TEXTURE, texture="data:image/png;base64,????"),
            dict(TEXTURE, texture=png((0, 0, 0, 0))), dict(TEXTURE, texture=png("red", (1537, 1))),
        ):
            with self.subTest(text=bad), self.assertRaises(ValueError):
                render(effects_json=json.dumps(bad))
            with self.subTest(cover=bad), self.assertRaises(ValueError):
                covers.draw_cover(photo, **cover_options(dict(TITLE, effects=bad)))


@unittest.skipUnless(has_comfy, "Run with ComfyUI on PYTHONPATH to test both proofs")
class TreatmentProofTests(unittest.TestCase):
    def test_optional_input_and_text_proof_match_execution(self):
        field = next(f for f in nodes.ArtText.GET_SCHEMA().inputs if f.id == "effects_json")
        self.assertEqual((field.default, field.optional), ("", True))
        args = dict(text="楼兰", style="纯白", font=studio.Layout().font, size=56, width=320, height=200,
                    seed=42, mode="整段", background="#000000", rotation=8)
        for effects in (GOLD, TEXTURE):
            with self.subTest(material=effects["finish"]["material"]):
                params = dict(args, effects_json=json.dumps(effects))
                content, meta = preview.preview(params)
                _, layer, _, _, report = nodes.ArtText.execute(**params).args
                self.assertEqual(list(meta["box"]), json.loads(report)[0]["box"])
                with Image.open(BytesIO(content)) as proof:
                    self.assertEqual(proof.mode, "RGBA")
                    self.assertEqual(proof.tobytes(), studio.bitmap(layer[0]).tobytes())
        with self.assertRaises(ValueError):
            preview.preview(dict(args, effects_json="{"))

    def test_cover_proof_matches_execution_for_mixed_layers(self):
        params = cover_options(dict(TITLE, effects=GOLD, y=.15, h=.3),
                               dict(TITLE, effects=TEXTURE, y=.55, h=.3), STICKER)
        content, meta = cover_node.cover_proof(params, preview._values)
        out, rgba, alpha, _ = nodes.ArtCover.execute(torch.ones(1, 800, 600, 3), **params).args
        self.assertTrue(torch.equal(alpha, rgba[..., 3]))
        self.assertEqual((meta["width"], meta["height"]), (600, 800))
        with Image.open(BytesIO(content)) as proof:
            self.assertEqual(proof.mode, "RGB")
            self.assertEqual(proof.tobytes(), studio.bitmap(out[0]).tobytes())
