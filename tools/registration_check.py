#!/usr/bin/env python3
"""Whether the symbols of the SMuFL adapter sit where SMuFL registers them (task 06.03).

  registration_check.py [--font ID ...] [--keep DIR]

Compiles ``corpus/registration/registration.ly`` with the pinned binaries and the real
fonts, with and without the adapter, and pairs the grobs of the two layouts. It reports
two things apart:

* presence: every grob that prints a music glyph with Emmentaler prints one of the font,
  except those of :data:`DECLARED`;
* position, within :data:`TOLERANCE` (contract 06.03, fixed before the adapter was
  changed). Vertically: the origin of a clef or rest is, from the staff, that of
  Emmentaler; so are the centres of the symbols of a time signature, of a staccato and of
  a tenuto inside the staff; a dynamic has in its grob the baseline of Emmentaler. Horizontally, from the
  note: a dynamic has there its ``opticalCenter``, or half its advance without one; an
  ornament or articulation its centre.

``--keep`` also writes PNG images.

Needs .cache. Exit codes: 0 ok, 1 problems, 3 not available.
"""

from __future__ import annotations

import argparse
import collections
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import adapter_check  # noqa: E402
from smufl_core import profile  # noqa: E402

TOLERANCE = 0.001           # staff spaces
CORPUS = ROOT / "corpus" / "registration" / "registration.ly"
CLEFS = ("Clef", "CueClef", "CueEndClef")
RESTS = ("Rest", "MultiMeasureRest")
SCRIPTS = ("Script", "MultiMeasureRestScript", "CaesuraScript")
GROBS = CLEFS + RESTS + SCRIPTS + ("TimeSignature", "DynamicText", "BreathingSign")
# Scripts that LilyPond quantizes to the staff: inside it, their height is from the staff
QUANTIZED = ("scripts.staccato", "scripts.tenuto")
# What stays in Emmentaler on purpose (contract 06.03): names of its glyphs
DECLARED = ("clefs.tab",              # TabStaff sets Clef.stencil over the score's
            "clefs.varC_change")      # only a substitute with a loss

# GROB system name x y staff-y staff-space centre-of-the-noteheads x0 y0 x1 y1 (key em x y)...
# A key is the name of an Emmentaler glyph or the codepoint of one of the font.
PROBE = r"""
#(define (registration-em expr)
   (cond
    ((not (pair? expr)) #f)
    ((eq? (car expr) 'glyph-string) (list-ref expr 3))
    ((list? expr) (any registration-em (cdr expr)))
    (else #f)))
#(define (registration-glyphs expr x y mm)
   (cond
    ((not (pair? expr)) '())
    ((eq? (car expr) 'translate-stencil)
     (registration-glyphs (caddr expr) (+ x (car (cadr expr))) (+ y (cdr (cadr expr))) mm))
    ((eq? (car expr) 'named-glyph) (list (list (caddr expr) 0 x y)))
    ((eq? (car expr) 'glyph-string)
     ;; a run of Emmentaler: (width y-extent dx dy cid name)
     (let loop ((items (list-ref expr 5)) (at x) (out '()))
       (if (null? items)
           (reverse out)
           (let ((i (car items)))
             (loop (cdr items) (+ at (car i))
                   (cons (list (last i) (* (list-ref expr 3) mm) (+ at (caddr i)) (+ y (cadddr i)))
                         out))))))
    ((eq? (car expr) 'utf-8-string)
     (let ((inner (cadddr expr)))
       (if (and (eq? (car inner) 'glyph-string) (string-prefix? "Emmentaler" (list-ref inner 2)))
           (registration-glyphs inner x y mm)
           (let ((em (registration-em inner)))
             (if em (list (list (char->integer (string-ref (caddr expr) 0)) (* em mm) x y)) '())))))
    ((list? expr) (append-map (lambda (e) (registration-glyphs e x y mm)) (cdr expr)))
    (else '())))
#(define (registration-grob index system grob)
   (let ((s (ly:grob-property grob 'stencil #f))
         (staff (ly:grob-object grob 'staff-symbol #f))
         (parent (ly:grob-parent grob X)))
     (if (and (ly:stencil? s) (not (ly:stencil-empty? s)))
         (let* ((x (ly:grob-relative-coordinate grob system X))
                (y (ly:grob-relative-coordinate grob system Y))
                (bar (if (ly:grob? staff)
                         staff
                         (ly:grob-object (ly:grob-parent grob Y) 'staff-symbol #f)))
                ;; LilyPond centres on the noteheads, not on the whole note column
                (heads (and (ly:grob? parent) (ly:grob-object parent 'note-heads #f)))
                (around (cond (heads (fold (lambda (h all)
                                             (interval-union all (ly:grob-extent h system X)))
                                           empty-interval (ly:grob-array->list heads)))
                              ((ly:grob? parent) (ly:grob-extent parent system X))
                              (else '(0 . 0)))))
           (format #t "GROB\t~a\t~a\t~a\t~a\t~a\t~a\t~a\t~a\t~a\n"
                   index (grob::name grob) x y
                   (if (ly:grob? bar) (ly:grob-relative-coordinate bar system Y) "?")
                   (if (ly:grob? bar) (ly:staff-symbol-staff-space grob) 1)
                   (if (interval-empty? around) x (/ (+ (car around) (cdr around)) 2))
                   (map exact->inexact
                        (list (car (ly:stencil-extent s X)) (car (ly:stencil-extent s Y))
                              (cdr (ly:stencil-extent s X)) (cdr (ly:stencil-extent s Y))))
                   (registration-glyphs (ly:stencil-expr s) x y
                                        (ly:output-def-lookup (ly:grob-layout grob) 'mm)))))))
#(define registration-systems 0)
#(define (registration-probe layout pages)
   (for-each
    (lambda (page)
      (for-each
       (lambda (line)
         (let ((system (ly:prob-property line 'system-grob #f)))
           (if (ly:grob? system)
               (begin
                 (set! registration-systems (1+ registration-systems))
                 (for-each
                  (lambda (grob)
                    (if (memq (grob::name grob) '(GROBS))
                        (registration-grob registration-systems system grob)))
                  (ly:grob-array->list (ly:grob-object system 'all-elements)))))))
       (ly:prob-property page 'lines)))
    pages))
\paper { page-post-process = #registration-probe }
""".replace("'(GROBS)", "'(%s)" % " ".join(GROBS))


