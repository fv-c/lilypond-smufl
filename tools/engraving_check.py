#!/usr/bin/env python3
"""What the entries of SMuFL ``engravingDefaults`` govern in LilyPond (task 07.01).

  engraving_check.py measure [--keep DIR]   print the size of every object, in staff spaces

Compiles ``corpus/engraving/defaults.ly`` with the pinned binaries, reads the lines, boxes and
curves of the finished stencils and gives, for each key of ``engravingDefaults`` that is a
length, the sizes that LilyPond printed. Sizes are in staff spaces of the staff of the object.
No font other than LilyPond's is needed.

Needs .cache (binaries). Exit codes: 0 ok, 1 problems, 3 not available.
"""

from __future__ import annotations

import argparse
import math
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import baseline  # noqa: E402

TOLERANCE = 0.001           # staff spaces; fixed before the first measure (contract 07.01)
CORPUS = ROOT / "corpus" / "engraving"
VERSIONS = ("2.26.0", "2.27.6")

# G id system name glyph-name duration-log staff-space staff-line-thickness line-thickness x
# staff-position
# P id kind numbers... (line: thickness x0 y0 x1 y1; box and glyph: x0 x1 y0 y1;
#   polygon: blot x y x y...; path: thickness and the 8 points; text: font file)
PROBE = r"""
#(define (engraving-numbers commands)
   (filter number? commands))
#(define (engraving-shift numbers dx dy)
   (if (null? numbers) '()
       (cons (+ (car numbers) dx)
             (cons (+ (cadr numbers) dy) (engraving-shift (cddr numbers) dx dy)))))
#(define (engraving-walk expr dx dy)
   (define (at list-of-points) (engraving-shift list-of-points dx dy))
   (define (arg n) (list-ref expr n))
   (cond
    ((not (pair? expr)) '())
    (else
     (case (car expr)
       ((translate-stencil)
        (engraving-walk (arg 2) (+ dx (car (arg 1))) (+ dy (cdr (arg 1)))))
       ((combine-stencil)
        (append-map (lambda (e) (engraving-walk e dx dy)) (cdr expr)))
       ((color) (engraving-walk (arg 2) dx dy))
       ((draw-line)
        (list (cons* 'line (arg 1) (at (list (arg 2) (arg 3) (arg 4) (arg 5))))))
       ((dashed-line)        ; thickness on off dx dy phase
        (list (cons* 'line (arg 1) (at (list 0 0 (arg 4) (arg 5))))))
       ((round-filled-box)   ; left right bottom top blot
        (list (list 'box (- dx (arg 1)) (+ dx (arg 2)) (- dy (arg 3)) (+ dy (arg 4)))))
       ((polygon) (list (cons* 'polygon (arg 2) (at (arg 1)))))
       ((path) (list (cons* 'path (arg 1) (at (engraving-numbers (arg 2))))))
       ((named-glyph)
        (let* ((glyph (ly:font-get-glyph (arg 1) (arg 2)))
               (x (ly:stencil-extent glyph X))
               (y (ly:stencil-extent glyph Y)))
          (list (list 'glyph (+ dx (car x)) (+ dx (cdr x)) (+ dy (car y)) (+ dy (cdr y))))))
       ((utf-8-string) (engraving-walk (arg 3) dx dy))
       ((glyph-string) (list (list 'text (arg 6))))
       (else '())))))
#(define engraving-count 0)
#(define engraving-systems 0)
#(define (engraving-grob system grob)
   (let ((s (ly:grob-property grob 'stencil #f)))
     (if (ly:stencil? s)
         (let ((name (grob::name grob))
               (staff (ly:grob-object grob 'staff-symbol #f)))
           (set! engraving-count (1+ engraving-count))
           (format #t "G\t~a\t~a\t~a\t~a\t~a\t~a\t~a\t~a\t~a\t~a\n"
                   engraving-count engraving-systems name
                   (if (memq name '(BarLine SpanBar)) (ly:grob-property grob 'glyph-name "-") "-")
                   (if (eq? name 'NoteHead) (ly:grob-property grob 'duration-log) "-")
                   (ly:staff-symbol-staff-space grob)
                   (ly:staff-symbol-line-thickness grob)
                   (ly:output-def-lookup (ly:grob-layout grob) 'line-thickness)
                   (ly:grob-relative-coordinate grob system X)
                   (if (ly:grob? staff) (ly:grob-relative-coordinate staff system Y) "-"))
           (for-each
            (lambda (primitive)
              (format #t "P\t~a\t~a\t~a\n" engraving-count (car primitive)
                      (string-join
                       (map (lambda (v) (format #f "~a" (if (number? v) (exact->inexact v) v)))
                            (cdr primitive))
                       "\t")))
            (engraving-walk (ly:stencil-expr s) 0 0))))))
#(define (engraving-probe layout pages)
   (for-each
    (lambda (page)
      (for-each
       (lambda (line)
         (let ((system (ly:prob-property line 'system-grob #f)))
           (if (ly:grob? system)
               (begin
                 (set! engraving-systems (1+ engraving-systems))
                 (for-each (lambda (grob) (engraving-grob system grob))
                           (ly:grob-array->list (ly:grob-object system 'all-elements)))))))
       (ly:prob-property page 'lines)))
    pages))
\paper { page-post-process = #engraving-probe }
"""


