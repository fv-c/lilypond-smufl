#!/usr/bin/env python3
"""What the engraving defaults of a font do to a whole score (task 07.03).

  layout_check.py check [--font ID ...] [--keep DIR]   the comparison score against the tolerances
  layout_check.py gaps [--keep DIR]                    what stays out of reach, case by case
  layout_check.py images --out DIR [--font ID ...]     the comparison images (needs ImageMagick)

``check`` compiles ``corpus/layout/fixed.ly`` (breaks fixed, nothing justified) and ``free.ly``
(the breaks of LilyPond) with the pinned binaries in these ways:

  plain    LilyPond alone
  unused   the adapter included and a font loaded, not switched on
  undone   switched on and off again (``\\smuflOn \\smuflOff``)
  glyphs   switched on with ``\\smuflSet engraving-defaults lilypond``: the glyphs of the font,
           the sizes of LilyPond
  font     switched on: the glyphs and the sizes of the font

The tolerances, fixed before the first measure:

* ``unused`` and ``undone`` print what ``plain`` prints: the same grobs with the same glyphs, lines
  and places, and the same content streams in the PDF. Nothing may differ.
* ``font`` against ``glyphs``, so that only the sizes differ:
  - what is printed has the sizes that ``engraving_check.applied`` expects of the metadata
    (0.001 staff spaces), on the full and on the reduced staff; grace notes, cue voice and
    ``\\magnifyMusic``, which LilyPond sizes for itself, are listed and not judged;
  - two grobs that are not meant to touch (:data:`DESIGNED`) overlap no more than before, by
    more than 0.001 staff spaces;
  - what is apart inside a Beam, BarLine, SpanBar or LedgerLineSpanner stays apart;
  - no musical column moves more than 1 staff space within its system, no staff of a system
    moves against the first one more than 0.5, no system changes its width more than 1 %;
  - LilyPond breaks lines and pages at the same places.

Pairs that the overlap criterion does not allow, but that touched already with the sizes of
LilyPond, are listed with their bound in :data:`DECLARED`, added after the first measure and
printed as such.

Needs .cache (binaries; fonts for ``check`` and ``images``). Exit codes: 0 ok, 1 problems,
3 not available.
"""

from __future__ import annotations

import argparse
import math
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import adapter_check as adapter  # noqa: E402
import baseline  # noqa: E402
import engraving_check as engraving  # noqa: E402
from smufl_core import profile  # noqa: E402

CORPUS = ROOT / "corpus" / "layout"
GAPS = CORPUS / "gaps"
VERSIONS = engraving.VERSIONS
FONTS = engraving.FONTS

TOLERANCE = engraving.TOLERANCE         # staff spaces; sizes and overlaps
COLUMN_SHIFT = 1.0                      # staff spaces, a musical column within its system
STAFF_SHIFT = 0.5                       # staff spaces, a staff against the first of its system
WIDTH_CHANGE = 0.01                     # of the width of a system
REDUCED = 5 / 7                         # \magnifyStaff of the second clarinet

# Grobs meant to touch: LilyPond draws one onto the other. The staff lines are not compared
# at all, since every object of a staff lies on them.
DESIGNED = frozenset(frozenset(pair) for pair in (
    ("Stem", "NoteHead"), ("Stem", "Beam"), ("Stem", "Flag"),
    ("LedgerLineSpanner", "NoteHead"), ("LedgerLineSpanner", "Stem"),
    ("BarLine", "SpanBar"), ("SystemStartBar", "BarLine"), ("SystemStartBar", "SpanBar"),
    ("SystemStartBar", "SystemStartBracket"), ("SystemStartBar", "SystemStartBrace"),
    ("SystemStartBar", "SystemStartSquare")))
COMPOSED = ("BarLine", "SpanBar", "LedgerLineSpanner")      # and Beam, measured along Y
ON_NOTES = ("Stem", "Flag", "Beam", "Slur", "Tie")          # sized with the notes they are on

# Declared after the first measure, which the criterion above does not meet for these: pairs
# that overlap already with the sizes of LilyPond, a curve through a bar line or a stem, a
# tremolo on its accidental. Each deepens by the thickness that the font adds, at most by the
# bound given here (contract 07.03). A pair that did not touch before is never declared.
DECLARED = {
    frozenset(("BarLine", "Slur")): 0.05, frozenset(("BarLine", "Tie")): 0.05,
    frozenset(("SpanBar", "Slur")): 0.05, frozenset(("SpanBar", "Tie")): 0.05,
    frozenset(("Slur", "Stem")): 0.012,
    frozenset(("Accidental", "StemTremolo")): 0.006,
}