@dataclass(frozen=True)
class Glyph:
    key: object             # Emmentaler name, or codepoint of the font
    em: float
    x: float                # origin
    y: float


@dataclass(frozen=True)
class Grob:
    system: int
    name: str
    x: float
    y: float
    staff: float
    space: float
    parent: float           # centre of the noteheads it is aligned on, else of the X-parent
    box: tuple              # x0 y0 x1 y1 of the stencil, from the grob
    glyphs: tuple


def _parse(text):
    tokens = text.replace("(", " ( ").replace(")", " ) ").split()

    def read(i):
        if tokens[i] != "(":
            t = tokens[i]
            if t.startswith('"'):
                return t.strip('"'), i + 1
            try:
                return float(t.replace("inf.0", "inf")), i + 1
            except ValueError:
                return t, i + 1
        out, i = [], i + 1
        while tokens[i] != ")":
            value, i = read(i)
            out.append(value)
        return out, i + 1

    return read(0)[0]


def grobs(stdout) -> list:
    out = []
    for line in stdout.splitlines():
        if line.startswith("GROB\t"):
            _, system, name, x, y, staff, space, parent, box, glyphs = line.split("\t")
            glyphs = tuple(Glyph(int(k) if isinstance(k, float) else k, em, gx, gy)
                           for k, em, gx, gy in _parse(glyphs))
            out.append(Grob(int(system), name, float(x), float(y), float(staff), float(space),
                            float(parent), tuple(_parse(box)), glyphs))
    return out


def table(profile_file) -> dict:
    """codepoint -> (advance, {anchor: (x, y)}) of a profile."""
    fields = {str(x[0]): x[1:] for x in profile.load(profile_file)[1:]}
    out = {}
    for _name, code, *parts in fields["glyphs"]:
        parts = {str(p[0]): p[1:] for p in parts}
        out[code] = (parts["advance"][0],
                     {str(a[0]): tuple(a[1:]) for a in parts.get("anchors", [])})
    return out


def pairs(got, plain) -> list:
    """Grobs of the two runs, matched by system, kind and order; ValueError if they differ."""
    def key(run):
        seen = collections.Counter()
        out = {}
        for g in run:
            seen[g.name] += 1
            out[g.name, seen[g.name]] = g
        return out

    got, plain = key(got), key(plain)
    if got.keys() != plain.keys():
        raise ValueError(f"grobs differ from the run with Emmentaler: {sorted(got.keys() ^ plain.keys())[:8]}")
    return [(k, got[k], plain[k]) for k in sorted(got)]


def presence(new: Grob, old: Grob, lacking=()):
    """What is missing of the font, or None; declared glyphs stay as they are, and those
    named in ``lacking``, which the adapter has said that the font does not have."""
    names = [g.key for g in old.glyphs]
    if not names or all(n in DECLARED or n in lacking for n in names):
        return None
    left = [g.key for g in new.glyphs if isinstance(g.key, str)]
    return f"Emmentaler {' '.join(left)}" if left or len(new.glyphs) == 0 else None


