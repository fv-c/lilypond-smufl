"""SMuFL profile, format 1: schema, validation and generation (GATE-04).

A profile is what LilyPond reads about one font file and its metadata: identity, engraving
defaults and, for every standard glyph the font can print, its codepoint, advance, ink box
and anchors, in staff spaces. It is plain data in the restricted grammar of :mod:`.sexpr`,
never evaluated.

The format is defined once, as data, by ``adapter/ly/smufl/profile-schema-1.scm``. This module
interprets that schema; ``adapter/ly/smufl/profile.scm`` interprets the same file in Scheme,
with the same rules, the same error codes and the same order of checks, so that a profile is
accepted or refused alike by the core, the adapter and (through Guile) the native provider.

Validation, in order (the first problem is the error, ``where`` is a path of keys):

1. the datum is a list headed ``smufl-profile``, else ``wrong-root``;
2. its first ``(format MAJOR MINOR)`` field exists (``missing-field``), holds two integers
   (``wrong-type``) and its major is the schema's (``unknown-format``). A minor above the
   schema's makes records and enumerated entries *open*: unknown fields and keys are skipped,
   and only them; with a minor at or below the schema's they are errors;
3. records: each element is a field ``(KEY value ...)`` (``not-a-field``), no key twice
   (``duplicate-field``), no unknown key (``unknown-field``); then the field; then the
   required keys missing, in schema order (``missing-field``);
4. a field or an entry: the number of values (``wrong-arity``), each value in order
   (``wrong-type``, ``out-of-range``, ``bad-value``), the declared orderings
   (``out-of-order``), then the rest: fields of a record, or entries (``too-many-entries``;
   each a list headed by a symbol, ``not-an-entry``; key valid, ``unknown-entry`` or
   ``bad-value``; no key twice, ``duplicate-entry``; then as a field).

Generation follows ADR-0008: measures come from the font file (advance and exact ink),
anchors and engraving defaults from the metadata. A glyph is in the profile when it is in the
SMuFL catalog and the font can print it (:meth:`.fontview.FontView.problem` is ``None``), the
same test as the coverage reports of 03.03.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import __version__, sexpr, units
from .diagnostics import DataError, Diagnostic, ERROR
from .sexpr import Symbol

ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMA = ROOT / "adapter" / "ly" / "smufl" / "profile-schema-1.scm"
# Head of a schema file -> head of the data it describes. The mapping of the adapter
# (:mod:`.adaptermap`) has its own schema in the same language.
ROOTS = {"smufl-profile-schema": "smufl-profile", "smufl-mapping-schema": "smufl-mapping",
         "smufl-outlines-schema": "smufl-outlines",      # :mod:`.outlinefile`
         "smufl-engraving-schema": "smufl-engraving",    # :mod:`.adapterengraving`
         "smufl-variants-schema": "smufl-variants",      # :mod:`.variantsfile`
         "smufl-glyphnames-schema": "smufl-glyphnames"}  # :mod:`.namesfile`
GENERATOR = f"smufl_core {__version__}"
HEADER = "; SMuFL profile, format 1 (adapter/ly/smufl/profile-schema-1.scm). Plain data, never evaluated.\n"


class Invalid(Exception):
    """A profile that the schema refuses: ``code`` and ``where`` (keys joined by ``/``)."""

    def __init__(self, code, where, message=""):
        super().__init__(code, where, message)
        self.code, self.where, self.message = code, where, message


# --------------------------------------------------------------------------- schema

@dataclass(frozen=True)
class Field:
    key: str
    required: bool
    args: tuple                     # value types, as lists of the schema
    rest: tuple | None              # ("fields", record) | ("entries", entry, max)
    ordered: tuple                  # (i, j): value i <= value j


@dataclass(frozen=True)
class Schema:
    major: int
    minor: int
    limits: sexpr.Limits
    patterns: dict                  # name -> (chars or None for any, min, max)
    enums: dict                     # name -> frozenset of names
    records: dict                   # name -> tuple of Field
    entries: dict                   # name -> (key type, Field)
    root: str                       # head of the datum, and the record of its fields


def _table(items):
    return {str(item[0]): item[1:] for item in items}


def _field(spec, key=None) -> Field:
    head = list(spec)
    if key is None:
        key, required, clauses = str(head[0]), head[1] == "required", head[2:]
    else:
        required, clauses = True, head
    args, rest, ordered = (), None, []
    for clause in clauses:
        name = clause[0]
        if name == "args":
            args = tuple(clause[1:])
        elif name == "rest":
            rest = tuple(clause[1:])
        elif name == "ordered":
            ordered.append((clause[1], clause[2]))
    return Field(key, required, args, rest, tuple(ordered))


def load_schema(path=SCHEMA) -> Schema:
    """The schema file, read with :data:`.sexpr.SCHEMA_LIMITS` (it is trusted data)."""
    datum = sexpr.read_file(path, sexpr.SCHEMA_LIMITS)
    if not (isinstance(datum, list) and datum and isinstance(datum[0], Symbol)
            and datum[0] in ROOTS):
        raise ValueError(f"{path}: not a schema")
    parts = _table(datum[1:])
    major, minor = parts["format"]
    limits = sexpr.Limits.from_schema({str(k): v[0] for k, *v in parts["limits"]})
    patterns = {}
    for name, *clauses in parts["patterns"]:
        found = _table(clauses)
        chars = found["chars"][0]
        patterns[str(name)] = (None if chars == "any" and isinstance(chars, Symbol) else frozenset(chars),
                               found["length"][0], found["length"][1])
    enums = {str(name): frozenset(map(str, values)) for name, *values in parts["enums"]}
    records = {str(name): tuple(_field(f) for f in fields) for name, *fields in parts["records"]}
    entries = {}
    for name, *clauses in parts["entries"]:
        key = _table(clauses)["key"][0]
        entries[str(name)] = (key, _field([c for c in clauses if c[0] != "key"], key=str(name)))
    return Schema(major, minor, limits, patterns, enums, records, entries, ROOTS[datum[0]])


# --------------------------------------------------------------------------- validation

def _join(path, key):
    return f"{path}/{key}" if path else str(key)


def _is_integer(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _is_number(v):
    return _is_integer(v) or isinstance(v, float)


def _string_like(v, kind, schema, pattern, where):
    chars, low, high = schema.patterns[pattern]
    if not low <= len(v) <= high:
        raise Invalid("out-of-range", where, f"length {len(v)} outside {low}..{high}")
    if chars is not None and any(ch not in chars for ch in v):
        raise Invalid("bad-value", where, f"{kind} {v!r} has characters outside {pattern}")


def check_value(v, kind, schema: Schema, where):
    name = kind[0]
    if name == "integer":
        if not _is_integer(v):
            raise Invalid("wrong-type", where, "an integer is required")
        if not kind[1] <= v <= kind[2]:
            raise Invalid("out-of-range", where, f"{v} outside {kind[1]}..{kind[2]}")
    elif name == "integer-in":
        if not _is_integer(v):
            raise Invalid("wrong-type", where, "an integer is required")
        if not any(low <= v <= high for low, high in kind[1:]):
            raise Invalid("out-of-range", where, f"{v} outside the allowed ranges")
    elif name == "real":
        if not _is_number(v):
            raise Invalid("wrong-type", where, "a number is required")
        if not kind[1] <= v <= kind[2]:
            raise Invalid("out-of-range", where, f"{v} outside {kind[1]}..{kind[2]}")
    elif name == "string":
        if type(v) is not str:
            raise Invalid("wrong-type", where, "a string is required")
        _string_like(v, "string", schema, str(kind[1]), where)
    elif name == "symbol":
        if not isinstance(v, Symbol):
            raise Invalid("wrong-type", where, "a symbol is required")
        _string_like(v, "symbol", schema, str(kind[1]), where)
    elif name == "symbol-of":
        if not isinstance(v, Symbol):
            raise Invalid("wrong-type", where, "a symbol is required")
        if v not in schema.enums[str(kind[1])]:
            raise Invalid("bad-value", where, f"{v} is not one of {kind[1]}")
    else:                                               # a defect of the schema, not of the profile
        raise ValueError(f"unknown type {name} in the schema")


def _record(items, fields, schema, path, open_):
    seen = set()
    by_key = {f.key: f for f in fields}
    for item in items:
        if not (isinstance(item, list) and item and isinstance(item[0], Symbol)):
            raise Invalid("not-a-field", path, "a field is a list headed by a symbol")
        key = str(item[0])
        where = _join(path, key)
        if key in seen:
            raise Invalid("duplicate-field", where, "field given twice")
        seen.add(key)
        spec = by_key.get(key)
        if spec is None:
            if open_:
                continue
            raise Invalid("unknown-field", where, "field not in the format")
        _field_values(item[1:], spec, schema, where, open_)
    for spec in fields:
        if spec.required and spec.key not in seen:
            raise Invalid("missing-field", _join(path, spec.key), "required field absent")


def _field_values(values, spec: Field, schema, where, open_):
    count = len(spec.args)
    if (len(values) != count) if spec.rest is None else (len(values) < count):
        raise Invalid("wrong-arity", where, f"{len(values)} values for {count}")
    for value, kind in zip(values, spec.args):
        check_value(value, kind, schema, where)
    for i, j in spec.ordered:
        if values[i] > values[j]:
            raise Invalid("out-of-order", where, f"value {i} above value {j}")
    if spec.rest is None:
        return
    rest = values[count:]
    if spec.rest[0] == "fields":
        _record(rest, schema.records[str(spec.rest[1])], schema, where, open_)
        return
    key_type, entry = schema.entries[str(spec.rest[1])]
    if len(rest) > spec.rest[2]:
        raise Invalid("too-many-entries", where, f"more than {spec.rest[2]} entries")
    seen = set()
    keyed_by_string = key_type[0] == "string"
    for item in rest:
        if not (isinstance(item, list) and item
                and (type(item[0]) is str if keyed_by_string else isinstance(item[0], Symbol))):
            raise Invalid("not-an-entry", where, "an entry is a list headed by its key")
        key = str(item[0])
        at = _join(where, key)
        if key_type[0] == "symbol-of":
            if key not in schema.enums[str(key_type[1])]:
                if open_:
                    continue
                raise Invalid("unknown-entry", at, f"{key} is not one of {key_type[1]}")
        else:
            try:
                check_value(item[0], key_type, schema, at)
            except Invalid as exc:
                raise Invalid("bad-value", at, exc.message) from None
        if key in seen:
            raise Invalid("duplicate-entry", at, "entry given twice")
        seen.add(key)
        _field_values(item[1:], entry, schema, at, open_)


def validate(datum, schema: Schema):
    """Raise :class:`Invalid` at the first problem; return the format ``(major, minor)``."""
    if not (isinstance(datum, list) and datum and datum[0] == schema.root
            and isinstance(datum[0], Symbol)):
        raise Invalid("wrong-root", "", f"not a {schema.root} list")
    found = next((x for x in datum[1:] if isinstance(x, list) and x and x[0] == "format"
                  and isinstance(x[0], Symbol)), None)
    if found is None:
        raise Invalid("missing-field", "format", "required field absent")
    if len(found) != 3 or not all(_is_integer(v) and v >= 0 for v in found[1:]):
        raise Invalid("wrong-type", "format", "format is two non-negative integers")
    major, minor = found[1], found[2]
    if major != schema.major:
        raise Invalid("unknown-format", "format", f"format {major}, this reader knows {schema.major}")
    _record(datum[1:], schema.records[schema.root], schema, "", minor > schema.minor)
    return major, minor


def check(data: bytes, schema: Schema):
    """``None`` for a valid profile, else ``(code, where)``: a byte offset or a path.

    The same answer as the Scheme reader (``smufl-profile:check``), by construction and by
    test on the hostile corpus.
    """
    try:
        validate(sexpr.read(data, schema.limits), schema)
    except sexpr.ReadError as exc:
        return exc.code, exc.offset
    except Invalid as exc:
        return exc.code, exc.where
    return None


def load(path, schema: Schema | None = None):
    """The datum of a valid profile file; :class:`DataError` otherwise."""
    schema = schema or load_schema()
    name = Path(path).name
    try:
        datum = sexpr.read_file(path, schema.limits)
        validate(datum, schema)
    except OSError as exc:
        raise sexpr.error("unreadable-file", name, exc.strerror or str(exc)) from None
    except sexpr.ReadError as exc:
        raise DataError([exc.diagnostic(name)]) from None
    except Invalid as exc:
        raise DataError([Diagnostic(ERROR, exc.code, name, "/" + exc.where if exc.where else "",
                                    exc.message or exc.code)]) from None
    return datum


# --------------------------------------------------------------------------- generation

def _text(value, where, source):
    value = str(value)
    if not 1 <= len(value) <= 256 or any(not 0x20 <= ord(c) <= 0x7E or c in '"\\' for c in value):
        raise sexpr.error("unrepresentable-text", source,
                          f"{where} {value!r} is not 1..256 printable ASCII characters without quotes "
                          f"or backslashes", "/" + where)
    return value


def _ss(value, upem):
    return value * units.STAFF_SPACES_PER_EM / upem


def profile_datum(entry, catalog):
    """The profile of a :class:`.fontcache.Entry` that has metadata, as a datum."""
    view = entry.view()
    metrics, font_ir = entry.metrics, entry.font_ir
    m, file, upem = font_ir.metadata, entry.file, metrics.units_per_em
    source = file.source
    glyphs = []
    for glyph in catalog.registry.sorted_glyphs():
        if view.problem(glyph) is not None:
            continue
        measured = metrics.codepoint(glyph.codepoint)   # present: problem() saw it in the cmap
        parts = [[Symbol("advance"), _ss(measured.advance, upem)]]
        if measured.ink is not None:
            parts.append([Symbol("bbox"), *(_ss(v, upem) for v in measured.ink.edges)])
        anchors = m.anchors.get(glyph.name) or {}
        if anchors:
            parts.append([Symbol("anchors"), *([Symbol(k), x, y] for k, (x, y) in sorted(anchors.items()))])
        glyphs.append([Symbol(glyph.name), glyph.codepoint, *parts])
    defaults = [[Symbol(k), v] for k, v in sorted(m.engraving_defaults.items())]
    binding = font_ir.catalog
    meta_source = font_ir.sources["metadata"]
    return [
        Symbol("smufl-profile"),
        [Symbol("format"), 1, 0],
        [Symbol("smufl-version"), catalog.smufl_version],
        [Symbol("generator"), GENERATOR],
        [Symbol("catalog"), *([Symbol(k), binding[k]] for k in ("glyphnames", "classes", "ranges"))],
        [Symbol("font"),
         [Symbol("family"), _text(file.names.family, "font/family", source)],
         [Symbol("version"), _text(file.names.version, "font/version", source)],
         [Symbol("sha256"), file.sha256],
         [Symbol("size"), file.size],
         [Symbol("units-per-em"), upem],
         [Symbol("outlines"), Symbol(file.outlines)]],
        [Symbol("metadata"),
         [Symbol("font-name"), _text(m.font_name, "metadata/font-name", meta_source.path)],
         [Symbol("font-version"), _text(m.font_version, "metadata/font-version", meta_source.path)],
         [Symbol("sha256"), meta_source.sha256],
         [Symbol("versions"), Symbol(entry.versions)]],
        [Symbol("engraving-defaults"), *defaults],
        [Symbol("glyphs"), *glyphs],
    ]


def dumps(datum, header=HEADER) -> bytes:
    """Canonical text: one top-level field per line, one entry per line. The outline file of the
    same font (:mod:`.outlinefile`) is written by this too."""
    lines = [header.rstrip("\n"), "(" + str(datum[0])]
    for item in datum[1:]:
        if item[0] in ("engraving-defaults", "glyphs") and len(item) > 1:
            lines.append(" (" + str(item[0]))
            lines.extend("  " + sexpr.write(entry) for entry in item[1:])
            lines[-1] += ")"
        else:
            lines.append(" " + sexpr.write(item))
    lines[-1] += ")"
    return ("\n".join(lines) + "\n").encode("ascii")


def generate(entry, catalog, schema: Schema | None = None) -> bytes:
    """The profile text of ``entry``, checked against the schema before it is returned.

    Everything the profile cannot hold (a value out of range, a name or a text it cannot
    write, too many glyphs, a file too large) is a :class:`DataError`, never a profile that
    its readers would refuse.
    """
    schema = schema or load_schema()
    try:
        data = dumps(profile_datum(entry, catalog))
    except ValueError as exc:
        raise sexpr.error("unrepresentable-text", entry.file.source, str(exc)) from None
    problem = check(data, schema)
    if problem is not None:
        code, where = problem
        raise sexpr.error(f"profile-{code}", entry.file.source,
                          f"the font cannot be written as a valid profile: {code} at {where}")
    return data