# Added to the probe of engraving_check, which gives G and P lines for every grob with a
# stencil, and overriding its hook.
# S system page offset x0 x1 y0 y1 moment    C system index name moment x
# B id y moment font-size-added                    O id id overlap
# Q id part x0 x1 y0 y1 (BarLine, SpanBar, ledgers)    W id part part gap (Beam)
PROBE = r"""
#(define (layout-moment m)
   (format #f "~a+~a" (ly:moment-main m) (ly:moment-grace m)))
#(define (layout-when grob)
   (cond
    ((not (ly:grob? grob)) "-")
    ((ly:item? grob)
     (let ((column (ly:item-get-column grob)))
       (if (ly:grob? column) (layout-moment (ly:grob-property column 'when)) "-")))
    (else (string-append (layout-when (ly:spanner-bound grob LEFT)) ".."
                         (layout-when (ly:spanner-bound grob RIGHT))))))
#(define (layout-leaves expr x y)
   (cond
    ((not (pair? expr)) '())
    ((eq? (car expr) 'translate-stencil)
     (layout-leaves (caddr expr) (+ x (car (cadr expr))) (+ y (cdr (cadr expr)))))
    ((eq? (car expr) 'combine-stencil)
     (append-map (lambda (e) (layout-leaves e x y)) (cdr expr)))
    ((eq? (car expr) 'color) (layout-leaves (caddr expr) x y))
    (else (list (list x y expr)))))
%% a part: #(id name k left-right down-up x0 x1 y0 y1)
#(define (layout-part id name k leaf)
   (let* ((s (ly:make-stencil (list 'translate-stencil (cons (car leaf) (cadr leaf)) (caddr leaf))
                              '(0 . 0) '(0 . 0)))
          (sides (ly:skylines-for-stencil s Y))
          (ends (ly:skylines-for-stencil s X)))
     (vector id name k sides ends
             (ly:skyline-max-height (car sides)) (ly:skyline-max-height (cdr sides))
             (ly:skyline-max-height (car ends)) (ly:skyline-max-height (cdr ends)))))
#(define (layout-distance a b axis)
   (ly:skyline-distance (cdr (vector-ref a axis)) (car (vector-ref b axis))))
#(define (layout-overlap a b)
   (min (layout-distance a b 3) (layout-distance b a 3)
        (layout-distance a b 4) (layout-distance b a 4)))
#(define (layout-pairs parts)
   ;; PARTS sorted by their left end: each against those that begin before it ends
   (let loop ((rest parts))
     (if (pair? rest)
         (let ((a (car rest)))
           (let inner ((others (cdr rest)))
             (if (and (pair? others) (<= (vector-ref (car others) 5) (vector-ref a 6)))
                 (let ((b (car others)))
                   (if (and (not (= (vector-ref a 0) (vector-ref b 0)))
                            (<= (vector-ref b 7) (vector-ref a 8))
                            (<= (vector-ref a 7) (vector-ref b 8)))
                       (let ((o (layout-overlap a b)))
                         (if (< 0 o)
                             (format #t "O\t~a\t~a\t~a\n" (vector-ref a 0) (vector-ref b 0) o))))
                   (inner (cdr others)))))
           (loop (cdr rest))))))
#(define (layout-grob system grob)
   ;; prints GROB and gives its parts, those of StaffSymbol excepted
   (let ((before engraving-count))
     (engraving-grob system grob)
     (if (= before engraving-count)
         '()
         (let ((id engraving-count)
               (name (grob::name grob))
               (x (ly:grob-relative-coordinate grob system X))
               (y (ly:grob-relative-coordinate grob system Y)))
           (format #t "B\t~a\t~a\t~a\t~a\n" id y (layout-when grob)
                   ;; over the size of the definition: what a context or a command added
                   (- (ly:grob-property grob 'font-size 0)
                      (or (assq-ref (or (assq-ref all-grob-descriptions name) '()) 'font-size)
                          0)))
           (if (eq? name 'StaffSymbol)
               '()
               (let* ((leaves (layout-leaves (ly:stencil-expr (ly:grob-property grob 'stencil)) x y))
                      (parts (filter (lambda (p) (and (<= (vector-ref p 5) (vector-ref p 6))
                                                      (<= (vector-ref p 7) (vector-ref p 8))))
                                     (map (lambda (leaf k) (layout-part id name k leaf))
                                          leaves (iota (length leaves))))))
                 (if (memq name '(BarLine SpanBar LedgerLineSpanner))
                     (for-each (lambda (p)
                                 (format #t "Q\t~a\t~a\t~a\t~a\t~a\t~a\n" id (vector-ref p 2)
                                         (vector-ref p 5) (vector-ref p 6)
                                         (vector-ref p 7) (vector-ref p 8)))
                               parts))
                 (if (eq? name 'Beam)
                     (for-each
                      (lambda (a)
                        (for-each
                         (lambda (b)
                           (if (< (vector-ref a 2) (vector-ref b 2))
                               (format #t "W\t~a\t~a\t~a\t~a\n" id (vector-ref a 2) (vector-ref b 2)
                                       (- (min (layout-distance a b 4) (layout-distance b a 4))))))
                         parts))
                      parts))
                 parts))))))
#(define (layout-system number page offset system)
   (let ((x (ly:grob-extent system system X))
         (y (ly:grob-extent system system Y))
         (columns (ly:grob-object system 'columns)))
     (format #t "S\t~a\t~a\t~a\t~a\t~a\t~a\t~a\t~a\n" number page offset (car x) (cdr x)
             (car y) (cdr y) (layout-when (ly:spanner-bound system LEFT)))
     (for-each (lambda (column k)
                 (format #t "C\t~a\t~a\t~a\t~a\t~a\n" number k (grob::name column)
                         (layout-moment (ly:grob-property column 'when))
                         (ly:grob-relative-coordinate column system X)))
               (ly:grob-array->list columns) (iota (ly:grob-array-length columns)))
     (let ((parts (append-map (lambda (grob) (layout-grob system grob))
                              (ly:grob-array->list (ly:grob-object system 'all-elements)))))
       (layout-pairs (sort parts (lambda (a b) (< (vector-ref a 5) (vector-ref b 5))))))))
#(define (layout-probe layout pages)
   (for-each
    (lambda (page number)
      (for-each
       (lambda (line)
         (let ((system (ly:prob-property line 'system-grob #f)))
           (if (ly:grob? system)
               (begin
                 (set! engraving-systems (1+ engraving-systems))
                 (layout-system engraving-systems number (ly:prob-property line 'Y-offset 0)
                                system)))))
       (ly:prob-property page 'lines)))
    pages (iota (length pages) 1)))
\paper { page-post-process = #layout-probe }
"""


