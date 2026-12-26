import importlib
import importlib.util
import json
from pathlib import Path
import sys
import unittest

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
covers = importlib.import_module(f"{ROOT.name}.covers")
typography = importlib.import_module(f"{ROOT.name}.typography")
has_comfy = importlib.util.find_spec("comfy_api") is not None
if has_comfy:
    node = importlib.import_module(f"{ROOT.name}.cover_node")
sys.path.pop(0)


BOX = dict(field="box", x=0, y=0, w=1, h=1, behind=True)


def design(*blocks):
    return dict(name="试排", paper="#FFFFFF", ink="#FF0000", accent="#0000FF", blocks=list(blocks))


def options(*blocks):
    return dict(layout="自定义版式", seed=42, template_json=json.dumps(design(*blocks)),
                font=typography.DEFAULT_FONT, body_font="同主字体", accent_font="同主字体",
                framing="原图", ratio="原图", zoom=1, shift_x=0, shift_y=0, barcode=True)


class CoverTemplateTests(unittest.TestCase):
    def test_builtins_can_be_exported_and_reimported(self):
        self.assertEqual(len(covers.BUILTINS), 100)
        for index, (name, data) in enumerate(covers.BUILTINS.items()):
            with self.subTest(name=name):
                self.assertEqual(data["name"], name)
                self.assertEqual(covers.template_for(name, 7), (data, index))
                encoded = json.dumps(data, ensure_ascii=False)
                self.assertEqual(covers.template_for("自定义版式", 7, encoded), (data, -1))

    def test_catalog_matches_layout_fields_and_previews(self):
        self.assertEqual(list(covers.CATALOG), list(covers.BUILTINS))
        self.assertEqual(set(v["shot"] for v in covers.CATALOG.values()), {"全身", "半身", "特写"})
        self.assertEqual(len(set(v["group"] for v in covers.CATALOG.values())), 9)
        geometry = set()
        for index, (name, item) in enumerate(covers.CATALOG.items(), 1):
            with self.subTest(name=name):
                self.assertEqual(item["id"], index)
                blocks = covers.BUILTINS[name]["blocks"]
                geometry.add(tuple((b["field"], b["x"], b["y"], b["w"], b["h"]) for b in blocks))
                fields = {b["field"] for b in blocks} & covers.TEXT.keys()
                self.assertEqual(fields, item["copy"].keys())
                for field, text in item["copy"].items():
                    self.assertTrue(text.strip())
                    self.assertLessEqual(len(text), 512)
                    if "\n" not in covers.TEXT[field][1]:
                        self.assertNotIn("\n", text)
                with Image.open(ROOT / "web" / "portraits" / f"{index:03}.webp") as preview:
                    self.assertEqual(preview.size, (420, 560))
                    preview.load()
        self.assertEqual(len(geometry), len(covers.CATALOG))

    def test_seeded_selection_is_reproducible(self):
        def sequence():
            return [covers.template_for("随机版式", seed) for seed in range(32)]
        picks = sequence()
        self.assertEqual(picks, sequence())
        self.assertGreater(len({index for _, index in picks}), 1)
        for data, index in picks:
            self.assertEqual((data, index), covers.template_for(data["name"], 0))

    def test_invalid_custom_templates(self):
        sources = ["", "{", "[]", json.dumps(design(*([BOX] * 41)))]
        for bad in (dict(x=True), dict(y=-2), dict(w=0), dict(h=2), dict(angle=181),
                    dict(color="#abc"), dict(field="other"), dict(face="custom.ttf"),
                    dict(behind=1), dict(metal=1), dict(shadow="true"), dict(text="a" * 513)):
            sources.append(json.dumps(design({**BOX, **bad})))
        for source in sources:
            with self.subTest(source=source[:80]), self.assertRaises(ValueError):
                covers.template_for("自定义版式", 9, source)

    def test_old_unselected_font_uses_bundled_face(self):
        params = dict(options(dict(BOX, field="literal", text="楼兰 A")), font=typography.UNSET)
        _, layer, _ = covers.draw_cover(Image.new("RGB", (160, 200)), **params)
        self.assertTrue(layer.getchannel("A").getbbox())

    def test_all_templates_with_bundled_font(self):
        texts = {key: text for key, (_, text) in covers.TEXT.items()}
        source = Image.new("RGB", (240, 400), "gray")
        for name in covers.BUILTINS:
            with self.subTest(name=name):
                params = dict(options(), layout=name, ratio="3:4", **texts)
                poster, layer, info = covers.draw_cover(source, **params)
                self.assertEqual((poster.size, layer.size), ((300, 400), (300, 400)))
                self.assertEqual(info["template"]["name"], name)
                self.assertIsNotNone(layer.getchannel("A").getbbox())


