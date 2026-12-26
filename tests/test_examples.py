"""Run the distributed workflows as saved, without supplying test-only assets."""
import importlib
import importlib.util
import json
from pathlib import Path
import sys
import tomllib
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
typography = importlib.import_module(f"{ROOT.name}.typography")
has_comfy = importlib.util.find_spec("comfy_api") is not None
if has_comfy:
    nodes = importlib.import_module(f"{ROOT.name}.art_nodes")
sys.path.pop(0)

EXAMPLES = sorted((ROOT / "examples").glob("*.json"))
TEXT_NODES = {"LoulanArtText", "LoulanArtGallery", "LoulanArtSVG", "LoulanArtCover"}


class ExampleTests(unittest.TestCase):
    def test_portable_defaults(self):
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        self.assertEqual([p.name[:2] for p in EXAMPLES], [f"{i:02}" for i in range(1, 13)])
        for path in EXAMPLES:
            with self.subTest(example=path.name):
                graph = json.loads(path.read_bytes())
                types = {node["type"] for node in graph["nodes"]}
                self.assertNotIn("LoadImage", types)
                if path.name.startswith("07"):
                    self.assertTrue({"LoulanArtPaper", "LoulanArtCover"} <= types)
                if path.name.startswith("09"):
                    self.assertTrue({"EmptyImage", "LoulanArtCover"} <= types)
                if path.name.startswith("10"):
                    stickers = [s for n in graph["nodes"] for s in
                                json.loads(n.get("widgets_values_named", {}).get("stickers_json") or "[]")]
                    self.assertEqual({s["kind"] for s in stickers}, {"svg", "emoji"})
                    self.assertTrue(all(s["png"].startswith("data:image/png;base64,") for s in stickers))
                if path.name.startswith("11"):
                    title = graph["nodes"][0]["widgets_values_named"]
                    self.assertEqual(json.loads(title["stickers_json"])[0]["kind"], "png")
                    fx = json.loads(title["effects_json"])
                    self.assertTrue(fx["warp"])
                    self.assertGreater(fx["finish"]["depth"], 0)
                if path.name.startswith("12"):
                    cover = next(n for n in graph["nodes"] if n["type"] == "LoulanArtCover")
                    blocks = json.loads(cover["widgets_values_named"]["template_json"])["blocks"]
                    self.assertTrue(any(b.get("effects", {}).get("finish", {}).get("material") == "鎏金" for b in blocks))
                for node in graph["nodes"]:
                    if node["type"].startswith("LoulanArt"):
                        self.assertEqual(node["properties"]["cnr_id"], project["name"])
                        # Retain the saved versions of the original workflows to exercise compatibility.
                        version = {"10": "1.2.0", "11": project["version"], "12": project["version"]}.get(path.name[:2], "1.1.1")
                        self.assertEqual(node["properties"]["ver"], version)
                    values = node.get("widgets_values_named", {})
                    self.assertEqual(node.get("widgets_values", []), list(values.values()), node["type"])
                    if node["type"] in TEXT_NODES:
                        self.assertEqual(values["font"], typography.DEFAULT_FONT)
                    if node["type"] == "LoulanArtCover":
                        self.assertEqual((values["body_font"], values["accent_font"]), ("同主字体", "同主字体"))

    @unittest.skipUnless(has_comfy, "Run with ComfyUI on PYTHONPATH to test the V3 nodes")
    def test_render_every_output(self):
        registry = {cls.GET_SCHEMA().node_id: cls for cls in nodes.NODES}
        for path in EXAMPLES:
            with self.subTest(example=path.name):
                graph = json.loads(path.read_bytes())
                links = {link[0]: link[1:5] for link in graph["links"]}
                results = {}
                outputs = 0
                for node in sorted(graph["nodes"], key=lambda item: item["order"]):
                    args = dict(node.get("widgets_values_named", {}))
                    for slot, port in enumerate(node["inputs"]):
                        if port.get("link") is not None:
                            source, index, target, dest = links[port["link"]]
                            self.assertEqual((target, dest), (node["id"], slot))
                            args[port["name"]] = results[source][index]
                    kind = node["type"]
                    if kind == "EmptyImage":
                        # The only core image source used by the examples is the blank portrait plate.
                        import torch
                        self.assertEqual(args["color"], 0xFFFFFF)
                        results[node["id"]] = (torch.ones(args["batch_size"], args["height"], args["width"], 3),)
                        continue
                    if kind in ("PreviewImage", "SaveImage"):
                        # Inspect the linked image batch without writing previews or saved files.
                        batch = args["images"]
                        self.assertEqual(batch.ndim, 4)
                        self.assertIn(batch.shape[-1], (3, 4))
                        self.assertGreater(batch.numel(), 0)
                        for image in batch.numpy():
                            self.assertGreater(image.max(), image.min())
                        outputs += 1
                        continue
                    if kind == "LoulanArtSVG":
                        self.assertEqual(args["action"], "仅试样")
                    results[node["id"]] = registry[kind].execute(**args).args
                self.assertGreater(outputs, 0)
