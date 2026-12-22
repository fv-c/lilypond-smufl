#!/usr/bin/env python3
"""Whether the glyphs of the SMuFL adapter collide (task 06.02).

  collision_check.py [--font ID ...] [--keep DIR]

Compiles ``corpus/collisions/collisions.ly`` with the pinned binaries and the real fonts,
with and without the adapter, and measures on the finished layout with the skylines that
LilyPond takes from the outlines of the glyphs:

* how much two printed glyphs overlap; a pair may overlap only as much as the same pair
  does in Emmentaler. Two noteheads are not compared (it is the design of the font), and
  a ledger line must go through its notehead as it does in Emmentaler;
* the clearance between the glyphs of one grob (parentheses, naturals, key signatures),
  which must be that of Emmentaler.

Both within :data:`TOLERANCE` (contract 06.02, fixed before the adapter was changed).
``--keep`` also writes PNG images.

Needs .cache. Exit codes: 0 ok, 1 problems, 3 not available.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import adapter_check  # noqa: E402

TOLERANCE = 0.001           # staff spaces
CORPUS = ROOT / "corpus" / "collisions" / "collisions.ly"
# grobs whose glyphs LilyPond places side by side from the outlines of the glyphs
COMPOSED = ("Accidental", "AccidentalCautionary", "AccidentalSuggestion", "KeySignature",
            "KeyCancellation")
# a ledger line goes through its notehead: this overlap must be there, however deep
EXPECTED = {"LedgerLineSpanner", "NoteHead"}

# A part is one glyph of a stencil (the whole stencil for ledger lines), at its place in the
# system. PAIR: two parts that overlap. GAP: the clearance of a part of a composed grob from
# the parts on its left.
PROBE = r"""
#(define (collision-parts expr x y)
   (cond
    ((not (pair? expr)) '())
    ((eq? (car expr) 'translate-stencil)
     (collision-parts (caddr expr) (+ x (car (cadr expr))) (+ y (cdr (cadr expr)))))
    ((memq (car expr) '(named-glyph glyph-string utf-8-string round-filled-box))
     (list (list x y expr)))
    ((list? expr) (append-map (lambda (e) (collision-parts e x y)) (cdr expr)))
    (else '())))
#(define (collision-part gi name i x y expr)
   (let ((s (ly:make-stencil (list 'translate-stencil (cons x y) expr) '(0 . 0) '(0 . 0))))
     (vector gi name i (ly:skylines-for-stencil s Y) (ly:skylines-for-stencil s X) x)))
#(define (collision-distance a b axis)
   (ly:skyline-distance (cdr (vector-ref a axis)) (car (vector-ref b axis))))
#(define (collision-overlap a b)
   (min (collision-distance a b 3) (collision-distance b a 3)
        (collision-distance a b 4) (collision-distance b a 4)))
#(define (collision-grob system g gi)
   ;; the parts of one grob, from the left
   (let ((s (and (memq (grob::name g)
                       '(NoteHead Accidental AccidentalCautionary AccidentalSuggestion
                         KeySignature KeyCancellation Dots Script Rest Flag LedgerLineSpanner))
                 (ly:grob-property g 'stencil #f))))
     (if (ly:stencil? s)
         (let ((x (ly:grob-relative-coordinate g system X))
               (y (ly:grob-relative-coordinate g system Y))
               (found (sort (collision-parts (ly:stencil-expr s) 0 0)
                            (lambda (a b) (< (car a) (car b))))))
           (map (lambda (p i)
                  (collision-part gi (grob::name g) i (+ x (car p)) (+ y (cadr p)) (caddr p)))
                found (iota (length found) 1)))
         '())))
#(define (collision-gap line a before)
   (let* ((own (filter (lambda (b) (= (vector-ref b 0) (vector-ref a 0))) before))
          (near (fold (lambda (b n) (max n (collision-distance b a 3))) (- (inf)) own)))
     (if (< (- (inf)) near)
         (format #t "GAP\t~a\t~a\t~a\t~a\t~a\n" line (vector-ref a 0) (vector-ref a 1)
                 (vector-ref a 2) (- near)))))
#(define (collision-pair line a b)
   (let ((o (collision-overlap a b)))
     (if (< 0 o)
         (format #t "PAIR\t~a\t~a\t~a\t~a\t~a\t~a\t~a\t~a\n" line
                 (vector-ref a 0) (vector-ref a 1) (vector-ref a 2)
                 (vector-ref b 0) (vector-ref b 1) (vector-ref b 2) o))))
#(define (collision-system line system)
   (let* ((grobs (ly:grob-array->list (ly:grob-object system 'all-elements)))
          (parts (append-map (lambda (g gi) (collision-grob system g gi))
                             grobs (iota (length grobs) 1))))
     (let loop ((rest parts) (before '()))
       (if (pair? rest)
           (begin
             (collision-gap line (car rest) before)
             (for-each (lambda (b) (collision-pair line (car rest) b)) (cdr rest))
             (loop (cdr rest) (cons (car rest) before)))))))
#(define (collision-probe layout pages)
   (let ((systems (filter ly:grob?
                          (map (lambda (l) (ly:prob-property l 'system-grob #f))
                               (append-map (lambda (p) (ly:prob-property p 'lines)) pages)))))
     (for-each collision-system (iota (length systems) 1) systems)))
\paper { page-post-process = #collision-probe }
"""


def measures(stdout) -> tuple:
    """``(overlaps, gaps)``: {pair of parts: overlap}, {part: clearance on its left}."""
    overlaps, gaps = {}, {}
    for line in stdout.splitlines():
        kind, *f = line.split("\t")
        if kind == "PAIR":
            key = tuple(sorted([(f[0], int(f[1]), f[2], int(f[3])), (f[0], int(f[4]), f[5], int(f[6]))]))
            overlaps[key] = float(f[7])
        elif kind == "GAP" and f[2] in COMPOSED:
            gaps[f[0], int(f[1]), f[2], int(f[3])] = float(f[4])
    return overlaps, gaps


def compare(got, plain) -> list:
    """``[(what, part or pair, excess)]`` of a run against the one with Emmentaler."""
    (overlaps, gaps), (old_overlaps, old_gaps) = got, plain
    out = []
    for pair, o in sorted(overlaps.items()):
        names = {pair[0][2], pair[1][2]}
        if names == {"NoteHead"} or names == EXPECTED:
            continue
        excess = o - old_overlaps.get(pair, 0.0)
        if excess > TOLERANCE:
            out.append(("overlap", pair, excess))
    for pair in sorted(old_overlaps):
        if {pair[0][2], pair[1][2]} == EXPECTED and pair not in overlaps:
            out.append(("expected overlap missing", pair, old_overlaps[pair]))
    for part, gap in sorted(gaps.items()):
        if part not in old_gaps:
            out.append(("gap only with the adapter", part, gap))
        elif abs(gap - old_gaps[part]) > TOLERANCE:
            out.append(("clearance differs from Emmentaler", part, gap - old_gaps[part]))
    return out


def compile_(version, source, out, font=None, profile_file=None, args=()):
    """Compile with the probe: with the adapter and ``font``, or with LilyPond alone."""
    text = (adapter_check.settings(font, profile_file, probe=False) + PROBE if font
            else '\\version "2.26.0"\n' + PROBE)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    file = out / "settings.ily"
    file.write_text(text, encoding="utf-8")
    binary = adapter_check.baseline.binary(version)
    if not binary.exists():
        raise FileNotFoundError(binary)
    return adapter_check.baseline.run(
        [str(binary), "-dno-point-and-click", f"-dinclude-settings={file}", *args,
         "-o", str(out), str(source)], cwd=out)


def check(font_ids, keep=None, versions=adapter_check.VERSIONS) -> int:
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        for font_id in font_ids:
            font, path = adapter_check.write_profile(font_id, tmp)
            for version in versions:
                out = Path(keep or tmp).resolve() / version / font_id
                runs = [compile_(version, CORPUS, out, font, path,
                                 ("--png", "-dresolution=300") if keep else ()),
                        compile_(version, CORPUS, out / "emmentaler",
                                 args=("--png", "-dresolution=300") if keep else ())]
                for run in runs:
                    if run.returncode:
                        print(run.stderr[-2000:])
                        return 1
                got, plain = (measures(r.stdout) for r in runs)
                bad = compare(got, plain)
                print(f"{version} {font_id}: {len(got[0])} overlapping pairs "
                      f"({len(plain[0])} in Emmentaler), {len(got[1])} clearances, {len(bad)} problems")
                for what, where, value in bad:
                    print(f"  {what}: {where} by {value:.4f}")
                for line in runs[0].stderr.splitlines():
                    if "warning" in line or "error" in line:
                        print("  " + line)
                total += len(bad)
    return 1 if total else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--font", action="append", choices=sorted(adapter_check.FONTS))
    parser.add_argument("--keep", help="write PDF and PNG here")
    args = parser.parse_args(argv)
    try:
        return check(args.font or sorted(adapter_check.FONTS), args.keep)
    except FileNotFoundError as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
