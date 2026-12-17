"""Typed font-metadata parser (task 02.02): valid, incomplete, malformed,
oversized and non-finite input; structured errors; no crash."""

import copy
import json
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import build, metadata as md, registry as reg, safejson  # noqa: E402

REGISTRY, _, _ = build.load_registry()
FONTS = ROOT / "data" / "fonts"

VALID = {
    "fontName": "Test",
    "fontVersion": "1.0",
    "designSize": 200,
    "sizeRange": [120, 360],
    "engravingDefaults": {"textFontFamily": ["Serif X", "serif"], "staffLineThickness": 0.13,
                          "stemThickness": 0, "fancyNewThickness": 0.2},
    "glyphBBoxes": {"noteheadBlack": {"bBoxSW": [0, -0.5], "bBoxNE": [1.18, 0.5]},
                    "U+E0A2": {"bBoxSW": [0.0, -0.5], "bBoxNE": [1.7, 0.5]},
                    "noteheadBlackLarge": {"bBoxSW": [0, -0.7], "bBoxNE": [1.6, 0.7]}},
    "glyphsWithAnchors": {"noteheadBlack": {"stemUpSE": [1.18, 0.168], "stemDownNW": [0.0, -0.168],
                                            "myAnchor": [0.5, 0.5]}},
    "glyphAdvanceWidths": {"noteheadBlack": 1.18, "accidentalSharp": 0.0},
    "optionalGlyphs": {"noteheadBlackLarge": {"codepoint": "U+F400", "classes": ["noteheads"]}},
    "glyphsWithAlternates": {"gClef": {"alternates": [{"name": "gClefSmall", "codepoint": "U+F472"}]},
                             "noteheadBlack": {"alternates": [{"name": "noteheadBlackLarge",
                                                               "codepoint": "U+F400"}]}},
    "ligatures": {"accidentalSharpParens": {"codepoint": "U+F5D0", "description": "(#)",
                                            "componentGlyphs": ["accidentalParensLeft", "accidentalSharp",
                                                                "accidentalParensRight"]}},
    "sets": {"ss01": {"type": "noteheadsLarge", "description": "Large noteheads",
                      "glyphs": [{"name": "noteheadBlackLarge", "codepoint": "U+F400",
                                  "alternateFor": "noteheadBlack"}]}},
    "futureSection": {"anything": [1, 2]},
}


def parse(doc, limits=safejson.DEFAULT_LIMITS):
    data = doc if isinstance(doc, bytes) else json.dumps(doc).encode()
    return md.parse(data, "t.json", REGISTRY, limits)


def with_(**changes):
    doc = copy.deepcopy(VALID)
    for path, value in changes.items():
        keys = path.split("__")
        target = doc
        for key in keys[:-1]:
            target = target[int(key) if isinstance(target, list) else key]
        last = int(keys[-1]) if isinstance(target, list) else keys[-1]
        if value is DELETE:
            del target[last]
        else:
            target[last] = value
    return doc


DELETE = object()


