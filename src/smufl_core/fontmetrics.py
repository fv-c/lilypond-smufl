"""Physical metrics of a font file, and whether the metadata agree with them (task 04.02).

Everything is found by codepoint or glyph index; glyph names are never needed. For each glyph
two different things are read, and never stand in for each other:

``advance``  how far the pen moves after the glyph: ``hmtx``, in font units. LilyPond takes
             the horizontal extent of text from it;
``ink``      the box the outline really covers, computed from the curves; ``None`` when the
             glyph draws nothing. It can start left of the origin, end after the advance and
             lie entirely below the baseline.

These are *physical* metrics: facts of the outline. The *optical* ones are judgements of the
designer, exist only in the metadata and are only reported (:func:`optical`): the size a font
is meant for, the range it bears, the point that looks like the centre of a glyph. They never
change a measurement and the core never scales by them.

An OpenType font states its scale once, ``head.unitsPerEm``. Fonts in which the CFF outlines
disagree with it are refused (``unsupported-font``). In TrueType fonts rasterizers move each
glyph so that its declared left bearing is the real one, and so does :class:`Metrics`.

The work is bounded per glyph by :mod:`.outline` and per font by :data:`MAX_FONT_WORK`
(task 04.03): once the glyphs read from one :class:`Metrics` have cost that many charstring
steps or TrueType points, no other glyph is read (``font-work-limit``). A glyph that cannot be
read gives the same error each time it is asked for, and is decoded only once.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import fontfile, otf, outline, safejson, units
from .diagnostics import DataError, Diagnostic, WARNING, pointer

MIN_UNITS, MAX_UNITS = 16, 16384        # OpenType, 'head' table
TOLERANCE = 0.01                        # staff spaces, between the metadata and the font file
MAX_FONT_WORK = 16_000_000              # steps or points per font; the largest real one needs 4.4 M


@dataclass(frozen=True)
class Glyph:
    gid: int
    advance: float
    ink: units.Box | None

    @property
    def right_bearing(self):
        """Space between the ink and the advance; negative when the ink goes beyond it."""
        return None if self.ink is None else self.advance - self.ink.x_max

    def scaled(self, numerator, denominator=1) -> "Glyph":
        return Glyph(self.gid, self.advance * numerator / denominator,
                     self.ink and self.ink.scaled(numerator, denominator))


class Metrics:
    """Metrics of one identified font file, read glyph by glyph."""

    def __init__(self, file: fontfile.FontFile, units_per_em: int, outlines, advances,
                 work_limit: int = MAX_FONT_WORK):
        self.file = file
        self.units_per_em = units_per_em
        self.work_limit = work_limit
        self._outlines, self._advances = outlines, advances
        self._glyphs = {}
        self._failed = {}                   # glyph id -> DataError

    @property
    def work(self) -> int:
        """Charstring steps, or TrueType points and components, spent on this font so far."""
        return self._outlines.work

    def glyph(self, gid: int) -> Glyph:
        """Metrics in font units; :class:`DataError` if the glyph is malformed."""
        if gid in self._failed:
            raise self._failed[gid]
        if gid not in self._glyphs:
            try:
                box = outline.bounds(self.contours(gid))
            except DataError as exc:
                if exc.diagnostics[0].code != "font-work-limit":    # not the glyph's fault
                    self._failed[gid] = exc
                raise
            self._glyphs[gid] = Glyph(gid, _advance(self._advances, gid)[0],
                                      None if box is None else units.Box(*box))
        return self._glyphs[gid]

    def contours(self, gid: int) -> list:
        """The outline where a rasterizer puts it, in font units (segments of :mod:`.outline`)."""
        if not 0 <= gid < self.file.glyph_count:
            raise IndexError(f"glyph {gid} of {self.file.glyph_count}")
        if self.work >= self.work_limit:
            raise otf._fail(self.file.source, "font-work-limit",
                            f"more than {self.work_limit} steps spent reading glyphs of this font")
        return fontfile._guard(f"{self.file.source}, glyph {gid}", self._contours, gid)

    def _contours(self, gid):
        contours = self._outlines.contours(gid)
        if not contours or not isinstance(self._outlines, outline.Glyf):
            return contours
        placed_by = self._outlines.metrics_glyph(gid)
        x_min = self._outlines.x_min(placed_by)
        shift = 0 if x_min is None else _advance(self._advances, placed_by)[1] - x_min
        return [[(s[0], *(v if i % 2 else v + shift for i, v in enumerate(s[1:]))) for s in c]
                for c in contours] if shift else contours

    def codepoint(self, value: int) -> Glyph | None:
        """Metrics of the glyph the ``cmap`` gives for a codepoint, ``None`` if it has none."""
        gid = self.file.cmap.get(value)
        return None if gid is None else self.glyph(gid)

    def staff_spaces(self, glyph: Glyph) -> Glyph:
        return glyph.scaled(units.STAFF_SPACES_PER_EM, self.units_per_em)

    def millimetres(self, glyph: Glyph, staff_size=20.0, font_size=0.0) -> Glyph:
        """Size on paper, on a staff of ``staff_size`` points, at a relative ``font-size``."""
        return self.staff_spaces(glyph).scaled(units.staff_space_mm(staff_size) * units.magstep(font_size))


def _advance(table, gid):
    hmtx, full = table
    if gid < full:
        return hmtx.unpack(">Hh", 4 * gid)
    return hmtx.u16(4 * (full - 1)), hmtx.unpack(">h", 4 * full + 2 * (gid - full))[0]


def _parse(data, file, work_limit=MAX_FONT_WORK):
    tables = otf._tables(otf._Reader(data))
    for tag in ("hhea", "hmtx"):
        if tag not in tables:
            raise otf._Bad(f"no {tag!r} table")
    head, count = tables["head"], file.glyph_count
    units_per_em = head.u16(18)
    if not MIN_UNITS <= units_per_em <= MAX_UNITS:
        raise otf._Bad(f"{units_per_em} units per em")
    full = tables["hhea"].u16(34)
    if not 1 <= full <= count or len(tables["hmtx"]) < 4 * full + 2 * (count - full):
        raise otf._Bad("'hmtx' table does not match the glyph count")
    if file.outlines == "cff":
        outlines = outline.Cff(tables["CFF "], units_per_em)
        if len(outlines) != count:
            raise otf._Bad(f"{len(outlines)} charstrings for {count} glyphs")
    else:
        form = head.u16(50)
        if form not in (0, 1):
            raise otf._Bad(f"'loca' format {form}")
        outlines = outline.Glyf(tables["glyf"], tables["loca"], form == 1, count)
    return Metrics(file, units_per_em, outlines, (tables["hmtx"], full), work_limit)


def parse(data: bytes, source: str, work_limit: int = MAX_FONT_WORK) -> Metrics:
    file = fontfile.parse(data, source)
    return fontfile._guard(source, _parse, data, file, work_limit)


def read(path, source: str | None = None) -> Metrics:
    """Identify a font file and open its metrics; both come from the same bytes."""
    source = source or Path(path).name
    return parse(safejson.read_bounded(path, otf.MAX_FONT_BYTES, source), source)


# --- against the metadata ---------------------------------------------------

@dataclass(frozen=True)
class Comparison:
    """One glyph, in staff spaces. Differences are metadata minus font file."""
    name: str
    codepoint: int
    font: Glyph
    box: tuple | None               # differences of x_min, y_min, x_max, y_max
    advance: float | None

    @property
    def worst(self):
        return max((abs(v) for v in (*(self.box or ()), self.advance or 0.0)), default=0.0)


def compare(metrics: Metrics, metadata, registry) -> tuple:
    """Every glyph that the metadata measure and the font maps, in codepoint order.

    A glyph without ink compares as a box of no size at the origin. Whether a glyph is mapped
    at all is the question of :mod:`.fontview`, not of this function.
    """
    rows = []
    for name in {**metadata.bboxes, **metadata.advance_widths}:
        glyph = registry.glyph(name) or metadata.glyphs.glyph(name)
        measured = None if glyph is None else metrics.codepoint(glyph.codepoint)
        if measured is None:
            continue
        real = metrics.staff_spaces(measured)
        declared, advance = metadata.bboxes.get(name), metadata.advance_widths.get(name)
        box = None
        if declared is not None:
            edges = real.ink.edges if real.ink else (0.0,) * 4
            box = tuple(a - b for a, b in zip((*declared.sw, *declared.ne), edges))
        rows.append(Comparison(name, glyph.codepoint, real, box,
                               None if advance is None else advance - real.advance))
    return tuple(sorted(rows, key=lambda r: (r.codepoint, r.name)))


def disagreements(rows, source: str, tolerance=TOLERANCE) -> list:
    """A warning for each box or advance that is further from the font than ``tolerance``."""
    out = []
    for row in rows:
        for section, what, values in (("glyphBBoxes", "box", row.box),
                                      ("glyphAdvanceWidths", "advance", (row.advance,))):
            off = max((abs(v) for v in values or () if v is not None), default=0.0)
            if off > tolerance + 1e-9:
                out.append(Diagnostic(WARNING, f"font-{what}-mismatch", source, pointer(section, row.name),
                                      f"{off:.3f} staff spaces from the font file"))
    return out


def optical(metadata) -> dict:
    """What the designer declares about size and appearance; absent values stay absent."""
    size = metadata.design_size
    bounds = metadata.size_range
    return {"designSizePt": None if size is None else size / 10,
            "sizeRangePt": None if bounds is None else [v / 10 for v in bounds],
            "opticalCenters": {name: list(points["opticalCenter"])
                               for name, points in sorted(metadata.anchors.items())
                               if "opticalCenter" in points}}
