"""SMuFL variants file, format 1: what a font adds to the standard glyphs (task 08.01).

The profile holds the standard glyphs only: they are what the mapping asks for, and every score
pays for reading them. The glyphs of one font (``optionalGlyphs``, and those named only by its
alternates, ligatures or sets) and the alternates it declares go in this file, written next to
the profile and read by the adapter only when a score asks for one of them by name::

    python3 -m smufl_core variants Bravura.otf --metadata bravura_metadata.json -o bravura.variants.scm

* ``glyphs``: every glyph of the font's own that its file can print (codepoint in the ``cmap``,
  with ink), measured as those of the profile, with its outline for the svg backend (in the
  form of :mod:`.outlinefile`);
* ``missing``: the names that the metadata declare and the file cannot print, so that the
  adapter can tell them from an unknown name;
* ``alternates``: for each glyph, the names of its alternates, as ``glyphsWithAlternates`` of
  the metadata list them;
* ``ligatures`` (format 1.1, task 08.03): each ligature of the metadata, with the names of its
  components in order.

Nothing here has a musical meaning: these glyphs are printed only when asked for by name.
The schema is ``adapter/ly/smufl/variants-schema-1.scm``.
"""

from __future__ import annotations

from pathlib import Path

from . import outlinefile, profile, registry as reg, sexpr
from .sexpr import Symbol

SCHEMA = profile.ROOT / "adapter" / "ly" / "smufl" / "variants-schema-1.scm"
HEADER = "; SMuFL variants, format 1 (adapter/ly/smufl/variants-schema-1.scm). Plain data, never evaluated."


def load_schema() -> profile.Schema:
    return profile.load_schema(SCHEMA)


def name_for(profile_file) -> Path:
    """Where the adapter looks for the variants of ``profile_file``: in the same folder, with
    ``.variants.scm`` for ``.smufl.scm``, else for the last ``.scm``."""
    outlines = outlinefile.name_for(profile_file)
    return outlines.with_name(outlines.name[:-len(".outlines.scm")] + ".variants.scm")


def variants_datum(entry, catalog):
    """The variants of a :class:`.fontcache.Entry` that has metadata, as a datum."""
    written = {str(f[0]): f[1:] for f in profile.profile_datum(entry, catalog)[1:]}
    font = {str(f[0]): f[1] for f in written["font"]}
    metadata = {str(f[0]): f[1] for f in written["metadata"]}
    metrics, m = entry.metrics, entry.font_ir.metadata
    upem = metrics.units_per_em
    own = {**m.glyphs.implicit, **m.glyphs.optional}
    glyphs, missing = [], []
    for name in sorted(own, key=lambda n: (own[n].codepoint, n)):
        if not reg.NAME.fullmatch(name):
            continue
        codepoint = own[name].codepoint
        measured = metrics.codepoint(codepoint)
        path = "" if measured is None or measured.ink is None else \
            outlinefile.path_text(metrics.contours(metrics.file.cmap[codepoint]))
        if not path:
            missing.append([Symbol(name)])
            continue
        parts = [[Symbol("advance"), profile._ss(measured.advance, upem)],
                 [Symbol("bbox"), *(profile._ss(v, upem) for v in measured.ink.edges)]]
        anchors = m.anchors.get(name) or {}
        if anchors:
            parts.append([Symbol("anchors"), *([Symbol(k), x, y] for k, (x, y) in sorted(anchors.items()))])
        parts.append([Symbol("path"), path])
        glyphs.append([Symbol(name), codepoint, *parts])
    alternates = [[Symbol(base), *([Symbol(a.name)] for a in m.alternates[base])]
                  for base in sorted(m.alternates) if reg.NAME.fullmatch(base)]
    ligatures = [[Symbol(name), " ".join(m.ligatures[name].components)]
                 for name in sorted(m.ligatures)
                 if reg.NAME.fullmatch(name)
                 and all(reg.NAME.fullmatch(c) for c in m.ligatures[name].components)]
    return [
        Symbol("smufl-variants"),
        [Symbol("format"), 1, 1],
        [Symbol("generator"), profile.GENERATOR],
        [Symbol("font"), *([Symbol(k), font[k]] for k in ("sha256", "size", "units-per-em"))],
        [Symbol("metadata"), [Symbol("sha256"), metadata["sha256"]]],
        [Symbol("glyphs"), *glyphs],
        [Symbol("missing"), *missing],
        [Symbol("alternates"), *alternates],
        [Symbol("ligatures"), *ligatures],
    ]


def dumps(datum) -> bytes:
    """Canonical text: one top-level field per line, one entry per line."""
    lines = [HEADER, "(" + str(datum[0])]
    for item in datum[1:]:
        if item[0] in ("glyphs", "missing", "alternates", "ligatures") and len(item) > 1:
            lines.append(" (" + str(item[0]))
            lines.extend("  " + sexpr.write(entry) for entry in item[1:])
            lines[-1] += ")"
        else:
            lines.append(" " + sexpr.write(item))
    lines[-1] += ")"
    return ("\n".join(lines) + "\n").encode("ascii")


def check(data: bytes, schema: profile.Schema | None = None):
    """``None`` for a valid variants file, else ``(code, where)``: that of the schema, as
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
    for name, _codepoint, *parts in glyphs:
        path = next((p[1] for p in parts if p[0] == "path"), None)
        if path is not None and not outlinefile.is_path(path):
            return "bad-path", f"glyphs/{name}"
    return None


def generate(entry, catalog, schema: profile.Schema | None = None) -> bytes:
    """The variants file of ``entry``, checked before it is returned: a glyph that cannot be
    read or a file that its readers would refuse is a :class:`.diagnostics.DataError`."""
    data = dumps(variants_datum(entry, catalog))
    problem = check(data, schema)
    if problem is not None:
        code, where = problem
        raise sexpr.error(f"variants-{code}", entry.file.source,
                          f"the font cannot be written as a valid variants file: {code} at {where}")
    return data
