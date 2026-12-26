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
stickers = importlib.import_module(f"{ROOT.name}.stickers")
studio = importlib.import_module(f"{ROOT.name}.studio")
has_comfy = importlib.util.find_spec("comfy_api") is not None
if has_comfy:
    nodes = importlib.import_module(f"{ROOT.name}.art_nodes")
    cover_node = importlib.import_module(f"{ROOT.name}.cover_node")
    preview = importlib.import_module(f"{ROOT.name}.preview")
sys.path.pop(0)


def encoded(image):
    data = BytesIO()
    image.save(data, "PNG")
    return stickers.PNG_PREFIX + b64encode(data.getvalue()).decode("ascii")


def sticker(color="red", **changes):
    block = dict(field="sticker", kind="svg", label="印章", png=encoded(Image.new("RGBA", (8, 8), color)),
                 x=0, y=0, w=1, h=1, angle=0, opacity=1, behind=False)
    return {**block, **changes}


def cover_options(*blocks):
    design = dict(name="试排", paper="#FFFFFF", ink="#FF0000", accent="#0000FF", blocks=blocks)
    return dict(layout="自定义版式", seed=42, template_json=json.dumps(design),
                font=studio.Layout().font, body_font="同主字体", accent_font="同主字体",
                framing="原图", ratio="原图", zoom=1, shift_x=0, shift_y=0, barcode=True)


def render(*blocks, text="", layout=None, **args):
    return studio.render_batch(text, "纯白", layout or studio.Layout(), 64, 64, "#000000",
                               stickers_json=json.dumps(blocks), **args)