def position(new: Grob, old: Grob, font) -> list:
    """``[(what, error in staff spaces)]`` of a grob whose glyphs are of the font."""
    if not new.glyphs or any(isinstance(g.key, str) for g in new.glyphs) or not old.glyphs:
        return []
    space = new.space
    out = []

    def height(glyph, grob):
        return glyph.y - grob.staff

    first, was = new.glyphs[0], old.glyphs[0]
    if new.name in CLEFS + RESTS:
        out.append(("origin y", abs(height(first, new) - height(was, old)) / space))
    elif new.name == "TimeSignature":
        # Emmentaler digits stand on their baseline and are two spaces high, its other
        # symbols are centred on it; SMuFL centres both
        def centre(g, grob, emmentaler):
            digit = emmentaler and not str(g.key).startswith("timesig.")
            return height(g, grob) + (g.em / 4 if digit else 0)

        got = sorted(centre(g, new, False) for g in new.glyphs)
        want = sorted(centre(g, old, True) for g in old.glyphs)
        if len(got) != len(want):       # several digits side by side: rows only
            got, want = sorted({round(v, 4) for v in got}), sorted({round(v, 4) for v in want})
        if len(got) != len(want):
            out.append(("rows", float(abs(len(got) - len(want)))))
        out += [("centre y", abs(a - b) / space) for a, b in zip(got, want)]
    elif new.name == "DynamicText":
        out.append(("baseline", abs((first.y - new.y) - (was.y - old.y)) / space))
        advance, anchors = font[first.key]
        if len(new.glyphs) == 1 and "opticalCenter" in anchors:
            at = first.x + anchors["opticalCenter"][0] * first.em / 4
        else:
            left, right = min(new.glyphs, key=lambda g: g.x), max(new.glyphs, key=lambda g: g.x)
            at = (left.x + right.x + font[right.key][0] * right.em / 4) / 2
        want = old.x + (old.box[0] + old.box[2]) / 2 - old.parent
        out.append(("optical x", abs(at - new.parent - want) / space))
    elif new.name in SCRIPTS:
        def centre(g):
            return g.x + (g.box[0] + g.box[2]) / 2 - g.parent
        out.append(("centre x", abs(centre(new) - centre(old)) / space))
        if was.key in QUANTIZED:
            def middle(g):
                return g.y + (g.box[1] + g.box[3]) / 2 - g.staff
            if abs(middle(old)) < 2 * space:    # outside the staff LilyPond keeps the padding
                out.append(("centre y", abs(middle(new) - middle(old)) / space))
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


def check(font_ids, keep=None, versions=adapter_check.VERSIONS, show=12) -> int:
    total = 0
    with tempfile.TemporaryDirectory() as tmp:
        for font_id in font_ids:
            font, path = adapter_check.write_profile(font_id, tmp)
            metrics = table(path)
            for version in versions:
                out = Path(keep or tmp).resolve() / version / font_id
                images = ("--png", "-dresolution=200") if keep else ()
                runs = [compile_(version, CORPUS, out, font, path, images),
                        compile_(version, CORPUS, out / "emmentaler", args=images)]
                for run in runs:
                    if run.returncode:
                        print(run.stderr[-2000:])
                        return 1
                try:
                    matched = pairs(*(grobs(r.stdout) for r in runs))
                except ValueError as exc:
                    print(f"  {exc}")
                    return 1
                lacking = set(re.findall(r"smufl: ([^:]+): [^:]* does not have ", runs[0].stderr))
                missing = [(k, m) for k, new, old in matched if (m := presence(new, old, lacking))]
                measured = [(k, what, error) for k, new, old in matched
                            for what, error in position(new, old, metrics)]
                bad = [x for x in measured if x[2] > TOLERANCE]
                print(f"{version} {font_id}: {len(matched)} grobs, {len(missing)} not of the font, "
                      f"{len(measured)} positions, {len(bad)} off")
                worst = collections.defaultdict(list)
                for k, what, error in bad:
                    worst[k[0], what].append((error, k))
                for (name, what), found in sorted(worst.items()):
                    print(f"  {name} {what}: {len(found)} off, up to {max(found)[0]:.4f} at {max(found)[1]}")
                for k, what in missing[:show]:
                    print(f"  {k}: {what}")
                for line in runs[0].stderr.splitlines():
                    if "smufl" in line:
                        print("  " + line)
                total += len(bad) + len(missing)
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
