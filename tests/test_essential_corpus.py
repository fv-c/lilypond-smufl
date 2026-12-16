"""The essential corpus and what LilyPond asks for in it (GATE-03)."""

import hashlib
import json
import sys
import unittest
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import baseline  # noqa: E402
import corpus_requests as tool  # noqa: E402

# The only requests of the corpus that stay with Emmentaler, and why: SMuFL 1.4 declares no
# digits for multi-measure rests or voltas, and the full stop is text.
EXPECTED_FALLBACK = {
    **{(n, "multi-measure-rest-number"): "no-declared-case" for n in ("one", "two", "six", "nine")},
    **{(n, "volta-number"): "no-declared-case" for n in ("fattened.one", "fattened.two")},
    ("period", None): "no-smufl-equivalent"}
# Contract, section 6: what each area must contain at least.
MINIMUM = {
    "heads and stems": "noteheads.sM1 noteheads.s0 noteheads.s1 noteheads.s2 stems ledger-lines",
    "rests": "rests.M1 rests.0 rests.1 rests.2 rests.3 rests.4 rests.5 rests.6 rests.7 rests.0o "
             "rests.1o rests.M1o multi-measure-rest-bar",
    "accidentals": "accidentals.sharp accidentals.flat accidentals.natural accidentals.doublesharp "
                   "accidentals.flatflat accidentals.leftparen accidentals.rightparen",
    "clefs": "clefs.G clefs.F clefs.C clefs.percussion clefs.G_change clefs.F_change clefs.C_change",
    "time": "timesig.C44 timesig.C22 two three four five six seven eight nine one",
    "flags and beams": "beams stem-tremolo flags.u3 flags.u4 flags.u5 flags.u6 flags.u7 flags.d3 "
                       "flags.d4 flags.d5 flags.d6 flags.d7",
    "dots, scripts, dynamics": "dots.dot scripts.staccato scripts.sforzato scripts.tenuto "
                               "scripts.ufermata scripts.dfermata scripts.trill p m f s z r hairpins",
    "curves": "ties slurs",
    "system": "bar-lines brace system-start-bracket system-start-bar staff-lines",
    "sizes": "flags.ugrace"}


class RecordedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = tool.load_requests()
        cls.requests = cls.data["requests"]

    def test_inputs_are_the_recorded_files(self):
        files = {p.relative_to(ROOT).as_posix() for p in [*tool.CORPUS.glob("*.ly"), tool.PROBE]}
        self.assertEqual(files, set(self.data["inputs"]))
        for name, digest in self.data["inputs"].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)

    def test_minimum_content_of_the_contract(self):
        asked = {r["element"] for r in self.requests}
        for area, names in MINIMUM.items():
            self.assertEqual(set(names.split()) - asked, set(), area)
        roles = {r["context"].get("role") for r in self.requests if r["element"] == "dots.dot"}
        self.assertEqual(roles, {"augmentation", "repeat"})

    def test_same_requests_in_both_versions(self):
        for r in self.requests:
            self.assertEqual(set(r["count"]), {"2.26.0", "2.27.6"}, r["element"])

    def test_every_request_resolves_without_surprises(self):
        for font in ("bravura", "leland", "petaluma"):
            found, resolver = tool.resolve(font)
            self.assertEqual(len(found), len(self.requests))
            fallback = {(q["element"], q["context"].get("role")): r.reason
                        for q, r in found if r.is_fallback}
            self.assertEqual(fallback, EXPECTED_FALLBACK, font)
            self.assertEqual(resolver.notices, ())
            for q, r in found:
                self.assertTrue(r.uses_smufl or r.strategy == "geometric" or r.is_fallback)
                self.assertIsNone(r.loss)

    def test_strict_refuses_exactly_the_expected_requests(self):
        found, resolver = tool.resolve("bravura", "strict")
        refused = {(q["element"], q["context"].get("role")) for q, r in found if r.strategy == "none"}
        self.assertEqual(refused, set(EXPECTED_FALLBACK))
        self.assertEqual(len(resolver.errors), len(EXPECTED_FALLBACK))

    def test_sheet_shows_every_glyph_that_is_replaced(self):
        shown = {n.get("data-element"): set(n.get("data-targets").split()) for n in
                 ElementTree.parse(tool.SHEET).iter("{http://www.w3.org/2000/svg}g")}
        wanted = {}
        for q, r in tool.resolve("bravura")[0]:
            if r.uses_smufl and q["element"] not in ("brace", "system-start-bracket"):  # no one glyph
                wanted.setdefault(q["element"], set()).add(r.glyph)
        self.assertEqual(shown, wanted)


class ProbeTest(unittest.TestCase):
    """The reader of the probe refuses what it does not know instead of skipping it."""

    @classmethod
    def setUpClass(cls):
        cls.table = tool.mp.load(tool.TABLE, tool.b.load_registry()[0])

    def ask(self, text):
        return tool.requests(tool.parse(text), self.table)

    def test_records(self):
        self.assertEqual(
            self.ask('(Accidental ((glyph "emmentaler-20" "accidentals.sharp")) #f #f #f 1/2 3.0 1.0)'),
            [("Accidental", "accidentals.sharp", {"alterationTable": "standard"})])
        self.assertEqual(
            self.ask('(SystemStartBrace ((glyph "emmentaler-brace" "brace1")) -1 #f brace #f 13.0 2.0)'),
            [("SystemStartBrace", "brace", {"targetHeight": 6.5})])

    def test_unknown_things_fail(self):
        for text in ('(NewGrob ((glyph "e" "dots.dot")) #f #f #f #f 1.0 1.0)',
                     '(NewGrob ((draw polygon)) #f #f #f #f 1.0 1.0)',
                     '(Script ((glyph "e" "scripts.nope")) 1 #f #f #f 1.0 1.0)',
                     '(Script ((text-font "Serif")) 1 #f #f #f 1.0 1.0)',
                     '(Script () 1 #f #f #f 1.0 1.0)', "(Script", "(a) (b)", "(a))"):
            with self.subTest(text=text), self.assertRaises(tool.CorpusError):
                self.ask(text)


HAVE = all(baseline.binary(v).exists() for v in ("2.26.0", "2.27.6"))


class LiveTest(unittest.TestCase):
    @unittest.skipUnless(HAVE or baseline.os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1",
                         "pinned LilyPond binaries not in .cache")
    def test_recorded_requests_are_what_lilypond_asks(self):
        self.assertEqual(tool.OUTPUT.read_bytes(), tool.generate())

    def test_sheet_is_current(self):
        try:
            data = tool.sheet()
        except (tool.smufl_mapping.Unavailable, FileNotFoundError) as exc:
            self.skipTest(f"pinned fonts not in .cache: {exc}")
        self.assertEqual(tool.SHEET.read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
