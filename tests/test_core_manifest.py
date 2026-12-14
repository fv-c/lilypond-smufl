"""Pinned-data manifests and offline verification (task 02.01)."""

import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import manifest as mf  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

SPEC = ROOT / "data" / "smufl" / "manifest.json"
FONTS = ROOT / "data" / "fonts" / "manifest.json"


class VersionedDataTest(unittest.TestCase):
    def test_spec_manifest_verifies(self):
        manifest = mf.load(SPEC)
        self.assertEqual(manifest.data["smuflVersion"], "1.4")
        self.assertEqual([e.id for e in manifest.files], ["glyphnames", "classes", "ranges"])
        self.assertEqual(list(mf.verify(manifest)), [])

    def test_font_manifest_verifies(self):
        manifest = mf.load(FONTS)
        self.assertEqual([f.id for f in manifest.fonts], ["bravura", "leland", "petaluma"])
        for font in manifest.fonts:
            self.assertEqual(font.license_id, "OFL-1.1")
            self.assertTrue((FONTS.parent / font.license_file).is_file())
        self.assertEqual(list(mf.verify(manifest)), [])

    def test_agrees_with_01_03_pins(self):
        pins = json.loads((ROOT / "data" / "smufl" / "pins.json").read_text(encoding="utf-8"))
        manifest = mf.load(SPEC)
        self.assertEqual(manifest.data["source"]["commit"], pins["commit"])
        for entry in manifest.files:
            self.assertEqual(entry.sha256, pins["files"][f"metadata/{entry.id}.json"]["sha256"])

    def test_font_pins_agree_with_01_02_sources(self):
        sources = json.loads((ROOT / "audit" / "sources.json").read_text(encoding="utf-8"))["files"]
        for entry in mf.load(FONTS).files:
            if entry.id == "metadata":
                key = f"meta/{entry.group.capitalize()}/{Path(entry.path).name}"
                self.assertEqual(sources[key]["sha256"], entry.sha256)
                self.assertEqual(sources[key]["url"], entry.url)

    def test_no_font_files_versioned(self):
        found = [p for p in (ROOT / "data").rglob("*")
                 if p.suffix.lower() in {".otf", ".ttf", ".woff", ".woff2", ".pfb"}]
        self.assertEqual(found, [])

    def test_spec_notice_has_attribution(self):
        text = (ROOT / "data" / "smufl" / "1.4" / "NOTICE.md").read_text(encoding="utf-8")
        for needle in ("Final Specification Agreement", "1.4", "753f551ca6f96bf24ba38aa2d8a317e706238c51"):
            self.assertIn(needle, text)


class HostileManifestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.data = json.loads(SPEC.read_text(encoding="utf-8"))
        shutil.copytree(SPEC.parent / "1.4", self.tmp / "1.4")

    def write(self, data):
        path = self.tmp / "manifest.json"
        path.write_text(json.dumps(data))
        return path

    def codes(self, data):
        try:
            mf.load(self.write(data))
        except DataError as exc:
            return sorted({d.code for d in exc.diagnostics})
        return []

    def test_copy_verifies(self):
        self.assertEqual(list(mf.verify(mf.load(self.write(self.data)))), [])

    def test_unsafe_paths(self):
        for bad in ("../x.json", "/etc/passwd", "1.4/../../x", "a\\b", "C:/x", "1.4//x", "./x", ""):
            data = copy.deepcopy(self.data)
            data["files"][0]["path"] = bad
            self.assertTrue({"unsafe-path", "manifest-field"} & set(self.codes(data)), bad)

    def test_symlink_escape(self):
        outside = self.tmp.parent / (self.tmp.name + "-outside.json")
        outside.write_bytes((self.tmp / "1.4/metadata/glyphnames.json").read_bytes())
        self.addCleanup(outside.unlink)
        target = self.tmp / "1.4/metadata/glyphnames.json"
        target.unlink()
        target.symlink_to(outside)
        diags = mf.verify(mf.load(self.write(self.data)))
        self.assertEqual(diags.codes(), ["unsafe-path"])

    def test_bad_fields(self):
        cases = {
            "sha256": "ABC", "size": -1, "url": "http://example.org/x.json", "id": "Bad Id",
        }
        for key, value in cases.items():
            data = copy.deepcopy(self.data)
            data["files"][0][key] = value
            self.assertIn("manifest-field", self.codes(data), key)
        data = copy.deepcopy(self.data)
        data["files"][1]["id"] = data["files"][0]["id"]
        self.assertIn("duplicate-id", self.codes(data))
        data = copy.deepcopy(self.data)
        data["schemaVersion"] = 2
        self.assertIn("unsupported-schema", self.codes(data))
        data["kind"] = "other"
        self.assertIn("manifest-field", self.codes(data))

    def test_tampered_and_missing_files(self):
        path = self.write(self.data)
        target = self.tmp / "1.4/metadata/classes.json"
        target.write_bytes(target.read_bytes().replace(b"accidentals", b"accidentalz", 1))
        (self.tmp / "1.4/metadata/ranges.json").unlink()
        diags = mf.verify(mf.load(path))
        self.assertEqual(sorted(diags.codes()), ["checksum-mismatch", "missing-file"])
        target.write_bytes(target.read_bytes() + b" ")
        self.assertIn("size-mismatch", mf.verify(mf.load(path)).codes())

    def test_font_license_must_be_hashed(self):
        data = json.loads(FONTS.read_text(encoding="utf-8"))
        data["fonts"][0]["files"] = [f for f in data["fonts"][0]["files"] if f["id"] != "license"]
        self.assertIn("manifest-field", self.codes(data))


if __name__ == "__main__":
    unittest.main()
