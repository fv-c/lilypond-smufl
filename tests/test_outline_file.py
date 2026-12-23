"""The outline file of a font (SVG.02): what the core writes, and the files that are refused.

Fonts are built in memory, so every expected number is known from the drawing. The pinned
fonts and the LilyPond binaries are used when they are there.
"""

import json
import os
import random
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for entry in (ROOT / "src", ROOT / "tests", ROOT / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

import baseline  # noqa: E402
import profile_corpus as corpus  # noqa: E402
import test_font_discovery as discovery  # noqa: E402
import test_font_metrics as metrics_test  # noqa: E402
from smufl_core import fontcache as fc, outline, outlinefile, profile, sexpr  # noqa: E402

SCHEMA = outlinefile.load_schema()
PINNED = discovery.PINNED
FONTS = {"Bravura": "bravura", "Leland": "leland", "Petaluma": "petaluma"}
NOTEHEAD = metrics_test.NOTEHEAD

# Strings that are closed subpaths, and strings that are not: the same in Python and Scheme.
GOOD = ("M0 0Z", "M0 0L1 1Z", "M-0.5 -12.125C1 2 3 4 5 6Z", "M0 0ZM1 1L2 2C3 3 4 4 5 5Z",
        "M999999999 -999999999.125L0 0Z")
BAD = ("Z", "L0 0Z", "C0 0 0 0 0 0Z", "M0 0", "M0 0L1 1", "M0Z", "M0 0 1Z", "M0 0L1Z", "M0 0C1 2 3 4 5Z",
       "M0  0Z", "M0 0 Z", " M0 0Z", "M0 0Z ", "M 0 0Z", "M01 0Z", "M-0 0Z", "M1.50 0Z", "M1.0 0Z",
       "M0.1234 0Z", "M1234567890 0Z", "M.5 0Z", "M1. 0Z", "M- 0Z", "M1-2 0Z", "M0 0ZL1 1Z",
       "M0 0M1 1Z", "M0 0ZZ", "M0 0Z0", "0 0Z", "M0 0H1Z")


def mutations(count, seed=20261223):
    """Strings one, two or three edits away from a good one, in the characters of the schema."""
    pick = random.Random(seed)
    out = []
    for _ in range(count):
        text = list(pick.choice(GOOD))
        for _ in range(pick.randint(1, 3)):
            at = pick.randrange(len(text) + 1)
            kind = pick.randrange(3)
            if kind == 0:
                text.insert(at, pick.choice("MLCZ0123456789.- "))
            elif text and at < len(text):
                if kind == 1:
                    del text[at]
                else:
                    text[at] = pick.choice("MLCZ0123456789.- ")
        out.append("".join(text) or "Z")
    return out


def names_and_paths(data):
    datum = sexpr.read(data, SCHEMA.limits)
    return [(str(name), text) for name, text in next(x for x in datum[1:] if x[0] == "glyphs")[1:]]


def contours(text):
    """The path string as contours of :mod:`smufl_core.outline`."""
    out = []
    for letter, operands in re.findall(r"([MLCZ])([^MLCZ]*)", text):
        if letter == "Z":
            continue
        if letter == "M":
            out.append([])
        out[-1].append((letter, *map(float, operands.split())))
    return out


class GeneratorTest(discovery.Base):
    def entry(self, glyphs, advances, names, **kw):
        """A font of ``glyphs`` named ``names``, with metadata that box every one of them."""
        registry = self.catalog().registry
        cmap = {registry.glyphs[n].codepoint: i for i, n in enumerate(names, 1)}
        font = self.put("Alpha.otf", metrics_test.font(glyphs, advances, cmap=cmap, **kw))
        meta = self.put("alpha.json", json.dumps({"fontName": "Alpha", "fontVersion": 1.0, "glyphBBoxes": {
            n: {"bBoxSW": [0, 0], "bBoxNE": [1, 1]} for n in names}}).encode())
        return fc.FontCache(self.catalog()).load(font, meta)

    def paths(self, entry):
        data = outlinefile.generate(entry, self.catalog(), SCHEMA)
        self.assertIsNone(outlinefile.check(data, SCHEMA))
        return dict(names_and_paths(data))

    def test_cff_outlines(self):
        m = metrics_test
        two = m.num(0, 0) + m.MOVE + m.num(10, 0) + m.LINE + m.num(100, 0) + m.MOVE \
            + m.num(1, 2, 3, 4, 5, 6) + m.CURVE + m.END
        half = m.num(0.5, -0.125) + m.MOVE + m.num(1.0004, 0) + m.LINE + m.END
        found = self.paths(self.entry([m.rectangle(0, -125, 295, 125), two, half], [500, 295, 111, 2],
                                      ["noteheadBlack", "noteheadHalf", "noteheadWhole"]))
        self.assertEqual(found, {
            "noteheadBlack": "M0 -125L295 -125L295 125L0 125Z",
            "noteheadHalf": "M0 0L10 0ZM110 0C111 2 114 6 119 12Z",
            "noteheadWhole": "M0.5 -0.125L1.5 -0.125Z"})      # at most three decimals

    def test_truetype_outlines_composites_and_bearings(self):
        m = metrics_test
        square = m.square(10, 0, 110, 100)
        # off-curve points: two quadratic curves with an implied point between them
        curved = m.simple([(0, 0, 1), (0, 300, 0), (300, 300, 0), (300, 0, 1)])
        both = m.composite((0x2, 1, 0, 0), (0x2, 1, 200, 50))       # arguments are offsets
        data = [square, curved, both]
        # hmtx puts the first glyph 40 units right of where its points are
        entry = self.entry(data, [500, 120, 300, 320], ["noteheadBlack", "noteheadHalf", "noteheadWhole"],
                           truetype=True, bearings=[0, 50, 0, 10], units_per_em=2048)
        found = self.paths(entry)
        self.assertEqual(found["noteheadBlack"], "M50 0L150 0L150 100L50 100L50 0Z")
        self.assertEqual(found["noteheadHalf"].count("C"), 2)
        self.assertNotIn("Q", found["noteheadHalf"])
        self.assertEqual(found["noteheadHalf"].count("Z"), 1)
        self.assertEqual(found["noteheadWhole"].count("Z"), 2)
        # the cubic curves cover what the quadratic ones do, wherever the glyph is placed
        for gid, name in enumerate(("noteheadBlack", "noteheadHalf", "noteheadWhole"), 1):
            got, want = outline.bounds(contours(found[name])), entry.metrics.glyph(gid).ink.edges
            for a, w in zip(got, want):
                self.assertAlmostEqual(a, w, delta=0.001, msg=f"{name}: {got} != {want}")

    def test_the_quadratic_curve_is_the_same_curve(self):
        text = outlinefile.path_text([[("M", 0, 0), ("Q", 30, 60, 90, 0)]])
        self.assertEqual(text, "M0 0C20 40 50 40 90 0Z")

    def test_glyphs_of_the_profile_with_a_bbox_and_no_others(self):
        m = metrics_test
        names = ["noteheadWhole", "noteheadBlack", "noteheadHalf"]  # the last one draws nothing
        entry = self.entry([m.rectangle(0, 0, 10, 10), m.rectangle(0, 0, 20, 20), m.END], [500, 10, 20, 250], names)
        written = sexpr.read(profile.generate(entry, self.catalog()), profile.load_schema().limits)
        boxed = [str(g[0]) for g in next(x for x in written[1:] if x[0] == "glyphs")[1:]
                 if any(p[0] == "bbox" for p in g[2:])]
        data = outlinefile.generate(entry, self.catalog(), SCHEMA)
        self.assertEqual([n for n, _ in names_and_paths(data)], boxed)
        self.assertEqual(sorted(boxed), ["noteheadBlack", "noteheadWhole"])
        font = {str(x[0]): x[1:] for x in written[1:]}["font"]
        ours = {str(x[0]): x[1:] for x in sexpr.read(data, SCHEMA.limits)[1:]}["font"]
        self.assertEqual({str(k): v for k, v in ours},
                         {str(k): v for k, v in font if k in ("sha256", "size", "units-per-em")})

    def test_the_same_input_gives_the_same_bytes(self):
        shape = metrics_test.rectangle(0, -125, 295, 125)
        first = outlinefile.generate(self.entry([shape], [500, 295], ["noteheadBlack"]), self.catalog(), SCHEMA)
        second = outlinefile.generate(self.entry([shape], [500, 295], ["noteheadBlack"]), self.catalog(), SCHEMA)
        self.assertEqual(first, second)
        self.assertTrue(first.startswith(b"; SMuFL outlines, format 1"))
        self.assertTrue(first.isascii())

    def test_what_cannot_be_written_is_refused(self):
        m = metrics_test
        # a string longer than the schema lets a reader take
        many = [(i % 1000 * 10, i // 1000 * 10 + i % 2, 1) for i in range(12000)]
        entry = self.entry([m.simple(many)], [500, 10], ["noteheadBlack"], truetype=True)
        self.fails("outlines-string-too-long", outlinefile.generate, entry, self.catalog(), SCHEMA)

    def test_name_next_to_the_profile(self):
        for profile_file, want in (("a/bravura.smufl.scm", "a/bravura.outlines.scm"),
                                   ("a/b.scm", "a/b.outlines.scm"), ("a/b.smufl", "a/b.smufl.outlines.scm"),
                                   ("x.smufl.scm.scm", "x.smufl.scm.outlines.scm")):
            self.assertEqual(outlinefile.name_for(profile_file), Path(want), profile_file)

    def test_command_line(self):
        entry = self.entry([metrics_test.rectangle(0, -125, 295, 125)], [500, 295], ["noteheadBlack"])
        out = self.tmp / "out dir é" / "alpha.outlines.scm"
        out.parent.mkdir()

        def run(*args):
            return subprocess.run([sys.executable, "-m", "smufl_core", *args], capture_output=True,
                                  text=True, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
        font, meta = str(entry.file.source), str(self.tmp / "alpha.json")
        done = run("outlines", font, "--metadata", meta, "-o", str(out))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(out.read_bytes(), outlinefile.generate(entry, self.catalog(), SCHEMA))
        done = run("outlines-check", str(out))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("1 glyphs", done.stdout)
        bad = self.put("bad.outlines.scm", out.read_bytes().replace(b'125Z")', b'125")'))
        for path, code in ((bad, "bad-path"), (corpus.CORPUS / "read-eval.scm", "bad-character"),
                           (self.tmp / "nowhere.scm", "unreadable-file")):
            done = run("outlines-check", str(path))
            self.assertEqual(done.returncode, 1, done.stdout)
            self.assertIn(code, done.stderr)
            self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(run("outlines", font, "-o", str(out)).returncode, 2)

    @unittest.skipUnless(all((PINNED / f"{f}.otf").is_file() for f in FONTS), "pinned fonts not in .cache")
    def test_pinned_fonts(self):
        for family, ident in FONTS.items():
            entry = fc.FontCache(self.catalog()).load(PINNED / f"{family}.otf",
                                                      ROOT / "data" / "fonts" / ident / f"{ident}_metadata.json")
            written = sexpr.read(profile.generate(entry, self.catalog()), profile.load_schema().limits)
            boxed = [g for g in next(x for x in written[1:] if x[0] == "glyphs")[1:]
                     if any(p[0] == "bbox" for p in g[2:])]
            data = outlinefile.generate(entry, self.catalog(), SCHEMA)
            found = names_and_paths(data)
            with self.subTest(family):
                self.assertIsNone(outlinefile.check(data, SCHEMA))
                self.assertEqual([n for n, _ in found], [str(g[0]) for g in boxed])
                for (name, text), glyph in list(zip(found, boxed))[::53]:
                    # in staff spaces, the box of the profile
                    box = next(p[1:] for p in glyph[2:] if p[0] == "bbox")
                    got = [v * 4 / entry.metrics.units_per_em for v in outline.bounds(contours(text))]
                    for a, w in zip(got, box):
                        self.assertAlmostEqual(a, w, delta=0.0003, msg=name)
                # well inside the limits: the largest real font has room to grow
                self.assertLess(len(data), SCHEMA.limits.bytes / 4)
                self.assertLess(max(len(t) for _, t in found), 65536 / 4)


def hostile(directory):
    """name -> (file, (code, where) of the schema): variants of one valid outline file."""
    valid = (outlinefile.HEADER + "\n(smufl-outlines\n (format 1 0)\n (generator \"corpus\")\n"
             f" (font (sha256 \"{'a' * 64}\") (size 1000) (units-per-em 1000))\n"
             " (glyphs\n  (gClef \"M0 0L1 0Z\")\n  (noteheadBlack \"M0 0Z\")))\n").encode("ascii")

    def swap(old, new):
        assert valid.count(old) == 1, old
        return valid.replace(old, new)

    where = valid.index(b'"M0 0L1')
    cases = {
        "valid": (valid, None),
        "truncated": (valid[:-4], ("unterminated", len(valid) - 4)),
        "huge": (valid + b" " * SCHEMA.limits.bytes, ("file-too-large", SCHEMA.limits.bytes)),
        "wrong-root": (swap(b"(smufl-outlines", b"(smufl-profile"), ("wrong-root", "")),
        "format": (swap(b"(format 1 0)", b"(format 2 0)"), ("unknown-format", "format")),
        "unknown-field": (swap(b'(generator "corpus")', b'(generator "corpus") (extra 1)'),
                          ("unknown-field", "extra")),
        "no-glyphs": (valid[:valid.index(b" (glyphs")] + b")\n", ("missing-field", "glyphs")),
        "twice": (swap(b"(noteheadBlack ", b"(gClef "), ("duplicate-entry", "glyphs/gClef")),
        "codepoint-key": (swap(b"(noteheadBlack ", b"(57508 "), ("not-an-entry", "glyphs")),
        "character": (swap(b'"M0 0Z"', b'"M0 0Q"'), ("bad-value", "glyphs/noteheadBlack")),
        "read-eval": (swap(b'"M0 0L1 0Z"', b'#.(exit)'), ("bad-character", where)),
        "empty-string": (swap(b'"M0 0Z"', b'""'), ("out-of-range", "glyphs/noteheadBlack")),
        "long-string": (swap(b'"M0 0Z"', b'"' + b"0" * 65537 + b'"'), ("string-too-long", valid.index(b'"M0 0Z"'))),
        "sha": (swap(b"a" * 64, b"A" * 64), ("bad-value", "font/sha256")),
        "units": (swap(b"(units-per-em 1000)", b"(units-per-em 0)"), ("out-of-range", "font/units-per-em")),
        "two-values": (swap(b'"M0 0Z"', b'"M0 0Z" 1'), ("wrong-arity", "glyphs/noteheadBlack")),
    }
    out = {}
    for name, (data, want) in cases.items():
        path = Path(directory) / f"{name}.outlines.scm"
        path.write_bytes(data)
        out[path.name] = (path, want)
    return out


class HostileTest(unittest.TestCase):
    def test_every_file_is_refused_with_a_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, (path, want) in hostile(tmp).items():
                with self.subTest(name):
                    data = path.read_bytes()[:SCHEMA.limits.bytes + 1]
                    self.assertEqual(outlinefile.check(data, SCHEMA), want)

    def test_strings_that_are_not_paths(self):
        for text in GOOD + BAD:
            data = ("(smufl-outlines (format 1 0) (generator \"x\") (font (sha256 \"" + "a" * 64
                    + "\") (size 1) (units-per-em 1000)) (glyphs (gClef \"" + text + "\")))").encode("ascii")
            with self.subTest(text):
                found = outlinefile.check(data, SCHEMA)
                if text in GOOD:
                    self.assertIsNone(found)
                else:       # H is not a character of a path: the schema's to say
                    self.assertEqual(found, ("bad-value" if "H" in text else "bad-path", "glyphs/gClef"))

    def test_a_profile_is_not_an_outline_file(self):
        self.assertEqual(outlinefile.check((corpus.CORPUS / "valid-empty-tables.scm").read_bytes(), SCHEMA),
                         ("wrong-root", ""))


HAVE = all(baseline.binary(v).exists() for v in corpus.VERSIONS)


@unittest.skipUnless(HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1", "pinned LilyPond binaries not in .cache")
class LilyPondTest(unittest.TestCase):
    """The two readers, in LilyPond 2.26.0 and 2.27.6, say what the core says."""

    def test_verdicts_of_the_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases = hostile(tmp)
            for version in corpus.VERSIONS:
                found = corpus.scheme_verdicts([str(p) for p, _ in cases.values()], version,
                                               schema=outlinefile.SCHEMA)
                for name, (path, want) in cases.items():
                    verdict, detail = found[name][:2]
                    with self.subTest(version=version, case=name):
                        if want is None:
                            self.assertEqual(verdict, "ok")
                            self.assertEqual(detail, corpus.python_verdict(path, SCHEMA)[1])
                        else:
                            self.assertEqual((verdict, detail), (want[0], str(want[1])))

    def test_paths_are_read_as_the_core_reads_them(self):
        """The adapter accepts exactly the strings that the core accepts, and translates each
        of them: a string it accepted and could not translate would be an exception."""
        directory = ROOT / "adapter" / "ly" / "smufl"
        cases = [*GOOD, *BAD, *mutations(4000)]
        accepted = [t for t in cases if outlinefile._PATH.fullmatch(t)]
        self.assertEqual(accepted[:len(GOOD)], list(GOOD))
        self.assertGreater(len(accepted), len(GOOD) + 200)             # the mutations test both sides
        self.assertGreater(len(cases) - len(accepted), len(BAD) + 2000)
        for version in corpus.VERSIONS:
            with self.subTest(version=version), tempfile.TemporaryDirectory() as tmp:
                out, source = Path(tmp) / "out.txt", Path(tmp) / "driver.ly"
                strings = " ".join(corpus.scheme_string(t) for t in cases)
                source.write_text(
                    '\\version "2.24.0"\n'
                    f"#(load {corpus.scheme_string(directory / 'profile.scm')})\n"
                    f"#(load {corpus.scheme_string(directory / 'outlines.scm')})\n"
                    f"#(call-with-output-file {corpus.scheme_string(out)}\n"
                    "   (lambda (port)\n"
                    "     (for-each (lambda (text)\n"
                    "                 (write (and (smufl::path? text) (smufl::path-commands text 0.5)) port)\n"
                    "                 (newline port))\n"
                    f"               (list {strings}))))\n", encoding="utf-8")
                result = subprocess.run(
                    [str(baseline.binary(version)), "-dno-print-pages", "-o", str(Path(tmp) / "driver"),
                     str(source)], cwd=tmp, env=baseline.clean_env(), capture_output=True, text=True,
                    errors="replace", timeout=600)
                self.assertEqual(result.returncode, 0, result.stderr[-3000:])
                lines = out.read_text(encoding="ascii").splitlines()
                self.assertEqual(len(lines), len(cases))
                self.assertEqual([t for t, line in zip(cases, lines) if line != "#f"], accepted)
                found = dict(zip(cases, lines))
                self.assertEqual(found["M0 0L1 1Z"], "(moveto 0.0 0.0 lineto 0.5 0.5 closepath)")
                self.assertEqual(found["M-0.5 -12.125C1 2 3 4 5 6Z"],
                                 "(moveto -0.25 -6.0625 curveto 0.5 1.0 1.5 2.0 2.5 3.0 closepath)")

    def test_the_longest_strings_are_checked(self):
        """Strings as long as the schema lets through: the check must neither give up nor fail."""
        long = {"M0 0Z" * 13107: True, "M0 0" + "L0 0" * 16381 + "Z": True,
                "M0 0" + "C0 0 0 0 0 0" * 5460 + "Z": True, "M0 0" + "L0 0" * 16381 + "Q": False,
                "M" + "1" * 65000: False}
        directory = ROOT / "adapter" / "ly" / "smufl"
        for version in corpus.VERSIONS:
            with self.subTest(version=version), tempfile.TemporaryDirectory() as tmp:
                out, source = Path(tmp) / "out.txt", Path(tmp) / "driver.ly"
                strings = " ".join(corpus.scheme_string(t) for t in long)
                source.write_text(
                    '\\version "2.24.0"\n'
                    f"#(load {corpus.scheme_string(directory / 'profile.scm')})\n"
                    f"#(load {corpus.scheme_string(directory / 'outlines.scm')})\n"
                    f"#(call-with-output-file {corpus.scheme_string(out)}\n"
                    f"   (lambda (port) (write (map smufl::path? (list {strings})) port)))\n", encoding="utf-8")
                result = subprocess.run(
                    [str(baseline.binary(version)), "-dno-print-pages", "-o", str(Path(tmp) / "driver"),
                     str(source)], cwd=tmp, env=baseline.clean_env(), capture_output=True, text=True,
                    errors="replace", timeout=600)
                self.assertEqual(result.returncode, 0, result.stderr[-3000:])
                self.assertEqual(out.read_text(encoding="ascii"),
                                 "(" + " ".join("#t" if v else "#f" for v in long.values()) + ")")


if __name__ == "__main__":
    unittest.main()
