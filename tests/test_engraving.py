"""``engravingDefaults`` in LilyPond: the table, what 2.26.0 and 2.27.6 print (task 07.01), and
what the adapter gives them of the values of a font (task 07.02)."""

import contextlib
import io
import os
import re
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import adapter_check  # noqa: E402
import baseline  # noqa: E402
import engraving_check as tool  # noqa: E402
import test_adapter as adapter_tests  # noqa: E402
import test_font_discovery as discovery  # noqa: E402
from smufl_core import adapterengraving as generator, metadata, profile  # noqa: E402

LENGTHS = set(metadata._ENGRAVING_1_4)          # every entry of SMuFL 1.4 but textFontFamily
DOCUMENT = ROOT / "docs" / "implementation" / "contract" / "07.01-engraving-defaults.md"
SOURCES = {v: baseline.CACHE / "src" / f"lilypond-{v}" for v in tool.VERSIONS}
HAVE = all(baseline.binary(v).exists() for v in tool.VERSIONS)


def targets():
    return [(p["key"], t) for p in tool.table()["parameters"] for t in p["targets"]
            if "grob" in t]


class TableTest(unittest.TestCase):
    def test_every_entry_of_the_specification_once(self):
        keys = [p["key"] for p in tool.table()["parameters"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(set(keys), LENGTHS | {"textFontFamily"})

    def test_every_entry_is_complete(self):
        table = tool.table()
        for p in table["parameters"]:
            with self.subTest(p["key"]):
                self.assertIn(p["status"], table["statuses"])
                self.assertTrue(p["source"])
                self.assertEqual(bool(p["targets"]), p["status"] != "unsupported")
                if p["status"] != "supported":
                    self.assertTrue(p["limits"])
                if p["key"] in LENGTHS:
                    self.assertTrue(p["lilypondDefault"])
                    for target in p["targets"]:
                        self.assertIn(target["unit"], table["units"])
                        if "procedureFails" in target:
                            self.assertIn(target["procedureFails"], table["procedureFails"])

    def test_the_scheme_converts_every_unit_of_the_table(self):
        converted = re.findall(r"^\s+\(\(([a-z-]+)\) ", tool.UNITS.read_text(encoding="utf-8"), re.M)
        self.assertEqual(sorted(converted), sorted(tool.table()["units"]))

    def test_measures_and_test_values_cover_every_length(self):
        self.assertEqual(set(tool.MEASURES), LENGTHS)
        self.assertEqual(set(tool.SYNTHETIC), LENGTHS)
        values = sorted(tool.SYNTHETIC.values())
        self.assertTrue(all(b - a > tool.TOLERANCE for a, b in zip(values, values[1:])))
        for key, value in tool.SYNTHETIC.items():     # else no override would look applied
            for default in tool.parameters()[key]["lilypondDefault"]:
                self.assertGreater(abs(value - default), tool.TOLERANCE, key)

    def test_every_target_is_set_and_the_conditional_ones_last(self):
        for font in tool.FONTS:             # the metadata list the keys in their own order
            values = tool.metadata_values(font)
            text = tool.overrides(values)
            for key, target in targets():
                if key in values:
                    name = f"\\override {target['grob']}.{target['property']} = "
                    self.assertIn(name, text, f"{font} {key}")
            always = text.index("\\override BarLine.hair-thickness = #(engraving-always")
            only = text.index("\\override BarLine.hair-thickness = #(engraving-for")
            self.assertLess(always, only, font)
        self.assertNotIn("\\override Score.", tool.overrides(tool.SYNTHETIC))

    def test_the_document_lists_the_table(self):
        rows = dict(re.findall(r"^\| `(\w+)` \| (\w+) \|", DOCUMENT.read_text(encoding="utf-8"), re.M))
        self.assertEqual(rows, {p["key"]: p["status"] for p in tool.table()["parameters"]})


@unittest.skipUnless(all(d.is_dir() for d in SOURCES.values()), "LilyPond sources not in .cache/src")
class SourceTest(unittest.TestCase):
    def test_every_source_reference_is_there(self):
        for version, folder in SOURCES.items():
            for p in tool.table()["parameters"]:
                for reference in p["source"]:
                    with self.subTest(version=version, key=p["key"], file=reference["file"]):
                        text = (folder / reference["file"]).read_text(encoding="utf-8")
                        self.assertIn(reference["find"], text)


@unittest.skipUnless(HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1",
                     "pinned LilyPond binaries not in .cache")
class LilyPondTest(unittest.TestCase):
    def grobs(self, version, music, settings=""):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp).resolve() / "case.ly"
            source.write_text('\\version "2.26.0"\n' + music + "\n", encoding="utf-8")
            return tool.compile_(version, source, Path(tmp) / "out", settings)

    def test_what_is_printed_is_what_the_table_asks(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = tool.check()
        self.assertEqual(status, 0, output.getvalue())

    def test_the_measures_see_a_value_that_was_not_applied(self):
        scenario = tool.scenarios()[1]
        with tempfile.TemporaryDirectory() as tmp:
            grobs = tool.compile_(tool.VERSIONS[0], tool.source_of(scenario), tmp)
        self.assertEqual(len(tool.compare(scenario, grobs)), len(LENGTHS))

    def test_every_size_the_bar_line_code_reads_is_in_the_table(self):
        """LilyPond may keep a distance of bar lines in a property of its own, like
        segno-kern for the two thin lines of a segno (GATE-07)."""
        table = {t["property"] for s in tool.parameters().values() for t in s["targets"]
                 if t.get("grob") == "BarLine"}
        elsewhere = {"thickness"}       # that of VoltaBracket, read to shorten it
        for version in tool.VERSIONS:
            share = baseline.binary(version).parents[1] / "share" / "lilypond" / version
            text = (share / "scm" / "lily" / "bar-line.scm").read_text(encoding="utf-8")
            read = set(re.findall(r"ly:grob-property [a-z-]+ '([a-z-]*(?:kern|thickness|gap))\b", text))
            with self.subTest(version=version):
                self.assertIn("segno-kern", read)
                self.assertEqual(sorted(read - table - elsewhere), [])

    def test_every_text_object_has_its_box_decided(self):
        """textEnclosureThickness goes to what carries text instructions. Each other object
        that prints text is named here with why not: one of a new version fails until someone
        decides for it (GATE-07)."""
        left_out = {
            "numbers": "BarNumber CenteredBarNumber MultiMeasureRestNumber TupletNumber "
                       "DoublePercentRepeatCounter PercentRepeatCounter MeasureCounter "
                       "LyricRepeatCount StanzaNumber",
            "names and words": "InstrumentName LyricText NoteName ChordName GridChordName BassFigure",
            "fingerings": "Fingering StringNumber StrokeFinger",
            "dynamics": "DynamicText DynamicTextSpanner",
            "their thickness is that of a line": "BendSpanner MeasureSpanner OttavaBracket "
                                                 "VoltaBracket HorizontalBracketText",
            "annotations and editing aids": "BalloonText Footnote ControlPoint ControlPolygon",
            "glyphs": "BreathingSign ClefModifier CodaMark SegnoMark Divisio StaffEllipsis "
                      "TabNoteHead SustainPedal",     # the pedal: its print draws "Ped." as glyphs
        }
        excluded = set(" ".join(left_out.values()).split())
        table = {t["grob"] for t in tool.parameters()["textEnclosureThickness"]["targets"]}
        self.assertEqual(table, set(tool.TEXT_BOXES))
        script = ("#(for-each (lambda (e) (if (memq 'text-interface (assq-ref (assq-ref (cdr e) "
                  "'meta) 'interfaces)) (format #t \"T ~a\\n\" (car e)))) all-grob-descriptions)\n")
        for version in tool.VERSIONS:
            with self.subTest(version=version), tempfile.TemporaryDirectory() as tmp:
                source = Path(tmp).resolve() / "case.ly"
                source.write_text('\\version "2.26.0"\n' + script, encoding="utf-8")
                result = baseline.run([str(baseline.binary(version)), "-o", tmp, str(source)], cwd=tmp)
                printing = {t.split()[1] for t in result.stdout.splitlines() if t.startswith("T ")}
                self.assertGreater(len(printing), 40, result.stderr[-2000:])
                self.assertEqual(sorted(printing - table - excluded), [])
                self.assertEqual(sorted(table & excluded), [])

    def test_procedure_fails_where_lilypond_multiplies(self):
        for version in tool.VERSIONS:
            share = baseline.binary(version).parents[1] / "share" / "lilypond" / version
            text = (share / "ly" / "music-functions-init.ly").read_text(encoding="utf-8")
            for function in ("magnifyMusic", "magnifyStaff"):
                body = re.search(rf"^{function} =\n.*?^   #}}\)", text, re.M | re.S).group(0)
                body = re.sub(r"^\s*;.*$", "", body, flags=re.M)       # commented out
                multiplied = set(re.findall(r"\(([A-Z]\w+) ([a-z-]+)\)", body))
                if function == "magnifyMusic":          # done apart, by scale-beam-thickness
                    multiplied.add(("Beam", "beam-thickness"))
                for key, target in targets():
                    with self.subTest(version=version, function=function, key=key,
                                      grob=target["grob"], property=target["property"]):
                        self.assertEqual((target["grob"], target["property"]) in multiplied,
                                         target.get("procedureFails") == function)

    def test_magnify_music_marks_the_properties_it_does_not_shrink(self):
        for version in tool.VERSIONS:
            share = baseline.binary(version).parents[1] / "share" / "lilypond" / version
            text = (share / "ly" / "music-functions-init.ly").read_text(encoding="utf-8")
            body = re.search(r"\(define unshrinkable-props\n.*?\n\s*\)\)", text, re.S).group(0)
            kept = set(re.findall(r"\(([A-Z]\w+) ([a-z-]+)\)", re.sub(r";.*", "", body)))
            self.assertIn(("Stem", "thickness"), kept)
            for key, target in targets():
                with self.subTest(version=version, key=key, grob=target["grob"],
                                  property=target["property"]):
                    self.assertEqual(target.get("magnifyMusic"),
                                     "grow" if (target["grob"], target["property"]) in kept else None)

    def test_what_each_version_does_with_a_procedure_there(self):
        plain = "#(lambda (g) {0})"
        transformer = "#(grob-transformer '{1} (lambda (g old) {0}))"
        cases = (       # context command, property, value: versions that fail
            (r"\magnifyMusic #0.63", "Stem.thickness", plain, ("2.26.0",)),
            (r"\magnifyMusic #0.63", "Stem.thickness", transformer, tool.VERSIONS),
            (r"\magnifyMusic #0.63", "Beam.beam-thickness", plain, tool.VERSIONS),
            (r"\magnifyStaff #2/3", "BarLine.hair-thickness", plain, ("2.26.0",)),
            (r"\magnifyStaff #2/3", "BarLine.hair-thickness", transformer, tool.VERSIONS),
        )
        for command, name, value, failing in cases:
            value = value.format("0.5", name.split(".")[1])
            start = rf"\new Staff \with {{ \override {name} = {value} }} "
            music = (rf"{start}{{ {command} {{ c''8 d'' }} }}" if "Music" in command
                     else rf"{start}{{ {command} c''1 }}")
            for version in tool.VERSIONS:
                with self.subTest(version=version, command=command, name=name, value=value):
                    if version in failing:
                        with self.assertRaises(RuntimeError):
                            self.grobs(version, music)
                    else:
                        self.assertTrue(self.grobs(version, music))

    def test_the_box_of_a_markup_takes_no_procedure(self):
        music = (r"{ \override Score.RehearsalMark.thickness = #(lambda (g) 1.0)"
                 r' \mark \markup \box "A" c' + "''1 }")
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                with self.assertRaises(RuntimeError):
                    self.grobs(version, music)

    def test_2_26_ignores_the_context_name_inside_its_own_block(self):
        settings = "\\layout { \\context { \\Score \\override Score.Stem.thickness = #5 } }\n"
        widths = {}
        for version in tool.VERSIONS:
            found = tool.measure("stemThickness", self.grobs(version, "{ c''4 }", settings))
            widths[version] = round(found[0], 4)
        self.assertEqual(widths, {"2.26.0": 0.13, "2.27.6": 0.5})


class AdapterDataTest(unittest.TestCase):
    """engraving.smufl.scm says what the table says, and nothing else."""

    def test_versioned_file_is_what_the_generator_writes(self):
        data = generator.OUTPUT.read_bytes()
        self.assertEqual(data, generator.generate())
        self.assertIsNone(profile.check(data, profile.load_schema(generator.SCHEMA)))

    def test_every_length_has_a_range_and_every_grob_target_is_written(self):
        text = generator.OUTPUT.read_text(encoding="utf-8")
        for p in tool.table()["parameters"]:
            if p["key"] not in LENGTHS:
                self.assertNotIn(p["key"], text)
                continue
            with self.subTest(p["key"]):
                low, high = p["range"]
                self.assertTrue(0 <= low < high)
                self.assertEqual(text.count(f"({p['key']} (range "), 1)
                for target in p["targets"]:
                    self.assertIn(f"{target['grob']} {target['property']} {target['unit']}", text)
        for font in tool.FONTS:                 # the values of the pinned fonts are all applied
            for key, value in tool.metadata_values(font).items():
                low, high = tool.parameters()[key]["range"]
                self.assertTrue(low <= value <= high, f"{font} {key} {value}")

    def test_magnify_staff_marks_the_properties_it_multiplies(self):
        for key, target in targets():
            self.assertEqual("magnifyStaff" in target, target.get("procedureFails") == "magnifyStaff",
                             f"{key} {target['grob']}.{target['property']}")


# Values unlike those of LilyPond and unlike one another
ONE = {k: v for k, v in tool.SYNTHETIC.items() if k != "dashedBarlineGapLength"}
TWO = {**ONE, "stemThickness": 0.2, "staffLineThickness": 0.12, "thinBarlineThickness": 0.25}
ALONE = r"\override Stem.thickness = #2.0 "     # a value of the user, in staff lines
MISSING = r"does not have \w+; Emmentaler is used"   # the synthetic fonts have few glyphs


@unittest.skipUnless(HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1",
                     "pinned LilyPond binaries not in .cache")
class AppliedTest(discovery.Base):
    """The adapter with synthetic fonts, so that no font has to be fetched."""

    make_font = adapter_tests.LilyPondTest.make_font

    def setUp(self):
        super().setUp()
        self.one = self.make_font(defaults=ONE)
        self.two = self.make_font("Smuflother", "other", cff=b"Two2", defaults=TWO)

    def head(self, font, options="", size=20, on=True):
        file, profile_file = font
        text = f"#(set-global-staff-size {size})\n" if size != 20 else ""
        text += f"\\include {adapter_check.scheme_string(adapter_check.ADAPTER)}\n" + options
        text += f"\\smuflLoad {adapter_check.scheme_string(file)} {adapter_check.scheme_string(profile_file)}\n"
        return text + ("\\layout { \\context { \\Score \\smuflOn } }\n" if on else "")

    def fonts(self):
        """``one`` and ``two`` defined, and nothing switched on."""
        text = f"\\include {adapter_check.scheme_string(adapter_check.ADAPTER)}\n"
        for name, font in (("one", self.one), ("two", self.two)):
            file, profile_file = map(adapter_check.scheme_string, font)
            text += f"{name} = \\smuflFont {file} {profile_file}\n"
        return text

    def grobs(self, cases, allow=MISSING):
        """``{(version, name): grobs}`` of ``{name: (settings, music)}``."""
        jobs = [(v, n) for v in tool.VERSIONS for n in cases]
        boxes = adapter_check.glyph_boxes(self.one[1])

        def one(job):
            version, name = job
            settings, music = cases[name]
            out = Path(tempfile.mkdtemp(prefix=f"{version}-", dir=self.tmp))
            source = out / "score.ly"
            source.write_text('\\version "2.26.0"\n' + music + "\n", encoding="utf-8")
            return tool.compile_(version, source, out, settings, boxes, allow)

        with ThreadPoolExecutor(max_workers=4) as pool:
            return dict(zip(jobs, pool.map(one, jobs)))

    def sizes(self, grobs, key):
        """Sizes of ``key``, from left to right."""
        found = []
        for grob in sorted(grobs, key=lambda g: (g.system, g.x)):
            found += [round(v, 3) for v in tool.measure(key, [grob])]
        return found

    def expect(self, cases, head, key="stemThickness"):
        """``cases`` = ``{name: (music, sizes)}``, all with the settings ``head``."""
        compiled = self.grobs({name: (head, music) for name, (music, _sizes) in cases.items()})
        for (version, name), grobs in compiled.items():
            with self.subTest(version=version, case=name):
                self.assertEqual(self.sizes(grobs, key), cases[name][1])

    # ---------------------------------------------------------------- what is applied

    def test_every_value_of_the_font_at_every_size(self):
        music, small = tool.CORPUS / "defaults.ly", tool.CORPUS / "magnified.ly"
        cases = {"normal": (music, 1, 20), "16pt": (music, 1, 16), "reduced": (small, 2 / 3, 20),
                 "enlarged": (tool.magnified_source("3/2", self.tmp), 3 / 2, 20)}
        boxes = adapter_check.glyph_boxes(self.one[1])
        head = adapter_tests.SHAPES["noteheadBlack"]
        for version in tool.VERSIONS:
            for name, (source, magnification, size) in cases.items():
                with self.subTest(version=version, case=name):
                    staff = f"#(set-global-staff-size {size})\n"
                    plain = tool.compile_(version, source, self.tmp / version / f"plain-{name}", staff)
                    grobs = tool.compile_(version, source, self.tmp / version / name,
                                          self.head(self.one, size=size), boxes, MISSING)
                    expected = tool.applied(ONE, plain, head[2] - head[0], magnification)
                    # this font has no dots: those of Emmentaler stay where they are
                    expected.pop("repeatBarlineDotSeparation")
                    self.assertEqual(tool.compare_sizes(expected, grobs), [])

    def test_every_bar_line_takes_the_distances_of_what_it_draws(self):
        """Every bar line that LilyPond defines, read from its own sources: dots take the
        distance of the dots, else thick and thin that of the pair, else two thin lines
        theirs; the others keep the kern of LilyPond. The two thin lines under a segno have a
        property of their own, and always take the distance of two thin lines (GATE-07)."""
        hook = ("#(define (bar-kern grob) (format #t \"K\\t~a\\t~a\\t~a\\n\" "
                "(ly:grob-property grob 'glyph-name) (ly:grob-property grob 'kern) "
                "(ly:grob-property grob 'segno-kern)))\n"
                "\\layout { \\context { \\Score \\override BarLine.after-line-breaking = #bar-kern } }\n")
        for version in tool.VERSIONS:
            share = baseline.binary(version).parents[1] / "share" / "lilypond" / version
            definitions = (share / "scm" / "lily" / "bar-line.scm").read_text(encoding="utf-8")
            names = []
            for line in re.findall(r"^\(define-bar-line (.*)\)", definitions, re.M):
                # the bar line, what it becomes at the end and at the beginning of a line
                names += [a[1:-1] for a in re.findall(r'"[^"]*"|#[tf]', line)[:3] if a[0] == '"']
            names = sorted(set(names) - {""})
            self.assertGreater(len(names), 40, version)

            def kern(name):
                drawn = name.split("-")[0]          # what follows "-" is not drawn
                if ":" in drawn:
                    key = "repeatBarlineDotSeparation"
                elif "|." in drawn or ".|" in drawn:
                    key = "thinThickBarlineSeparation"
                elif "||" in drawn:
                    key = "barlineSeparation"
                else:
                    return 3.0                      # the kern of LilyPond
                return ONE[key] / 0.1               # line-thickness is 0.1 spaces at 20 pt

            out = self.tmp / version / "bars"
            out.mkdir(parents=True)
            music = " ".join(f'c\'1 \\bar "{n}"' for n in names) + " c'1"
            (out / "score.ly").write_text(
                '\\version "2.26.0"\n' + self.head(self.one) + hook
                + "{ " + music + " }\n\\layout { line-width = 900\\mm }\n", encoding="utf-8")
            result = baseline.run([str(baseline.binary(version)), "-o", str(out),
                                   str(out / "score.ly")], cwd=out)
            self.assertEqual(result.returncode, 0, result.stderr[-2000:])
            found, segno = {}, set()
            for text in result.stdout.splitlines():
                if text.startswith("K\t"):
                    _, name, value, under = text.split("\t")
                    found.setdefault(name, set()).add(round(float(value), 3))
                    segno.add(round(float(under), 3))
            self.assertEqual(segno, {round(ONE["barlineSeparation"] / 0.1, 3)}, version)
            printed = {n for n in names if n.split("-")[0] not in ("", "x")}    # these two
            self.assertLessEqual(printed, set(found), version)                  # draw nothing
            wrong = {n: sorted(v) for n, v in found.items() if v != {round(kern(n), 3)}}
            self.assertEqual(wrong, {}, version)

    def test_every_box_around_a_text_instruction_takes_the_value_of_the_font(self):
        r"""SMuFL gives textEnclosureThickness to the boxes around text instructions: not
        only rehearsal marks and text scripts (GATE-07)."""
        music = r"""
<<
  \new Staff \with { instrumentName = "" } {
    \mark \markup \box A  c''1^\markup \box B
    R1^\markup \box C
    \textMark \markup \box D  c''1
    \sectionLabel \markup \box E  c''1
    \tempo \markup \box F  c''1
    \jump \markup \box G  c''1
    \set Staff.instrumentCueName = \markup \box H  c''1
  }
  \new Staff \with { aDueText = \markup \box I } \partCombine { c''1*8 } { c''1*8 }
  %% the texts of the pedals are strings of the context: a box is asked with a tweak
  \new Staff \with { pedalSustainStyle = #'text } {
    c''1-\tweak text \markup \box L \sostenutoOn-\tweak text \markup \box M \unaCorda
    c''1\sostenutoOff\treCorde
  }
>>
"""
        texts = {"RehearsalMark", "TextScript", "MultiMeasureRestText", "TextMark",
                 "SectionLabel", "MetronomeMark", "JumpScript", "InstrumentSwitch",
                 "CombineTextScript", "SostenutoPedal", "UnaCordaPedal"}
        cases = {v: (music, texts) for v in tool.VERSIONS}
        # new in 2.27
        cases["2.27.6"] = (music.replace(r"c''1^\markup \box B", r"c''1^\markup \box B "
                                         r"\tempoMark \markup \box J"), texts | {"TempoMark"})
        value = ONE["textEnclosureThickness"]
        for version, (source, expected) in cases.items():
            with self.subTest(version=version):
                out = self.tmp / version / "boxes"
                out.mkdir(parents=True)
                (out / "score.ly").write_text(
                    '\\version "2.26.0"\n' + source + "\n", encoding="utf-8")
                grobs = tool.compile_(version, out / "score.ly", out, self.head(self.one),
                                      adapter_check.glyph_boxes(self.one[1]), MISSING)
                found = {}
                for grob in grobs:
                    frame = tool._frame(grob)
                    if grob.name in expected and frame:
                        found.setdefault(grob.name, set()).update(
                            round(v / grob.space, 3) for v in frame)
                self.assertEqual(found, {name: {value} for name in expected})

    # ---------------------------------------------------------------- precedence

    def test_the_user_comes_before_the_font(self):
        font, staff_line = 0.11, ONE["staffLineThickness"]      # 2.0 staff lines of the font
        user = round(2.0 * staff_line, 3)
        layout = r"\layout { \context { \Score %s } } { c''4 }"
        self.expect({
            "font alone": (layout % r"\smuflOn", [font]),
            "layout before": (layout % (ALONE + r"\smuflOn"), [user]),
            "layout after": (layout % (r"\smuflOn " + ALONE), [user]),
            "music before": (r"{ " + ALONE + r"\smuflOn c''4 }", [user]),
            "music after": (r"{ \smuflOn " + ALONE + r"c''4 }", [user]),
            "with": (r"\new Staff \with { " + ALONE + r"} { \smuflOn c''4 }", [user]),
            "tweak once revert": (r"{ \smuflOn \tweak Stem.thickness #2.0 c''4 c''4 "
                                  r"\once \override Stem.thickness = #2.0 c''4 c''4 "
                                  r"\override Stem.thickness = #2.0 c''4 \revert Stem.thickness c''4 }",
                                  [user, font, user, font, user, font]),
            # the value of LilyPond written again is the user's, not LilyPond's
            "equal to the default": (r"{ \smuflOn \override Stem.thickness = #1.3 c''4 }",
                                     [round(1.3 * staff_line, 3)]),
        }, head=self.head(self.one, on=False))

    def test_what_lilypond_sets_for_itself_stays(self):
        head = self.head(self.one)
        beams = r"{ c''8[ d''] \grace { e''8[ f''] } g''8[ a''] \magnifyMusic #0.63 { c''8[ d''] } }"
        cue = r"{ { c''8[ d''] } \new CueVoice { c''8[ d''] } }"
        # grace 0.384, cue and \magnifyMusic 0.63 0.35: LilyPond's, not the font's
        self.expect({"grace and magnifyMusic": (beams, [0.55, 0.384, 0.55, 0.35]),
                     "cue": (cue, [0.55, 0.35])}, head, "beamThickness")
        context = r"\layout { \context { \Staff \override Stem.thickness = #3 } } { c''4 }"
        self.expect({"a context definition": (context, [round(3 * ONE["staffLineThickness"], 3)])},
                    head)

    def test_magnify_music_keeps_the_values_of_the_font(self):
        r"""\magnifyMusic writes again the numbers of LilyPond for stems, slurs and ties: under
        1 as they are, over 1 multiplied. They are not someone's: counted in the staff lines
        of the font they made the stems thicker inside than outside (task 07.03)."""
        head = self.head(self.one)
        stem, line = ONE["stemThickness"], ONE["staffLineThickness"]
        music = r"{ c''4 \magnifyMusic %s { c''4 <c'' e''>4 } c''4 }"
        user = r"\override Stem.thickness = #2.0 "
        reduced = r"\new Staff \with { \magnifyStaff #2/3 } { c''4 \magnifyMusic #0.63 { c''4 } }"
        self.expect({
            "smaller": (music % "#0.63", [stem] * 4),
            "larger": (music % "#1.5", [stem, round(1.5 * stem, 3), round(1.5 * stem, 3), stem]),
            "grace inside": (r"{ \magnifyMusic #0.63 { \grace { d''8 } c''4 } }", [stem, stem]),
            "grace inside, larger": (r"{ \magnifyMusic #1.5 { \grace { d''8 } c''4 } }",
                                     [round(1.5 * stem, 3)] * 2),
            # outside the command the small heads of grace notes say nothing of it
            "number of LilyPond on a grace note": (
                r"{ \grace { \override Stem.thickness = #1.3 d''8 } c''4 }", [round(1.3 * line, 3)] * 2),
            "on a reduced staff": (reduced, [round(1.5 * stem, 3)] * 2),
            "user before": (r"{ " + user + r"\magnifyMusic #0.63 { c''4 } }", [round(2 * line, 3)]),
            "user inside": (r"{ \magnifyMusic #0.63 { " + user + r"c''4 } }", [round(2 * line, 3)]),
            # the one value that cannot be told from that of the command: the number of
            # LilyPond written on notes of another size than their staff
            "number of LilyPond inside": (
                r"{ \magnifyMusic #0.63 { \override Stem.thickness = #1.3 c''4 } }", [stem]),
        }, head)

        curves = (r"{ \magnifyMusic %s { c''4( d'') e''4\( f''\) g''4~ g'' a''4\repeatTie "
                  r"b''4\laissezVibrer } }")
        for key, count in (("slurEndpointThickness", 2), ("slurMidpointThickness", 2),
                           ("tieEndpointThickness", 3), ("tieMidpointThickness", 3)):
            self.expect({"smaller": (curves % "#0.63", [ONE[key]] * count),
                         "larger": (curves % "#1.5", [round(1.5 * ONE[key], 3)] * count)},
                        head, key)

    # ---------------------------------------------------------------- scope

    def test_each_staff_takes_the_values_of_its_font(self):
        two = r"<< \new Staff { c''4 } \new Staff \with { \smuflStaffUse \two } { s4 c''4 } >>"
        staves = (r"<< \new Staff \with { \smuflStaffUse \one } { c''4 } "
                  r"\new Staff \with { \smuflStaffUse \two } { s4 c''4 } >>")
        score = r"\layout { \context { \Score \smuflUse \one } } "
        lilypond = 0.13
        cases = {
            "staff over score": (score + two, [0.11, 0.2]),
            "staves alone": (staves, [0.11, 0.2]),
            "one staff": (two, [lilypond, 0.2]),
            "no font": ("{ c''4 }", [lilypond]),
            # the staff keeps its lines, made with the font: the stems of LilyPond follow them
            "off and on": (r"{ \smuflUse \one c''4 \smuflOff c''4 \smuflUse \two c''4 \smuflUse ##f c''4 }",
                           [0.11, round(1.3 * 0.15, 3), 0.2, round(1.3 * 0.15, 3)]),
            # switched on after the staff began: the stems of the font, on the lines of LilyPond
            "in the middle": (r"{ c''4 \smuflUse \one c''4 }", [lilypond, 0.11]),
            "paper variable": (r"\paper { smufl-font = \two } "
                               r"\layout { \context { \Score \smuflByVariable } } { c''4 }", [0.2]),
        }
        self.expect(cases, self.fonts())
        lines = lambda top, bottom: [top] * 5 + [bottom] * 5
        self.expect({"staff over score": (score + two, lines(0.15, 0.12)),
                     "one staff": (two, lines(0.1, 0.12))}, self.fonts(), "staffLineThickness")

    # ---------------------------------------------------------------- absent, zero, out of range

    def test_what_a_font_does_not_give_stays_lilyponds(self):
        source = tool.CORPUS / "defaults.ly"
        only = self.make_font("Smuflonly", "only", cff=b"Onl1", defaults={"hairpinThickness": 0.25})
        none = self.make_font("Smuflnone", "none", cff=b"Non1")
        head = adapter_tests.SHAPES["noteheadBlack"]
        for version in tool.VERSIONS:
            plain = tool.compile_(version, source, self.tmp / version / "plain")
            for name, font, values in (("one value", only, {"hairpinThickness": 0.25}), ("none", none, {})):
                with self.subTest(version=version, font=name):
                    grobs = tool.compile_(version, source, self.tmp / version / name.replace(" ", "-"),
                                          self.head(font), adapter_check.glyph_boxes(font[1]), MISSING)
                    expected = tool.applied(values, plain, head[2] - head[0])
                    expected.pop("repeatBarlineDotSeparation")
                    self.assertEqual(tool.compare_sizes(expected, grobs), [])

    def test_a_ledger_line_is_never_longer_than_that_of_lilypond(self):
        head = adapter_tests.SHAPES["noteheadBlack"]
        longest = tool.LEDGER_FRACTION * (head[2] - head[0])          # 0.375
        for name, asked, printed in (("shorter", 0.2, 0.2), ("longer", 0.6, longest)):
            font = self.make_font(f"Smufl{name}", name, cff=name[:4].encode(),
                                  defaults={"legerLineExtension": asked})
            compiled = self.grobs({name: (self.head(font), r"{ a''4 r4 }")})
            for (version, _name), grobs in compiled.items():
                with self.subTest(version=version, asked=asked):
                    found = {round(v, 3) for v in tool.measure("legerLineExtension", grobs)}
                    self.assertEqual(found, {round(printed, 3)})

    def test_zero_is_a_value_and_out_of_range_is_not(self):
        zero = {"slurEndpointThickness": 0, "legerLineExtension": 0, "barlineSeparation": 0}
        outside = {"stemThickness": 0, "staffLineThickness": 50, "beamThickness": 3}
        font = self.make_font("Smuflzero", "zero", cff=b"Zer0", defaults={**zero, **outside})
        music = r"{ c''4( d'') a''4 r4 \bar " + '"||"' + r" c''8[ d''] r4 r2 }"
        warned = r"engraving default (stemThickness 0|staffLineThickness 50|beamThickness 3) is outside"
        compiled = self.grobs({"zero": (self.head(font), music)}, allow=f"{MISSING}|{warned}")
        wanted = {"slurEndpointThickness": 0.0, "legerLineExtension": 0.0, "barlineSeparation": 0.0,
                  "stemThickness": 0.13, "staffLineThickness": 0.1, "beamThickness": 0.48}
        for (version, _name), grobs in compiled.items():
            for key, size in wanted.items():
                with self.subTest(version=version, key=key):        # all the grobs: a ledger
                    found = {round(v, 3) for v in tool.measure(key, grobs)}     # needs its head
                    self.assertEqual(found, {size})

    def test_warning_fallback_and_the_option_off(self):
        font = self.make_font("Smuflbad", "bad", cff=b"Bad1", defaults={"stemThickness": 9})

        def run(version, name, options):
            out = self.tmp / version / name
            out.mkdir(parents=True)
            source = out / "score.ly"
            source.write_text('\\version "2.26.0"\n{ c\'\'4 }\n', encoding="utf-8")
            return adapter_check.compile_(version, [source], out, self.head(font, options))

        for version in tool.VERSIONS:
            with self.subTest(version=version):
                warned = run(version, "default", "")
                self.assertEqual(warned.exit_code, 0, warned.log)
                self.assertEqual([w for w in warned.warnings if "engraving default" in w],
                                 ["smufl: Smuflbad: engraving default stemThickness 9 is outside "
                                  "0.01..1; LilyPond's default is used"])
                refused = run(version, "error", "\\smuflSet fallback error\n")
                self.assertNotEqual(refused.exit_code, 0)
                self.assertIn("engraving default stemThickness 9 is outside", refused.log)
                off = run(version, "off", "\\smuflSet engraving-defaults lilypond\n")
                self.assertEqual(off.exit_code, 0, off.log)
                self.assertNotIn("engraving default", off.log)

    def test_two_loads_of_one_font_keep_their_own_choice(self):
        file, profile_file = map(adapter_check.scheme_string, self.one)
        head = (f"\\include {adapter_check.scheme_string(adapter_check.ADAPTER)}\n"
                f"one = \\smuflFont {file} {profile_file}\n"
                "\\smuflSet engraving-defaults lilypond\n"
                f"two = \\smuflFont {file} {profile_file}\n")
        self.expect({"same files": (r"{ \smuflUse \one c''4 \smuflUse \two c''4 \smuflUse \one c''4 }",
                                    [0.11, round(1.3 * 0.15, 3), 0.11])}, head)


if __name__ == "__main__":
    unittest.main()
