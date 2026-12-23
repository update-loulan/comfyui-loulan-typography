import importlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
svg = importlib.import_module(f"{ROOT.name}.svg_styles")
effects = importlib.import_module(f"{ROOT.name}.effects")
sys.path.pop(0)


class TestSVG(unittest.TestCase):
    def test_presets_roundtrip(self):
        for name, style in effects.PRESETS.items():
            with self.subTest(name=name):
                self.assertEqual(svg.parse_svg(svg.style_to_svg(style)), style)

    def test_templates(self):
        self.assertIn("雾凇.svg", svg.svg_names())
        frost = svg.load_svg("雾凇.svg")
        self.assertEqual(frost.fill[2], "#76B9F8")
        self.assertEqual(frost.stroke_stops, (0, 1))
        self.assertEqual(frost.glow_blur, 7)
        station = svg.load_svg("珊瑚电台.svg")
        self.assertEqual(station.depth, 4.5)
        self.assertEqual(station.shadow_y, 6)
        self.assertEqual(station.stroke_width, 2.4)
        self.assertEqual(station.stops, (0, .45, .46, 1))
        for style in (frost, station):
            self.assertEqual(svg.parse_svg(svg.style_to_svg(style)), style)

    def test_sketch_layers(self):
        style = svg.parse_svg("""
          <svg xmlns:xlink="http://www.w3.org/1999/xlink">
            <defs>
              <text id="word" font-size="50">Demo</text>
              <linearGradient id="base">
                <stop offset=".15" style="stop-color:#aef;stop-opacity:0.5"/>
                <stop offset="90%" stop-color="#aabbee"/>
              </linearGradient>
              <linearGradient id="ink" x1="0" y1="100%" x2="0" y2="0" href="#base"/>
              <filter id="emboss">
                <feOffset dx="-2" dy="1"/>
                <feComposite operator="arithmetic" k2="-1" k3="1"/>
                <feGaussianBlur stdDeviation="1.5"/>
                <feColorMatrix values="0 0 0 0 0.25 0 0 0 0 1 0 0 0 0 0.5 0 0 0 .8 0"/>
              </filter>
            </defs>
            <g fill="none" stroke="none">
              <use xlink:href="#word" fill="url(#ink)"/>
              <use xlink:href="#word" stroke="black" stroke-width="2px"/>
              <use xlink:href="#word" filter="url(#emboss)"/>
            </g>
          </svg>
        """)
        self.assertEqual(style.angle, -90)
        self.assertEqual(style.fill, ("#AAEEFF80", "#aabbee"))
        self.assertEqual(style.stops, (.15, .9))
        self.assertEqual(style.stroke_width, 4)
        self.assertEqual(style.inner, "#40FF80CC")
        self.assertEqual((style.inner_x, style.inner_y, style.inner_blur), (-4, 2, 3))

    def test_outline_only_and_sizing(self):
        source = '<svg data-shadow-x="-10000"><path fill="none" stroke="rgba(0,0,255,.5)" stroke-width="50%"/></svg>'
        style = svg.parse_svg(source)
        self.assertEqual(style.fill, ("#00000000",))
        self.assertEqual(style.stroke, ("#0000FF80",))
        self.assertEqual(style.stroke_width, 25)
        self.assertEqual(style.shadow_x, -60)

    def test_untrusted_svg(self):
        for sample in (
            '<svg><script/></svg>',
            '<!DOCTYPE svg [<!ENTITY example "a">]><svg><text fill="red">&example;</text></svg>',
            '<svg><text fill="red" onload="doSomething()"/></svg>',
            '<svg><text fill="red" filter="url(https://example.org/f)"/></svg>',
            '<svg><use href="file:///sample.svg" fill="blue"/></svg>',
            '<?xml-stylesheet href="test.xsl"?><svg><rect fill="red"/></svg>',
            '<svg><text fill="url(#missing)"/></svg>',
            '<svg data-depth="nan"><rect fill="navy"/></svg>',
            '<svg data-shadow="broken"><rect fill="navy"/></svg>',
            '<svg><rect fill="#aaa" opacity="1e1000"/></svg>',
            '<svg><text fill="red">',
            '<svg>' + '<g>' * 80 + '<text fill="red"/>' + '</g>' * 80 + '</svg>',
            " " * (2 * 1024 * 1024 + 1),
        ):
            with self.subTest(sample=sample[:60]), self.assertRaises(ValueError):
                svg.parse_svg(sample)

    def test_save_only_derived_style_without_overwrite(self):
        source = '<svg><text fill="orange">confidential</text></svg>'
        with tempfile.TemporaryDirectory() as folder, patch.object(svg, "_DIRECTORY", Path(folder).resolve()):
            name = svg.save_svg("我的样式 1.0", source)
            self.assertEqual(name, "我的样式 1.0.svg")
            self.assertEqual(svg.svg_names(), [name])
            self.assertNotIn("confidential", (Path(folder) / name).read_text(encoding="utf-8"))
            with self.assertRaises(ValueError):
                svg.save_svg(name, '<svg><rect fill="blue"/></svg>')
            self.assertEqual(svg.load_svg(name), svg.parse_svg(source))
            for path in ("../foo", r"..\x", "CON.svg", "com1.test.svg", "D:/xx.svg", "a:b.svg", ""):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    svg.save_svg(path, source)
                with self.subTest(path=path), self.assertRaises(ValueError):
                    svg.load_svg(path)
            self.assertEqual(svg.svg_names(), [name])
