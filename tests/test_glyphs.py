"""Glyphs by name, codepoint, alternate and font chain (task 08.01): the files of the core and
what LilyPond 2.26.0 and 2.27.6 print.

The fonts are synthetic: every glyph is a rectangle of a size of its own, at the codepoint of
SMuFL or of its metadata, so that what is printed, and from which file, is known exactly.
"""

import json
import os
import re
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))

import adapter_check as tool  # noqa: E402
import test_font_discovery as discovery  # noqa: E402
import test_font_metrics as metrics_test  # noqa: E402
from smufl_core import (build as b, fontcache as fc, namesfile, outlinefile, profile, sexpr,  # noqa: E402
                        variantsfile)

ADAPTER = ROOT / "adapter" / "ly" / "smufl"
VARIANTS = variantsfile.load_schema()
FONTS = {"bravura": "Bravura", "leland": "Leland", "petaluma": "Petaluma"}
PINNED = all((tool.OTF / f"{f}.otf").is_file() for f in FONTS.values())
HAVE = all(tool.baseline.binary(v).exists() for v in tool.VERSIONS)

# Sizes are multiples of 0.004 staff spaces, which a font of 1000 units per em holds exactly.
# The first font: standard glyphs, then its own, with their codepoints
FIRST = {"gClef": (0, -2.5, 2.5, 4), "noteheadBlack": (0, -0.5, 1.5, 0.5),
         "accidentalSharp": (0, -1.2, 1, 1.2)}
FIRST_OWN = {"gClefSmall": (0xF400, (0, -1.6, 1.8, 2.4)), "houseMark": (0xF401, (0, 0, 3, 0.5)),
             "clefOnlyAlternate": (0xF403, (0, -1, 2, 2))}     # named by the alternates alone
GONE = {"gClefGone": 0xF402}                                   # declared, not in the cmap
FIRST_ALTERNATES = {"gClef": ["gClefSmall", "gClefGone", "clefOnlyAlternate"]}
# the second font: a glyph that the first lacks, and its own gClefSmall, of another size
SECOND = {"gClef": (0, -2, 2, 3), "restQuarter": (0, -1.5, 1, 1.5)}
SECOND_OWN = {"gClefSmall": (0xF400, (0, -1, 1.2, 1.8))}
SECOND_ALTERNATES = {"gClef": ["gClefSmall"]}

# prints a markup and says what came out: its extents and, for each glyph, the folder of the
# font file and the codepoint
PROBE = r"""
#(define-markup-command (probe layout props label arg) (string? markup?)
   (let ((s (interpret-markup layout props arg)))
     (format (current-error-port) "\nPROBE ~a ~a ~a ~a\n" label
             (ly:stencil-extent s X) (ly:stencil-extent s Y)
             (append-map (lambda (i)
                           (if (and (string=? (car i) "S") (string? (cadr i)))
                               (map (lambda (c) (string-append (basename (dirname (cadr i))) ":"
                                                               (number->string c 16)))
                                    (caddr i))
                               '()))
                         (adapter-probe-walk (ly:stencil-expr s) "")))
     s))
"""
SAID = re.compile(r"^PROBE (\S+) \(([-\d.+inf]+) \. ([-\d.+inf]+)\) \(([-\d.+inf]+) \. ([-\d.+inf]+)\) \((.*)\)$",
                  re.M)


def said(log):
    """``label -> (box or None, glyphs)`` of the probes of a run."""
    out = {}
    for label, x0, x1, y0, y1, glyphs in SAID.findall(log):
        values = [float(v.replace("inf.0", "inf")) for v in (x0, y0, x1, y1)]
        out[label] = (None if values[0] > values[2] else tuple(values), tuple(glyphs.split()))
    return out


def declared_gone(names):
    return {n: GONE[n] for n in names}