@dataclass(frozen=True)
class System:
    number: int
    page: int
    offset: float
    width: float
    height: float
    moment: str                 # where it begins


@dataclass
class Run:
    """What LilyPond printed: see :data:`PROBE`."""
    output: str                 # the raw lines, for the comparison of whole runs
    pdf: str                    # hash of the content streams
    systems: list = field(default_factory=list)
    columns: dict = field(default_factory=dict)     # (system, index) -> (name, moment, x)
    grobs: list = field(default_factory=list)       # engraving.Grob, in the order printed
    places: list = field(default_factory=list)      # (y, moment, font-size) of each grob
    overlaps: dict = field(default_factory=dict)    # (i, j) indices of grobs -> depth
    boxes: dict = field(default_factory=dict)       # i -> {part: (x0, x1, y0, y1)}
    beams: dict = field(default_factory=dict)       # (i, part, part) -> gap

    def pairs(self, i) -> dict:
        """(part, part) -> gap between two parts of the composed grob ``i``."""
        if self.grobs[i].name == "Beam":
            return {(a, b): gap for (grob, a, b), gap in self.beams.items() if grob == i}
        parts = self.boxes.get(i, {})
        out = {}
        for a in parts:
            for b in parts:
                if a < b:
                    ax0, ax1, ay0, ay1 = parts[a]
                    bx0, bx1, by0, by1 = parts[b]
                    out[a, b] = max(bx0 - ax1, ax0 - bx1, by0 - ay1, ay0 - by1)
        return out


def read(stdout, pdf, boxes=None) -> Run:
    run = Run(stdout, pdf, grobs=engraving.parse(stdout, boxes))
    for line in stdout.splitlines():
        kind, *f = line.split("\t")
        if kind == "S":
            x0, x1, y0, y1 = map(float, f[3:7])
            run.systems.append(System(int(f[0]), int(f[1]), float(f[2]), x1 - x0, y1 - y0, f[7]))
        elif kind == "C":
            run.columns[int(f[0]), int(f[1])] = (f[2], f[3], float(f[4]))
        elif kind == "B":
            run.places.append((float(f[1]), f[2], float(f[3])))
        elif kind == "O":
            i, j = sorted((int(f[0]) - 1, int(f[1]) - 1))
            run.overlaps[i, j] = max(float(f[2]), run.overlaps.get((i, j), 0.0))
        elif kind == "Q":
            run.boxes.setdefault(int(f[0]) - 1, {})[int(f[1])] = tuple(map(float, f[2:6]))
        elif kind == "W":
            run.beams[int(f[0]) - 1, int(f[1]), int(f[2])] = float(f[3])
    if len(run.places) != len(run.grobs):
        raise RuntimeError(f"the probe gave {len(run.grobs)} grobs and {len(run.places)} places")
    return run