class ValidTest(unittest.TestCase):
    def test_full_document(self):
        result = parse(VALID)
        self.assertTrue(result.ok, [str(d) for d in result.diagnostics])
        m = result.metadata
        self.assertEqual((m.font_name, m.font_version, m.font_version_was_number), ("Test", "1.0", False))
        self.assertEqual((m.design_size, m.size_range), (200, (120, 360)))
        self.assertEqual(m.text_font_family, ("Serif X", "serif"))
        self.assertEqual(m.engraving_defaults, {"staffLineThickness": 0.13, "stemThickness": 0.0})
        self.assertEqual(m.engraving_extensions, {"fancyNewThickness": 0.2})
        self.assertEqual(m.bboxes["noteheadWhole"], md.BBox((0.0, -0.5), (1.7, 0.5)))  # key given as U+E0A2
        self.assertEqual(m.anchors["noteheadBlack"], {"stemUpSE": (1.18, 0.168), "stemDownNW": (0.0, -0.168)})
        self.assertEqual(m.anchor_extensions["noteheadBlack"], {"myAnchor": (0.5, 0.5)})
        self.assertEqual(m.alternates["gClef"], (md.Alternate("gClefSmall", 0xF472),))
        self.assertEqual(m.ligatures["accidentalSharpParens"].components,
                         ("accidentalParensLeft", "accidentalSharp", "accidentalParensRight"))
        self.assertEqual(m.sets["ss01"].glyphs[0].alternate_for, "noteheadBlack")
        self.assertEqual(m.extensions, {"futureSection": {"anything": [1, 2]}})
        self.assertEqual(m.glyph_kind("noteheadBlackLarge", REGISTRY), "optional")
        self.assertEqual(m.glyph_kind("gClefSmall", REGISTRY), "implicit")
        self.assertEqual(m.glyph_kind("noteheadBlack", REGISTRY), "standard")
        codes = sorted(d.code for d in result.diagnostics)
        self.assertEqual(codes, ["implicit-optional-glyph", "implicit-optional-glyph", "unknown-anchor",
                                 "unknown-field", "unknown-field"])

    def test_absent_is_not_zero(self):
        m = parse({"fontName": "T", "fontVersion": 1}).metadata
        self.assertEqual((m.design_size, m.size_range, m.text_font_family), (None, None, None))
        self.assertNotIn("stemThickness", m.engraving_defaults)
        self.assertEqual(parse(VALID).metadata.engraving_defaults["stemThickness"], 0.0)
        self.assertEqual(parse(VALID).metadata.advance_widths["accidentalSharp"], 0.0)
        self.assertNotIn("gClef", parse(VALID).metadata.advance_widths)

    def test_font_version_number_and_string(self):
        self.assertEqual(parse({"fontName": "T", "fontVersion": 1.482}).metadata.font_version, "1.482")
        self.assertTrue(parse({"fontName": "T", "fontVersion": 1.482}).metadata.font_version_was_number)
        self.assertEqual(parse({"fontName": "T", "fontVersion": "0.80"}).metadata.font_version, "0.80")


class RealFixtureTest(unittest.TestCase):
    def result(self, name):
        return md.parse_file(FONTS / name / f"{name}_metadata.json", REGISTRY)

    def test_bravura(self):
        result = self.result("bravura")
        self.assertTrue(result.ok)
        self.assertEqual(result.diagnostics.errors, [])
        m = result.metadata
        self.assertEqual((len(m.bboxes), len(m.advance_widths), len(m.ligatures), len(m.sets)),
                         (3434, 3467, 201, 9))
        self.assertEqual(len(m.engraving_defaults), 29)
        self.assertEqual(m.anchor_extensions, {"organGermanMinimaRest": {"mark0": (1.4, 0.4),
                                                                         "mark1": (0.0, 0.0),
                                                                         "mark2": (0.0, 0.0)}})
        self.assertEqual(m.anchors["noteheadBlack"]["stemUpSE"], (1.18, 0.168))
        # Set types in Bravura are "ss01"... rather than SMuFL values: preserved, warned.
        self.assertEqual(m.sets["ss01"].type, "ss01")
        by_code = {}
        for d in result.diagnostics:
            by_code.setdefault(d.code, []).append(d.pointer)
        self.assertEqual(len(by_code["unknown-set-type"]), 9)
        self.assertEqual(by_code["standard-codepoint-mismatch"], ["/glyphsWithAlternates/caesura/alternates/0"])
        self.assertEqual(len(by_code["unknown-reference"]), 8)     # tuplet* names in ss06
        self.assertEqual(len(m.sets["ss06"].glyphs), 11)            # 19 declared, 8 left out

    def test_petaluma(self):
        result = self.result("petaluma")
        self.assertTrue(result.ok, [str(d) for d in result.diagnostics.errors])
        m = result.metadata
        self.assertEqual((m.font_name, m.font_version), ("Petaluma", "1.065"))
        dotted = sorted(d.pointer for d in result.diagnostics if d.code == "noncanonical-name")
        self.assertEqual(dotted, ["/glyphBBoxes/csymAugmentedSmall.augmentedsmall",
                                  "/glyphBBoxes/csymDiminishedSmall.dim7",
                                  "/glyphBBoxes/csymMajorSeventhSmall.maj7",
                                  "/glyphBBoxes/csymMinorSmall.minorsmall"])
        self.assertFalse(any("." in name for name in m.bboxes))

    def test_leland(self):
        result = self.result("leland")
        self.assertTrue(result.ok)
        m = result.metadata
        self.assertEqual((m.font_version, m.font_version_was_number), ("0.80", False))
        self.assertEqual(len(m.glyphs.implicit), 48)               # 43 alternates + 5 ligatures
        self.assertEqual(m.glyph_kind("flag8thUpStraight", REGISTRY), "implicit")
        self.assertIn("flag8thUpStraight", m.bboxes)
        self.assertEqual(m.ligatures["keyboardPedalPed"].codepoint, 0xE650)   # standard name, same codepoint
        self.assertEqual(m.advance_widths, {})                      # section absent in Leland


