"""GATE-02 hardening: bounded reads, manifest validation, Unicode, atomic writes,
schema/generator coherence, provenance, fetcher destinations. Each correction has
positive and negative cases; CLI paths are checked for diagnostics, exit codes and
the absence of tracebacks, partial outputs and stray files."""

import copy
import hashlib
import json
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

from smufl_core import build, ir, manifest as mf, metadata as md, registry as reg, safejson  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402
import smufl_fetch  # noqa: E402

CATALOG = build.load_catalog()
SYNTHETIC = ROOT / "tests" / "golden" / "ir" / "synthetic_metadata.json"


def codes_of(exc_or_diags):
    diags = exc_or_diags.diagnostics if isinstance(exc_or_diags, DataError) else exc_or_diags
    return sorted({d.code for d in diags if d.severity == "error"})


def can_symlink(tmp):
    try:
        os.symlink(tmp / "nowhere", tmp / "probe")
    except (OSError, NotImplementedError):
        return False
    os.unlink(tmp / "probe")
    return True


class TempDirTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def listing(self, path=None):
        return sorted(p.name for p in (path or self.tmp).iterdir())


# --------------------------------------------------------------------------- 2.1 bounded reads

class BoundedReadTest(TempDirTest):
    def test_reads_within_limit(self):
        path = self.tmp / "a.json"
        path.write_bytes(b"x" * 10)
        self.assertEqual(safejson.read_bounded(path, 10), b"x" * 10)

    def test_size_checked_before_reading(self):
        path = self.tmp / "big.json"
        with path.open("wb") as handle:     # sparse: large size, nothing to read
            handle.truncate(64 * 1024 * 1024)
        with self.assertRaises(DataError) as ctx:
            safejson.read_bounded(path, 1024)
        self.assertEqual(codes_of(ctx.exception), ["file-too-large"])
        self.assertIn("67108864 bytes", str(ctx.exception))

    def test_missing_directory_and_special_files(self):
        for path in (self.tmp / "missing.json", self.tmp):
            with self.subTest(path=path), self.assertRaises(DataError) as ctx:
                safejson.read_bounded(path, 1024)
            self.assertEqual(codes_of(ctx.exception), ["unreadable-file"])
        if hasattr(os, "mkfifo"):           # never opened: open() on a FIFO would block
            fifo = self.tmp / "fifo"
            os.mkfifo(fifo)
            with self.assertRaises(DataError) as ctx:
                safejson.read_bounded(fifo, 1024)
            self.assertEqual(codes_of(ctx.exception), ["unreadable-file"])

    def test_every_loader_is_bounded(self):
        big = self.tmp / "big.json"
        with big.open("wb") as handle:
            handle.truncate(40 * 1024 * 1024)
        with self.assertRaises(DataError):
            safejson.load(big)
        self.assertEqual(codes_of(md.parse_file(big, CATALOG.registry).diagnostics), ["file-too-large"])
        with self.assertRaises(DataError):
            build.font_ir_from_file(big, CATALOG)
        with self.assertRaises(DataError):
            mf.load(big)