def compile_(version, source, out, settings="", boxes=None, allow=None) -> Run:
    """``source`` with ``settings`` included first; RuntimeError on any warning that ``allow``
    (a regular expression) does not match."""
    binary = baseline.binary(version)
    if not binary.exists():
        raise FileNotFoundError(binary)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    file = out / "settings.ily"
    file.write_text('\\version "2.26.0"\n' + settings + engraving.PROBE + PROBE, encoding="utf-8")
    result = baseline.run([str(binary), "-dno-point-and-click", f"-dinclude-settings={file}",
                           "-o", str(out), str(source)], cwd=out)
    complaints = [t for t in result.stderr.splitlines() if "warning:" in t or "error:" in t]
    if allow is not None:
        complaints = [t for t in complaints if not re.search(allow, t)]
    if result.returncode or complaints:
        raise RuntimeError(f"{version} {source}:\n" + ("\n".join(complaints) or result.stderr[-2000:]))
    pdf = out / f"{Path(source).stem}.pdf"
    return read(result.stdout, baseline.content_hash(pdf) if pdf.is_file() else "", boxes)


# ------------------------------------------------------------------ the ways of compiling

@dataclass(frozen=True)
class Font:
    name: str
    file: Path
    profile: Path
    values: dict                # engravingDefaults, staff spaces


def pinned(font_id, directory) -> Font:
    file, profile_file = adapter.write_profile(font_id, directory)
    return Font(font_id, file, profile_file, engraving.metadata_values(font_id))


def head_width(font) -> float:
    fields = {str(x[0]): x[1:] for x in profile.load(font.profile)[1:]}
    code = next(c for n, c, *_ in fields["glyphs"] if n == "noteheadBlack")
    box = adapter.glyph_boxes(font.profile)[code]
    return box[2] - box[0]


def loaded(font, options="") -> str:
    return (f"\\include {adapter.scheme_string(adapter.ADAPTER)}\n" + options
            + f"\\smuflLoad {adapter.scheme_string(font.file)} {adapter.scheme_string(font.profile)}\n")


def variants(font) -> dict:
    on = "\\layout { \\context { \\Score \\smuflOn } }\n"
    return {"unused": loaded(font),
            "undone": loaded(font) + "\\layout { \\context { \\Score \\smuflOn \\smuflOff } }\n",
            "glyphs": loaded(font, "\\smuflSet engraving-defaults lilypond\n") + on,
            "font": loaded(font) + on}


def compile_all(fonts, versions, base, allow=None) -> dict:
    """``{(version, font name or None, variant, source): Run}``."""
    jobs = []
    for version in versions:
        jobs += [(version, None, "plain", source, "", None) for source in ("fixed", "free")]
        for font in fonts:
            boxes = adapter.glyph_boxes(font.profile)
            for variant, settings in variants(font).items():
                sources = ("fixed",) if variant in ("unused", "undone") else ("fixed", "free")
                jobs += [(version, font.name, variant, source, settings, boxes) for source in sources]

    def one(job):
        version, name, variant, source, settings, boxes = job
        out = Path(base) / version / (name or "lilypond") / f"{variant}-{source}"
        return compile_(version, CORPUS / f"{source}.ly", out, settings, boxes, allow)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return {job[:4]: run for job, run in zip(jobs, pool.map(one, jobs))}


# ------------------------------------------------------------------ the comparisons

def same(plain, other) -> list:
    """What differs between two runs that must be identical."""
    problems = []
    if plain.output != other.output:
        a, b = plain.output.splitlines(), other.output.splitlines()
        lines = sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b))
        problems.append(f"{lines} lines of the layout differ from LilyPond alone")
    if plain.pdf != other.pdf:
        problems.append("the content of the PDF differs from LilyPond alone")
    return problems


def _shrunk(run, i) -> bool:
    """An object with a smaller font than its staff: grace notes, cue voice and
    \\magnifyMusic. \\magnifyStaff makes the fonts of its staff smaller too, by the same
    factor as its staff space."""
    return run.places[i][2] < 6 * math.log2(run.grobs[i].space) - TOLERANCE


def small(run) -> set:
    """Indices of the grobs that LilyPond sizes for itself: grace notes, cue voice and
    \\magnifyMusic. Beams and curves have no smaller font, so what is drawn on notes is one of
    them also where the note heads of its staff at its moment are."""
    def place(i):
        grob = run.grobs[i]
        return grob.system, grob.staff, run.places[i][1].split("..")[0]

    heads = {place(i) for i, g in enumerate(run.grobs) if g.name == "NoteHead" and _shrunk(run, i)}
    return {i for i, g in enumerate(run.grobs)
            if _shrunk(run, i) or (g.name in ON_NOTES and place(i) in heads)}


def _subset(run, reduced) -> list:
    own = small(run)
    return [g for i, g in enumerate(run.grobs)
            if i not in own and (abs(g.space - 1) > TOLERANCE) == reduced]


