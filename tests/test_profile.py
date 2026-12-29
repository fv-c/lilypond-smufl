"""Profile format 1: restricted reader, schema, generator, and agreement with LilyPond (GATE-04)."""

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
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import baseline  # noqa: E402
import profile_corpus as corpus  # noqa: E402
import test_font_discovery as discovery  # noqa: E402
import test_font_metrics as metrics_test  # noqa: E402
from smufl_core import fontcache as fc, metadata as md, profile, sexpr  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402
from smufl_core.sexpr import Symbol  # noqa: E402

SCHEMA = profile.load_schema()
PINNED = discovery.PINNED
FONTS = {"Bravura": "bravura", "Leland": "leland", "Petaluma": "petaluma"}
NOTEHEAD = metrics_test.NOTEHEAD


def read(text, limits=SCHEMA.limits):
    return sexpr.read(text.encode("ascii") if isinstance(text, str) else text, limits)


def fails(test, code, text, limits=SCHEMA.limits):
    with test.assertRaises(sexpr.ReadError) as caught:
        read(text, limits)
    test.assertEqual(caught.exception.code, code)
    return caught.exception.offset


class ReaderTest(unittest.TestCase):
    def test_values(self):
        value = read('(a 4stringTabClef "x y" 0 -12 0.5 -0.0625 123456789 (b) ())')
        self.assertEqual(value, ["a", "4stringTabClef", "x y", 0, -12, 0.5, -0.0625, 123456789, ["b"], []])
        self.assertIsInstance(value[0], Symbol)
        self.assertIs(type(value[2]), str)
        self.assertIs(type(value[4]), int)
        self.assertIs(type(value[5]), float)

    def test_symbols_and_strings_are_different(self):
        self.assertNotIsInstance(read('("a")')[0], Symbol)
        self.assertIsInstance(read("(a)")[0], Symbol)

    def test_only_canonical_numbers(self):
        for good, value in (("0", 0), ("7", 7), ("-7", -7), ("0.5", 0.5), ("-0.5", -0.5), ("10.0001", 10.0001),
                            ("999999999", 999999999)):
            self.assertEqual(read(good), value, good)
        for bad in ("-0", "00", "05", "0.50", "1.", ".5", "1.23456", "1234567890", "--1", "1-2", "-", ".",
                    "1.2.3", "0.0", "-0.0"):
            self.assertEqual(fails(self, "bad-number", f"({bad})"), 1, bad)

    def test_what_is_not_a_symbol(self):
        self.assertEqual(fails(self, "bad-token", "(a.b)"), 1)
        self.assertEqual(fails(self, "bad-token", "(-a)"), 1)
        self.assertEqual(fails(self, "bad-token", "(1.5e3)"), 1)
        self.assertIsInstance(read("(1e5)")[0], Symbol)         # a symbol, which no field accepts

    def test_characters_outside_the_grammar(self):
        for text in ("(#t)", "('a)", "(`a)", "(,a)", "[a]", "{a}", "(a|b|)", '("\\"")', "(+1)", "(1/2)",
                     "(a:)", "(#:a)", "(#\\a)", "(\ta)", "(\ra)", "(\x7fa)"):
            self.assertEqual(fails(self, "bad-character", text.encode("latin-1")),
                             next(i for i, c in enumerate(text) if c in "#'`,[{|\\+/:\t\r\x7f"), text)
        self.assertEqual(fails(self, "bad-character", "(é)".encode("utf-8")), 1)
        self.assertEqual(fails(self, "bad-character", b"\xef\xbb\xbf(a)"), 0)

    def test_comments(self):
        self.assertEqual(read("; head\n(a ; inside ( \" #\n b) ; tail"), ["a", "b"])
        self.assertEqual(fails(self, "bad-character", b"(a ; caf\xc3\xa9\n)"), 8)

    def test_structure(self):
        self.assertEqual(fails(self, "empty", ""), 0)
        self.assertEqual(fails(self, "empty", " ;x\n"), 4)
        self.assertEqual(fails(self, "unbalanced", "(a))"), 3)
        self.assertEqual(fails(self, "trailing-data", "(a) b"), 4)
        self.assertEqual(fails(self, "trailing-data", "a b"), 2)
        self.assertEqual(fails(self, "unterminated", "(a (b)"), 6)
        self.assertEqual(fails(self, "unterminated", '(a "bc'), 3)
        self.assertEqual(read("a"), "a")

    def test_limits_are_checked_while_reading(self):
        small = sexpr.Limits(bytes=40, depth=3, nodes=6, list_length=3, string_length=4, symbol_length=5,
                             integer_digits=2, fraction_digits=1)
        self.assertEqual(read("(((a)))", small), [[["a"]]])
        self.assertEqual(fails(self, "too-deep", "((((a))))", small), 3)
        self.assertEqual(fails(self, "too-deep", "(" * 100000), SCHEMA.limits.depth)
        self.assertEqual(read("(a b c)", small), ["a", "b", "c"])
        self.assertEqual(fails(self, "list-too-long", "(a b c d)", small), 7)
        self.assertEqual(fails(self, "too-many-nodes", "((a b) (c) d)", small), 11)
        self.assertEqual(read('("abcd")', small), ["abcd"])
        self.assertEqual(fails(self, "string-too-long", '("abcde")', small), 1)
        self.assertEqual(fails(self, "string-too-long", '("abcdefgh', small), 1)
        self.assertEqual(fails(self, "token-too-long", "(abcdef)", small), 1)
        self.assertEqual(fails(self, "bad-number", "(100)", small), 1)
        self.assertEqual(fails(self, "bad-number", "(1.25)", small), 1)
        self.assertEqual(fails(self, "file-too-large", "(a)" + " " * 38, small), 40)
        self.assertEqual(fails(self, "file-too-large", "#" + " " * 40, small), 40)    # size before syntax

    def test_first_problem_in_file_order(self):
        self.assertEqual(fails(self, "bad-character", '(a "x\ty" #)'), 5)
        small = sexpr.Limits(string_length=3)
        self.assertEqual(fails(self, "bad-character", '("ab\tcdef")', small), 4)
        self.assertEqual(fails(self, "string-too-long", '("abcd\t")', small), 1)

    def test_written_text_reads_back(self):
        rng = random.Random(4)

        def value(depth=0):
            kind = rng.randrange(5 if depth < 5 else 4)
            if kind == 0:
                return Symbol(rng.choice("abcXYZ") + "".join(rng.choice("az09-") for _ in range(rng.randrange(8))))
            if kind == 1:
                return "".join(chr(rng.randrange(0x20, 0x7F)) for _ in range(rng.randrange(1, 20))).replace(
                    '"', "").replace("\\", "") or "x"
            if kind == 2:
                return rng.randrange(-10 ** 8, 10 ** 8)
            if kind == 3:
                return round(rng.uniform(-256, 256), 4)
            return [value(depth + 1) for _ in range(rng.randrange(6))]

        for _ in range(500):
            datum = [value(1) for _ in range(rng.randrange(1, 6))]
            text = sexpr.write(datum)
            again = read(text)
            self.assertEqual(again, [v if not isinstance(v, float) else v for v in datum])
            self.assertEqual(sexpr.write(again), text)

    def test_number_text(self):
        self.assertEqual([sexpr.format_number(v) for v in (0.0, -0.0, 1.0, 1.18, -0.00004, 0.00005, 2.5, 7)],
                         ["0", "0", "1", "1.18", "0", "0.0001", "2.5", "7"])
        with self.assertRaises(ValueError):
            sexpr.write(['a"b'])
        with self.assertRaises(TypeError):
            sexpr.write([True])


