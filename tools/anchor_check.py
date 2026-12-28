#!/usr/bin/env python3
"""Whether the stems of a score meet the anchors of the SMuFL font (task 06.01).

  anchor_check.py [--font ID ...] [--keep DIR]

Compiles ``corpus/anchors/anchors.ly`` with the pinned binaries and the real fonts, and
measures on the finished layout every attachment of a stem to a notehead and to a flag
against the anchors of the metadata, within :data:`TOLERANCE` (contract 06.01, fixed before
the tests). The position of a flag glyph comes from its printed extents and the bbox of the
profile, not from what the adapter computes. ``--keep`` also writes PNG images.

It then compiles ``corpus/anchors/styles.ly``, every head style with stems, and fails if a
stem stands on another side of its head than with Emmentaler (left, middle, right) and the
support matrix does not declare it, or if a declared one does not (GATE-08).

Needs .cache. Exit codes: 0 ok, 1 problems, 3 not available.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import adapter_check  # noqa: E402
import specialist_check  # noqa: E402
from smufl_core import build as b, profile  # noqa: E402

TOLERANCE = 0.001           # staff spaces
CORPUS = ROOT / "corpus" / "anchors" / "anchors.ly"
STYLES = ROOT / "corpus" / "anchors" / "styles.ly"

# Each stem: the style of its head, its direction and where it stands on the head, 0 at
# the left edge and 1 at the right one
SIDE_PROBE = r"""
#(define (side-probe stem)
   (let ((heads (ly:grob-object stem 'note-heads #f)))       ; a rest has a stem without any
     (if heads
         (let* ((head (car (ly:grob-array->list heads)))
                (system (ly:grob-system stem))
                (s (ly:grob-extent stem system X))
                (h (ly:grob-extent head system X)))
           (format #t "SIDE\t~a\t~a\t~a\n" (ly:grob-property head 'style)
                   (ly:grob-property stem 'direction)
                   (exact->inexact (/ (- (/ (+ (car s) (cdr s)) 2) (car h)) (- (cdr h) (car h)))))))))
\layout { \context { \Score \override Stem.after-line-breaking = #side-probe } }
"""

# One line for each stem: its box, then each head and the flag. A grob is
# (x0 y0 x1 y1 (code em origin-x origin-y) ...), a group for each SMuFL glyph it prints:
# the origin is the grob plus the translations of the stencil around the glyph.
PROBE = r"""
#(define (anchor-probe-em expr)
   (cond
    ((not (pair? expr)) #f)
    ((eq? (car expr) 'glyph-string)
     (and (not (string-prefix? "Emmentaler" (list-ref expr 2))) (list-ref expr 3)))
    ((list? expr) (any anchor-probe-em (cdr expr)))
    (else #f)))
#(define (anchor-probe-glyphs expr x y mm)
   (cond
    ((not (pair? expr)) '())
    ((eq? (car expr) 'translate-stencil)
     (anchor-probe-glyphs (caddr expr) (+ x (car (cadr expr))) (+ y (cdr (cadr expr))) mm))
    ((eq? (car expr) 'utf-8-string)
     (let ((em (anchor-probe-em (cadddr expr))))
       (if em (list (list (char->integer (string-ref (caddr expr) 0)) (* em mm) x y)) '())))
    ((list? expr) (append-map (lambda (e) (anchor-probe-glyphs e x y mm)) (cdr expr)))
    (else '())))
#(define (anchor-probe-grob system grob)
   ;; what is printed: the stencil at the grob. The X-extent of a Flag is not it, LilyPond
   ;; shifts it by half a stem.
   (let* ((s (ly:grob-property grob 'stencil))
          (x (ly:stencil-extent s X)) (y (ly:stencil-extent s Y))
          (gx (ly:grob-relative-coordinate grob system X))
          (gy (ly:grob-relative-coordinate grob system Y)))
     (append
      (map exact->inexact (list (+ gx (car x)) (+ gy (car y)) (+ gx (cdr x)) (+ gy (cdr y))))
      (map (lambda (g) (map exact->inexact g))
           (anchor-probe-glyphs (ly:stencil-expr s) gx gy
                                (ly:output-def-lookup (ly:grob-layout grob) 'mm))))))
#(define (anchor-probe layout pages)
   (for-each
    (lambda (page)
      (for-each
       (lambda (line)
         (let ((system (ly:prob-property line 'system-grob #f)))
           (if (ly:grob? system)
               (for-each
                (lambda (grob)
                  (if (and (eq? (grob::name grob) 'Stem)
                           (ly:stencil? (ly:grob-property grob 'stencil #f)))
                      (let ((heads (ly:grob-object grob 'note-heads #f))
                            (flag (ly:grob-object grob 'flag #f)))
                        (format #t "STEM\t~a\t~a\t~a\t~a\n"
                                (ly:grob-property grob 'direction)
                                (anchor-probe-grob system grob)
                                (if heads
                                    (map (lambda (h) (anchor-probe-grob system h))
                                         (filter (lambda (h) (ly:stencil? (ly:grob-property h 'stencil #f)))
                                                 (ly:grob-array->list heads)))
                                    '())
                                (if (and (ly:grob? flag)
                                         (ly:stencil? (ly:grob-property flag 'stencil #f)))
                                    (anchor-probe-grob system flag)
                                    '())))))
                (ly:grob-array->list (ly:grob-object system 'all-elements))))))
       (ly:prob-property page 'lines)))
    pages))
\paper { page-post-process = #anchor-probe }
"""

SLASHES = (0xE564, 0xE565)  # graceNoteSlashStemUp, graceNoteSlashStemDown


@dataclass(frozen=True)
class Glyph:
    code: int
    em: float
    x: float                # origin
    y: float


@dataclass(frozen=True)
class Grob:
    x0: float
    y0: float
    x1: float
    y1: float
    glyphs: tuple

    @property
    def glyph(self):
        """The notehead or flag it prints, or None."""
        return next((g for g in self.glyphs if g.code not in SLASHES), None)


@dataclass(frozen=True)
class Stem:
    direction: int
    box: Grob
    heads: tuple
    flag: Grob | None


def _parse(text):
    tokens = text.replace("(", " ( ").replace(")", " ) ").split()

    def read(i):
        if tokens[i] != "(":
            return float(tokens[i]), i + 1
        out, i = [], i + 1
        while tokens[i] != ")":
            value, i = read(i)
            out.append(value)
        return out, i + 1

    return read(0)[0]


def _grob(v):
    return Grob(*v[:4], tuple(Glyph(int(g[0]), *g[1:]) for g in v[4:]))


def stems(stdout) -> list:
    out = []
    for line in stdout.splitlines():
        if line.startswith("STEM\t"):
            _, direction, box, heads, flag = line.split("\t")
            flag = _parse(flag)
            out.append(Stem(int(direction), _grob(_parse(box)), tuple(map(_grob, _parse(heads))),
                            _grob(flag) if flag else None))
    return out


def anchors(profile_file) -> dict:
    """codepoint -> (bbox, {anchor: (x, y)}) of a profile."""
    fields = {str(x[0]): x[1:] for x in profile.load(profile_file)[1:]}
    out = {}
    for _name, code, *parts in fields["glyphs"]:
        parts = {str(p[0]): p[1:] for p in parts}
        out[code] = (tuple(parts.get("bbox", ())),
                     {str(a[0]): tuple(a[1:]) for a in parts.get("anchors", [])})
    return out


def measure(stem: Stem, table) -> list:
    """``[(what, error)]``: distances in staff spaces from what the anchors of the font ask."""
    out = []
    up = stem.direction > 0
    side = stem.box.x1 if up else stem.box.x0

    def point(glyph, name):
        ax, ay = table[glyph.code][1][name]
        return glyph.x + ax * glyph.em / 4, glyph.y + ay * glyph.em / 4

    if stem.heads:
        # the stem starts at the head farthest from its end
        first = (min if up else max)(stem.heads, key=lambda h: h.y0).glyph
        name = "stemUpSE" if up else "stemDownNW"
        if first and name in table[first.code][1]:
            x, y = point(first, name)
            out += [("head x", abs(side - x)), ("head y", abs((stem.box.y0 if up else stem.box.y1) - y))]
    flag = stem.flag.glyph if stem.flag else None
    if flag:
        name = "stemUpNW" if up else "stemDownSW"
        x, y = point(flag, name) if name in table[flag.code][1] else (flag.x, flag.y)
        out += [("flag x", abs(stem.box.x0 - x)), ("flag y", abs((stem.box.y1 if up else stem.box.y0) - y))]
        ends = [f"graceNoteSlash{n}" for n in (("SW", "NE") if up else ("NW", "SE"))]
        for slash in (g for g in stem.flag.glyphs if g.code in SLASHES):
            if all(n in table[flag.code][1] for n in ends):
                (x0, y0), (x1, y1) = (point(flag, n) for n in ends)
                box = table[slash.code][0]
                out += [("slash x", abs(slash.x + (box[0] + box[2]) / 2 * slash.em / 4 - (x0 + x1) / 2)),
                        ("slash y", abs(slash.y + (box[1] + box[3]) / 2 * slash.em / 4 - (y0 + y1) / 2))]
    return out


def closer(stem: Stem, plain: Stem) -> float:
    """How much closer to the heads the flag comes than in ``plain``, the same stem
    printed with Emmentaler; 0 without a flag."""
    if not stem.flag or not plain.flag:
        return 0.0

    def gap(s):
        head = (min if s.direction > 0 else max)(s.heads, key=lambda h: h.y0)
        # the origin of a notehead is at mid height, whatever the font
        middle = head.glyphs[0].y if head.glyphs else (head.y0 + head.y1) / 2
        return (s.flag.y0 - middle) if s.direction > 0 else (middle - s.flag.y1)

    return max(0.0, gap(plain) - gap(stem))


def sides(stdout) -> list:
    """``[(head style, direction, side)]`` of every stem."""
    out = []
    for line in stdout.splitlines():
        if line.startswith("SIDE\t"):
            _, style, direction, at = line.split("\t")
            at = float(at)
            out.append((style, int(direction), "left" if at < 0.25 else "right" if at > 0.75 else "middle"))
    return out


def declared_sides() -> set:
    """``{(font id, head style)}`` whose stem the support matrix says is not where
    LilyPond puts it."""
    return {(font, style) for row in specialist_check.load()["rows"] for entry in row.get("movedStems", ())
            for font in entry["fonts"] for style in entry["styles"]}


def side_problems(got, plain, expected) -> list:
    """What differs between the stems with a font and with Emmentaler, besides the head
    styles ``expected`` to differ."""
    if len(got) != len(plain):
        return [f"{len(got)} stems, {len(plain)} with Emmentaler"]
    moved = {}
    for (style, direction, side), (_, _, alone) in zip(got, plain):
        if side != alone:
            moved[style] = f"stem {'up' if direction > 0 else 'down'} at the {side}, {alone} in Emmentaler"
    return ([f"{style}: {what}, not declared" for style, what in sorted(moved.items()) if style not in expected]
            + [f"{style}: declared as moved, and it is not" for style in sorted(set(expected) - set(moved))])


def compile_(version, source, out, font=None, profile_file=None, args=(), probe=PROBE):
    """Compile with the probe: with the adapter and ``font``, or with LilyPond alone."""
    text = (adapter_check.settings(font, profile_file, probe=False) + probe if font
            else '\\version "2.26.0"\n' + probe)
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
            table = anchors(path)
            for version in versions:
                out = Path(keep or tmp).resolve() / version / font_id
                result = compile_(version, CORPUS, out, font, path,
                                  ("--png", "-dresolution=300") if keep else ())
                if result.returncode:
                    print(result.stderr[-2000:])
                    return 1
                alone = compile_(version, CORPUS, out / "emmentaler")
                if alone.returncode:
                    print(alone.stderr[-2000:])
                    return 1
                got, plain = stems(result.stdout), stems(alone.stdout)
                if len(got) != len(plain):
                    print(f"  {len(got)} stems, {len(plain)} with Emmentaler")
                    return 1
                found = [(n, what, error, s) for n, s in enumerate(got) for what, error in measure(s, table)]
                found += [(n, "flag closer to the heads than in Emmentaler", closer(s, p), s)
                          for n, (s, p) in enumerate(zip(got, plain)) if s.flag]
                bad = [x for x in found if x[2] > TOLERANCE]
                print(f"{version} {font_id}: {len(got)} stems, {len(found)} "
                      f"measures, largest {max((x[2] for x in found), default=0):.6f}, {len(bad)} problems")
                for n, what, error, stem in bad:
                    print(f"  stem {n} ({'up' if stem.direction > 0 else 'down'}): {what} off by {error:.4f}")
                for line in result.stderr.splitlines():
                    if "warning" in line or "error" in line:
                        print("  " + line)
                total += len(bad)
                runs = [compile_(version, STYLES, out / "styles", font, path, probe=SIDE_PROBE),
                        compile_(version, STYLES, out / "styles" / "emmentaler", probe=SIDE_PROBE)]
                for run in runs:
                    if run.returncode:
                        print(run.stderr[-2000:])
                        return 1
                expected = {style for f, style in declared_sides() if f == font_id}
                got, plain = (sides(run.stdout) for run in runs)
                moved = side_problems(got, plain, expected)
                print(f"{version} {font_id}: {len(got)} stems of head styles, "
                      f"{len(expected)} styles declared as moved, {len(moved)} problems")
                for text in moved:
                    print(f"  {text}")
                total += len(moved) + (not got)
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