class StructuredErrorTest(unittest.TestCase):
    def assertProblem(self, doc, code, where, ok_metadata=True):
        result = parse(doc)
        self.assertFalse(result.ok)
        found = [(d.code, d.pointer) for d in result.diagnostics.errors]
        self.assertIn((code, where), found, [str(d) for d in result.diagnostics])
        self.assertEqual(result.metadata is not None, ok_metadata)
        return result

    # incomplete
    def test_missing_mandatory(self):
        self.assertProblem(with_(fontName=DELETE), "missing-field", "/fontName", False)
        self.assertProblem(with_(fontVersion=DELETE), "missing-field", "/fontVersion", False)
        self.assertProblem({}, "missing-field", "/fontName", False)

    def test_incomplete_entries(self):
        r = self.assertProblem(with_(glyphBBoxes__noteheadBlack__bBoxNE=DELETE),
                               "missing-field", "/glyphBBoxes/noteheadBlack")
        self.assertNotIn("noteheadBlack", r.metadata.bboxes)
        self.assertIn("noteheadWhole", r.metadata.bboxes)          # other entries still parsed
        self.assertProblem(with_(ligatures__accidentalSharpParens__componentGlyphs=DELETE),
                           "wrong-type", "/ligatures/accidentalSharpParens/componentGlyphs")
        self.assertProblem(with_(sets__ss01__glyphs__0__codepoint=DELETE),
                           "invalid-codepoint", "/sets/ss01/glyphs/0")

    def test_values_declared_absent(self):
        """Sebastian and Golden Age: no data, hence nothing wrong to use; never zero."""
        r = parse(with_(glyphBBoxes__noteheadBlack=None, sizeRange=[]))
        self.assertTrue(r.ok, [str(d) for d in r.diagnostics.errors])
        self.assertEqual([(d.severity, d.pointer) for d in r.diagnostics if d.code == "empty-value"],
                         [("warning", "/sizeRange"), ("warning", "/glyphBBoxes/noteheadBlack")])
        self.assertIsNone(r.metadata.size_range)
        self.assertNotIn("noteheadBlack", r.metadata.bboxes)
        self.assertEqual(r.metadata.advance_widths["noteheadBlack"], 1.18)

    def test_values_given_in_part_stay_errors(self):
        for value in ([100], [100, None], None, {}, "", 0, [[]]):
            self.assertProblem(with_(sizeRange=value), "wrong-type", "/sizeRange")
        for value in ({}, [], 0, False, "", {"bBoxSW": [0, 0]}):
            self.assertProblem(with_(glyphBBoxes__noteheadBlack=value), "missing-field", "/glyphBBoxes/noteheadBlack")
        for corner in ("bBoxSW", "bBoxNE"):
            self.assertProblem(with_(**{f"glyphBBoxes__noteheadBlack__{corner}": None}), "wrong-type",
                               f"/glyphBBoxes/noteheadBlack/{corner}")

    def test_glyphs_without_a_name(self):
        """Their boxes and anchors have no name to belong to, unless another section gives it."""
        box = {"bBoxSW": [0, 0], "bBoxNE": [1, 1]}
        doc = with_(**{"optionalGlyphs__U+F472": {"codepoint": "U+F472"}, "glyphBBoxes__U+F472": box,
                       "optionalGlyphs__U+F43F": {"codepoint": "U+F43F"}, "glyphBBoxes__U+F43F": box,
                       "glyphsWithAnchors__U+F43F": {"stemUpSE": [1, 1]}})
        r = parse(doc)
        self.assertTrue(r.ok, [str(d) for d in r.diagnostics.errors])
        self.assertEqual([d.pointer for d in r.diagnostics if d.code == "unknown-codepoint-key"],
                         ["/glyphBBoxes/U+F43F", "/glyphsWithAnchors/U+F43F"])
        self.assertEqual(r.metadata.source_keys["glyphBBoxes"],
                         {REGISTRY.by_codepoint(0xE0A2).name: "U+E0A2",
                          "gClefSmall": "U+F472"})     # named by glyphsWithAlternates
        self.assertFalse(any("F43F" in name for name in (*r.metadata.bboxes, *r.metadata.anchors)))

    # malformed / wrong types
    def test_wrong_types(self):
        cases = [
            ({"fontName": 3}, "missing-font-name", "/fontName"),
            ({"fontVersion": [1]}, "wrong-type", "/fontVersion"),
            ({"designSize": 12.5}, "wrong-type", "/designSize"),
            ({"sizeRange": [300, 100]}, "range-unordered", "/sizeRange"),
            ({"engravingDefaults": []}, "wrong-type", "/engravingDefaults"),
            ({"engravingDefaults": {"stemThickness": "0.1"}}, "wrong-type", "/engravingDefaults/stemThickness"),
            ({"engravingDefaults": {"stemThickness": True}}, "wrong-type", "/engravingDefaults/stemThickness"),
            ({"engravingDefaults": {"textFontFamily": "serif"}}, "wrong-type",
             "/engravingDefaults/textFontFamily"),
            ({"glyphBBoxes": {"noteheadBlack": {"bBoxSW": [0], "bBoxNE": [1, 1]}}}, "wrong-type",
             "/glyphBBoxes/noteheadBlack/bBoxSW"),
            ({"glyphBBoxes": {"noteheadBlack": {"bBoxSW": [0, None], "bBoxNE": [1, 1]}}}, "wrong-type",
             "/glyphBBoxes/noteheadBlack/bBoxSW/1"),
            ({"glyphsWithAnchors": {"noteheadBlack": {"stemUpSE": {"x": 1}}}}, "wrong-type",
             "/glyphsWithAnchors/noteheadBlack/stemUpSE"),
            ({"glyphsWithAnchors": {"noteheadBlack": {}}}, "wrong-type", "/glyphsWithAnchors/noteheadBlack"),
            ({"glyphAdvanceWidths": {"noteheadBlack": [1]}}, "wrong-type", "/glyphAdvanceWidths/noteheadBlack"),
            ({"glyphsWithAlternates": {"gClef": {"alternates": {}}}}, "wrong-type", "/glyphsWithAlternates/gClef"),
            ({"glyphsWithAlternates": {"gClef": {"alternates": [{"name": ["x"], "codepoint": "U+F472"}]}}},
             "invalid-name", "/glyphsWithAlternates/gClef/alternates/0"),
            ({"ligatures": {"x1": "U+F5D0"}}, "wrong-type", "/ligatures/x1"),
            ({"sets": {"ss01": {"glyphs": "all"}}}, "wrong-type", "/sets/ss01"),
            ({"sets": {"bad name": {"glyphs": []}}}, "invalid-name", "/sets/bad name"),
            ({"glyphBBoxes": {"bad name": {"bBoxSW": [0, 0], "bBoxNE": [1, 1]}}}, "invalid-name",
             "/glyphBBoxes/bad name"),
            ({"glyphBBoxes": {"x\u0000": {"bBoxSW": [0, 0], "bBoxNE": [1, 1]}}}, "invalid-name",
             "/glyphBBoxes/x\u0000"),
            ({"glyphBBoxes": {"U+e0a4": {"bBoxSW": [0, 0], "bBoxNE": [1, 1]}}}, "invalid-codepoint",
             "/glyphBBoxes/U+e0a4"),
        ]
        for change, code, where in cases:
            doc = copy.deepcopy(VALID)
            doc.update(change)
            with self.subTest(change=change):
                self.assertProblem(doc, code, where, ok_metadata=code not in ("missing-font-name",)
                                   and where != "/fontVersion")

    def test_root_and_json_errors(self):
        for data, code in ((b"[]", "wrong-type"), (b'{"fontName": "x",}', "invalid-json"), (b"", "invalid-json"),
                           (b"\xff\xfe", "invalid-encoding"), (b'"text"', "wrong-type")):
            result = parse(data)
            self.assertIsNone(result.metadata)
            self.assertEqual([d.code for d in result.diagnostics.errors], [code], data)

    # geometry and references
    def test_bbox_unordered_and_out_of_range(self):
        self.assertProblem(with_(glyphBBoxes__noteheadBlack={"bBoxSW": [1.2, -0.5], "bBoxNE": [0, 0.5]}),
                           "bbox-unordered", "/glyphBBoxes/noteheadBlack")
        self.assertProblem(with_(glyphBBoxes__noteheadBlack={"bBoxSW": [0, -0.5], "bBoxNE": [0.1, -0.6]}),
                           "bbox-unordered", "/glyphBBoxes/noteheadBlack")
        self.assertProblem(with_(glyphBBoxes__noteheadBlack={"bBoxSW": [0, -256.5], "bBoxNE": [1, 1]}),
                           "value-out-of-range", "/glyphBBoxes/noteheadBlack/bBoxSW/1")
        # large braces of real fonts (Ekmelos: 80.032 sp) are in range
        self.assertTrue(parse(with_(glyphBBoxes__noteheadBlack={"bBoxSW": [0, 0], "bBoxNE": [1, 80.032]})).ok)
        self.assertProblem(with_(engravingDefaults__stemThickness=-0.1),
                           "value-out-of-range", "/engravingDefaults/stemThickness")
        # degenerate (zero-size) bbox is ordered, hence accepted
        self.assertTrue(parse(with_(glyphBBoxes__noteheadBlack={"bBoxSW": [0, 0], "bBoxNE": [0, 0]})).ok)

    def test_partial_anchor_sets_are_rejected_whole(self):
        r = self.assertProblem(with_(glyphsWithAnchors__noteheadBlack__stemDownNW=[0, "x"]),
                               "wrong-type", "/glyphsWithAnchors/noteheadBlack/stemDownNW/1")
        self.assertNotIn("noteheadBlack", r.metadata.anchors)

    def test_references(self):
        r = parse(with_(ligatures__accidentalSharpParens__componentGlyphs=["accidentalSharp", "noSuchGlyph"]))
        self.assertTrue(r.ok)  # unknown names: version skew, entry left out with a warning
        self.assertEqual([(d.code, d.pointer) for d in r.diagnostics if d.code == "unknown-reference"],
                         [("unknown-reference", "/ligatures/accidentalSharpParens/componentGlyphs/1")])
        self.assertNotIn("accidentalSharpParens", r.metadata.ligatures)
        r = parse(with_(sets__ss01__glyphs__0__alternateFor="noSuchGlyph"))
        self.assertEqual(r.metadata.sets["ss01"].glyphs, ())
        # codepoint disagreeing with the font's own optionalGlyphs: an error
        self.assertProblem(with_(sets__ss01__glyphs__0__codepoint="U+F401"),
                           "inconsistent-codepoint", "/sets/ss01/glyphs/0")
        # codepoint disagreeing with the standard registry: warning, entry left out
        r = parse(with_(glyphsWithAlternates__gClef__alternates=[{"name": "fClef", "codepoint": "U+F472"}]))
        self.assertIn("standard-codepoint-mismatch", r.diagnostics.codes())
        self.assertNotIn("gClef", r.metadata.alternates)
        # implicit glyph at a standard codepoint
        self.assertProblem(with_(glyphsWithAlternates__gClef__alternates=[{"name": "gClefX", "codepoint": "U+E050"}]),
                           "optional-codepoint-collision", "/glyphsWithAlternates/gClef/alternates/0")

    # duplicates
    def test_duplicates(self):
        text = json.dumps(VALID).replace('"fontVersion": "1.0"', '"fontVersion": "1.0", "fontVersion": "2.0"')
        r = parse(text.encode())
        self.assertIn(("duplicate-key", "/fontVersion"), [(d.code, d.pointer) for d in r.diagnostics.errors])
        doc = copy.deepcopy(VALID)
        doc["glyphBBoxes"]["U+E0A4"] = {"bBoxSW": [0, 0], "bBoxNE": [1, 1]}   # same glyph as noteheadBlack
        self.assertProblem(doc, "duplicate-glyph", "/glyphBBoxes/U+E0A4")
        self.assertProblem(with_(glyphsWithAlternates__gClef__alternates=[
            {"name": "gClefSmall", "codepoint": "U+F472"}, {"name": "gClefSmall", "codepoint": "U+F472"}]),
            "duplicate-glyph", "/glyphsWithAlternates/gClef/alternates/1")
        self.assertProblem(with_(sets__ss01__glyphs=[VALID["sets"]["ss01"]["glyphs"][0]] * 2),
                           "duplicate-glyph", "/sets/ss01/glyphs/1")
        # a new font glyph at a codepoint the font already uses
        self.assertProblem(with_(ligatures__accidentalSharpParens__codepoint="U+F400"),
                           "duplicate-codepoint", "/ligatures/accidentalSharpParens")

    def test_unsupported_version(self):
        other = reg.Registry("9.9")
        result = md.parse(json.dumps(VALID).encode(), "t.json", other)
        self.assertIsNone(result.metadata)
        self.assertEqual(result.diagnostics.codes(), ["unsupported-smufl-version"])


