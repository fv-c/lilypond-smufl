#!/usr/bin/env python3
"""What the entries of SMuFL ``engravingDefaults`` govern in LilyPond (tasks 07.01 and 07.02).

  engraving_check.py check [--keep DIR]     the table against what LilyPond prints
  engraving_check.py measure [--keep DIR]   print the size of every object, in staff spaces
  engraving_check.py applied [--keep DIR]   what the adapter prints with real fonts (07.02)

Compiles ``corpus/engraving/defaults.ly`` with the pinned binaries, reads the lines, boxes and
curves of the finished stencils and gives, for each key of ``engravingDefaults`` that is a
length, the sizes that LilyPond printed. Sizes are in staff spaces of the staff of the object.

``check`` sets each property of ``data/mapping/engraving-defaults.json`` to the value that
``adapter/ly/smufl/units.scm`` gives, and compares the size printed with the value asked for:
with distinct values at staff sizes 20 and 16, with those of the metadata of Bravura, Leland
and Petaluma, on staves reduced by ``\\magnifyStaff``, and without any override against the
defaults of the table. No font other than LilyPond's is needed.

``applied`` compiles the same music with the adapter switched on and the fonts Bravura, Leland
and Petaluma, and compares what is printed with their metadata: at staff sizes 20 and 16, on
reduced and on enlarged staves, and with ``\\smuflSet engraving-defaults lilypond``.

Needs .cache (binaries; fonts for ``applied``). Exit codes: 0 ok, 1 problems, 3 not available.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import adapter_check as adapter  # noqa: E402
import baseline  # noqa: E402
from smufl_core import profile  # noqa: E402

TOLERANCE = 0.001           # staff spaces; fixed before the first measure (contract 07.01)
CORPUS = ROOT / "corpus" / "engraving"
TABLE = ROOT / "data" / "mapping" / "engraving-defaults.json"
UNITS = ROOT / "adapter" / "ly" / "smufl" / "units.scm"
VERSIONS = ("2.26.0", "2.27.6")
FONTS = ("bravura", "leland", "petaluma")
MAGNIFICATION = 2 / 3

# One value for each length, all different, so that a value that reaches the wrong
# object is seen.
SYNTHETIC = {
    "staffLineThickness": 0.15, "stemThickness": 0.11, "beamThickness": 0.55, "beamSpacing": 0.22,
    "legerLineThickness": 0.18, "legerLineExtension": 0.37, "slurEndpointThickness": 0.06,
    "slurMidpointThickness": 0.27, "tieEndpointThickness": 0.07, "tieMidpointThickness": 0.24,
    "thinBarlineThickness": 0.17, "thickBarlineThickness": 0.52, "dashedBarlineThickness": 0.14,
    "dashedBarlineDashLength": 0.7, "dashedBarlineGapLength": 0.25, "barlineSeparation": 0.42,
    "thinThickBarlineSeparation": 0.44, "repeatBarlineDotSeparation": 0.33,
    "bracketThickness": 0.58, "subBracketThickness": 0.21, "hairpinThickness": 0.125,
    "octaveLineThickness": 0.135, "pedalLineThickness": 0.145, "repeatEndingLineThickness": 0.155,
    "arrowShaftThickness": 0.165, "lyricLineThickness": 0.175, "textEnclosureThickness": 0.185,
    "tupletBracketThickness": 0.195, "hBarThickness": 0.85,
}
TEXT_FONT = "TeX Gyre Schola"                  # comes with LilyPond

# G id system name glyph-name duration-log staff-space staff-line-thickness line-thickness x
# staff-position
# P id kind numbers... (line: thickness x0 y0 x1 y1; box and glyph: x0 x1 y0 y1;
#   polygon: blot x y x y...; path: thickness and the 8 points; text: x y em codepoint font file)
PROBE = r"""
#(define (engraving-numbers commands)
   (filter number? commands))
#(define (engraving-shift numbers dx dy)
   (if (null? numbers) '()
       (cons (+ (car numbers) dx)
             (cons (+ (cadr numbers) dy) (engraving-shift (cddr numbers) dx dy)))))
