"""Query API over the IR (task 02.03): by name, by codepoint, by class.

:class:`Catalog` answers for the standard registry; :class:`Font` for one font,
on top of its catalog. Codepoints may be given as ``int`` or canonical
``"U+XXXX"``. Every answer is a :class:`GlyphInfo` that says which namespace
answered (``kind``): ``standard``, ``optional`` (declared by the font),
``implicit`` (named only by the font's alternates, ligatures or sets) or
``undeclared`` (the font has data for a name it never declares: kept, never
resolvable by codepoint).

What the answers do **not** say: whether the glyph is really in the font file
(``cmap``, phase 04), whether its metrics fit LilyPond, or what it means
musically (mapping, phase 03). Absent values are ``None``, never ``0``.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import codepoints as cp, ir as irm


@dataclass(frozen=True)
class GlyphInfo:
    name: str
    kind: str                      # standard | optional | implicit | undeclared
    codepoint: int | None
    alternate_codepoint: int | None = None
    description: str | None = None
    classes: tuple = ()
    range: str | None = None

    @property
    def codepoint_text(self):
        return None if self.codepoint is None else cp.format_(self.codepoint)


def codepoint(value) -> int:
    """``int`` or canonical ``U+XXXX`` -> int; ``ValueError`` otherwise."""
    if isinstance(value, bool):
        raise ValueError("not a codepoint")
    if isinstance(value, int):
        if not 0 <= value <= 0x10FFFF:
            raise ValueError(f"{value} is not a Unicode scalar value")
        return value
    return cp.parse(value)


class Catalog:
    def __init__(self, catalog: irm.CatalogIR):
        self.ir = catalog
        self.registry = catalog.registry

    @property
    def smufl_version(self):
        return self.registry.smufl_version

    def _info(self, g):
        return GlyphInfo(g.name, "standard", g.codepoint, g.alternate_codepoint, g.description,
                         g.classes, g.range)

    def glyph(self, name) -> GlyphInfo | None:
        g = self.registry.glyph(name)
        return None if g is None else self._info(g)

    def by_codepoint(self, value) -> GlyphInfo | None:
        """The glyph whose (primary) SMuFL codepoint is ``value``."""
        g = self.registry.by_codepoint(codepoint(value))
        return None if g is None else self._info(g)

    def by_alternate(self, value) -> tuple:
        """Glyphs whose ``alternateCodepoint`` (a regular Unicode character) is ``value``;
        several glyphs may share one (U+1D1B9 in SMuFL 1.4), in codepoint order."""
        return tuple(self._info(g) for g in self.registry.by_alternate(codepoint(value)))

    def classes(self) -> tuple:
        return tuple(sorted(self.registry.classes))

    def members(self, class_name) -> tuple:
        """Glyph names of a class, in the order of ``classes.json``; () if unknown."""
        return self.registry.members(class_name)

    def classes_of(self, name) -> tuple:
        g = self.registry.glyph(name)
        return () if g is None else g.classes

    def ranges(self) -> tuple:
        return tuple(sorted(self.registry.ranges))

    def range_of(self, name) -> str | None:
        g = self.registry.glyph(name)
        return None if g is None else g.range

    def provenance(self, section, name, item=None):
        return self.ir.provenance(section, name, item)


class Font:
    def __init__(self, catalog: Catalog, font: irm.FontIR):
        if font.catalog != catalog.ir.binding():
            raise ValueError("font IR is bound to another catalog")
        self.catalog = catalog
        self.ir = font
        self.metadata = font.metadata

    @property
    def name(self):
        return self.metadata.font_name

    @property
    def version(self):
        return self.metadata.font_version

    def _font_info(self, name):
        glyphs = self.metadata.glyphs
        g = glyphs.glyph(name)
        return GlyphInfo(name, glyphs.kind(name), g.codepoint, None, g.description, g.classes, None)

    def _has_data(self, name):
        m = self.metadata
        return any(name in t for t in (m.bboxes, m.anchors, m.anchor_extensions, m.advance_widths,
                                       m.alternates))

    def glyph(self, name) -> GlyphInfo | None:
        info = self.catalog.glyph(name)
        if info is not None:
            return info
        if self.metadata.glyphs.glyph(name) is not None:
            return self._font_info(name)
        if self._has_data(name):
            return GlyphInfo(name, "undeclared", None)
        return None

    def by_codepoint(self, value) -> GlyphInfo | None:
        """Standard glyph at ``value``, else the font's own glyph at ``value``."""
        value = codepoint(value)
        info = self.catalog.by_codepoint(value)
        if info is not None:
            return info
        g = self.metadata.glyphs.by_codepoint(value)
        return None if g is None else self._font_info(g.name)

    def members(self, class_name) -> tuple:
        """Standard members of a class, then the font's glyphs that declare it
        (also font-specific classes unknown to the catalog), in codepoint order."""
        own = sorted((g.codepoint, g.name) for g in self.metadata.glyphs.optional.values()
                     if class_name in g.classes)
        return self.catalog.members(class_name) + tuple(n for _, n in own)

    # metric data, absent -> None ------------------------------------------------
    def bbox(self, name):
        return self.metadata.bboxes.get(name)

    def anchors(self, name) -> dict:
        return dict(self.metadata.anchors.get(name, {}))

    def anchor(self, name, anchor):
        return self.metadata.anchors.get(name, {}).get(anchor)

    def advance_width(self, name):
        return self.metadata.advance_widths.get(name)

    def alternates(self, name) -> tuple:
        return self.metadata.alternates.get(name, ())

    def engraving_default(self, key):
        """A known ``engravingDefaults`` value, or None when the font does not give it."""
        return self.metadata.engraving_defaults.get(key)

    def provenance(self, section, name=None, item=None):
        return self.ir.provenance(section, name, item)