class SchemaTest(unittest.TestCase):
    def test_one_specification(self):
        self.assertEqual((SCHEMA.major, SCHEMA.minor), (1, 0))
        self.assertEqual(SCHEMA.enums["engraving-default"], set(md.SCHEMAS["1.4"].engraving_numbers))
        self.assertEqual(SCHEMA.enums["anchor"], set(md.SCHEMAS["1.4"].anchors))
        self.assertEqual(SCHEMA.limits, sexpr.Limits(bytes=1048576, nodes=131072))

    def test_scheme_reads_the_schema_with_the_same_limits(self):
        text = corpus.SCHEME.read_text(encoding="ascii")
        block = re.search(r"\(define smufl-profile:schema-limits\s+'\((.*?)\)\)\n", text, re.S).group(1)
        found = {k.replace("-", "_"): int(v) for k, v in re.findall(r"\(([a-z-]+) \. (\d+)\)", block)}
        self.assertEqual(sexpr.Limits(**found), sexpr.SCHEMA_LIMITS)

    def test_open_and_closed(self):
        base = (corpus.CORPUS / "valid-minimal.scm").read_bytes()
        extra = base.replace(b"(format 1 0)", b"(format 1 0) (later 1)")
        self.assertEqual(profile.check(extra, SCHEMA), ("unknown-field", "later"))
        self.assertIsNone(profile.check(extra.replace(b"(format 1 0)", b"(format 1 1)"), SCHEMA))
        self.assertEqual(profile.check(base.replace(b"(format 1 0)", b"(format 2 0)"), SCHEMA),
                         ("unknown-format", "format"))