def sizes(plain, got, font) -> tuple:
    """``(problems, {key: (sizes on full staves, on the reduced one, of the small objects)})``."""
    problems, table = [], {}
    width = head_width(font)
    for reduced, magnification in ((False, 1), (True, REDUCED)):
        grobs, alone = _subset(got, reduced), _subset(plain, reduced)
        expected = engraving.applied(font.values, alone, width, magnification)
        expected = {k: v for k, v in expected.items() if engraving.measure(k, grobs)}
        where = "reduced staff" if reduced else "full staves"
        problems += [f"{where}: {p}" for p in engraving.compare_sizes(expected, grobs)]
    own = small(got)
    others = [g for i, g in enumerate(got.grobs) if i in own or g.name == "NoteHead"]
    for key in engraving.MEASURES:
        found = []
        for grobs in (_subset(got, False), _subset(got, True), others):
            found.append(tuple(sorted({round(v, 3) for v in engraving.measure(key, grobs)})))
        table[key] = tuple(found)
        if not found[0]:
            problems.append(f"{key}: nothing to measure on the full staves")
    return problems, table


def interference(glyphs, got) -> tuple:
    """``(problems, designed, declared)``; the last two are ``{pair of names: (pairs, deepest
    growth)}``."""
    problems, designed, declared = [], {}, {}
    for pair in sorted(set(glyphs.overlaps) | set(got.overlaps)):
        growth = got.overlaps.get(pair, 0.0) - glyphs.overlaps.get(pair, 0.0)
        if growth <= TOLERANCE:
            continue
        i, j = pair
        names = (got.grobs[i].name, got.grobs[j].name)
        key = tuple(sorted(names))
        kind = None
        if frozenset(names) in DESIGNED:
            kind = designed
        elif pair in glyphs.overlaps and growth <= DECLARED.get(frozenset(names), 0.0):
            kind = declared
        if kind is not None:
            count, deepest = kind.get(key, (0, 0.0))
            kind[key] = (count + 1, max(deepest, growth))
        else:
            system, moment = got.grobs[i].system, got.places[i][1]
            problems.append(f"{names[0]} and {names[1]} (system {system}, {moment}): overlap "
                            f"{glyphs.overlaps.get(pair, 0.0):.4f} -> {got.overlaps[pair]:.4f}")
    return problems, designed, declared


def clearances(glyphs, got) -> tuple:
    """``(problems, {grob name: (least gap before, after)})`` of the composed grobs."""
    problems, least = [], {}
    for i, grob in enumerate(glyphs.grobs):
        if grob.name not in COMPOSED + ("Beam",):
            continue
        before, after = glyphs.pairs(i), got.pairs(i)
        apart = {pair: gap for pair, gap in before.items() if gap > TOLERANCE}
        if not apart:
            continue
        now = [after.get(pair, -1.0) for pair in apart]
        low, high = least.get(grob.name, (float("inf"), float("inf")))
        least[grob.name] = (min(low, *apart.values()), min(high, *now))
        for pair, gap in apart.items():
            if after.get(pair, -1.0) <= TOLERANCE:
                problems.append(f"{grob.name} (system {grob.system}, {glyphs.places[i][1]}): parts "
                                f"{pair} were {gap:.4f} apart, now {after.get(pair, -1.0):.4f}")
    return problems, least


def _staves(run, system) -> list:
    """Places of the staff symbols of a system, from the top one."""
    found = sorted((run.places[i][0] for i, g in enumerate(run.grobs)
                    if g.name == "StaffSymbol" and g.system == system), reverse=True)
    return [found[0] - y for y in found]


def spacing(glyphs, got) -> tuple:
    """``(problems, (deepest column shift, staff shift, width change))`` of the fixed layout."""
    problems, columns, staves, widths = [], 0.0, 0.0, 0.0
    if [s.number for s in glyphs.systems] != [s.number for s in got.systems]:
        return [f"{len(glyphs.systems)} systems became {len(got.systems)}"], (0, 0, 0)
    if set(glyphs.columns) != set(got.columns):
        return ["the columns differ"], (0, 0, 0)
    for key, (name, moment, x) in glyphs.columns.items():
        if name != "PaperColumn":
            continue
        shift = abs(got.columns[key][2] - x)
        columns = max(columns, shift)
        if shift > COLUMN_SHIFT:
            problems.append(f"system {key[0]}, {moment}: the column moves {shift:.3f}")
    for before, after in zip(glyphs.systems, got.systems):
        old, new = _staves(glyphs, before.number), _staves(got, after.number)
        shift = max(abs(a - b) for a, b in zip(old, new)) if len(old) == len(new) else float("inf")
        staves = max(staves, shift)
        if shift > STAFF_SHIFT:
            problems.append(f"system {before.number}: a staff moves {shift:.3f}")
        change = abs(after.width - before.width) / before.width
        widths = max(widths, change)
        if change > WIDTH_CHANGE:
            problems.append(f"system {before.number}: width {before.width:.3f} -> {after.width:.3f}")
    return problems, (columns, staves, widths)


