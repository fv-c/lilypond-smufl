"""Microtonal accidentals, string and wind techniques (task 08.02): what LilyPond 2.26.0 and
2.27.6 print, and that pitch and MIDI are LilyPond's own.

The font is synthetic: every glyph is a rectangle of a size of its own, at the codepoint of SMuFL,
some with ink left of the origin, so that what is printed is known exactly.
"""

import os
import re
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import adapter_check as tool  # noqa: E402
import collision_check as collision  # noqa: E402
import test_adapter as adapter  # noqa: E402
import test_font_discovery as discovery  # noqa: E402
import test_glyphs as glyphs  # noqa: E402

PINNED = (tool.OTF / "Bravura.otf").is_file()
HAVE = all(tool.baseline.binary(v).exists() for v in tool.VERSIONS)
FAMILY = "Microprobe"

ACCIDENTALS = (
    "accidentalFlat", "accidentalNatural", "accidentalSharp", "accidentalDoubleSharp",
    "accidentalDoubleFlat", "accidentalParensLeft", "accidentalParensRight", "accidentalKoron",
    "accidentalQuarterToneFlatArabic", "accidentalQuarterToneSharpStein", "accidentalBakiyeFlat",
    "accidentalKucukMucennebFlat", "accidentalKomaFlat", "accidentalKomaSharp",
    "accidentalBakiyeSharp", "accidentalKucukMucennebSharp", "accidentalBuyukMucennebSharp",
    "accidentalQuarterToneSharpArrowDown", "accidentalQuarterToneFlatArrowUp",
    "accSagittal5CommaUp", "accSagittal5CommaDown")
TECHNIQUES = (
    "brassMuteClosed", "brassMuteOpen", "fingering0", "pluckedLeftHandPizzicato", "pictOpen",
    "pictOpenRimShot", "stringsUpBow", "stringsUpBowTurned", "stringsDownBow", "stringsHarmonic",
    "pluckedSnapPizzicatoAbove", "stringsThumbPosition", "stringsOverpressureUpBow")


def shape(index, name):
    """A rectangle of its own for each glyph, in multiples of 0.004 staff spaces."""
    left = -0.02 * (index % 7) if name.startswith("accidental") else 0
    return (round(left, 3), round(-1 - 0.008 * index, 3), round(left + 0.4 + 0.02 * index, 3),
            round(1 + 0.008 * index, 3))


SHAPES = {name: shape(i, name) for i, name in enumerate(ACCIDENTALS + TECHNIQUES)}
SHAPES.update({"noteheadBlack": (0, -0.5, 1.5, 0.5), "noteheadHalf": (0, -0.5, 1.6, 0.5)})

# pitch names with alterations that LilyPond has no name for in the default language
NAMES = r"""#(set! language-pitch-names (append language-pitch-names (list `(micro
  (c . ,(ly:make-pitch -1 0 0)) (cu . ,(ly:make-pitch -1 0 1/12)) (cd . ,(ly:make-pitch -1 0 -1/12))
  (cih . ,(ly:make-pitch -1 0 1/4)) (ceh . ,(ly:make-pitch -1 0 -1/4)) (cis . ,(ly:make-pitch -1 0 1/2))
  (cisis . ,(ly:make-pitch -1 0 1)) (cee . ,(ly:make-pitch -1 0 -1/2)) (cuu . ,(ly:make-pitch -1 0 1/5))
  (d . ,(ly:make-pitch -1 1 0)) (deh . ,(ly:make-pitch -1 1 -1/4))
  (e . ,(ly:make-pitch -1 2 0)) (eeh . ,(ly:make-pitch -1 2 -1/4)) (bes . ,(ly:make-pitch -1 6 -1/2))))))
\language "micro"
"""
STANDARD = ('(0 . "accidentals.natural") (1/2 . "accidentals.sharp") (-1/2 . "accidentals.flat") '
            '(1 . "accidentals.doublesharp") (-1 . "accidentals.flatflat")')
OWN = {"1/4": "accidentalQuarterToneSharpArrowDown", "-1/4": "accidentalQuarterToneFlatArrowUp",
       "1/12": "accSagittal5CommaUp", "-1/12": "accSagittal5CommaDown"}
TABLE = "#'(" + STANDARD + " " + " ".join(f'({a} . "smufl.{n}")' for a, n in OWN.items()) + ")"
# the signs of LilyPond that stand for the places of those of the font
STAND_INS = "#'(" + STANDARD + ' (1/4 . "accidentals.sharp") (-1/4 . "accidentals.flat") ' \
            '(1/12 . "accidentals.sharp") (-1/12 . "accidentals.flat"))'
