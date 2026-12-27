"""Catalogue of the glyphs of one SMuFL font (task 08.03).

One row for each glyph that the font declares: standard glyphs that its metadata measure or
its ``cmap`` maps, and its own glyphs (``optionalGlyphs``, and those named only by its
alternates, ligatures or sets). Each row says how the adapter reaches the glyph:

``profile``    a standard glyph of the profile: by name or codepoint, and by the mapping;
``variants``   a glyph of the font's own: by name or codepoint, with the variants file only;
``none``       the font cannot print it, with the reason of :mod:`.fontview`.

and which elements of LilyPond take it (the mapping), which says nothing about its metrics,
its place in a score or its meaning beyond that of the mapping. Made from versioned files
only, or from any metadata and font file; the same inputs give the same bytes.
"""

from __future__ import annotations

import json

from . import codepoints as cp, registry as reg
from .fontview import REASONS
from .mapping import Mapping

KIND = "smufl-font-catalogue"
FORMAT_VERSION = [1, 0]
ACCESS = ("profile", "variants", "none")


def mapped_elements(mapping: Mapping) -> dict:
    """SMuFL glyph name -> the names of the elements of LilyPond that declare it as target."""
    out = {}
    for record in mapping.elements:
        for item in record.get("cases") or [record]:
            parts = [item] if "glyph" in item else item.get("recipe", ())
            for part in parts:
                if "glyph" in part:
                    out.setdefault(part["glyph"], {})[record["name"]] = None
    return {glyph: list(names) for glyph, names in out.items()}


def _problem(view, name, codepoint):
    """As for a standard glyph, but a glyph of the font's own needs no bbox in the metadata:
    the variants file measures it in the font file."""
    problem = view.problem(reg.OptionalGlyph(name, codepoint, None, (), view.name))
    return None if problem == "glyph-without-metrics" else problem


def report(mapping: Mapping, registry, font_ir, view) -> dict:
    """The catalogue of the font of ``font_ir``, seen as ``view``; JSON-ready."""
    meta = font_ir.metadata
    own = {**meta.glyphs.implicit, **meta.glyphs.optional}
    elements = mapped_elements(mapping)
    alternate_of, sets = {}, {}
    for base in sorted(meta.alternates):
        for alternate in meta.alternates[base]:
            alternate_of.setdefault(alternate.name, []).append(base)
    for name in sorted(meta.sets):
        for member in meta.sets[name].glyphs:
            sets.setdefault(member.name, {})[name] = None
    declared = [(g.name, g.codepoint, "standard", g.range) for g in registry.sorted_glyphs()
                if g.name in view.boxes or (view.cmap is not None and g.codepoint in view.cmap)]
    declared += [(name, glyph.codepoint, meta.glyphs.kind(name), None) for name, glyph in own.items()]
    rows = []
    for name, codepoint, kind, range_ in sorted(declared, key=lambda d: (d[1], d[0])):
        problem = view.problem(registry.glyph(name)) if kind == "standard" else \
            _problem(view, name, codepoint)
        row = {"name": name, "codepoint": cp.format_(codepoint), "kind": kind,
               "access": "none" if problem else "profile" if kind == "standard" else "variants"}
        if problem:
            row["problem"] = problem
        if range_:
            row["range"] = range_
        if name in meta.alternates:
            row["alternates"] = [a.name for a in meta.alternates[name]]
        if name in alternate_of:
            row["alternateOf"] = alternate_of[name]
        if name in meta.ligatures:
            row["components"] = list(meta.ligatures[name].components)
        if name in sets:
            row["sets"] = list(sets[name])
        if name in elements:
            row["lilypond"] = elements[name]
        rows.append(row)

    def count(items):
        return {a: sum(r["access"] == a for r in items) for a in ACCESS}

    by_range = {}
    for range_ in sorted(registry.ranges.values(), key=lambda r: r.start):
        mine = [r for r in rows if r.get("range") == range_.name]
        by_range[range_.name] = {
            "title": range_.description, "smufl": len(range_.glyphs),
            "printable": sum(r["access"] != "none" for r in mine),
            "mapped": sum("lilypond" in r and r["access"] != "none" for r in mine)}
    printable = {r["name"] for r in rows if r["access"] != "none"}
    reasons = {}
    for row in rows:
        if "problem" in row:
            reasons[row["problem"]] = reasons.get(row["problem"], 0) + 1
    return {
        "kind": KIND, "formatVersion": FORMAT_VERSION, "smuflVersion": registry.smufl_version,
        "note": "Glyphs that the font declares and how the adapter reaches them. 'mapped' is a "
                "target of the mapping from LilyPond, not a verified metric, engraving or meaning.",
        "mapping": {"source": mapping.source, "sha256": mapping.sha256},
        "font": {"name": view.name, "version": view.version, "evidence": view.evidence,
                 **view.provenance},
        "counts": {
            "standard": count([r for r in rows if r["kind"] == "standard"]),
            "own": count([r for r in rows if r["kind"] != "standard"]),
            "problems": {r: reasons[r] for r in REASONS if r in reasons},
            "mapped": sum("lilypond" in r and r["access"] != "none" for r in rows),
            "withAlternates": len(meta.alternates),
            "ligatures": {"declared": len(meta.ligatures),
                          "printable": sum(n in printable for n in meta.ligatures)},
            "sets": len(meta.sets)},
        "ranges": by_range,
        "sets": {name: {"type": s.type, "description": s.description,
                        "glyphs": len(s.glyphs)} for name, s in sorted(meta.sets.items())},
        "glyphs": rows,
    }