def breaks(run) -> list:
    return [(s.page, s.moment) for s in run.systems]


def strokes(grob) -> tuple:
    """Thicknesses of the lines, boxes, beams and curves of a grob."""
    found = [v[0] for v in grob.of("line")]
    found += [min(x1 - x0, y1 - y0) for x0, x1, y0, y1 in grob.of("box")]
    found += engraving._beam_thickness(grob) if grob.of("polygon") else []
    found += engraving._curve_end(grob) + engraving._curve_middle(grob)
    return tuple(sorted(round(v / grob.space, 3) for v in found))


def targets() -> set:
    return {t["grob"] for p in engraving.parameters().values() for t in p["targets"] if "grob" in t}


def coupled(glyphs, got) -> dict:
    """grob name -> (thicknesses before, after) of what no entry of the table governs and yet
    changes: LilyPond counts it in staff lines."""
    governed = targets() | {"SpanBar"}         # it draws with the values of its bar lines
    out = {}
    for before, after in zip(glyphs.grobs, got.grobs):
        if after.name in governed:
            continue
        old, new = strokes(before), strokes(after)
        if old != new:
            a, b = out.get(after.name, (set(), set()))
            out[after.name] = (a | set(old), b | set(new))
    return {k: (tuple(sorted(a)), tuple(sorted(b))) for k, (a, b) in out.items()}


def judge(runs, fonts, versions) -> list:
    """``[(version, font, problems, report lines)]``."""
    out = []
    for version in versions:
        plain = runs[version, None, "plain", "fixed"]
        for font in fonts:
            run = {v: runs[version, font.name, v, "fixed"]
                   for v in ("unused", "undone", "glyphs", "font")}
            glyphs, got = run["glyphs"], run["font"]
            problems, report = [], []
            for variant in ("unused", "undone"):
                problems += [f"{variant}: {p}" for p in same(plain, run[variant])]
            report.append(f"opt-out: {len(plain.grobs)} grobs, unused and undone "
                          + ("identical to LilyPond alone" if not problems else "DIFFER"))
            if [(g.system, g.name) for g in glyphs.grobs] != [(g.system, g.name) for g in got.grobs]:
                problems.append("glyphs and font do not print the same grobs")
                out.append((version, font.name, problems, report))
                continue
            found, table = sizes(plain, got, font)
            problems += found
            report.append(f"sizes: {len(table)} keys measured")
            for key, (full, reduced, small) in table.items():
                report.append(f"  {key}: font {font.values.get(key, '-')}, full {list(full)}, "
                              f"reduced {list(reduced)}, small {list(small)}")
            found, designed, declared = interference(glyphs, got)
            problems += found
            new = len([p for p in got.overlaps if p not in glyphs.overlaps])
            report.append(f"overlaps: {len(glyphs.overlaps)} pairs with the glyphs alone, "
                          f"{len(got.overlaps)} with the sizes, {new} of them new; "
                          f"{len(found)} over the tolerance and not declared")
            for what, kinds in (("designed contact", designed), ("DECLARED", declared)):
                for names, (count, deepest) in sorted(kinds.items()):
                    report.append(f"  {what} {names[0]}/{names[1]}: {count} deeper, "
                                  f"at most by {deepest:.4f}")
            found, least = clearances(glyphs, got)
            problems += found
            report.append("least gaps inside a grob: " + ", ".join(
                f"{name} {a:.3f} -> {b:.3f}" for name, (a, b) in sorted(least.items())))
            found, (columns, staves, widths) = spacing(glyphs, got)
            problems += found
            report.append(f"spacing: columns move at most {columns:.3f}, staves {staves:.3f}, "
                          f"widths {100 * widths:.2f} %")
            free = [runs[version, font.name, v, "free"] for v in ("glyphs", "font")]
            old, new = (breaks(r) for r in free)
            if old != new:
                problems.append(f"breaks: {old} -> {new}")
            report.append(f"free layout: {new[-1][0]} pages, {len(new)} systems, breaks "
                          + ("the same" if old == new else "DIFFERENT"))
            whole = runs[version, None, "plain", "free"]
            report.append(f"  LilyPond alone: {whole.systems[-1].page} pages, {len(whole.systems)} systems")
            for name, (a, b) in sorted(coupled(glyphs, got).items()):
                report.append(f"coupled {name}: {list(a)} -> {list(b)}")
            out.append((version, font.name, problems, report))
    return out


def check(font_ids=FONTS, keep=None, versions=VERSIONS) -> int:
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        fonts = [pinned(f, tmp) for f in font_ids]
        runs = compile_all(fonts, versions, Path(keep or tmp).resolve())
        for version, name, problems, report in judge(runs, fonts, versions):
            print(f"{version} {name}: {len(problems)} problems")
            for line in report:
                print(f"  {line}")
            for line in problems:
                print(f"  PROBLEM {line}")
            total += len(problems)
    return 1 if total else 0


