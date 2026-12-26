"""What the engraving defaults do to a whole score, and what stays out of reach (task 07.03)."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import layout_check as tool  # noqa: E402
import test_adapter as adapter_tests  # noqa: E402
import test_engraving as engraving_tests  # noqa: E402
import test_font_discovery as discovery  # noqa: E402

DOCUMENT = ROOT / "docs" / "implementation" / "contract" / "07.03-integrazione.md"
BRAVURA = json.loads((ROOT / "data" / "fonts" / "bravura" / "bravura_metadata.json")
                     .read_text(encoding="utf-8"))["engravingDefaults"]


class ConsistencyTest(unittest.TestCase):
    def test_a_declared_pair_is_never_a_designed_one(self):
        self.assertEqual(set(tool.DECLARED) & set(tool.DESIGNED), set())

    def test_every_gap_has_its_case(self):
        names = [name for _ident, name, _what, _measure in tool.GAPS_FOUND]
        self.assertEqual(sorted(p.stem for p in tool.GAPS.glob("*.ly")), sorted(names))
        self.assertLessEqual(tool.NEEDS_FONT, set(names))

    def test_the_document_lists_the_gaps_and_the_tolerances(self):
        text = DOCUMENT.read_text(encoding="utf-8")
        for ident, name, _what, _measure in tool.GAPS_FOUND:
            with self.subTest(gap=ident):
                self.assertRegex(text, rf"\| {ident} \|.*\[{name}\]\(")
        for value in (f"{tool.COLUMN_SHIFT:g} spazio", f"{tool.STAFF_SHIFT:g} spazi",
                      f"{100 * tool.WIDTH_CHANGE:g} %"):
            self.assertIn(value.replace(".", ","), text)

    def test_the_document_gives_every_declared_pair_with_its_bound(self):
        rows = DOCUMENT.read_text(encoding="utf-8").splitlines()
        for pair, bound in tool.DECLARED.items():
            cell = f"| {bound:g} |".replace(".", ",")
            with self.subTest(pair=sorted(pair)):
                self.assertTrue([r for r in rows if cell in r and all(f"`{n}`" in r for n in pair)])


@unittest.skipUnless(engraving_tests.HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1",
                     "pinned LilyPond binaries not in .cache")
class LilyPondTest(discovery.Base):
    """With a synthetic font that carries the engravingDefaults of Bravura, so that no font has
    to be fetched: the glyphs it lacks stay Emmentaler, each with its warning."""

    make_font = adapter_tests.LilyPondTest.make_font

    def font(self):
        file, profile_file = self.make_font(defaults=BRAVURA)
        values = {k: float(v) for k, v in BRAVURA.items() if k in tool.engraving.MEASURES}
        return tool.Font("synthetic", file, profile_file, values)

    def test_every_gap_is_still_there(self):
        font = self.font()
        for version in tool.VERSIONS:
            for ident, name, _what, measure in tool.GAPS_FOUND:
                with self.subTest(version=version, gap=ident):
                    run = tool.gap_run(version, name, self.tmp / version / name,
                                       font if name in tool.NEEDS_FONT else None,
                                       engraving_tests.MISSING)
                    there, detail = measure(run)
                    self.assertTrue(there, detail)

    def test_the_comparison_score_within_the_tolerances(self):
        font = self.font()
        with tempfile.TemporaryDirectory() as tmp:
            runs = tool.compile_all([font], tool.VERSIONS, Path(tmp).resolve(),
                                    engraving_tests.MISSING)
            for version, _name, problems, report in tool.judge(runs, [font], tool.VERSIONS):
                with self.subTest(version=version):
                    self.assertEqual(problems, [], "\n".join(report))
            # the check sees sizes that were not applied
            for version in tool.VERSIONS:
                runs[version, font.name, "font", "fixed"] = runs[version, font.name, "glyphs", "fixed"]
            for version, _name, problems, _report in tool.judge(runs, [font], tool.VERSIONS):
                with self.subTest(version=version, case="sizes not applied"):
                    self.assertTrue([p for p in problems if "expected" in p])


if __name__ == "__main__":
    unittest.main()
