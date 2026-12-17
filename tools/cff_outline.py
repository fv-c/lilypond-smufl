"""Outlines and ink boxes of a CFF font by glyph name, in staff spaces.

Evidence tool for the mapping (task 03.02): ``smufl_mapping.py`` uses it to measure
Emmentaler and to draw the comparison sheets. The interpreter is ``smufl_core.outline``,
where task 04.02 moved it; this module only adds names and scale.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from smufl_core import otf, outline  # noqa: E402
from smufl_core.outline import bounds  # noqa: E402
from smufl_core.safejson import read_bounded  # noqa: E402


class OutlineError(Exception):
    """The font cannot be interpreted by this reader."""


class Outlines:
    """Glyphs of one font. Contours are lists of segments in staff spaces."""

    def __init__(self, path):
        data = read_bounded(Path(path), otf.MAX_FONT_BYTES)
        try:
            tables = otf._tables(otf._Reader(data))
            self.units = tables["head"].u16(18)
            self._cff = outline.Cff(tables["CFF "], self.units)
            self.names = otf._cff_names(tables["CFF "])
            self.cmap = otf._cmap(tables["cmap"], self.names)
        except (otf._Bad, otf._Unsupported, KeyError) as exc:
            raise OutlineError(f"{Path(path).name}: {exc}") from None
        self._gid = {n: i for i, n in enumerate(self.names)}
        self._cache = {}

    def contours(self, name):
        if name not in self._cache:
            try:
                contours = self._cff.contours(self._gid[name])
            except (otf._Bad, otf._Unsupported) as exc:
                raise OutlineError(f"glyph {name}: {exc}") from None
            k = 4 / self.units
            self._cache[name] = [[(s[0], *(v * k for v in s[1:])) for s in c] for c in contours]
        return self._cache[name]

    def ink(self, name):
        """Ink box ``(x0, y0, x1, y1)`` in staff spaces, or ``None`` without ink."""
        return bounds(self.contours(name))
