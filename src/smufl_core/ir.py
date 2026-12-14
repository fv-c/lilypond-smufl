"""Versioned intermediate representation (IR) of the SMuFL core (task 02.03).

Two document kinds share one envelope (``format`` = ``smufl-ir``):

* ``catalog`` — the standard registry of one pinned SMuFL version;
* ``font`` — one font's validated metadata, bound to a catalog by the SHA-256 of
  the catalog's three input files.

Design (contract: ``docs/implementation/contract/02.03-ir.md``):

* **One set of rules.** The content sections of the IR keep the shape of the
  SMuFL files they come from (``glyphnames``, ``glyphBBoxes``, ``bBoxSW`` …),
  normalised: canonical names as keys, only known fields, invalid entries left
  out. Reading an IR rebuilds the SMuFL-shaped documents and runs the *same*
  registry builder and metadata parser that produced it (02.01, 02.02); nothing
  is validated twice by different code. The IR adds only what the source format
  cannot say: glyph kind, inferred glyphs, provenance, binding to the catalog,
  diagnostics.
* **Normal form.** A document is accepted only if re-serialising what was read
  gives back the same content: nothing can be silently dropped or reinterpreted.
* **Absence is not zero.** Absent values are omitted keys; ``0.0`` is a value.
  Coordinates are staff spaces exactly as in the font metadata (no rounding).
* **Determinism.** Objects with sorted keys, lists in their semantic order,
  ASCII-only JSON, shortest round-trip float spelling, no time or absolute path.
* **Versioning.** ``formatVersion`` = ``[major, minor]``. A reader rejects an
  unknown major; it accepts a newer minor (additive fields, ignored with a
  warning) and rejects unknown fields otherwise. Older formats go through the
  explicit :data:`MIGRATIONS` table.

The structural schema (:data:`SCHEMAS`) is data: the reader interprets it, and
``schema_document()`` exports it for documentation and for generators of other
consumers (Scheme/C++, phase 04+), so that no consumer re-encodes it by hand.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field

from . import __version__, codepoints as cp, metadata as md, registry as reg, safejson
from .diagnostics import DataError, Diagnostic, Diagnostics, WARNING, pointer

FORMAT = "smufl-ir"
VERSION = (1, 0)
GENERATOR = f"smufl_core {__version__}"
# IR files are larger than their sources (one Bravura IR is ~1.5 MB) and nest
# extensions two levels below the root: metadata depth 8 -> IR depth 10.
LIMITS = safejson.Limits(max_bytes=32 * 1024 * 1024, max_depth=10)

CATALOG_SOURCES = ("glyphnames", "classes", "ranges")
FONT_CONTENT = ("font", "engravingDefaults", "engravingExtensions", "fontGlyphs", "glyphBBoxes",
                "glyphsWithAnchors", "anchorExtensions", "glyphAdvanceWidths", "glyphsWithAlternates",
                "ligatures", "sets", "sourceKeys", "extensions")
CATALOG_CONTENT = CATALOG_SOURCES
_PER_GLYPH = ("glyphBBoxes", "glyphsWithAnchors", "glyphAdvanceWidths", "glyphsWithAlternates")

# --------------------------------------------------------------------------- schema (data)

PATTERNS = {
    "glyph-name": reg.NAME.pattern,
    "group-name": r"\w{1,64}",                 # Python re, Unicode \w (see registry.py)
    "field-name": r"[A-Za-z][A-Za-z0-9]{0,63}",
    "codepoint": r"U\+[0-9A-F]{4,6}",
    "sha256": r"[0-9a-f]{64}",
    "commit": r"[0-9a-f]{40}",
    "smufl-version": r"\d+\.\d+",
    "diagnostic-code": r"[a-z][a-z0-9-]{0,63}",
    "json-pointer": r"(/[^/]*)*",
    "relative-path": r"[A-Za-z0-9._/-]{1,512}",
    # Provenance only, never opened: a manifest path or the base name of any file.
    "source-path": r"[^\x00-\x1f\x7f\\/][^\x00-\x1f\x7f\\]{0,511}",
    "url": r"https://[A-Za-z0-9.-]+/[A-Za-z0-9._~/%-]+",
}
_COMPILED = {name: re.compile(p) for name, p in PATTERNS.items()}


def _string(pattern=None, max_length=4096):
    s = {"type": "string", "maxLength": max_length}
    if pattern:
        s["pattern"] = pattern
    return s


def _object(fields, required=()):
    unknown = set(required) - set(fields)
    assert not unknown, unknown
    return {"type": "object", "fields": fields, "required": sorted(required)}


def _map(keys, values, max_entries=md.MAX_ENTRIES):
    return {"type": "map", "keys": keys, "values": values, "maxEntries": max_entries}


def _list(items, min_items=0, max_items=md.MAX_ENTRIES):
    return {"type": "list", "items": items, "minItems": min_items, "maxItems": max_items}


NUMBER = {"type": "number"}
TEXT = _string(max_length=md.MAX_TEXT)
LONG_TEXT = _string()
CODEPOINT = _string("codepoint", 8)
GLYPH = _string("glyph-name", 64)
POINT = _list(NUMBER, 2, 2)
ANY = {"type": "any"}

SOURCE = _object({"path": _string("source-path", 512), "sha256": _string("sha256", 64),
                  "size": {"type": "integer", "minimum": 0, "maximum": 1 << 40},
                  "url": _string("url", 2048)}, ("path", "sha256", "size"))
DIAGNOSTIC = _object({"severity": {"type": "enum", "values": [WARNING]},
                      "code": _string("diagnostic-code", 64), "source": LONG_TEXT,
                      "pointer": _string("json-pointer"), "message": LONG_TEXT},
                     ("severity", "code", "source", "pointer", "message"))
_ENVELOPE = {
    "format": {"type": "const", "value": FORMAT},
    "formatVersion": _list({"type": "integer", "minimum": 0, "maximum": 1 << 16}, 2, 2),
    "kind": None,  # set per kind below
    "generator": TEXT,
    "smuflVersion": _string("smufl-version", 16),
}
_ENVELOPE_REQUIRED = ("format", "formatVersion", "kind", "generator", "smuflVersion", "sources",
                      "diagnostics")

CATALOG_SCHEMA = _object({
    **_ENVELOPE,
    "kind": {"type": "const", "value": "catalog"},
    "origin": _object({"repository": _string(max_length=2048), "tag": TEXT,
                       "commit": _string("commit", 40),
                       "license": _object({"id": TEXT, "attribution": LONG_TEXT}, ("id",))},
                      ("commit",)),
    "sources": _object({k: SOURCE for k in CATALOG_SOURCES}, CATALOG_SOURCES),
    "glyphnames": _map(GLYPH, _object({"codepoint": CODEPOINT, "alternateCodepoint": CODEPOINT,
                                       "description": LONG_TEXT}, ("codepoint", "description"))),
    "classes": _map(_string("group-name", 64), _list(GLYPH)),
    "ranges": _map(_string("group-name", 64),
                   _object({"range_start": CODEPOINT, "range_end": CODEPOINT,
                            "description": LONG_TEXT, "glyphs": _list(GLYPH)},
                           ("range_start", "range_end", "description", "glyphs"))),
    "diagnostics": _list(DIAGNOSTIC, 0, 1_000_000),
}, _ENVELOPE_REQUIRED + CATALOG_CONTENT)

_ANCHOR_MAP = _map(GLYPH, _map(_string("glyph-name", 64), POINT, md.MAX_ANCHORS))
FONT_SCHEMA = _object({
    **_ENVELOPE,
    "kind": {"type": "const", "value": "font"},
    "catalog": _object({k: _string("sha256", 64) for k in CATALOG_SOURCES}, CATALOG_SOURCES),
    "origin": _object({"repository": _string(max_length=2048), "commit": _string("commit", 40),
                       "license": _object({"id": TEXT, "file": _string("relative-path", 512)}, ("id",))}),
    "sources": _object({"metadata": SOURCE, "license": SOURCE}, ("metadata",)),
    "font": _object({"name": TEXT, "version": TEXT,
                     "versionType": {"type": "enum", "values": ["number", "string"]},
                     "designSize": {"type": "integer", "minimum": 1, "maximum": md.MAX_DESIGN_SIZE},
                     "sizeRange": _list({"type": "integer", "minimum": 1,
                                         "maximum": md.MAX_DESIGN_SIZE}, 2, 2),
                     "textFontFamily": _list(TEXT, 1, md.MAX_FONT_FAMILIES)},
                    ("name", "version", "versionType")),
    "engravingDefaults": _map(_string("field-name", 64), NUMBER, 256),
    "engravingExtensions": _map(_string("field-name", 64), NUMBER, 256),
    "fontGlyphs": _map(GLYPH, _object({"kind": {"type": "enum", "values": ["optional", "implicit"]},
                                       "codepoint": CODEPOINT, "description": LONG_TEXT,
                                       "classes": _list(_string("group-name", 64), 1, 256),
                                       "declaredAt": _string("json-pointer")},
                                      ("kind", "codepoint", "declaredAt"))),
    "glyphBBoxes": _map(GLYPH, _object({"bBoxSW": POINT, "bBoxNE": POINT}, ("bBoxSW", "bBoxNE"))),
    "glyphsWithAnchors": _ANCHOR_MAP,
    "anchorExtensions": _ANCHOR_MAP,
    "glyphAdvanceWidths": _map(GLYPH, NUMBER),
    "glyphsWithAlternates": _map(GLYPH, _object({"alternates": _list(
        _object({"name": GLYPH, "codepoint": CODEPOINT}, ("name", "codepoint")), 1)}, ("alternates",))),
    "ligatures": _map(GLYPH, _object({"codepoint": CODEPOINT,
                                      "componentGlyphs": _list(GLYPH, 2, md.MAX_COMPONENTS),
                                      "description": TEXT}, ("codepoint", "componentGlyphs"))),
    "sets": _map(_string("group-name", 64), _object({
        "type": TEXT, "description": TEXT,
        "glyphs": _list(_object({"name": GLYPH, "codepoint": CODEPOINT, "alternateFor": GLYPH,
                                 "description": TEXT}, ("name", "codepoint", "alternateFor")))},
        ("glyphs",))),
    "sourceKeys": _map(_string("field-name", 64), _map(GLYPH, _string(max_length=64))),
    "extensions": _map(_string(max_length=4096), ANY),
    "diagnostics": _list(DIAGNOSTIC, 0, 1_000_000),
}, _ENVELOPE_REQUIRED + ("catalog",) + FONT_CONTENT)

SCHEMAS = {"catalog": CATALOG_SCHEMA, "font": FONT_SCHEMA}


def schema_document() -> dict:
    """The machine-readable schema of this IR version (exported, never hand-copied)."""
    return {"format": FORMAT, "formatVersion": list(VERSION), "patterns": PATTERNS,
            "kinds": SCHEMAS,
            "rules": "Structural schema only. Semantic rules are those of the SMuFL "
                     "registry builder and metadata parser applied to the content sections; "
                     "a document must be in normal form (see 02.03-ir.md)."}


# --------------------------------------------------------------------------- model

@dataclass(frozen=True)
class Source:
    id: str
    path: str
    sha256: str
    size: int
    url: str | None = None

    def as_dict(self):
        out = {"path": self.path, "sha256": self.sha256, "size": self.size}
        if self.url is not None:
            out["url"] = self.url
        return out


@dataclass(frozen=True)
class Provenance:
    """Where an IR value comes from: a JSON Pointer inside a hashed source file.

    ``how``: ``copied`` (as in the source), ``converted`` (same value, other
    representation, e.g. a numeric fontVersion kept as its spelling),
    ``resolved`` (a ``U+XXXX`` key resolved to a glyph name) or ``inferred``
    (an implicit font glyph, declared only by a reference).
    """
    source: Source
    pointer: str
    how: str


@dataclass
class CatalogIR:
    registry: reg.Registry
    sources: dict                     # id -> Source
    origin: dict | None = None        # repository, tag, commit, license
    diagnostics: tuple = ()           # warnings of the build (errors forbid an IR)
    generator: str = GENERATOR

    @property
    def smufl_version(self):
        return self.registry.smufl_version

    def binding(self) -> dict:
        """What a font IR records to name this catalog: the input hashes."""
        return {k: self.sources[k].sha256 for k in CATALOG_SOURCES}

    def provenance(self, section, name, item=None) -> Provenance | None:
        """Provenance of ``glyphnames/<glyph>[/<field>]``, ``classes/<class>`` or
        ``ranges/<range>``; None when absent (an absent field is not zero)."""
        r = self.registry
        if section == "glyphnames":
            glyph = r.glyph(name)
            if glyph is None:
                return None
            if item == "alternateCodepoint" and glyph.alternate_codepoint is None:
                return None
            if item not in (None, "codepoint", "alternateCodepoint", "description"):
                return None
        elif section == "classes":
            if name not in r.classes or (item is not None and item not in r.classes[name]):
                return None
            if item is not None:
                item = self._class_member_index(name, r.classes[name].index(item))
        elif section == "ranges":
            if name not in r.ranges or item is not None:
                return None
        else:
            raise ValueError(f"unknown catalog section {section!r}")
        parts = (name,) if item is None else (name, item)
        return Provenance(self.sources[section], pointer(*parts), "copied")

    def _class_member_index(self, class_name, kept_index):
        """Index in ``classes.json`` of the ``kept_index``-th kept member: repeated
        members were dropped with a ``duplicate-class-member`` warning, whose
        pointers (recorded in the IR) give the source indices that were skipped."""
        prefix = pointer(class_name) + "/"
        skipped = sorted(int(d.pointer[len(prefix):]) for d in self.diagnostics
                         if d.code == "duplicate-class-member" and d.source == self.sources["classes"].path
                         and d.pointer.startswith(prefix) and d.pointer[len(prefix):].isdigit())
        index = kept_index
        for s in skipped:
            if s <= index:
                index += 1
        return index


@dataclass
class FontIR:
    metadata: md.FontMetadata
    catalog: dict                     # glyphnames/classes/ranges -> sha256
    sources: dict                     # "metadata" (and "license") -> Source
    origin: dict | None = None
    diagnostics: tuple = ()
    generator: str = GENERATOR

    def provenance(self, section, name=None, item=None) -> Provenance | None:
        """Provenance of one IR value; None when the value is absent.

        ``section`` is an IR section (``glyphBBoxes``, ``engravingDefaults``,
        ``fontGlyphs`` …) or ``font`` with ``name`` = ``name``/``version``/
        ``designSize``/``sizeRange``/``textFontFamily``. ``item`` selects an
        anchor in ``glyphsWithAnchors``/``anchorExtensions``.
        """
        m, src = self.metadata, self.sources["metadata"]
        if section == "font":
            where = {"name": ("/fontName", m.font_name),
                     "version": ("/fontVersion", m.font_version),
                     "designSize": ("/designSize", m.design_size),
                     "sizeRange": ("/sizeRange", m.size_range),
                     "textFontFamily": ("/engravingDefaults/textFontFamily", m.text_font_family)}.get(name)
            if where is None or where[1] is None:
                return None
            how = "converted" if name == "version" and m.font_version_was_number else "copied"
            return Provenance(src, where[0], how)
        if section in ("engravingDefaults", "engravingExtensions"):
            table = m.engraving_defaults if section == "engravingDefaults" else m.engraving_extensions
            return Provenance(src, pointer("engravingDefaults", name), "copied") if name in table else None
        if section == "fontGlyphs":
            kind = m.glyphs.kind(name)
            if kind is None:
                return None
            return Provenance(src, m.glyphs.declared_at[name], "inferred" if kind == "implicit" else "copied")
        if section in ("ligatures", "sets"):
            table = m.ligatures if section == "ligatures" else m.sets
            return Provenance(src, pointer(section, name), "copied") if name in table else None
        if section == "extensions":
            return Provenance(src, pointer(name), "copied") if name in m.extensions else None
        tables = {"glyphBBoxes": m.bboxes, "glyphsWithAnchors": m.anchors,
                  "anchorExtensions": m.anchor_extensions, "glyphAdvanceWidths": m.advance_widths,
                  "glyphsWithAlternates": m.alternates}
        if section not in tables:
            raise ValueError(f"unknown font section {section!r}")
        value = tables[section].get(name)
        if value is None or (item is not None and item not in value):
            return None
        source_section = "glyphsWithAnchors" if section == "anchorExtensions" else section
        key = m.source_keys.get(source_section, {}).get(name, name)
        parts = (source_section, key) if item is None else (source_section, key, item)
        return Provenance(src, pointer(*parts), "resolved" if key != name else "copied")


# --------------------------------------------------------------------------- serialisation

def dumps(document: dict) -> bytes:
    """Canonical bytes of an IR document."""
    text = json.dumps(document, ensure_ascii=True, sort_keys=True, indent=1, allow_nan=False)
    return (text + "\n").encode("ascii")


def _envelope(kind, ir):
    return {"format": FORMAT, "formatVersion": list(VERSION), "kind": kind, "generator": ir.generator,
            "sources": {k: s.as_dict() for k, s in ir.sources.items()},
            "diagnostics": [d.as_dict() for d in sorted(ir.diagnostics, key=_diag_key)]}


def catalog_document(ir: CatalogIR) -> dict:
    r = ir.registry
    doc = _envelope("catalog", ir)
    doc["smuflVersion"] = r.smufl_version
    if ir.origin is not None:
        doc["origin"] = ir.origin
    glyphnames = {}
    for g in r.glyphs.values():
        entry = {"codepoint": cp.format_(g.codepoint), "description": g.description}
        if g.alternate_codepoint is not None:
            entry["alternateCodepoint"] = cp.format_(g.alternate_codepoint)
        glyphnames[g.name] = entry
    doc["glyphnames"] = glyphnames
    doc["classes"] = {name: list(members) for name, members in r.classes.items()}
    doc["ranges"] = {x.name: {"range_start": cp.format_(x.start), "range_end": cp.format_(x.end),
                              "description": x.description, "glyphs": list(x.glyphs)}
                     for x in r.ranges.values()}
    return doc


def font_document(ir: FontIR) -> dict:
    m = ir.metadata
    doc = _envelope("font", ir)
    doc["smuflVersion"] = m.smufl_version
    doc["catalog"] = dict(ir.catalog)
    if ir.origin is not None:
        doc["origin"] = ir.origin
    font = {"name": m.font_name, "version": m.font_version,
            "versionType": "number" if m.font_version_was_number else "string"}
    if m.design_size is not None:
        font["designSize"] = m.design_size
    if m.size_range is not None:
        font["sizeRange"] = list(m.size_range)
    if m.text_font_family is not None:
        font["textFontFamily"] = list(m.text_font_family)
    doc["font"] = font
    doc["engravingDefaults"] = dict(m.engraving_defaults)
    doc["engravingExtensions"] = dict(m.engraving_extensions)
    glyphs = {}
    for kind, table in (("optional", m.glyphs.optional), ("implicit", m.glyphs.implicit)):
        for name, g in table.items():
            entry = {"kind": kind, "codepoint": cp.format_(g.codepoint),
                     "declaredAt": m.glyphs.declared_at[name]}
            if g.description is not None:
                entry["description"] = g.description
            if g.classes:
                entry["classes"] = list(g.classes)
            glyphs[name] = entry
    doc["fontGlyphs"] = glyphs
    doc["glyphBBoxes"] = {n: {"bBoxSW": list(b.sw), "bBoxNE": list(b.ne)} for n, b in m.bboxes.items()}
    doc["glyphsWithAnchors"] = {n: {a: list(p) for a, p in t.items()} for n, t in m.anchors.items()}
    doc["anchorExtensions"] = {n: {a: list(p) for a, p in t.items()} for n, t in m.anchor_extensions.items()}
    doc["glyphAdvanceWidths"] = dict(m.advance_widths)
    doc["glyphsWithAlternates"] = {
        n: {"alternates": [{"name": a.name, "codepoint": cp.format_(a.codepoint)} for a in alts]}
        for n, alts in m.alternates.items()}
    ligatures = {}
    for n, lig in m.ligatures.items():
        entry = {"codepoint": cp.format_(lig.codepoint), "componentGlyphs": list(lig.components)}
        if lig.description is not None:
            entry["description"] = lig.description
        ligatures[n] = entry
    doc["ligatures"] = ligatures
    sets = {}
    for n, s in m.sets.items():
        entry = {"glyphs": []}
        if s.type is not None:
            entry["type"] = s.type
        if s.description is not None:
            entry["description"] = s.description
        for g in s.glyphs:
            item = {"name": g.name, "codepoint": cp.format_(g.codepoint), "alternateFor": g.alternate_for}
            if g.description is not None:
                item["description"] = g.description
            entry["glyphs"].append(item)
        sets[n] = entry
    doc["sets"] = sets
    doc["sourceKeys"] = {section: dict(keys) for section, keys in m.source_keys.items()}
    doc["extensions"] = dict(m.extensions)
    return doc


def serialize(ir) -> bytes:
    if isinstance(ir, CatalogIR):
        return dumps(catalog_document(ir))
    if isinstance(ir, FontIR):
        return dumps(font_document(ir))
    raise TypeError(f"not an IR: {type(ir).__name__}")


def serialize_checked(ir, catalog=None) -> bytes:
    """Serialise and read back with this reader; raise :class:`DataError` if the
    result would not be accepted (IR limits are stricter than some input limits,
    e.g. at most 256 engraving defaults), so that no unreadable IR is ever written."""
    data = serialize(ir)
    result = read(data, "generated IR", catalog)   # a catalog IR ignores ``catalog``
    if not result.ok:
        raise DataError(result.diagnostics.errors)
    return data


def _diag_key(d):
    return (d.source, d.pointer, d.code, d.severity, d.message)


# --------------------------------------------------------------------------- construction

def make_catalog(registry, diagnostics, manifest) -> CatalogIR:
    """Catalog IR from a verified ``smufl-spec`` manifest (see build.load_registry)."""
    diagnostics = list(diagnostics)
    if any(d.severity != WARNING for d in diagnostics):
        raise DataError([d for d in diagnostics if d.severity != WARNING])
    sources = {e.id: Source(e.id, e.path, e.sha256, e.size, e.url)
               for e in manifest.files if e.id in CATALOG_SOURCES}
    data = manifest.data
    origin = {"commit": data["source"]["commit"]}
    for key in ("repository", "tag"):
        if isinstance(data["source"].get(key), str):
            origin[key] = data["source"][key]
    lic = data.get("license", {})
    origin["license"] = {k: lic[k] for k in ("id", "attribution") if isinstance(lic.get(k), str)}
    return CatalogIR(registry, sources, origin, tuple(sorted(diagnostics, key=_diag_key)))


def make_font(result: md.Result, catalog: CatalogIR, source: Source, origin=None,
              license_source: Source | None = None) -> FontIR:
    """Font IR from a parser result; refuse metadata that is not ``ok`` (never partial use)."""
    if not result.ok:
        errors = [d for d in result.diagnostics if d.severity != WARNING]
        raise DataError(errors or [Diagnostic("error", "unusable-metadata", source.path, "",
                                              "metadata could not be parsed")])
    if result.metadata.smufl_version != catalog.smufl_version:
        raise ValueError("metadata parsed against another SMuFL version than the catalog")
    sources = {"metadata": source}
    if license_source is not None:
        sources["license"] = license_source
    return FontIR(result.metadata, catalog.binding(), sources, origin,
                  tuple(sorted(result.diagnostics, key=_diag_key)))


# --------------------------------------------------------------------------- reading

@dataclass
class ReadResult:
    ir: CatalogIR | FontIR | None
    diagnostics: Diagnostics = field(default_factory=Diagnostics)
    migrated_from: tuple | None = None

    @property
    def ok(self):
        return self.ir is not None and not self.diagnostics.errors


def read(data: bytes, source: str, catalog: CatalogIR | None = None, limits=LIMITS) -> ReadResult:
    """Read and validate an IR document (or a migratable older format). Never raises
    for bad data. A ``font`` document needs the ``catalog`` it is bound to."""
    diags = Diagnostics()
    try:
        doc, found = safejson.loads(bytes(data), source, limits)
    except DataError as exc:
        diags.extend(exc.diagnostics)
        return ReadResult(None, diags)
    diags.extend(found)
    if diags.errors:
        return ReadResult(None, diags)
    return read_document(doc, source, catalog, diags)


def read_document(doc, source, catalog=None, diags=None) -> ReadResult:
    diags = diags if diags is not None else Diagnostics()
    doc, origin_format = migrate(doc, source, diags)
    if doc is None:
        return ReadResult(None, diags)
    version = doc.get("formatVersion")
    lenient = version[1] > VERSION[1]
    if lenient:
        diags.warning("newer-minor-version", source, "/formatVersion",
                      f"IR {version[0]}.{version[1]} is newer than {VERSION[0]}.{VERSION[1]}; "
                      "unknown fields are ignored")
    kind = doc.get("kind")
    schema = SCHEMAS.get(kind) if isinstance(kind, str) else None
    if schema is None:
        diags.error("ir-field", source, "/kind", f"unknown IR kind {str(kind)[:32]!r}")
        return ReadResult(None, diags)
    checker = _Checker(source, diags, lenient)
    doc = checker.check(doc, schema, ())
    if diags.errors:
        return ReadResult(None, diags)
    try:
        ir = _read_catalog(doc, source, diags) if kind == "catalog" else \
            _read_font(doc, source, catalog, diags)
    except (ValueError, KeyError, TypeError) as exc:  # defensive: report, never crash
        diags.error("ir-invalid", source, "", f"{type(exc).__name__}: {exc}"[:200])
        ir = None
    if ir is None or diags.errors:
        return ReadResult(None, diags, origin_format)
    return ReadResult(ir, diags, origin_format)


class _Checker:
    """Interpreter of the structural schema; returns the value with unknown
    fields removed (lenient mode) or reports them as errors (strict mode)."""

    def __init__(self, source, diags, lenient):
        self.source, self.diags, self.lenient = source, diags, lenient

    def fail(self, path, message, code="ir-field"):
        self.diags.error(code, self.source, pointer(*path), message)

    def string(self, value, schema, path):
        if not isinstance(value, str):
            self.fail(path, "must be a string")
            return False
        if len(value) > schema["maxLength"]:
            self.fail(path, f"longer than {schema['maxLength']} characters")
            return False
        pattern = schema.get("pattern")
        if pattern and not _COMPILED[pattern].fullmatch(value):
            self.fail(path, f"{value[:64]!r} does not match {pattern}")
            return False
        return True

    def check(self, value, schema, path):
        t = schema["type"]
        if t == "any":
            return value
        if t == "const":
            if value != schema["value"] or isinstance(value, bool):
                self.fail(path, f"must be {schema['value']!r}")
            return value
        if t == "enum":
            if not isinstance(value, str) or value not in schema["values"]:
                self.fail(path, f"must be one of {', '.join(schema['values'])}")
            return value
        if t == "string":
            self.string(value, schema, path)
            return value
        if t == "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                self.fail(path, "must be a finite number")
            return value
        if t == "integer":
            if isinstance(value, bool) or not isinstance(value, int) \
                    or not schema["minimum"] <= value <= schema["maximum"]:
                self.fail(path, f"must be an integer in {schema['minimum']}..{schema['maximum']}")
            return value
        if t == "list":
            if not isinstance(value, list):
                self.fail(path, "must be a list")
                return value
            if not schema["minItems"] <= len(value) <= schema["maxItems"]:
                self.fail(path, f"must have {schema['minItems']}..{schema['maxItems']} items")
                return value
            return [self.check(v, schema["items"], path + (i,)) for i, v in enumerate(value)]
        if t == "map":
            if not isinstance(value, dict):
                self.fail(path, "must be an object")
                return value
            if len(value) > schema["maxEntries"]:
                self.fail(path, f"more than {schema['maxEntries']} entries")
                return value
            out = {}
            for key, item in value.items():
                if self.string(key, schema["keys"], path + (key,)):
                    out[key] = self.check(item, schema["values"], path + (key,))
            return out
        if t == "object":
            if not isinstance(value, dict):
                self.fail(path, "must be an object")
                return value
            for key in schema["required"]:
                if key not in value:
                    self.fail(path + (key,), "missing required field", "ir-missing-field")
            out = {}
            for key, item in value.items():
                sub = schema["fields"].get(key)
                if sub is None:
                    if self.lenient:
                        self.diags.warning("unknown-ir-field", self.source, pointer(*path, key),
                                           "field of a newer minor version; ignored")
                    else:
                        self.fail(path + (key,), "unknown field", "unknown-ir-field")
                    continue
                out[key] = self.check(item, sub, path + (key,))
            return out
        raise AssertionError(t)


def _sources(doc):
    return {k: Source(k, v["path"], v["sha256"], v["size"], v.get("url")) for k, v in doc["sources"].items()}


def _diagnostics(doc):
    return tuple(sorted((Diagnostic(d["severity"], d["code"], d["source"], d["pointer"], d["message"])
                         for d in doc["diagnostics"]), key=_diag_key))


def _relay(found, source, diags, prefix):
    """Report errors of the rebuilt content against the IR (warnings were recorded at build time)."""
    for d in found:
        if d.severity != WARNING:
            diags.error(d.code, source, prefix + d.pointer, f"{d.source}: {d.message}")


def _normal_form(doc, rebuilt, sections, source, diags):
    for section in sections:
        if doc.get(section) != rebuilt.get(section):
            diags.error("ir-not-normalized", source, pointer(section),
                        "content changes when read and written again (entry dropped, "
                        "reinterpreted or not in normal form)")


def _read_catalog(doc, source, diags):
    sources = _sources(doc)
    registry, found = reg.build(doc["glyphnames"], doc["classes"], doc["ranges"], doc["smuflVersion"],
                                tuple(sources[k].path for k in CATALOG_SOURCES))
    _relay(found, source, diags, "")
    ir = CatalogIR(registry, sources, doc.get("origin"), _diagnostics(doc), doc["generator"])
    _normal_form(doc, catalog_document(ir), CATALOG_CONTENT, source, diags)
    return ir


def _version_value(font, source, diags):
    """The JSON value a numeric fontVersion had, from its recorded spelling."""
    text = font["version"]
    if font["versionType"] == "string":
        return text
    try:
        value = int(text) if re.fullmatch(r"-?[0-9]+", text) else float(text)
    except ValueError:
        value = None
    if value is None or not math.isfinite(value) or repr(value) != text:
        diags.error("ir-field", source, "/font/version", f"{text[:32]!r} is not the spelling of a JSON number")
        return None
    return value


def smufl_metadata(doc, source="ir", diags=None) -> dict | None:
    """Rebuild the SMuFL font-metadata document that the content of a font IR stands for."""
    diags = diags if diags is not None else Diagnostics()
    font = doc["font"]
    version = _version_value(font, source, diags)
    if version is None:
        return None
    out = {}
    for key, value in doc["extensions"].items():
        if key in md.SCHEMAS[doc["smuflVersion"]].sections or key in ("fontName", "fontVersion"):
            diags.error("ir-field", source, pointer("extensions", key), "extension shadows a SMuFL field")
            return None
        out[key] = value
    out["fontName"] = font["name"]
    out["fontVersion"] = version
    for key in ("designSize", "sizeRange"):
        if key in font:
            out[key] = font[key]
    engraving = dict(doc["engravingExtensions"])
    engraving.update(doc["engravingDefaults"])
    if "textFontFamily" in font:
        engraving["textFontFamily"] = font["textFontFamily"]
    if engraving:
        out["engravingDefaults"] = engraving
    optional = {}
    for name, g in doc["fontGlyphs"].items():
        if g["kind"] == "optional":
            optional[name] = {k: g[k] for k in ("codepoint", "description", "classes") if k in g}
    if optional:
        out["optionalGlyphs"] = optional
    keys = doc["sourceKeys"]
    anchors = {}
    for table in ("glyphsWithAnchors", "anchorExtensions"):
        for name, values in doc[table].items():
            anchors.setdefault(name, {}).update(values)
    sections = {"glyphBBoxes": doc["glyphBBoxes"], "glyphsWithAnchors": anchors,
                "glyphAdvanceWidths": doc["glyphAdvanceWidths"],
                "glyphsWithAlternates": doc["glyphsWithAlternates"]}
    for section, table in sections.items():
        if table:
            rename = keys.get(section, {})
            out[section] = {rename.get(name, name): value for name, value in table.items()}
    for section in ("ligatures", "sets"):
        if doc[section]:
            out[section] = doc[section]
    return out


def _read_font(doc, source, catalog, diags):
    if catalog is None:
        diags.error("catalog-required", source, "/catalog", "a font IR is read against its catalog")
        return None
    if doc["smuflVersion"] != catalog.smufl_version or doc["catalog"] != catalog.binding():
        diags.error("catalog-mismatch", source, "/catalog",
                    f"bound to another catalog than SMuFL {catalog.smufl_version} "
                    f"({', '.join(f'{k} {v[:12]}' for k, v in catalog.binding().items())})")
        return None
    sources = _sources(doc)
    rebuilt = smufl_metadata(doc, source, diags)
    if rebuilt is None:
        return None
    found = Diagnostics()
    result = md.parse_document(rebuilt, sources["metadata"].path, catalog.registry, found)
    _relay(found, source, diags, "#smufl")
    if result.metadata is None:
        return None
    # declaredAt is provenance into the original file; the rebuilt document has
    # other indices (entries excluded at build time are not in the IR).
    declared = result.metadata.glyphs.declared_at
    for name, entry in doc["fontGlyphs"].items():
        if name in declared:
            declared[name] = entry["declaredAt"]
    ir = FontIR(result.metadata, dict(doc["catalog"]), sources, doc.get("origin"), _diagnostics(doc),
                doc["generator"])
    _normal_form(doc, font_document(ir), FONT_CONTENT, source, diags)
    return ir


# --------------------------------------------------------------------------- migrations

def _from_registry_draft_0(doc, source, diags):
    """``smufl-registry-draft`` 0 (build output of 02.01–02.02) -> catalog IR 1.0.

    Lossless for the registry. Not recoverable from the draft: download URLs and
    licence of the inputs (absent), the source order of range members (rebuilt
    in codepoint order, which is the order of SMuFL 1.4).
    """
    try:
        inputs = doc["source"]["inputs"]
        glyphs = doc["glyphs"]
        glyphnames, members = {}, {}
        for g in glyphs:
            entry = {"codepoint": g["codepoint"], "description": g["description"]}
            if "alternateCodepoint" in g:
                entry["alternateCodepoint"] = g["alternateCodepoint"]
            glyphnames[g["name"]] = entry
            if g.get("range") is not None:
                members.setdefault(g["range"], []).append((cp.parse(g["codepoint"]), g["name"]))
        ranges = {r["name"]: {"range_start": r["start"], "range_end": r["end"],
                              "description": r["description"],
                              "glyphs": [n for _, n in sorted(members.get(r["name"], ()))]}
                  for r in doc["ranges"]}
        out = {"format": FORMAT, "formatVersion": [1, 0], "kind": "catalog", "generator": doc["generator"],
               "smuflVersion": doc["smuflVersion"], "origin": {"commit": doc["source"]["commit"]},
               "sources": {k: {f: inputs[k][f] for f in ("path", "sha256", "size")} for k in CATALOG_SOURCES},
               "glyphnames": glyphnames, "classes": doc["classes"], "ranges": ranges,
               "diagnostics": doc["diagnostics"]}
    except (KeyError, TypeError, AttributeError, cp.CodepointError) as exc:
        diags.error("migration-failed", source, "", f"not a valid smufl-registry-draft 0: {exc!r}"[:200])
        return None
    for d in out["diagnostics"] if isinstance(out["diagnostics"], list) else ():
        if isinstance(d, dict) and d.get("severity") == "error":
            diags.error("migration-failed", source, "/diagnostics", "draft records errors")
            return None
    return out


# (format, version) -> (function, target): applied in a chain until the current
# version is reached. A new incompatible IR version adds an entry here (and an ADR).
MIGRATIONS = {
    ("smufl-registry-draft", 0): (_from_registry_draft_0, (FORMAT, (1, 0))),
}


def _version_of(doc):
    if not isinstance(doc, dict):
        return None, None
    fmt = doc.get("format")
    if fmt == FORMAT:
        v = doc.get("formatVersion")
        if isinstance(v, list) and len(v) == 2 and all(isinstance(x, int) and not isinstance(x, bool)
                                                       for x in v):
            return fmt, tuple(v)
        return fmt, None
    v = doc.get("formatVersion")
    return fmt, v if isinstance(v, int) and not isinstance(v, bool) else None


def migrate(doc, source, diags):
    """Bring ``doc`` to IR ``VERSION[0]``; return ``(doc, original (format, version))``
    or ``(None, …)`` with an error. A newer minor of the current major is returned as is."""
    fmt, version = _version_of(doc)
    original = (fmt, version)
    for _ in range(len(MIGRATIONS) + 1):
        if fmt == FORMAT and version is not None and version[0] == VERSION[0]:
            if original != (fmt, version):
                diags.warning("migrated", source, "",
                              f"read as {FORMAT} {VERSION[0]}.{VERSION[1]} from {original[0]} {original[1]}")
            return doc, original
        step = MIGRATIONS.get((fmt, version))
        if step is None:
            break
        doc = step[0](doc, source, diags)
        if doc is None:
            return None, original
        fmt, version = step[1]
    if fmt == FORMAT and version is not None:
        diags.error("unsupported-format-version", source, "/formatVersion",
                    f"IR major version {version[0]} is not supported (this reader: {VERSION[0]})")
    else:
        diags.error("unsupported-format", source, "/format",
                    f"not a {FORMAT} document nor a migratable format ({str(fmt)[:32]!r} {version!r})")
    return None, original