class LimitsTest(unittest.TestCase):
    def test_non_finite_numbers(self):
        for literal in ("NaN", "Infinity", "-Infinity", "1e999", "-1e400"):
            text = json.dumps(VALID).replace('"stemThickness": 0', f'"stemThickness": {literal}')
            result = parse(text.encode())
            self.assertIsNone(result.metadata, literal)
            self.assertEqual(result.diagnostics.codes(), ["non-finite-number"], literal)

    def test_non_finite_via_parse_document(self):
        # Callers that bypass safejson still cannot inject NaN/inf.
        doc = with_(glyphBBoxes__noteheadBlack={"bBoxSW": [float("nan"), 0], "bBoxNE": [1, 1]},
                    glyphAdvanceWidths__noteheadBlack=float("inf"))
        result = md.parse_document(doc, "t.json", REGISTRY)
        self.assertEqual(sorted(d.code for d in result.diagnostics.errors), ["non-finite-number"] * 2)

    def test_oversized_inputs(self):
        small = safejson.Limits(max_bytes=1000)
        result = parse(VALID, small)
        self.assertEqual(result.diagnostics.codes(), ["file-too-large"])
        deep = {"fontName": "T", "fontVersion": "1", "x": [[[[[[[[[1]]]]]]]]]}
        self.assertEqual(parse(deep).diagnostics.codes(), ["too-deep"])
        long_name = {"fontName": "T" * 5000, "fontVersion": "1"}
        self.assertEqual(parse(long_name).diagnostics.codes(), ["string-too-long"])
        r = parse({"fontName": "T" * 300, "fontVersion": "1"})
        self.assertEqual(r.diagnostics.codes(), ["string-too-long"])
        many = {"fontName": "T", "fontVersion": "1",
                "glyphsWithAnchors": {"noteheadBlack": {f"a{i}": [0, 0] for i in range(65)}}}
        self.assertIn("wrong-type", parse(many).diagnostics.codes())
        lig = {"fontName": "T", "fontVersion": "1",
               "ligatures": {"x1": {"codepoint": "U+F500", "componentGlyphs": ["noteheadBlack"] * 33}}}
        self.assertIn("wrong-type", parse(lig).diagnostics.codes())

    def test_section_entry_limit(self):
        old = md.MAX_ENTRIES
        md.MAX_ENTRIES = 2
        try:
            result = parse(VALID)
        finally:
            md.MAX_ENTRIES = old
        self.assertIn(("too-many-entries", "/glyphBBoxes"), [(d.code, d.pointer) for d in result.diagnostics])
        self.assertEqual(result.metadata.bboxes, {})


