"""Query API over the IR (task 02.03): by name, by codepoint, by class."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import build, ir, query as q  # noqa: E402

CATALOG_IR = build.load_catalog()
CATALOG = q.Catalog(CATALOG_IR)
SYNTHETIC = q.Font(CATALOG, build.font_ir_from_file(ROOT / "tests/golden/ir/synthetic_metadata.json", CATALOG_IR))
BRAVURA = q.Font(CATALOG, build.font_ir(build.FONT_MANIFEST, "bravura", CATALOG_IR))


class CatalogQueryTest(unittest.TestCase):
    def test_by_name(self):
        g = CATALOG.glyph("noteheadBlack")
        self.assertEqual((g.kind, g.codepoint, g.codepoint_text, g.alternate_codepoint, g.range),
                         ("standard", 0xE0A4, "U+E0A4", 0x1D158, "noteheads"))
        self.assertEqual(CATALOG.glyph("4stringTabClef").codepoint_text, "U+E06E")
        self.assertIsNone(CATALOG.glyph("noSuchGlyph"))
        self.assertIsNone(CATALOG.glyph("noteheadBlackLarge"))   # optional glyphs are not standard

    def test_by_codepoint(self):
        for value in (0xE0A4, "U+E0A4"):
            self.assertEqual(CATALOG.by_codepoint(value).name, "noteheadBlack")
        self.assertIsNone(CATALOG.by_codepoint(0xF400))
        self.assertIsNone(CATALOG.by_codepoint(0x1D158))          # an alternate is not a primary
        self.assertEqual([g.name for g in CATALOG.by_alternate("U+1D158")], ["noteheadBlack"])
        # two glyphs share U+1D1B9: codepoint order, independent of input order
        self.assertEqual([g.name for g in CATALOG.by_alternate(0x1D1B9)],
                         ["mensuralBlackSemibrevisVoid", "mensuralWhiteSemibrevis"])
        self.assertLess(*(g.codepoint for g in CATALOG.by_alternate(0x1D1B9)))
        for bad in ("U+e0a4", "E0A4", "U+0E0A4", -1, 0x110000, True, None, 1.5):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                CATALOG.by_codepoint(bad)

    def test_by_class(self):
        members = CATALOG.members("accidentalsStandard")
        self.assertEqual(members[:3], ("accidentalFlat", "accidentalNatural", "accidentalSharp"))
        self.assertEqual(CATALOG.members("noSuchClass"), ())
        self.assertEqual(len(CATALOG.classes()), 85)
        self.assertEqual(len(CATALOG.classes_of("accidentalNatural")), 5)
        self.assertEqual(CATALOG.classes_of("noSuchGlyph"), ())
        self.assertIn("tf_ornaments", CATALOG.classes())
        self.assertIn("kodályHandSigns", CATALOG.ranges())
        self.assertEqual(CATALOG.range_of("accidentalSharp"), "standardAccidentals12Edo")

    def test_after_ir_round_trip(self):
        again = q.Catalog(ir.read(ir.serialize(CATALOG_IR), "c").ir)
        for name in ("noteheadBlack", "accidentalNatural", "6stringTabClef"):
            self.assertEqual(again.glyph(name), CATALOG.glyph(name))
        self.assertEqual(again.members("noteheads"), CATALOG.members("noteheads"))
        self.assertEqual(again.by_alternate(0x1D1B9), CATALOG.by_alternate(0x1D1B9))


class FontQueryTest(unittest.TestCase):
    def test_kinds(self):
        cases = {"noteheadBlack": ("standard", 0xE0A4), "noteheadBlackLarge": ("optional", 0xF400),
                 "gClefSmall": ("implicit", 0xF472), "tupletFuture": ("undeclared", None)}
        for name, expected in cases.items():
            g = SYNTHETIC.glyph(name)
            self.assertEqual((g.kind, g.codepoint), expected, name)
        self.assertIsNone(SYNTHETIC.glyph("csymMinorSmall.minorsmall"))   # dropped production name
        self.assertIsNone(SYNTHETIC.glyph("noSuchGlyph"))

    def test_by_codepoint(self):
        self.assertEqual(SYNTHETIC.by_codepoint("U+F400").name, "noteheadBlackLarge")
        self.assertEqual(SYNTHETIC.by_codepoint(0xF5D0).kind, "implicit")
        self.assertEqual(SYNTHETIC.by_codepoint(0xE050).name, "gClef")
        self.assertIsNone(SYNTHETIC.by_codepoint(0xF7FF))
        self.assertIsNone(SYNTHETIC.by_codepoint(0xF42C))   # excluded: standard-codepoint-mismatch

    def test_by_class(self):
        members = SYNTHETIC.members("noteheads")
        self.assertEqual(members[:len(CATALOG.members("noteheads"))], CATALOG.members("noteheads"))
        self.assertEqual(members[-1], "noteheadBlackLarge")
        self.assertEqual(SYNTHETIC.members("goldenOnlyClass"), ("noteheadBlackLarge",))
        self.assertEqual(SYNTHETIC.glyph("noteheadBlackLarge").classes, ("noteheads", "goldenOnlyClass"))

    def test_metrics_absent_is_none(self):
        self.assertEqual(SYNTHETIC.engraving_default("stemThickness"), 0.0)
        self.assertIsNone(SYNTHETIC.engraving_default("staffLineThickness"))
        self.assertIsNone(SYNTHETIC.engraving_default("fancyNewThickness"))   # unknown: not a default
        self.assertEqual(SYNTHETIC.advance_width("accidentalSharp"), 0.0)
        self.assertIsNone(SYNTHETIC.advance_width("noteheadWhole"))
        self.assertEqual(SYNTHETIC.anchor("noteheadBlack", "stemUpSE"), (1.18, 0.168))
        self.assertIsNone(SYNTHETIC.anchor("noteheadBlack", "mark0"))          # extension, not SMuFL
        self.assertIsNone(SYNTHETIC.anchor("noteheadWhole", "stemUpSE"))
        self.assertEqual(SYNTHETIC.bbox("noteheadWhole").ne, (1.7, 0.5))       # key was U+E0A2
        self.assertIsNone(SYNTHETIC.bbox("gClef"))
        self.assertEqual([a.name for a in SYNTHETIC.alternates("gClef")], ["gClefSmall", "gClefLarge"])

    def test_real_font(self):
        self.assertEqual(BRAVURA.name, "Bravura")
        self.assertEqual(BRAVURA.anchor("noteheadBlack", "stemUpSE"), (1.18, 0.168))
        self.assertGreater(BRAVURA.engraving_default("staffLineThickness"), 0)
        p = BRAVURA.provenance("glyphBBoxes", "noteheadBlack")
        self.assertEqual((p.source.path, p.pointer), ("bravura/bravura_metadata.json", "/glyphBBoxes/noteheadBlack"))
        self.assertEqual(BRAVURA.glyph("tupletBracketLeftItalic").kind, "undeclared")  # later SMuFL, kept
        self.assertEqual(BRAVURA.glyph("tuplet0").kind, "standard")

    def test_font_must_match_catalog(self):
        other = ir.CatalogIR(CATALOG_IR.registry, {**CATALOG_IR.sources,
                                                   "classes": ir.Source("classes", "x", "0" * 64, 1)})
        with self.assertRaises(ValueError):
            q.Font(q.Catalog(other), SYNTHETIC.ir)


if __name__ == "__main__":
    unittest.main()
