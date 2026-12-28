"""Composites, lines, ligatures, the catalogue and the support matrix (task 08.03).

The fonts of the LilyPond tests are synthetic: every glyph is a rectangle of a size of its own,
so that which glyphs are printed, how many and where is known exactly. The specialist corpus is
checked with the pinned fonts by tools/specialist_check.py.
"""

import copy
import json
import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import adapter_check as tool  # noqa: E402
import specialist_check as check  # noqa: E402
import smufl_coverage  # noqa: E402
import test_font_discovery as discovery  # noqa: E402
import test_glyphs as glyphs  # noqa: E402
from smufl_core import (adaptermap, build as b, catalogue, fontcache as fc, mapping as mp,  # noqa: E402
                        profile, sexpr, variantsfile)

FAMILY = "Compositeprobe"
# rectangles in staff spaces, multiples of 0.004
SHAPES = {
    "gClef": (0, -2.5, 2.5, 4), "gClefChange": (0, -2, 2, 3.2), "noteheadBlack": (0, -0.5, 1.2, 0.5),
    "noteheadHalf": (0, -0.5, 1.2, 0.5), "noteheadWhole": (0, -0.5, 1.6, 0.5),
    "noteheadDoubleWhole": (0, -0.6, 2, 0.6),
    "wiggleArpeggiatoUp": (0, -0.2, 1, 0.2), "wiggleArpeggiatoDown": (0, -0.2, 1, 0.2),
    "wiggleArpeggiatoUpArrow": (0, -0.4, 1.2, 0.4), "wiggleArpeggiatoDownArrow": (0, -0.4, 1.2, 0.4),
    "wiggleTrill": (0, -0.2, 0.8, 0.2), "ornamentTrill": (0, 0, 2, 1.2),
    "keyboardPedalPed": (0, 0, 4, 2), "keyboardPedalUp": (0, 0, 1.6, 1.6),
    "repeat1Bar": (0, -1, 2, 1), "repeat2Bars": (0, -1, 3, 1),
    "bracketTop": (0, 0, 1.2, 0.8), "bracketBottom": (0, -0.8, 1.2, 0),
    "accidentalParensLeft": (0, -0.8, 0.4, 0.8), "accidentalParensRight": (0, -0.8, 0.4, 0.8),
}
OWN = {"houseJoined": (0xF400, (0, -1, 3, 1))}
LIGATURES = {"houseJoined": ("gClef", "noteheadBlack")}

# name: (score, {grob: glyphs that it prints})
SCORES = {
    "arpeggio": (r"""{ <c' e' g' c''>1\arpeggio \arpeggioArrowUp <c' e' g' c''>1\arpeggio
                      \arpeggioArrowDown <c' e' g' c''>1\arpeggio }""",
                 {"Arpeggio": ("wiggleArpeggiatoDown", "wiggleArpeggiatoDownArrow", "wiggleArpeggiatoUp",
                               "wiggleArpeggiatoUpArrow")}),
    "trill": (r"""{ c''1\startTrillSpan d'' e''\stopTrillSpan }""",
              {"TrillSpanner": ("ornamentTrill", "wiggleTrill")}),
    "lines": (r"""{ \override Glissando.style = #'trill c'2\glissando c''
                    \override TextSpanner.style = #'trill c'2\startTextSpan c''\stopTextSpan }""",
              {"Glissando": ("wiggleTrill",), "TextSpanner": ("wiggleTrill",)}),
    "pedal": (r"""{ c''1\sustainOn c''\sustainOff }""",
              {"SustainPedal": ("keyboardPedalPed", "keyboardPedalUp")}),
    "percent": (r"""{ \repeat percent 2 { c''4 c'' c'' c'' } \repeat percent 2 { c''1 c'' } }""",
                {"PercentRepeat": ("repeat1Bar",), "DoublePercentRepeat": ("repeat2Bars",)}),
    "bracket": (r"""\new StaffGroup << \new Staff { c''1 } \new Staff { c''1 } >>""",
                {"SystemStartBracket": ("bracketBottom", "bracketTop")}),
    "parentheses": (r"""{ c''4 \parenthesize c'' c''2 }""",
                    {"Parentheses": ("accidentalParensLeft", "accidentalParensRight")}),
    "longa": (r"""{ \cadenzaOn g'\longa c''\longa }""", {"NoteHead": ("noteheadDoubleWhole",)}),
}
PINNED = all((tool.OTF / f"{f}.otf").is_file() for f in tool.FONTS.values())
HAVE = all(tool.baseline.binary(v).exists() for v in tool.VERSIONS)