def dumps(document) -> bytes:
    """ASCII JSON, one line per glyph and per range, so that differences are readable."""
    lines = []
    for key, value in document.items():
        if key == "glyphs":
            rows = ",\n".join("  " + json.dumps(r) for r in value)
            lines.append(f' "glyphs": [\n{rows}\n ]')
        elif key in ("ranges", "sets") and value:
            rows = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in value.items())
            lines.append(f' "{key}": {{\n{rows}\n }}')
        else:
            lines.append(f" {json.dumps(key)}: {json.dumps(value)}")
    return ("{\n" + ",\n".join(lines) + "\n}\n").encode("ascii")


def markdown(document) -> str:
    """The same catalogue for people: counts, ranges and sets; the glyphs are in the JSON."""
    font, counts = document["font"], document["counts"]
    cmap = font["cmap"]
    where = "not verified, no font file was read" if cmap is None else \
        f"`{cmap['file']}` ({cmap['from']}, sha256 `{cmap['sha256']}`)"
    out = [f"# Catalogue of {font['name']} {font['version']}", "",
           f"SMuFL {document['smuflVersion']}; mapping `{document['mapping']['source']}` "
           f"(sha256 `{document['mapping']['sha256']}`); metadata sha256 "
           f"`{font['metadata']['sha256']}`; cmap: {where}.", "",
           "**Direct access** means that `\\smuflGlyph` prints the glyph: `profile` for the standard "
           "glyphs, `variants` for those of the font's own, which need its variants file. **Mapped** "
           "means that an element of LilyPond names it as target: neither says that metrics, "
           "engraving or musical meaning have been verified (see the support matrix, "
           "`08.03-matrice.md`). The row of every glyph is in the JSON file next to this one.", "",
           "| Glyphs declared | direct, profile | direct, variants | not printable |",
           "|---|---:|---:|---:|"]
    for key, title in (("standard", "standard of SMuFL"), ("own", "of the font's own")):
        c = counts[key]
        out.append(f"| {title} | {c['profile']} | {c['variants']} | {c['none']} |")
    ligatures = counts["ligatures"]
    out += ["", f"Mapped and printable: {counts['mapped']}. Glyphs with alternates: "
            f"{counts['withAlternates']}. Ligatures declared: {ligatures['declared']}, printable: "
            f"{ligatures['printable']}. Sets: {counts['sets']}.", ""]
    if counts["problems"]:
        out += ["Not printable, by reason: " +
                ", ".join(f"`{r}` {n}" for r, n in counts["problems"].items()) + ".", ""]
    out += ["## Ranges of SMuFL", "", "| Range | in SMuFL | printable | mapped |", "|---|---:|---:|---:|"]
    for row in document["ranges"].values():
        out.append(f"| {row['title']} | {row['smufl']} | {row['printable']} | {row['mapped']} |")
    out += ["", "## Stylistic sets of the font", ""]
    if document["sets"]:
        out += ["| Set | type | description | glyphs |", "|---|---|---|---:|"]
        for name, s in document["sets"].items():
            out.append(f"| `{name}` | {s['type'] or ''} | {s['description'] or ''} | {s['glyphs']} |")
    else:
        out.append("None.")
    out += ["", "The adapter does not select a set: its glyphs are printed by name "
            "(contract 08.01).", ""]
    return "\n".join(out)