def make_font(case, folder, family, cff, standard, own, alternates, gone=(), ligatures=None):
    """A font file, its metadata, its profile and its variants in ``folder``; ``ligatures`` is
    name of a glyph of ``own`` -> names of its components."""
    registry = case.catalog().registry
    shapes = {**standard, **{name: box for name, (_code, box) in own.items()}}
    codes = {**{n: registry.glyphs[n].codepoint for n in standard},
             **{n: code for n, (code, _box) in own.items()}}
    boxes = [[round(v * 250) for v in box] for box in shapes.values()]
    data = metrics_test.font([metrics_test.rectangle(*x) for x in boxes], [0, *(x[2] for x in boxes)],
                             family=family, bearings=[0, *(x[0] for x in boxes)],
                             cmap={codes[n]: i for i, n in enumerate(shapes, 1)})
    font = case.put(f"{folder}/font.otf", data.replace(b"Test", cff, 1))     # the CFF name, in the PDF
    declared = {**{n: code for n, (code, _b) in own.items() if n != "clefOnlyAlternate"}, **declared_gone(gone)}
    every = {**codes, **declared_gone(gone)}
    meta = case.put(f"{folder}/meta.json", json.dumps({
        "fontName": family, "fontVersion": 1.0,
        "glyphBBoxes": {n: {"bBoxSW": list(x[:2]), "bBoxNE": list(x[2:])} for n, x in shapes.items()},
        "glyphsWithAnchors": {"gClefSmall": {"stemUpSE": [1, 0.25]}} if "gClefSmall" in own else {},
        "optionalGlyphs": {n: {"codepoint": f"U+{code:04X}"} for n, code in declared.items()},
        "glyphsWithAlternates": {base: {"alternates": [{"name": n, "codepoint": f"U+{every[n]:04X}"}
                                                       for n in names]}
                                 for base, names in alternates.items()},
        **({"ligatures": {n: {"codepoint": f"U+{codes[n]:04X}", "componentGlyphs": list(parts)}
                          for n, parts in ligatures.items()}} if ligatures else {})}).encode())
    entry = fc.FontCache(case.catalog()).load(font, meta)
    path = case.put(f"{folder}/font.smufl.scm", profile.generate(entry, case.catalog()))
    case.put(f"{folder}/font.variants.scm", variantsfile.generate(entry, case.catalog()))
    case.put(f"{folder}/font.outlines.scm", outlinefile.generate(entry, case.catalog()))
    return font, path, entry


class FontsBase(discovery.Base):
    def setUp(self):
        super().setUp()
        self.first = make_font(self, "first", "Variantprobe", b"One1", FIRST, FIRST_OWN, FIRST_ALTERNATES, GONE)
        self.second = make_font(self, "second", "Otherprobe", b"Two2", SECOND, SECOND_OWN, SECOND_ALTERNATES)


