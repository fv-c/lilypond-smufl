"""Units and coordinates of glyph metrics (task 04.02, ADR-0008).

One coordinate system everywhere: x grows to the right, y grows **upwards**, the origin is
the origin of the glyph, on the baseline. OpenType, SMuFL metadata and LilyPond stencils all
use it, so conversions are only changes of scale and no sign ever changes. (Pango rectangles
and PDF or SVG pages have y downwards; LilyPond turns them over itself.)

Four units:

``font unit``    what the font file is written in: ``unitsPerEm`` of them make one em;
``staff space``  SMuFL 1.4, *Metrics for scoring applications*: 1 staff space = 0.25 em,
                 whatever the em is; the unit of the metadata and of the core;
``point``        LilyPond's, 72.27 to the inch. A staff size is the height of four spaces;
``millimetre``   physical size on paper, only after a staff size has been chosen.

LilyPond scaling, read in the sources of 2.26.0 and 2.27.6 and measured with both
(``tools/font_metrics.py``). A text font at ``font-size`` *s* has an em of ::

    text-font-size * pt * 2^(s/6) / output-scale  staff spaces

(``font-select.cc:select_font``, ``pango-font.cc:Pango_font``), and ``text-font-size`` is 11
for a staff of 20 and proportional to it (``paper.scm:layout-set-absolute-staff-size-in-module``).
The staff size cancels out: the em is ``2.2 * 2^(s/6)`` staff spaces, so a SMuFL font has its
right size, four staff spaces, at ``font-size`` :data:`SMUFL_FONT_SIZE`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

STAFF_SPACES_PER_EM = 4
POINTS_PER_INCH = 72.27             # dimensions.hh: INCH_TO_PT
MM_PER_INCH = 25.4
TEXT_EM = 2.2                       # staff spaces, of a text font at font-size 0: 11 pt on a 20 pt staff
SMUFL_FONT_SIZE = 6 * math.log2(STAFF_SPACES_PER_EM / TEXT_EM)


@dataclass(frozen=True)
class Box:
    """An axis-parallel box, y upwards."""
    x_min: float
    y_min: float
    x_max: float
    y_max: float

    @property
    def width(self):
        return self.x_max - self.x_min

    @property
    def height(self):
        return self.y_max - self.y_min

    def scaled(self, numerator, denominator=1) -> "Box":
        return Box(*(v * numerator / denominator for v in self.edges))

    @property
    def edges(self):
        return (self.x_min, self.y_min, self.x_max, self.y_max)


def staff_spaces(font_units, units_per_em):
    return font_units * STAFF_SPACES_PER_EM / units_per_em


def font_units(spaces, units_per_em):
    return spaces * units_per_em / STAFF_SPACES_PER_EM


def magstep(font_size):
    """Scale of a relative ``font-size``, ``magstep`` of ``lily-library.scm``: 6 steps double it."""
    return 2 ** (font_size / 6)


def lilypond_font_size(font_size=0.0):
    """The ``font-size`` a text stencil needs to print a SMuFL glyph at relative size ``font_size``."""
    return SMUFL_FONT_SIZE + font_size


def lilypond_em(font_size):
    """Em in staff spaces of a text font that LilyPond prints at ``font_size``."""
    return TEXT_EM * magstep(font_size)


def staff_space_mm(staff_size=20.0):
    """One staff space in millimetres, for a staff size in LilyPond points."""
    return staff_size / 4 * MM_PER_INCH / POINTS_PER_INCH
