"""The svg backend of LilyPond with outline files (SVG.02, ADR-0016), 2.26.0 and 2.27.6.

The fonts are those of test_adapter: every glyph is a rectangle, so where each outline must
be is known from the profile. The geometry of the pinned fonts is measured by
experiments/svg.01.
"""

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
import output_check as output  # noqa: E402
import test_adapter as adapter_test  # noqa: E402
import test_font_discovery as discovery  # noqa: E402
from smufl_core import build as b, fontcache as fc, outlinefile  # noqa: E402

FAMILY, SHAPES = adapter_test.FAMILY, adapter_test.SHAPES
LOAD = '\\smuflLoad "{}" "{}"'
ON = r"\layout { \context { \Score \smuflOn } }"
# key, time signature, accidentals, a word of dynamics, flag, rest, script, another clef, a small
# size, a colour, output attributes and a glyph by name: what the adapter draws in its ways
MUSIC = r"""
{ \key g \major \time 12/8 c''4.-> \mf fis'!8 g'1
  | \once \override NoteHead.output-attributes = #'((class . "chosen"))
    \once \override NoteHead.color = #red c'4 c'4 r1 | c'2 c'1 | \clef bass c1. | \tiny c4. }
\markup \smuflGlyph "gClef"
"""
# after \smuflLoad: says which strings are translated into the commands of a stencil
COUNT = r"""#(let ((translate smufl::path-commands))
  (set! smufl::path-commands
        (lambda (text scale) (format (current-error-port) "CONVERT ~a\n" text) (translate text scale))))
"""
GLYPH_PATH = re.compile(r'<path stroke-width="0" [^>]*?d="([^"]*)"[^>]*?(?:/>|></path>)\n')
GLYPH_TEXT = re.compile(r'<text font-family="[^"]*" font-size="([\d.]+)" [^>]*>\n'
                        r'<tspan>([\ue000-\uf8ff])</tspan>\n</text>\n')
PLACED = r'<g transform="translate\(([-\d.]+), ([-\d.]+)\)[^"]*">\n'


def box(d):
    """(x0, y0, x1, y1) of a path of straight lines, as the svg backend writes it."""
    numbers = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", d)]
    xs, ys = numbers[0::2], numbers[1::2]
    return min(xs), min(ys), max(xs), max(ys)


@unittest.skipUnless(adapter_test.HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1",
                     "pinned LilyPond binaries not in .cache")
