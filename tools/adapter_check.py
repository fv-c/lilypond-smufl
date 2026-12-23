#!/usr/bin/env python3
"""What the SMuFL adapter prints, read back from LilyPond (task 05.01).

  adapter_check.py check [--font ID ...] [--keep DIR]   essential corpus with real fonts
  adapter_check.py bench [--repeat N]                   time with and without the adapter

``check`` compiles ``corpus/essential/*.ly`` with the pinned binaries, the adapter switched on
from outside (``-dinclude-settings``) and a probe that lists the glyphs of the finished layout
with the font file they come from. It compares, grob by grob, the glyphs printed with those
that the resolver of the core (03.03) gives for the recorded requests of the corpus; every
glyph must come from the chosen file, with the extents of its profile; the font must be in
the PDF; the only warnings are those of :data:`WARNINGS`.

Needs .cache (binaries, and the pinned fonts). Exit codes: 0 ok, 1 problems, 3 not available.
"""

from __future__ import annotations

import argparse
import re
import statistics
import subprocess
import sys
import tempfile
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import baseline  # noqa: E402
import corpus_requests  # noqa: E402
from smufl_core import build as b, fontcache as fc, outlinefile, profile  # noqa: E402

ADAPTER = ROOT / "adapter" / "ly" / "smufl" / "smufl.ily"
FONTS = {"bravura": "Bravura", "leland": "Leland", "petaluma": "Petaluma"}
OTF = ROOT / ".cache" / "fonts" / "otf"
VERSIONS = ("2.26.0", "2.27.6")
# LilyPond does not say what \stopped and \open mean: contract 05.01.
UNKNOWN_MEANING = ("scripts.stopped", "scripts.open")
WARNINGS = {f"smufl: {name}: the glyph depends on context that LilyPond does not give; Emmentaler is used"
            for name in UNKNOWN_MEANING}
# Grobs of the corpus with Emmentaler glyphs that the adapter does not override yet.
LEFT = {"Arpeggio", "CodaMark", "MultiMeasureRestNumber", "SegnoMark", "SustainPedal",
        "SystemStartBrace", "SystemStartBracket", "VoltaBracket", "OttavaBracket", "ClefModifier",
        "TupletNumber"}

PROBE = r"""
#(define (adapter-probe-walk expr text)
   (cond
    ((not (pair? expr)) '())
    ((eq? (car expr) 'named-glyph) (list (list "E" (caddr expr))))
    ((eq? (car expr) 'utf-8-string) (adapter-probe-walk (cadddr expr) (caddr expr)))
    ((eq? (car expr) 'glyph-string)
     (if (string-prefix? "Emmentaler" (list-ref expr 2))
         (map (lambda (g) (list "E" (last g))) (list-ref expr 5))
         (list (list "S" (list-ref expr 6) (map char->integer (string->list text))
                     (exact->inexact (list-ref expr 3))))))
    ((not (list? expr)) '())
    (else (append-map (lambda (e) (adapter-probe-walk e text)) (cdr expr)))))
#(define (adapter-probe layout pages)
   (for-each
    (lambda (page)
      (for-each
       (lambda (line)
         (let ((system (ly:prob-property line 'system-grob #f)))
           (if (ly:grob? system)
               (for-each
                (lambda (grob)
                  (let ((stencil (ly:grob-property grob 'stencil #f)))
                    (if (ly:stencil? stencil)
                        (let ((x (ly:stencil-extent stencil X)) (y (ly:stencil-extent stencil Y)))
                          (format #t "PROBE\t~a\t~a\t~a\t~a\t~a\t~a\t~s\n" (grob::name grob)
                                  (car x) (car y) (cdr x) (cdr y)
                                  (ly:output-def-lookup (ly:grob-layout grob) 'mm)
                                  (adapter-probe-walk (ly:stencil-expr stencil) ""))))))
                (ly:grob-array->list (ly:grob-object system 'all-elements))))))
       (ly:prob-property page 'lines)))
    pages))
\paper { page-post-process = #adapter-probe }
"""


@dataclass(frozen=True)
class Printed:
    """One grob: its extents, Emmentaler glyph names, SMuFL ``(file, codepoint, em)``."""
    grob: str
    extents: tuple                  # x0, y0, x1, y1 in staff spaces
    emmentaler: tuple
    smufl: tuple


@dataclass(frozen=True)
class Run:
    exit_code: int
    printed: tuple
    warnings: tuple
    log: str