class NamesTest(unittest.TestCase):
    """glyphnames.smufl.scm says what the pinned registry says."""

    def test_versioned_file_is_what_the_generator_writes(self):
        catalog = b.load_catalog()
        data = namesfile.OUTPUT.read_bytes()
        self.assertEqual(data, namesfile.generate(catalog))
        schema = profile.load_schema(namesfile.SCHEMA)
        self.assertIsNone(profile.check(data, schema))
        self.assertTrue(data.isascii())
        self.assertIn(b"W3C Community Final Specification Agreement", data)     # the attribution
        written = {str(g[0]): g[1] for g in sexpr.read(data, schema.limits)[-1][1:]}
        self.assertEqual(written, {n: g.codepoint for n, g in catalog.registry.glyphs.items()})
        self.assertEqual((len(written), written["gClef"]), (2932, 0xE050))

    def test_command_line(self):
        done = subprocess.run([sys.executable, "-m", "smufl_core", "glyphnames", "--check"],
                              capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
        self.assertEqual((done.returncode, done.stdout.strip().split(": ")[-1]), (0, "identical"), done.stderr)


class VariantsFileTest(FontsBase):
    def fields(self, data):
        return {str(x[0]): x[1:] for x in sexpr.read(data, VARIANTS.limits)[1:]}

    def test_what_the_file_says(self):
        font, _path, entry = self.first
        fields = self.fields(variantsfile.generate(entry, self.catalog()))
        glyphs = {str(g[0]): (g[1], {str(p[0]): p[1:] for p in g[2:]}) for g in fields["glyphs"]}
        # in the order of the codepoints; the declared one that the cmap lacks is not here
        self.assertEqual(list(glyphs), ["gClefSmall", "houseMark", "clefOnlyAlternate"])
        self.assertEqual({n: c for n, (c, _p) in glyphs.items()},
                         {n: c for n, (c, _b) in FIRST_OWN.items()})
        for name, (_code, box) in FIRST_OWN.items():
            self.assertEqual(tuple(glyphs[name][1]["bbox"]), box)
            self.assertTrue(outlinefile.is_path(glyphs[name][1]["path"][0]), name)
        self.assertEqual([str(x[0]) for x in glyphs["gClefSmall"][1]["anchors"]], ["stemUpSE"])
        self.assertEqual([str(x[0]) for x in fields["missing"]], ["gClefGone"])
        self.assertEqual({str(a[0]): [str(x[0]) for x in a[1:]] for a in fields["alternates"]}, FIRST_ALTERNATES)
        of = {str(k): v for k, v in fields["font"]}
        self.assertEqual((of["size"], of["units-per-em"]), (font.stat().st_size, 1000))
        # nothing of the font's own is in the profile, which the mapping reads
        written = sexpr.read(profile.generate(entry, self.catalog()), profile.load_schema().limits)
        names = {str(g[0]) for g in next(x for x in written[1:] if x[0] == "glyphs")[1:]}
        self.assertEqual(names, set(FIRST))

    def test_the_same_input_gives_the_same_bytes_and_bad_ones_are_refused(self):
        entry = self.first[2]
        data = variantsfile.generate(entry, self.catalog())
        self.assertEqual(data, variantsfile.generate(entry, self.catalog()))
        self.assertTrue(data.isascii() and data.startswith(b"; SMuFL variants, format 1"))
        self.assertIsNone(variantsfile.check(data))

        def verdict(old, new):
            self.assertIn(old, data)
            return variantsfile.check(data.replace(old, new, 1))
        self.assertEqual(verdict(b"(smufl-variants", b"(smufl-profile"), ("wrong-root", ""))
        self.assertEqual(verdict(b"(houseMark ", b"(gClefSmall "), ("duplicate-entry", "glyphs/gClefSmall"))
        self.assertEqual(verdict(b"(houseMark 62465", b"(houseMark 57424000"),
                         ("out-of-range", "glyphs/houseMark"))
        self.assertEqual(verdict(b'Z")', b'")'), ("bad-path", "glyphs/gClefSmall"))
        self.assertEqual(verdict(b"(missing", b"(#.(exit)"), ("bad-character", data.index(b"(missing") + 1))

    def test_name_next_to_the_profile(self):
        for profile_file, want in (("a/bravura.smufl.scm", "a/bravura.variants.scm"),
                                   ("a/b.scm", "a/b.variants.scm"), ("a/b.smufl", "a/b.smufl.variants.scm")):
            self.assertEqual(variantsfile.name_for(profile_file), Path(want), profile_file)

    def test_command_line(self):
        font, _path, entry = self.first
        out = self.tmp / "out dir" / "alpha.variants.scm"
        out.parent.mkdir()
        done = subprocess.run([sys.executable, "-m", "smufl_core", "variants", str(font), "--metadata",
                               str(font.with_name("meta.json")), "-o", str(out)], capture_output=True,
                              text=True, env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(out.read_bytes(), variantsfile.generate(entry, self.catalog()))
        self.assertIn("3 glyphs, 1 declared but not in the font file, 1 glyphs with alternates", done.stdout)

    @unittest.skipUnless(PINNED, "pinned fonts not in .cache")
    def test_pinned_fonts(self):
        # glyphs printed, names declared without one: Petaluma 1.065 declares far more than it has
        want = {"bravura": (527, 0, 225), "leland": (46, 3, 30), "petaluma": (151, 348, 199)}
        for ident, family in FONTS.items():
            entry = fc.FontCache(self.catalog()).load(tool.OTF / f"{family}.otf",
                                                      ROOT / "data" / "fonts" / ident / f"{ident}_metadata.json")
            data = variantsfile.generate(entry, self.catalog())
            fields = self.fields(data)
            with self.subTest(ident):
                self.assertEqual(tuple(len(fields[k]) for k in ("glyphs", "missing", "alternates")), want[ident])
                self.assertLess(len(data), VARIANTS.limits.bytes / 4)


@unittest.skipUnless(HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1", "pinned LilyPond binaries not in .cache")
class LilyPondTest(FontsBase):
    def head(self, before="", load=True):
        text = tool.settings(on=False) + before
        if load:
            text += 'one = \\smuflFont "{}" "{}"\n'.format(*self.first[:2])
            text += 'two = \\smuflFont "{}" "{}"\n'.format(*self.second[:2])
            text += '\\smuflLoad "{}" "{}"\n'.format(*self.first[:2])
        return text + PROBE

    def run_all(self, sources, head=None, args=()):
        """``{(version, name): (Run, directory)}`` of ``{name: text}``, two at a time."""
        head = self.head() if head is None else head
        jobs = [(v, n) for v in tool.VERSIONS for n in sources]

        def one(job):
            version, name = job
            out = self.tmp / "runs" / version / name
            out.mkdir(parents=True)
            source = out / "score.ly"
            source.write_text('\\version "2.26.0"\n' + sources[name], encoding="utf-8")
            return tool.compile_(version, [source], out, head, args=args), out

        with ThreadPoolExecutor(max_workers=2) as pool:
            return dict(zip(jobs, pool.map(one, jobs)))

    @staticmethod
    def probes(items):
        """A document with one probe for each ``label: markup``."""
        return "".join(f'\\markup \\probe "{label}" {markup}\n' for label, markup in items.items())

    def assert_printed(self, found, label, box, *glyphs):
        got_box, got = found[label]
        self.assertEqual(got, glyphs, label)
        if box is None:
            self.assertIsNone(got_box, label)
        else:
            for a, w in zip(got_box, box):
                self.assertAlmostEqual(a, w, places=3, msg=f"{label}: {got_box} != {box}")

    def test_glyphs_by_name_codepoint_and_alternate(self):
        sources = {"a": self.probes({
            "name": r'\smuflGlyph "gClef"', "code": r'\smuflGlyph "U+E050"',
            "own": r'\smuflGlyph "gClefSmall"', "own-code": r'\smuflGlyph "U+F401"',
            "implicit": r'\smuflGlyph "clefOnlyAlternate"',
            "alternate": r'\smuflAlternate "gClef" "gClefSmall"',
            "implicit-alternate": r'\smuflAlternate "gClef" "clefOnlyAlternate"',
            "size": r'\fontsize #6 \smuflAlternate "gClef" "gClefSmall"'})}
        small = FIRST_OWN["gClefSmall"][1]
        for (version, _), (run, _out) in self.run_all(sources).items():
            with self.subTest(version=version):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                found = said(run.log)
                for label, box, code in (
                        ("name", FIRST["gClef"], "e050"), ("code", FIRST["gClef"], "e050"),
                        ("own", small, "f400"), ("own-code", FIRST_OWN["houseMark"][1], "f401"),
                        ("implicit", FIRST_OWN["clefOnlyAlternate"][1], "f403"),
                        ("alternate", small, "f400"),
                        ("implicit-alternate", FIRST_OWN["clefOnlyAlternate"][1], "f403"),
                        ("size", [2 * v for v in small], "f400")):
                    self.assert_printed(found, label, box, f"first:{code}")

    def test_what_is_said_when_there_is_no_glyph(self):
        cases = {   # markup: the warning; the glyph printed, or none
            r'\smuflGlyph "notAGlyph"': "unknown glyph name notAGlyph: not in SMuFL 1.4, not declared by Variantprobe",
            r'\smuflGlyph "gclef"': "unknown glyph name gclef: not in SMuFL 1.4, not declared by Variantprobe",
            r'\smuflGlyph "restQuarter"': "no glyph restQuarter in Variantprobe",
            r'\smuflGlyph "U+E4E5"': "no glyph U+E4E5 (restQuarter) in Variantprobe",
            r'\smuflGlyph "gClefGone"':
                "no glyph gClefGone in Variantprobe: its metadata declare it, its font file does not print it",
            r'\smuflGlyph "U+F4FF"': "no glyph at U+F4FF in Variantprobe",
            r'\smuflGlyph "U+41"': "U+41 is not a SMuFL codepoint (U+E000 to U+F8FF, written U+XXXX)",
            r'\smuflGlyph "U+e050"': "U+e050 is not a SMuFL codepoint (U+E000 to U+F8FF, written U+XXXX)",
            r'\smuflGlyph "U+1D11E"': "U+1D11E is not a SMuFL codepoint (U+E000 to U+F8FF, written U+XXXX)",
            r'\smuflAlternate "noSuchBase" "gClefSmall"':
                "unknown glyph name noSuchBase: not in SMuFL 1.4, not declared by Variantprobe",
        }
        sources = {f"c{i}": self.probes({"x": markup}) for i, markup in enumerate(cases)}
        messages = list(cases.values())
        for (version, name), (run, _out) in self.run_all(sources).items():
            with self.subTest(version=version, case=messages[int(name[1:])]):
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(len(run.warnings), 1, run.log)
                self.assertTrue(run.warnings[0].endswith(messages[int(name[1:])]), run.warnings)
                self.assert_printed(said(run.log), "x", None)

    def test_what_stands_for_an_alternate_that_is_not_there(self):
        gone = r'\smuflAlternate "gClef" "gClefGone"'
        other = r'\smuflAlternate "gClef" "noteheadBlack"'
        sources = {name: self.probes({"x": markup}) for name, markup in {"gone": gone, "other": other}.items()}
        want = {"gone": "no glyph gClefGone in Variantprobe: an alternate of gClef that the font file does not "
                        "print",
                "other": "noteheadBlack is not a known alternate of gClef in Variantprobe (alternates of gClef: "
                         "gClefSmall, gClefGone, clefOnlyAlternate)"}
        for fallback in ("emmentaler", "empty", "error"):
            head = self.head(f"\\smuflSet fallback {fallback}\n")
            for (version, name), (run, _out) in self.run_all(
                    {f"{fallback}-{n}": s for n, s in sources.items()}, head).items():
                case = name.split("-")[1]
                with self.subTest(version=version, fallback=fallback, case=case):
                    self.assertEqual(run.exit_code != 0, fallback == "error", run.log)
                    self.assertIn(want[case], run.log)
                    if fallback == "error":
                        continue
                    self.assertEqual(len(run.warnings), 1, run.log)
                    if fallback == "empty":
                        self.assertIn("nothing is printed", run.warnings[0])
                        self.assert_printed(said(run.log), "x", None)
                    else:
                        self.assertIn("gClef is printed", run.warnings[0])
                        self.assert_printed(said(run.log), "x", FIRST["gClef"], "first:e050")

    def test_fallback_error_stops_on_a_glyph_by_name(self):
        sources = {"unknown": self.probes({"x": r'\smuflGlyph "notAGlyph"'}),
                   "absent": self.probes({"x": r'\smuflGlyph "restQuarter"'})}
        for (version, name), (run, _out) in self.run_all(sources, self.head("\\smuflSet fallback error\n")).items():
            with self.subTest(version=version, case=name):
                self.assertNotEqual(run.exit_code, 0, run.log)
                self.assertIn({"unknown": "unknown glyph name notAGlyph",
                               "absent": "no glyph restQuarter in Variantprobe"}[name], run.log)

    def test_font_chain(self):
        chain = r'\smuflWithFont #(list one two) '
        sources = {"a": self.probes({
            "first": chain + r'\smuflGlyph "gClef"', "second": chain + r'\smuflGlyph "restQuarter"',
            "reversed": r'\smuflWithFont #(list two one) \smuflGlyph "gClef"',
            "single": r'\smuflWithFont #two \smuflGlyph "gClef"',
            "own-alternate": r'\smuflWithFont #two \smuflAlternate "gClef" "gClefSmall"',
            "chain-alternate": r'\smuflWithFont #(list two one) \smuflAlternate "gClef" "clefOnlyAlternate"',
            "line": chain + r'\line { \smuflGlyph "noteheadBlack" \smuflGlyph "restQuarter" }',
            "unloaded": r'\smuflWithFont #(list #f two) \smuflGlyph "gClef"',
            "inner": chain + r'\smuflWithFont #two \smuflGlyph "gClef"'}),
            "none": r'\paper { smufl-font = \two }' + "\n" + self.probes({
                "neither": chain + r'\smuflGlyph "timeSigCommon"',
                # an explicit choice of no font does not fall back on the paper or the last load
                "no-font": r'\smuflWithFont ##f \smuflGlyph "gClef"',
                "over-paper": r'\smuflWithFont #one \smuflGlyph "gClef"'})}
        for (version, name), (run, _out) in self.run_all(sources).items():
            with self.subTest(version=version, case=name):
                self.assertEqual(run.exit_code, 0, run.log)
                found = said(run.log)
                if name == "none":
                    self.assertEqual(sorted(w.split(": ", 2)[-1] for w in run.warnings),
                                     ["no font for gClef", "no glyph timeSigCommon in Variantprobe, Otherprobe"])
                    self.assert_printed(found, "neither", None)
                    self.assert_printed(found, "no-font", None)
                    self.assert_printed(found, "over-paper", FIRST["gClef"], "first:e050")
                    continue
                self.assertEqual(run.warnings, (), run.log)
                self.assert_printed(found, "first", FIRST["gClef"], "first:e050")
                self.assert_printed(found, "second", SECOND["restQuarter"], "second:e4e5")
                self.assert_printed(found, "reversed", SECOND["gClef"], "second:e050")
                self.assert_printed(found, "single", SECOND["gClef"], "second:e050")
                self.assert_printed(found, "own-alternate", SECOND_OWN["gClefSmall"][1], "second:f400")
                self.assert_printed(found, "chain-alternate", FIRST_OWN["clefOnlyAlternate"][1], "first:f403")
                self.assertEqual(found["line"][1], ("first:e0a4", "second:e4e5"))
                self.assert_printed(found, "unloaded", SECOND["gClef"], "second:e050")
                self.assert_printed(found, "inner", SECOND["gClef"], "second:e050")

    def test_a_variants_file_that_cannot_be_used(self):
        data = self.first[1].with_name("font.variants.scm").read_bytes()
        files = {"none": None, "damaged": data.replace(b"(missing", b"(missin", 1),
                 "other-font": data.replace(b"(units-per-em 1000)", b"(units-per-em 1001)", 1),
                 "bad-path": data.replace(b'Z")', b'")', 1)}
        heads, sources = {}, {}
        for name, content in files.items():
            path = self.put(f"{name}/font.smufl.scm", self.first[1].read_bytes())
            self.put(f"{name}/font.outlines.scm", self.first[1].with_name("font.outlines.scm").read_bytes())
            if content is not None:
                self.put(f"{name}/font.variants.scm", content)
            heads[name] = (tool.settings(on=False) + '\\smuflLoad "{}" "{}"\n'.format(self.first[0], path) + PROBE)
            sources[name] = self.probes({"standard": r'\smuflGlyph "gClef"', "own": r'\smuflGlyph "houseMark"',
                                         "again": r'\smuflAlternate "gClef" "gClefSmall"'})
        want = {"none": ("need its variants file", "font.variants.scm (python3 -m smufl_core variants)"),
                "damaged": ("cannot be used", "unknown-field"), "other-font": ("cannot be used", "other metadata"),
                "bad-path": ("cannot be used", "bad-path at glyphs/gClefSmall")}
        for name in files:
            # the path of an outline is checked where it is drawn: with the svg backend
            args = ("--svg",) if name == "bad-path" else ()
            for (version, _), (run, _out) in self.run_all({name: sources[name]}, heads[name], args).items():
                with self.subTest(version=version, case=name):
                    self.assertEqual(run.exit_code, 0, run.log)
                    for text in want[name]:
                        self.assertIn(text, run.log)
                    # one warning for the file, at most; then one for each request
                    self.assertEqual(sum("cannot be used" in w for w in run.warnings), name != "none", run.log)
                    found = said(run.log)     # gClef: the standard one, then where the alternate is missing
                    self.assert_printed(found, "standard", FIRST["gClef"], "first:e050")
                    self.assert_printed(found, "own", None)
                    self.assert_printed(found, "again", FIRST["gClef"], "first:e050")

    def test_standard_glyphs_of_the_font_read_nothing_more(self):
        state = r"""
#(define-markup-command (after layout props label arg) (string? markup?)
   (let* ((s (interpret-markup layout props arg))
          (variants (vector-ref one 9)))
     (format (current-error-port) "\nSTATE ~a ~a ~a\n" label smufl::glyphs-loaded
             (if (vector? variants) 'read variants))
     s))
"""
        sources = {name: state + f'\\markup \\after "x" {markup}\n' for name, markup in {
            "standard": r'\smuflGlyph "gClef"', "absent": r'\smuflGlyph "restQuarter"',
            "own": r'\smuflGlyph "houseMark"'}.items()}
        want = {"standard": "#f unread", "absent": "#t unread", "own": "#t read"}
        for (version, name), (run, _out) in self.run_all(sources).items():
            with self.subTest(version=version, case=name):
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertIn(f"STATE x {want[name]}", run.log)

    def test_the_svg_backend_draws_them(self):
        sources = {"a": self.probes({"own": r'\smuflGlyph "houseMark"',
                                     "alternate": r'\smuflAlternate "gClef" "gClefSmall"',
                                     "standard": r'\smuflGlyph "gClef"'}) + "{ s4 }\n"}
        for (version, _), (run, out) in self.run_all(sources, args=("--svg",)).items():
            with self.subTest(version=version):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                found = said(run.log)     # the boxes: the outline keeps those of the text
                for label, box in (("own", FIRST_OWN["houseMark"][1]), ("alternate", FIRST_OWN["gClefSmall"][1])):
                    for a, w in zip(found[label][0], box):
                        self.assertAlmostEqual(a, w, places=3, msg=label)
                svg = "".join(p.read_text(encoding="utf-8") for p in out.glob("score*.svg"))
                self.assertEqual(len(re.findall(r'<path stroke-width="0" ', svg)), 3)
                self.assertNotRegex(svg, "[\ue000-\uf8ff]")

    def test_pitch_and_midi_do_not_change(self):
        music = (r"\score { \new Staff { \key d \major \tempo 4 = 90 c'4%s fis'4%s bes'2%s } "
                 r"\layout { %s } \midi { } }")
        marks = (r' ^\markup \smuflGlyph "accidentalSharp"', r' ^\markup \smuflAlternate "gClef" "gClefSmall"',
                 r' _\markup \smuflWithFont #two \smuflGlyph "U+E050"')
        documents = {"plain": (tool.settings(on=False, probe=False), music % ("", "", "", "")),
                     "glyphs": (self.head(), music % (*marks, "")),
                     "glyphs-on": (self.head(), music % (*marks, r"\context { \Score \smuflOn }"))}
        for version in tool.VERSIONS:
            midi = {}
            for name, (head, source) in documents.items():
                out = self.tmp / "midi" / version / name
                out.mkdir(parents=True)
                (out / "score.ly").write_text('\\version "2.26.0"\n' + source, encoding="utf-8")
                run = tool.compile_(version, [out / "score.ly"], out, head)
                self.assertEqual(run.exit_code, 0, run.log)
                # with \smuflOn the font lacks signs of the score, which stay in Emmentaler: nothing else
                self.assertEqual([w for w in run.warnings if "does not have" not in w], [], run.log)
                if name != "plain":     # the glyphs are printed: the sharp on c, gClefSmall, gClef of two
                    self.assertEqual(sorted(code for p in run.printed if p.grob == "TextScript"
                                            for _f, code, _em in p.smufl), [0xE050, 0xE262, 0xF400])
                midi[name] = next(out.glob("score.mid*")).read_bytes()
            with self.subTest(version=version):
                self.assertTrue(midi["plain"].startswith(b"MThd"))
                self.assertEqual(midi["glyphs"], midi["plain"])
                self.assertEqual(midi["glyphs-on"], midi["plain"])

    def test_public_scheme_functions(self):
        sources = {"a": r"""
#(format (current-error-port) "\nPUBLIC ~a\n"
         (map (lambda (name) (smufl-glyph-present? one name))
              '("gClef" gClefSmall "U+F401" "U+E050" "gClefGone" "restQuarter" "notAGlyph" "U+41")))
"""}
        for (version, _), (run, _out) in self.run_all(sources).items():
            with self.subTest(version=version):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                self.assertIn("PUBLIC (#t #t #t #t #f #f #f #f)", run.log)

    def test_the_code_of_the_glyphs_compiles_without_messages(self):
        head = self.head("#(set! smufl::compile-warnings 1)\n")
        sources = {"a": self.probes({"x": r'\smuflAlternate "gClef" "gClefGone"'})}
        for args in ((), ("--svg",)):
            for (version, _), (run, _out) in self.run_all(
                    {f"a{len(args)}": sources["a"]}, head, args).items():
                with self.subTest(version=version, args=args):
                    self.assertEqual(run.exit_code, 0, run.log)
                    self.assertNotIn(";;;", run.log)

    @unittest.skipUnless(PINNED, "pinned fonts not in .cache")
    def test_specialist_symbols_and_alternates_of_the_real_fonts(self):
        names = ("stringsUpBow", "pluckedSnapPizzicatoAbove", "windClosedHole", "accidentalKoron",
                 "accSagittal5CommaUp", "handbellsMartellato", "pictXyl", "chantPunctum", "kahnToe")
        registry = self.catalog().registry
        (self.tmp / "profiles").mkdir()
        head, present = tool.settings(on=False), {}
        for ident in FONTS:
            font, path = tool.write_profile(ident, self.tmp / "profiles")
            entry = fc.FontCache(self.catalog()).load(font, ROOT / "data" / "fonts" / ident / f"{ident}_metadata.json")
            variantsfile.name_for(path).write_bytes(variantsfile.generate(entry, self.catalog()))
            # what the core says of the font, against what the adapter prints
            present[ident] = {n for n in names if entry.view().problem(registry.glyphs[n]) is None}
            head += f'{ident} = \\smuflFont "{font}" "{path}"\n'
        markups = {f"{ident}-{n}": f'\\smuflWithFont #{ident} \\smuflGlyph "{n}"' for ident in FONTS for n in names}
        markups.update({f"{ident}-flag": f'\\smuflWithFont #{ident} \\smuflAlternate "flag8thUp" "flag8thUpStraight"'
                        for ident in FONTS})
        self.assertTrue(all(present[i] for i in FONTS) and set().union(*present.values()) == set(names))
        absent = sorted(f"no glyph {n} in {FONTS[i]}" for i in FONTS for n in names if n not in present[i])
        self.assertTrue(absent)
        for (version, _), (run, _out) in self.run_all({"a": self.probes(markups)}, head + PROBE).items():
            with self.subTest(version=version):
                self.assertEqual(run.exit_code, 0, run.log)
                self.assertEqual(sorted(w.split(": ", 2)[-1] for w in run.warnings), absent, run.log)
                found = said(run.log)
                for ident in FONTS:
                    for name in names:
                        want = (f"otf:{registry.glyphs[name].codepoint:x}",) if name in present[ident] else ()
                        self.assertEqual(found[f"{ident}-{name}"][1], want, (ident, name))
                    code = int(found[f"{ident}-flag"][1][0].split(":")[1], 16)
                    self.assertGreaterEqual(code, 0xF400, ident)        # a glyph of the font's own

    @unittest.skipUnless(PINNED, "pinned fonts not in .cache")
    def test_glyphs_example(self):
        catalog = self.catalog()
        (self.tmp / "profiles").mkdir()
        for ident in ("bravura", "petaluma"):
            font, path = tool.write_profile(ident, self.tmp / "profiles")
            entry = fc.FontCache(catalog).load(font, ROOT / "data" / "fonts" / ident / f"{ident}_metadata.json")
            variantsfile.name_for(path).write_bytes(variantsfile.generate(entry, catalog))

        def one(version):
            out = self.tmp / f"example-{version}"
            return out, tool.compile_(version, [ROOT / "examples" / "glyphs.ly"], out, args=(
                "-I", str(ADAPTER.parent), "-I", str(tool.OTF), "-I", str(self.tmp / "profiles")))
        with ThreadPoolExecutor(max_workers=2) as pool:
            for out, run in pool.map(one, tool.VERSIONS):
                self.assertEqual((run.exit_code, run.warnings), (0, ()), run.log)
                self.assertGreaterEqual(tool.pdf_fonts(out / "glyphs.pdf"), {"Bravura", "Petaluma"})
                self.assertTrue(next(out.glob("glyphs.mid*")).read_bytes().startswith(b"MThd"))


if __name__ == "__main__":
    unittest.main()
