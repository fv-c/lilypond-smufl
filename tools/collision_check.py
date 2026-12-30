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
  which must be that of Emmentaler;
* the clearance of the parentheses of ``\\parenthesize`` and of the pitch of a trill from
  what they enclose, between boxes as LilyPond places them: that of Emmentaler too.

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
# grobs that LilyPond puts round other grobs by their boxes, one glyph at each end
PARENTHESES = ("Parentheses", "TrillPitchParentheses")
# a ledger line goes through its notehead: this overlap must be there, however deep
EXPECTED = {"LedgerLineSpanner", "NoteHead"}
# Declared overlaps that the adapter does not remove, {(font, grobs): bound}: the curl of
# the 16th flag of Leland, stem down, reaches into its own notehead (contract 06.02); a ledger
# line, as long as in Emmentaler, reaches the parentheses of Leland round a note, which are
# narrower and so have their middle closer to the head at the same padding.
KNOWN = {("leland", frozenset({"NoteHead", "Flag"})): 0.029,
         ("leland", frozenset({"LedgerLineSpanner", "Parentheses"})): 0.028}

# A part is one glyph of a stencil (the whole stencil for ledger lines), at its place in the
# system. PAIR: two parts that overlap. GAP: the clearance of a part of a composed grob from
# the parts on its left. ENCLOSE: the clearances of two parentheses from what is inside.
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
   (let* ((s (ly:make-stencil (list 'translate-stencil (cons x y) expr) '(0 . 0) '(0 . 0)))
          (sides (ly:skylines-for-stencil s Y)))
     ;; the last field is the middle of the ink, not the origin: glyphs may be far from it
     (vector gi name i sides (ly:skylines-for-stencil s X)
             (+ (ly:skyline-max-height (car sides)) (ly:skyline-max-height (cdr sides))))))
#(define (collision-distance a b axis)
   (ly:skyline-distance (cdr (vector-ref a axis)) (car (vector-ref b axis))))
#(define (collision-overlap a b)
   (min (collision-distance a b 3) (collision-distance b a 3)
        (collision-distance a b 4) (collision-distance b a 4)))