# ------------------------------------------------------------------ what stays out of reach
# Each case is plain LilyPond in corpus/layout/gaps/, so it needs no font and no adapter. Each
# function gives (the gap is still there, what was measured).

def _depth(run, one, other) -> float:
    return max((depth for (i, j), depth in run.overlaps.items()
                if {run.grobs[i].name, run.grobs[j].name} == {one, other}), default=0.0)


def _bars(run, glyph) -> list:
    return [g for g in run.grobs if g.name == "BarLine" and g.glyph == glyph]


def _gap_ledger(run) -> tuple:
    depth = _depth(run, "Accidental", "LedgerLineSpanner")
    return depth > TOLERANCE, f"a ledger line enters an accidental by {depth:.4f}"


def _gap_kern(run) -> tuple:
    found = [(engraving._between("glyph", "thin")(g)[0], engraving._between("thin", "thick")(g)[0])
             for g in _bars(run, ":|.")]
    one = len(found) == 2 and all(abs(a - b) <= TOLERANCE for a, b in found) and found[0] != found[1]
    return one, "dots to thin, thin to thick: " + ", ".join(f"{a:.3f} and {b:.3f}" for a, b in found)


def _gap_dash(run) -> tuple:
    bar = _bars(run, "!")[0]
    dash, space = max(engraving._dash_length(bar)), max(engraving._dash_gap(bar))
    return (abs(space - 0.25) <= TOLERANCE and abs(dash - 0.75) <= TOLERANCE,
            f"space {space:.3f}, dash {dash:.3f}")


def _gap_beams(run) -> tuple:
    found = {}
    for g in run.grobs:
        if g.name == "Beam":
            ends = engraving._beam_ends(g)
            found[len(ends)] = [b[0] - a[0] - a[1] for a, b in zip(ends, ends[1:])]
    two, four = found[2], found[4]
    held = all(abs(v - 0.25) <= TOLERANCE for v in two)
    other = any(abs(v - 0.25) > TOLERANCE for v in four)
    return held and other, (f"two beams {[round(v, 3) for v in two]}, "
                            f"four beams {[round(v, 3) for v in four]}")


def _gap_grace(run) -> tuple:
    found = [round(max(engraving._beam_thickness(g)), 3) for g in sorted(
        (g for g in run.grobs if g.name == "Beam"), key=lambda g: g.x)]
    return found == [0.5, 0.384, 0.5], f"beams of 0.5, grace, 0.5 asked: {found}"


def _gap_magnify(run) -> tuple:
    """Stems, slurs and ties inside \\magnifyMusic keep the numbers of LilyPond, counted in
    the staff lines of the font."""
    own = small(run)
    stems = [(round(x1 - x0, 3), i in own) for i, g in enumerate(run.grobs) if g.name == "Stem"
             for x0, x1, _y0, _y1 in g.of("box")]
    normal = {w for w, inside in stems if not inside}
    inside = {w for w, inside in stems if inside}
    ends = [(round(engraving._curve_end(g)[0], 3), i in own) for i, g in enumerate(run.grobs)
            if g.name in ("Slur", "Tie")]
    curves = [sorted({w for w, is_inside in ends if is_inside == which}) for which in (False, True)]
    return (len(normal) == 1 and len(inside) == 1 and max(inside) > max(normal) + TOLERANCE,
            f"stems {sorted(normal)} outside, {sorted(inside)} inside; "
            f"ends of slurs and ties {curves[0]} outside, {curves[1]} inside")


def _gap_lines(run) -> tuple:
    found = sorted({round(v, 3) for g in run.grobs for v, _space in
                    engraving._each([g], ("StaffSymbol",), engraving._strokes)})
    return found == [0.1], f"staff lines {found}, 0.13 asked after the first note"


GAPS_FOUND = (  # id, file, what it is about, measure; G7 alone needs the adapter and a font
    ("G1", "ledger-accidental", "legerLineExtension longer than LilyPond's", _gap_ledger),
    ("G2", "repeat-kern", "barlineSeparation, thinThickBarlineSeparation, "
                          "repeatBarlineDotSeparation in one bar line", _gap_kern),
    ("G3", "dashed-gap", "dashedBarlineDashLength with dashedBarlineGapLength", _gap_dash),
    ("G4", "four-beams", "beamSpacing with four beams or more", _gap_beams),
    ("G5", "grace-beam", "beamThickness on grace notes", _gap_grace),
    ("G6", "lines-mid-music", "staffLineThickness changed during a staff", _gap_lines),
    ("G7", "magnify-music", "stemThickness inside \\magnifyMusic", _gap_magnify),
)
NEEDS_FONT = {"magnify-music"}