@dataclass
class Grob:
    system: int
    name: str
    glyph: str              # bar glyph of BarLine and SpanBar
    duration: str           # duration-log of NoteHead
    space: float            # staff space of its staff, in units of the grobs
    line: float             # staff line thickness of its staff
    layout_line: float      # line-thickness of the layout
    x: float                # in the system
    staff: str              # where its staff is in the system, or "-"
    prims: list             # (kind, values)

    def of(self, kind) -> list:
        return [v for k, v in self.prims if k == kind]


def parse(stdout) -> list:
    grobs = {}
    for text in stdout.splitlines():
        parts = text.split("\t")
        if parts[0] == "G":
            _, ident, system, name, glyph, duration, space, line, layout_line, x, staff = parts
            grobs[ident] = Grob(int(system), name, glyph, duration, float(space), float(line),
                                float(layout_line), float(x), staff, [])
        elif parts[0] == "P":
            _, ident, kind, *values = parts
            if kind != "text":
                values = [float(v) for v in values]
            grobs[ident].prims.append((kind, values))
    return list(grobs.values())


# ------------------------------------------------------------------ measures
# Each gives [(size in units of the grobs, staff space of the grob)].

def _each(grobs, names, function, glyphs=None) -> list:
    out = []
    for g in grobs:
        if g.name in names and (glyphs is None or g.glyph in glyphs):
            out += [(v, g.space) for v in function(g)]
    return out


def _strokes(g) -> list:
    return [v[0] for v in g.of("line")]


def _widths(g) -> list:
    return [x1 - x0 for x0, x1, _y0, _y1 in g.of("box")]


def _heights(g) -> list:
    return [y1 - y0 for _x0, _x1, y0, y1 in g.of("box")]


def _beam_ends(g) -> list:
    """``(centre, thickness)`` at the left end of each beam of a Beam grob."""
    out = []
    for blot, *points in g.of("polygon"):
        pairs = list(zip(points[::2], points[1::2]))
        left = min(x for x, _ in pairs)
        ys = [y for x, y in pairs if x - left < 0.1]
        out.append(((max(ys) + min(ys)) / 2, max(ys) - min(ys) + blot))
    return sorted(out)


def _beam_thickness(g) -> list:
    return [t for _c, t in _beam_ends(g)]


def _beam_gap(g) -> list:
    ends = _beam_ends(g)
    return [b[0] - a[0] - a[1] for a, b in zip(ends, ends[1:])] if len(ends) == 2 else []