class MatrixTest(unittest.TestCase):
    """data/mapping/support-matrix.json and what tools/specialist_check.py makes of it."""

    @classmethod
    def setUpClass(cls):
        cls.matrix = check.load()
        cls.registry = b.load_registry()[0]

    def test_the_matrix_is_consistent(self):
        self.assertEqual(check.problems_of_the_matrix(self.matrix, self.registry), [])

    def test_the_document_is_what_the_tool_writes(self):
        self.assertEqual(check.DOCUMENT.read_bytes(), check.document())

    def test_the_row_of_common_notation_is_what_adapter_check_knows(self):
        row = next(r for r in self.matrix["rows"] if r["id"] == "common-notation")
        self.assertEqual(sorted(row["leftGrobs"]), sorted(tool.LEFT))
        printed = set().union(*(codes for codes, _legacy in tool.expected("bravura").values()))
        self.assertEqual([g for g in row["prints"] if self.registry.glyphs[g].codepoint not in printed], [])

    def test_a_matrix_that_says_too_much_is_caught(self):
        matrix = copy.deepcopy(self.matrix)
        row = next(r for r in matrix["rows"] if r["id"] == "shape-notes")
        row["mapping"], row["corpus"] = "full", ["noSuch.ly"]
        row["prints"] = ["noSuchGlyph"]
        matrix["rows"] = [r for r in matrix["rows"] if r["id"] != "figured-bass"]
        self.assertEqual(check.problems_of_the_matrix(matrix, self.registry), [
            "shape-notes: noSuchGlyph is not a glyph of SMuFL", "shape-notes: no file noSuch.ly",
            "shape-notes: mapping is full and it declares limits", "figured-bass.ly: in no row"])

    def test_moved_stems_want_head_styles_and_pinned_fonts(self):
        matrix = copy.deepcopy(self.matrix)
        row = next(r for r in matrix["rows"] if r["id"] == "shape-notes")
        row["movedStems"] = [{"fonts": ["noSuchFont"], "styles": ["fa"], "reason": "x"}]
        self.assertEqual(check.problems_of_the_matrix(matrix, self.registry),
                         ["shape-notes: movedStems wants head styles and pinned fonts"])

    @staticmethod
    def run_of(*printed, warnings=()):
        return tool.Run(0, printed, warnings, "")

    def test_what_differs_from_the_matrix_is_a_problem(self):
        font = Path("Bravura.otf")
        kept = tool.Printed("NoteHead", (), ("noteheads.s2triangle",), ())       # declared
        other = tool.Printed("NoteHead", (), ("noteheads.s2",), ())
        text = tool.Printed("TextScript", (), (), (("/text.otf", 0xE000, 1.0),))
        off = self.run_of(warnings=("of LilyPond",))
        self.assertEqual(check.problems_of_a_run(
            self.matrix, "percussion.ly", self.run_of(kept, warnings=("of LilyPond",)), off, font), [])
        lacking = "smufl: noteheads.s2: Leland does not have noteheadBlack; Emmentaler is used"
        self.assertEqual(check.problems_of_a_run(
            self.matrix, "percussion.ly", self.run_of(kept, other, warnings=(lacking,)), off, font), [])
        self.assertEqual(check.problems_of_a_run(
            self.matrix, "percussion.ly", self.run_of(other, text, warnings=("smufl: something else",)),
            off, font),
            ["warning: smufl: something else", "NoteHead: noteheads.s2 stays and is not declared",
             "TextScript: U+E000 from /text.otf"])

    def test_a_limit_not_observed_and_a_glyph_not_printed_are_problems(self):
        matrix = {"rows": [{"id": "row", "corpus": ["a.ly"], "prints": ["noteheadBlack"],
                            "limits": [{"grob": "SystemStartBrace", "emmentaler": ["brace*"]},
                                       {"grob": "Flag", "emmentaler": ["flags.u3"]}]}]}
        brace = tool.Printed("SystemStartBrace", (), ("brace177",), ())
        font = Path("Bravura.otf")
        runs = {"a.ly": self.run_of(brace)}
        self.assertEqual(check.problems_of_the_rows(matrix, "bravura", runs, font, self.registry),
                         ["row: the limit Flag: flags.u3 is not observed", "row: noteheadBlack is not printed"])
        head = tool.Printed("NoteHead", (), (), ((str(font.resolve()), 0xE0A4, 1.0),))
        runs = {"a.ly": self.run_of(brace, head)}
        self.assertEqual(check.problems_of_the_rows(matrix, "bravura", runs, font, self.registry),
                         ["row: the limit Flag: flags.u3 is not observed"])