class CliTest(TempDirTest):
    def run_cli(self, *args):
        env = {**os.environ, "PYTHONPATH": str(SRC)}
        result = subprocess.run([sys.executable, "-m", "smufl_core", *map(str, args)], env=env,
                                capture_output=True, text=True, cwd=self.tmp)
        self.assertNotIn("Traceback", result.stderr, args)
        return result

    def test_bad_inputs_give_diagnostics(self):
        big = self.tmp / "big.json"
        with big.open("wb") as handle:
            handle.truncate(40 * 1024 * 1024)
        bad_unicode = self.tmp / "u.json"
        bad_unicode.write_bytes(SYNTHETIC.read_bytes().replace(b'"Golden Synthetic"', b'"\\udc00"'))
        out = self.tmp / "out.json"
        cases = [
            (("ir-check", self.tmp / "missing.json"), 1, "unreadable-file"),
            (("ir-check", self.tmp), 1, "unreadable-file"),
            (("ir-check", big), 1, "file-too-large"),
            (("ir-check", SYNTHETIC, "--catalog", self.tmp / "missing.json"), 1, "unreadable-file"),
            (("ir-font", "--file", big, "--out", out), 1, "file-too-large"),
            (("ir-font", "--file", self.tmp / "missing.json", "--out", out), 1, "unreadable-file"),
            (("ir-font", "--file", bad_unicode, "--out", out), 1, "invalid-unicode"),
            (("metadata", big), 1, "file-too-large"),
            (("metadata", bad_unicode), 1, "invalid-unicode"),
            (("query", "noteheadBlack", "--font-ir", big), 1, "file-too-large"),
            (("query", "noteheadBlack", "--font", "nope"), 2, "unknown font id"),
            (("ir-font", "nope", "--out", out), 2, "unknown font id"),
            (("ir-font", "--out", out), 2, "usage error"),
            (("query", "U+12"), 2, "usage error"),
            (("--manifest", big, "build", "--out", out), 1, "file-too-large"),
            (("--font-manifest", self.tmp / "missing.json", "verify"), 1, "unreadable-file"),
        ]
        for args, status, text in cases:
            with self.subTest(args=args):
                result = self.run_cli(*args)
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertIn(text, result.stderr)
        self.assertEqual(self.listing(), ["big.json", "u.json"])    # nothing written

    def test_unwritable_and_protected_outputs(self):
        cases = [(self.tmp / "no" / "dir" / "x.json", "unwritable-output"),
                 (self.tmp, "unwritable-output"),
                 (ROOT / "data" / "fonts" / "x.ir.json", "unsafe-output"),
                 (ROOT / "data" / "smufl" / "1.4" / "metadata" / "glyphnames.json", "unsafe-output")]
        before = {p: p.stat().st_mtime_ns for p in (ROOT / "data").rglob("*")}
        for out, code in cases:
            for args in (("build", "--out", out), ("ir-font", "leland", "--out", out)):
                with self.subTest(args=args):
                    result = self.run_cli(*args)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn(code, result.stderr)
        self.assertEqual({p: p.stat().st_mtime_ns for p in (ROOT / "data").rglob("*")}, before)
        self.assertEqual(self.listing(), [])

    def test_valid_paths_still_work(self):
        out = self.tmp / "dir with spaces é"
        out.mkdir()
        result = self.run_cli("ir-font", "--file", SYNTHETIC, "--out", out / "s.ir.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        result = self.run_cli("ir-check", out / "s.ir.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.listing(out), ["s.ir.json"])


# --------------------------------------------------------------------------- 2.2 manifests