ORDER = r"""keyAlterationOrder = #'((6 . -1/4) (2 . -1/4) (5 . -1/4) (1 . -1/4) (0 . 1/4) (3 . 1/4)
  (6 . -1/2) (2 . -1/2) (3 . 1/2) (0 . 1/2) (0 . 1/12) (1 . -1/12))"""
# every case: each alteration, courtesy and forced, a natural before a sharp, a chord, key
# signatures with glyphs of the font and their cancellation. The chord is on the staff: on a
# ledger line LilyPond shortens it only for the head that has the accidental (contract 07.02)
MUSIC = r"""\cadenzaOn cih'4 ceh'4 cu'4 cd'4 cis'4 c'4 cih'?4 ceh'!4 <cih'' eeh'' >4
  \set Staff.extraNatural = ##t cisis'4 cis'4
  \key c #'((6 . -1/4) (0 . 1/4) (2 . -1/2)) c'4 d'4
  \key c #'((1 . -1/4)) d'4 c'4"""


def score(table, music=MUSIC, staff="", midi=False):
    return (NAMES + "\\score {\n  \\new Staff \\with { alterationGlyphs = " + table + " " + staff + " }\n"
            "  { " + music + " }\n  \\layout { \\context { \\Score " + ORDER + " } }\n"
            + ("  \\midi { }\n" if midi else "") + "}\n")


def bends(data):
    """The pitch bend in force at each note on of a MIDI file, in the order of the file."""
    out, at = [], 14
    while at < len(data):
        length = struct.unpack(">I", data[at + 4:at + 8])[0]
        track, at = data[at + 8:at + 8 + length], at + 8 + length
        i, status, bend = 0, 0, 8192

        def number(i):
            value = 0
            while True:
                byte = track[i]
                i, value = i + 1, (value << 7) | (byte & 0x7F)
                if not byte & 0x80:
                    return value, i
        while i < len(track):
            _delta, i = number(i)
            if track[i] & 0x80:
                status, i = track[i], i + 1
            if status == 0xFF:
                length, i = number(i + 1)
                i += length
                continue
            if status in (0xF0, 0xF7):
                length, i = number(i)
                i += length
                continue
            size = 1 if status & 0xF0 in (0xC0, 0xD0) else 2
            values, i = track[i:i + size], i + size
            if status & 0xF0 == 0xE0:
                bend = values[0] | values[1] << 7
            elif status & 0xF0 == 0x90 and values[1]:
                out.append(bend)
    return out


