"""The LilyPond adapter: its mapping, and what it prints with 2.26.0 and 2.27.6 (task 05.01)."""

import json
import os
import re
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import adapter_check as tool  # noqa: E402
import baseline  # noqa: E402
import test_font_discovery as discovery  # noqa: E402
import test_font_metrics as metrics_test  # noqa: E402
from smufl_core import adaptermap, build as b, fontcache as fc, mapping as mp, profile, sexpr  # noqa: E402

ADAPTER = ROOT / "adapter" / "ly" / "smufl"
SCHEMA = profile.load_schema(adaptermap.SCHEMA)
FAMILY = "Smuflprobe 5"         # a name that Pango would read as a size
# SMuFL name -> box in staff spaces: rectangles, so that extents are exact
SHAPES = {
    "noteheadBlack": (0, -0.5, 1.5, 0.5), "noteheadWhole": (0.2, -0.5, 2, 0.5),
    "gClef": (0, -2.5, 2.5, 4), "fClefChange": (0, -2, 1.75, 1),
    # LilyPond also draws the clefs of the other side of a line break, which it does not print
    "gClefChange": (0, -1.5, 1.5, 2.5), "fClef": (0, -2.5, 2.5, 1), "timeSigCommon": (0, -1, 1.5, 1),
    "restHalf": (0, 0, 1, 0.5), "restQuarter": (0, -1.5, 1, 1.5),
    "accidentalSharp": (0, -1.25, 1, 1.25),
    "augmentationDot": (0, -0.25, 0.5, 0.25), "flag8thUp": (0, -3, 1, 0), "restWhole": (0, -0.5, 1, 0),
    "timeSig1": (0, -1, 1, 1), "timeSig2": (0, -1, 1.5, 1), "timeSig8": (0, -1, 1.75, 1),
    "articAccentAbove": (0, 0, 1.25, 1), "dynamicMezzo": (0, 0, 2, 1), "dynamicForte": (-0.5, -0.5, 1, 2)}


def table():
    return mp.load(ROOT / "data" / "mapping" / "lilypond-smufl.json", b.load_registry()[0])


class MappingTest(unittest.TestCase):
    """mapping.smufl.scm says what the table of the core says, and nothing else."""

    @classmethod
    def setUpClass(cls):
        cls.table = table()
        cls.data = adaptermap.OUTPUT.read_bytes()
        cls.elements = {e[0]: {str(f[0]): f[1:] for f in e[1:]}
                        for e in sexpr.read(cls.data, SCHEMA.limits)[-1][1:]}

    def test_versioned_file_is_what_the_generator_writes(self):
        self.assertEqual(self.data, adaptermap.generate(self.table))
        self.assertIsNone(profile.check(self.data, SCHEMA))

    def test_every_element_with_its_status_and_no_codepoint(self):
        self.assertEqual({n: f["status"][0] for n, f in self.elements.items()},
                         {r["name"]: r["status"] for r in self.table.elements})
        self.assertTrue(self.data.isascii())
        self.assertNotRegex(self.data.decode(), r"U\+|0x|\b5[789]\d{3}\b|\b6[0-3]\d{3}\b")

    def test_cases_give_the_answers_of_the_core(self):
        def parse(facet, text):
            return int(text) if facet in ("duration", "staffLines") else \
                7.5 if facet == "targetHeight" else text
        checked = 0
        for name, fields in self.elements.items():
            for case in fields.get("cases", []):
                _key, glyph, *parts = case
                parts = {str(p[0]): p[1:] for p in parts}
                when = {str(f[0]): [v[0] for v in f[1:]] for f in parts.get("when", [])}
                for i in range(max(map(len, when.values()), default=1)):
                    context = {f: parse(f, v[min(i, len(v) - 1)]) for f, v in when.items()}
                    found = self.table.lookup(name, context, allow_substitutes=True)
                    self.assertEqual(found.outcome, "target", (name, context))
                    target = found.target
                    self.assertEqual(target.glyph, glyph)
                    self.assertEqual("target-height" if "fit" in parts else parts.get("scale", [1])[0], target.scale)
                    self.assertEqual(parts.get("rotate", [0])[0], target.rotate)
                    self.assertEqual(tuple(c[0] for c in parts.get("consumes", [])), target.consumes)
                    self.assertEqual(parts.get("loss", [None])[0], found.loss)
                    checked += 1
            if fields["status"][0] in ("exact", "contextual", "fallback"):
                self.assertIn("cases", fields, name)
            else:
                self.assertNotIn("cases", fields, name)
        self.assertGreater(checked, 600)

    def test_schema_refuses_what_is_not_a_mapping(self):
        def verdict(old, new):
            text = self.data.decode()
            self.assertIn(old, text)
            return profile.check(text.replace(old, new, 1).encode(), SCHEMA)
        self.assertEqual(verdict("(smufl-mapping", "(smufl-profile"), ("wrong-root", ""))
        self.assertEqual(verdict('("noteheads.s0" ', "(noteheads "), ("not-an-entry", "elements"))
        self.assertEqual(verdict('("noteheads.s0" ', '("noteheads.s1" '),
                         ("duplicate-entry", "elements/noteheads.s1"))
        self.assertEqual(verdict("(status exact)", "(status good)")[0], "bad-value")
        self.assertEqual(profile.check(self.data, profile.load_schema()), ("wrong-root", ""))