class CorpusTest(unittest.TestCase):
    def test_every_case_has_its_verdict(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases = corpus.corpus_cases(tmp)
            self.assertGreaterEqual(len(cases), 140)
            for name, (path, want) in sorted(cases.items()):
                verdict, detail = corpus.python_verdict(path, SCHEMA)
                with self.subTest(name):
                    self.assertEqual(verdict if verdict == "ok" else f"{verdict} {detail}", want)

    def test_the_list_is_the_files(self):
        listed = json.loads(corpus.EXPECTED.read_text(encoding="utf-8"))["cases"]
        self.assertEqual(sorted(listed), sorted(p.name for p in corpus.CORPUS.glob("*.scm")))
        codes = {v.split(" ")[0] for v in listed.values()}
        for code in ("bad-character", "bad-number", "bad-token", "token-too-long", "string-too-long",
                     "unterminated", "unbalanced", "trailing-data", "empty", "too-deep", "wrong-root",
                     "missing-field", "unknown-format", "wrong-type", "duplicate-field", "unknown-field",
                     "not-a-field", "wrong-arity", "out-of-range", "bad-value", "unknown-entry",
                     "duplicate-entry", "not-an-entry", "too-many-entries", "out-of-order", "ok"):
            self.assertIn(code, codes)


    def test_the_files_are_what_the_writer_writes(self):
        import profile_cases
        self.assertEqual(profile_cases.main(["check"]), 0)


class GeneratorTest(discovery.Base):
    def entry(self, meta=None, **kw):
        shape = metrics_test.rectangle(0, -125, 295, 125)
        font = self.put("Alpha.otf", metrics_test.font([shape, shape], [500, 295, 295], **kw))
        meta = meta if meta is not None else {
            "fontName": "Alpha", "fontVersion": 1.0,
            "engravingDefaults": {"staffLineThickness": 0.13, "textFontFamily": ["x"]},
            "glyphBBoxes": {"noteheadBlack": {"bBoxSW": [0, -0.5], "bBoxNE": [1.18, 0.5]},
                            "noteheadHalf": {"bBoxSW": [0, -0.5], "bBoxNE": [1.18, 0.5]}},
            "glyphsWithAnchors": {"noteheadBlack": {"stemUpSE": [1.18, 0.168], "stemDownNW": [0, -0.168]}}}
        path = self.put("alpha.json", json.dumps(meta).encode())
        return fc.FontCache(self.catalog()).load(font, path)

    def test_profile_of_a_font(self):
        data = profile.generate(self.entry(), self.catalog(), SCHEMA)
        self.assertTrue(data.startswith(b"; SMuFL profile, format 1"))
        self.assertIsNone(profile.check(data, SCHEMA))
        self.assertIn(b"\n  (noteheadBlack 57508 (advance 1.18) (bbox 0 -0.5 1.18 0.5) "
                      b"(anchors (stemDownNW 0 -0.168) (stemUpSE 1.18 0.168)))", data)
        self.assertIn(b"(engraving-defaults\n  (staffLineThickness 0.13))", data)
        self.assertNotIn(b"textFontFamily", data)
        self.assertIn(b"(metadata (font-name \"Alpha\") (font-version \"1.0\")", data)
        self.assertIn(b"(units-per-em 1000) (outlines cff))", data)
        self.assertEqual(data, profile.generate(self.entry(), self.catalog(), SCHEMA))

    def test_glyphs_are_what_the_font_can_print(self):
        # noteheadHalf (U+E0A3) has metadata but is not in the cmap; U+E0A5 is in the cmap, no metadata
        entry = self.entry(cmap={NOTEHEAD: 1, NOTEHEAD + 1: 2})
        datum = sexpr.read(profile.generate(entry, self.catalog(), SCHEMA), SCHEMA.limits)
        glyphs = [g[0] for g in next(x for x in datum if x[0] == "glyphs")[1:]]
        self.assertEqual(glyphs, ["noteheadBlack"])
        view = entry.view()
        self.assertEqual(glyphs, [g.name for g in self.catalog().registry.sorted_glyphs() if view.problem(g) is None])

    def test_measures_come_from_the_font_file(self):
        meta = {"fontName": "Alpha", "fontVersion": 1.0, "glyphBBoxes": {
            "noteheadBlack": {"bBoxSW": [0, -0.5], "bBoxNE": [1.5, 0.75]}}}
        data = profile.generate(self.entry(meta), self.catalog(), SCHEMA)
        self.assertIn(b"(noteheadBlack 57508 (advance 1.18) (bbox 0 -0.5 1.18 0.5))", data)

    def test_without_metadata_there_is_no_profile(self):
        font = self.put("Alpha.otf", metrics_test.font([metrics_test.rectangle(0, 0, 10, 10)], [500, 10]))
        entry = fc.FontCache(self.catalog()).load(font)
        self.fails("metadata-not-found", profile.generate, entry, self.catalog(), SCHEMA)

    def test_what_cannot_be_written_is_refused(self):
        meta = {"fontName": "Al\"pha", "fontVersion": 1.0, "glyphBBoxes": {
            "noteheadBlack": {"bBoxSW": [0, -0.5], "bBoxNE": [1.18, 0.5]}}}
        font = self.put("Alpha.otf", metrics_test.font([metrics_test.rectangle(0, -125, 295, 125)], [500, 295],
                                                       family='Al"pha'))
        entry = fc.FontCache(self.catalog()).load(font, self.put("m.json", json.dumps(meta).encode()))
        self.fails("unrepresentable-text", profile.generate, entry, self.catalog(), SCHEMA)
        far = metrics_test.font([metrics_test.rectangle(0, -125, 295, 1200)], [500, 295], units_per_em=16)
        entry = fc.FontCache(self.catalog()).load(self.put("Far.otf", far), self.put(
            "far.json", discovery.metadata()))
        self.fails("profile-out-of-range", profile.generate, entry, self.catalog(), SCHEMA)

    def test_command_line(self):
        entry = self.entry()
        out = self.tmp / "out dir é" / "alpha.smufl.scm"
        out.parent.mkdir()
        run = lambda *a: subprocess.run([sys.executable, "-m", "smufl_core", *a], capture_output=True,
                                        text=True, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
        done = run("profile", str(entry.file.source), "--metadata", str(self.tmp / "alpha.json"), "-o", str(out))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(out.read_bytes(), profile.generate(entry, self.catalog(), SCHEMA))
        self.assertEqual(run("profile-check", str(out)).returncode, 0)
        self.assertEqual(run("profile-check", str(corpus.CORPUS / "read-eval.scm")).returncode, 1)
        self.assertEqual(run("profile", str(entry.file.source), "-o", str(out)).returncode, 2)

    def test_command_line_with_metadata_of_another_version(self):
        shape = metrics_test.rectangle(0, -125, 295, 125)
        font = self.put("Alpha.otf", metrics_test.font([shape, shape], [500, 295, 295]))
        meta = self.put("alpha.json", discovery.metadata(version=2.0))
        out = self.tmp / "alpha.out.scm"
        run = lambda *a: subprocess.run([sys.executable, "-m", "smufl_core", *a], capture_output=True,
                                        text=True, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
        for command in ("profile", "variants", "outlines"):
            with self.subTest(command):
                args = (command, str(font), "--metadata", str(meta), "-o", str(out))
                refused = run(*args)
                self.assertEqual(refused.returncode, 1, refused.stderr)
                self.assertIn("[font-version-mismatch]", refused.stderr)
                self.assertFalse(out.exists())
                accepted = run(*args, "--allow-version-mismatch")
                self.assertEqual(accepted.returncode, 0, accepted.stderr)
                self.assertIn("[font-version-mismatch]", accepted.stderr)      # still said, as a warning
                if command == "profile":
                    self.assertIn(b"(versions different)", out.read_bytes())
                    self.assertIsNone(profile.check(out.read_bytes(), SCHEMA))
                out.unlink()

    def test_pinned_fonts(self):
        if not all((PINNED / f"{f}.otf").is_file() for f in FONTS):
            self.skipTest("pinned fonts not in .cache")
        for family, ident in FONTS.items():
            entry = fc.FontCache(self.catalog()).load(PINNED / f"{family}.otf",
                                                      ROOT / "data" / "fonts" / ident / f"{ident}_metadata.json")
            data = profile.generate(entry, self.catalog(), SCHEMA)
            datum = sexpr.read(data, SCHEMA.limits)
            glyphs = next(x for x in datum if x[0] == "glyphs")[1:]
            view = entry.view()
            want = [g for g in self.catalog().registry.sorted_glyphs() if view.problem(g) is None]
            with self.subTest(family):
                self.assertEqual([g[0] for g in glyphs], [g.name for g in want])
                self.assertEqual([g[1] for g in glyphs], [g.codepoint for g in want])
                for g in glyphs[::97]:
                    measured = entry.metrics.staff_spaces(entry.metrics.codepoint(g[1]))
                    parts = {p[0]: p[1:] for p in g[2:]}
                    self.assertAlmostEqual(parts["advance"][0], measured.advance, delta=0.00005)
                    for got, edge in zip(parts.get("bbox", ()), measured.ink.edges if measured.ink else ()):
                        self.assertAlmostEqual(got, edge, delta=0.00005)
                # well inside the limits: the largest real font has room to grow
                self.assertLess(len(data), SCHEMA.limits.bytes / 4)


class SafetyTest(unittest.TestCase):
    def test_the_scheme_reader_never_reads_or_evaluates_a_profile(self):
        code = "\n".join(line.split(";", 1)[0] for line in corpus.SCHEME.read_text(encoding="ascii").splitlines())
        for word in ("(read ", "(read)", "eval", "(load", "primitive-load", "read-hash-extend", "read-enable",
                     "read-set!", "read-options", "read-eval", "system", "open-pipe", "use-modules",
                     "module-", "string->number"):
            count = code.count(word)
            if word == "string->number":         # only on tokens checked to be canonical
                self.assertEqual(count, 2)
            else:
                self.assertEqual(count, 0, word)

    def test_no_code_of_the_repository_changes_the_reader(self):
        for path in list((ROOT / "adapter").rglob("*")) + list((ROOT / "src").rglob("*.py")):
            if path.is_file() and path.suffix in (".scm", ".ily", ".ly", ".py"):
                text = path.read_text(encoding="utf-8")
                if path.suffix in (".scm", ".ily", ".ly"):          # code, not its comments
                    text = "\n".join(line.split(";", 1)[0] for line in text.splitlines())
                for word in ("read-hash-extend", "read-enable", "read-set!", "read-eval?"):
                    self.assertNotIn(word, text, f"{path}: {word}")


HAVE = all(baseline.binary(v).exists() for v in corpus.VERSIONS)


@unittest.skipUnless(HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1", "pinned LilyPond binaries not in .cache")
class LilyPondTest(unittest.TestCase):
    """The Scheme reader, run by LilyPond 2.26.0 and 2.27.6, gives the core's verdicts and data."""

    def test_corpus(self):
        with tempfile.TemporaryDirectory() as tmp:
            cases = corpus.corpus_cases(tmp)
            for version in corpus.VERSIONS:
                for locale in corpus.LOCALES:
                    found = corpus.scheme_verdicts([str(p) for p, _ in cases.values()], version, locale)
                    for name, (path, want) in sorted(cases.items()):
                        verdict, detail, ms, _heap = found[name]
                        with self.subTest(version=version, locale=locale, case=name):
                            self.assertEqual(verdict if verdict == "ok" else f"{verdict} {detail}", want)
                            if verdict == "ok":
                                self.assertEqual(detail, corpus.python_verdict(path, SCHEMA)[1])
                            self.assertLess(ms, 20000)

    def test_profiles_of_real_fonts(self):
        if not all((PINNED / f"{f}.otf").is_file() for f in FONTS):
            self.skipTest("pinned fonts not in .cache")
        catalog = discovery.Base.catalog()
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for family, ident in FONTS.items():
                entry = fc.FontCache(catalog).load(PINNED / f"{family}.otf",
                                                   ROOT / "data" / "fonts" / ident / f"{ident}_metadata.json")
                path = Path(tmp) / f"{ident}.smufl.scm"
                path.write_bytes(profile.generate(entry, catalog, SCHEMA))
                paths.append(path)
            for version in corpus.VERSIONS:
                found = corpus.scheme_verdicts([str(p) for p in paths], version)
                for path in paths:
                    with self.subTest(version=version, font=path.name):
                        self.assertEqual(found[path.name][:2], corpus.python_verdict(path, SCHEMA))


if __name__ == "__main__":
    unittest.main()
