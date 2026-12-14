"""Checks for the task 01.01 baseline. Run: python3 -m unittest discover -s tests -v"""

import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("baseline", ROOT / "tools" / "baseline.py")
baseline = importlib.util.module_from_spec(spec)
spec.loader.exec_module(baseline)

HAVE_BINARIES = all(baseline.binary(v).exists() for v in baseline.pins())
NO_BINARIES = "pinned binaries missing: run `python3 tools/baseline.py fetch`"
# Set in the CI job that fetches the binaries: there a missing binary is a
# failure, not a skip (GATE-02).
REQUIRE_BINARIES = os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1"


def cli(*args):
    return subprocess.run([sys.executable, str(ROOT / "tools" / "baseline.py"), *args],
                          capture_output=True, text=True)


class RecordedBaseline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = baseline.load(baseline.MANIFEST)
        cls.corpus = sorted((baseline.BASELINE / "corpus").glob("*.ly"))

    def test_pins_are_exact(self):
        for release in baseline.pins().values():
            self.assertRegex(release["commit"], r"^[0-9a-f]{40}$")
            for package in release["packages"].values():
                self.assertRegex(package["sha256"], r"^[0-9a-f]{64}$")

    def test_manifest_matches_pins(self):
        self.assertEqual(set(self.manifest["builds"]), set(baseline.pins()))
        for version, build in self.manifest["builds"].items():
            release = baseline.pins()[version]
            self.assertEqual(build["commit"], release["commit"])
            self.assertIn(f"GNU LilyPond {version} ", build["versionBanner"])
            self.assertEqual(build["packageSha256"],
                             release["packages"][build["packagePlatform"]]["sha256"])

    def test_corpus_unchanged(self):
        self.assertEqual(self.manifest["corpus"],
                         {p.name: baseline.sha256(p) for p in self.corpus})

    def test_every_output_recorded_clean_and_intact(self):
        expected = {(p.name, f) for p in self.corpus for f in baseline.FORMATS}
        self.assertTrue(expected)
        for version, build in self.manifest["builds"].items():
            self.assertEqual({(r["source"], r["format"]) for r in build["runs"]}, expected)
            for record in build["runs"]:
                with self.subTest(version=version, file=record["file"]):
                    self.assertEqual(record["exitCode"], 0)
                    self.assertEqual(record["warnings"], 0)
                    path = (baseline.BASELINE / "output" / version
                            / record["format"] / record["file"])
                    self.assertEqual(baseline.sha256(path), record["sha256"])
                    self.assertEqual(baseline.content_hash(path), record["contentSha256"])

    def test_no_personal_paths(self):
        for path in baseline.BASELINE.rglob("*"):
            if path.is_file():
                self.assertNotIn(str(Path.home()).encode(), path.read_bytes(), str(path))


class ContentHash(unittest.TestCase):
    def hash_of(self, page, date):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "x.pdf"
            path.write_bytes(b"%PDF\n/CreationDate " + date + b"\nstream\n"
                             + zlib.compress(page) + b"\nendstream\n")
            return baseline.content_hash(path)

    def test_ignores_metadata_but_not_page_content(self):
        self.assertEqual(self.hash_of(b"page", b"1"), self.hash_of(b"page", b"2"))
        self.assertNotEqual(self.hash_of(b"page", b"1"), self.hash_of(b"other", b"1"))


class Guards(unittest.TestCase):
    def test_render_refuses_to_overwrite(self):
        result = cli("render")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--force", result.stderr)


@unittest.skipUnless(HAVE_BINARIES or REQUIRE_BINARIES, NO_BINARIES)
class LiveSmoke(unittest.TestCase):
    def test_rerender_matches_baseline(self):
        result = cli("verify")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("24 outputs compared, 0 problems", result.stdout)

    def test_broken_input_fails_and_changed_input_differs(self):
        for version in baseline.pins():
            with self.subTest(version=version), tempfile.TemporaryDirectory() as temp:
                temp = Path(temp)
                hashes = []
                for name, music in (("a", "c'4"), ("b", "d'4"), ("bad", "\\nosuch {")):
                    (temp / f"{name}.ly").write_text(
                        f'\\version "2.26.0"\n{{ {music} }}\n', encoding="utf-8")
                    result = baseline.run([str(baseline.binary(version)), "--svg",
                                           "-dno-point-and-click", f"{name}.ly"], cwd=temp)
                    if name == "bad":
                        self.assertNotEqual(result.returncode, 0)
                    else:
                        self.assertEqual(result.returncode, 0, result.stderr)
                        hashes.append(baseline.content_hash(temp / f"{name}.svg"))
                self.assertNotEqual(*hashes)


@unittest.skipUnless((baseline.CACHE / "src").is_dir(), "source clones not present")
class SourceClones(unittest.TestCase):
    def test_clones_are_at_pinned_commits(self):
        for version, release in baseline.pins().items():
            head = subprocess.run(
                ["git", "-C", str(baseline.CACHE / "src" / f"lilypond-{version}"),
                 "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
            self.assertEqual(head.stdout.strip(), release["commit"])


if __name__ == "__main__":
    unittest.main()