class SafetyTest(unittest.TestCase):
    def test_nothing_is_evaluated_written_or_run(self):
        for path in (ADAPTER / "adapter.scm", ADAPTER / "smufl.ily"):
            code = "\n".join(re.sub(r"(;|%%).*", "", x) for x in path.read_text(encoding="ascii").splitlines())
            for word in ("eval", "system*", "(system ", "open-pipe", "open-output", "call-with-output-file",
                         "delete-file", "ly:gulp", "primitive-load", "set-default", "getenv"):
                if word == "(system ":                  # the module of the compiler
                    code = code.replace("(@ (system base compile) compile)", "")
                self.assertNotIn(word, code, path.name)
        # `read` and `compile` only see the two files of the adapter itself
        text = (ADAPTER / "smufl.ily").read_text(encoding="ascii")
        self.assertEqual(re.findall(r'\(forms "([^"]+)"\)', text), ["profile.scm", "adapter.scm"])


HAVE = all(baseline.binary(v).exists() for v in tool.VERSIONS)
PINNED = all((tool.OTF / f"{f}.otf").is_file() for f in tool.FONTS.values())


@unittest.skipUnless(HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1", "pinned LilyPond binaries not in .cache")
class LilyPondTest(discovery.Base):
    def setUp(self):
        super().setUp()
        self.font, self.profile = self.make_font()

    def make_font(self, family=FAMILY, folder="font", shapes=None):
        shapes = shapes or SHAPES
        registry = self.catalog().registry
        boxes = [[round(v * 250) for v in box] for box in shapes.values()]
        data = metrics_test.font([metrics_test.rectangle(*x) for x in boxes], [0, *(x[2] for x in boxes)],
                                 family=family, bearings=[0, *(x[0] for x in boxes)],
                                 cmap={registry.glyphs[n].codepoint: i for i, n in enumerate(shapes, 1)})
        font = self.put(f"{folder}/font.otf", data)
        meta = self.put(f"{folder}/meta.json", json.dumps({
            "fontName": family, "fontVersion": 1.0,
            "glyphBBoxes": {n: {"bBoxSW": x[:2], "bBoxNE": x[2:]} for n, x in shapes.items()},
            "glyphsWithAnchors": {"flag8thUp": {"stemUpNW": [0, -0.25]}}}).encode())
        entry = fc.FontCache(self.catalog()).load(font, meta)
        return font, self.put(f"{folder}/font.smufl.scm", profile.generate(entry, self.catalog()))

    def head(self, font=None, profile_file=None):
        return tool.settings(font or self.font, profile_file or self.profile, on=False)

    def run_all(self, sources, settings=None, args=()):
        """``{(version, name): (Run, output directory)}`` of ``{name: text}``, two at a time."""
        jobs = [(v, n) for v in tool.VERSIONS for n in sources]

        def one(job):
            version, name = job
            out = self.tmp / version / name
            out.mkdir(parents=True)
            source = out / "score.ly"
            source.write_text('\\version "2.26.0"\n' + sources[name], encoding="utf-8")
            return tool.compile_(version, [source], out, settings, args=args), out

        with ThreadPoolExecutor(max_workers=2) as pool:
            return dict(zip(jobs, pool.map(one, jobs)))

    def printed(self, run, grob):
        return [p for p in run.printed if p.grob == grob]

    def test_glyphs_come_from_the_chosen_font(self):
        music = (r"\layout { \context { \Score \smuflOn } } "
                 r"{ \key g \major \time 12/8 c''4.-> \mf fis'!8 g'1 | r1 c'4 c'4 | r1 c'2 | c'2 c'1 | \clef bass c1. | \tiny c4. }")
        registry = self.catalog().registry
        names = {registry.glyphs[n].codepoint: n for n in SHAPES}
        for (version, _), (run, out) in self.run_all({"a": self.head() + music}).items():
            with self.subTest(version=version):
                self.assertEqual(run.exit_code, 0, run.log)
                # this font lacks the head of c'2, printed twice: one warning, and Emmentaler
                self.assertEqual(run.warnings, (
                    f"smufl: noteheads.s1: {FAMILY} does not have noteheadHalf; Emmentaler is used",))
                got = {}
                for p in run.printed:
                    for file, code, _em in p.smufl:
                        if 0xE000 <= code <= 0xF8FF:
                            self.assertEqual(Path(file), self.font.resolve())
                            got.setdefault(p.grob, set()).add(names[code])
                self.assertEqual(got, {
                    "NoteHead": {"noteheadBlack", "noteheadWhole"}, "Clef": {"gClef", "fClefChange"},
                    "KeySignature": {"accidentalSharp"}, "Accidental": {"accidentalSharp"},
                    "TimeSignature": {"timeSig1", "timeSig2", "timeSig8"}, "Dots": {"augmentationDot"},
                    "Flag": {"flag8thUp"}, "Rest": {"restWhole"}, "Script": {"articAccentAbove"},
                    "DynamicText": {"dynamicMezzo", "dynamicForte"}})
                self.assertEqual({n for p in run.printed for n in p.emmentaler}, {"noteheads.s1"})
                self.assertIn("Test", tool.pdf_fonts(out / "score.pdf"))   # its CFF name
                self.extents(run)

    def extents(self, run):
        def near(got, want):
            for a, w in zip(got, want):
                self.assertAlmostEqual(a, w, places=3, msg=f"{got} != {want}")
        whole = next(p for p in self.printed(run, "NoteHead") if p.smufl and p.extents[2] > 1.9)
        near(whole.extents, SHAPES["noteheadWhole"])                    # origin kept
        small = min(self.printed(run, "NoteHead"), key=lambda p: p.extents[2])
        near(small.extents, [v * 2 ** (-2 / 6) for v in SHAPES["noteheadBlack"]])      # \tiny: -2
        near(self.printed(run, "Clef")[0].extents, SHAPES["gClef"])
        # digits one after the other by their advances, both rows on the same centre
        time = self.printed(run, "TimeSignature")[0]
        near(time.extents[1::2], (-2, 2))
        near([time.extents[2] - time.extents[0]], [2.5])
        # letters by their advances: m is 2 wide, f starts at -0.5 of its own origin
        dynamic = self.printed(run, "DynamicText")[0]
        near([dynamic.extents[2] - dynamic.extents[0]], [3])
        near(dynamic.extents[1::2], (-0.5, 2))
        # the flag starts at the left side of its stem, its anchor at the end of the stem
        flag = self.printed(run, "Flag")[0]
        stem = next(p for p in self.printed(run, "Stem") if p.extents[2] > p.extents[0])
        near([flag.extents[0]], [stem.extents[0] - stem.extents[2]])
        near([flag.extents[3]], [0.25 + 0.04])                          # half of the blot: 0.4 pt

    def test_staff_sizes(self):
        score = r"\score { { \time 12/8 c''4.\mf } \layout { #(layout-set-staff-size %d) \context { \Score \smuflOn } } }"
        found = self.run_all({
            "20": self.head() + "\n".join(score % n for n in (10, 20, 30)),
            # the size of the document, set before the font is loaded: units change with it
            "14": "#(set-global-staff-size 14)" + self.head() + "\n".join(score % n for n in (7, 14, 21))})
        for (version, name), (run, _out) in found.items():
            with self.subTest(version=version, document=name):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                for grob, box in (("NoteHead", 1.5), ("DynamicText", 3), ("TimeSignature", 2.5)):
                    widths = [p.extents[2] - p.extents[0] for p in self.printed(run, grob)]
                    for got, factor in zip(widths, (0.5, 1, 1.5), strict=True):
                        self.assertAlmostEqual(got, box * factor, places=2, msg=grob)

    def test_nothing_changes_unless_switched_on(self):
        music = r"{ \key g \major \time 12/8 c''4.-> \mf fis'!8 r4 r2. | \clef bass c1. }"
        head = tool.settings(self.font, self.profile, on=False, probe=False)
        include = tool.settings(on=False, probe=False)
        found = self.run_all({
            "plain": music, "included": include + music, "loaded": head + music,
            "undone": head + music.replace("{", r"{ \smuflOn \smuflOff ", 1),
            "nothing-loaded": include + music.replace("{", r"{ \smuflOn ", 1),
            "on": head + music.replace("{", r"{ \smuflOn ", 1)}, args=("--svg",))
        for version in tool.VERSIONS:
            svg = {}
            for (v, name), (run, out) in found.items():
                if v == version:
                    self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                    svg[name] = (out / "score.svg").read_bytes()
            for name in ("included", "loaded", "undone", "nothing-loaded"):
                self.assertEqual(svg[name], svg["plain"], f"{version} {name}")
            self.assertNotEqual(svg["on"], svg["plain"])

    def test_what_cannot_be_used_leaves_emmentaler(self):
        other, _ = self.make_font("Other", "other", dict(list(SHAPES.items())[:3]))
        self.put("bad.smufl.scm", self.profile.read_bytes().replace(b"(bbox 0 ", b"(bbox #.(exit) ", 1))
        music = r" { \smuflOn c''4. d'8 }"
        load = '\\smuflLoad "{}" "{}"'.format
        include = tool.settings(on=False)
        found = self.run_all({
            "no font": include + load("nowhere.otf", self.profile) + music,
            "no profile": include + load(self.font, "nowhere.scm") + music,
            "bad profile": include + load(self.font, self.tmp / "bad.smufl.scm") + music,
            "other font": include + load(other, self.profile) + music,
            "directory": include + load(self.tmp, self.profile) + music})
        for (version, name), (run, _out) in found.items():
            with self.subTest(version=version, case=name):
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(len(run.warnings), 1, run.log)
                self.assertRegex(run.warnings[0], {
                    "no font": "font file not found: nowhere.otf", "no profile": "profile not found",
                    "bad profile": "invalid profile .*: bad-character at",
                    "other font": "is not the font file described by",
                    "directory": "font file not found"}[name])
                self.assertIn("the score stays in Emmentaler", run.warnings[0])
                self.assertEqual([p for p in run.printed if p.smufl], [])
                self.assertTrue(self.printed(run, "NoteHead")[0].emmentaler)

    def test_a_font_that_lilypond_forgot_is_not_replaced_in_silence(self):
        text = self.head() + r"#(set-global-staff-size 18) { \smuflOn c''4. d'8 }"
        for (version, _), (run, _out) in self.run_all({"a": text}).items():
            with self.subTest(version=version):
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(len(run.warnings), 1, run.log)
                self.assertRegex(run.warnings[0], f"LilyPond took {FAMILY} from .*, not from .*font.otf")
                self.assertEqual([p for p in run.printed if p.smufl], [])

    def test_a_substitute_with_a_loss_is_not_taken(self):
        shapes = {**SHAPES, "mensuralCclef": (0, -1, 1, 1), "mensuralProlation1": (0, -1, 1, 1)}
        font, path = self.make_font("Old", "old", shapes)
        text = self.head(font, path) + r"""{ \smuflOn \clef "mensural-c3" c'4 }"""
        for (version, _), (run, _out) in self.run_all({"a": text}).items():
            with self.subTest(version=version):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                self.assertEqual({n for p in self.printed(run, "Clef") for n in p.emmentaler}, {"clefs.mensural.c"})
                self.assertTrue(self.printed(run, "NoteHead")[0].smufl)

    def test_the_user_comes_first(self):
        text = self.head() + r"""{ \smuflOn c''4
          \once \override NoteHead.stencil = ##f c''4
          \once \override NoteHead.stencil = #(ly:make-stencil '() '(0 . 7) '(0 . 1)) c''4
          \once \override NoteHead.color = #red c''4 }"""
        for (version, _), (run, _out) in self.run_all({"a": text}).items():
            with self.subTest(version=version):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                heads = self.printed(run, "NoteHead")
                self.assertEqual([len(p.smufl) for p in heads], [1, 0, 1])
                self.assertEqual(heads[1].extents[2], 7)

    @unittest.skipUnless(PINNED, "pinned fonts not in .cache")
    def test_essential_example(self):
        font, path = tool.write_profile("bravura", self.tmp)

        def one(version):
            out = self.tmp / f"example-{version}"
            return out, tool.compile_(version, [ROOT / "examples" / "essential.ly"], out, args=(
                "-I", str(ADAPTER.parent), "-I", str(font.parent), "-I", str(path.parent)))
        with ThreadPoolExecutor(max_workers=2) as pool:
            for out, run in pool.map(one, tool.VERSIONS):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                fonts = tool.pdf_fonts(out / "essential.pdf")
                self.assertIn("Bravura", fonts)
                self.assertTrue(any(f.startswith("Emmentaler") for f in fonts), fonts)

    @unittest.skipUnless(PINNED, "pinned fonts not in .cache")
    def test_essential_corpus_prints_what_the_core_resolves(self):
        self.assertEqual(tool.check(sorted(tool.FONTS)), 0)


if __name__ == "__main__":
    unittest.main()