def gap_run(version, name, out, font=None, allow=None) -> Run:
    """The case ``name``; with ``font``, through the adapter."""
    if font is None:
        return compile_(version, GAPS / f"{name}.ly", out)
    return compile_(version, GAPS / f"{name}.ly", out, variants(font)["font"],
                    adapter.glyph_boxes(font.profile), allow)


def gaps(keep=None, versions=VERSIONS) -> int:
    missing = 0
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(keep or tmp).resolve()
        font = pinned("bravura", tmp)
        for version in versions:
            for ident, name, what, measure in GAPS_FOUND:
                run = gap_run(version, name, base / version / name,
                              font if name in NEEDS_FONT else None)
                there, detail = measure(run)
                missing += not there
                print(f"{version} {ident} {name}: {'as recorded' if there else 'NOT REPRODUCED'}; "
                      f"{what}; {detail}")
    return 1 if missing else 0


# ------------------------------------------------------------------ images

def images(out, font_ids=FONTS, version=VERSIONS[0]) -> int:
    """Per font: the three pages of the fixed layout with the glyphs alone in cyan and with the
    sizes of the font in red (black where both), and its first system one over the other:
    LilyPond alone, the glyphs of the font alone, the glyphs with the sizes of the font."""
    magick = shutil.which("magick")
    if not magick:
        raise FileNotFoundError("magick (ImageMagick)")
    binary = baseline.binary(version)
    if not binary.exists():
        raise FileNotFoundError(binary)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)

    def render(directory, source, settings, resolution):
        """The pages of ``source``."""
        directory.mkdir(parents=True)
        file = directory / "settings.ily"
        file.write_text('\\version "2.26.0"\n' + settings, encoding="utf-8")
        result = baseline.run([str(binary), "-dno-point-and-click", "--png",
                               f"-dresolution={resolution}", f"-dinclude-settings={file}",
                               "-o", str(directory / "p"), str(source)], cwd=directory)
        if result.returncode:
            raise RuntimeError(result.stderr[-2000:])
        return sorted(directory.glob("p*.png"))

    def magic(*args):
        subprocess.run([magick, *map(str, args)], check=True)

    def first_system(page, target):
        magic(page, "-trim", "+repage", "-bordercolor", "white", "-border", "12", target)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # the fixed layout with a page break at every break: its first page is its first system
        source = (CORPUS / "fixed.ly").read_text(encoding="utf-8")
        source = source.replace('"music.ily"', f'"{(CORPUS / "music.ily").as_posix()}"')
        source = source.replace("\\break s1", "\\pageBreak s1")
        single = tmp / "single.ly"
        single.write_text(source, encoding="utf-8")
        first_system(render(tmp / "plain", single, "", 150)[0], tmp / "plain.png")
        for font_id in font_ids:
            font = pinned(font_id, tmp)
            settings = variants(font)
            pages = {}
            for variant in ("glyphs", "font"):
                pages[variant] = render(tmp / font_id / f"{variant}-pages", CORPUS / "fixed.ly",
                                        settings[variant], 80)
                first_system(render(tmp / font_id / f"{variant}-system", single,
                                    settings[variant], 150)[0], tmp / f"{font_id}-{variant}.png")
            sheets = []
            for n, (old, new) in enumerate(zip(pages["glyphs"], pages["font"])):
                sheet = tmp / f"{font_id}-{n}.png"
                magic("(", old, "-colorspace", "Gray", ")", "(", new, "-colorspace", "Gray", ")",
                      "(", new, "-colorspace", "Gray", ")", "-combine", sheet)
                sheets.append(sheet)
            magic(*sheets, "-bordercolor", "gray70", "-border", "2", "+append", "-strip",
                  "-colors", "64", out / f"07.03-{font_id}-pagine.png")
            magic(tmp / "plain.png", tmp / f"{font_id}-glyphs.png", tmp / f"{font_id}-font.png",
                  "-background", "gray70", "-gravity", "north", "-splice", "0x3",
                  "-background", "white", "-gravity", "west", "-append",
                  "-colorspace", "Gray", "-strip", "-depth", "4",
                  out / f"07.03-{font_id}-dettaglio.png")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("check", help="the comparison score against the tolerances")
    two = sub.add_parser("gaps", help="what stays out of reach, case by case")
    three = sub.add_parser("images", help="the comparison images")
    for p in (one, three):
        p.add_argument("--font", action="append", choices=FONTS)
    for p in (one, two):
        p.add_argument("--keep", help="write the output of LilyPond here")
    three.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            return check(args.font or FONTS, args.keep)
        if args.command == "gaps":
            return gaps(args.keep)
        return images(args.out, args.font or FONTS)
    except FileNotFoundError as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