class ManifestTest(TempDirTest):
    def copy_data(self):
        shutil.copytree(ROOT / "data", self.tmp / "data")
        return self.tmp / "data"

    def spec(self):
        return json.loads((ROOT / "data/smufl/manifest.json").read_text(encoding="utf-8"))

    def fonts(self):
        return json.loads((ROOT / "data/fonts/manifest.json").read_text(encoding="utf-8"))

    def load(self, doc, where="smufl"):
        data = self.tmp / "data" if (self.tmp / "data").exists() else self.copy_data()
        path = data / where / "manifest.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        return mf.load(path)

    def assert_refused(self, doc, code, where="smufl"):
        with self.assertRaises(DataError) as ctx:
            self.load(doc, where)
        self.assertIn(code, codes_of(ctx.exception))

    def test_real_manifests(self):
        spec = mf.load(ROOT / "data/smufl/manifest.json")
        self.assertEqual([e.id for e in spec.files], ["glyphnames", "classes", "ranges"])
        self.assertEqual([r.id for r in spec.references], ["license-page"])
        fonts = mf.load(ROOT / "data/fonts/manifest.json")
        self.assertEqual([f.id for f in fonts.fonts], ["bravura", "leland", "petaluma"])

    def test_required_ids(self):
        for missing in ("glyphnames", "classes", "ranges"):
            doc = self.spec()
            doc["files"] = [f for f in doc["files"] if f["id"] != missing]
            self.assert_refused(doc, "manifest-field")
        doc = self.spec()
        doc["files"][1]["id"] = "glyphnames"
        self.assert_refused(doc, "duplicate-id")

    def test_incomplete_manifest_never_raises_key_error(self):
        doc = self.spec()
        doc["files"] = doc["files"][:1]
        data = self.copy_data()
        (data / "smufl/manifest.json").write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaises(DataError):
            build.load_registry(data / "smufl/manifest.json")

    def test_paths(self):
        for path, code in (("../x.json", "unsafe-path"), ("/etc/passwd", "unsafe-path"),
                           ("1.4/./x.json", "unsafe-path"), ("a\\b.json", "unsafe-path"),
                           ("C:x.json", "unsafe-path"), ("1.4/metadata/ranges.json", "duplicate-path"),
                           ("1.4/METADATA/RANGES.JSON", "duplicate-path")):
            doc = self.spec()
            doc["files"][0]["path"] = path
            with self.subTest(path=path):
                self.assert_refused(doc, code)
        doc = self.fonts()
        doc["fonts"][1]["files"][0]["path"] = doc["fonts"][0]["files"][0]["path"]
        self.assert_refused(doc, "duplicate-path", "fonts")

    def test_fields(self):
        mutations = [
            ("schemaVersion", True, "unsupported-schema"), ("schemaVersion", 2, "unsupported-schema"),
            ("kind", ["x"], "manifest-field"), ("files", {}, "manifest-field"), ("files", ["x"], "manifest-field"),
            ("smuflVersion", "1.4x", "manifest-field"), ("source", "x", "manifest-field"),
        ]
        for key, value, code in mutations:
            doc = self.spec()
            doc[key] = value
            with self.subTest(key=key, value=value):
                self.assert_refused(doc, code)
        for key, value in (("url", "http://example.org/x"), ("url", "https://example.org/a b"),
                           ("sha256", "A" * 64), ("sha256", 5), ("size", 0), ("size", True),
                           ("size", 1 << 40), ("id", "Bad_ID")):
            doc = self.spec()
            doc["files"][0][key] = value
            with self.subTest(key=key, value=value):
                self.assert_refused(doc, "manifest-field")

    def test_references(self):
        for value in ("x", [1], [{"id": "a"}], [{"id": "a", "url": "ftp://x/y", "sha256": "0" * 64, "size": 1}],
                      [{"id": "../x", "url": "https://x.org/y", "sha256": "0" * 64, "size": 1}],
                      [{"id": "a", "url": "https://x.org/y", "sha256": "0" * 63, "size": 1}],
                      [{"id": "a", "url": "https://x.org/y", "sha256": "0" * 64, "size": -1}]):
            doc = self.spec()
            doc["references"] = value
            with self.subTest(value=value):
                self.assert_refused(doc, "manifest-field")
        doc = self.spec()
        doc["references"] = doc["references"] * 2
        self.assert_refused(doc, "duplicate-id")
        doc = self.spec()
        del doc["references"]
        self.assertEqual(self.load(doc).references, ())

    def test_font_entries(self):
        for mutate in (lambda f: f.pop("license"), lambda f: f["license"].update(file="../OFL.txt"),
                       lambda f: f["license"].update(file="bravura/NOTLISTED.txt"),
                       lambda f: f.update(files=[x for x in f["files"] if x["id"] != "metadata"]),
                       lambda f: f.update(fontName=7)):
            doc = self.fonts()
            mutate(doc["fonts"][0])
            with self.assertRaises(DataError):
                self.load(doc, "fonts")

    def test_name_and_version_must_match_metadata(self):
        for key, value in (("fontVersion", "1.483"), ("fontName", "Bravura Text")):
            doc = self.fonts()
            doc["fonts"][0][key] = value
            path = self.tmp / "data/fonts/manifest.json"
            self.load(doc, "fonts")
            with self.subTest(key=key):
                result = build.load_font_metadata(path, "bravura", CATALOG.registry)
                self.assertFalse(result.ok)
                self.assertIn("manifest-mismatch", codes_of(result.diagnostics))
                with self.assertRaises(DataError) as ctx:
                    build.font_ir(path, "bravura", CATALOG)
                self.assertIn("manifest-mismatch", codes_of(ctx.exception))
                _, diags = build.load_font(path, "bravura", CATALOG.registry)
                self.assertIn("manifest-mismatch", codes_of(diags))
        for font_id in ("bravura", "leland", "petaluma"):   # positive: the real fixtures agree
            self.assertTrue(build.load_font_metadata(build.FONT_MANIFEST, font_id, CATALOG.registry).ok)

    def test_symlinks_are_refused(self):
        if not can_symlink(self.tmp):
            self.skipTest("symbolic links not permitted on this system")
        data = self.copy_data()
        target = data / "smufl/1.4/metadata/classes.json"
        real = data / "smufl/elsewhere.json"
        target.replace(real)
        os.symlink(real, target)                      # inside data/, same bytes
        diags = mf.verify(mf.load(data / "smufl/manifest.json"))
        self.assertEqual(codes_of(diags), ["unsafe-path"])
        target.unlink()
        os.symlink(target, target)                    # loop
        self.assertEqual(codes_of(mf.verify(mf.load(data / "smufl/manifest.json"))), ["unsafe-path"])
        target.unlink()
        real.replace(target)
        meta = data / "smufl/1.4/metadata"
        shutil.move(str(meta), str(self.tmp / "outside"))
        os.symlink(self.tmp / "outside", meta)        # directory link leaving data/
        self.assertEqual(codes_of(mf.verify(mf.load(data / "smufl/manifest.json"))), ["unsafe-path"])

    def test_no_crash_on_mutated_manifests(self):
        rng = random.Random(202612)
        originals = (self.spec(), self.fonts())
        self.copy_data()
        for i in range(300):
            doc = copy.deepcopy(originals[i % 2])
            node = doc
            for _ in range(rng.randint(1, 4)):
                if isinstance(node, dict) and node:
                    key = rng.choice(sorted(node))
                    if rng.random() < 0.4:
                        node[key] = rng.choice([None, True, 0, -1, "", "../x", [], {}, [{}], "x" * 5000])
                        break
                    node = node[key]
                elif isinstance(node, list) and node:
                    node = node[rng.randrange(len(node))]
            where = "smufl" if i % 2 == 0 else "fonts"
            path = self.tmp / "data" / where / "manifest.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            try:
                loaded = mf.load(path)
                mf.verify(loaded)
                if where == "smufl":
                    build.load_registry(path)
                else:
                    for font in loaded.fonts:
                        build.load_font_metadata(path, font.id, CATALOG.registry)
            except DataError:
                pass


