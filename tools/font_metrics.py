#!/usr/bin/env python3
"""Evidence for the metrics and the scaling of ``smufl_core`` (task 04.02).

  font_metrics.py report [--check]    metadata against the outlines of the pinned fonts,
                                      docs/implementation/contract/04.02-metriche.json
  font_metrics.py lilypond FONT ...   what LilyPond 2.26.0 and 2.27.6 measure for glyphs of a
                                      font, against ``fontmetrics`` and ``units``

Exit codes: 0 ok, 1 difference, 2 usage error, 3 pinned inputs not available in ``.cache``.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import baseline  # noqa: E402
from smufl_coverage import CACHE, FONT_FILES, PINS, Unavailable, write_or_check  # noqa: E402
from smufl_core import build as b, codepoints as cp, fontfile, fontmetrics as fm, units  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

REPORT = ROOT / "docs" / "implementation" / "contract" / "04.02-metriche.json"
VERSIONS = ("2.26.0", "2.27.6")
STAFF_SIZES = (11.0, 20.0, 26.0)        # global; a \layout block of 14 is always measured too
FONT_SIZES = (-3.0, 0.0, 6.0)

# Pango lays text out at 1200 dots per inch (pango-font.hh: PANGO_RESOLUTION) and counts in
# 1/1024 of a dot; LilyPond rounds the size of the font to 1/1024. Tolerances follow:
PANGO_DPI, PANGO_SCALE = 1200, 1024
INK_UNITS = 2                           # Pango units, for an edge of the ink (each end rounded)
ADVANCE_DOTS = 0.5                      # dots: the advance is rounded to a whole one


# --------------------------------------------------------------------------- metadata

def report() -> bytes:
    pins = json.loads(PINS.read_text(encoding="utf-8"))["files"]
    catalog = b.load_catalog()
    fonts = {}
    for font_id, name in FONT_FILES.items():
        path = CACHE / "otf" / f"{name}.otf"
        if not path.is_file():
            raise Unavailable(str(path))
        metrics = fm.read(path)
        if metrics.file.sha256 != pins[f"otf/{name}.otf"]["sha256"]:
            raise DataError([f"{path.name}: not the pinned font"])
        ir = b.font_ir(b.FONT_MANIFEST, font_id, catalog)
        fontfile.check_metadata(metrics.file, ir.metadata.font_name, ir.metadata.font_version, font_id)
        rows = fm.compare(metrics, ir.metadata, catalog.registry)
        off = {d.pointer.rsplit("/", 1)[1] for d in fm.disagreements(rows, font_id)}
        fonts[font_id] = {
            "file": path.name, "sha256": metrics.file.sha256,
            "metadataSha256": ir.sources["metadata"].sha256, "unitsPerEm": metrics.units_per_em,
            "boxesCompared": sum(r.box is not None for r in rows),
            "advancesCompared": sum(r.advance is not None for r in rows),
            "withoutInk": sum(r.font.ink is None for r in rows),
            "largestDifferenceWithinTolerance":
                round(max(r.worst for r in rows if r.name not in off), 4),
            "disagreements": [
                {"glyph": r.name, "codepoint": cp.format_(r.codepoint),
                 "fontBox": r.font.ink and [round(v, 4) + 0.0 for v in r.font.ink.edges],
                 "boxDifference": r.box and [round(v, 4) + 0.0 for v in r.box],
                 "advanceDifference": None if r.advance is None else round(r.advance, 4) + 0.0}
                for r in rows if r.name in off]}
    document = {"kind": "font-metrics-report", "formatVersion": [1, 0],
                "generator": "tools/font_metrics.py report", "unit": "staff space",
                "tolerance": fm.TOLERANCE, "fonts": fonts}
    return (json.dumps(document, indent=1) + "\n").encode("ascii")


# --------------------------------------------------------------------------- LilyPond

# set-global-staff-size calls ly:reset-all-fonts, which forgets the fonts added before it.
PROBE = r"""\version "2.26.0"
#(set-global-staff-size %(staff)s)
#(ly:font-config-add-font %(path)s)
#(define-markup-command (probe layout props) ()
  (for-each (lambda (size)
    (for-each (lambda (codepoint)
      (let* ((chain (cons (list (cons 'font-name %(name)s) (cons 'font-size size)) props))
             (stencil (interpret-markup layout chain (make-char-markup codepoint)))
             (found #f))
       (let walk ((x (ly:stencil-expr stencil)))
         (cond ((and (pair? x) (eq? (car x) 'glyph-string)) (set! found x))
               ((pair? x) (walk (car x)) (walk (cdr x)))))
       (ly:message "PROBE ~s" (list size codepoint
         (ly:output-def-lookup layout 'staff-space)
         (car (ly:stencil-extent stencil X)) (car (ly:stencil-extent stencil Y))
         (cdr (ly:stencil-extent stencil X)) (cdr (ly:stencil-extent stencil Y))
         (and found (list-ref found 3)) (and found (list-ref found 6))))))
     '(%(codepoints)s)))
   '(%(sizes)s))
  empty-stencil)
\markup \probe
\score { { c'1^\markup \probe } \layout { #(layout-set-staff-size 14) } }
"""


@dataclass(frozen=True)
class Reading:
    version: str
    file: Path                  # the font file Pango chose, not necessarily the one given
    staff_size: float           # points, of the staff the glyph belongs to
    font_size: float            # relative to the size of the music
    codepoint: int
    expected: tuple             # advance, bottom and top of the ink, in staff spaces
    measured: tuple
    allowed: tuple

    @property
    def ok(self):
        return all(abs(a - b) <= t for a, b, t in zip(self.measured, self.expected, self.allowed))


def _pango_heights(metrics, gid):
    """What Pango calls ink: not the curves but, in whole font units, the box of their control
    points (CFF) or the one the font declares (TrueType)."""
    if metrics.file.outlines == "truetype":
        _, _, bottom, _, top = metrics._outlines._data(gid).unpack(">5h", 0)
        return bottom, top
    ys = [v for contour in metrics.contours(gid) for seg in contour for v in seg[2::2]]
    return math.floor(min(ys)), math.ceil(max(ys))


def _expected(metrics, codepoint, font_size, space_mm):
    """Extents of a text stencil and their tolerances, in local staff spaces."""
    real = metrics.codepoint(codepoint)
    glyph = metrics.staff_spaces(real).scaled(units.magstep(font_size))
    bottom, top = (units.staff_spaces(v, metrics.units_per_em) * units.magstep(font_size)
                   for v in _pango_heights(metrics, real.gid))
    dot = 72 / PANGO_DPI / space_mm             # LilyPond reads points of 1/72 inch as millimetres
    em_mm = units.STAFF_SPACES_PER_EM * units.magstep(font_size) * space_mm
    rounding = 0.5 / PANGO_SCALE / em_mm        # relative
    ink = INK_UNITS * dot / PANGO_SCALE
    return (glyph.advance, bottom, top), (ADVANCE_DOTS * dot + glyph.advance * rounding + ink,
                                          abs(bottom) * rounding + ink, abs(top) * rounding + ink)


def _scheme_string(text):       # a family needs a final comma, or Pango reads "Probe 12" as a size
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def lilypond(path, versions=VERSIONS, staff_sizes=STAFF_SIZES, font_sizes=FONT_SIZES, count=24) -> list:
    """Readings for up to ``count`` inked glyphs of a font, spread over its ``cmap``."""
    from corpus_requests import parse
    given = fm.read(path)
    inked = [c for c in sorted(given.file.cmap)     # nothing that Pango reorders, hides or replaces
             if (0x41 <= c <= 0x5A or 0xE000 <= c <= 0xF8FF) and given.codepoint(c).ink]
    chosen = inked[::max(1, len(inked) // count)][:count]
    steps = {units.lilypond_font_size(s): s for s in font_sizes}
    out, known = [], {given.file.sha256: given}
    for version in versions:
        binary = baseline.binary(version)
        if not binary.exists():
            raise Unavailable(str(binary))
        for staff in staff_sizes:
            with tempfile.TemporaryDirectory() as tmp:
                copy = Path(tmp) / f"probe{Path(path).suffix}"
                shutil.copyfile(path, copy)
                source = Path(tmp) / "probe.ly"
                source.write_text(PROBE % {
                    "path": _scheme_string(str(copy)), "staff": staff,
                    "name": _scheme_string(given.file.names.family + ","), "codepoints": " ".join(map(str, chosen)),
                    "sizes": " ".join(map(repr, steps))}, encoding="utf-8")
                result = baseline.run([str(binary), "-o", str(Path(tmp) / "probe"), str(source)], cwd=tmp)
                lines = [x[6:] for x in result.stderr.splitlines() if x.startswith("PROBE ")]
                if result.returncode or not lines:
                    raise DataError([f"LilyPond {version} failed on {Path(path).name}: {result.stderr[-2000:]}"])
                for line in lines:
                    size, code, space, _left, bottom, advance, top, em, used = parse(line)
                    if used is None:
                        raise DataError([f"{Path(path).name}: nothing printed for U+{int(code):04X}"])
                    metrics = given if Path(used) == copy else fm.read(used)
                    metrics = known.setdefault(metrics.file.sha256, metrics)
                    relative = steps[min(steps, key=lambda s: abs(s - size))]
                    mm = units.staff_space_mm(staff) * float(space)
                    want, allowed = _expected(metrics, int(code), relative, mm)
                    if abs(em - units.STAFF_SPACES_PER_EM * units.magstep(relative) * mm) > 1 / PANGO_SCALE:
                        raise DataError([f"LilyPond {version}: em of {em} mm on a staff space of {mm} mm"])
                    out.append(Reading(version, Path(path) if metrics is given else Path(used),
                                       staff * float(space), relative, int(code), want,
                                       tuple(float(v) / float(space) for v in (advance, bottom, top)), allowed))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("report").add_argument("--check", action="store_true")
    sub.add_parser("lilypond").add_argument("font", nargs="+")
    args = parser.parse_args(argv)
    try:
        if args.command == "report":
            return 0 if write_or_check(REPORT, report(), args.check) else 1
        status = 0
        for path in args.font:
            readings = lilypond(path)
            off = [r for r in readings if not r.ok]
            status |= bool(off)
            for version in VERSIONS:
                mine = [r for r in readings if r.version == version]
                worst = [max(abs(r.measured[i] - r.expected[i]) for r in mine) for i in range(3)]
                print(f"{Path(path).name}, LilyPond {version}: {len(mine)} readings, "
                      f"{sum(not r.ok for r in mine)} out of tolerance; largest difference in staff "
                      f"spaces: advance {worst[0]:.4f}, ink {max(worst[1:]):.5f}; font files used: "
                      + ", ".join(sorted({str(r.file) for r in mine})))
            for r in off[:20]:
                print(r, file=sys.stderr)
        return status
    except Unavailable as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3
    except DataError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
