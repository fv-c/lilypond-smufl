"""Pure Python parts of the SVG.01 diagnostics (experiments/svg.01); LilyPond is not needed."""

import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools"), str(ROOT / "experiments" / "svg.01")]

import inspect_svg  # noqa: E402
import proto  # noqa: E402
from smufl_core import outline  # noqa: E402

QUADRATIC = [[("M", 0, 0), ("Q", 50, 100, 100, 0), ("L", 0, 0)]]


class FakeFont:
    units = 1000

    def identity(self):
        return "ab" * 32

    def contours(self, code):
        return [[("M", 0, 0), ("L", code - 0xE000, 0), ("L", 0, 10)]]


def text(code, family="Fake", size="4.0"):
    return (f'<text font-family="{family}" font-size="{size}" text-anchor="start" fill="currentColor">\n'
            f"<tspan>{chr(code)}</tspan>\n</text>\n")


SVG = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">\n'
       "<style>\n</style>\n{}</svg>\n")


class SvgAudit(unittest.TestCase):
    def test_path_data_reads_back(self):
        data = proto.path_data(QUADRATIC)
        self.assertEqual(data, "M0 0Q50 100 100 0L0 0Z")
        self.assertEqual(outline.bounds(inspect_svg.contours_of(data)), outline.bounds(QUADRATIC))

    def test_quadratic_curves_keep_their_box_as_cubics(self):
        words = proto.commands(QUADRATIC).split()
        self.assertEqual([w for w in words if w.isalpha()], ["moveto", "curveto", "lineto", "closepath"])
        cubic = [float(v) for v in words[4:10]]
        box = outline.bounds([[("M", 0, 0), ("C", *cubic)]])
        for got, expected in zip(box, outline.bounds(QUADRATIC)):
            self.assertAlmostEqual(got, expected, delta=0.001)

    def test_relative_and_short_commands(self):
        self.assertEqual(outline.bounds(inspect_svg.contours_of("M1 1h2v3h-2z")), (1, 1, 3, 4))
        self.assertEqual(outline.bounds(inspect_svg.contours_of("m0 0c0 10 10 10 10 0s10 -10 10 0")),
                         (0, -7.5, 20, 7.5))

    def test_transforms_compose_from_the_left(self):
        m = inspect_svg.transform("translate(10, 5) scale(2, -2)")
        self.assertEqual(inspect_svg.moved(m, [[("M", 1, 1)]]), [[("M", 12, 3)]])
        x, y = inspect_svg.moved(inspect_svg.transform("rotate(90 1 1)"), [[("M", 2, 1)]])[0][0][1:]
        self.assertAlmostEqual(x, 1)
        self.assertAlmostEqual(y, 2)

    def test_use_writes_each_outline_once(self):
        svg = SVG.format(text(0xE0A4) * 3 + text(0xE050) + text(0xE0A4, "Another"))
        new = proto.to_use(svg.replace(text(0xE0A4, "Another"), ""), {"Fake": FakeFont()})
        root = ElementTree.fromstring(new)
        ids = [e.get("id") for e in root.iter() if e.get("id")]
        self.assertEqual(ids, ["gabababababababab-e050", "gabababababababab-e0a4"])
        self.assertEqual(new.count("<use "), 4)
        self.assertNotIn("<text", new)
        self.assertEqual(len(inspect_svg.shapes(root, False)), 4)

    def test_ordinary_text_is_left_alone(self):
        svg = SVG.format('<text font-family="serif" font-size="4.0" text-anchor="start" fill="currentColor">\n'
                         "<tspan>a &lt; b</tspan>\n</text>\n")
        self.assertEqual(proto.text_glyphs(svg), {})


if __name__ == "__main__":
    unittest.main()