class CoverLayerTests(unittest.TestCase):
    def test_mask_only_occludes_layers_behind_subject(self):
        source = Image.new("RGB", (80, 100), "green")
        mask = Image.new("L", source.size)
        mask.paste(255, (20, 20, 60, 80))
        front = dict(BOX, behind=False, color="accent", x=.4, w=.2)
        poster, layer, _ = covers.draw_cover(source, protect=mask, **options(BOX, front))
        self.assertEqual(poster.getpixel((10, 50)), (255, 0, 0))
        self.assertEqual(poster.getpixel((30, 50)), source.getpixel((30, 50)))
        self.assertEqual(layer.getpixel((30, 50))[3], 0)
        self.assertEqual(layer.getpixel((40, 50)), (0, 0, 255, 255))

    def test_white_expansion_preserves_enclosed_white_detail(self):
        source = Image.new("RGB", (100, 100), "white")
        source.paste("black", (20, 15, 80, 85))
        source.paste("white", (35, 35, 65, 65))
        params = dict(options(BOX), framing="白底扩版")
        poster, layer, _ = covers.draw_cover(source, **params)
        self.assertEqual(poster.getpixel((12, 50)), (255, 0, 0))
        self.assertEqual(poster.getpixel((50, 50)), (255, 255, 255))
        self.assertEqual(layer.getpixel((50, 50))[3], 0)

    def test_metallic_ink_is_repeatable_and_tinted(self):
        first = covers._foil((320, 54), "#DDAA33")
        self.assertEqual(first.tobytes(), covers._foil((320, 54), "#DDAA33").tobytes())
        self.assertNotEqual(first.tobytes(), covers._foil((320, 54), "#8899CC").tobytes())
        self.assertGreater(len(set(first.tobytes())), 32)

    def test_barcode_switch_and_edge_clip(self):
        source = Image.new("RGB", (100, 100))
        params = options(dict(BOX, field="code", x=-.25, w=.5, h=.2))
        _, layer, _ = covers.draw_cover(source, **params)
        self.assertEqual(layer.getchannel("A").getbbox(), (0, 0, 25, 20))
        _, layer, _ = covers.draw_cover(source, **dict(params, barcode=False))
        self.assertIsNone(layer.getchannel("A").getbbox())


@unittest.skipUnless(has_comfy, "Run with ComfyUI on PYTHONPATH to test the V3 node")
class CoverNodeTests(unittest.TestCase):
    def test_batch_masks_and_reports(self):
        import torch
        images = torch.zeros(2, 40, 32, 3)
        masks = torch.stack((torch.zeros(40, 32), torch.ones(40, 32)))
        out, layers, alpha, report = node.ArtCover.execute(images, protect=masks, **options(BOX)).args
        self.assertEqual(tuple(out.shape), (2, 40, 32, 3))
        self.assertEqual(tuple(layers.shape), (2, 40, 32, 4))
        self.assertTrue(torch.equal(layers[..., 3], alpha))
        self.assertTrue(torch.equal(alpha, 1 - masks))
        self.assertEqual([item["seed"] for item in json.loads(report)], [42, 43])
        result = node.ArtCover.execute(images, protect=masks[1], **options(BOX)).args
        self.assertFalse(result[2].any())
        with self.assertRaisesRegex(ValueError, "遮罩"):
            node.ArtCover.execute(images, protect=torch.zeros(3, 40, 32), **options(BOX))