# --------------------------------------------------------------------------- 2.3 Unicode

class UnicodeTest(unittest.TestCase):
    def refused(self, text, where):
        with self.assertRaises(DataError) as ctx:
            safejson.loads(text.encode("ascii"), "t.json")
        self.assertEqual([(d.code, d.pointer) for d in ctx.exception.diagnostics], [("invalid-unicode", where)])
        str(ctx.exception).encode("utf-8")            # printable, no lone surrogate inside
        return ctx.exception

    def test_lone_surrogates(self):
        self.refused(r'{"a": "\ud800"}', "/a")
        self.refused(r'{"a": ["ok", "x\udfffy"]}', "/a/1")
        self.refused(r'{"a": "\udc00\ud800"}', "/a")               # reversed pair
        self.refused(r'{"a": "\ud800\ud800"}', "/a")
        self.refused(r'{"k\udc00": 1}', "/k\\udc00")
        self.refused(r'{"a": {"\ud83d": 1}}', "/a/\\ud83d")
        self.refused(r'{"a": "\ud800", "a": 1}', "/a")             # in a displaced duplicate value
        self.refused(r'{"\ud800": 1, "\ud800": 2}', "/\\ud800")    # in a duplicate key

    def test_valid_text_is_preserved(self):
        value, diags = safejson.loads(r'{"g": "𝄞", "ká": "é", "raw": "𝄞"}'.encode(), "t")
        self.assertEqual(value, {"g": "\U0001D11E", "k\u00e1": "\u00e9", "raw": "\U0001D11E"})
        self.assertEqual(list(diags), [])
        with self.assertRaises(DataError):                      # raw surrogate bytes are not UTF-8
            safejson.loads(b'{"a": "\xed\xa0\x80"}', "t")

    def test_everywhere_it_matters(self):
        bad = SYNTHETIC.read_bytes().replace(b'"Large black notehead"', b'"\\ud800"')
        self.assertEqual(codes_of(md.parse(bad, "s.json", CATALOG.registry).diagnostics), ["invalid-unicode"])
        golden = (ROOT / "tests/golden/ir/synthetic.ir.json").read_bytes()
        result = ir.read(golden.replace(b'"Large black notehead"', b'"\\udfff"'), "s", CATALOG)
        self.assertEqual(codes_of(result.diagnostics), ["invalid-unicode"])
        result = ir.read(golden.replace(b'"Large black notehead"', b'"\\ud834\\udd1e"'), "s", CATALOG)
        self.assertTrue(result.ok)
        self.assertEqual(result.ir.metadata.glyphs.optional["noteheadBlackLarge"].description, "\U0001D11E")


# --------------------------------------------------------------------------- 2.4 audit fixes

