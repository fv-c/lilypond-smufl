"""The SMuFL glyph registry (standard) and font-specific optional glyphs.

Two separate namespaces, never merged:

* :class:`Registry` — standard glyphs from ``glyphnames.json``, ``classes.json``
  and ``ranges.json`` of one pinned SMuFL version;
* :class:`FontGlyphs` — the ``optionalGlyphs`` declared by one font's metadata.

A name that a font declares as optional but that the standard registry defines
is reported and ignored: the standard definition always wins. :func:`resolve`
looks in the standard registry first, then in the font's optional glyphs, and
says which one answered.

Every problem becomes a :class:`~smufl_core.diagnostics.Diagnostic`; invalid
entries are left out of the result, never partially used. Callers decide what to
do with errors (the offline build refuses to write output if there are any).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import codepoints as cp
from .diagnostics import Diagnostics, pointer

# Glyph names: ASCII letters and digits ("4stringTabClef" starts with a digit).
NAME = re.compile(r"[A-Za-z0-9]{1,64}")
# Production glyph names of a font ("csymMinorSmall.minorsmall" in Petaluma):
# not SMuFL names, cannot be resolved, but not malformed either.
PRODUCTION_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
# Class and range names are only keys, not glyph identifiers: SMuFL 1.4 uses
# underscores ("tf_ornaments") and non-ASCII letters ("kodályHandSigns").
# Accept 1-64 Unicode word characters. ``\w`` excludes combining marks, so
# decomposed spellings ("koda\u0301ly") are rejected. ``unicodedata`` is not
# used on purpose: the Python bundled with LilyPond 2.26.0 (macOS) lacks it.
_GROUP_NAME = re.compile(r"\w{1,64}")


def valid_group_name(text) -> bool:
    return isinstance(text, str) and _GROUP_NAME.fullmatch(text) is not None


_GLYPH_FIELDS = {"codepoint", "alternateCodepoint", "description"}
_RANGE_FIELDS = {"description", "glyphs", "range_start", "range_end"}
_OPTIONAL_FIELDS = {"codepoint", "description", "classes"}
_PER_GLYPH_SECTIONS = ("glyphBBoxes", "glyphsWithAnchors", "glyphAdvanceWidths",
                       "glyphsWithAlternates")


@dataclass(frozen=True)
class Glyph:
    name: str
    codepoint: int
    alternate_codepoint: int | None
    description: str
    classes: tuple = ()
    range: str | None = None


@dataclass(frozen=True)
class Range:
    name: str
    description: str
    start: int
    end: int
    glyphs: tuple


@dataclass(frozen=True)
class OptionalGlyph:
    name: str
    codepoint: int
    description: str | None
    classes: tuple
    font: str


@dataclass
class Registry:
    smufl_version: str
    glyphs: dict = field(default_factory=dict)          # name -> Glyph
    classes: dict = field(default_factory=dict)         # class -> tuple of names (source order)
    ranges: dict = field(default_factory=dict)          # range -> Range
    _by_codepoint: dict = field(default_factory=dict)   # int -> name
    _by_alternate: dict = field(default_factory=dict)   # int -> names, in codepoint order

    def __contains__(self, name):
        return name in self.glyphs

    def __len__(self):
        return len(self.glyphs)

    def glyph(self, name) -> Glyph | None:
        return self.glyphs.get(name)

    def by_codepoint(self, value: int) -> Glyph | None:
        name = self._by_codepoint.get(value)
        return self.glyphs[name] if name else None

    def by_alternate(self, value: int) -> tuple:
        return tuple(self.glyphs[n] for n in self._by_alternate.get(value, ()))

    def members(self, class_name) -> tuple:
        return self.classes.get(class_name, ())

    def sorted_glyphs(self):
        return sorted(self.glyphs.values(), key=lambda g: g.codepoint)


@dataclass
class FontGlyphs:
    """Font-specific glyphs of one font: declared ``optionalGlyphs`` and *implicit*
    glyphs, named with a codepoint only by ``glyphsWithAlternates``, ``ligatures``
    or ``sets`` (task 02.02). Both are kept out of the standard registry."""

    font_name: str
    font_version: str | None
    optional: dict = field(default_factory=dict)        # name -> OptionalGlyph
    implicit: dict = field(default_factory=dict)        # name -> OptionalGlyph
    declared_at: dict = field(default_factory=dict)     # name -> JSON Pointer of the declaration
    _by_codepoint: dict = field(default_factory=dict)   # int -> name (both kinds)

    def glyph(self, name) -> OptionalGlyph | None:
        return self.optional.get(name) or self.implicit.get(name)

    def kind(self, name) -> str | None:
        if name in self.optional:
            return "optional"
        if name in self.implicit:
            return "implicit"
        return None

    def by_codepoint(self, value: int) -> OptionalGlyph | None:
        name = self._by_codepoint.get(value)
        return self.glyph(name) if name else None


def resolve(name, registry: Registry, font: FontGlyphs | None = None):
    """Return ``("standard", Glyph)``, ``("optional" | "implicit", OptionalGlyph)`` or None."""
    glyph = registry.glyph(name)
    if glyph is not None:
        return "standard", glyph
    if font is not None and (opt := font.glyph(name)) is not None:
        return font.kind(name), opt
    return None


# --------------------------------------------------------------------------- standard

def build(glyphnames, classes, ranges, smufl_version,
          sources=("glyphnames.json", "classes.json", "ranges.json")):
    """Build the standard registry; return ``(registry, diagnostics)``."""
    diags = Diagnostics()
    registry = Registry(smufl_version)
    _glyphnames(registry, glyphnames, sources[0], diags)
    membership = _classes(registry, classes, sources[1], diags)
    location = _ranges(registry, ranges, sources[2], diags)
    for name, glyph in list(registry.glyphs.items()):
        if name not in location:
            diags.warning("glyph-without-range", sources[2], "",
                          f"{name} ({cp.format_(glyph.codepoint)}) belongs to no range")
        registry.glyphs[name] = Glyph(glyph.name, glyph.codepoint, glyph.alternate_codepoint,
                                      glyph.description, tuple(sorted(membership.get(name, ()))),
                                      location.get(name))
    # Glyphs sharing an alternate are listed in codepoint order, not input order,
    # so that the registry does not depend on the key order of its source (02.03).
    registry._by_alternate = {
        value: tuple(sorted(names, key=lambda n: registry.glyphs[n].codepoint))
        for value, names in registry._by_alternate.items()}
    return registry, diags


def _glyphnames(registry, doc, source, diags):
    if not isinstance(doc, dict):
        diags.error("wrong-type", source, "", "root must be an object of glyph names")
        return
    for name, entry in doc.items():
        where = pointer(name)
        if not NAME.fullmatch(name):
            diags.error("invalid-name", source, where, "glyph name must match [A-Za-z0-9]{1,64}")
            continue
        if not isinstance(entry, dict):
            diags.error("wrong-type", source, where, "glyph entry must be an object")
            continue
        for extra in sorted(set(entry) - _GLYPH_FIELDS):
            diags.warning("unknown-field", source, pointer(name, extra), "field ignored")
        try:
            value = cp.parse(entry.get("codepoint"))
        except cp.CodepointError as exc:
            diags.error("invalid-codepoint", source, pointer(name, "codepoint"), str(exc))
            continue
        if not cp.within(value, cp.STANDARD):
            diags.error("codepoint-outside-standard-range", source, pointer(name, "codepoint"),
                        f"{cp.format_(value)} is outside U+E000–U+F3FF")
            continue
        if (other := registry._by_codepoint.get(value)) is not None:
            diags.error("duplicate-codepoint", source, pointer(name, "codepoint"),
                        f"{cp.format_(value)} already assigned to {other}; {name} left out")
            continue
        alternate = None
        if "alternateCodepoint" in entry:
            try:
                alternate = cp.parse(entry["alternateCodepoint"])
                if (why := cp.check_alternate(alternate)) is not None:
                    raise cp.CodepointError(why)
            except cp.CodepointError as exc:
                diags.error("invalid-alternate-codepoint", source,
                            pointer(name, "alternateCodepoint"), str(exc))
                alternate = None
        description = entry.get("description")
        if not isinstance(description, str) or not description.strip():
            diags.error("missing-description", source, pointer(name, "description"),
                        "description must be a non-empty string")
            continue
        registry.glyphs[name] = Glyph(name, value, alternate, description)
        registry._by_codepoint[value] = name
        if alternate is not None:
            shared = registry._by_alternate.get(alternate, ())
            if shared:
                diags.warning("duplicate-alternate-codepoint", source,
                              pointer(name, "alternateCodepoint"),
                              f"{cp.format_(alternate)} is also the alternate of {', '.join(shared)}")
            registry._by_alternate[alternate] = shared + (name,)


def _classes(registry, doc, source, diags):
    membership = {}
    if not isinstance(doc, dict):
        diags.error("wrong-type", source, "", "root must be an object of class names")
        return membership
    for class_name, members in doc.items():
        where = pointer(class_name)
        if not valid_group_name(class_name):
            diags.error("invalid-name", source, where, "class name must be 1-64 word characters (NFC)")
            continue
        if not isinstance(members, list):
            diags.error("wrong-type", source, where, "class must be a list of glyph names")
            continue
        kept = []
        for index, name in enumerate(members):
            if not isinstance(name, str):
                diags.error("wrong-type", source, pointer(class_name, index), "glyph name must be a string")
            elif name not in registry.glyphs:
                diags.error("unknown-glyph", source, pointer(class_name, index),
                            f"{name[:64]!r} is not a glyph of the registry")
            elif name in kept:
                diags.warning("duplicate-class-member", source, pointer(class_name, index),
                              f"{name} listed twice")
            else:
                kept.append(name)
                membership.setdefault(name, []).append(class_name)
        registry.classes[class_name] = tuple(kept)
    return membership


def _ranges(registry, doc, source, diags):
    location = {}
    spans = []
    if not isinstance(doc, dict):
        diags.error("wrong-type", source, "", "root must be an object of range names")
        return location
    for range_name, entry in doc.items():
        where = pointer(range_name)
        if not valid_group_name(range_name):
            diags.error("invalid-name", source, where, "range name must be 1-64 word characters (NFC)")
            continue
        if not isinstance(entry, dict):
            diags.error("wrong-type", source, where, "range must be an object")
            continue
        for extra in sorted(set(entry) - _RANGE_FIELDS):
            diags.warning("unknown-field", source, pointer(range_name, extra), "field ignored")
        try:
            start = cp.parse(entry.get("range_start"))
            end = cp.parse(entry.get("range_end"))
        except cp.CodepointError as exc:
            diags.error("invalid-codepoint", source, where, str(exc))
            continue
        if start > end or not (cp.within(start, cp.PUA) and cp.within(end, cp.PUA)):
            diags.error("invalid-range", source, where,
                        f"{cp.format_(start)}–{cp.format_(end)} is empty or outside the PUA")
            continue
        description = entry.get("description")
        if not isinstance(description, str) or not description.strip():
            diags.error("missing-description", source, pointer(range_name, "description"),
                        "description must be a non-empty string")
            continue
        members = entry.get("glyphs")
        if not isinstance(members, list):
            diags.error("wrong-type", source, pointer(range_name, "glyphs"), "must be a list")
            continue
        kept = []
        for index, name in enumerate(members):
            at = pointer(range_name, "glyphs", index)
            glyph = registry.glyphs.get(name) if isinstance(name, str) else None
            if glyph is None:
                diags.error("unknown-glyph", source, at, f"{str(name)[:64]!r} is not a glyph of the registry")
            elif name in location:
                diags.error("glyph-in-multiple-ranges", source, at,
                            f"{name} already belongs to {location[name]}")
            elif not start <= glyph.codepoint <= end:
                diags.error("glyph-outside-range", source, at,
                            f"{name} is {cp.format_(glyph.codepoint)}, outside the range")
            else:
                kept.append(name)
                location[name] = range_name
        spans.append((start, end, range_name))
        registry.ranges[range_name] = Range(range_name, description, start, end, tuple(kept))
    spans.sort()
    for (s1, e1, n1), (s2, e2, n2) in zip(spans, spans[1:]):
        if s2 <= e1:
            diags.error("range-overlap", source, pointer(n2), f"overlaps {n1}")
    return location


# --------------------------------------------------------------------------- font-specific

def font_glyphs(metadata, registry: Registry, source="metadata.json", check_undeclared=True):
    """Extract a font's optional glyphs, separate from the standard registry.

    Return ``(FontGlyphs, diagnostics)``. Only ``fontName``, ``fontVersion``,
    ``optionalGlyphs`` and the glyph names used as keys of the per-glyph
    sections are examined here; the full parser is :mod:`smufl_core.metadata`,
    which calls this with ``check_undeclared=False`` and reports names itself.
    """
    diags = Diagnostics()
    if not isinstance(metadata, dict):
        diags.error("wrong-type", source, "", "font metadata root must be an object")
        return FontGlyphs("?", None), diags
    font_name = metadata.get("fontName")
    if not isinstance(font_name, str) or not font_name.strip():
        diags.error("missing-font-name", source, "/fontName", "fontName must be a non-empty string")
        font_name = "?"
    version = metadata.get("fontVersion")
    if isinstance(version, bool) or not isinstance(version, (str, int, float)):
        if version is not None:
            diags.warning("wrong-type", source, "/fontVersion", "fontVersion must be a number or string")
        version = None
    elif not isinstance(version, str):
        diags.warning("font-version-number", source, "/fontVersion",
                      "fontVersion is a number; kept as its JSON spelling")
        version = repr(version)
    result = FontGlyphs(font_name, version)
    declared = metadata.get("optionalGlyphs", {})
    if not isinstance(declared, dict):
        diags.error("wrong-type", source, "/optionalGlyphs", "must be an object")
        declared = {}
    unnamed = {}                    # codepoint -> pointer of an entry that gives no name
    for name, entry in declared.items():
        if name.startswith("U+"):
            _unnamed(unnamed, registry, name, entry, source, diags)
        else:
            _optional(result, registry, name, entry, source, diags)
    for value, where in unnamed.items():    # after the loop: the order of the entries is irrelevant
        if (other := result._by_codepoint.get(value)) is not None:
            diags.error("duplicate-codepoint", source, where,
                        f"{cp.format_(value)} already used by font glyph {other}; entry ignored")
    if check_undeclared:
        _undeclared(result, registry, metadata, source, diags)
    return result, diags


def _unnamed(unnamed, registry, key, entry, source, diags):
    """An optional glyph whose key is its codepoint, as the Finale fonts write those
    without a name. It is valid but cannot be referred to: left out, no name is invented.
    """
    where = pointer("optionalGlyphs", key)
    if not isinstance(entry, dict):
        diags.error("wrong-type", source, where, "optional glyph must be an object")
        return
    try:
        value, declared = cp.parse(key), cp.parse(entry.get("codepoint"))
    except cp.CodepointError as exc:
        diags.error("invalid-codepoint", source, where, str(exc))
        return
    if value != declared:
        diags.error("inconsistent-codepoint", source, where,
                    f"the key says {cp.format_(value)}, the entry {cp.format_(declared)}")
    elif (standard := registry.by_codepoint(value)) is not None:
        diags.error("optional-codepoint-collision", source, where,
                    f"{cp.format_(value)} is the standard glyph {standard.name}; entry ignored")
    elif not cp.within(value, cp.PUA):
        diags.error("codepoint-outside-pua", source, where,
                    f"{cp.format_(value)} is outside U+E000–U+F8FF; entry ignored")
    else:
        unnamed[value] = where
        diags.warning("unnamed-optional-glyph", source, where, "optional glyph without a name; entry ignored")


def _optional(result, registry, name, entry, source, diags):
    where = pointer("optionalGlyphs", name)
    if not NAME.fullmatch(name) and PRODUCTION_NAME.fullmatch(name):
        diags.warning("noncanonical-name", source, where, "not a SMuFL glyph name; entry ignored")
        return
    if not NAME.fullmatch(name):
        diags.error("invalid-name", source, where, "glyph name must match [A-Za-z0-9]{1,64}")
        return
    if not isinstance(entry, dict):
        diags.error("wrong-type", source, where, "optional glyph must be an object")
        return
    if name in registry:
        diags.warning("optional-shadows-standard", source, where,
                      f"{name} is a standard SMuFL {registry.smufl_version} glyph; "
                      "the standard definition is used and this entry ignored")
        return
    for extra in sorted(set(entry) - _OPTIONAL_FIELDS):
        diags.warning("unknown-field", source, pointer("optionalGlyphs", name, extra), "field ignored")
    try:
        value = cp.parse(entry.get("codepoint"))
    except cp.CodepointError as exc:
        diags.error("invalid-codepoint", source, pointer("optionalGlyphs", name, "codepoint"), str(exc))
        return
    if not _font_codepoint(result, registry, value, pointer("optionalGlyphs", name, "codepoint"),
                           source, diags):
        return
    description = entry.get("description")
    if description is not None and not isinstance(description, str):
        diags.warning("wrong-type", source, pointer("optionalGlyphs", name, "description"),
                      "description must be a string; ignored")
        description = None
    classes = entry.get("classes", [])
    if not isinstance(classes, list) or not all(valid_group_name(c) for c in classes):
        diags.warning("wrong-type", source, pointer("optionalGlyphs", name, "classes"),
                      "classes must be a list of class names; ignored")
        classes = []
    for c in classes:
        if c not in registry.classes:
            diags.warning("unknown-class", source, pointer("optionalGlyphs", name, "classes"),
                          f"{c} is not a standard class; kept as font-specific")
    result.optional[name] = OptionalGlyph(name, value, description, tuple(dict.fromkeys(classes)),
                                          result.font_name)
    result.declared_at[name] = where
    result._by_codepoint[value] = name


def _font_codepoint(result, registry, value, at, source, diags) -> bool:
    """Shared code-space checks for a new font-specific glyph; False = reject it."""
    if (standard := registry.by_codepoint(value)) is not None:
        diags.error("optional-codepoint-collision", source, at,
                    f"{cp.format_(value)} is the standard glyph {standard.name}; entry ignored")
        return False
    if not cp.within(value, cp.PUA):
        diags.error("codepoint-outside-pua", source, at,
                    f"{cp.format_(value)} is outside U+E000–U+F8FF; entry ignored")
        return False
    if not cp.within(value, cp.OPTIONAL):
        diags.warning("optional-outside-optional-range", source, at,
                      f"{cp.format_(value)} is outside U+F400–U+F8FF")
    if (other := result._by_codepoint.get(value)) is not None:
        diags.error("duplicate-codepoint", source, at,
                    f"{cp.format_(value)} already used by font glyph {other}; entry ignored")
        return False
    return True


def name_with_codepoint(result, registry, name, codepoint, at, source, diags, via):
    """Check a (name, codepoint) pair met in alternates, ligatures or sets.

    The pair must agree with the standard registry or the font's glyphs; an
    unknown name becomes an *implicit* font-specific glyph (warning). Return the
    glyph kind, or None if the pair is rejected.
    """
    if not isinstance(name, str) or not NAME.fullmatch(name):
        diags.error("invalid-name", source, at, "glyph name must match [A-Za-z0-9]{1,64}")
        return None
    try:
        value = cp.parse(codepoint)
    except cp.CodepointError as exc:
        diags.error("invalid-codepoint", source, at, str(exc))
        return None
    standard = registry.glyph(name)
    if standard is not None:
        if standard.codepoint != value:
            # Version skew (e.g. a name that became standard later): not malformed data.
            diags.warning("standard-codepoint-mismatch", source, at,
                          f"{name} is {cp.format_(standard.codepoint)} in SMuFL {registry.smufl_version}, "
                          f"not {cp.format_(value)}; entry ignored")
            return None
        return "standard"
    known = result.glyph(name)
    if known is not None:
        if known.codepoint != value:
            diags.error("inconsistent-codepoint", source, at,
                        f"{name} is {cp.format_(known.codepoint)} elsewhere in this font, not {cp.format_(value)}")
            return None
        return result.kind(name)
    if not _font_codepoint(result, registry, value, at, source, diags):
        return None
    result.implicit[name] = OptionalGlyph(name, value, None, (), result.font_name)
    result.declared_at[name] = at
    result._by_codepoint[value] = name
    diags.warning("implicit-optional-glyph", source, at,
                  f"{name} ({cp.format_(value)}) is named only by {via}, not in optionalGlyphs")
    return "implicit"


def _undeclared(result, registry, metadata, source, diags):
    """Names used by per-glyph sections that are neither standard nor declared optional."""
    for section in _PER_GLYPH_SECTIONS:
        table = metadata.get(section)
        if not isinstance(table, dict):
            continue
        for name in table:
            if name not in registry and name not in result.optional:
                diags.warning("undeclared-glyph", source, pointer(section, name),
                              "neither a standard glyph nor a declared optional glyph")