#(define (engraving-walk expr dx dy text mm)
   (define (at list-of-points) (engraving-shift list-of-points dx dy))
   (define (arg n) (list-ref expr n))
   (cond
    ((not (pair? expr)) '())
    (else
     (case (car expr)
       ((translate-stencil)
        (engraving-walk (arg 2) (+ dx (car (arg 1))) (+ dy (cdr (arg 1))) text mm))
       ((combine-stencil)
        (append-map (lambda (e) (engraving-walk e dx dy text mm)) (cdr expr)))
       ((color) (engraving-walk (arg 2) dx dy text mm))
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
       ((utf-8-string) (engraving-walk (arg 3) dx dy (arg 2) mm))
       ((glyph-string)                  ; the size is in mm
        (list (list 'text dx dy (* (arg 3) mm)
                    (if (= 1 (string-length text)) (char->integer (string-ref text 0)) 0)
                    (arg 6))))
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
            (engraving-walk (ly:stencil-expr s) 0 0 ""
                            (ly:output-def-lookup (ly:grob-layout grob) 'mm)))))))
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


def parse(stdout, boxes=None) -> list:
    """Grobs of the output of the probe. ``boxes`` (codepoint -> bbox of a profile) turns the
    characters of a SMuFL font into glyphs with their ink."""
    grobs = {}
    for text in stdout.splitlines():
        parts = text.split("\t")
        if parts[0] == "G":
            _, ident, system, name, glyph, duration, space, line, layout_line, x, staff = parts
            grobs[ident] = Grob(int(system), name, glyph, duration, float(space), float(line),
                                float(layout_line), float(x), staff, [])
        elif parts[0] == "P":
            _, ident, kind, *values = parts
            if kind == "text":
                *numbers, file = values
                x, y, em, code = map(float, numbers)
                box = (boxes or {}).get(int(code))
                if box:
                    x0, y0, x1, y1 = (v * em / 4 for v in box)
                    grobs[ident].prims.append(("glyph", [x + x0, x + x1, y + y0, y + y1]))
                values = [file]
            else:
                values = [float(v) for v in values]
            grobs[ident].prims.append((kind, values))
    # a span bar is on no staff and draws with the values of the bar lines that it joins, so
    # its sizes are counted in their staff space
    bars = [g for g in grobs.values() if g.name == "BarLine"]
    for g in grobs.values():
        if g.name == "SpanBar":
            joined = [b.space for b in bars if b.system == g.system and abs(b.x - g.x) < 0.01]
            g.space = joined[0] if joined else g.space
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
    # of two whole beams only: a beamlet of a slanted beam begins elsewhere, and the heights
    # of the left ends of the two would give the slope with the gap
    starts = [min(numbers[1::2]) for numbers in g.of("polygon")]       # blot, then x y ...
    if len(starts) == 2 and abs(starts[0] - starts[1]) > 0.1:
        return []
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
                # no shorter than the head: an extension of zero is a value too
                if (staff == (g.system, g.staff) and left < a + TOLERANCE and b - TOLERANCE < right
                        and right - left < 2 * width):
                    found.append((right - left - width) / 2)
        if found:
            out.append((max(found), g.space))
    return out


SLURS = ("Slur", "PhrasingSlur")
TIES = ("Tie", "RepeatTie", "LaissezVibrerTie")
BARS = ("BarLine", "SpanBar")
# what carries the text instructions of a score
TEXT_BOXES = ("RehearsalMark", "TextScript", "MultiMeasureRestText", "TextMark", "SectionLabel",
              "MetronomeMark", "TempoMark", "JumpScript", "CombineTextScript", "InstrumentSwitch",
              "SostenutoPedal", "UnaCordaPedal")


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
    # not SpanBar: between reduced staves it keeps the staff space of the normal ones
    "dashedBarlineDashLength": _simple(("BarLine",), _dash_length, ("!",)),
    "dashedBarlineGapLength": _simple(("BarLine",), _dash_gap, ("!",)),
    # the segno is drawn over two thin lines
    "barlineSeparation": _simple(BARS, _between("thin", "thin"), ("||", "S", "S-S")),
    "thinThickBarlineSeparation": _simple(BARS, _between("thin", "thick"), ("|.", "|.S")),
    "repeatBarlineDotSeparation": lambda grobs: (
        _each(grobs, BARS, _between("thin", "glyph"), (".|:", "[|:"))
        + _each(grobs, BARS, _between("glyph", "thin"), (":|.", ":|]", ":|.:"))),
    "bracketThickness": _simple(("SystemStartBracket",), _widths),
    "subBracketThickness": _simple(("SystemStartSquare",), _strokes),
    "hairpinThickness": _simple(("Hairpin",), _strokes),
    "octaveLineThickness": _simple(("OttavaBracket",), _strokes),
    "pedalLineThickness": _simple(("PianoPedalBracket",), _strokes),
    "repeatEndingLineThickness": _simple(("VoltaBracket",), _strokes),
    "arrowShaftThickness": _simple(("TextSpanner",), _strokes),
    "lyricLineThickness": _simple(("LyricExtender",), _heights),
    # a box does not follow \magnifyStaff, in LilyPond too: counted in the spaces of the
    # layout (GATE-07)
    "textEnclosureThickness": lambda grobs: [(v, 1.0) for g in grobs if g.name in TEXT_BOXES
                                             for v in _frame(g)],
    "tupletBracketThickness": _simple(("TupletBracket",), _strokes),
    "hBarThickness": _simple(("MultiMeasureRest",), _h_bar),
}


def measure(key, grobs) -> list:
    """Sizes of ``key`` in staff spaces of the staff of each object."""
    return [value / space for value, space in MEASURES[key](grobs)]


# ------------------------------------------------------------------ LilyPond

def compile_(version, source, out, settings="", boxes=None, allow=None) -> list:
    """Grobs of ``source`` compiled with ``settings`` included first; RuntimeError if it fails,
    or warns of something that ``allow`` (a regular expression) does not match."""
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
    if allow is not None:
        complaints = [t for t in complaints if not re.search(allow, t)]
    if result.returncode or complaints:
        raise RuntimeError("\n".join(complaints) or result.stderr[-2000:])
    return parse(result.stdout, boxes)


# ------------------------------------------------------------------ the table applied

HELPERS = r"""
#(define (engraving-head-width grob)
   ;; of the black head at the largest size among the heads of a LedgerLineSpanner, so that
   ;; grace notes get a shorter line; the spanner itself has the size of the normal staff
   ;; also on a reduced one. In staff spaces.
   (let* ((array (ly:grob-object grob 'note-heads #f))
          (heads (if (ly:grob-array? array) (ly:grob-array->list array) '()))
          (width (lambda (head)
                   (interval-length
                    (ly:stencil-extent
                     (ly:font-get-glyph (ly:grob-default-font head) "noteheads.s2") X)))))
     (/ (apply max (map width (if (pair? heads) heads (list grob))))
        (ly:staff-symbol-staff-space grob))))
#(define (engraving-convert unit value grob)
   ;; the thickness of the staff lines only where a unit needs it: asked by StaffSymbol
   ;; for its own thickness it would never end
   (smufl::engraving-property
    unit value
    (ly:staff-symbol-staff-space grob)
    (and (memq unit '(staff-lines curve-middle beam-gap)) (ly:staff-symbol-line-thickness grob))
    (ly:output-def-lookup (ly:grob-layout grob) 'line-thickness)
    (case unit
      ((head-widths) (engraving-head-width grob))
      ((beam-gap) (ly:grob-property grob 'beam-thickness))
      ((curve-middle) (ly:grob-property grob 'line-thickness))
      (else #f))))
#(define (engraving-always unit value)
   (lambda (grob) (engraving-convert unit value grob)))
#(define (engraving-for property glyphs unit value)
   (grob-transformer property
     (lambda (grob old)
       (if (member (ly:grob-property grob 'glyph-name) glyphs)
           (engraving-convert unit value grob)
           old))))
"""


def table() -> dict:
    return json.loads(TABLE.read_text(encoding="utf-8"))


def parameters() -> dict:
    return {p["key"]: p for p in table()["parameters"]}


def metadata_values(font_id) -> dict:
    """The lengths of ``engravingDefaults`` of a font, from its versioned metadata."""
    path = ROOT / "data" / "fonts" / font_id / f"{font_id}_metadata.json"
    found = json.loads(path.read_text(encoding="utf-8"))["engravingDefaults"]
    return {k: float(v) for k, v in found.items() if k in MEASURES}


def _scheme_strings(texts) -> str:
    return "(" + " ".join(f'"{t}"' for t in texts) + ")"


def _number(unit, value) -> str:
    """A value known before the music: ``layout-lines`` on a staff of normal size. The
    dimensions of $defaultpaper are in millimetres, not in staff spaces."""
    if unit != "layout-lines":
        raise ValueError(f"no number for the unit {unit}")
    return (f"#(/ {value} (/ (ly:output-def-lookup $defaultpaper 'line-thickness) "
            "(ly:output-def-lookup $defaultpaper 'output-scale)))")


def overrides(values, magnified=False, text_font=None) -> str:
    """LilyPond settings that give ``values`` (key -> staff spaces) to the targets of the
    table: a procedure, or a number where the table says that a procedure fails. With
    ``magnified``, what ``\\magnifyStaff`` multiplies gets a number too, and what needs a
    procedure there is left out."""
    lines, numbers = [], []
    pairs = [(key, value, target) for key, value in values.items()
             for target in parameters()[key]["targets"]]
    # a value for some bar lines only is laid over the one for all of them, so comes after
    for key, value, target in sorted(pairs, key=lambda p: "when" in p[2]):
        if "paper" in target:
            continue
        grob, prop, unit = target["grob"], target["property"], target["unit"]
        when = target.get("when")
        name = f"{grob}.{prop}"          # 2.26.0 ignores Score. inside \\context
        fails = target.get("procedureFails")
        if magnified and fails == "magnifyStaff":
            # one number for all bar lines: the thin and the two-thin-lines values
            if not when or key == "barlineSeparation":
                numbers.append(f"    \\override {name} = {_number(unit, value)}")
        elif fails == "markup-box":
            numbers.append(f"    \\override {name} = {_number(unit, value)}")
        elif when:
            lines.append(f"    \\override {name} = #(engraving-for '{prop} "
                         f"'{_scheme_strings(when)} '{unit} {value})")
        else:
            lines.append(f"    \\override {name} = #(engraving-always '{unit} {value})")
    out = f'#(primitive-load "{UNITS.as_posix()}")\n' + HELPERS
    out += "\\layout {\n  \\context {\n    \\Score\n" + "\n".join(lines + numbers) + "\n  }\n}\n"
    if text_font:
        out += f'\\paper {{ property-defaults.fonts.serif = "{text_font}" }}\n'
    return out


@dataclass(frozen=True)
class Scenario:
    name: str
    values: dict
    size: int = 20
    magnified: bool = False
    text_font: str | None = None

    def settings(self) -> str:
        head = f"#(set-global-staff-size {self.size})\n" if self.size != 20 else ""
        if not self.values:
            return head
        return head + overrides(self.values, self.magnified, self.text_font)

    def expected(self) -> dict:
        """key -> size in staff spaces that every object of the key must have."""
        out = dict(self.values)
        dash = self.values.get("dashedBarlineDashLength")
        gap = self.values.get("dashedBarlineGapLength")
        if dash is not None:                    # dash and gap make one staff space
            out["dashedBarlineGapLength"] = 1 - dash
        elif gap is not None:
            out["dashedBarlineDashLength"] = 1 - gap
        if self.magnified:
            # LilyPond does not let staff lines shrink; one number serves all bar lines
            if "staffLineThickness" in out:
                out["staffLineThickness"] /= MAGNIFICATION
            for key in ("dashedBarlineThickness", "thinThickBarlineSeparation",
                        "repeatBarlineDotSeparation"):
                out.pop(key, None)
        return out


def scenarios() -> list:
    without_gap = {k: v for k, v in SYNTHETIC.items() if k != "dashedBarlineGapLength"}
    out = [Scenario("lilypond", {}),
           Scenario("synthetic", without_gap, text_font=TEXT_FONT),
           Scenario("synthetic-16pt", without_gap, size=16),
           Scenario("gap", {"dashedBarlineGapLength": SYNTHETIC["dashedBarlineGapLength"]}),
           Scenario("magnified", without_gap, magnified=True)]
    for font in FONTS:
        values = metadata_values(font)
        if "dashedBarlineDashLength" in values:
            values.pop("dashedBarlineGapLength", None)
        out.append(Scenario(font, values))
    return out


def compare(scenario, grobs) -> list:
    """What is wrong in the grobs of a scenario, as lines of text."""
    problems = []
    if not scenario.values:
        for key in MEASURES:
            found, want = measure(key, grobs), parameters()[key]["lilypondDefault"]
            stray = [v for v in found if all(abs(v - w) > TOLERANCE for w in want)]
            unseen = [w for w in want if all(abs(v - w) > TOLERANCE for v in found)]
            if stray or unseen:
                problems.append(f"{key}: default {sorted({round(v, 4) for v in found})}, "
                                f"the table says {want}")
        return problems
    for key, want in scenario.expected().items():
        found = measure(key, grobs)
        off = [v for v in found if abs(v - want) > TOLERANCE]
        if not found:
            problems.append(f"{key}: nothing to measure")
        elif off:
            problems.append(f"{key}: asked {want:.4f}, {len(off)} of {len(found)} off, "
                            f"{sorted({round(v, 4) for v in off})}")
    return problems


def limits_seen(scenario, grobs) -> list:
    """Two restrictions that the table states, checked so that they stay true."""
    problems = []
    gap = scenario.values["beamSpacing"]
    four = [b[0] - a[0] - a[1] for g in grobs if g.name == "Beam" and len(g.of("polygon")) == 4
            for a, b in zip(_beam_ends(g), _beam_ends(g)[1:])]
    if not four or any(abs(v - gap) <= TOLERANCE for v in four):
        problems.append(f"four beams: {sorted({round(v, 4) for v in four})}, expected another gap than {gap}")
    dots = scenario.values["repeatBarlineDotSeparation"]
    lines = [v for v, space in _each(grobs, BARS, _between("thick", "thin"), (".|:",))]
    if not lines or any(abs(v - dots) > TOLERANCE for v in lines):
        problems.append(f"repeat bar line: thick and thin {sorted({round(v, 4) for v in lines})}, "
                        f"expected the distance of the dots, {dots}")
    if scenario.text_font:
        files = {v[0] for g in grobs if g.name == "RehearsalMark" for v in g.of("text")}
        if not files or not all("texgyreschola" in f for f in files):
            problems.append(f"textFontFamily: rehearsal mark from {sorted(files)}")
    return problems


def source_of(scenario) -> Path:
    return CORPUS / ("magnified.ly" if scenario.magnified else "defaults.ly")


# ------------------------------------------------------------------ the adapter (07.02)

# What LilyPond counts in staff lines: a staff reduced by \magnifyStaff keeps it, as it keeps
# its lines, so in staff spaces of that staff it is larger
KEPT_ON_REDUCED_STAVES = (
    "staffLineThickness", "stemThickness", "legerLineThickness", "slurEndpointThickness",
    "slurMidpointThickness", "tieEndpointThickness", "tieMidpointThickness", "hairpinThickness",
    "octaveLineThickness", "pedalLineThickness", "arrowShaftThickness", "tupletBracketThickness")
LEDGER_FRACTION = 0.25          # LedgerLineSpanner.length-fraction of LilyPond


def applied(values, plain, head_width, magnification=1) -> dict:
    """key -> the sizes, in staff spaces, that the adapter may print with a font that gives
    ``values`` and a black notehead ``head_width`` wide: the value of the font where it is in
    range, else LilyPond's own, ``plain`` being what it prints without the adapter at the same
    staff size and magnification."""
    table_ = parameters()
    values = {k: v for k, v in values.items()
              if k in MEASURES and table_[k]["range"][0] <= v <= table_[k]["range"][1]}
    out = {}
    for key in MEASURES:
        if key in values:
            value = values[key]
            if magnification < 1 and key in KEPT_ON_REDUCED_STAVES:
                value /= magnification
            out[key] = (value,)
        else:
            out[key] = tuple(sorted(set(measure(key, plain))))
    # a fraction of the head that is printed, and never longer than that of LilyPond
    longest = LEDGER_FRACTION * head_width
    out["legerLineExtension"] = (min(values.get("legerLineExtension", longest), longest),)
    # dash and gap make one staff space, and the length of the dash comes first
    if "dashedBarlineDashLength" in values:
        out["dashedBarlineGapLength"] = (1 - values["dashedBarlineDashLength"],)
    elif "dashedBarlineGapLength" in values:
        out["dashedBarlineDashLength"] = (1 - values["dashedBarlineGapLength"],)
    return out


def compare_sizes(expected, grobs) -> list:
    """What the objects of each key of ``expected`` print that is none of its sizes."""
    problems = []
    for key, want in expected.items():
        found = measure(key, grobs)
        off = [v for v in found if all(abs(v - w) > TOLERANCE for w in want)]
        if not found:
            problems.append(f"{key}: nothing to measure")
        elif off:
            problems.append(f"{key}: expected {[round(w, 4) for w in want]}, {len(off)} of {len(found)} "
                            f"off, {sorted({round(v, 4) for v in off})}")
    return problems


def adapter_settings(font, profile_file, size=20, options="") -> str:
    """Settings that switch the adapter on for the whole score."""
    head = f"#(set-global-staff-size {size})\n" if size != 20 else ""
    return (head + f"\\include {adapter.scheme_string(adapter.ADAPTER)}\n" + options
            + f"\\smuflLoad {adapter.scheme_string(font)} {adapter.scheme_string(profile_file)}\n"
            + "\\layout { \\context { \\Score \\smuflOn } }\n")


def magnified_source(magnification, directory) -> Path:
    """``magnified.ly`` with another magnification of its staves."""
    text = (CORPUS / "magnified.ly").read_text(encoding="utf-8")
    text = text.replace("2/3", magnification).replace('"music.ily"', f'"{(CORPUS / "music.ily").as_posix()}"')
    path = Path(directory) / "resized.ly"
    path.write_text(text, encoding="utf-8")
    return path


# name, magnification of the staves, staff size, options before the load
APPLIED = (("normal", None, 20, ""), ("16pt", None, 16, ""), ("reduced", "2/3", 20, ""),
           ("enlarged", "3/2", 20, ""), ("off", None, 20, "\\smuflSet engraving-defaults lilypond\n"))


def check_applied(font_ids=FONTS, keep=None, versions=VERSIONS) -> int:
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(keep or tmp).resolve()
        files = {f: adapter.write_profile(f, tmp) for f in font_ids}
        sources = {None: CORPUS / "defaults.ly", "2/3": CORPUS / "magnified.ly",
                   "3/2": magnified_source("3/2", tmp)}
        jobs = [(f, v, case) for f in font_ids for v in versions for case in APPLIED]
        # LilyPond alone, for what a font does not give
        plain_jobs = sorted({(v, m, s) for _f, v, (_n, m, s, _o) in jobs}, key=str)

        def alone(job):
            version, magnification, size = job
            head = f"#(set-global-staff-size {size})\n" if size != 20 else ""
            out = base / version / "lilypond" / f"{size}-{(magnification or '1').replace('/', '-')}"
            return compile_(version, sources[magnification], out, head)

        def one(job):
            font_id, version, (name, magnification, size, options) = job
            font, profile_file = files[font_id]
            return compile_(version, sources[magnification], base / version / font_id / name,
                            adapter_settings(font, profile_file, size, options),
                            adapter.glyph_boxes(profile_file))

        with ThreadPoolExecutor(max_workers=4) as pool:
            compiled = list(pool.map(one, jobs))
            plain = dict(zip(plain_jobs, pool.map(alone, plain_jobs)))
        heads = {}
        for font_id, (_font, profile_file) in files.items():
            fields = {str(x[0]): x[1:] for x in profile.load(profile_file)[1:]}
            code = next(c for n, c, *_ in fields["glyphs"] if n == "noteheadBlack")
            box = adapter.glyph_boxes(profile_file)[code]
            heads[font_id] = box[2] - box[0]
    for (font_id, version, (name, magnification, size, _options)), grobs in zip(jobs, compiled):
        values = {} if name == "off" else metadata_values(font_id)
        top, bottom = map(int, (magnification or "1/1").split("/"))
        found = compare_sizes(applied(values, plain[version, magnification, size], heads[font_id],
                                      top / bottom), grobs)
        sizes = sum(len(measure(k, grobs)) for k in MEASURES)
        print(f"{version} {font_id} {name}: {len(MEASURES)} keys, {sizes} sizes, {len(found)} problems")
        for line in found:
            print(f"  {line}")
        total += len(found)
    return 1 if total else 0


def check(keep=None, versions=VERSIONS) -> int:
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        jobs = [(v, s) for v in versions for s in scenarios()]

        def one(job):
            version, scenario = job
            out = Path(keep or tmp).resolve() / version / scenario.name
            return compile_(version, source_of(scenario), out, scenario.settings())

        with ThreadPoolExecutor(max_workers=4) as pool:
            compiled = list(pool.map(one, jobs))
    for (version, scenario), grobs in zip(jobs, compiled):
        problems = compare(scenario, grobs)
        if scenario.name.startswith("synthetic"):
            problems += limits_seen(scenario, grobs)
        checked = scenario.expected() if scenario.values else MEASURES
        sizes = sum(len(measure(k, grobs)) for k in checked)
        print(f"{version} {scenario.name}: {len(checked)} keys, {sizes} sizes, {len(problems)} problems")
        for line in problems:
            print(f"  {line}")
        total += len(problems)
    return 1 if total else 0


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
    for name, text in (("check", "the table against what LilyPond prints"),
                       ("measure", "print the size of every object"),
                       ("applied", "what the adapter prints with real fonts")):
        sub.add_parser(name, help=text).add_argument("--keep", help="write the output of LilyPond here")
    args = parser.parse_args(argv)
    try:
        if args.command == "applied":
            return check_applied(keep=args.keep)
        return {"check": check, "measure": report}[args.command](args.keep)
    except FileNotFoundError as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3
    except RuntimeError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