class AtomicWriteTest(TempDirTest):
    def test_writes_and_replaces(self):
        out = self.tmp / "o.json"
        build.write_atomic(out, b"one")
        build.write_atomic(out, b"two")
        self.assertEqual(out.read_bytes(), b"two")
        self.assertEqual(self.listing(), ["o.json"])

    def test_predictable_temporary_names_are_not_followed(self):
        if not can_symlink(self.tmp):
            self.skipTest("symbolic links not permitted on this system")
        victim = self.tmp / "victim"
        victim.write_bytes(b"keep")
        os.symlink(victim, self.tmp / "o.json.tmp")   # the old, predictable temporary name
        build.write_atomic(self.tmp / "o.json", b"new")
        self.assertEqual(victim.read_bytes(), b"keep")
        self.assertEqual((self.tmp / "o.json").read_bytes(), b"new")

    def test_failure_leaves_nothing(self):
        (self.tmp / "dir").mkdir()
        (self.tmp / "dir" / "inner").write_bytes(b"x")
        with self.assertRaises(DataError) as ctx:
            build.write_atomic(self.tmp / "dir", b"data")   # cannot replace a non-empty directory
        self.assertEqual(codes_of(ctx.exception), ["unwritable-output"])
        self.assertEqual(self.listing(), ["dir"])

    def test_protected_directory(self):
        with self.assertRaises(DataError) as ctx:
            build.write_atomic(self.tmp / "data" / "x", b"", protected=(self.tmp / "data",))
        self.assertEqual(codes_of(ctx.exception), ["unsafe-output"])


class GeneratorReaderCoherenceTest(TempDirTest):
    def test_no_unreadable_ir_is_written(self):
        # Accepted by the 02.02 parser (<= 65536 entries) but over the IR 1.0 limit of
        # 256 engraving defaults: refused before writing, with the reader's diagnostic.
        doc = json.loads(SYNTHETIC.read_text(encoding="utf-8"))
        doc["engravingDefaults"].update({f"extra{i}": 0.1 for i in range(300)})
        path = self.tmp / "many.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        font = build.font_ir_from_file(path, CATALOG)
        with self.assertRaises(DataError) as ctx:
            ir.serialize_checked(font, CATALOG)
        self.assertEqual(codes_of(ctx.exception), ["ir-field"])
        out = self.tmp / "out.json"
        env = {**os.environ, "PYTHONPATH": str(SRC)}
        result = subprocess.run([sys.executable, "-m", "smufl_core", "ir-font", "--file", str(path),
                                 "--out", str(out)], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertFalse(out.exists())

    def test_generated_irs_pass_the_reader(self):
        for font_id in ("bravura", "leland", "petaluma"):
            data = ir.serialize_checked(build.font_ir(build.FONT_MANIFEST, font_id, CATALOG), CATALOG)
            self.assertEqual(data, ir.serialize(build.font_ir(build.FONT_MANIFEST, font_id, CATALOG)))
        self.assertEqual(ir.serialize_checked(CATALOG), ir.serialize(CATALOG))


class ClassProvenanceTest(unittest.TestCase):
    def test_index_in_source_despite_repeated_members(self):
        glyphs = {n: {"codepoint": f"U+E00{i}", "description": n} for i, n in enumerate("abc")}
        classes = {"kx": ["a", "a", "b", "a", "c"]}
        ranges = {"r": {"description": "R", "range_start": "U+E000", "range_end": "U+E00F", "glyphs": ["a", "b", "c"]}}
        registry, diags = reg.build(glyphs, classes, ranges, "1.4")
        sources = {k: ir.Source(k, f"{k}.json", "0" * 64, 1) for k in ir.CATALOG_SOURCES}
        catalog = ir.CatalogIR(registry, sources, None, tuple(diags))
        catalog = ir.read(ir.serialize(catalog), "c").ir          # also after a round trip
        for member in "abc":
            where = catalog.provenance("classes", "kx", member).pointer
            index = int(where.rsplit("/", 1)[1])
            self.assertEqual(classes["kx"][index], member)
            self.assertEqual(classes["kx"].index(member), index)  # first occurrence


class FetcherTest(TempDirTest):
    def test_destination_must_stay_inside(self):
        dest = self.tmp.resolve()
        self.assertEqual(smufl_fetch.destination(dest, "a", "b.json"), dest / "a" / "b.json")
        for parts in (("..", "x"), ("a", "..", "..", "x")):
            with self.assertRaises(smufl_fetch.FetchError):
                smufl_fetch.destination(dest, *parts)

    def test_refuses_pinned_data_directory(self):
        for dest in (ROOT / "data", ROOT / "data" / "smufl"):
            self.assertEqual(smufl_fetch.main(["--dest", str(dest)]), 2)

    def test_failed_download_leaves_nothing(self):
        if shutil.which("curl") is None:
            self.skipTest("curl not available")
        target = self.tmp / "sub" / "x.json"
        with self.assertRaises(smufl_fetch.FetchError):     # refused by curl before any network
            smufl_fetch.download("http://example.invalid/x.json", target, 10)
        self.assertEqual(self.listing(self.tmp / "sub"), [])


if __name__ == "__main__":
    unittest.main()
