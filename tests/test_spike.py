"""Checks for the task 01.03 spike: data generator and recorded evidence."""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPIKE = ROOT / "experiments" / "01.03"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gen = load("gen_profile", SPIKE / "gen_profile.py")

GLYPHNAMES = {
    "noteheadBlack": {"codepoint": "U+E0A4"},
    "noteheadWhole": {"codepoint": "U+E0A2"},
}
MAPPING = {
    "schemaVersion": 1,
    "entries": [
        {"lilypondName": "noteheads.s2", "strategy": "direct", "smuflNames": ["noteheadBlack"]},
        {"lilypondName": "noteheads.s0", "strategy": "direct", "smuflNames": ["noteheadWhole"]},
    ],
}
METADATA = {
    "fontName": "Test", "fontVersion": "0.80",
    "engravingDefaults": {"staffLineThickness": 0.13, "textFontFamily": ["x"]},
    "glyphBBoxes": {"noteheadBlack": {"bBoxSW": [0, -0.5], "bBoxNE": [1.18, 0.5]}},
    "glyphsWithAnchors": {"noteheadBlack": {"stemUpSE": [1.18, 0.168]}},
}


class Generator(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def write(self, name, data):
        path = self.dir / name
        path.write_text(data if isinstance(data, str) else json.dumps(data))
        return str(path)

    def profile(self, metadata, *options):
        out = self.dir / "out.scm"
        result = subprocess.run(
            [sys.executable, "-I", str(SPIKE / "gen_profile.py"), "profile",
             self.write("meta.json", metadata), self.write("glyphnames.json", GLYPHNAMES),
             self.write("mapping.json", MAPPING), str(out), *options],
            capture_output=True, text=True)
        return result, (out.read_text(encoding="utf-8") if out.exists() else None)

    def test_profile_is_plain_data_and_deterministic(self):
        first, text = self.profile(METADATA)
        self.assertEqual(first.returncode, 0, first.stderr)
        _, again = self.profile(METADATA)
        self.assertEqual(text, again)
        self.assertIn("(noteheadBlack 57508 (bbox 0 -0.5 1.18 0.5) (stemUpSE 1.18 0.168))", text)
        self.assertIn("(missing noteheadWhole)", text)
        self.assertIn('(font-version "0.80")', text)
        self.assertNotIn("textFontFamily", text)
        self.assertNotIn("#", text)

    def test_drop_simulates_a_missing_glyph(self):
        _, text = self.profile(METADATA, "--drop", "noteheadBlack")
        self.assertIn("(missing noteheadBlack noteheadWhole)", text)

    def test_untrusted_input_is_rejected(self):
        cases = {
            "nan": dict(METADATA, glyphBBoxes={"noteheadBlack": {"bBoxSW": [0, "NaN"], "bBoxNE": [1, 1]}}),
            "huge": dict(METADATA, glyphBBoxes={"noteheadBlack": {"bBoxSW": [0, -1e9], "bBoxNE": [1, 1]}}),
            "inverted": dict(METADATA, glyphBBoxes={"noteheadBlack": {"bBoxSW": [2, 0], "bBoxNE": [1, 1]}}),
            "quote": dict(METADATA, fontName='a"b'),
            "bool": dict(METADATA, glyphBBoxes={"noteheadBlack": {"bBoxSW": [True, 0], "bBoxNE": [1, 1]}}),
        }
        for name, metadata in cases.items():
            with self.subTest(name):
                result, _ = self.profile(metadata)
                self.assertNotEqual(result.returncode, 0)

    def test_json_limits(self):
        deep = self.write("deep.json", "[" * 50 + "]" * 50)
        with self.assertRaises(gen.InputError):
            gen.load_json(deep)
        nan = self.write("nan.json", '{"a": NaN}')
        with self.assertRaises(gen.InputError):
            gen.load_json(nan)
        old = gen.MAX_BYTES
        gen.MAX_BYTES = 10
        try:
            with self.assertRaises(gen.InputError):
                gen.load_json(self.write("big.json", '{"a": "0123456789"}'))
        finally:
            gen.MAX_BYTES = old

    def test_code_points_outside_music_ranges_are_rejected(self):
        for text in ("U+0041", "U+E0A4X", "E0A4", None):
            with self.subTest(text), self.assertRaises(gen.InputError):
                gen.codepoint(text, "test")
        self.assertEqual(gen.codepoint("U+1D158", "t"), 0x1D158)


class Pins(unittest.TestCase):
    def test_smufl_baseline_is_pinned(self):
        pins = json.loads((ROOT / "data/smufl/pins.json").read_text(encoding="utf-8"))
        self.assertEqual(pins["smuflVersion"], "1.4")
        self.assertRegex(pins["commit"], r"^[0-9a-f]{40}$")
        for item in pins["files"].values():
            self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")


class Evidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = json.loads((SPIKE / "results.json").read_text(encoding="utf-8"))
        cls.cases = {(c["case"], c["version"]): c for c in cls.results["cases"]}

    def kinds(self, case):
        return {s["kind"] for s in case["spike"]}

    def test_every_case_ran_on_both_versions_and_compiled(self):
        run = load("spike_run", SPIKE / "run.py")
        self.assertEqual(set(self.cases), {(c, v) for c in run.CASES for v in run.VERSIONS})
        for key, case in self.cases.items():
            with self.subTest(key):
                self.assertEqual(case["exitCode"], 0)
                self.assertFalse(case["pwned"])

    def test_generation_is_deterministic(self):
        self.assertTrue(self.results["deterministic"])

    def test_fonts_are_embedded_and_extents_match_metadata(self):
        for font, family in (("bravura", "Bravura"), ("leland", "Leland"), ("petaluma", "Petaluma")):
            for version in ("2.26.0", "2.27.6"):
                case = self.cases[(font, version)]
                with self.subTest(font=font, version=version):
                    self.assertIn(family, case["embeddedFonts"])
                    self.assertEqual(case["warnings"], 0)
                    glyphs = [s for s in case["spike"] if s["kind"] == "glyph"]
                    self.assertEqual(len(glyphs), 14)
                    for s in glyphs:
                        pango = [float(v) for v in s["pango-y"].split(",")]
                        meta = [float(v) for v in s["meta-y"].split(",")]
                        # em = 4 staff spaces: vertical ink extents agree with the metadata
                        self.assertLessEqual(max(abs(a - b) for a, b in zip(pango, meta)), 0.03)

    def test_fallback_and_hostile_profiles(self):
        for version in ("2.26.0", "2.27.6"):
            fallback = self.cases[("fallback", version)]
            names = {s["args"][1] for s in fallback["spike"] if s["kind"] == "fallback"}
            self.assertEqual(names, {"noteheads.s0", "rests.1"})
            for hostile in ("hostile-readeval", "hostile-types", "hostile-oversize"):
                case = self.cases[(hostile, version)]
                self.assertIn("rejected", self.kinds(case))
                self.assertNotIn("glyph", self.kinds(case))
                self.assertNotIn("Bravura", case["embeddedFonts"])

    def test_cairo_svg_is_self_contained(self):
        for version in ("2.26.0", "2.27.6"):
            svg = self.cases[("bravura", version)]["svg"]
            self.assertGreater(svg["svg"]["textElements"], 0)
            self.assertIn("Bravura", svg["svg"]["fontFamilies"])
            self.assertEqual(svg["svg-cairo"]["exitCode"], 0)
            self.assertEqual(svg["svg-cairo"]["textElements"], 0)


if __name__ == "__main__":
    unittest.main()