class CatalogueTest(glyphs.FontsBase):
    """The catalogue of a font: glyph by glyph, how the adapter reaches it."""

    def report(self):
        _font, _profile, entry = glyphs.make_font(
            self, "composite", FAMILY, b"Cmp1", SHAPES, OWN, {"gClef": ["houseJoined"]}, ligatures=LIGATURES)
        catalog = self.catalog()
        table = mp.load(smufl_coverage.TABLE, catalog.registry)
        view = smufl_coverage.fontview.view(entry.font_ir)
        return catalogue.report(table, catalog.registry, entry.font_ir, view)

    def test_counts_and_rows(self):
        document = self.report()
        rows = {r["name"]: r for r in document["glyphs"]}
        self.assertEqual(document["counts"]["standard"], {"profile": len(SHAPES), "variants": 0, "none": 0})
        self.assertEqual(document["counts"]["own"], {"profile": 0, "variants": 1, "none": 0})
        self.assertEqual(document["counts"]["ligatures"], {"declared": 1, "printable": 1})
        self.assertEqual(rows["houseJoined"]["access"], "variants")
        self.assertEqual(rows["houseJoined"]["components"], list(LIGATURES["houseJoined"]))
        self.assertEqual(rows["houseJoined"]["alternateOf"], ["gClef"])
        self.assertEqual(rows["gClef"]["alternates"], ["houseJoined"])
        self.assertEqual(rows["gClef"]["lilypond"], ["clefs.G"])
        self.assertNotIn("lilypond", rows["houseJoined"])      # the mapping takes no glyph of a font
        self.assertEqual([r["codepoint"] for r in document["glyphs"]],
                         sorted(r["codepoint"] for r in document["glyphs"]))

    def test_the_same_font_gives_the_same_bytes(self):
        first = self.report()
        self.assertEqual(catalogue.dumps(first), catalogue.dumps(json.loads(catalogue.dumps(first))))
        self.assertIn(f"# Catalogue of {FAMILY}", catalogue.markdown(first))

    def test_the_versioned_catalogues_are_what_the_tool_writes(self):
        files = smufl_coverage.catalogues()
        self.assertEqual(sorted(files), sorted(p.name for p in smufl_coverage.CATALOGUES.iterdir()))
        for name, data in files.items():
            with self.subTest(name):
                self.assertEqual((smufl_coverage.CATALOGUES / name).read_bytes(), data)

    def test_the_variants_file_names_the_components(self):
        _font, _profile, entry = glyphs.make_font(
            self, "composite", FAMILY, b"Cmp1", SHAPES, OWN, {}, ligatures=LIGATURES)
        data = variantsfile.generate(entry, self.catalog())
        self.assertIsNone(variantsfile.check(data))
        self.assertIn(b'(ligatures\n  (houseJoined "gClef noteheadBlack"))', data)


