"""SMuFL outline file, format 1: generation and validation (SVG.02, ADR-0016).

The svg backend of LilyPond writes a glyph of an installed font as text. So that the SVG needs
no font, the adapter draws the glyph from its outline instead, and reads the outlines from this
file, written next to the profile of the same font. It holds, for every glyph of the profile
that has a ``bbox``, under the same name and in the same order, one string::

    "M x y L x y C x1 y1 x2 y2 x y Z"   (no space after a letter, or before the next one)

in font units, y upwards, absolute coordinates, at most three decimals. Every subpath starts
with ``M`` and ends with ``Z``; quadratic curves (TrueType) are raised to cubic ones.

The schema is ``adapter/ly/smufl/outlines-schema-1.scm``, in the language of the profile's
(:mod:`.profile`). It bounds the characters and the length of a string; its syntax is checked
here by :func:`check`, and by ``adapter/ly/smufl/outlines.scm`` for every string of the file, when
the file is read, before anything is drawn.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import profile, sexpr
from .sexpr import Symbol

SCHEMA = profile.ROOT / "adapter" / "ly" / "smufl" / "outlines-schema-1.scm"
HEADER = "; SMuFL outlines, format 1 (adapter/ly/smufl/outlines-schema-1.scm). Plain data, never evaluated."
DECIMALS = 3

# as smufl-profile:number with nine digits before the point and three after: canonical, no "-0"
_NUMBER = r"(?!-0(?![.0-9]))-?(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{0,2}[1-9])?"
_POINT = f"{_NUMBER} {_NUMBER}"
_SUBPATH = f"M{_POINT}(?:L{_POINT}|C{_POINT} {_POINT} {_POINT})*Z"
_PATH = re.compile(f"(?:{_SUBPATH})+")


def load_schema() -> profile.Schema:
    return profile.load_schema(SCHEMA)


def name_for(profile_file) -> Path:
    """Where the adapter looks for the outlines of ``profile_file``: in the same folder, with
    ``.outlines.scm`` for ``.smufl.scm``, else for the last ``.scm``."""
    path = Path(profile_file)
    name = path.name
    for suffix in (".smufl.scm", ".scm"):
        if name.endswith(suffix):
            name = name[:-len(suffix)]
            break
    return path.with_name(name + ".outlines.scm")


def _number(value) -> str:
    return sexpr.format_number(value if isinstance(value, int) else round(value, DECIMALS))


def path_text(contours) -> str:
    """The string of one glyph, from the contours of :mod:`.outline`."""
    out = []
    for contour in contours:
        x = y = 0
        for segment in contour:
            kind, values = segment[0], segment[1:]
            if kind == "Q":                     # the same curve, as a cubic one
                x1, y1, x2, y2 = values
                kind, values = "C", (x + 2 * (x1 - x) / 3, y + 2 * (y1 - y) / 3,
                                     x2 + 2 * (x1 - x2) / 3, y2 + 2 * (y1 - y2) / 3, x2, y2)
            out.append(kind + " ".join(map(_number, values)))
            x, y = values[-2:]
        out.append("Z")
    return "".join(out)


def is_path(text) -> bool:
    """Whether ``text`` is the outline of a glyph: closed subpaths of M, L and C."""
    return _PATH.fullmatch(text) is not None


def outlines_datum(entry, catalog):
    """The outlines of a :class:`.fontcache.Entry` that has metadata, as a datum. Which glyphs,
    under which names and in which order, is what the profile of the same entry says."""
    written = {str(f[0]): f[1:] for f in profile.profile_datum(entry, catalog)[1:]}
    font = {str(f[0]): f[1] for f in written["font"]}
    metrics = entry.metrics
    glyphs = [[Symbol(name), path_text(metrics.contours(metrics.file.cmap[codepoint]))]
              for name, codepoint, *parts in written["glyphs"] if any(p[0] == "bbox" for p in parts)]
    return [
        Symbol("smufl-outlines"),
        [Symbol("format"), 1, 0],
        [Symbol("generator"), profile.GENERATOR],
        [Symbol("font"), *([Symbol(k), font[k]] for k in ("sha256", "size", "units-per-em"))],
        [Symbol("glyphs"), *glyphs],
    ]


def check(data: bytes, schema: profile.Schema | None = None):
    """``None`` for a valid outline file, else ``(code, where)``: that of the schema, as
    :func:`.profile.check`, or ``bad-path`` for a string that is not closed subpaths."""
    schema = schema or load_schema()
    try:
        datum = sexpr.read(data, schema.limits)
        profile.validate(datum, schema)
    except sexpr.ReadError as exc:
        return exc.code, exc.offset
    except profile.Invalid as exc:
        return exc.code, exc.where
    glyphs = next(f for f in datum[1:] if f[0] == "glyphs")[1:]
    for name, text, *_ in glyphs:
        if not _PATH.fullmatch(text):
            return "bad-path", f"glyphs/{name}"
    return None


def generate(entry, catalog, schema: profile.Schema | None = None) -> bytes:
    """The outline file of ``entry``, checked before it is returned: a glyph that cannot be
    read or a file that its readers would refuse is a :class:`.diagnostics.DataError`."""
    data = profile.dumps(outlines_datum(entry, catalog), HEADER)
    problem = check(data, schema)
    if problem is not None:
        code, where = problem
        raise sexpr.error(f"outlines-{code}", entry.file.source,
                          f"the font cannot be written as a valid outline file: {code} at {where}")
    return data
