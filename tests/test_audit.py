"""Checks for the task 01.02 audit evidence."""

import importlib.util
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


callgraph = load("callgraph", "tools/callgraph.py")
experiments = load("experiments", "experiments/01.02/run.py")
AUDIT = ROOT / "docs" / "implementation" / "audit"

# case -> (succeeds, SMuFL family expected in the PDF)
EXPECTED = {
    "bmusicfonts-datadir": (True, "BMusicFont"), "bmusicfonts-legacy": (False, None),
    "cosmufl-bravura": (True, "Bravura"), "ekmelily-bravura": (True, "Bravura"),
    "esmuflily-bravura": (True, "Bravura"), "esmuflily-bravura-json": (True, "Bravura"),
    "esmuflily-ekmelos": (True, "Ekmelos"), "esmuflily-leland": (True, "Leland"),
    "esmuflily-petaluma": (True, "Petaluma"), "lilysmufl-nhthn": (True, "Bravura"),
    "lilysmufl-openlilylib": (True, "Bravura"), "lyp-smufl": (False, None),
    "native-begin-markup": (False, None), "native-emmentaler": (True, "Emmentaler"),
    "native-fonts-music-bravura": (False, None), "smufl-example": (False, None),
}


class Results(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = json.loads((ROOT / "experiments/01.02/results.json").read_text(encoding="utf-8"))

    def test_every_case_ran_on_both_versions(self):
        self.assertEqual({(r["case"], r["version"]) for r in self.results},
                         {(c, v) for c in EXPECTED for v in experiments.VERSIONS})
        self.assertEqual({p.stem for p in (ROOT / "experiments/01.02/cases").glob("*.ly")},
                         set(EXPECTED))

    def test_outcomes_match_what_the_audit_reports(self):
        for r in self.results:
            succeeds, family = EXPECTED[r["case"]]
            with self.subTest(case=r["case"], version=r["version"]):
                self.assertEqual(r["exitCode"] == 0, succeeds)
                if succeeds:
                    self.assertTrue(any(f.startswith(family) for f in r["embeddedFonts"]))

    def test_adapter_svg_does_not_embed_the_font(self):
        adapters = [r for r in self.results if r["case"] == "esmuflily-bravura"]
        for r in adapters:
            self.assertEqual(r["svg"]["fontFamilies"], ["Bravura"])
            self.assertFalse(r["svg"]["embedsFont"])

    def test_no_personal_paths(self):
        for base in ("experiments", "audit", "docs/implementation/audit"):
            for path in (ROOT / base).rglob("*"):
                if path.is_file() and "__pycache__" not in path.parts:
                    self.assertNotIn(str(Path.home()).encode(), path.read_bytes(), str(path))


class Documents(unittest.TestCase):
    def test_every_pinned_repository_is_documented(self):
        sources = json.loads((ROOT / "audit/sources.json").read_text(encoding="utf-8"))
        text = (AUDIT / "01.02-ecosystem.md").read_text(encoding="utf-8")
        for name, repo in sources["repositories"].items():
            with self.subTest(repository=name):
                self.assertIn(repo["commit"][:8], text)


@unittest.skipUnless(callgraph.SOURCES.is_dir(), "source clones not present")
class CallGraph(unittest.TestCase):
    def test_symbols_exist_and_table_is_current(self):
        for entry in callgraph.entries():
            for version in callgraph.VERSIONS:
                with self.subTest(entry=f"{entry['file']}:{entry['symbol']}", version=version):
                    self.assertIsNotNone(callgraph.line_of(version, entry))
        self.assertIn(callgraph.table(), (AUDIT / "01.02-lilypond-fonts.md").read_text(encoding="utf-8"))


@unittest.skipUnless(experiments.ECO.is_dir(), "audited repositories not present")
class PinnedSources(unittest.TestCase):
    def test_repositories_and_files_match_pins(self):
        experiments.check_repositories()
        for name, item in experiments.SOURCES["files"].items():
            path = experiments.FONTS / name
            if path.exists():
                self.assertEqual(experiments.sha256(path), item["sha256"], name)


if __name__ == "__main__":
    unittest.main()