class RecipeTest(unittest.TestCase):
    """The recipes of the composite heads in the table that the adapter reads."""

    def test_every_composite_of_an_element_is_exported(self):
        catalog = b.load_catalog()
        table = mp.load(smufl_coverage.TABLE, catalog.registry)
        written = adaptermap.OUTPUT.read_bytes()
        self.assertEqual(written, adaptermap.generate(table))
        schema = profile.load_schema(adaptermap.SCHEMA)
        forms = sexpr.read(written, schema.limits)
        rows = next(f for f in forms[1:] if f[0] == "elements")[1:]
        recipes = {r[0]: r for r in rows if any(x[0] == "recipe" for x in r[1:])}
        self.assertEqual(len(recipes), 22)
        self.assertEqual({name[:9] for name in recipes}, {"noteheads"})


@unittest.skipUnless(HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1", "pinned LilyPond binaries not in .cache")
class LilyPondTest(discovery.Base):
    def setUp(self):
        super().setUp()
        self.font, self.profile, _entry = glyphs.make_font(
            self, "composite", FAMILY, b"Cmp1", SHAPES, OWN, {}, ligatures=LIGATURES)

    def codes(self, *names):
        registry = self.catalog().registry
        return {registry.glyphs[n].codepoint for n in names}

    def head(self, before="", on=True, profile_file=None, font=None):
        text = tool.settings(on=False) + before
        text += (f"\\smuflLoad {tool.scheme_string(font or self.font)} "
                 f"{tool.scheme_string(profile_file or self.profile)}\n")
        if on:
            text += "\\layout { \\context { \\Score \\smuflOn } }\n"
        return text + "\\layout { \\context { \\Staff \\omit TimeSignature } \\context { \\Score \\omit BarNumber } }\n"

    def run_all(self, sources, head=None, args=()):
        head = self.head() if head is None else head
        jobs = [(v, n) for v in tool.VERSIONS for n in sources]

        def one(job):
            version, name = job
            out = self.tmp / "runs" / str(len(list(self.tmp.glob("runs/*")))) / version / name
            out.mkdir(parents=True, exist_ok=True)
            source = out / "score.ly"
            source.write_text('\\version "2.26.0"\n' + sources[name], encoding="utf-8")
            return tool.compile_(version, [source], out, head, args=args), out

        with ThreadPoolExecutor(max_workers=2) as pool:
            return dict(zip(jobs, pool.map(one, jobs)))

    def quiet(self, run):
        self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)

    @staticmethod
    def of(run, grob):
        """Codepoints and Emmentaler names of the grobs ``grob`` of a run."""
        mine = [p for p in run.printed if p.grob == grob]
        return ({c for p in mine for _f, c, _e in p.smufl}, {n for p in mine for n in p.emmentaler})

    def test_composites_print_the_glyphs_of_the_font(self):
        runs = self.run_all({name: source for name, (source, _want) in SCORES.items()})
        for (version, name), (run, _out) in runs.items():
            with self.subTest(version=version, score=name):
                self.quiet(run)
                for grob, names in SCORES[name][1].items():
                    self.assertEqual(self.of(run, grob), (self.codes(*names), set()), grob)

    def test_places_are_those_of_lilypond(self):
        sources = {n: SCORES[n][0] for n in ("arpeggio", "lines", "percent", "longa", "bracket")}
        ours = self.run_all(sources)
        # the same heads and spacing, the sign itself left to LilyPond
        left = " ".join(f"\\override {g}.smufl-font = ##f" for g in
                        ("Arpeggio", "Glissando", "TextSpanner", "PercentRepeat", "DoublePercentRepeat",
                         "SystemStartBracket"))
        theirs = self.run_all(sources, self.head() + f"\\layout {{ \\context {{ \\Score {left} }} }}\n")

        def boxes(run, grob):
            return [p.extents for p in run.printed if p.grob == grob and p.extents[0] <= p.extents[2]]

        for version in tool.VERSIONS:
            with self.subTest(version=version):
                run, old = ours[version, "arpeggio"][0], theirs[version, "arpeggio"][0]
                # from the lowest head, four segments of one space for heads 3.5 apart
                for new, was in zip(boxes(run, "Arpeggio"), boxes(old, "Arpeggio")):
                    self.assertAlmostEqual(new[1], was[1], places=2)
                    self.assertGreaterEqual(new[3] - new[1], 4 - 1e-3)
                    self.assertLess(new[3] - new[1], 5)
                run, old = ours[version, "lines"][0], theirs[version, "lines"][0]
                for grob in ("Glissando", "TextSpanner"):
                    self.assertEqual(len(boxes(run, grob)), len(boxes(old, grob)))
                    for new, was in zip(boxes(run, grob), boxes(old, grob)):
                        for a, w in zip(new, was):
                            self.assertAlmostEqual(a, w, places=2, msg=grob)
                run, old = ours[version, "percent"][0], theirs[version, "percent"][0]
                for grob in ("PercentRepeat", "DoublePercentRepeat"):
                    (new,), (was,) = boxes(run, grob), boxes(old, grob)
                    for axis in (0, 1):
                        self.assertAlmostEqual(new[axis] + new[axis + 2], was[axis] + was[axis + 2], places=2)
                run, old = ours[version, "bracket"][0], theirs[version, "bracket"][0]
                # LilyPond places a bracket by its line alone: wider tips do not move it
                (new,), (was,) = boxes(run, "SystemStartBracket"), boxes(old, "SystemStartBracket")
                for side in (0, 2):
                    self.assertAlmostEqual(new[side], was[side], places=3)
                for new, was in zip(boxes(run, "NoteHead"), boxes(old, "NoteHead")):
                    self.assertAlmostEqual(new[0], was[0], places=3)
                run = ours[version, "longa"][0]
                up, down = boxes(run, "NoteHead")
                for box in (up, down):
                    self.assertAlmostEqual(box[2] - box[0], 2, places=3)    # the stem is inside the head
                self.assertAlmostEqual(up[1], -0.6, places=3)               # g': stem up
                self.assertGreater(up[3], 1.5)
                self.assertAlmostEqual(down[3], 0.6, places=3)              # c'': stem down
                self.assertLess(down[1], -1.5)

    def test_a_font_without_a_glyph_keeps_the_whole_sign(self):
        shapes = {n: x for n, x in SHAPES.items() if n != "wiggleTrill"}
        font, profile_file, _entry = glyphs.make_font(self, "lacking", "Lackingprobe", b"Lck1", shapes, {}, {})
        sources = {n: SCORES[n][0] for n in ("trill", "lines")}
        runs = self.run_all(sources, self.head(profile_file=profile_file, font=font))
        warning = ("smufl: scripts.trill_element: Lackingprobe does not have wiggleTrill; Emmentaler is used",)
        for (version, name), (run, _out) in runs.items():
            with self.subTest(version=version, score=name):
                self.assertEqual((run.exit_code, run.warnings), (0, warning), run.log)
                if name == "trill":         # never "tr" of one font before the line of another
                    self.assertEqual(self.of(run, "TrillSpanner"),
                                     (set(), {"scripts.trill", "scripts.trill_element"}))
                else:
                    self.assertEqual(self.of(run, "Glissando"), (set(), {"scripts.trill_element"}))

    def test_the_drawing_that_the_score_changed_is_kept(self):
        sources = {"percent": r"""{ \override PercentRepeat.thickness = 1
                                    \repeat percent 2 { c''4 c'' c'' c'' } }""",
                   "arpeggio": r"""{ \arpeggioBracket <c' e' g'>1\arpeggio }""",
                   "lines": r"""{ \override Glissando.style = #'zigzag c'2\glissando c''
                                  c'2\glissando c'' }"""}
        for (version, name), (run, _out) in self.run_all(sources).items():
            with self.subTest(version=version, score=name):
                self.quiet(run)
                grob = {"percent": "PercentRepeat", "arpeggio": "Arpeggio", "lines": "Glissando"}[name]
                self.assertEqual(self.of(run, grob)[0], set())

    def test_ligatures_by_name(self):
        cases = {"joined": r"""\smuflLigature #'("gClef" "noteheadBlack")""",
                 "apart": r"""\smuflLigature #'("noteheadBlack" "gClef")""",
                 "gone": r"""\smuflLigature #'("gClef" "noSuchGlyph")"""}
        head = tool.settings(on=False)
        head += f"\\smuflLoad {tool.scheme_string(self.font)} {tool.scheme_string(self.profile)}\n"
        runs = self.run_all({"a": glyphs.LilyPondTest.probes(cases)}, head + glyphs.PROBE)
        gclef, black = (f"composite:{c:x}" for c in (min(self.codes("gClef")), min(self.codes("noteheadBlack"))))
        for (version, _), (run, _out) in runs.items():
            with self.subTest(version=version):
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(len(run.warnings), 1, run.warnings)
                self.assertIn("noSuchGlyph", run.warnings[0])
                found = glyphs.said(run.log)
                self.assertEqual(found["joined"][1], ("composite:f400",))
                self.assertEqual(found["apart"][1], (black, gclef))
                self.assertAlmostEqual(found["apart"][0][2], 1.2 + 2.5, places=3)    # by their advances
                self.assertEqual(found["gone"][1], ())

    def test_svg_backend_draws_the_outlines(self):
        source = "\n".join(SCORES[n][0] for n in ("arpeggio", "trill", "lines", "pedal", "longa"))
        for (version, _), (run, out) in self.run_all({"a": source}, args=("--svg",)).items():
            with self.subTest(version=version):
                self.quiet(run)
                for page in out.glob("*.svg"):
                    self.assertNotRegex(page.read_text(encoding="utf-8"), "[\ue000-\uf8ff]")

    def test_the_new_code_compiles_without_messages(self):
        head = self.head("#(set! smufl::compile-warnings 1)\n")
        source = SCORES["arpeggio"][0] + SCORES["lines"][0]
        for (version, _), (run, _out) in self.run_all({"a": source}, head).items():
            with self.subTest(version=version):
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertNotIn(";;;", run.log)


@unittest.skipUnless(HAVE and PINNED, "pinned LilyPond binaries or fonts not in .cache")
class ExampleTest(discovery.Base):
    def test_composites_example(self):
        font, _profile = tool.write_profile("bravura", self.tmp)
        catalog = self.catalog()
        entry = fc.FontCache(catalog).load(font, ROOT / "data" / "fonts" / "bravura" / "bravura_metadata.json")
        self.put("bravura.variants.scm", variantsfile.generate(entry, catalog))
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                out = self.tmp / version
                run = tool.compile_(version, [ROOT / "examples" / "composites.ly"], out, None,
                                    args=("-I", str(ROOT / "adapter" / "ly"), "-I", str(font.parent),
                                          "-I", str(self.tmp)))
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                self.assertTrue((out / "composites.pdf").is_file())


@unittest.skipUnless(HAVE and PINNED, "pinned LilyPond binaries or fonts not in .cache")
class CorpusTest(unittest.TestCase):
    def test_the_specialist_corpus_is_what_the_matrix_says(self):
        self.assertEqual(check.check(sorted(tool.FONTS)), 0)


if __name__ == "__main__":
    unittest.main()
