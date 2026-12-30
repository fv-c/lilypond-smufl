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
import anchor_check as anchor  # noqa: E402
import collision_check as collision  # noqa: E402
import registration_check as registration  # noqa: E402
import baseline  # noqa: E402
import output_check as output  # noqa: E402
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
ANCHORS = {"flag8thUp": {"stemUpNW": [0, -0.25]}}
# for the attachment points (06.01): a half head and a 16th flag without anchors, a long flag
STEMMED = {**SHAPES, "noteheadHalf": (0, -0.5, 1.5, 0.5), "flag8thDown": (0, 0, 1, 4.5),
           "flag16thUp": (0, -3, 1, 0)}
STEM_ANCHORS = {"noteheadBlack": {"stemUpSE": [1.25, 0.25], "stemDownNW": [0.25, -0.25]},
                "flag8thUp": {"stemUpNW": [0, 0.5]}, "flag8thDown": {"stemDownSW": [0, -0.5]}}
# for the collisions (06.02): widths unlike Emmentaler's, ink left of the origin
ACCIDENTALS = {**SHAPES, "accidentalParensLeft": (-0.75, -1, -0.25, 1),
               "accidentalParensRight": (0.5, -1, 1, 1), "accidentalNatural": (-0.5, -1.5, 0.25, 1.5),
               "accidentalSharp": (-0.25, -1.25, 1.5, 1.25), "accidentalFlat": (-1.5, -0.75, -0.25, 1.75)}
# for the registration (06.03): a dynamic with an optical centre, scripts on rests and
# caesurae, the clefs of the tablature
REGISTERED = {**SHAPES, "dynamicPiano": (-0.25, -0.5, 1.5, 1), "fermataAbove": (0, 0, 2.5, 1.25),
              "caesura": (0, 0, 1.5, 2), "6stringTabClef": (0, -3, 2, 3),
              "4stringTabClef": (0, -2, 2, 2)}
OPTICAL = {"dynamicForte": {"opticalCenter": [0.75, 0]}, "dynamicPiano": {"opticalCenter": [1.25, 0]}}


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


class RegistrationRulesTest(unittest.TestCase):
    """What registration_check reports: a symbol of the font, and its place, apart."""

    @staticmethod
    def grob(name, key, x=0.0, y=0.0):
        glyph = registration.Glyph(key, 4.0, x, y)
        return registration.Grob(1, name, x, y, 0.0, 1.0, 0.0, (0.0, -1.0, 1.0, 1.0), (glyph,))

    def test_presence_and_position_are_told_apart(self):
        old = self.grob("Clef", "clefs.G")
        font = {0xE050: (2.5, {})}
        raised = self.grob("Clef", 0xE050, y=0.5)
        self.assertIsNone(registration.presence(raised, old))       # it is there ...
        self.assertEqual(registration.position(raised, old, font), [("origin y", 0.5)])   # ... not here
        kept = self.grob("Clef", "clefs.G")
        self.assertEqual(registration.presence(kept, old), "Emmentaler clefs.G")
        self.assertEqual(registration.position(kept, old, font), [])    # nothing of the font to place
        self.assertIsNone(registration.presence(kept, old, {"clefs.G"}))    # the font lacks it


class StemSidesTest(unittest.TestCase):
    """What tools/anchor_check.py makes of the side of its head on which a stem stands."""

    def test_a_moved_stem_must_be_declared_and_a_declared_one_must_move(self):
        plain = anchor.sides("SIDE\tmensural\t1\t0.5\nSIDE\tfa\t1\t0.95\nSIDE\t()\t-1\t0.05\n")
        self.assertEqual(plain, [("mensural", 1, "middle"), ("fa", 1, "right"), ("()", -1, "left")])
        got = [("mensural", 1, "right"), ("fa", 1, "left"), ("()", -1, "left")]
        self.assertEqual(anchor.side_problems(got, plain, {"fa"}),
                         ["mensural: stem up at the right, middle in Emmentaler, not declared"])
        self.assertEqual(anchor.side_problems(plain, plain, {"fa"}), ["fa: declared as moved, and it is not"])
        self.assertEqual(anchor.side_problems(got[:1], plain, set()), ["1 stems, 3 with Emmentaler"])

    def test_the_matrix_declares_no_mensural_stem(self):
        styles = {style for _font, style in anchor.declared_sides()}
        self.assertFalse(styles & {"mensural", "neomensural", "petrucci", "semipetrucci", "blackpetrucci"})


class SafetyTest(unittest.TestCase):
    def test_nothing_is_evaluated_written_or_run(self):
        for path in (ADAPTER / "adapter.scm", ADAPTER / "outlines.scm", ADAPTER / "units.scm",
                     ADAPTER / "engraving.scm", ADAPTER / "glyphs.scm", ADAPTER / "alterations.scm",
                     ADAPTER / "composite.scm", ADAPTER / "smufl.ily"):
            code = "\n".join(re.sub(r"(;|%%).*", "", x) for x in path.read_text(encoding="ascii").splitlines())
            for word in ("eval", "system*", "(system ", "open-pipe", "open-output", "call-with-output-file",
                         "delete-file", "ly:gulp", "primitive-load", "set-default", "getenv"):
                if word == "(system ":                  # the module of the compiler
                    code = code.replace("(@ (system base compile) compile)", "")
                self.assertNotIn(word, code, path.name)
        # `read` and `compile` only see the files of the adapter itself
        text = (ADAPTER / "smufl.ily").read_text(encoding="ascii")
        self.assertEqual(re.findall(r'\(forms "([^"]+)"\)', text),
                         ["profile.scm", "adapter.scm", "units.scm", "engraving.scm", "outlines.scm",
                          "glyphs.scm", "alterations.scm", "composite.scm"])


HAVE = all(baseline.binary(v).exists() for v in tool.VERSIONS)
PINNED = all((tool.OTF / f"{f}.otf").is_file() for f in tool.FONTS.values())