def scheme_string(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def settings(font=None, profile_file=None, on=True, probe=True) -> str:
    """Text of a file for ``-dinclude-settings``: adapter loaded and, if ``on``, active."""
    lines = ['\\version "2.26.0"', f"\\include {scheme_string(ADAPTER)}"]
    if font is not None:
        lines.append(f"\\smuflLoad {scheme_string(font)} {scheme_string(profile_file)}")
    if on:
        lines.append("\\layout { \\context { \\Score \\smuflOn } }")
    return "\n".join(lines) + (PROBE if probe else "\n")


_ITEM = re.compile(r'\("E" "([^"]*)"\)|\("S" (#f|"[^"]*") \(([\d ]*)\) ([\d.]+)\)')


def _printed(line) -> Printed:
    grob, *box, mm, items = line.split("\t")
    emmentaler, smufl = [], []
    for name, file, codes, size in _ITEM.findall(items):
        if name:
            emmentaler.append(name)
        else:
            smufl += [(file.strip('"'), int(c), float(size) * float(mm)) for c in codes.split()]
    return Printed(grob, tuple(float(v.replace("inf.0", "inf")) for v in box), tuple(emmentaler), tuple(smufl))


def compile_(version, sources, out, settings_text=None, cwd=None, args=()) -> Run:
    """Compile ``sources`` (one process) into ``out``; the probe lines are in ``printed``."""
    binary = baseline.binary(version)
    if not binary.exists():
        raise FileNotFoundError(binary)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    options = ["-dno-point-and-click", *args]
    if settings_text is not None:
        file = out / "settings.ily"
        file.write_text(settings_text, encoding="utf-8")
        options.append(f"-dinclude-settings={file}")
    result = baseline.run([str(binary), *options, "-o", str(out), *map(str, sources)], cwd=cwd or out)
    warnings = tuple(m.group(1).strip() for m in
                     re.finditer(r"(?:warning|error): (.*)", result.stderr))
    return Run(result.returncode, tuple(_printed(x[6:]) for x in result.stdout.splitlines()
                                        if x.startswith("PROBE\t")), warnings, result.stderr)


def pdf_fonts(path) -> set:
    """PostScript names of the fonts of a PDF, subset prefixes removed."""
    data = Path(path).read_bytes()
    chunks = [data]
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            chunks.append(zlib.decompress(match.group(1)))
        except zlib.error:
            pass
    return {name.decode() for chunk in chunks for name in
            re.findall(rb"/(?:BaseFont|FontName)\s*/(?:[A-Z]{6}\+)?([A-Za-z0-9_-]+)", chunk)}


def write_profile(font_id, directory) -> tuple:
    """``(font file, profile file)`` for a pinned font."""
    font = OTF / f"{FONTS[font_id]}.otf"
    if not font.is_file():
        raise FileNotFoundError(font)
    catalog = b.load_catalog()
    entry = fc.FontCache(catalog).load(font, ROOT / "data" / "fonts" / font_id / f"{font_id}_metadata.json")
    path = Path(directory) / f"{font_id}.smufl.scm"
    path.write_bytes(profile.generate(entry, catalog))
    return font, path


def write_outlines(font_id, directory) -> tuple:
    """``(font file, profile file)`` for a pinned font, with its outline file next to the
    profile, so that the svg backend draws the glyphs (SVG.02)."""
    font, path = write_profile(font_id, directory)
    catalog = b.load_catalog()
    entry = fc.FontCache(catalog).load(font, ROOT / "data" / "fonts" / font_id / f"{font_id}_metadata.json")
    outlinefile.name_for(path).write_bytes(outlinefile.generate(entry, catalog))
    return font, path


def glyph_boxes(profile_file) -> dict:
    """codepoint -> bbox (None without ink) of a profile."""
    fields = {str(x[0]): x[1:] for x in profile.load(profile_file)[1:]}
    out = {}
    for _name, code, *parts in fields["glyphs"]:
        out[code] = next((tuple(p[1:]) for p in parts if p[0] == "bbox"), None)
    return out


def expected(font_id) -> dict:
    """grob -> (codepoints of the SMuFL font, Emmentaler names), from the core's resolver."""
    registry = b.load_registry()[0]
    out = {}
    for request, found in corpus_requests.resolve(font_id)[0]:
        for grob in request["grobs"]:
            smufl, legacy = out.setdefault(grob, (set(), set()))
            if found.uses_smufl and request["element"] not in UNKNOWN_MEANING:
                smufl.update(registry.glyphs[g].codepoint for g in found.glyphs)
            elif found.strategy != "geometric":
                legacy.add(request["element"])
    return out


def problems(run: Run, font_id, font, boxes) -> list:
    """What differs between a run of the corpus and what the core says, as text."""
    out = []
    if run.exit_code:
        return [f"exit {run.exit_code}: {run.log[-1500:]}"]
    if set(run.warnings) != WARNINGS:
        out.append(f"warnings: {sorted(set(run.warnings) ^ WARNINGS)}")
    got, file = {}, str(font.resolve())
    for p in run.printed:
        smufl, legacy = got.setdefault(p.grob, (set(), set()))
        smufl.update(code for name, code, _em in p.smufl if name == file)
        legacy.update(p.emmentaler)
        for name, code, _em in p.smufl:
            # text fonts have no business with private codepoints, nor the SMuFL font with text
            if (name == file) != (0xE000 <= code <= 0xF8FF):
                out.append(f"{p.grob}: U+{code:04X} from {name}")
        if len(p.smufl) == 1 and p.smufl[0][0] == file and not p.emmentaler and p.grob != "BarLine":
            box, em = boxes[p.smufl[0][1]], p.smufl[0][2]
            size = (p.extents[2] - p.extents[0], p.extents[3] - p.extents[1])
            want = ((box[2] - box[0]) * em / 4, (box[3] - box[1]) * em / 4)
            if max(abs(a - w) for a, w in zip(size, want)) > 2e-3:
                out.append(f"{p.grob}: U+{p.smufl[0][1]:04X} has size {size}, the profile says {want}")
    for grob, (smufl, legacy) in sorted(expected(font_id).items()):
        printed = got.get(grob, (set(), set()))
        if grob in LEFT:
            if printed[0]:
                out.append(f"{grob}: listed as not replaced, prints SMuFL glyphs")
        elif printed != (smufl, legacy):
            out.append(f"{grob}: printed {sorted(map(hex, printed[0]))} {sorted(printed[1])}, "
                       f"expected {sorted(map(hex, smufl))} {sorted(legacy)}")
    return out


def check(font_ids, keep=None, versions=VERSIONS) -> int:
    sources = sorted(corpus_requests.CORPUS.glob("*.ly"))
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(keep) if keep else Path(tmp)
        files = {f: write_profile(f, tmp) for f in font_ids}
        jobs = [(f, v) for f in font_ids for v in versions]

        def one(job):
            font_id, version = job
            out = base / version / font_id
            run = compile_(version, sources, out, settings(*files[font_id]), cwd=corpus_requests.CORPUS)
            found = problems(run, font_id, files[font_id][0], glyph_boxes(files[font_id][1]))
            for source in sources if not run.exit_code else ():
                fonts = pdf_fonts(out / f"{source.stem}.pdf")
                if FONTS[font_id] not in fonts:
                    found.append(f"{source.stem}.pdf: {FONTS[font_id]} is not embedded: {sorted(fonts)}")
            return len(run.printed), sum(len(p.smufl) for p in run.printed), found

        total = 0
        with ThreadPoolExecutor(max_workers=3) as pool:
            for (font_id, version), (grobs, glyphs, found) in zip(jobs, pool.map(one, jobs)):
                print(f"{version} {font_id}: {len(sources)} files, {grobs} grobs, "
                      f"{glyphs} characters set by Pango, {len(found)} problems")
                for text in found:
                    print(f"  {text}")
                total += len(found)
    return 1 if total else 0


BENCH = r"""\version "2.26.0"
upper = { \clef treble \time 4/4 c''4 d'' e'' f'' | g'1 | a'2 r2 | fis'4 bes' r8 c''8 r4 |
  cis''4-. c''\mf d''' e''' | \clef bass c4 e g b | \clef treble b4 c' r2 | }
lower = { \clef bass c2 g, | c1 | r4 a, bes,2 | r2 r4 r8 g,8 | e,4 f, g, a, | c1 | r1 | }
\score { \new PianoStaff << \new Staff \repeat unfold 40 \upper \new Staff \repeat unfold 40 \lower >> }
"""


def bench(repeat) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        font, path = write_profile("bravura", tmp)
        source = Path(tmp) / "bench.ly"
        source.write_text(BENCH, encoding="utf-8")
        cases = {"without adapter": None, "included only": settings(on=False, probe=False),
                 "loaded, not on": settings(font, path, on=False, probe=False),
                 "on": settings(font, path, probe=False)}
        for version in VERSIONS:
            times = {name: [] for name in cases}
            for _ in range(repeat):             # interleaved, one process at a time
                for name, text in cases.items():
                    start = time.perf_counter()
                    run = compile_(version, [source], Path(tmp) / "out", text)
                    times[name].append(time.perf_counter() - start)
                    if run.exit_code or run.warnings:
                        print(run.log)
                        return 1
            base = statistics.median(times["without adapter"])
            for name, values in times.items():
                m = statistics.median(values)
                print(f"{version} {name}: {m:.2f} s ({(m / base - 1) * 100:+.1f} %)")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check")
    p.add_argument("--font", action="append", choices=sorted(FONTS))
    p.add_argument("--keep", help="write the output here instead of a temporary directory")
    sub.add_parser("bench").add_argument("--repeat", type=int, default=3)
    args = parser.parse_args(argv)
    try:
        if args.command == "bench":
            return bench(args.repeat)
        return check(args.font or sorted(FONTS), args.keep)
    except FileNotFoundError as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