#(define (collision-friends g)
   (append-map (lambda (s)
                 (let ((f (ly:grob-object g s)))
                   (cond ((ly:grob? f) (list f))
                         ((ly:grob-array? f) (ly:grob-array->list f))
                         (else '()))))
               (ly:grob-property g 'parenthesis-friends '())))
#(define (collision-enclosed line system g gi)
   (let ((stencils (and (memq (grob::name g) '(Parentheses TrillPitchParentheses))
                        (ly:grob-property g 'stencils #f))))
     (if (pair? stencils)
         (let* ((elements (ly:grob-array->list (ly:grob-object g 'elements)))
                (inside (fold (lambda (e box) (interval-union box (ly:grob-extent e system X)))
                              empty-interval
                              (append elements (append-map collision-friends elements))))
                (outside (ly:grob-extent g system X))
                (width (lambda (s) (interval-length (ly:stencil-extent s X)))))
           (format #t "ENCLOSE\t~a\t~a\t~a\t~a\t~a\n" line gi (grob::name g)
                   (- (car inside) (car outside) (width (car stencils)))
                   (- (cdr outside) (width (cadr stencils)) (cdr inside)))))))
#(define (collision-grob system g gi)
   ;; the parts of one grob, from the left
   (let ((s (and (memq (grob::name g)
                       '(NoteHead Accidental AccidentalCautionary AccidentalSuggestion
                         KeySignature KeyCancellation Dots Script Rest Flag LedgerLineSpanner
                         Parentheses TrillPitchParentheses TrillPitchHead
                         TrillPitchAccidental))
                 (ly:grob-property g 'stencil #f))))
     (if (ly:stencil? s)
         (let* ((x (ly:grob-relative-coordinate g system X))
                (y (ly:grob-relative-coordinate g system Y))
                (made (map (lambda (p)
                             (collision-part gi (grob::name g) 0 (+ x (car p)) (+ y (cadr p)) (caddr p)))
                           (collision-parts (ly:stencil-expr s) 0 0)))
                (parts (if (eq? (grob::name g) 'LedgerLineSpanner)
                           made                  ; in the order of LilyPond: by position
                           (sort made (lambda (a b) (< (vector-ref a 5) (vector-ref b 5)))))))
           ;; numbered from the left
           (for-each (lambda (p i) (vector-set! p 2 i)) parts (iota (length parts) 1))
           parts)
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
             (format #t "PART\t~a\t~a\t~a\t~a\n" line (vector-ref (car rest) 0)
                     (vector-ref (car rest) 1) (vector-ref (car rest) 2))
             (collision-gap line (car rest) before)
             (for-each (lambda (b) (collision-pair line (car rest) b)) (cdr rest))
             (loop (cdr rest) (cons (car rest) before)))))
     (for-each (lambda (g gi) (collision-enclosed line system g gi))
               grobs (iota (length grobs) 1))))
#(define (collision-probe layout pages)
   (let ((systems (filter ly:grob?
                          (map (lambda (l) (ly:prob-property l 'system-grob #f))
                               (append-map (lambda (p) (ly:prob-property p 'lines)) pages)))))
     (for-each collision-system (iota (length systems) 1) systems)))
\paper { page-post-process = #collision-probe }
"""


def measures(stdout) -> tuple:
    """``(overlaps, gaps, parts)``: {pair of parts: overlap}, {part: clearance on its
    left, or of one side of a pair of parentheses}, every part."""
    overlaps, gaps, parts = {}, {}, set()
    for line in stdout.splitlines():
        kind, *f = line.split("\t")
        if kind == "PART":
            parts.add((f[0], int(f[1]), f[2], int(f[3])))
        elif kind == "PAIR":
            key = tuple(sorted([(f[0], int(f[1]), f[2], int(f[3])), (f[0], int(f[4]), f[5], int(f[6]))]))
            overlaps[key] = float(f[7])
        elif kind == "GAP" and f[2] in COMPOSED:
            gaps[f[0], int(f[1]), f[2], int(f[3])] = float(f[4])
        elif kind == "ENCLOSE":
            for side, gap in enumerate(f[3:], 1):       # 1 left, 2 right
                gaps[f[0], int(f[1]), f[2], side] = float(gap)
    return overlaps, gaps, parts


def compare(got, plain, font_id=None) -> list:
    """``[(what, part or pair, excess)]`` of a run against the one with Emmentaler."""
    (overlaps, gaps, parts), (old_overlaps, old_gaps, old_parts) = got, plain
    if parts != old_parts:
        # pairs and clearances are matched by place: without the same parts they mean nothing
        return [("parts differ from the run with Emmentaler", len(parts ^ old_parts), 0.0)]
    out = []
    for pair, o in sorted(overlaps.items()):
        names = {pair[0][2], pair[1][2]}
        slash = pair[0][:2] == pair[1][:2] and names == {"Flag"}     # through its flag
        if slash or names == {"NoteHead"} or names == EXPECTED:
            continue
        excess = o - old_overlaps.get(pair, 0.0)
        if excess > max(TOLERANCE, KNOWN.get((font_id, frozenset(names)), 0.0)):
            out.append(("overlap", pair, excess))
    for pair in sorted(old_overlaps):
        if {pair[0][2], pair[1][2]} == EXPECTED and pair not in overlaps:
            out.append(("expected overlap missing", pair, old_overlaps[pair]))
    for part, gap in sorted(gaps.items()):
        if part not in old_gaps:
            if gap < -TOLERANCE:                # outlines that meet only in this font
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
                bad = compare(got, plain, font_id)
                known = len(compare(got, plain)) - len(bad)
                print(f"{version} {font_id}: {len(got[0])} overlapping pairs "
                      f"({len(plain[0])} in Emmentaler), {len(got[1])} clearances, "
                      f"{known} declared, {len(bad)} problems")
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