@unittest.skipUnless(HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1", "pinned LilyPond binaries not in .cache")
class LilyPondTest(discovery.Base):
    maxDiff = None

    def setUp(self):
        super().setUp()
        self.font, self.profile, _entry = glyphs.make_font(self, "micro", FAMILY, b"Mic1", SHAPES, {}, {})

    def head(self, before="", on=True):
        text = tool.settings(on=False) + before
        text += f"\\smuflLoad {tool.scheme_string(self.font)} {tool.scheme_string(self.profile)}\n"
        if on:
            text += "\\layout { \\context { \\Score \\smuflOn } }\n"
        return text + ("\\layout { \\context { \\Staff \\omit Clef \\omit TimeSignature } }\n")

    def run_all(self, sources, head=None, args=()):
        return adapter.LilyPondTest.run_all(self, sources, self.head() if head is None else head, args)

    def quiet(self, run):
        self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)

    def signs(self, run, *grobs):
        """``[(grob, sorted codepoints, sorted Emmentaler glyphs)]`` of the grobs that print."""
        return [(p.grob, tuple(sorted(c for _f, c, _e in p.smufl)), tuple(sorted(p.emmentaler)))
                for p in run.printed if p.grob in grobs and (p.smufl or p.emmentaler)]

    def codes(self, *names):
        return tuple(sorted(self.catalog().registry.glyphs[n].codepoint for n in names))

    def test_tables_of_lilypond_are_known_as_they_are(self):
        source = ("".join(f'\\include "{f}.ly"\n' for f in ("arabic", "persian", "makam", "turkish-makam"))
                  + r"""#(define (name table) ((smufl::of-alterations 'smufl::table-name) table))
                  #(define (say label value) (format #t "TABLE ~a ~a\n" label value))
                  #(say "arabic" (name TwentyFourTETglyphs))
                  #(say "persian" (name persianGlyphs))
                  #(say "makam" (name makamGlyphs))
                  #(say "turkish" (name turkishMakamGlyphs))
                  #(say "changed" (name (cons '(1/8 . "accidentals.natural") persianGlyphs)))
                  #(say "one-less" (name (cdr TwentyFourTETglyphs)))
                  #(say "arrows" (name (append '((1/4 . "accidentals.natural.arrowup")
                                                 (-1/4 . "accidentals.flat.arrowup"))
                                               standard-alteration-glyph-name-alist)))
                  #(say "own" (name (cons '(1/12 . "smufl.accSagittal5CommaUp")
                                          standard-alteration-glyph-name-alist)))
                  #(say "own-arabic" (name (cons '(1/12 . "smufl.accSagittal5CommaUp")
                                                 TwentyFourTETglyphs)))
                  { c4 }""")
        for (version, _), (run, _out) in self.run_all({"a": source}, self.head(on=False)).items():
            with self.subTest(version=version):
                self.assertEqual(run.exit_code, 0, run.log)
                said = dict(re.findall(r"^TABLE (\S+) (\S+)$", run.log + self.stdout(version, "a"), re.M))
                self.assertEqual(said, {"arabic": "arabic", "persian": "persian", "makam": "makam",
                                        "turkish": "turkish-makam", "changed": "#f", "one-less": "#f",
                                        "arrows": "quarter-tone-arrows", "own": "standard",
                                        "own-arabic": "#f"})

    def stdout(self, version, name):
        """What a run of ``name`` printed on its standard output (the probe lines are not there)."""
        out = self.tmp / "tables" / version
        out.mkdir(parents=True, exist_ok=True)
        done = tool.baseline.run([str(tool.baseline.binary(version)), "-dno-point-and-click",
                                  f"-dinclude-settings={self.tmp / version / name / 'settings.ily'}",
                                  "-o", str(out), str(self.tmp / version / name / "score.ly")], cwd=out)
        return done.stdout

    def test_tables_of_lilypond_print_their_glyphs(self):
        cases = {
            "arabic": ("do4 sib misb fad misd", [["accidentalFlat"], ["accidentalQuarterToneFlatArabic"],
                                                 ["accidentalSharp"], ["accidentalQuarterToneSharpStein"]], []),
            "persian": ("c4 bf ek fs bk as", [["accidentalFlat"], ["accidentalKoron"], ["accidentalSharp"],
                                              ["accidentalKoron"], ["accidentalSharp"]], []),
            # the last one has no SMuFL glyph in this table (mapping): it stays, without a warning
            "makam": ("c4 bfb bfk cfc cc cb ck cbm bfi",
                      [["accidentalBakiyeFlat"], ["accidentalKucukMucennebFlat"], ["accidentalKomaFlat"],
                       ["accidentalKomaSharp"], ["accidentalBakiyeSharp"], ["accidentalKucukMucennebSharp"],
                       ["accidentalBuyukMucennebSharp"]], ["accidentals.mirroredflat"]),
            "turkish-makam": ("c4 cb cfc db cc ck cbm",
                              [["accidentalBakiyeSharp"], ["accidentalKomaFlat"], ["accidentalBakiyeSharp"],
                               ["accidentalKomaSharp"], ["accidentalKucukMucennebSharp"],
                               ["accidentalBuyukMucennebSharp"]], [])}
        sources = {name: f'\\include "{name}.ly"\n{{ {music} }}' for name, (music, _s, _e) in cases.items()}
        for (version, name), (run, _out) in self.run_all(sources).items():
            with self.subTest(version=version, table=name):
                self.quiet(run)
                _music, smufl, emmentaler = cases[name]
                got = self.signs(run, "Accidental")
                self.assertEqual(sorted(c for _g, c, _e in got if c), sorted(self.codes(*s) for s in smufl))
                self.assertEqual([e for _g, _c, es in got for e in es], emmentaler)

    def test_a_table_of_the_user(self):
        sources = {"a": score(TABLE), "b": score(TABLE.replace('(0 . "accidentals.natural")',
                                                              '(0 . "smufl.accidentalNatural")'))}
        flat, sharp = "accidentalQuarterToneFlatArrowUp", "accidentalQuarterToneSharpArrowDown"
        natural, parens = "accidentalNatural", ("accidentalParensLeft", "accidentalParensRight")
        want = [(sharp,), (flat,), ("accSagittal5CommaUp",), ("accSagittal5CommaDown",),
                ("accidentalSharp",), (natural,), (*parens, sharp), (flat,), (sharp,), (flat,),
                ("accidentalDoubleSharp",), (natural, "accidentalSharp")]
        keys = {("KeySignature", self.codes(flat, sharp, "accidentalFlat")), ("KeySignature", self.codes(flat))}
        for (version, name), (run, _out) in self.run_all(sources).items():
            with self.subTest(version=version, natural=name):
                self.quiet(run)
                got = self.signs(run, "Accidental", "AccidentalCautionary")
                self.assertEqual([e for _g, _c, es in got for e in es], [])
                found = sorted(c for _g, c, _e in got)
                for signs in want:
                    self.assertIn(self.codes(*signs), found)
                self.assertEqual([g for g, c, _e in got if len(c) == 3], ["AccidentalCautionary"])
                signatures = self.signs(run, "KeySignature", "KeyCancellation")
                self.assertEqual([e for _g, _c, es in signatures for e in es], [])
                self.assertLessEqual(keys, {(g, c) for g, c, _e in signatures})
                cancelled = [c for g, c, _e in signatures if g == "KeyCancellation"]
                self.assertEqual(cancelled, [self.codes(natural, natural, natural)])

    def test_arrows_in_a_key_signature(self):
        # a key signature has no alteration of its own: the table says which one each arrow is
        arrows = "#'(" + STANDARD + ' (1/4 . "accidentals.natural.arrowup") ' \
                 '(-1/4 . "accidentals.natural.arrowdown"))'
        sources = {"a": score(arrows, r"\key c #'((6 . -1/4) (0 . 1/4)) c'4")}
        for (version, _), (run, _out) in self.run_all(sources).items():
            with self.subTest(version=version):
                # the synthetic font has no arrows: it asks for them, by their names
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(sorted(run.warnings), [
                    f"smufl: accidentals.natural.arrow{way}: {FAMILY} does not have {name}; Emmentaler is used"
                    for way, name in (("down", "accidentalQuarterToneFlatNaturalArrowDown"),
                                      ("up", "accidentalQuarterToneSharpNaturalArrowUp"))])

    def collisions(self, sources):
        """``{version: (with the font and the table of the user, with LilyPond's stand-ins)}``."""
        out = {}
        for version in tool.VERSIONS:
            runs = []
            for name, with_font in (("on", (self.font, self.profile)), ("plain", ())):
                folder = self.tmp / "collide" / version / name
                folder.mkdir(parents=True)
                (folder / "score.ly").write_text('\\version "2.26.0"\n' + sources[name], encoding="utf-8")
                run = collision.compile_(version, folder / "score.ly", folder, *with_font)
                self.assertEqual(run.returncode, 0, run.stderr)
                runs.append(collision.measures(run.stdout))
            out[version] = runs
        return out

    def test_the_places_are_those_of_lilypond(self):
        # the same accidentals, key signatures and parentheses as with LilyPond's glyphs, on
        # two sizes of staff: same parts (so the same rules of LilyPond), same clearances
        both = {name: score(table) + score(table, staff="\\magnifyStaff #5/7").replace(NAMES, "")
                for name, table in (("on", TABLE), ("plain", STAND_INS))}
        for version, (got, plain) in self.collisions(both).items():
            with self.subTest(version=version):
                self.assertEqual(collision.compare(got, plain), [])
                self.assertLessEqual({"Accidental", "AccidentalCautionary", "KeySignature", "KeyCancellation"},
                                     {part[2] for part in got[1]})
                for part, gap in got[1].items():
                    self.assertAlmostEqual(gap, plain[1][part], delta=collision.TOLERANCE, msg=part)

    def test_pitch_and_midi_are_lilyponds(self):
        music = r"""\cadenzaOn c'4 cu'4 cd'4 cih'4 ceh'4 cis'4 cisis'4 cee'4 c'4"""
        scripted = music + r""" c'4\smuflScript "stringsOverpressureUpBow" c'4\tweak smufl-technique #'brass-mute \stopped"""
        head = self.head(on=False)
        sources = {"adapter": score(TABLE, "\\smuflOn " + scripted, midi=True),
                   "off": score(STAND_INS, music + " c'4 c'4", midi=True)}
        runs = self.run_all(sources, head)
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                files = [runs[version, name][1] / "score.midi" for name in ("adapter", "off")]
                self.quiet(runs[version, "adapter"][0])
                self.assertEqual(files[0].read_bytes(), files[1].read_bytes())
                # LilyPond writes each alteration as a pitch bend, 8192 for none, in a range of two
                # semitones: 1/12 of a tone is 682 steps, a quarter tone 2048
                got = bends(files[0].read_bytes())
                self.assertEqual(got[:9], [8192, 8874, 7510, 10240, 6144, 8192, 8192, 8192, 8192])

    def test_what_the_font_does_not_give(self):
        table = "#'(" + STANDARD + ' (1/4 . "smufl.accidentalKomaSharpGone") (1/5 . "smufl.noSuchGlyph"))'
        music = r"\cadenzaOn cih'4 cuu'4"
        sources = {
            "default": score(table, music),
            "empty": score(table, music),
            "error": score(table, music),
            "nofont": score(table, "\\smuflUse ##f " + music),
            "user": score(table, "\\override Staff.Accidental.stencil = #(lambda (g) "
                                 "(make-circle-stencil 0.5 0.1 #t)) \\smuflOn " + music)}
        heads = {"empty": "\\smuflSet fallback empty\n", "error": "\\smuflSet fallback error\n"}
        runs = {}
        for name, source in sources.items():
            head = self.head(heads.get(name, ""), on=name != "user")
            runs.update({(v, name): r for (v, _), r in self.run_all({name: source}, head).items()})
        said = f"smufl: alteration 1/4: {FAMILY} does not have accidentalKomaSharpGone"
        other = f"smufl: alteration 1/5: {FAMILY} does not have noSuchGlyph"
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                run = runs[version, "default"][0]
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(run.warnings, (f"{said}; the sign of LilyPond is printed",
                                                f"{other}; nothing is printed"))
                self.assertEqual(self.signs(run, "Accidental"),
                                 [("Accidental", (), ("accidentals.sharp.slashslash.stem",))])
                run = runs[version, "empty"][0]
                self.assertEqual(run.warnings, (f"{said}; nothing is printed", f"{other}; nothing is printed"))
                self.assertEqual(self.signs(run, "Accidental"), [])
                run = runs[version, "error"][0]
                self.assertNotEqual(run.exit_code, 0)
                self.assertIn(said, run.log)
                run = runs[version, "nofont"][0]
                gone = "smufl: alteration 1/4: no SMuFL font here for accidentalKomaSharpGone"
                self.assertEqual(run.warnings, (f"{gone}; the sign of LilyPond is printed",
                                                "smufl: alteration 1/5: no SMuFL font here for noSuchGlyph; "
                                                "nothing is printed"))
                run = runs[version, "user"][0]
                self.quiet(run)
                self.assertEqual(self.signs(run, "Accidental"), [])      # two circles, no glyph

    def test_stopped_and_open_say_what_the_user_says(self):
        def note(sign, technique=None):
            tweak = f"\\tweak smufl-technique #'{technique} " if technique else ""
            return f"c''4{tweak}\\{sign}"
        cases = [("stopped", "brass-mute", "brassMuteClosed"), ("open", "brass-mute", "brassMuteOpen"),
                 ("stopped", "percussion", "pictOpenRimShot"), ("open", "percussion", "pictOpen"),
                 ("stopped", "left-hand-pizzicato", "pluckedLeftHandPizzicato"),
                 ("open", "open-string", "fingering0")]
        sources = {
            "chosen": "{ \\cadenzaOn " + " ".join(note(s, t) for s, t, _g in cases) + " }",
            "silent": "{ \\cadenzaOn " + note("stopped") + " " + note("stopped", "open-string") + " }",
            "typo": "{ " + note("open", "bras-mute") + " }",
            "signs": r"""{ \cadenzaOn c''4\upbow c''4\downbow c''4_\upbow c''4\flageolet
                          c''4\snappizzicato c''4\thumb c''4-3 }"""}
        runs = self.run_all(sources)
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                run = runs[version, "chosen"][0]
                self.quiet(run)
                self.assertEqual([c for _g, c, _e in self.signs(run, "Script")],
                                 [self.codes(g) for _s, _t, g in cases])
                run = runs[version, "silent"][0]
                self.assertEqual(run.warnings, ("smufl: scripts.stopped: the glyph depends on context that "
                                                "LilyPond does not give; Emmentaler is used",))
                self.assertEqual([e for _g, _c, e in self.signs(run, "Script")], [("scripts.stopped",)] * 2)
                # \tweak: LilyPond 2.27.6 refuses the value itself, 2.26.0 does not check it
                run = runs[version, "typo"][0]
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertTrue(any("smufl-technique" in w and "bras-mute" in w for w in run.warnings),
                                run.warnings)
                run = runs[version, "signs"][0]
                self.quiet(run)
                self.assertEqual(sorted(c for _g, c, _e in self.signs(run, "Script", "Fingering") if c),
                                 sorted(self.codes(g) for g in (
                                     "stringsUpBow", "stringsDownBow", "stringsUpBowTurned", "stringsHarmonic",
                                     "pluckedSnapPizzicatoAbove", "stringsThumbPosition")))
                # the digits of a fingering are not touched
                self.assertEqual(sorted(self.signs(run, "Fingering")),
                                 [("Fingering", (), ("fattened.three",)),
                                  ("Fingering", self.codes("stringsThumbPosition"), ())])

    def test_a_sign_of_the_font_as_an_articulation(self):
        sources = {
            "a": r"""{ \cadenzaOn c''4\smuflScript "stringsOverpressureUpBow"
                      c''4_\smuflScript "stringsOverpressureUpBow" c''4\smuflScript "noSuchGlyph" }""",
            "small": r"""\new Staff \with { \magnifyStaff #1/2 }
                          { c''4\smuflScript "stringsOverpressureUpBow" }""",
            "none": r"""{ c''4\smuflScript "stringsUpBow" }"""}
        runs = self.run_all({name: sources[name] for name in ("a", "small")}, self.head(on=False))
        bare = tool.settings(on=False) + "\\layout { \\context { \\Staff \\omit Clef } }\n"
        runs.update(self.run_all({"none": sources["none"]}, bare))
        box = SHAPES["stringsOverpressureUpBow"]
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                run = runs[version, "a"][0]
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(run.warnings, ("smufl: \\smuflScript: unknown glyph name noSuchGlyph: not in "
                                                f"SMuFL 1.4, not declared by {FAMILY}",))
                scripts = [p for p in run.printed if p.grob == "Script" and p.smufl]
                self.assertEqual([tuple(c for _f, c, _e in p.smufl) for p in scripts],
                                 [self.codes("stringsOverpressureUpBow")] * 2)
                for got, want in zip(scripts[0].extents, box):
                    self.assertAlmostEqual(got, want, places=3)          # the glyph, at its size
                run = runs[version, "small"][0]                          # on a small staff, small
                self.quiet(run)
                small = [p for p in run.printed if p.grob == "Script" and p.smufl]
                self.assertAlmostEqual(small[0].extents[3] - small[0].extents[1], (box[3] - box[1]) / 2,
                                       places=3)
                run = runs[version, "none"][0]
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(run.warnings, ("smufl: \\smuflScript: no font for stringsUpBow",))

    def test_svg_backend_draws_the_outlines(self):
        source = score(TABLE, r"""\cadenzaOn cih'4 c''4\smuflScript "stringsOverpressureUpBow" """)
        for (version, _), (run, out) in self.run_all({"a": source}, args=("--svg",)).items():
            with self.subTest(version=version):
                self.quiet(run)
                text = (out / "score.svg").read_text(encoding="utf-8")
                self.assertNotRegex(text, "[\ue000-\uf8ff]")     # no private codepoint as text

    def test_the_new_code_compiles_without_messages(self):
        head = self.head("#(set! smufl::compile-warnings 1)\n")
        source = score(TABLE, r"""\cadenzaOn cih'4 c''4\smuflScript "stringsOverpressureUpBow" """)
        for (version, _), (run, _out) in self.run_all({"a": source}, head).items():
            with self.subTest(version=version):
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertNotIn(";;;", run.log)


@unittest.skipUnless(HAVE and PINNED, "pinned LilyPond binaries or fonts not in .cache")
class ExampleTest(discovery.Base):
    def test_microtones_example(self):
        font, profile_file = tool.write_profile("bravura", self.tmp)
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                out = self.tmp / version
                run = tool.compile_(version, [ROOT / "examples" / "microtones.ly"], out, None,
                                    args=("-I", str(ROOT / "adapter" / "ly"), "-I", str(font.parent),
                                          "-I", str(self.tmp)))
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                self.assertTrue((out / "microtones.pdf").is_file())
                self.assertTrue((out / "microtones.midi").is_file())


if __name__ == "__main__":
    unittest.main()
