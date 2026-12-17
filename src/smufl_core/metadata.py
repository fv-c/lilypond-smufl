"""Typed parser for SMuFL font metadata (task 02.02).

``parse(data, source, registry)`` never raises for bad data: it returns a
:class:`Result` with the typed :class:`FontMetadata` (or None when the file is
unusable as a whole) and every diagnostic, each with its JSON Pointer. Parsing
is the bounded loader of :mod:`.safejson` (stdlib ``json``, never eval).

Policy (documented in ``docs/implementation/contract/02.02-parser.md``):

* the schema depends on the SMuFL version of the registry (:data:`SCHEMAS`);
  ``fontName`` and ``fontVersion`` are mandatory, everything else optional;
* an entry with an error is left out, never partially used; :attr:`Result.ok`
  is true only without errors, and consumers must refuse metadata that is not ok;
* absent values stay absent (``None`` / missing key), never become zero; a ``null``
  bounding box and an empty ``sizeRange`` say "no value" and count as absent, with a
  warning, while a value given in part is an error;
* unknown keys are *preserved* where they carry font data that later phases may
  want (top-level sections, ``engravingDefaults`` numbers, anchors) and
  *ignored* inside fixed records (bbox, alternate, ligature, set entries); both
  with a warning;
* glyph keys may be canonical names or ``U+XXXX`` codepoints (SMuFL allows
  both); codepoints are resolved to names, and a glyph given twice is an error.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

from . import codepoints as cp, registry as reg, safejson
from .diagnostics import DataError, Diagnostics, pointer

Point = tuple  # (x, y) in staff spaces


@dataclass(frozen=True)
class Schema:
    smufl_version: str
    mandatory: tuple
    sections: tuple                 # known optional top-level keys
    engraving_numbers: tuple        # engravingDefaults keys holding a length
    anchors: tuple
    set_types: tuple


_ENGRAVING_1_4 = (
    "staffLineThickness", "stemThickness", "beamThickness", "beamSpacing", "legerLineThickness",
    "legerLineExtension", "slurEndpointThickness", "slurMidpointThickness", "tieEndpointThickness",
    "tieMidpointThickness", "thinBarlineThickness", "thickBarlineThickness", "dashedBarlineThickness",
    "dashedBarlineDashLength", "dashedBarlineGapLength", "barlineSeparation",
    "thinThickBarlineSeparation", "repeatBarlineDotSeparation", "bracketThickness",
    "subBracketThickness", "hairpinThickness", "octaveLineThickness", "pedalLineThickness",
    "repeatEndingLineThickness", "arrowShaftThickness", "lyricLineThickness",
    "textEnclosureThickness", "tupletBracketThickness", "hBarThickness")
_ANCHORS_1_4 = (
    "splitStemUpSE", "splitStemUpSW", "splitStemDownNE", "splitStemDownNW", "stemUpSE",
    "stemDownNW", "stemUpNW", "stemDownSW", "nominalWidth", "numeralTop", "numeralBottom",
    "cutOutNE", "cutOutSE", "cutOutSW", "cutOutNW", "graceNoteSlashSW", "graceNoteSlashNE",
    "graceNoteSlashNW", "graceNoteSlashSE", "repeatOffset", "noteheadOrigin", "opticalCenter")

SCHEMAS = {
    "1.4": Schema(
        "1.4", ("fontName", "fontVersion"),
        ("designSize", "sizeRange", "engravingDefaults", "glyphsWithAnchors", "glyphBBoxes",
         "glyphAdvanceWidths", "glyphsWithAlternates", "ligatures", "sets", "optionalGlyphs"),
        _ENGRAVING_1_4, _ANCHORS_1_4,
        ("opticalVariantsSmall", "flagsShort", "flagsStraight", "timeSigsLarge", "noteheadsLarge")),
}

# ADR-0003 said 64 sp; Ekmelos has braces up to 80.032 sp (02.02), so the
# bound is 256 sp: still finite and small, but not below real fonts.
MAX_COORDINATE = 256.0           # staff spaces
MAX_ENTRIES = 65536              # glyph entries per section
MAX_ANCHORS = 64                 # per glyph
MAX_COMPONENTS = 32              # per ligature
MAX_FONT_FAMILIES = 16
MAX_TEXT = 256                   # names, descriptions, font families
MAX_DESIGN_SIZE = 100000         # decipoints


@dataclass(frozen=True)
class BBox:
    sw: Point
    ne: Point


@dataclass(frozen=True)
class Alternate:
    name: str
    codepoint: int


@dataclass(frozen=True)
class Ligature:
    name: str
    codepoint: int
    components: tuple
    description: str | None


@dataclass(frozen=True)
class SetGlyph:
    name: str
    codepoint: int
    alternate_for: str
    description: str | None


@dataclass(frozen=True)
class StyleSet:
    name: str
    type: str | None
    description: str | None
    glyphs: tuple


@dataclass
class FontMetadata:
    smufl_version: str
    source: str
    font_name: str
    font_version: str
    font_version_was_number: bool
    glyphs: reg.FontGlyphs
    design_size: int | None = None
    size_range: tuple | None = None
    text_font_family: tuple | None = None
    engraving_defaults: dict = field(default_factory=dict)        # known key -> float (present only)
    engraving_extensions: dict = field(default_factory=dict)      # unknown key -> float
    bboxes: dict = field(default_factory=dict)                    # name -> BBox
    anchors: dict = field(default_factory=dict)                   # name -> {anchor: Point}
    anchor_extensions: dict = field(default_factory=dict)         # name -> {unknown anchor: Point}
    advance_widths: dict = field(default_factory=dict)            # name -> float
    alternates: dict = field(default_factory=dict)                # name -> tuple[Alternate]
    ligatures: dict = field(default_factory=dict)                 # name -> Ligature
    sets: dict = field(default_factory=dict)                      # name -> StyleSet
    extensions: dict = field(default_factory=dict)                # unknown top-level key -> raw JSON
    # Provenance of glyph keys (02.03): section -> {canonical name: key as written
    # in the file}, only where they differ (a ``U+XXXX`` key resolved to a name).
    source_keys: dict = field(default_factory=dict)

    def glyph_kind(self, name, registry) -> str:
        """``standard``, ``optional``, ``implicit`` or ``undeclared``."""
        if name in registry:
            return "standard"
        return self.glyphs.kind(name) or "undeclared"


@dataclass
class Result:
    metadata: FontMetadata | None
    diagnostics: Diagnostics

    @property
    def ok(self) -> bool:
        return self.metadata is not None and not self.diagnostics.errors


# --------------------------------------------------------------------------- entry points

def parse_file(path, registry, source=None, limits=safejson.DEFAULT_LIMITS) -> Result:
    path = Path(path)
    try:
        data = safejson.read_bounded(path, limits.max_bytes, source or path.name)
    except DataError as exc:
        diags = Diagnostics()
        diags.extend(exc.diagnostics)
        return Result(None, diags)
    return parse(data, source or path.name, registry, limits)


def parse(data: bytes, source: str, registry, limits=safejson.DEFAULT_LIMITS) -> Result:
    diags = Diagnostics()
    try:
        doc, found = safejson.loads(bytes(data), source, limits)
    except DataError as exc:
        diags.extend(exc.diagnostics)
        return Result(None, diags)
    diags.extend(found)
    return parse_document(doc, source, registry, diags)


def parse_document(doc, source, registry, diags=None) -> Result:
    """Parse an already loaded JSON value (as returned by :func:`safejson.loads`)."""
    diags = diags if diags is not None else Diagnostics()
    schema = SCHEMAS.get(registry.smufl_version)
    if schema is None:
        diags.error("unsupported-smufl-version", source, "",
                    f"no metadata schema for SMuFL {registry.smufl_version}")
        return Result(None, diags)
    if not isinstance(doc, dict):
        diags.error("wrong-type", source, "", "font metadata root must be an object")
        return Result(None, diags)
    missing = [k for k in schema.mandatory if k not in doc]
    for key in missing:
        diags.error("missing-field", source, pointer(key), f"{key} is mandatory in SMuFL {schema.smufl_version}")
    glyphs, found = reg.font_glyphs(doc, registry, source, check_undeclared=False)
    diags.extend(found)
    version = doc.get("fontVersion")
    if missing or glyphs.font_name == "?" or glyphs.font_version is None:
        if not missing and glyphs.font_version is None:
            diags.error("wrong-type", source, "/fontVersion", "fontVersion must be a number or a string")
        return Result(None, diags)
    if len(glyphs.font_name) > MAX_TEXT or len(glyphs.font_version) > MAX_TEXT:
        diags.error("string-too-long", source, "", "fontName/fontVersion longer than 256 characters")
        return Result(None, diags)
    meta = FontMetadata(schema.smufl_version, source, glyphs.font_name, glyphs.font_version,
                        not isinstance(version, str), glyphs)
    parser = _Parser(meta, schema, registry, source, diags)
    parser.run(doc)
    return Result(meta, diags)


# --------------------------------------------------------------------------- parser

class _Parser:
    def __init__(self, meta, schema, registry, source, diags):
        self.meta, self.schema, self.registry = meta, schema, registry
        self.source, self.diags = source, diags

    # helpers ---------------------------------------------------------------
    def error(self, code, where, message):
        self.diags.error(code, self.source, where, message)

    def warning(self, code, where, message):
        self.diags.warning(code, self.source, where, message)

    def table(self, doc, key, kind=dict):
        value = doc.get(key)
        if value is None:
            return None
        if not isinstance(value, kind):
            self.error("wrong-type", pointer(key), f"must be {'an object' if kind is dict else 'a list'}")
            return None
        if len(value) > MAX_ENTRIES:
            self.error("too-many-entries", pointer(key), f"more than {MAX_ENTRIES} entries; section ignored")
            return None
        return value

    def number(self, value, where, *, minimum=-MAX_COORDINATE, maximum=MAX_COORDINATE):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            self.error("wrong-type", where, "must be a number")
            return None
        value = float(value)
        if not math.isfinite(value):   # unreachable via safejson; kept for parse_document callers
            self.error("non-finite-number", where, "must be finite")
            return None
        if not minimum <= value <= maximum:
            self.error("value-out-of-range", where, f"{value} outside [{minimum}, {maximum}]")
            return None
        return value

    def point(self, value, where):
        if not isinstance(value, list) or len(value) != 2:
            self.error("wrong-type", where, "must be a list of two numbers [x, y]")
            return None
        x = self.number(value[0], where + "/0")
        y = self.number(value[1], where + "/1")
        return None if x is None or y is None else (x, y)

    def text(self, value, where, required=False):
        if value is None and not required:
            return None
        if not isinstance(value, str) or (required and not value.strip()):
            self.error("wrong-type", where, "must be a non-empty string" if required else "must be a string")
            return None
        if len(value) > MAX_TEXT:
            self.error("string-too-long", where, f"longer than {MAX_TEXT} characters")
            return None
        return value

    def extra_fields(self, entry, allowed, *path):
        for key in sorted(set(entry) - set(allowed)):
            self.warning("unknown-field", pointer(*path, key), "field ignored")

    def glyph_key(self, key, section, seen):
        """Canonical glyph name for a section key, or None (entry left out)."""
        where = pointer(section, key)
        name = key
        if key.startswith("U+"):
            try:
                value = cp.parse(key)
            except cp.CodepointError as exc:
                self.error("invalid-codepoint", where, str(exc))
                return None
            glyph = self.registry.by_codepoint(value) or self.meta.glyphs.by_codepoint(value)
            if glyph is None:
                self.warning("unknown-codepoint-key", where, f"no known glyph at {key}; entry ignored")
                return None
            name = glyph.name
        elif not reg.NAME.fullmatch(key):
            if reg.PRODUCTION_NAME.fullmatch(key):
                self.warning("noncanonical-name", where, "not a SMuFL glyph name; entry ignored")
            else:
                self.error("invalid-name", where, "glyph name must match [A-Za-z0-9]{1,64}")
            return None
        if name in seen:
            self.error("duplicate-glyph", where, f"{name} already given as {seen[name]!r}; entry ignored")
            return None
        seen[name] = key
        if key != name:
            self.meta.source_keys.setdefault(section, {})[name] = key
        if self.meta.glyph_kind(name, self.registry) == "undeclared":
            self.warning("undeclared-glyph", where,
                         "neither a standard glyph nor a font-specific glyph; data kept, not resolvable")
        return name

    def require_known(self, name, where):
        if not isinstance(name, str) or not reg.NAME.fullmatch(name):
            self.error("invalid-name", where, "glyph name must match [A-Za-z0-9]{1,64}")
            return False
        if self.meta.glyph_kind(name, self.registry) == "undeclared":
            # Usually a name from another SMuFL version: the entry is left out.
            self.warning("unknown-reference", where,
                         f"{name} is not a standard or font-specific glyph; entry ignored")
            return False
        return True

    # sections ----------------------------------------------------------------
    def run(self, doc):
        for key in doc:
            if key not in self.schema.mandatory and key not in self.schema.sections:
                self.warning("unknown-field", pointer(key), "unknown top-level field; preserved")
                self.meta.extensions[key] = doc[key]
        self.sizes(doc)
        self.engraving(doc)
        # Sections that can name font-specific glyphs come first, so that the
        # per-glyph sections can resolve those names.
        self.alternates(doc)
        self.ligatures(doc)
        self.sets(doc)
        self.bboxes(doc)
        self.anchors(doc)
        self.advance_widths(doc)
        self.prune_source_keys()

    def prune_source_keys(self):
        """Keep key provenance only for entries that were kept (02.03)."""
        m = self.meta
        kept = {"glyphBBoxes": m.bboxes, "glyphsWithAnchors": {**m.anchors, **m.anchor_extensions},
                "glyphAdvanceWidths": m.advance_widths, "glyphsWithAlternates": m.alternates}
        for section in list(m.source_keys):
            keys = {n: k for n, k in m.source_keys[section].items() if n in kept[section]}
            if keys:
                m.source_keys[section] = keys
            else:
                del m.source_keys[section]

    def sizes(self, doc):
        if "designSize" in doc:
            value = doc["designSize"]
            if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= MAX_DESIGN_SIZE:
                self.error("wrong-type", "/designSize", f"must be an integer in 1..{MAX_DESIGN_SIZE} (decipoints)")
            else:
                self.meta.design_size = value
        if "sizeRange" in doc:
            value = doc["sizeRange"]
            if value == []:
                self.warning("empty-value", "/sizeRange", "empty list: no size range")
            elif (not isinstance(value, list) or len(value) != 2
                    or any(isinstance(v, bool) or not isinstance(v, int) or not 0 < v <= MAX_DESIGN_SIZE
                           for v in value)):
                self.error("wrong-type", "/sizeRange", "must be two integers (decipoints)")
            elif value[0] > value[1]:
                self.error("range-unordered", "/sizeRange", "smallest size is larger than largest")
            else:
                self.meta.size_range = (value[0], value[1])

    def engraving(self, doc):
        table = self.table(doc, "engravingDefaults")
        if table is None:
            return
        for key, value in table.items():
            where = pointer("engravingDefaults", key)
            if key == "textFontFamily":
                if (not isinstance(value, list) or not 0 < len(value) <= MAX_FONT_FAMILIES
                        or not all(isinstance(v, str) and 0 < len(v) <= MAX_TEXT for v in value)):
                    self.error("wrong-type", where, f"must be 1..{MAX_FONT_FAMILIES} non-empty strings")
                else:
                    self.meta.text_font_family = tuple(value)
                continue
            number = self.number(value, where, minimum=0.0)
            if number is None:
                continue
            if key in self.schema.engraving_numbers:
                self.meta.engraving_defaults[key] = number
            else:
                self.warning("unknown-field", where, "unknown engraving default; preserved")
                self.meta.engraving_extensions[key] = number

    def alternates(self, doc):
        table = self.table(doc, "glyphsWithAlternates")
        if table is None:
            return
        seen = {}
        for key, entry in table.items():
            base = self.glyph_key(key, "glyphsWithAlternates", seen)
            if base is None:
                continue
            where = pointer("glyphsWithAlternates", key)
            if not isinstance(entry, dict) or not isinstance(entry.get("alternates"), list):
                self.error("wrong-type", where, "must be an object with an 'alternates' list")
                continue
            self.extra_fields(entry, ("alternates",), "glyphsWithAlternates", key)
            kept, names = [], set()
            for index, alt in enumerate(entry["alternates"]):
                at = pointer("glyphsWithAlternates", key, "alternates", index)
                if not isinstance(alt, dict):
                    self.error("wrong-type", at, "alternate must be an object")
                    continue
                self.extra_fields(alt, ("name", "codepoint"), "glyphsWithAlternates", key, "alternates", index)
                name = alt.get("name")
                if isinstance(name, str) and (name == base or name in names):
                    self.error("duplicate-glyph", at, f"alternate {name!r} repeated or equal to its base")
                    continue
                if reg.name_with_codepoint(self.meta.glyphs, self.registry, name, alt.get("codepoint"),
                                           at, self.source, self.diags, "glyphsWithAlternates") is None:
                    continue
                names.add(name)
                kept.append(Alternate(name, cp.parse(alt["codepoint"])))
            if kept:
                self.meta.alternates[base] = tuple(kept)

    def ligatures(self, doc):
        table = self.table(doc, "ligatures")
        if table is None:
            return
        for name, entry in table.items():
            where = pointer("ligatures", name)
            if not isinstance(entry, dict):
                self.error("wrong-type", where, "ligature must be an object")
                continue
            self.extra_fields(entry, ("codepoint", "componentGlyphs", "description"), "ligatures", name)
            components = entry.get("componentGlyphs")
            if (not isinstance(components, list) or not 2 <= len(components) <= MAX_COMPONENTS):
                self.error("wrong-type", pointer("ligatures", name, "componentGlyphs"),
                           f"must list 2..{MAX_COMPONENTS} glyph names")
                continue
            description = self.text(entry.get("description"), pointer("ligatures", name, "description"))
            if not all(self.require_known(c, pointer("ligatures", name, "componentGlyphs", i))
                       for i, c in enumerate(components)):
                continue
            if reg.name_with_codepoint(self.meta.glyphs, self.registry, name, entry.get("codepoint"),
                                       where, self.source, self.diags, "ligatures") is None:
                continue
            self.meta.ligatures[name] = Ligature(name, cp.parse(entry["codepoint"]), tuple(components),
                                                 description)

    def sets(self, doc):
        table = self.table(doc, "sets")
        if table is None:
            return
        for set_name, entry in table.items():
            where = pointer("sets", set_name)
            if not reg.valid_group_name(set_name):
                self.error("invalid-name", where, "set name must be 1-64 word characters")
                continue
            if not isinstance(entry, dict) or not isinstance(entry.get("glyphs"), list):
                self.error("wrong-type", where, "set must be an object with a 'glyphs' list")
                continue
            self.extra_fields(entry, ("type", "description", "glyphs"), "sets", set_name)
            set_type = self.text(entry.get("type"), pointer("sets", set_name, "type"))
            if set_type is not None and set_type not in self.schema.set_types:
                self.warning("unknown-set-type", pointer("sets", set_name, "type"),
                             f"{set_type!r} is not a SMuFL {self.schema.smufl_version} set type; preserved")
            description = self.text(entry.get("description"), pointer("sets", set_name, "description"))
            kept, names = [], set()
            for index, item in enumerate(entry["glyphs"]):
                at = pointer("sets", set_name, "glyphs", index)
                if not isinstance(item, dict):
                    self.error("wrong-type", at, "set glyph must be an object")
                    continue
                self.extra_fields(item, ("name", "codepoint", "alternateFor", "description"),
                                  "sets", set_name, "glyphs", index)
                name, target = item.get("name"), item.get("alternateFor")
                if isinstance(name, str) and name in names:
                    self.error("duplicate-glyph", at, f"{name} listed twice in the set")
                    continue
                if not self.require_known(target, at + "/alternateFor"):
                    continue
                if reg.name_with_codepoint(self.meta.glyphs, self.registry, name, item.get("codepoint"),
                                           at, self.source, self.diags, f"sets/{set_name}") is None:
                    continue
                names.add(name)
                kept.append(SetGlyph(name, cp.parse(item["codepoint"]), target,
                                     self.text(item.get("description"), at + "/description")))
            self.meta.sets[set_name] = StyleSet(set_name, set_type, description, tuple(kept))

    def bboxes(self, doc):
        table = self.table(doc, "glyphBBoxes")
        if table is None:
            return
        seen = {}
        for key, entry in table.items():
            name = self.glyph_key(key, "glyphBBoxes", seen)
            if name is None:
                continue
            where = pointer("glyphBBoxes", key)
            if entry is None:
                self.warning("empty-value", where, "null: the glyph has no bounding box")
                continue
            if not isinstance(entry, dict) or "bBoxSW" not in entry or "bBoxNE" not in entry:
                self.error("missing-field", where, "bbox needs bBoxSW and bBoxNE")
                continue
            self.extra_fields(entry, ("bBoxSW", "bBoxNE"), "glyphBBoxes", key)
            sw = self.point(entry["bBoxSW"], where + "/bBoxSW")
            ne = self.point(entry["bBoxNE"], where + "/bBoxNE")
            if sw is None or ne is None:
                continue
            if sw[0] > ne[0] or sw[1] > ne[1]:
                self.error("bbox-unordered", where, f"bBoxSW {sw} is not below-left of bBoxNE {ne}")
                continue
            self.meta.bboxes[name] = BBox(sw, ne)

    def anchors(self, doc):
        table = self.table(doc, "glyphsWithAnchors")
        if table is None:
            return
        seen = {}
        for key, entry in table.items():
            name = self.glyph_key(key, "glyphsWithAnchors", seen)
            if name is None:
                continue
            where = pointer("glyphsWithAnchors", key)
            if not isinstance(entry, dict) or not 0 < len(entry) <= MAX_ANCHORS:
                self.error("wrong-type", where, f"must be an object with 1..{MAX_ANCHORS} anchors")
                continue
            known, extra, failed = {}, {}, False
            for anchor, value in entry.items():
                at = pointer("glyphsWithAnchors", key, anchor)
                if not reg.NAME.fullmatch(anchor):
                    self.error("invalid-name", at, "anchor name must match [A-Za-z0-9]{1,64}")
                    failed = True
                    continue
                point = self.point(value, at)
                if point is None:
                    failed = True
                elif anchor in self.schema.anchors:
                    known[anchor] = point
                else:
                    self.warning("unknown-anchor", at, "not a SMuFL anchor; preserved")
                    extra[anchor] = point
            if failed:
                continue  # never use part of a glyph's anchors
            if known:
                self.meta.anchors[name] = known
            if extra:
                self.meta.anchor_extensions[name] = extra

    def advance_widths(self, doc):
        table = self.table(doc, "glyphAdvanceWidths")
        if table is None:
            return
        seen = {}
        for key, value in table.items():
            name = self.glyph_key(key, "glyphAdvanceWidths", seen)
            if name is None:
                continue
            number = self.number(value, pointer("glyphAdvanceWidths", key))
            if number is None:
                continue
            if number < 0:
                self.warning("negative-advance", pointer("glyphAdvanceWidths", key), f"advance width {number}")
            self.meta.advance_widths[name] = number