class StickerTests(unittest.TestCase):
    def test_png_transparency_and_transform_round_trip(self):
        image = Image.new("RGBA", (64, 64), (255, 255, 255, 0))
        image.paste((0, 255, 0, 128), (0, 0, 32, 64))
        art = sticker(kind="png", label="树叶.png", png=encoded(image), angle=90, opacity=.5, behind=True)
        saved = json.dumps([art])
        self.assertEqual(stickers.read_stickers(saved), [art])
        _, rgba, alpha, glyph, info = render(art)
        self.assertFalse(glyph.any())
        self.assertTrue(torch.equal(alpha, rgba[..., 3]))
        self.assertEqual(studio.bitmap(alpha[0]).getbbox(), (0, 0, 64, 32))
        self.assertEqual(studio.bitmap(rgba[0]).getpixel((16, 16)), (0, 255, 0, 64))
        self.assertEqual(json.loads(info)[0]["stickers"], [{k: v for k, v in art.items() if k != "png"}])
        photo = Image.new("RGB", (64, 64), "black")
        _, layer, _ = covers.draw_cover(photo, **cover_options(art))
        self.assertEqual(layer.tobytes(), studio.bitmap(rgba[0]).tobytes())

    def test_png_palette_transparency(self):
        image = Image.new("P", (8, 8))
        image.putpalette([255, 255, 255, 0, 0, 255])
        image.info["transparency"] = 0
        image.paste(1, (2, 2, 6, 6))
        art = sticker(kind="png", png=encoded(image), w=.125, h=.125, x=.5, y=.5)
        _, rgba, alpha, _, _ = render(art)
        self.assertEqual(studio.bitmap(alpha[0]).getbbox(), (34, 34, 38, 38))
        self.assertEqual(studio.bitmap(rgba[0]).getpixel((35, 35)), (0, 0, 255, 255))

    def test_png_rejects_animation_and_invisible_art(self):
        with self.assertRaisesRegex(ValueError, "完全透明"):
            render(sticker((255, 0, 0, 0), kind="png"))
        data = BytesIO()
        Image.new("RGB", (8, 8), "red").save(data, "PNG", save_all=True,
                                             append_images=[Image.new("RGB", (8, 8), "blue")])
        animated = stickers.PNG_PREFIX + b64encode(data.getvalue()).decode("ascii")
        with self.assertRaisesRegex(ValueError, "静态 PNG"):
            render(sticker(kind="png", png=animated))

    def test_contain_rotation_and_bleed(self):
        im = Image.new("RGBA", (16, 8), "red")
        im.paste("blue", (8, 0, 16, 8))
        art = sticker(png=encoded(im), x=.25, y=.25, w=.5, h=.5)
        _, _, alpha, glyph, _ = render(art)
        self.assertEqual(studio.bitmap(alpha[0]).getbbox(), (16, 24, 48, 40))
        self.assertFalse(glyph.any())
        _, layer, alpha, _, _ = render(dict(art, angle=90, x=-.25))
        self.assertEqual(studio.bitmap(alpha[0]).getbbox(), (0, 16, 8, 48))
        self.assertEqual(layer[0, 20, 4].tolist(), [1, 0, 0, 1])
        self.assertEqual(layer[0, 44, 4].tolist(), [0, 0, 1, 1])

    def test_layers_above_and_below_text(self):
        lower = sticker(behind=True)
        upper = sticker("blue", opacity=.5, kind="emoji", label="🌈")
        out, rgba, alpha, glyph, info = render(upper, lower, text="楼")
        self.assertTrue(torch.equal(alpha, rgba[..., 3]))
        self.assertTrue(torch.equal(out, rgba[..., :3]))
        self.assertEqual((glyph.min().item(), glyph.max().item()), (0, 1))
        torch.testing.assert_close(out[..., 1], glyph * 127 / 255, atol=1/255, rtol=0)
        self.assertTrue(torch.all(out[..., 2] >= 128/255))
        self.assertEqual(json.loads(info)[0]["stickers"][0]["label"], "🌈")
        self.assertNotIn("base64", info)
        _, _, _, pure, _ = render(text="楼")
        self.assertTrue(torch.equal(pure, glyph))
        _, rgba, _, _, _ = render(sticker(), sticker("blue"), text="楼", layout=studio.Layout(opacity=0))
        self.assertTrue(torch.all(rgba[..., 2] == 1))
        _, rgba, _, _, _ = render(sticker((123, 157, 231), opacity=.01))
        self.assertEqual(studio.bitmap(rgba[0]).getpixel((32, 32)), (123, 157, 231, 3))

    def test_batch_protection_and_rgba_input(self):
        source = torch.rand(1, 64, 80, 4)
        mask = torch.stack([torch.zeros(16, 20), torch.full((16, 20), .5), torch.ones(16, 20)])
        out, rgba, alpha, glyph, _ = render(sticker(), sticker("blue"), image=source, protect=mask)
        self.assertFalse(glyph.any())
        self.assertEqual(alpha[:, 32, 40].tolist()[::2], [1, 0])
        self.assertAlmostEqual(alpha[1, 32, 40].item(), 127/255)
        torch.testing.assert_close(out, studio.blend(source, rgba))
        self.assertTrue(torch.equal(out[2], source[0]))

    def test_cover_layer_order_and_subject(self):
        photo = Image.new("RGB", (64, 64), "white")
        mask = Image.new("L", photo.size)
        mask.paste(255, (0, 0, 32, 64))
        stripe = dict(field="box", x=0, y=.25, w=1, h=.5, color="accent")
        top = sticker("yellow", x=.4, w=.2, h=.2, y=.4, kind="emoji", label="🌟")
        board, layer, _ = covers.draw_cover(photo, protect=mask, **cover_options(sticker(behind=True), stripe, top))
        self.assertEqual(board.getpixel((4, 4)), (255, 255, 255))
        self.assertEqual(layer.getpixel((4, 4))[3], 0)
        self.assertEqual(board.getpixel((60, 4)), (255, 0, 0))
        self.assertEqual(board.getpixel((60, 32)), (0, 0, 255))
        self.assertEqual(board.getpixel((30, 32)), (255, 255, 0))

    def test_invalid_or_excessive_data(self):
        for source in [None, "{", "{}", "null", "[false]", " " * 1_500_001, json.dumps([sticker()] * 13)]:
            with self.subTest(input=str(source)[:32]), self.assertRaises(ValueError):
                stickers.read_stickers(source)
        with self.assertRaisesRegex(ValueError, "12"):
            covers.template_for("自定义版式", 42, cover_options(*([sticker()] * 13))["template_json"])
        for bad in [dict(kind="url"), dict(label=" "), dict(label="A"*65), dict(angle=True), dict(x=float("nan")),
                    dict(behind=1), dict(opacity=1.1), dict(y=-1.1), dict(w=0), dict(h=1.6), dict(png="file.png"),
                    dict(png=stickers.PNG_PREFIX + "A"*450000), dict(png=stickers.PNG_PREFIX + "????"),
                    dict(png=stickers.PNG_PREFIX + b64encode(b"<svg/>").decode("ascii")),
                    dict(png=encoded(Image.new("L", (1537, 1)))), dict(png=sticker()["png"][:-40])]:
            with self.subTest(field=list(bad)), self.assertRaises(ValueError):
                render(sticker(**bad))
            with self.subTest(cover=list(bad)), self.assertRaises(ValueError):
                covers.draw_cover(Image.new("RGB", (64, 64)), **cover_options(sticker(**bad)))


@unittest.skipUnless(has_comfy, "Run with ComfyUI on PYTHONPATH to test the V3 nodes")
class StickerNodeTests(unittest.TestCase):
    def test_text_optional_input_and_empty_text(self):
        field = next(f for f in nodes.ArtText.GET_SCHEMA().inputs if f.id == "stickers_json")
        self.assertEqual((field.id, field.default, field.optional), ("stickers_json", "", True))
        args = dict(text="", style="纯白", width=64, height=64, background="#000000", seed=1, mode="整段")
        self.assertFalse(nodes.ArtText.execute(**args).args[2].any())
        result, layer, alpha, glyph, _ = nodes.ArtText.execute(**args, stickers_json=json.dumps([sticker()])).args
        self.assertTrue(alpha.all())
        self.assertFalse(glyph.any())
        self.assertTrue(torch.equal(result, layer[..., :3]))

    def test_cover_proof_matches_execution(self):
        args = cover_options(sticker(angle=35, opacity=.6, x=-.2), sticker(kind="png", w=.3, h=.5, angle=-30))
        png, meta = cover_node.cover_proof(args, preview._values)
        output, rgba, alpha, _ = nodes.ArtCover.execute(torch.ones(1, 800, 600, 3), **args).args
        self.assertEqual((meta["width"], meta["height"]), (600, 800))
        self.assertTrue(torch.equal(rgba[..., 3], alpha))
        with Image.open(BytesIO(png)) as image:
            self.assertEqual(image.tobytes(), studio.bitmap(output[0]).tobytes())