def _curve_end(g) -> list:
    return [v[0] for v in g.of("path")]


def _curve_middle(g) -> list:
    out = []
    for thickness, *n in g.of("path"):
        p = list(zip(n[::2], n[1::2]))
        def middle(a, b, c, d):
            return tuple((a[i] + 3 * b[i] + 3 * c[i] + d[i]) / 8 for i in (0, 1))
        one, other = middle(*p[:4]), middle(*p[4:])
        out.append(math.dist(one, other) + thickness)
    return out


def _between(left, right):
    """Distance from the parts of a bar line that ``left`` picks to those of ``right``."""
    def measure(g):
        parts = [(x0, x1, "glyph") for x0, x1, _y0, _y1 in g.of("glyph")]
        boxes = [(x0, x1) for x0, x1, _y0, _y1 in g.of("box")]
        if boxes:
            thin = min(x1 - x0 for x0, x1 in boxes)
            parts += [(x0, x1, "thick" if x1 - x0 > thin + 1e-6 else "thin") for x0, x1 in boxes]
        # a span bar draws the same line once between each two staves
        parts = sorted({(round(x0, 6), round(x1, 6), kind) for x0, x1, kind in parts})
        return [b[0] - a[1] for a, b in zip(parts, parts[1:])
                if a[2] == left and b[2] == right]
    return measure


def _dash_length(g) -> list:
    return [max(_heights(g))] if g.of("box") else []


def _dash_gap(g) -> list:
    spans = sorted((y0, y1) for _x0, _x1, y0, y1 in g.of("box"))
    return [b[0] - a[1] for a, b in zip(spans, spans[1:])]


def _thick_width(g) -> list:
    return [max(_widths(g))] if g.of("box") else []


def _frame(g) -> list:
    return [min(x1 - x0, y1 - y0) for x0, x1, y0, y1 in g.of("box")]


def _h_bar(g) -> list:
    boxes = g.of("box")
    if not boxes:
        return []
    x0, x1, y0, y1 = max(boxes, key=lambda b: b[1] - b[0])
    return [y1 - y0]


def _ledger_extension(grobs) -> list:
    """(ledger - head) / 2 for quarter heads that have a ledger line to themselves. LilyPond
    shortens a ledger line that comes near another head, so the longest of each
    LedgerLineSpanner is the size that was asked for."""
    heads = [((g.system, g.staff), g.x + x0, g.x + x1) for g in grobs
             if g.name == "NoteHead" and g.duration == "2" for x0, x1, _y0, _y1 in g.of("glyph")]
    out = []
    for g in grobs:
        if g.name != "LedgerLineSpanner":
            continue
        found = []
        for x0, x1, _y0, _y1 in g.of("box"):
            left, right = g.x + x0, g.x + x1
            for staff, a, b in heads:
                width = b - a
                if staff == (g.system, g.staff) and left < a and b < right and right - left < 2 * width:
                    found.append((right - left - width) / 2)
        if found:
            out.append((max(found), g.space))
    return out


SLURS = ("Slur", "PhrasingSlur")
TIES = ("Tie", "RepeatTie", "LaissezVibrerTie")
BARS = ("BarLine", "SpanBar")


def _simple(names, function, glyphs=None):
    return lambda grobs: _each(grobs, names, function, glyphs)