class OutlinesTest(discovery.Base):
    make_font = adapter_test.LilyPondTest.make_font
    printed = adapter_test.LilyPondTest.printed

    def setUp(self):
        super().setUp()
        self.font, self.profile = self.make_font()
        self.outlines = self.write_outlines(self.font, self.profile)

    def write_outlines(self, font, profile_file):
        meta = font.with_name("meta.json")
        data = outlinefile.generate(fc.FontCache(self.catalog()).load(font, meta), self.catalog())
        path = outlinefile.name_for(profile_file)
        path.write_bytes(data)
        return path

    def beside(self, name, data):
        """A copy of the profile in a folder of its own, with ``data`` as its outline file."""
        path = self.put(f"{name}/font.smufl.scm", self.profile.read_bytes())
        if data is not None:
            self.put(f"{name}/font.outlines.scm", data)
        return path

    def load(self, profile_file=None, font=None, before=""):
        return tool.settings(on=False) + before + LOAD.format(font or self.font, profile_file or self.profile) + "\n"

    def compile(self, documents, music=MUSIC, args=("--svg",), source=None):
        """``{(version, name): (Run, directory)}``: one source, the text of ``documents`` included
        from outside, so that the files of two of them differ only by what they set."""
        source = source or self.put("score.ly", ('\\version "2.26.0"\n' + music).encode())
        jobs = [(v, n) for v in tool.VERSIONS for n in documents]

        def one(job):
            version, name = job
            out = self.tmp / version / name
            return tool.compile_(version, [source], out, documents[name], args=args), out

        with ThreadPoolExecutor(max_workers=2) as pool:
            return dict(zip(jobs, pool.map(one, jobs)))

    @staticmethod
    def svg(out):
        return "".join(p.read_text(encoding="utf-8") for p in output.pages_of(out, "score", "svg"))

    def test_outlines_take_the_place_of_the_text(self):
        found = self.compile({"outlines": self.load() + ON,
                              "text": self.load(before=output.SVG_TEXT) + ON},
                             args=("--svg", "-dpoint-and-click"))
        registry = self.catalog().registry
        # in the font of the tests the rectangles are whole font units, 250 to the staff space
        shapes = {chr(registry.glyphs[n].codepoint): [round(x * 250) / 250 for x in v] for n, v in SHAPES.items()}
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                runs = [found[version, n] for n in ("outlines", "text")]
                for run, _out in runs:
                    self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(runs[0][0].warnings, runs[1][0].warnings)    # the glyphs it lacks
                drawn, text = (self.svg(out) for _run, out in runs)
                # no private codepoint, no font, no reference to anything outside
                self.assertFalse([c for c in drawn if 0xE000 <= ord(c) <= 0xF8FF])
                self.assertNotIn(FAMILY, drawn)
                for _run, out in runs:
                    for page in output.pages_of(out, "score", "svg"):
                        self.assertEqual(output.read_svg(page)["outside"], [])
                links = [re.findall(r'xlink:href="([^"]*)"', t) for t in (drawn, text)]
                self.assertEqual(links[0], links[1])
                self.assertGreaterEqual(len(links[0]), 15)
                for t in (drawn, text):
                    self.assertEqual(t.count('class="chosen"'), 1)
                # everything but the glyphs is the same
                self.assertEqual(GLYPH_PATH.sub("GLYPH\n", drawn), GLYPH_TEXT.sub("GLYPH\n", text))
                # and every outline is where the glyph was: same origin, the box of the profile
                wanted = [(m[0], m[1], float(m[2]), m[3]) for m in re.findall(PLACED + GLYPH_TEXT.pattern, text)]
                got = re.findall(PLACED + GLYPH_PATH.pattern, drawn)
                self.assertEqual(len(got), len(wanted))
                self.assertEqual(len(got), len(GLYPH_PATH.findall(drawn)))
                self.assertGreater(len({c for *_, c in wanted}), 10)
                for (x, y, d), (tx, ty, size, char) in zip(got, wanted):
                    self.assertEqual((x, y), (tx, ty))
                    x0, y0, x1, y1 = shapes[char]
                    k = size / 4
                    for a, w in zip(box(d), (x0 * k, -y1 * k, x1 * k, -y0 * k)):
                        self.assertAlmostEqual(a, w, delta=0.001, msg=f"{char!r} {box(d)} at {size}")

    def test_without_a_usable_file_the_score_stays_in_emmentaler(self):
        good = self.outlines.read_bytes()

        def swap(old, new):
            self.assertIn(old, good)
            return good.replace(old, new, 1)

        head = re.search(rb"\(noteheadBlack [^\n]*\n", good)[0]
        broken = {
            "absent": (None, "no outline file .*absent/font.outlines.scm"),
            "truncated": (good[:-5], "invalid outline file .*: unterminated at"),
            "huge": (good + b" " * outlinefile.load_schema().limits.bytes,
                     "invalid outline file .*: file-too-large at"),
            "wrong-root": (self.profile.read_bytes(), "invalid outline file .*: (too-deep|wrong-root) at"),
            "character": (swap(b'(noteheadBlack "M', b'(noteheadBlack "Q'), "bad-value at glyphs/noteheadBlack"),
            "other-font": (re.sub(rb'\(sha256 "....', b'(sha256 "0000', good), "other-font at font/sha256"),
            "other-size": (re.sub(rb"\(size \d+\)", b"(size 5)", good), "other-font at font/size"),
            "other-units": (swap(b"(units-per-em 1000)", b"(units-per-em 2048)"),
                            "other-font at font/units-per-em"),
            "missing-glyph": (swap(head, b""), "missing-glyph at glyphs/noteheadBlack"),
        }
        documents = {name: self.load(self.beside(name, data)) + ON for name, (data, _) in broken.items()}
        documents["plain"] = tool.settings(on=False)
        documents["error"] = self.load(self.beside("error", good[:-5]), before="\\smuflSet fallback error\n") + ON
        # without \smuflGlyph, which warns again when there is no font
        found = self.compile(documents, music=MUSIC.replace('\\markup \\smuflGlyph "gClef"', ""))
        for version in tool.VERSIONS:
            plain = self.svg(found[version, "plain"][1])
            for name, (_, message) in broken.items():
                run, out = found[version, name]
                with self.subTest(version=version, case=name):
                    self.assertEqual((run.exit_code, len(run.warnings)), (0, 1), run.log)
                    self.assertRegex(run.warnings[0], output.REFUSAL + ".*" + message)
                    self.assertIn("python3 -m smufl_core outlines", run.warnings[0])
                    self.assertIn("the score stays in Emmentaler", run.warnings[0])
                    self.assertEqual(self.svg(out), plain)
            run = found[version, "error"][0]
            with self.subTest(version=version, case="fallback error"):
                self.assertNotEqual(run.exit_code, 0)
                self.assertIn("unterminated at", run.log)

    def test_a_bad_outline_refuses_the_whole_score(self):
        """Regression: a string was once read only when its glyph was first drawn, and a bad
        one left a score with the glyphs before it in the font and the rest in Emmentaler."""
        good = self.outlines.read_bytes()
        strings = {name.decode(): text.decode() for name, text in re.findall(rb'\((\w+) "([^"]*)"\)', good)}

        def cut(name):
            """The file with the last Z of one string gone: the schema accepts it, the path not."""
            bad = re.sub(rb'(\(' + name.encode() + rb' "[^"]*)Z"', rb'\1"', good)
            self.assertNotEqual(bad, good)
            return bad

        late, unused = "dynamicForte", "restHalf"     # the last glyph to be drawn; a rest MUSIC has not
        documents = {
            "valid": self.load() + COUNT + ON,
            "late": self.load(self.beside("late", cut(late))) + COUNT + ON,
            "unused": self.load(self.beside("unused", cut(unused))) + COUNT + ON,
            "all": self.load(self.beside("all", good.replace(b'Z")', b'")'))) + COUNT + ON,
            "error": self.load(self.beside("error", cut(late)), before="\\smuflSet fallback error\n") + ON,
            "plain": tool.settings(on=False)}
        found = self.compile(documents, music=MUSIC.replace('\\markup \\smuflGlyph "gClef"', ""))
        for version in tool.VERSIONS:
            with self.subTest(version=version, case="valid"):
                run, out = found[version, "valid"]
                self.assertEqual(run.exit_code, 0, run.log)
                converted = re.findall(r"^CONVERT (.*)$", run.log, re.M)
                # the glyph to break is drawn, after others; the other one never is
                self.assertGreater(converted.index(strings[late]), 10)
                self.assertNotIn(strings[unused], converted)
                # and only what is drawn is translated, once for each size
                self.assertLess(len(set(converted)), len(set(strings.values()) - {strings[unused]}))
                self.assertLess(len(converted), len(GLYPH_PATH.findall(self.svg(out))))
            plain = self.svg(found[version, "plain"][1])
            for case, name in (("late", late), ("unused", unused), ("all", r"\w+")):
                with self.subTest(version=version, case=case):
                    run, out = found[version, case]
                    self.assertEqual((run.exit_code, len(run.warnings)), (0, 1), run.log)
                    self.assertRegex(run.warnings[0], output.REFUSAL + ".*invalid outline file .*: "
                                                      f"bad-path at glyphs/{name}; ")
                    self.assertIn("the score stays in Emmentaler", run.warnings[0])
                    self.assertNotIn("CONVERT ", run.log)
                    self.assertEqual(self.svg(out), plain)     # not one glyph of the font
            with self.subTest(version=version, case="fallback error"):
                run = found[version, "error"][0]
                self.assertNotEqual(run.exit_code, 0)
                self.assertIn(f"bad-path at glyphs/{late}", run.log)

    def test_text_is_still_given_when_asked_for(self):
        load = '{} = \\smuflFont "{}" "{}"\n'
        music = r"{ \smuflUse \one c''4 \smuflUse \two c''4 }"
        keep, refuse = "\\smuflSet svg-text keep\n", "\\smuflSet svg-text refuse\n"
        documents = {
            name: tool.settings(on=False) + first + load.format("one", self.font, self.profile)
            + second + load.format("two", self.font, self.profile)
            for name, first, second in (("text-first", keep, refuse), ("outline-first", refuse, keep))}
        found = self.compile(documents, music=music)
        for (version, name), (run, out) in found.items():
            with self.subTest(version=version, case=name):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                svg = self.svg(out)
                kinds = [m.lastgroup for m in re.finditer(
                    r"(?P<text><tspan>[\ue000-\uf8ff]</tspan>)|(?P<path><path stroke-width=\"0\")", svg)]
                # clef, time signature and first head with the first font, then the second head
                first, second = ("text", "path") if name == "text-first" else ("path", "text")
                self.assertEqual(kinds, [first, first, first, second])

    def test_two_fonts_and_several_files_in_one_run(self):
        font, path = self.make_font("Other", "other", {**SHAPES, "noteheadBlack": (0, -0.5, 3, 0.5)})
        self.write_outlines(font, path)
        two = (tool.settings(on=False) + 'one = \\smuflFont "{}" "{}"\ntwo = \\smuflFont "{}" "{}"\n'.format(
            self.font, self.profile, font, path))
        music = r"{ \smuflUse \one c''4 \smuflUse \two c''4 \smuflUse ##f c''4 }"
        found = self.compile({"two": two}, music=music)
        for (version, _), (run, out) in found.items():
            with self.subTest(version=version):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                widths = [round(box(d)[2] - box(d)[0], 2) for d in GLYPH_PATH.findall(self.svg(out))]
                self.assertIn(1.5, widths)
                self.assertIn(3.0, widths)
        # the files of one run are those of one run each: with outlines, with text, with neither
        head = tool.settings(on=False, probe=False)
        load = LOAD.format(self.font, self.profile) + "\n"
        documents = {"a": head + load + ON + " { c''4 d'8 }", "b": head + output.SVG_TEXT + load + ON + " { c''4 d'8 }",
                     "c": "{ c''4 d'8 }", "d": head + load + ON + " { c''4 d'8 }"}
        sources = [self.put(f"sources/{n}.ly", ('\\version "2.26.0"\n' + t).encode()) for n, t in documents.items()]
        for version in tool.VERSIONS:
            with self.subTest(version=version, case="one run"):
                alone, together = self.tmp / version / "alone", self.tmp / version / "together"
                for source in sources:
                    run = tool.compile_(version, [source], alone, args=("--svg",))
                    self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                run = tool.compile_(version, sources, together, args=("--svg",))
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                for name in documents:
                    self.assertEqual((together / f"{name}.svg").read_bytes(), (alone / f"{name}.svg").read_bytes(), name)
                self.assertEqual((alone / "a.svg").read_bytes(), (alone / "d.svg").read_bytes())
                self.assertNotEqual((alone / "a.svg").read_bytes(), (alone / "b.svg").read_bytes())

    def test_a_font_that_is_not_switched_on_changes_nothing(self):
        # without \smuflGlyph, which takes the loaded font on its own
        found = self.compile({"plain": tool.settings(on=False), "loaded": self.load()},
                             music=MUSIC.replace('\\markup \\smuflGlyph "gClef"', ""))
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(self.svg(found[version, "loaded"][1]), self.svg(found[version, "plain"][1]))

    def test_other_backends_do_not_look_for_the_file(self):
        # not cairo-pdf: LilyPond alone crashes on the minimal CFF of make_font (contract 05.03)
        targets = ("pdf", "ps", "png", "cairo-png", "cairo-svg")
        source = self.put("score.ly", b'\\version "2.26.0"\n{ c\'\'4. d\'8 r2 }\n')
        hostile = self.beside("hostile", b"not an outline file")
        for target in targets:
            found = self.compile({"with": self.load(hostile) + ON,
                                  "without": self.load(self.beside("none", None)) + ON},
                                 args=output.TARGETS[target], source=source)
            for version in tool.VERSIONS:
                with self.subTest(version=version, target=target):
                    hashes = []
                    for name in ("with", "without"):
                        run, out = found[version, name]
                        self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                        files = sorted(p for p in out.iterdir() if p.name.startswith("score"))
                        self.assertTrue(files)
                        hashes.append([(p.name, baseline.content_hash(p)) for p in files])
                        for p in files:
                            p.unlink()
                    self.assertEqual(hashes[0], hashes[1])


if __name__ == "__main__":
    unittest.main()
