"""Versioned IR (task 02.03): semantic round trip, stable order, golden fixtures,
absence vs zero, provenance per field, versioning and migrations, hostile input."""

import copy
import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))
sys.path.insert(0, str(ROOT / "tools"))

from smufl_core import build, ir, safejson  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402
import ir_golden  # noqa: E402

CATALOG = build.load_catalog()
CATALOG_BYTES = ir.serialize(CATALOG)
FONT_IDS = ("bravura", "leland", "petaluma")
FONTS = {f: build.font_ir(build.FONT_MANIFEST, f, CATALOG) for f in FONT_IDS}
SYNTHETIC_FILE = ROOT / "tests" / "golden" / "ir" / "synthetic_metadata.json"
SYNTHETIC = build.font_ir_from_file(SYNTHETIC_FILE, CATALOG)
SYNTHETIC_BYTES = ir.serialize(SYNTHETIC)


def read(doc, catalog=CATALOG):
    data = doc if isinstance(doc, bytes) else json.dumps(doc).encode()
    return ir.read(data, "t.ir.json", catalog)


def codes(result, severity="error"):
    return sorted({d.code for d in result.diagnostics if d.severity == severity})


def follow(document, json_pointer):
    """Resolve an RFC 6901 pointer."""
    value = document
    for part in json_pointer.split("/")[1:]:
        part = part.replace("~1", "/").replace("~0", "~")
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


class RoundTripTest(unittest.TestCase):
    def test_catalog(self):
        result = ir.read(CATALOG_BYTES, "catalog.ir.json")
        self.assertTrue(result.ok, result.diagnostics.errors)
        self.assertEqual(result.ir, CATALOG)                       # same typed model
        self.assertEqual(ir.serialize(result.ir), CATALOG_BYTES)   # same bytes
        self.assertEqual(len(result.ir.registry.glyphs), 2932)

    def test_fonts(self):
        for font_id, font in {**FONTS, "synthetic": SYNTHETIC}.items():
            with self.subTest(font=font_id):
                data = ir.serialize(font)
                result = ir.read(data, font_id, CATALOG)
                self.assertTrue(result.ok, result.diagnostics.errors)
                self.assertEqual(result.ir, font)
                self.assertEqual(ir.serialize(result.ir), data)

    def test_model_matches_the_parser(self):
        # The IR keeps everything the 02.02 parser kept, nothing more.
        for font_id in FONT_IDS:
            parsed = build.load_font_metadata(build.FONT_MANIFEST, font_id, CATALOG.registry)
            self.assertEqual(FONTS[font_id].metadata, parsed.metadata, font_id)
            self.assertEqual(list(FONTS[font_id].diagnostics), parsed.diagnostics.sorted(), font_id)

    def test_round_trip_through_reformatted_json(self):
        # Semantic, not textual: any JSON spelling of the same content reads the same.
        doc = json.loads(SYNTHETIC_BYTES)
        compact = json.dumps(doc, separators=(",", ":"), sort_keys=False).encode()
        reordered = json.dumps(dict(reversed(list(doc.items())))).encode()
        for data in (compact, reordered):
            result = ir.read(data, "x", CATALOG)
            self.assertTrue(result.ok, result.diagnostics.errors)
            self.assertEqual(ir.serialize(result.ir), SYNTHETIC_BYTES)


class GoldenTest(unittest.TestCase):
    def test_goldens_are_current(self):
        diff = ir_golden.differences(ir_golden.generate())
        self.assertEqual(diff, [], "run tools/ir_golden.py check; update only on purpose")

    def test_synthetic_golden_reads_back(self):
        golden = (ROOT / "tests/golden/ir/synthetic.ir.json").read_bytes()
        result = ir.read(golden, "synthetic.ir.json", CATALOG)
        self.assertTrue(result.ok)
        self.assertEqual(result.ir, SYNTHETIC)

    def test_schema_export_is_the_reader_schema(self):
        exported = json.loads((ROOT / "docs/implementation/contract/02.03-ir-schema.json").read_text(encoding="utf-8"))
        self.assertEqual(exported["kinds"], json.loads(json.dumps(ir.SCHEMAS)))
        self.assertEqual(tuple(exported["formatVersion"]), ir.VERSION)

    def test_contract_documents_every_field(self):
        text = (ROOT / "docs/implementation/contract/02.03-ir.md").read_text(encoding="utf-8")
        for kind, schema in ir.SCHEMAS.items():
            for name in schema["fields"]:
                self.assertIn(f"`{name}`", text, f"{kind}.{name} not documented")