MEASURES = {
    "staffLineThickness": _simple(("StaffSymbol",), _strokes),
    "stemThickness": _simple(("Stem",), _widths),
    "beamThickness": _simple(("Beam",), _beam_thickness),
    "beamSpacing": _simple(("Beam",), _beam_gap),
    "legerLineThickness": _simple(("LedgerLineSpanner",), _heights),
    "legerLineExtension": _ledger_extension,
    "slurEndpointThickness": _simple(SLURS, _curve_end),
    "slurMidpointThickness": _simple(SLURS, _curve_middle),
    "tieEndpointThickness": _simple(TIES, _curve_end),
    "tieMidpointThickness": _simple(TIES, _curve_middle),
    "thinBarlineThickness": lambda grobs: (_each(grobs, BARS, _widths, ("|",))
                                           + _each(grobs, ("SystemStartBar",), _widths)),
    "thickBarlineThickness": _simple(BARS, _thick_width, ("|.",)),
    "dashedBarlineThickness": _simple(BARS, _widths, ("!",)),
    "dashedBarlineDashLength": _simple(BARS, _dash_length, ("!",)),
    "dashedBarlineGapLength": _simple(("BarLine",), _dash_gap, ("!",)),
    "barlineSeparation": _simple(BARS, _between("thin", "thin"), ("||",)),
    "thinThickBarlineSeparation": _simple(BARS, _between("thin", "thick"), ("|.",)),
    "repeatBarlineDotSeparation": lambda grobs: (
        _each(grobs, BARS, _between("thin", "glyph"), (".|:",))
        + _each(grobs, BARS, _between("glyph", "thin"), (":|.",))),
    "bracketThickness": _simple(("SystemStartBracket",), _widths),
    "subBracketThickness": _simple(("SystemStartSquare",), _strokes),
    "hairpinThickness": _simple(("Hairpin",), _strokes),
    "octaveLineThickness": _simple(("OttavaBracket",), _strokes),
    "pedalLineThickness": _simple(("PianoPedalBracket",), _strokes),
    "repeatEndingLineThickness": _simple(("VoltaBracket",), _strokes),
    "arrowShaftThickness": _simple(("TextSpanner",), _strokes),
    "lyricLineThickness": _simple(("LyricExtender",), _heights),
    "textEnclosureThickness": _simple(("RehearsalMark",), _frame),
    "tupletBracketThickness": _simple(("TupletBracket",), _strokes),
    "hBarThickness": _simple(("MultiMeasureRest",), _h_bar),
}


def measure(key, grobs) -> list:
    """Sizes of ``key`` in staff spaces of the staff of each object."""
    return [value / space for value, space in MEASURES[key](grobs)]


# ------------------------------------------------------------------ LilyPond

def compile_(version, source, out, settings="") -> list:
    """Grobs of ``source`` compiled with ``settings`` included first; RuntimeError if it fails."""
    binary = baseline.binary(version)
    if not binary.exists():
        raise FileNotFoundError(binary)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    file = out / "settings.ily"
    file.write_text('\\version "2.26.0"\n' + settings + PROBE, encoding="utf-8")
    result = baseline.run([str(binary), "-dno-point-and-click", f"-dinclude-settings={file}",
                           "-o", str(out), str(source)], cwd=out)
    complaints = [t for t in result.stderr.splitlines() if "warning:" in t or "error:" in t]
    if result.returncode or complaints:
        raise RuntimeError("\n".join(complaints) or result.stderr[-2000:])
    return parse(result.stdout)


def report(keep=None, versions=VERSIONS) -> int:
    empty = 0
    with tempfile.TemporaryDirectory() as tmp:
        for version in versions:
            grobs = compile_(version, CORPUS / "defaults.ly", Path(keep or tmp).resolve() / version)
            print(version)
            for key in MEASURES:
                found = measure(key, grobs)
                if not found:
                    empty += 1
                    print(f"  {key}: nothing to measure")
                    continue
                low, high = min(found), max(found)
                spread = f" .. {high:.4f}" if high - low > TOLERANCE else ""
                print(f"  {key}: {low:.4f}{spread}  ({len(found)})")
    return 1 if empty else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    measure_ = sub.add_parser("measure", help="print the size of every object")
    measure_.add_argument("--keep", help="write the output of LilyPond here")
    args = parser.parse_args(argv)
    try:
        return report(args.keep)
    except FileNotFoundError as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
