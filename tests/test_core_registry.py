"""Standard registry and font-specific optional glyphs (task 02.01)."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import build, registry as reg, safejson  # noqa: E402

GLYPHS = {
    "noteheadBlack": {"codepoint": "U+E0A4", "description": "Black notehead", "alternateCodepoint": "U+1D158"},
    "noteheadWhole": {"codepoint": "U+E0A2", "description": "Whole notehead"},
    "accidentalSharp": {"codepoint": "U+E262", "description": "Sharp", "alternateCodepoint": "U+266F"},
}
CLASSES = {"noteheads": ["noteheadBlack", "noteheadWhole"],
           "accidentals": ["accidentalSharp"], "accidentalsStandard": ["accidentalSharp"]}
RANGES = {
    "noteheads": {"description": "Noteheads", "glyphs": ["noteheadWhole", "noteheadBlack"],
                  "range_start": "U+E0A0", "range_end": "U+E0FF"},
    "standardAccidentals12Edo": {"description": "Standard accidentals", "glyphs": ["accidentalSharp"],
                                 "range_start": "U+E260", "range_end": "U+E26F"},
}


def deep(value):
    import copy
    return copy.deepcopy(value)


def make(glyphs=None, classes=None, ranges=None):
    return reg.build(deep(GLYPHS if glyphs is None else glyphs),
                     deep(CLASSES if classes is None else classes),
                     deep(RANGES if ranges is None else ranges), "1.4")


class SyntheticRegistryTest(unittest.TestCase):
    def test_clean(self):
        registry, diags = make()
        self.assertEqual(len(diags), 0)
        self.assertEqual(len(registry), 3)
        g = registry.glyph("accidentalSharp")
        self.assertEqual(g.classes, ("accidentals", "accidentalsStandard"))
        self.assertEqual(g.range, "standardAccidentals12Edo")
        self.assertEqual(registry.by_codepoint(0xE0A4).name, "noteheadBlack")
        self.assertEqual([x.name for x in registry.by_alternate(0x266F)], ["accidentalSharp"])
        self.assertEqual(registry.members("noteheads"), ("noteheadBlack", "noteheadWhole"))
        self.assertEqual(registry.ranges["noteheads"].glyphs, ("noteheadWhole", "noteheadBlack"))

    def assertCodes(self, diags, expected):
        self.assertEqual(sorted(diags.codes()), sorted(expected), [str(d) for d in diags])

    def test_duplicate_codepoint(self):
        glyphs = deep(GLYPHS)
        glyphs["noteheadBlackCopy"] = {"codepoint": "U+E0A4", "description": "copy"}
        registry, diags = make(glyphs)
        self.assertCodes(diags, ["duplicate-codepoint"])
        self.assertNotIn("noteheadBlackCopy", registry)
        self.assertEqual(diags.errors[0].pointer, "/noteheadBlackCopy/codepoint")

    def test_duplicate_name_via_json(self):
        text = (b'{"noteheadBlack": {"codepoint": "U+E0A4", "description": "a"},'
                b' "noteheadBlack": {"codepoint": "U+E0A5", "description": "b"}}')
        doc, diags = safejson.loads(text, "glyphnames.json")
        self.assertEqual([(d.code, d.pointer) for d in diags], [("duplicate-key", "/noteheadBlack")])

    def test_invalid_codepoints(self):
        cases = {"U+e0a4": "invalid-codepoint", "U+D800": "invalid-codepoint", "": "invalid-codepoint",
                 "U+0041": "codepoint-outside-standard-range",
                 "U+F400": "codepoint-outside-standard-range",
                 "U+1D11E": "codepoint-outside-standard-range"}
        for value, code in cases.items():
            glyphs = deep(GLYPHS)
            glyphs["noteheadWhole"]["codepoint"] = value
            registry, diags = make(glyphs)
            self.assertIn(code, diags.codes(), value)
            self.assertNotIn("noteheadWhole", registry)

    def test_invalid_alternate(self):
        for value in ("U+E0A4", "U+F0000", "U+000A", "1D158", "U+DFFF"):
            glyphs = deep(GLYPHS)
            glyphs["noteheadBlack"]["alternateCodepoint"] = value
            registry, diags = make(glyphs)
            self.assertEqual(diags.codes(), ["invalid-alternate-codepoint"], value)
            self.assertIsNone(registry.glyph("noteheadBlack").alternate_codepoint)

    def test_duplicate_alternate_is_a_warning(self):
        glyphs = deep(GLYPHS)
        glyphs["noteheadWhole"]["alternateCodepoint"] = "U+1D158"
        registry, diags = make(glyphs)
        self.assertEqual([d.severity for d in diags], ["warning"])
        self.assertEqual(len(registry.by_alternate(0x1D158)), 2)

    def test_bad_names_and_fields(self):
        glyphs = deep(GLYPHS)
        glyphs["bad name"] = {"codepoint": "U+E0A0", "description": "x"}
        glyphs["x" * 65] = {"codepoint": "U+E0A1", "description": "x"}
        glyphs["noteheadWhole"]["extra"] = 1
        del glyphs["accidentalSharp"]["description"]
        _, diags = make(glyphs)
        self.assertEqual(sorted(diags.codes()), ["invalid-name", "invalid-name", "missing-description",
                                                 "unknown-field", "unknown-glyph", "unknown-glyph",
                                                 "unknown-glyph"])

    def test_class_problems(self):
        classes = {"noteheads": ["noteheadBlack", "noteheadBlack", "nope", 3], "bad name": []}
        _, diags = make(classes=classes)
        self.assertCodes(diags, ["duplicate-class-member", "unknown-glyph", "wrong-type", "invalid-name"])

    def test_group_names(self):
        self.assertTrue(reg.valid_group_name("tf_ornaments"))
        self.assertTrue(reg.valid_group_name("kodályHandSigns"))
        self.assertFalse(reg.valid_group_name("kodályHandSigns"))  # not NFC
        for bad in ("", "a b", "a/b", "x" * 65, 3, None):
            self.assertFalse(reg.valid_group_name(bad), bad)

    def test_range_problems(self):
        ranges = deep(RANGES)
        ranges["overlap"] = {"description": "o", "glyphs": ["noteheadBlack"],
                             "range_start": "U+E0F0", "range_end": "U+E10F"}
        ranges["empty"] = {"description": "e", "glyphs": [], "range_start": "U+E110", "range_end": "U+E100"}
        ranges["standardAccidentals12Edo"]["range_start"] = "U+E263"
        _, diags = make(ranges=ranges)
        self.assertCodes(diags, ["range-overlap", "glyph-in-multiple-ranges", "invalid-range",
                                 "glyph-outside-range", "glyph-without-range"])

    def test_wrong_roots(self):
        _, diags = reg.build([], "x", None, "1.4")
        self.assertEqual(diags.codes(), ["wrong-type"] * 3)


class OptionalGlyphTest(unittest.TestCase):
    def setUp(self):
        self.registry, _ = make()

    def font(self, optional, **extra):
        return reg.font_glyphs({"fontName": "Test", "fontVersion": "1.0", "optionalGlyphs": optional, **extra},
                               self.registry, "test.json")

    def test_kept_separate_from_registry(self):
        glyphs, diags = self.font({"noteheadBlackLarge": {"codepoint": "U+F400", "classes": ["noteheads"],
                                                          "description": "Large black notehead"}})
        self.assertEqual(len(diags), 0)
        self.assertNotIn("noteheadBlackLarge", self.registry)
        self.assertIsNone(self.registry.by_codepoint(0xF400))
        self.assertEqual(glyphs.glyph("noteheadBlackLarge").classes, ("noteheads",))
        self.assertEqual(glyphs.by_codepoint(0xF400).name, "noteheadBlackLarge")
        self.assertEqual(reg.resolve("noteheadBlackLarge", self.registry, glyphs)[0], "optional")
        self.assertEqual(reg.resolve("noteheadBlack", self.registry, glyphs)[0], "standard")
        self.assertIsNone(reg.resolve("noteheadBlackLarge", self.registry))
        self.assertIsNone(reg.resolve("missing", self.registry, glyphs))

    def test_standard_name_wins(self):
        glyphs, diags = self.font({"noteheadBlack": {"codepoint": "U+F401"}})
        self.assertEqual(diags.codes(), ["optional-shadows-standard"])
        self.assertIsNone(glyphs.glyph("noteheadBlack"))
        self.assertEqual(reg.resolve("noteheadBlack", self.registry, glyphs)[1].codepoint, 0xE0A4)

    def test_codepoint_problems(self):
        cases = {
            "U+E0A4": ["optional-codepoint-collision"],
            "U+0041": ["codepoint-outside-pua"],
            "U+e0a4": ["invalid-codepoint"],
            "U+E500": ["optional-outside-optional-range"],
        }
        for value, expected in cases.items():
            glyphs, diags = self.font({"x1": {"codepoint": value}})
            self.assertEqual(diags.codes(), expected, value)
            self.assertEqual(glyphs.glyph("x1") is not None, value == "U+E500", value)

    def test_duplicates_and_types(self):
        glyphs, diags = self.font({
            "a1": {"codepoint": "U+F400"}, "a2": {"codepoint": "U+F400"},
            "a3": {"codepoint": "U+F402", "classes": "noteheads", "description": 5, "foo": 1},
            "a4": {"codepoint": "U+F403", "classes": ["fontOnlyClass"]},
            "bad name": {"codepoint": "U+F404"}, "a5": [],
        })
        self.assertEqual(sorted(diags.codes()), ["duplicate-codepoint", "invalid-name", "unknown-class",
                                                 "unknown-field", "wrong-type", "wrong-type", "wrong-type"])
        self.assertEqual(sorted(glyphs.optional), ["a1", "a3", "a4"])
        self.assertEqual(glyphs.glyph("a4").classes, ("fontOnlyClass",))

    def test_glyphs_without_a_name(self):
        """Finale fonts use the codepoint as key: valid, but nothing can refer to it."""
        entries = {"U+F43F": {"classes": [], "codepoint": "U+F43F"}, "a1": {"codepoint": "U+F400"}}
        glyphs, diags = self.font(entries)
        self.assertEqual([(d.severity, d.code, d.pointer) for d in diags],
                         [("warning", "unnamed-optional-glyph", "/optionalGlyphs/U+F43F")])
        self.assertEqual(list(glyphs.optional), ["a1"])
        self.assertIsNone(glyphs.by_codepoint(0xF43F))

    def test_malformed_glyphs_without_a_name_stay_errors(self):
        for key, entry, code in (("U+F43F", {"codepoint": "U+F440"}, "inconsistent-codepoint"),
                                 ("U+F43F", {}, "invalid-codepoint"), ("U+F43F", None, "wrong-type"),
                                 ("U+f43f", {"codepoint": "U+F43F"}, "invalid-codepoint"),
                                 ("U+XYZ", {"codepoint": "U+F43F"}, "invalid-codepoint"),
                                 ("U+E0A4", {"codepoint": "U+E0A4"}, "optional-codepoint-collision"),
                                 ("U+0041", {"codepoint": "U+0041"}, "codepoint-outside-pua")):
            glyphs, diags = self.font({key: entry})
            self.assertEqual([(d.severity, d.code) for d in diags], [("error", code)], (key, entry))
            self.assertEqual(glyphs.optional, {})

    def test_a_codepoint_given_with_and_without_a_name(self):
        pair = [("U+F43F", {"codepoint": "U+F43F"}), ("a1", {"codepoint": "U+F43F"})]
        for entries in (pair, pair[::-1]):
            glyphs, diags = self.font(dict(entries))
            self.assertEqual([(d.code, d.pointer) for d in diags.errors],
                             [("duplicate-codepoint", "/optionalGlyphs/U+F43F")])
            self.assertEqual(list(glyphs.optional), ["a1"])

    def test_production_names_are_left_out(self):
        glyphs, diags = self.font({"0.0": {"codepoint": "U+F4E1", "description": 0.0},
                                   "gClef.alt": {"codepoint": "U+F404"}})
        self.assertEqual([(d.severity, d.code) for d in diags], [("warning", "noncanonical-name")] * 2)
        self.assertEqual(glyphs.optional, {})

    def test_font_identity(self):
        glyphs, diags = reg.font_glyphs({"fontVersion": 1.5}, self.registry)
        self.assertEqual(sorted(diags.codes()), ["font-version-number", "missing-font-name"])
        self.assertEqual(glyphs.font_version, "1.5")
        glyphs, diags = reg.font_glyphs({"fontName": "X", "fontVersion": True, "optionalGlyphs": []},
                                        self.registry)
        self.assertEqual(sorted(diags.codes()), ["wrong-type", "wrong-type"])
        self.assertIsNone(glyphs.font_version)

    def test_undeclared_names_in_metadata(self):
        _, diags = self.font({"a1": {"codepoint": "U+F400"}},
                             glyphBBoxes={"noteheadBlack": {}, "a1": {}, "mystery": {}})
        self.assertEqual([(d.code, d.pointer) for d in diags], [("undeclared-glyph", "/glyphBBoxes/mystery")])


class RealDataTest(unittest.TestCase):
    """SMuFL 1.4 as pinned, plus the Bravura and Leland fixtures."""

    @classmethod
    def setUpClass(cls):
        cls.registry, cls.diags, _ = build.load_registry()

    def test_counts_and_diagnostics(self):
        self.assertEqual((len(self.registry), len(self.registry.classes), len(self.registry.ranges)),
                         (2932, 85, 131))
        self.assertEqual(self.diags.errors, [])
        self.assertEqual([(d.code, d.pointer) for d in self.diags],
                         [("duplicate-alternate-codepoint", "/mensuralWhiteSemibrevis/alternateCodepoint")])
        self.assertEqual({g.name for g in self.registry.by_alternate(0x1D1B9)},
                         {"mensuralBlackSemibrevisVoid", "mensuralWhiteSemibrevis"})

    def test_every_glyph_has_exactly_one_range(self):
        self.assertTrue(all(g.range for g in self.registry.glyphs.values()))
        self.assertEqual(sum(len(r.glyphs) for r in self.registry.ranges.values()), 2932)

    def test_multiple_classes(self):
        natural = self.registry.glyph("accidentalNatural")
        self.assertEqual(natural.classes, ("accidentals", "accidentalsSagittalMixed", "accidentalsSagittalPure",
                                           "accidentalsStandard", "combiningStaffPositions"))
        multi = [g for g in self.registry.glyphs.values() if len(g.classes) > 1]
        self.assertEqual(len(multi), 1111)
        for g in multi:
            for c in g.classes:
                self.assertIn(g.name, self.registry.members(c))

    def test_names_from_the_real_data(self):
        g = self.registry.glyph("4stringTabClef")
        self.assertEqual((g.codepoint, g.range), (0xE06E, "clefs"))
        self.assertIn("kodályHandSigns", self.registry.ranges)
        self.assertIn("tf_ornaments", self.registry.classes)
        self.assertEqual(self.registry.glyph("gClef").alternate_codepoint, 0x1D11E)

    def font(self, font_id):
        return build.load_font(build.FONT_MANIFEST, font_id, self.registry)

    def test_bravura_optional_glyphs(self):
        glyphs, diags = self.font("bravura")
        self.assertEqual((glyphs.font_name, glyphs.font_version), ("Bravura", "1.482"))
        self.assertEqual(diags.errors, [])
        self.assertEqual(len(glyphs.optional), 527)   # 528 declared, 1 is standard in 1.4
        shadow = [d.pointer for d in diags if d.code == "optional-shadows-standard"]
        self.assertEqual(shadow, ["/optionalGlyphs/caesuraSingleStroke"])
        self.assertIsNone(glyphs.glyph("caesuraSingleStroke"))
        self.assertEqual(reg.resolve("caesuraSingleStroke", self.registry, glyphs)[0], "standard")
        for g in glyphs.optional.values():
            self.assertNotIn(g.name, self.registry)
            self.assertTrue(0xF400 <= g.codepoint <= 0xF8FF)
            self.assertIsNone(self.registry.by_codepoint(g.codepoint))
        self.assertEqual(glyphs.glyph("4stringTabClefSerif").classes, ("clefs",))
        undeclared = {d.pointer.split("/")[2] for d in diags if d.code == "undeclared-glyph"}
        self.assertEqual(len(undeclared), 8)
        self.assertTrue(all(n.startswith("tuplet") for n in undeclared))

    def test_leland_optional_glyphs(self):
        glyphs, diags = self.font("leland")
        self.assertEqual((glyphs.font_name, glyphs.font_version), ("Leland", "0.80"))
        self.assertEqual(diags.errors, [])
        self.assertEqual(list(glyphs.optional), ["sustainedBuzzRoll"])
        g = glyphs.glyph("sustainedBuzzRoll")
        self.assertEqual((g.codepoint, g.description, g.classes), (0xF630, None, ("stemDecorations",)))
        self.assertEqual(set(diags.codes()), {"undeclared-glyph"})


if __name__ == "__main__":
    unittest.main()