class DeterminismTest(unittest.TestCase):
    def run_cli(self, args, env_extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "LC_", "LANG"))}
        env.update({"PYTHONPATH": str(SRC)}, **env_extra)
        return subprocess.run([sys.executable, "-m", "smufl_core", *args], env=env,
                              capture_output=True, text=True, cwd=tempfile.gettempdir())

    def test_same_bytes_across_hash_seeds_and_locales(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for args, expected in ((["ir-font", "petaluma"], ir.serialize(FONTS["petaluma"])),
                               (["ir-font", "--file", str(SYNTHETIC_FILE)], SYNTHETIC_BYTES)):
            for i, env in enumerate(({"PYTHONHASHSEED": "0"}, {"PYTHONHASHSEED": "987", "LC_ALL": "C"},
                                     {"PYTHONHASHSEED": "random", "LANG": "it_IT.UTF-8"})):
                out = tmp / f"{i}.json"
                result = self.run_cli([*args, "--out", str(out)], env)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(out.read_bytes(), expected, (args, env))

    def test_bundled_lilypond_python(self):
        pythons = sorted((ROOT / ".cache" / "lilypond").glob("*/*/lilypond-*/libexec/python3*"))
        if not pythons:
            if os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1":
                self.fail("SMUFL_REQUIRE_LILYPOND=1 but no pinned LilyPond binaries in .cache")
            self.skipTest("no pinned LilyPond binaries in .cache (run tools/baseline.py fetch)")
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for python in pythons:
            out = tmp / "bravura.json"
            result = subprocess.run([str(python), "-m", "smufl_core", "ir-font", "bravura", "--out", str(out)],
                                    env={"PYTHONPATH": str(SRC), "PATH": os.environ.get("PATH", "")},
                                    capture_output=True, text=True, cwd=tmp)
            self.assertEqual(result.returncode, 0, f"{python}: {result.stderr}")
            self.assertEqual(out.read_bytes(), ir.serialize(FONTS["bravura"]), str(python))

    def test_no_absolute_paths_or_time(self):
        for data in (CATALOG_BYTES, SYNTHETIC_BYTES, ir.serialize(FONTS["leland"])):
            self.assertNotIn(str(ROOT).encode(), data)
            self.assertTrue(data.isascii())


class OrderTest(unittest.TestCase):
    def test_keys_sorted_everywhere(self):
        for data in (CATALOG_BYTES, SYNTHETIC_BYTES):
            doc = json.loads(data)
            self.assertEqual(json.dumps(doc, sort_keys=True, indent=1, ensure_ascii=True) + "\n",
                             data.decode())

    def test_lists_keep_semantic_order(self):
        doc = json.loads(CATALOG_BYTES)
        source = json.loads((ROOT / "data/smufl/1.4/metadata/classes.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["classes"], source)        # class members in source order
        ranges = json.loads((ROOT / "data/smufl/1.4/metadata/ranges.json").read_text(encoding="utf-8"))
        self.assertEqual({k: v["glyphs"] for k, v in doc["ranges"].items()},
                         {k: v["glyphs"] for k, v in ranges.items()})
        synthetic = json.loads(SYNTHETIC_BYTES)
        self.assertEqual([a["name"] for a in synthetic["glyphsWithAlternates"]["gClef"]["alternates"]],
                         ["gClefSmall", "gClefLarge"])
        self.assertEqual(synthetic["font"]["textFontFamily"], ["Serif X", "serif"])
        self.assertEqual(synthetic["diagnostics"], sorted(synthetic["diagnostics"], key=lambda d: (
            d["source"], d["pointer"], d["code"], d["severity"], d["message"])))

    def test_input_key_order_does_not_matter(self):
        doc = json.loads(SYNTHETIC_FILE.read_text(encoding="utf-8"))
        for section in ("glyphBBoxes", "optionalGlyphs", "ligatures"):
            doc[section] = dict(reversed(list(doc[section].items())))
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        path = tmp / SYNTHETIC_FILE.name
        path.write_text(json.dumps(doc))
        other = ir.font_document(build.font_ir_from_file(path, CATALOG))
        mine = ir.font_document(SYNTHETIC)
        for d in (other, mine):
            d.pop("sources")
        self.assertEqual(other, mine)


class AbsenceAndUnitsTest(unittest.TestCase):
    def test_absent_is_not_zero(self):
        doc = json.loads(SYNTHETIC_BYTES)
        self.assertEqual(doc["engravingDefaults"]["stemThickness"], 0.0)
        self.assertNotIn("staffLineThickness", doc["engravingDefaults"])
        self.assertEqual(doc["glyphAdvanceWidths"]["accidentalSharp"], 0.0)
        self.assertNotIn("noteheadWhole", doc["glyphAdvanceWidths"])
        self.assertNotIn("description", doc["ligatures"]["noDescriptionLigature"])
        self.assertNotIn("description", json.loads(SYNTHETIC_BYTES)["sets"]["ss02"])
        self.assertNotIn("designSize", json.loads(ir.serialize(FONTS["leland"]))["font"])
        self.assertIsNone(SYNTHETIC.provenance("engravingDefaults", "staffLineThickness"))
        self.assertIsNotNone(SYNTHETIC.provenance("engravingDefaults", "stemThickness"))

    def test_coordinates_are_native_staff_spaces(self):
        source = json.loads(SYNTHETIC_FILE.read_text(encoding="utf-8"))
        doc = json.loads(SYNTHETIC_BYTES)
        self.assertEqual(doc["engravingDefaults"]["legerLineExtension"], 0.4000000000000001)  # no rounding
        self.assertEqual(math.copysign(1, doc["glyphBBoxes"]["noteheadBlackLarge"]["bBoxSW"][0]), -1)
        self.assertEqual(doc["glyphBBoxes"]["noteheadBlack"], source["glyphBBoxes"]["noteheadBlack"])

    def test_every_real_value_is_the_source_value(self):
        # Provenance pointers lead to the very same number in the pinned file.
        for font_id, font in FONTS.items():
            source = json.loads((ROOT / "data/fonts" / font.sources["metadata"].path).read_text(encoding="utf-8"))
            m = font.metadata
            checked = 0
            for name, bbox in m.bboxes.items():
                where = font.provenance("glyphBBoxes", name).pointer
                self.assertEqual(follow(source, where), {"bBoxSW": list(bbox.sw), "bBoxNE": list(bbox.ne)})
                checked += 1
            for name, anchors in m.anchors.items():
                for anchor, point in anchors.items():
                    self.assertEqual(follow(source, font.provenance("glyphsWithAnchors", name, anchor).pointer),
                                     list(point))
                    checked += 1
            for key, value in m.engraving_defaults.items():
                self.assertEqual(follow(source, font.provenance("engravingDefaults", key).pointer), value)
            self.assertGreater(checked, 100, font_id)


class ProvenanceTest(unittest.TestCase):
    def test_catalog(self):
        p = CATALOG.provenance("glyphnames", "noteheadBlack", "codepoint")
        self.assertEqual((p.source.path, p.pointer, p.how),
                         ("1.4/metadata/glyphnames.json", "/noteheadBlack/codepoint", "copied"))
        self.assertEqual(p.source.sha256, "1d05352599a20983d1c901635dc75d76f063c0987a7bee65f145325fc3e0d29f")
        self.assertIsNone(CATALOG.provenance("glyphnames", "4stringTabClef", "alternateCodepoint"))
        self.assertEqual(CATALOG.provenance("glyphnames", "gClef", "alternateCodepoint").pointer,
                         "/gClef/alternateCodepoint")
        p = CATALOG.provenance("classes", "accidentalsStandard", "accidentalSharp")
        source = json.loads((ROOT / "data/smufl/1.4/metadata/classes.json").read_text(encoding="utf-8"))
        self.assertEqual(follow(source, p.pointer), "accidentalSharp")
        self.assertEqual(CATALOG.provenance("ranges", "noteheads").pointer, "/noteheads")
        self.assertIsNone(CATALOG.provenance("glyphnames", "noSuchGlyph"))
        self.assertIsNone(CATALOG.provenance("classes", "noteheads", "gClef"))
        with self.assertRaises(ValueError):
            CATALOG.provenance("nope", "x")

    def test_font(self):
        source = json.loads(SYNTHETIC_FILE.read_text(encoding="utf-8"))
        cases = {
            ("glyphBBoxes", "noteheadWhole", None): ("/glyphBBoxes/U+E0A2", "resolved"),
            ("glyphsWithAnchors", "noteheadWhole", "opticalCenter"):
                ("/glyphsWithAnchors/U+E0A2/opticalCenter", "resolved"),
            ("anchorExtensions", "noteheadBlack", "mark0"): ("/glyphsWithAnchors/noteheadBlack/mark0", "copied"),
            ("fontGlyphs", "gClefSmall", None): ("/glyphsWithAlternates/gClef/alternates/1", "inferred"),
            ("fontGlyphs", "noteheadBlackLarge", None): ("/optionalGlyphs/noteheadBlackLarge", "copied"),
            ("font", "version", None): ("/fontVersion", "converted"),
            ("font", "textFontFamily", None): ("/engravingDefaults/textFontFamily", "copied"),
            ("engravingExtensions", "fancyNewThickness", None): ("/engravingDefaults/fancyNewThickness", "copied"),
            ("extensions", "futureSection", None): ("/futureSection", "copied"),
            ("ligatures", "noDescriptionLigature", None): ("/ligatures/noDescriptionLigature", "copied"),
        }
        for (section, name, item), (where, how) in cases.items():
            p = SYNTHETIC.provenance(section, name, item)
            self.assertEqual((p.pointer, p.how), (where, how), (section, name, item))
            self.assertEqual(p.source.sha256, hashlib.sha256(SYNTHETIC_FILE.read_bytes()).hexdigest())
            follow(source, where)   # the pointer exists in the source
        for absent in (("glyphAdvanceWidths", "noteheadWhole", None), ("font", "nope", None),
                       ("glyphsWithAnchors", "noteheadBlack", "mark0"), ("sets", "ss99", None)):
            self.assertIsNone(SYNTHETIC.provenance(*absent), absent)

    def test_fixture_origin_and_licence(self):
        doc = json.loads(ir.serialize(FONTS["bravura"]))
        self.assertEqual(doc["origin"], {"commit": "37b194378b710cc40e406ab6c4b07608bb9548ae",
                                         "license": {"file": "bravura/OFL.txt", "id": "OFL-1.1"},
                                         "repository": "https://github.com/steinbergmedia/bravura.git"})
        self.assertEqual(doc["sources"]["license"]["path"], "bravura/OFL.txt")
        self.assertEqual(json.loads(CATALOG_BYTES)["origin"]["license"]["id"], "W3C-FSA")


class VersioningTest(unittest.TestCase):
    def doc(self):
        return json.loads(SYNTHETIC_BYTES)

    def test_unknown_major_is_rejected(self):
        doc = self.doc()
        doc["formatVersion"] = [2, 0]
        self.assertEqual(codes(read(doc)), ["unsupported-format-version"])

    def test_newer_minor_is_read_with_warnings(self):
        doc = self.doc()
        doc["formatVersion"] = [1, 7]
        doc["futureField"] = {"x": 1}
        doc["font"]["futureFontField"] = 3
        result = read(doc)
        self.assertTrue(result.ok, result.diagnostics.errors)
        self.assertEqual(codes(result, "warning"), ["newer-minor-version", "unknown-ir-field"])
        self.assertEqual(ir.serialize(result.ir), SYNTHETIC_BYTES)

    def test_unknown_field_in_known_version_is_an_error(self):
        for path in ((), ("font",), ("glyphBBoxes", "noteheadBlack"), ("sources", "metadata")):
            doc = self.doc()
            target = doc
            for key in path:
                target = target[key]
            target["surprise"] = 1
            self.assertEqual(codes(read(doc)), ["unknown-ir-field"], path)

    def test_unknown_formats(self):
        for value in ({"format": "other"}, {"format": "smufl-ir", "formatVersion": "1.0"}, [], "x", 3,
                      {"format": "smufl-registry-draft", "formatVersion": 9}):
            result = read(value)
            self.assertFalse(result.ok)
            self.assertTrue(set(codes(result)) & {"unsupported-format", "unsupported-format-version"}, value)

    def test_draft0_migration_is_lossless(self):
        registry, diags, manifest = build.load_registry()
        draft = build.serialize_draft0(registry, manifest, diags)
        # The frozen writer still produces the bytes recorded in 02.01/02.02.
        self.assertEqual(hashlib.sha256(draft).hexdigest(),
                         "4e9474720d1c1aa5c82a292ead7ff68371be2dfeaf6adedd83ecfd5385d1b387")
        result = ir.read(draft, "draft.json")
        self.assertTrue(result.ok, result.diagnostics.errors)
        self.assertEqual(result.migrated_from, ("smufl-registry-draft", 0))
        self.assertIn("migrated", codes(result, "warning"))
        self.assertEqual(result.ir.registry, CATALOG.registry)
        self.assertEqual(result.ir.diagnostics, CATALOG.diagnostics)
        self.assertEqual(result.ir.binding(), CATALOG.binding())     # fonts stay bound
        self.assertEqual(ir.read(ir.serialize(FONTS["leland"]), "l", result.ir).ok, True)

    def test_broken_draft_is_refused(self):
        registry, diags, manifest = build.load_registry()
        draft = json.loads(build.serialize_draft0(registry, manifest, diags))
        broken = copy.deepcopy(draft)
        del broken["glyphs"]
        self.assertEqual(codes(read(broken)), ["migration-failed"])
        broken = copy.deepcopy(draft)
        broken["diagnostics"].append({"severity": "error", "code": "x", "source": "s", "pointer": "",
                                      "message": "m"})
        self.assertEqual(codes(read(broken)), ["migration-failed"])
        broken = copy.deepcopy(draft)
        broken["glyphs"][0]["codepoint"] = "U+E0A4"        # duplicate codepoint after migration
        self.assertIn("duplicate-codepoint", codes(read(broken)))


class ValidationTest(unittest.TestCase):
    def doc(self):
        return json.loads(SYNTHETIC_BYTES)

    def assert_codes(self, doc, expected, catalog=CATALOG):
        result = read(doc, catalog)
        self.assertFalse(result.ok)
        self.assertIsNone(result.ir)
        self.assertIn(expected, codes(result))

    def test_catalog_binding(self):
        doc = self.doc()
        doc["catalog"]["classes"] = "0" * 64
        self.assert_codes(doc, "catalog-mismatch")
        self.assert_codes(self.doc(), "catalog-required", catalog=None)
        doc = self.doc()
        doc["smuflVersion"] = "1.5"
        self.assert_codes(doc, "catalog-mismatch")

    def test_structure_and_types(self):
        cases = [
            (("font", "name"), 3, "ir-field"),
            (("engravingDefaults", "stemThickness"), True, "ir-field"),
            (("glyphBBoxes", "noteheadBlack", "bBoxSW"), [0, 1, 2], "ir-field"),
            (("fontGlyphs", "gClefLarge", "kind"), "standard", "ir-field"),
            (("fontGlyphs", "gClefLarge", "codepoint"), "u+f401", "ir-field"),
            (("sources", "metadata", "sha256"), "xyz", "ir-field"),
            (("diagnostics", 0, "severity"), "error", "ir-field"),
            (("kind",), "profile", "ir-field"),
        ]
        for path, value, code in cases:
            doc = self.doc()
            target = doc
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = value
            self.assert_codes(doc, code)
        doc = self.doc()
        del doc["font"]["versionType"]
        self.assert_codes(doc, "ir-missing-field")
        doc = self.doc()
        doc["glyphBBoxes"]["bad name"] = doc["glyphBBoxes"]["noteheadBlack"]
        self.assert_codes(doc, "ir-field")

    def test_semantic_rules_are_the_parser_rules(self):
        doc = self.doc()
        doc["glyphBBoxes"]["noteheadBlack"]["bBoxSW"] = [2, 0]
        self.assert_codes(doc, "bbox-unordered")
        doc = self.doc()
        doc["glyphAdvanceWidths"]["noteheadBlack"] = 1000.0
        self.assert_codes(doc, "value-out-of-range")
        doc = self.doc()
        doc["fontGlyphs"]["gClefLarge"]["codepoint"] = "U+E050"      # the standard gClef
        self.assert_codes(doc, "optional-codepoint-collision")
        doc = self.doc()
        doc["engravingDefaults"]["stemThickness"] = -1
        self.assert_codes(doc, "value-out-of-range")
        catalog = json.loads(CATALOG_BYTES)
        catalog["classes"]["noteheads"].append("notAGlyph")
        self.assertIn("unknown-glyph", codes(read(catalog, None)))
        catalog = json.loads(CATALOG_BYTES)
        catalog["glyphnames"]["gClef"]["codepoint"] = "U+E0A4"
        self.assertIn("duplicate-codepoint", codes(read(catalog, None)))

    def test_normal_form(self):
        mutations = [
            # an entry the parser would drop (version skew) cannot hide in an IR
            lambda d: d["glyphsWithAlternates"]["gClef"]["alternates"].append(
                {"name": "caesuraSingleStroke", "codepoint": "U+F42C"}),
            # inferred glyphs must be exactly those the content implies
            lambda d: d["fontGlyphs"].pop("gClefSmall"),
            lambda d: d["fontGlyphs"].__setitem__("ghost", {"kind": "implicit", "codepoint": "U+F7FF",
                                                            "declaredAt": "/x"}),
            # an inferred glyph has no description of its own
            lambda d: d["fontGlyphs"]["gClefSmall"].__setitem__("description", "invented"),
            # a key provenance that resolves to another glyph (U+E0A3 is noteheadHalf)
            lambda d: d["sourceKeys"]["glyphBBoxes"].__setitem__("noteheadBlack", "U+E0A3"),
            lambda d: d["engravingExtensions"].__setitem__("stemThickness", 0.1) or
            d["engravingDefaults"].pop("stemThickness"),
            lambda d: d["glyphsWithAnchors"]["noteheadBlack"].__setitem__("mark1", [0, 0]),
        ]
        for i, mutate in enumerate(mutations):
            doc = self.doc()
            mutate(doc)
            result = read(doc)
            self.assertFalse(result.ok, i)
            self.assertTrue(set(codes(result)) & {"ir-not-normalized", "ir-field"}, (i, codes(result)))

    def test_extensions_cannot_shadow_smufl_fields(self):
        for key in ("glyphBBoxes", "fontName", "optionalGlyphs"):
            doc = self.doc()
            doc["extensions"][key] = {}
            self.assert_codes(doc, "ir-field")

    def test_version_spelling(self):
        for spelling in ("1.50", "01.5", "1e0", "NaN", "x"):
            doc = self.doc()
            doc["font"]["version"] = spelling
            self.assert_codes(doc, "ir-field")
        # A string version with a numeric spelling is another, valid, font version.
        doc = self.doc()
        doc["font"]["versionType"] = "string"
        result = read(doc)
        self.assertTrue(result.ok)
        self.assertFalse(result.ir.metadata.font_version_was_number)

    def test_loader_limits(self):
        good = SYNTHETIC_BYTES
        self.assertIn("non-finite-number", codes(ir.read(good.replace(b'"stemThickness": 0.0',
                                                                       b'"stemThickness": 1e999'), "x", CATALOG)))
        self.assertIn("duplicate-key", codes(ir.read(good.replace(b'"kind": "font",',
                                                                  b'"kind": "font", "kind": "font",'), "x", CATALOG)))
        deep = self.doc()
        deep["extensions"]["futureSection"] = [[[[[[[[[1]]]]]]]]]
        self.assertIn("too-deep", codes(read(deep)))
        self.assertIn("file-too-large", codes(ir.read(b" " * (ir.LIMITS.max_bytes + 1), "x", CATALOG)))
        self.assertIn("invalid-json", codes(ir.read(b"{", "x", CATALOG)))

    def test_left_out_entries_do_not_reach_the_ir(self):
        """Irregular entries of real fonts (Finale, Sebastian): warnings, never data."""
        from smufl_core import metadata as md
        box = {"bBoxSW": [0, 0], "bBoxNE": [1, 1]}
        data = json.dumps({"fontName": "X", "fontVersion": "1", "sizeRange": [],
                           "optionalGlyphs": {"U+F43F": {"codepoint": "U+F43F"}, "0.0": {"codepoint": "U+F4E1"}},
                           "glyphBBoxes": {"U+F43F": box, "0.0": box, "noteheadNull": None,
                                           "noteheadBlack": box}}).encode()
        font = ir.make_font(md.parse(data, "x.json", CATALOG.registry), CATALOG,
                            ir.Source("metadata", "x.json", "0" * 64, len(data)))
        written = ir.serialize_checked(font, CATALOG)
        result = read(written)
        self.assertTrue(result.ok, [str(d) for d in result.diagnostics])
        self.assertEqual(ir.serialize(result.ir), written)
        doc = json.loads(written)
        self.assertEqual(list(doc["glyphBBoxes"]), ["noteheadBlack"])
        self.assertNotIn("sizeRange", doc["font"])
        self.assertEqual(sorted({d["code"] for d in doc["diagnostics"]}),
                         ["empty-value", "noncanonical-name", "unknown-codepoint-key", "unnamed-optional-glyph"])

    def test_make_font_refuses_errors(self):
        from smufl_core import metadata as md
        result = md.parse(b'{"fontName": "X"}', "x.json", CATALOG.registry)
        with self.assertRaises(DataError):
            ir.make_font(result, CATALOG, ir.Source("metadata", "x.json", "0" * 64, 1))


class NoCrashTest(unittest.TestCase):
    """Random structural mutations: read() always returns a ReadResult."""

    def mutate(self, rng, value, depth=0):
        if isinstance(value, dict) and value and rng.random() < 0.7:
            key = rng.choice(sorted(value))
            choice = rng.random()
            if choice < 0.2:
                del value[key]
            elif choice < 0.4:
                value[key] = rng.choice([None, True, -1, 1e300, "", "U+0000", [], {}, [1, 2], "x" * 70])
            else:
                self.mutate(rng, value[key], depth + 1)
        elif isinstance(value, list) and value and rng.random() < 0.7:
            index = rng.randrange(len(value))
            if rng.random() < 0.3:
                value[index] = rng.choice([None, "noteheadBlack", 0, {}, [[]]])
            else:
                self.mutate(rng, value[index], depth + 1)

    def test_structural_mutations(self):
        rng = random.Random(20261214)
        originals = (json.loads(SYNTHETIC_BYTES), json.loads(ir.serialize(FONTS["leland"])))
        outcomes = {True: 0, False: 0}
        for i in range(400):
            doc = copy.deepcopy(originals[i % 2])
            for _ in range(rng.randint(1, 3)):
                self.mutate(rng, doc)
            result = read(doc)
            self.assertIsInstance(result, ir.ReadResult)
            outcomes[result.ok] += 1
            if result.ok:   # anything accepted is in normal form
                self.assertEqual(ir.serialize(read(ir.serialize(result.ir)).ir), ir.serialize(result.ir))
        self.assertGreater(outcomes[False], 100)

    def test_byte_mutations(self):
        rng = random.Random(7)
        data = bytearray(SYNTHETIC_BYTES)
        for _ in range(150):
            mutated = bytearray(data)
            for _ in range(rng.randint(1, 4)):
                mutated[rng.randrange(len(mutated))] = rng.randrange(256)
            self.assertIsInstance(ir.read(bytes(mutated), "m", CATALOG), ir.ReadResult)


class CliTest(unittest.TestCase):
    def run_cli(self, *args):
        env = {**os.environ, "PYTHONPATH": str(SRC)}
        return subprocess.run([sys.executable, "-m", "smufl_core", *args], env=env,
                              capture_output=True, text=True, cwd=tempfile.gettempdir())

    def test_ir_commands(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        catalog, font, bad = tmp / "c.json", tmp / "f.json", tmp / "bad.json"
        self.assertEqual(self.run_cli("build", "--out", str(catalog)).returncode, 0)
        self.assertEqual(catalog.read_bytes(), CATALOG_BYTES)
        self.assertEqual(self.run_cli("ir-font", "leland", "--catalog", str(catalog),
                                      "--out", str(font)).returncode, 0)
        result = self.run_cli("ir-check", str(font), "--catalog", str(catalog))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("font Leland 0.80", result.stdout)
        bad.write_bytes(font.read_bytes().replace(b'"kind": "font"', b'"kind": "fnt"'))
        self.assertEqual(self.run_cli("ir-check", str(bad)).returncode, 1)
        self.assertEqual(self.run_cli("ir-font", "leland", "--file", str(SYNTHETIC_FILE),
                                      "--out", str(bad)).returncode, 2)
        self.assertEqual(self.run_cli("ir-font", "nope", "--out", str(bad)).returncode, 2)
        schema = self.run_cli("ir-schema")
        self.assertEqual(schema.stdout.encode(), ir.dumps(ir.schema_document()))


if __name__ == "__main__":
    unittest.main()