@unittest.skipUnless(HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1", "pinned LilyPond binaries not in .cache")
class LilyPondTest(discovery.Base):
    def setUp(self):
        super().setUp()
        self.font, self.profile = self.make_font()

    def make_font(self, family=FAMILY, folder="font", shapes=None, cff=b"Test", anchors=None, defaults=None):
        shapes = shapes or SHAPES
        registry = self.catalog().registry
        boxes = [[round(v * 250) for v in box] for box in shapes.values()]
        data = metrics_test.font([metrics_test.rectangle(*x) for x in boxes], [0, *(max(0, x[2]) for x in boxes)],
                                 family=family, bearings=[0, *(x[0] for x in boxes)],
                                 cmap={registry.glyphs[n].codepoint: i for i, n in enumerate(shapes, 1)})
        font = self.put(f"{folder}/font.otf", data.replace(b"Test", cff, 1))  # the CFF name, in the PDF
        meta = self.put(f"{folder}/meta.json", json.dumps({
            "fontName": family, "fontVersion": 1.0,
            "glyphBBoxes": {n: {"bBoxSW": x[:2], "bBoxNE": x[2:]} for n, x in shapes.items()},
            "glyphsWithAnchors": anchors or ANCHORS,
            **({"engravingDefaults": defaults} if defaults else {})}).encode())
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

    def test_the_code_of_the_adapter_compiles_without_messages(self):
        # for speed it is compiled with the analyses of Guile off (07.02): here they are on
        settings = (tool.settings(on=False, probe=False) + "#(set! smufl::compile-warnings 1)\n"
                    f"\\smuflLoad {tool.scheme_string(self.font)} {tool.scheme_string(self.profile)}\n")
        for name, args in (("pdf", ()), ("svg", ("--svg",))):     # svg compiles outlines.scm too
            for (version, _), (run, _out) in self.run_all({name: "{ c'4 }"}, settings, args).items():
                with self.subTest(version=version, output=name):
                    self.assertEqual(run.exit_code, 0, run.log)
                    self.assertNotIn(";;;", run.log)    # not always at the start of a line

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

    def stems(self, sources):
        """``{(version, name): (stems, anchor table)}`` with a font that has anchors;
        a source named ``plain ...`` is printed with Emmentaler."""
        font, path = self.make_font("Stemmed", "stemmed", STEMMED, anchors=STEM_ANCHORS)
        out = {}
        for version in tool.VERSIONS:
            for name, music in sources.items():
                folder = self.tmp / version / name
                folder.mkdir(parents=True)
                (folder / "score.ly").write_text('\\version "2.26.0"\n' + music, encoding="utf-8")
                with_font = () if name.startswith("plain") else (font, path)
                run = anchor.compile_(version, folder / "score.ly", folder, *with_font)
                self.assertEqual(run.returncode, 0, run.stderr)
                out[version, name] = anchor.stems(run.stdout), anchor.anchors(path)
        return out

    def test_stems_meet_the_anchors(self):
        # up, down, forced, chords with a second, cue size, grace, two voices, beam
        music = r"""{ \cadenzaOn \autoBeamOff f'4 f''4 f'8 f''8 \stemDown f'8 \stemUp f''8 \stemNeutral
          <f' g'>4 <d'' e'' a''>8 \override NoteHead.font-size = #-4 f'8 \revert NoteHead.font-size
          \grace f'8 g'4 \tiny a'8 \normalsize << { c''8 } \\ { a'8 } >> \autoBeamOn e'8[ f'8] }"""
        found = self.stems({"on": r"\layout { \context { \Score \smuflOn } } " + music,
                            "nested": r"\layout { \context { \Score \smuflOn } } " + music.replace(
                                "cadenzaOn", r"cadenzaOn \smuflStaffUse \smuflFont "
                                + f'"{self.tmp}/stemmed/font.otf" "{self.tmp}/stemmed/font.smufl.scm"'),
                            "plain": music})
        for version in tool.VERSIONS:
            stems, table = found[version, "on"]
            plain = found[version, "plain"][0]
            self.assertEqual(len(stems), len(plain))
            seen = set()
            for i, (stem, alone) in enumerate(zip(stems, plain)):
                for what, error in anchor.measure(stem, table):
                    seen.add((what, stem.direction))
                    self.assertLessEqual(error, anchor.TOLERANCE, (version, i, what))
                self.assertLessEqual(anchor.closer(stem, alone), anchor.TOLERANCE, (version, i))
            self.assertEqual(seen, {(w, d) for w in ("head x", "head y", "flag x", "flag y") for d in (1, -1)})
            # two levels of transformers lengthen a stem once
            for stem, again in zip(stems, found[version, "nested"][0], strict=True):
                self.assertAlmostEqual(stem.box.y1 - stem.box.y0, again.box.y1 - again.box.y0, places=3)

    def test_a_missing_anchor_has_a_declared_fallback(self):
        # no anchor for the half head: LilyPond's relative point on the box of the font
        music = r"{ \cadenzaOn f'2 f''2 \autoBeamOff f'16 }"
        found = self.stems({"on": r"\layout { \context { \Score \smuflOn } } " + music, "plain": music})
        for version in tool.VERSIONS:
            stems, table = found[version, "on"]
            for stem, alone in zip(stems[:2], found[version, "plain"][0][:2]):
                def relative(s):
                    head, up = s.heads[0], s.direction > 0
                    side, start = (s.box.x1, s.box.y0) if up else (s.box.x0 + 0.0, s.box.y1)
                    # half a stem: LilyPond brings the outer edge of the stem to the point
                    return ((side - head.x0) / (head.x1 - head.x0), (start - head.y0) / (head.y1 - head.y0))
                for got, want in zip(relative(stem), relative(alone)):
                    self.assertAlmostEqual(got, want, places=2, msg=version)
            # no anchor for the 16th flag: its origin at the end of the stem
            self.assertLessEqual(max(e for _, e in anchor.measure(stems[2], table)), anchor.TOLERANCE)

    def test_mensural_stems_stay_in_the_middle_of_the_head(self):
        # the anchors of SMuFL are the sides of a head, and a mensural stem stands in its
        # middle (GATE-08, ADR-0013); the same glyphs in a diamond style keep the anchors
        heads = ("noteheadDiamondHalf", "noteheadDiamondBlack", "mensuralNoteheadMinimaWhite",
                 "mensuralNoteheadSemiminimaWhite", "mensuralNoteheadSemibrevisBlack")
        font, path = self.make_font("Lozenges", "lozenges", {**SHAPES, **{n: (0, -0.5, 1, 0.5) for n in heads}},
                                    anchors={n: {"stemUpSE": [1, 0], "stemDownNW": [0, 0]} for n in heads})
        codes = {self.catalog().registry.glyphs[n].codepoint for n in heads}
        notes = "f'2 f''2 f'4 f''4 "
        styles = ("mensural", "neomensural", "petrucci", "semipetrucci", "blackpetrucci")
        sources = {
            "styles": r"\layout { \context { \Score \smuflOn } } { \cadenzaOn \autoBeamOff "
                      + "".join(rf"\override NoteHead.style = #'{s} {notes}" for s in (*styles, "diamond")) + "}",
            # the notation of the context chooses other glyphs for the same styles
            "staves": r"\layout { \context { \Score \smuflOn } } << "
                      + rf"\new MensuralStaff \new MensuralVoice {{ {notes}}} "
                      + rf"\new PetrucciStaff \new PetrucciVoice {{ {notes}}} >>"}
        for version in tool.VERSIONS:
            for name, music in sources.items():
                folder = self.tmp / version / name
                folder.mkdir(parents=True)
                (folder / "score.ly").write_text('\\version "2.26.0"\n' + music, encoding="utf-8")
                run = anchor.compile_(version, folder / "score.ly", folder, font, path)
                self.assertEqual(run.returncode, 0, run.stderr)
                stems = anchor.stems(run.stdout)
                self.assertEqual(len(stems), 24 if name == "styles" else 8, (version, name))
                for i, stem in enumerate(stems):
                    head = stem.heads[0]
                    self.assertIn(head.glyph.code, codes, (version, name, i))     # of the font
                    at = ((stem.box.x0 + stem.box.x1) / 2 - head.x0) / (head.x1 - head.x0)
                    if name == "styles" and i >= 20:      # diamond: the anchor, at a side
                        side = stem.box.x1 if stem.direction > 0 else stem.box.x0
                        self.assertAlmostEqual(side, head.x1 if stem.direction > 0 else head.x0,
                                               delta=anchor.TOLERANCE, msg=(version, i))
                    else:
                        self.assertAlmostEqual(at, 0.5, places=2, msg=(version, name, i))

    def test_an_anchor_on_the_other_side_of_the_head_is_not_followed(self):
        # mirrored anchors, as noteShapeTriangleLeftBlack of Petaluma has them: the flag
        # of an up stem at the left of its head would cover it (GATE-08)
        font, path = self.make_font("Mirrored", "mirrored", anchors={
            "noteheadBlack": {"stemUpSE": [0, 0], "stemDownNW": [1.5, 0]}})
        music = r"\layout { \context { \Score \smuflOn } } { \cadenzaOn f'4 f''4 }"
        for version in tool.VERSIONS:
            folder = self.tmp / version
            folder.mkdir()
            (folder / "score.ly").write_text('\\version "2.26.0"\n' + music, encoding="utf-8")
            run = anchor.compile_(version, folder / "score.ly", folder, font, path)
            self.assertEqual(run.returncode, 0, run.stderr)
            up, down = anchor.stems(run.stdout)
            self.assertAlmostEqual(up.box.x1, up.heads[0].x1, delta=anchor.TOLERANCE, msg=version)
            self.assertAlmostEqual(down.box.x0, down.heads[0].x0, delta=anchor.TOLERANCE, msg=version)

    def test_the_user_keeps_stems_and_attachments(self):
        head = r"\layout { \context { \Score \smuflOn } } "
        music = r"""{ \cadenzaOn \autoBeamOff %s f'8 }"""
        below = (r"\layout { \context { \Score \override %s } } "
                 + r"{ \cadenzaOn \autoBeamOff \smuflStaffUse \smuflFont "
                 + f'"{self.tmp}/stemmed/font.otf" "{self.tmp}/stemmed/font.smufl.scm"' + " f'8 }")
        found = self.stems({
            "on": head + music % "",
            # the user's value is of the score, the adapter's of the staff, which is nearer
            "length": below % r"Stem.length = 10",
            "attachment": below % r"NoteHead.stem-attachment = #'(0 . 0)",
            "stencil": head + music % r"\override NoteHead.stencil = #ly:text-interface::print "
                                      r"\override NoteHead.text = \markup x"})
        for version in tool.VERSIONS:
            one = {name: found[version, name][0][0] for name in ("on", "length", "attachment", "stencil")}
            # 10 half spaces from where the stem starts, the anchor of the head
            self.assertAlmostEqual(one["length"].box.y1 - one["length"].heads[0].glyphs[0].y, 5.25, delta=0.05)
            centre = (one["attachment"].heads[0].x0 + one["attachment"].heads[0].x1) / 2
            self.assertAlmostEqual((one["attachment"].box.x0 + one["attachment"].box.x1) / 2, centre, places=3)
            self.assertNotAlmostEqual(one["stencil"].box.x1, one["on"].box.x1, places=2)

    @unittest.skipUnless(PINNED, "pinned fonts not in .cache/fonts/otf")
    def test_attachment_points_of_the_real_fonts(self):
        self.assertEqual(anchor.check(sorted(tool.FONTS)), 0)

    def collisions(self, music):
        """``{version: (measures with the synthetic font, with Emmentaler)}``."""
        font, path = self.make_font("Collide", "collide", ACCIDENTALS)
        out = {}
        for version in tool.VERSIONS:
            runs = []
            for name, with_font in (("on", (font, path)), ("plain", ())):
                folder = self.tmp / version / name
                folder.mkdir(parents=True)
                (folder / "score.ly").write_text('\\version "2.26.0"\n' + music, encoding="utf-8")
                run = collision.compile_(version, folder / "score.ly", folder, *with_font)
                self.assertEqual(run.returncode, 0, run.stderr)
                runs.append(collision.measures(run.stdout))
            out[version] = runs
        return out

    def test_composed_accidentals_keep_the_clearances_of_emmentaler(self):
        # parentheses, a natural before a sharp, key signatures and cancellations, a chord,
        # on two sizes of staff
        music = r"""music = { \cadenzaOn \key a \major cis''?4 des''?4 <ces''? ees''? ges''?>4
          \set Staff.extraNatural = ##t cisis''4 cis''4 \key ees \major ees'4 <gis' ais' bis'>4 }
        \score { \new Staff \music }
        \score { \new Staff \with { \magnifyStaff #5/7 } \music }"""
        for version, (got, plain) in self.collisions(music).items():
            with self.subTest(version=version):
                self.assertEqual(collision.compare(got, plain), [])
                grobs = {part[2] for part in got[1]}
                self.assertLessEqual({"AccidentalCautionary", "KeySignature", "Accidental"}, grobs)
                # nothing overlaps within a grob: every clearance is positive or Emmentaler's
                for part, gap in got[1].items():
                    self.assertAlmostEqual(gap, plain[1][part], delta=collision.TOLERANCE, msg=part)

    def test_parentheses_keep_the_clearances_of_emmentaler(self):
        # round notes, a rest, a chord and the pitch of a trill, on two sizes of staff. The
        # origins of the synthetic parentheses are not those of Emmentaler: the ink of the
        # left one ends before its origin, that of the right one starts after it
        music = r"""music = { c''4 \parenthesize c'' \parenthesize g' \parenthesize r
          <\parenthesize e' g'>2 \pitchedTrill c'2\startTrillSpan des' c''1\stopTrillSpan }
        \score { \new Staff \music }
        \score { \new Staff \with { \magnifyStaff #5/7 } \music }"""
        for version, (got, plain) in self.collisions(music).items():
            with self.subTest(version=version):
                sides = [part for part in plain[1] if part[2] in collision.PARENTHESES]
                # five pairs of parentheses on each of the two staves, two sides each
                self.assertEqual(len(sides), 20)
                for part in sides:
                    self.assertAlmostEqual(got[1][part], plain[1][part],
                                           delta=collision.TOLERANCE, msg=part)

    def test_shifts_of_composed_glyphs(self):
        # boxes (x0 x1 y0 y1), as Emmentaler and as the font would draw them
        music = r"""#(define (box b) (make-filled-box-stencil (cons (car b) (cadr b)) (cons (caddr b) (cadddr b))))
          #(define (shifts name . glyphs)
             (format #t "SHIFTS ~a ~a\n" name
                     (map (lambda (x) (/ (round (* 1000 x)) 1000.0))
                          (smufl::shifts (map (lambda (g) (vector (box (car g)) (box (cadr g)))) glyphs)))))
          % the third meets the first and not the second: the first still holds it
          #(shifts "beyond" '((0 1 0 1) (0 2 0 1)) '((1.2 2.2 3 4) (1.2 2.2 3 4)) '((2.5 3.5 0 1) (2.5 3.5 0 1)))
          % two that meet only in the font are pushed apart, not left overlapping
          #(shifts "only-new" '((0 1 0 1) (0 1 0 3)) '((0.5 1.5 2 3) (0.5 1.5 0 3)))
          { c'4 }"""
        folder = self.tmp / "direct"
        folder.mkdir()
        (folder / "score.ly").write_text('\\version "2.26.0"\n' + self.head() + music, encoding="utf-8")
        for version in tool.VERSIONS:
            run = baseline.run([str(baseline.binary(version)), "-o", str(folder), "score.ly"], cwd=folder)
            self.assertEqual([x for x in run.stdout.splitlines() if x.startswith("SHIFTS")],
                             ["SHIFTS beyond (0.0 0.0 1.0)", "SHIFTS only-new (0.0 0.5)"], run.stderr)

    def test_collisions_are_told_from_wanted_overlaps(self):
        part = lambda gi, grob, i=1: ("1", gi, grob, i)
        ledger, head, sharp = part(1, "LedgerLineSpanner"), part(2, "NoteHead"), part(3, "Accidental", 2)
        parts, wanted = {ledger, head, sharp}, (ledger, head)
        plain = ({wanted: 0.5}, {sharp: 0.1}, parts)
        self.assertEqual(collision.compare(plain, plain), [])
        self.assertEqual([x[0] for x in collision.compare(({(head, sharp): 0.2}, {sharp: 0.3}, parts), plain)],
                         ["overlap", "expected overlap missing", "clearance differs from Emmentaler"])
        self.assertEqual(collision.compare(({wanted: 0.9}, {sharp: 0.1}, parts), plain), [])
        self.assertEqual(len(collision.compare(({wanted: 0.5}, {}, {head}), plain)), 1)
        flag = (part(2, "NoteHead"), part(4, "Flag"))
        curl = ({wanted: 0.5, flag: 0.0272}, {sharp: 0.1}, parts)
        self.assertEqual(collision.compare(curl, plain, "leland"), [])
        self.assertEqual(len(collision.compare(curl, plain, "bravura")), 1)
        curl[0][flag] = 0.05
        self.assertEqual(len(collision.compare(curl, plain, "leland")), 1)

    @unittest.skipUnless(PINNED, "pinned fonts not in .cache/fonts/otf")
    def test_collisions_of_the_real_fonts(self):
        self.assertEqual(collision.check(sorted(tool.FONTS)), 0)

    def registered(self, sources):
        """``{(version, name): (pairs with the plain run, metrics)}`` with the registration font."""
        font, path = self.make_font("Registered", "registered", REGISTERED, anchors=OPTICAL)
        out = {}
        for version in tool.VERSIONS:
            for name, music in sources.items():
                runs = []
                for kind, with_font in (("on", (font, path)), ("plain", ())):
                    folder = self.tmp / version / name / kind
                    folder.mkdir(parents=True)
                    source = music if with_font else re.sub(r'\\smuflStaffUse \\smuflFont "[^"]*" "[^"]*"', "", music)
                    (folder / "score.ly").write_text('\\version "2.26.0"\n' + source, encoding="utf-8")
                    run = registration.compile_(version, folder / "score.ly", folder, *with_font)
                    self.assertEqual(run.returncode, 0, run.stderr)
                    runs.append(registration.grobs(run.stdout))
                out[version, name] = registration.pairs(*runs), registration.table(path)
        return out

    def test_symbols_are_registered_at_every_size(self):
        music = r"""music = { c''4\p c''\f c''\mf r | R1\fermata | c''2 \caesura\fermata c''
          | \time 12/8 c''1. | \clef bass c2. r4 r2 r2 | }
        \score { \new Staff \music }
        \score { \new Staff \with { \magnifyStaff #5/7 } \music }"""
        for (version, _), (found, metrics) in self.registered({"a": music}).items():
            with self.subTest(version=version):
                self.assertEqual([m for _, new, old in found if (m := registration.presence(new, old))], [])
                measured = [(key, what, error) for key, new, old in found
                            for what, error in registration.position(new, old, metrics)]
                self.assertEqual([x for x in measured if x[2] > registration.TOLERANCE], [])
                self.assertLessEqual({"Clef", "Rest", "TimeSignature", "DynamicText", "MultiMeasureRestScript",
                                      "CaesuraScript"}, {key[0] for key, _, _ in measured})

    def test_the_user_and_nested_contexts_keep_dynamics_in_place(self):
        font = f'"{self.tmp}/registered/font.otf" "{self.tmp}/registered/font.smufl.scm"'
        music = r"{ c''4\p %s c''4\f }"
        found = self.registered({
            "once": music % "",
            "twice": music.replace("{ ", r"{ \smuflStaffUse \smuflFont " + font + " ", 1) % "",
            # the user's value is of the score, the adapter's of the staff, which is nearer
            "offset": r"\layout { \context { \Score \override DynamicText.X-offset = 0 } } "
                      + music.replace("{ ", r"{ \smuflStaffUse \smuflFont " + font + " ", 1) % "",
            "left": music % r"\once \override DynamicText.self-alignment-X = #LEFT"})
        for version in tool.VERSIONS:
            def forte(name):
                _, new, old = [x for x in found[version, name][0] if x[0][0] == "DynamicText"][1]
                return new, old
            new, _ = forte("once")
            optical = new.x + 0.75 * new.glyphs[0].em / 4
            self.assertAlmostEqual(optical, new.parent, places=3, msg=version)
            self.assertAlmostEqual(forte("twice")[0].x - forte("twice")[0].parent, new.x - new.parent, places=3)
            # offset 0: the origin of the column, half a head of 1.5 left of its centre
            self.assertAlmostEqual(forte("offset")[0].x - forte("offset")[0].parent, -0.75, places=3)
            left, _ = forte("left")     # the box, not the optical centre, at the centre of the head
            self.assertAlmostEqual(left.x + left.box[0], left.parent, places=3)
            self.assertNotAlmostEqual(left.x - left.parent, new.x - new.parent, places=2)

    def test_tablature_clefs_need_the_staff_command(self):
        # TabStaff sets Clef.stencil over the score's: contract 06.03
        _, path = self.make_font("Registered", "registered", REGISTERED, anchors=OPTICAL)
        font = f'"{self.tmp}/registered/font.otf" "{path}"'
        tab = r"\new TabStaff %s { %s c4 e }"
        sources = {
            "score": r"\layout { \context { \Score \smuflOn } } " + tab % ("", ""),
            "six": tab % ("", r"\smuflStaffUse \smuflFont " + font),
            "four": tab % (r"\with { stringTunings = #bass-tuning }", r"\smuflStaffUse \smuflFont " + font)}
        registry = self.catalog().registry
        head = self.head(self.tmp / "registered" / "font.otf", path)
        for (version, name), (run, _) in self.run_all({n: head + m for n, m in sources.items()}).items():
            with self.subTest(version=version, name=name):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                clef = self.printed(run, "Clef")[0]
                want = {"score": (("clefs.tab",), []), "six": ((), [registry.glyphs["6stringTabClef"].codepoint]),
                        "four": ((), [registry.glyphs["4stringTabClef"].codepoint])}[name]
                self.assertEqual((clef.emmentaler, [c for _, c, _ in clef.smufl]), want)

    @unittest.skipUnless(PINNED, "pinned fonts not in .cache/fonts/otf")
    def test_registration_of_the_real_fonts(self):
        self.assertEqual(registration.check(sorted(tool.FONTS)), 0)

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
        head = tool.settings(self.font, self.profile, on=False, probe=False).replace(
            "\\smuflLoad", output.SVG_TEXT + "\\smuflLoad")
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

    # ---------------------------------------------------------------- task 05.02

    def two_fonts(self):
        """Settings with `one` and `two` defined, and the two font files."""
        other, other_profile = self.make_font("Smuflother", "other", cff=b"Two2")
        load = '{} = \\smuflFont "{}" "{}"\n'.format
        head = tool.settings(on=False) + load("one", self.font, self.profile) + load("two", other, other_profile)
        return head, {str(self.font.resolve()): "1", str(other.resolve()): "2"}

    def heads(self, run, files):
        """One letter for each note head: 1 or 2 for the two fonts, E for Emmentaler."""
        return "".join("E" if p.emmentaler else files[p.smufl[0][0]]
                       for p in self.printed(run, "NoteHead"))

    def expect(self, cases, head, files, args=()):
        """``cases`` = {name: (source, heads)}: each compiles without warnings."""
        found = self.run_all({n: head + s for n, (s, _) in cases.items()}, args=args)
        for (version, name), (run, _out) in found.items():
            with self.subTest(version=version, case=name):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                self.assertEqual(self.heads(run, files), cases[name][1])
        return found

    def test_the_innermost_choice_wins(self):
        head, files = self.two_fonts()
        self.expect({
            "in time": (r"""{ \smuflUse \one c''4 \smuflUse \two c''4 \smuflUse ##f c''4 \smuflUse \two c''4
                              \smuflUse \one c''4 \smuflOff c''4 }""", "12E21E"),
            "staff over score": (r"""\score { << \new Staff { c''4 c''4 c''4 }
                                   \new Staff \with { \smuflStaffUse \two } { c''4 \smuflStaffOff c''4
                                                                             \smuflStaffUse ##f c''4 } >>
                                  \layout { \context { \Score \smuflUse \one } } }""", "12" "11" "1E"),
            "music over layout": (r"""\score { { \smuflUse \two c''4 \smuflOff c''4 }
                                   \layout { \context { \Score \smuflUse \one } } }""", "2E"),
            "one grob": (r"""{ \smuflUse \one c''4 \once \override NoteHead.smufl-font = \two c''4
                            \tweak smufl-font \two c''4 \once \override NoteHead.smufl-font = ##f c''4 c''4 }""",
                         "122E1"),
            "a staff alone": (r"""<< \new Staff { c''4 } \new Staff \with { \smuflStaffUse \two } { c''4 } >>""", "E2"),
        }, head, files)

    def test_scores_books_and_paper(self):
        head, files = self.two_fonts()
        by_variable = r"\layout { \context { \Score \smuflByVariable } } "
        note = r"\score { { c''4 } } "
        self.expect({
            # LilyPond uses the \layout of the file also for the scores written before it
            "scores": (note + r"""\layout { \context { \Score \smuflUse \one } }
                       \score { { c''4 } \layout { } }
                       \score { { c''4 } \layout { \context { \Score \smuflUse \two } } }
                       \score { { c''4 } \layout { \context { \Score \smuflUse ##f } } } """ + note, "112E1"),
            "paper of bookparts": (by_variable + r"\book { \paper { smufl-font = \one } "
                                   r"\bookpart { " + note + r"} \bookpart { \paper { smufl-font = \two } "
                                   + note + r"} \bookpart { " + note + "} }", "121"),
            "books": (by_variable + r'\book { \bookOutputSuffix "a" \paper { smufl-font = \two } ' + note
                      + r"} \book { " + note + "}", "2E"),
            "layout over paper": (by_variable + r"\paper { smufl-font = \one } " + note
                                  + r"\score { { c''4 } \layout { smufl-font = \two } } "
                                  + r"\score { { c''4 } \layout { smufl-font = ##f } }", "12E"),
            "context over variable": (by_variable + r"\paper { smufl-font = \one } "
                                      r"{ c''4 \smuflUse \two c''4 \smuflOff c''4 }", "121"),
            "variable alone": (r"\paper { smufl-font = \one } " + note, "E"),
        }, head, files)

    def test_markup_takes_the_nearest_font(self):
        head, files = self.two_fonts()
        other = next(path for path, n in files.items() if n == "2")
        head += '\\smuflLoad "{}" "{}"\n'.format(self.font, self.profile)
        glyph = r'\smuflGlyph "gClef"'
        title = r"\score { \header { piece = \markup " + glyph + r" } { s4 } \layout { smufl-font = \two } }"
        cases = {                                   # name: (source, CFF names in the PDF)
            "last loaded": (r"\markup " + glyph, {"Test"}),
            "property": (r"\markup \override #`(smufl-font . ,two) " + glyph, {"Two2"}),
            "paper": (r"\paper { smufl-font = \two } \markup " + glyph, {"Two2"}),
            "bookpart": (r"\book { \bookpart { \paper { smufl-font = \two } \markup " + glyph
                         + r" } \bookpart { \markup " + glyph + " } }", {"Test", "Two2"}),
            # a title is set with \paper: the \layout of its score does not reach it
            "score title": (title, {"Test"})}
        for (version, name), (run, out) in self.run_all({n: head + s for n, (s, _) in cases.items()}).items():
            with self.subTest(version=version, case=name):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                self.assertEqual(tool.pdf_fonts(out / "score.pdf") & {"Test", "Two2"}, cases[name][1])

    def test_markup_without_a_glyph(self):
        head = tool.settings(on=False)
        load = '\\smuflLoad "{}" "{}" '.format(self.font, self.profile)
        glyph = r' \markup \smuflGlyph "noteheadHalf"'        # not in this font
        found = self.run_all({"none": head + glyph, "missing": head + load + glyph,
                              "error": head + r"\smuflSet fallback error " + load + glyph})
        for (version, name), (run, _out) in found.items():
            with self.subTest(version=version, case=name):
                self.assertEqual(run.exit_code != 0, name == "error", run.log)
                self.assertIn({"none": "no font for noteheadHalf"}.get(name, "no glyph noteheadHalf in"), run.log)

    def test_fallback_option(self):
        include = tool.settings(on=False)
        set_ = r"\smuflSet fallback {} ".format
        load = '\\smuflLoad "{}" "{}" '.format
        music = r"{ \smuflOn c''4 c'2 }"          # the font has no noteheadHalf
        cases = {name: include + set_(name) + load(self.font, self.profile) + music
                 for name in ("emmentaler", "empty", "error")}
        cases["no font"] = include + set_("error") + load("nowhere.otf", self.profile) + music
        cases["typo"] = include + set_("erorr") + load(self.font, self.profile) + music
        for (version, name), (run, out) in self.run_all(cases).items():
            with self.subTest(version=version, case=name):
                if name in ("error", "no font", "typo"):
                    self.assertNotEqual(run.exit_code, 0, run.log)
                    self.assertIn({"error": "does not have noteheadHalf", "no font": "font file not found",
                                   "typo": "not an option: fallback erorr"}[name], run.log)
                    continue
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(len(run.warnings), 1, run.log)
                black, half = self.printed(run, "NoteHead")[:2] if name == "emmentaler" else \
                    (self.printed(run, "NoteHead")[0], None)
                self.assertTrue(black.smufl)
                if name == "emmentaler":
                    self.assertEqual(half.emmentaler, ("noteheads.s1",))
                else:
                    self.assertIn("nothing is printed", run.warnings[0])
                    self.assertEqual({n for p in run.printed for n in p.emmentaler}, set())

    def test_documents_of_one_run_do_not_share_configuration(self):
        # A font of the same family as that of the first document, in another file
        same, same_profile = self.make_font(FAMILY, "same", {**SHAPES, "noteheadBlack": (0, -0.5, 3, 0.5)},
                                            cff=b"Two2")
        load = '\\smuflLoad "{}" "{}"\n'.format
        documents = {
            "a": tool.settings(on=False, probe=False) + '\\smuflSet fallback empty\n' + output.SVG_TEXT
                 + load(self.font, self.profile)
                 + r"\layout { \context { \Score \smuflOn } } { c''4 c'2 }",
            "b": tool.settings(on=False, probe=False) + r"{ \smuflOn c''4 c'2 }",
            "c": r"{ c''4 c'2 }",
            "d": tool.settings(on=False, probe=False) + output.SVG_TEXT + load(same, same_profile) + r"{ \smuflOn c''4 c'2 }"}
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                alone, together = self.tmp / version / "alone", self.tmp / version / "together"
                sources, warnings = [], {}
                for name, text in documents.items():
                    source = self.put(f"{version}/sources/{name}.ly", ('\\version "2.26.0"\n' + text).encode())
                    sources.append(source)
                    run = tool.compile_(version, [source], alone, args=("--svg",))
                    self.assertEqual(run.exit_code, 0, run.log)
                    warnings[name] = run.warnings
                # d: LilyPond alone has no other font of this family; its own warning is the fallback
                self.assertEqual({n: len(w) for n, w in warnings.items()}, {"a": 1, "b": 0, "c": 0, "d": 1})
                run = tool.compile_(version, sources, together, args=("--svg",))
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(run.warnings, warnings["a"] + warnings["d"])
                for name in documents:
                    self.assertEqual((together / f"{name}.svg").read_bytes(), (alone / f"{name}.svg").read_bytes(), name)
                self.assertEqual((alone / "b.svg").read_bytes(), (alone / "c.svg").read_bytes())

    def test_two_files_of_one_family_are_not_confused(self):
        same, same_profile = self.make_font(FAMILY, "same", {**SHAPES, "noteheadBlack": (0, -0.5, 3, 0.5)},
                                            cff=b"Two2")
        load = '{} = \\smuflFont "{}" "{}"\n'.format
        head = tool.settings(on=False) + load("one", self.font, self.profile) + load("two", same, same_profile)
        text = head + r"{ \smuflUse \one c''4 \smuflUse \two c''4 }"
        files = {str(self.font.resolve()): "1", str(same.resolve()): "2"}
        for (version, _), (run, _out) in self.run_all({"a": text}).items():
            with self.subTest(version=version):
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(len(run.warnings), 1, run.log)
                self.assertIn("LilyPond took", run.warnings[0])
                # one of the two is Pango's, the other falls back: never the glyph of the wrong file
                self.assertIn(self.heads(run, files), ("1E", "E2"))

    def test_loading_again(self):
        load = '\\smuflFont "{}" "{}"'.format(self.font, self.profile)
        head = tool.settings(on=False)
        check = (f"one = {load}\ntwo = {load}\n"
                 '#(if (not (eq? one two)) (ly:error "read twice"))\n'
                 r"{ \smuflUse \two c''4 }")
        again = (f"one = {load}\n#(set-global-staff-size 18)\ntwo = {load}\n"
                 r"{ \smuflUse \two c''4 }")
        # a book is engraved as soon as it is read: here the font is refused, then taken again
        use = r'\book { \bookOutputSuffix "SUFFIX" \score { { \smuflUse \one c' + "''4 } } }"
        disabled = (f"one = {load}\n#(set-global-staff-size 18)\n" + use.replace("SUFFIX", "a")
                    + f"\none = {load}\n" + use.replace("SUFFIX", "b"))
        found = self.run_all({"cached": head + check, "after the staff size": head + again})
        for (version, _), (run, _out) in self.run_all({"after a refusal": head + disabled}).items():
            with self.subTest(version=version, case="after a refusal"):
                self.assertEqual((run.exit_code, len(run.warnings)), (0, 1), run.log)
                self.assertEqual([bool(p.smufl) for p in self.printed(run, "NoteHead")], [False, True])
        for (version, name), (run, _out) in found.items():
            with self.subTest(version=version, case=name):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                self.assertTrue(self.printed(run, "NoteHead")[0].smufl)

    def test_switching_leaves_no_trace(self):
        music = r"{ \key g \major c''4.-> \mf fis'!8 r4 r4 }"
        head = tool.settings(on=False, probe=False) + output.SVG_TEXT + 'one = \\smuflFont "{}" "{}"\n'.format(self.font, self.profile)
        found = self.run_all({
            "plain": music,
            "off": head + music.replace("{", r"{ \smuflUse ##f \smuflStaffUse ##f ", 1),
            "undone": head + music.replace("{", r"{ \smuflUse \one \smuflOff \smuflStaffUse \one \smuflStaffOff ", 1),
            "variable only": head + r"\paper { smufl-font = \one } " + music,
            "on": head + music.replace("{", r"{ \smuflUse \one ", 1),
            "again": head + music.replace("{", r"{ \smuflUse \one ", 1)}, args=("--svg",))
        for version in tool.VERSIONS:
            svg = {}
            for (v, name), (run, out) in found.items():
                if v == version:
                    self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                    svg[name] = (out / "score.svg").read_bytes()
            for name in ("off", "undone", "variable only"):
                self.assertEqual(svg[name], svg["plain"], f"{version} {name}")
            self.assertEqual(svg["on"], svg["again"])
            self.assertNotEqual(svg["on"], svg["plain"])

    def test_svg_backend_is_refused_unless_asked_for_text(self):
        music = r"{ \smuflOn c''4. d'8 }"
        load = '\\smuflLoad "{}" "{}" '.format(self.font, self.profile)
        include = tool.settings(on=False)
        found = self.run_all({
            "plain": include + r"{ c''4. d'8 }",
            "refused": include + load + music,
            "error": include + r"\smuflSet fallback error " + load + music,
            "kept": include + output.SVG_TEXT + load + music,
            "typo": include + r"\smuflSet svg-text yes " + load + music}, args=("--svg",))
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                runs = {name: (run, out) for (v, name), (run, out) in found.items() if v == version}
                run, out = runs["refused"]
                self.assertEqual((run.exit_code, len(run.warnings)), (0, 1), run.log)
                self.assertIn(output.REFUSAL, run.warnings[0])
                self.assertEqual((out / "score.svg").read_bytes(), (runs["plain"][1] / "score.svg").read_bytes())
                self.assertNotEqual(runs["error"][0].exit_code, 0)
                self.assertIn(output.REFUSAL, runs["error"][0].log)
                self.assertIn("not an option: svg-text yes", runs["typo"][0].log)
                run, out = runs["kept"]
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                printed = {c for p in run.printed for _, c, _ in p.smufl}
                in_text = output.read_svg(out / "score.svg")["text"]
                self.assertEqual(set().union(*(c for f, c in in_text.items() if FAMILY in f)), printed)

    def test_the_option_does_not_pass_to_the_next_document(self):
        text = '\\version "2.26.0"\n' + tool.settings(on=False, probe=False)
        load = '\\smuflLoad "{}" "{}" {{ c\'4 }}'.format(self.font, self.profile)
        sources = [self.put("sources/a.ly", (text + output.SVG_TEXT + load).encode()),
                   self.put("sources/b.ly", (text + load).encode())]
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                run = tool.compile_(version, sources, self.tmp / version, args=("--svg",))
                self.assertEqual((run.exit_code, len(run.warnings)), (0, 1), run.log)

    def test_public_scheme_functions(self):
        text = (tool.settings(on=False) + 'one = \\smuflFont "{}" "{}"\n'.format(self.font, self.profile)
                + '''
#(format #t "PUBLIC ~s ~s ~s ~s ~s ~s\\n" (smufl-font? one) (smufl-font? 1) (smufl-font-name one)
         (basename (smufl-font-file one)) (smufl-glyph-present? one "gClef") (smufl-glyph-present? one 'noteheadHalf))
#(define-markup-command (probe layout props) ()
   (if (smufl-glyph-stencil one layout "noteheadHalf" 0) (ly:error "a glyph the font lacks"))
   (smufl-glyph-stencil one layout "gClef" 0))
\\markup \\probe
''')
        for (version, _), (run, out) in self.run_all({"a": text}).items():
            with self.subTest(version=version):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                self.assertIn("Test", tool.pdf_fonts(out / "score.pdf"))

    def test_outlines_and_embedded_fonts(self):
        music = r"{ \smuflOn c''4. d'8 r2 \pageBreak c''1 }"
        head = self.head()
        # not cairo-pdf: LilyPond alone crashes on embedding the minimal CFF of make_font
        # (contract 05.03); with the pinned fonts it is in test_output_formats_with_real_fonts
        targets = ("pdf", "png", "cairo-png", "cairo-svg")

        def one(job):
            version, target = job
            out = self.tmp / version / target
            source = self.put(f"{version}/{target}.ly", ('\\version "2.26.0"\n' + music).encode())
            return out, tool.compile_(version, [source], out, head, args=output.TARGETS[target])

        jobs = [(v, t) for v in tool.VERSIONS for t in targets]
        with ThreadPoolExecutor(max_workers=2) as pool:
            for (version, target), (out, run) in zip(jobs, pool.map(one, jobs)):
                with self.subTest(version=version, target=target):
                    self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                    self.assertTrue(any(p.smufl for p in run.printed))
                    if target.endswith("pdf"):
                        pdf = output.read_pdf(out / f"{target}.pdf")
                        self.assertEqual(pdf.pages, 2)
                        self.assertEqual(pdf.fonts["Test"][:2], (True, True))     # subset, embedded
                        self.assertFalse([n for n in pdf.fonts if n.startswith("Emmentaler")])
                    elif target.endswith("png"):
                        pages = output.pages_of(out, target, "png")
                        self.assertEqual([output.read_png(p)[2] for p in pages], [True, True])
                    else:
                        pages = output.pages_of(out, target, "svg")
                        self.assertEqual(len(pages), 2)
                        for page in pages:
                            svg = output.read_svg(page)
                            self.assertEqual((svg["text"], svg["missing"], svg["outside"]), ({}, set(), []))
                            self.assertTrue(svg["used"])

    @unittest.skipUnless(PINNED, "pinned fonts not in .cache")
    def test_output_formats_with_real_fonts(self):
        self.assertEqual(output.check(sorted(tool.FONTS)), 0)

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
    def test_two_fonts_example(self):
        files = [tool.write_profile(f, self.tmp) for f in ("bravura", "leland")]

        def one(version):
            out = self.tmp / f"two-{version}"
            return out, tool.compile_(version, [ROOT / "examples" / "two-fonts.ly"], out, args=(
                "-I", str(ADAPTER.parent), "-I", str(files[0][0].parent), "-I", str(files[0][1].parent)))
        with ThreadPoolExecutor(max_workers=2) as pool:
            for out, run in pool.map(one, tool.VERSIONS):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                self.assertGreaterEqual(tool.pdf_fonts(out / "two-fonts.pdf"), {"Bravura", "Leland"})

    @unittest.skipUnless(PINNED, "pinned fonts not in .cache")
    def test_essential_corpus_prints_what_the_core_resolves(self):
        self.assertEqual(tool.check(sorted(tool.FONTS)), 0)


if __name__ == "__main__":
    unittest.main()