class NoCrashTest(unittest.TestCase):
    """Deterministic fuzzing: whatever the bytes, parse returns a Result."""

    def check(self, data):
        result = md.parse(data, "fuzz.json", REGISTRY)
        self.assertIsInstance(result, md.Result)
        for d in result.diagnostics:
            self.assertIn(d.severity, ("error", "warning"))
            self.assertTrue(d.code)
        if result.metadata is None:
            self.assertTrue(result.diagnostics.errors)

    def test_byte_mutations_of_a_real_file(self):
        base = (FONTS / "leland" / "leland_metadata.json").read_bytes()
        rng = random.Random(20261214)
        alphabet = b'{}[]",:0123456789.-eE+ UNaInfity\\\x00\xff'
        for _ in range(150):
            data = bytearray(base)
            for _ in range(rng.randint(1, 8)):
                pos = rng.randrange(len(data))
                op = rng.random()
                if op < 0.4:
                    data[pos] = rng.choice(alphabet)
                elif op < 0.7:
                    del data[pos:pos + rng.randint(1, 50)]
                else:
                    data[pos:pos] = bytes(rng.choice(alphabet) for _ in range(rng.randint(1, 10)))
            self.check(bytes(data))

    def test_structural_mutations(self):
        rng = random.Random(7)
        values = [None, True, 0, -1, 1e308, "", "U+F400", "x" * 70, [], [1], [1, 2], [[0, 0]], {},
                  {"bBoxSW": [0, 0]}, {"alternates": [{}]}, {"glyphs": [{"name": 1}]}]
        sections = list(VALID)
        for _ in range(400):
            doc = copy.deepcopy(VALID)
            for _ in range(rng.randint(1, 4)):
                section = rng.choice(sections)
                target = doc.get(section)
                if isinstance(target, dict) and target and rng.random() < 0.6:
                    key = rng.choice(list(target))
                    target[key] = rng.choice(values)
                else:
                    doc[section] = rng.choice(values)
            self.check(json.dumps(doc).encode())


if __name__ == "__main__":
    unittest.main()
