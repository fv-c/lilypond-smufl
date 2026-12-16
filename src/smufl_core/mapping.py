"""The LilyPond to SMuFL mapping (task 03.02): strict loader and lookup.

The table is ``data/mapping/lilypond-smufl.json``, generated from curated rules by
``tools/smufl_mapping.py``. It is the only place that says which SMuFL glyph may
stand for an Emmentaler glyph; this module adds no correspondence of its own.

``Mapping.lookup`` never guesses. It returns a :class:`Resolution` whose
``outcome`` says what happened:

``target``         a glyph or a recipe is declared for this element and context;
``needs-context``  the choice depends on facets that the caller did not give;
``no-case``        the context is known and no glyph is declared for it;
``substitute``     only a substitute with a documented loss exists, and the caller
                   did not accept substitutes;
``geometric``      LilyPond must draw it, SMuFL asks for primitives;
``unsupported``    SMuFL 1.4 has no glyph for it;
``unknown``        the name is not in the inventory.

In every case but ``target`` the caller keeps Emmentaler (contract, L0). Whether a
font contains the target, and which policy accepts substitutes, is not decided
here (:mod:`.resolver`). Codepoints are not stored in the table: they come from the
registry.

Nothing is used before it is checked. A malformed table gives :class:`DataError`
with one diagnostic per problem; a malformed request (a facet that does not exist, a
value of the wrong type, a ``targetHeight`` that is not a height) gives
:class:`ContextError`, which is a ``DataError`` too. A well-formed value for which no
case is declared is not an error: it is ``no-case``.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from . import safejson
from .diagnostics import DataError, Diagnostic, Diagnostics, ERROR, pointer
from .safejson import Limits

KIND = "lilypond-smufl-mapping"
FORMAT_VERSION = [1, 1]        # 1.1: ``origin`` of every element (task 03.03)
MAX_BYTES = 4 * 1024 * 1024
STATUSES = ("exact", "contextual", "composite", "geometric", "fallback", "unsupported")
SEMANTIC = ("equivalent", "not-applicable", "none")
GRAPHIC = ("same", "variant", "different", "not-applicable")
METRIC_CLASSES = ("compatible", "repositioned", "different-size", "no-bbox")
# What LilyPond does when SMuFL is not used: print a glyph of Emmentaler, choose one of a
# size series of Emmentaler, or draw the element itself.
ORIGINS = ("glyph", "size-series", "drawn")
FACET_TYPES = ("enum", "integer", "fraction", "length")
# Fields of a recipe part, all required: a primitive has no default side or length.
PRIMITIVES = {
    "stem": {"side": ("left", "right"), "direction": ("up", "down"), "length": ("element-bbox",)},
    "rectangle": {"length": ("staff-group",)},
}
ANY = "*"
MAX_PARTS = 16                  # of a recipe
MAX_STAFF_STEPS = 64
MAX_REPEAT = 16
MAX_TEXT = 2048
MAX_INTEGER = 64                # duration logs, staff lines
MAX_HEIGHT = 4096.0             # staff spaces

_TARGET_KEYS = {"glyph", "recipe", "scale", "rotate", "consumes"}
_CASE_KEYS = _TARGET_KEYS | {"when", "graphic", "loss"}
_ELEMENT_KEYS = _TARGET_KEYS | {"name", "family", "versions", "group", "status", "semantic",
                                "graphic", "cases", "implied", "loss", "metric", "origin"}
_GLYPH_PART_KEYS = {"glyph", "staffSteps", "repeat"}
_FRACTION = re.compile(r"-?(0|[1-9][0-9]{0,3})(?:/([1-9][0-9]{0,3}))?")


class ContextError(DataError, ValueError):
    """A request that cannot be looked up: bad name, unknown facet, malformed value."""


def _context_error(code, where, message):
    return ContextError([Diagnostic(ERROR, code, "context", where, message)])


@dataclass(frozen=True)
class Target:
    """What to draw: one ``glyph`` or a ``recipe`` of parts, with its transform."""
    glyph: str | None
    recipe: tuple = ()
    scale: object = 1           # number, or "target-height"
    rotate: int = 0             # degrees, counter-clockwise
    consumes: tuple = ()        # following LilyPond glyphs that the target includes
    graphic: str = "same"
    loss: str | None = None

    @property
    def glyphs(self):
        if self.glyph is not None:
            return (self.glyph,)
        return tuple(p["glyph"] for p in self.recipe if "glyph" in p)


@dataclass(frozen=True)
class Resolution:
    outcome: str
    name: str                   # element name in the table
    status: str | None = None
    target: Target | None = None
    missing: tuple = ()         # facets that would decide, for ``needs-context``
    loss: str | None = None
    group: str | None = None
    case: int | None = None     # index of the declared case, if there are cases


def normalize(name: str) -> str:
    """LilyPond looks names up with every ``-`` replaced by ``M`` (``find_by_name``)."""
    return name.replace("-", "M")


def values_of(wanted):
    return tuple(wanted) if isinstance(wanted, (list, tuple)) else (wanted,)


def _equal(a, b):
    return type(a) is type(b) and a == b


def _accepts(wanted, given):
    return wanted == ANY or any(_equal(v, given) for v in values_of(wanted))


def disjoint(a: dict, b: dict) -> bool:
    """True if no context can satisfy both ``when`` clauses."""
    return any(ANY not in (a[k], b[k])
               and not any(_accepts(b[k], v) for v in values_of(a[k]))
               for k in a.keys() & b.keys())


# --------------------------------------------------------------------------- values

def _is_text(value, limit=MAX_TEXT):
    return isinstance(value, str) and 0 < len(value) <= limit


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value):
    return _is_int(value) or isinstance(value, float) and math.isfinite(value)


def _is_texts(value, empty=False):
    return (isinstance(value, list) and (empty or bool(value)) and all(map(_is_text, value))
            and len(set(value)) == len(value))


def value_problem(kind: str, value) -> str | None:
    """Why ``value`` cannot be the value of a facet of type ``kind``; ``None`` if it can."""
    if kind == "enum":
        return None if _is_text(value, 64) else "must be a non-empty string of at most 64 characters"
    if kind == "integer":
        ok = _is_int(value) and abs(value) <= MAX_INTEGER
        return None if ok else f"must be an integer in -{MAX_INTEGER}..{MAX_INTEGER}"
    if kind == "fraction":
        found = _FRACTION.fullmatch(value) if isinstance(value, str) else None
        if found is None:
            return "must be a fraction written as a string, such as -1/4"
        top, bottom = int(found[1]), found[2]
        if value == "-0" or bottom is not None and (int(bottom) == 1 or math.gcd(top, int(bottom)) != 1):
            return "must be a reduced fraction"
        return None
    if kind == "length":
        ok = _is_number(value) and 0 < value <= MAX_HEIGHT
        return None if ok else f"must be a finite number of staff spaces, above 0 and at most {MAX_HEIGHT:g}"
    raise AssertionError(kind)


def check_context(context, facets) -> dict:
    """A copy of ``context`` with every facet and value checked, or :class:`ContextError`."""
    if context is None:
        return {}
    if not isinstance(context, dict):
        raise _context_error("context-type", "", "the context must be a dictionary")
    for facet, value in context.items():
        if not isinstance(facet, str) or facet not in facets:
            raise _context_error("unknown-facet", "", f"unknown context facet {facet!r}"[:200])
        problem = value_problem(facets[facet]["type"], value)
        if problem:
            raise _context_error("context-value", pointer(facet), f"{facet} {problem}")
    return dict(context)


def context_from_text(pairs, facets) -> dict:
    """``["duration=1", ...]`` to a checked context (command lines)."""
    context = {}
    for pair in pairs:
        facet, sep, text = pair.partition("=")
        if not sep or facet in context:
            raise _context_error("context-syntax", "", f"{pair!r}: give facet=value, once per facet")
        kind = facets.get(facet, {}).get("type")
        value = text
        try:
            if kind == "integer":
                value = int(text)
            elif kind == "length":
                value = float(text)
        except ValueError:
            pass                                # reported by check_context
        context[facet] = value
    return check_context(context, facets)


# --------------------------------------------------------------------------- validation

def _shape_problems(rec, keys):
    """Types only. What passes can be read by the checks that follow without surprises."""
    out = []

    def need(key, ok, message):
        if key in rec and not ok(rec[key]):
            out.append(f"{key} {message}")
    for key in keys & {"name", "family", "group", "loss", "glyph"}:
        need(key, _is_text, "must be a non-empty string")
    need("versions", _is_texts, "must be a non-empty list of distinct strings")
    need("consumes", _is_texts, "must be a non-empty list of distinct strings")
    need("recipe", lambda v: isinstance(v, list) and 0 < len(v) <= MAX_PARTS
         and all(isinstance(p, dict) for p in v), f"must be a list of 1..{MAX_PARTS} objects")
    need("implied", lambda v: isinstance(v, dict) and v, "must be a non-empty object")
    need("when", lambda v: isinstance(v, dict), "must be an object")
    need("metric", lambda v: isinstance(v, dict) and all(
        isinstance(m, dict) and m and all(c in METRIC_CLASSES for c in m.values())
        for m in v.values()), "must give a known class per glyph and font")
    return sorted(out)


def _part_problems(part, names):
    """Structure of one recipe part: a glyph, or a primitive with all its fields."""
    if ("glyph" in part) == ("primitive" in part):
        return ["a recipe part is either a glyph or a primitive"]
    out = []
    if "glyph" in part:
        if set(part) - _GLYPH_PART_KEYS:
            out.append(f"unknown recipe keys {sorted(set(part) - _GLYPH_PART_KEYS)}")
        if not _is_text(part["glyph"]) or part["glyph"] not in names:
            out.append(f"{part['glyph']!r} is not a SMuFL glyph name")
        steps, repeat = part.get("staffSteps", 0), part.get("repeat", 2)
        if not _is_int(steps) or abs(steps) > MAX_STAFF_STEPS:
            out.append(f"staffSteps must be an integer in -{MAX_STAFF_STEPS}..{MAX_STAFF_STEPS}")
        if repeat != "slash-count" and not (_is_int(repeat) and 2 <= repeat <= MAX_REPEAT):
            out.append(f"repeat must be slash-count or an integer in 2..{MAX_REPEAT}")
        return out
    kind = part["primitive"]
    if not _is_text(kind) or kind not in PRIMITIVES:
        return [f"unknown primitive {kind!r}"]
    fields = PRIMITIVES[kind]
    if set(part) - set(fields) - {"primitive"}:
        out.append(f"unknown recipe keys {sorted(set(part) - set(fields) - {'primitive'})}")
    for key, allowed in fields.items():
        if key not in part or part[key] not in allowed:
            out.append(f"{kind}: {key} must be one of {', '.join(allowed)}")
    return out


def _target_problems(rec, names, elements):
    problems = []
    if ("glyph" in rec) == ("recipe" in rec):
        problems.append("needs exactly one of glyph and recipe")
    if "glyph" in rec and rec["glyph"] not in names:
        problems.append(f"{rec['glyph']!r} is not a SMuFL glyph name")
    if "recipe" in rec:
        parts = rec["recipe"]
        for i, part in enumerate(parts):
            problems += [f"recipe part {i}: {p}" for p in _part_problems(part, names)]
            if part.get("primitive") == "stem" and (i == 0 or "glyph" not in parts[i - 1]):
                problems.append(f"recipe part {i}: a stem follows the glyph it belongs to")
        if not any("glyph" in p for p in parts):
            problems.append("a recipe without glyphs is geometric")
        elif len(parts) == 1 and set(parts[0]) == {"glyph"}:
            problems.append("a recipe of one plain glyph is a glyph")
    scale = rec.get("scale", 1)
    if scale != "target-height" and not (_is_number(scale) and 0 < scale <= 4):
        problems.append(f"invalid scale {scale!r}")
    rotate = rec.get("rotate", 0)
    if not _is_int(rotate) or rotate not in (0, 90, -90, 180):
        problems.append(f"invalid rotation {rotate!r}")
    for name in rec.get("consumes", []):
        if name not in elements:
            problems.append(f"consumes unknown element {name!r}")
    return problems


def element_problems(rec: dict, names, facets: dict, elements) -> list:
    """Every violated invariant of one element record, as messages.

    The invariants keep the three questions apart: ``semantic`` (does the target
    mean the same), ``graphic`` (does it look the same) and the measured
    ``metric``, which never decides the status.
    """
    if not isinstance(rec, dict):
        return ["must be an object"]
    if set(rec) - _ELEMENT_KEYS:
        return [f"unknown keys {sorted(set(rec) - _ELEMENT_KEYS)}"]
    out = [f"missing {k}" for k in ("name", "family", "versions", "group") if k not in rec]
    out += _shape_problems(rec, _ELEMENT_KEYS)
    if out:
        return out
    if rec.get("origin") not in ORIGINS:
        out.append(f"invalid origin {rec.get('origin')!r}")
    status, semantic, graphic = rec.get("status"), rec.get("semantic"), rec.get("graphic")
    if status not in STATUSES or semantic not in SEMANTIC or graphic not in GRAPHIC:
        return out + [f"invalid status, semantic or graphic: {status}, {semantic}, {graphic}"]
    has_target = "glyph" in rec or "recipe" in rec
    cases = rec.get("cases", [])
    if not isinstance(cases, list) or "cases" in rec and not cases or not all(
            isinstance(c, dict) and isinstance(c.get("when"), dict) for c in cases):
        return out + ["cases must be a non-empty list of objects with a when clause"]
    for i, case in enumerate(cases):
        out += [f"case {i}: {p}" for p in _shape_problems(case, _CASE_KEYS)]
    if out:
        return out

    if status in ("geometric", "unsupported"):
        if has_target or cases or "implied" in rec or "loss" in rec:
            out.append(f"{status} elements have no target")
        wanted = "none" if status == "unsupported" else "not-applicable"
        if semantic != wanted or graphic != "not-applicable":
            out.append(f"{status} requires semantic {wanted} and graphic not-applicable")
        return out

    if semantic != "equivalent":
        out.append("a declared target must have the same meaning")
    if graphic == "not-applicable":
        out.append("a declared target needs a graphic judgement")
    if has_target == bool(cases):
        out.append("needs either one target or cases")
    if status == "contextual" and not cases:
        out.append("contextual requires cases")
    if status in ("exact", "composite") and (cases or "implied" in rec):
        out.append(f"{status} does not depend on context")
    if status == "exact" and "recipe" in rec:
        out.append("exact means one glyph")
    if status == "composite" and "recipe" not in rec:
        out.append("composite requires a recipe")
    if status == "fallback" and not rec.get("loss"):
        out.append("a fallback documents what is lost")
    if status != "fallback" and "loss" in rec:
        out.append("loss outside a fallback belongs to a case")
    if status != "fallback" and graphic == "different":
        out.append("a different drawing is a fallback")
    if has_target:
        out += _target_problems(rec, names, elements)

    for facet, value in rec.get("implied", {}).items():
        if not _facet_ok(facets, facet, value):
            out.append(f"implied {facet}={value!r} is outside the vocabulary")
    for i, case in enumerate(cases):
        where = f"case {i}: "
        if set(case) - _CASE_KEYS:
            out.append(where + f"unknown keys {sorted(set(case) - _CASE_KEYS)}")
        if not case["when"]:
            out.append(where + "an empty when clause is a default, which is not allowed")
        for facet, wanted in case["when"].items():
            values = values_of(wanted)
            if not values or any(_equal(a, b) for j, a in enumerate(values) for b in values[:j]):
                out.append(where + f"{facet} needs distinct values")
            for value in values:
                if not _facet_ok(facets, facet, value):
                    out.append(where + f"{facet}={value!r} is outside the vocabulary")
        if case.get("graphic") not in (None, "same", "variant", "different"):
            out.append(where + "invalid graphic")
        if status != "fallback" and ("loss" in case) != (case.get("graphic") == "different"):
            out.append(where + "a different drawing and a loss go together")
        out += [where + p for p in _target_problems(case, names, elements)]
        for j in range(i):
            if not disjoint(cases[j]["when"], case["when"]):
                out.append(f"cases {j} and {i} can both apply")
    return out


def _facet_ok(facets, facet, value):
    return facet in facets and any(_equal(v, value) for v in facets[facet]["values"])


def _facet_problems(spec):
    if not isinstance(spec, dict) or set(spec) != {"type", "values", "description", "source"}:
        return ["needs exactly type, values, description and source"]
    if spec["type"] not in FACET_TYPES:
        return [f"unknown type {spec['type']!r}"]
    out = [f"{k} must be a non-empty string" for k in ("description", "source")
           if not _is_text(spec[k])]
    values = spec["values"]
    if not isinstance(values, list) or not values:
        return out + ["values must be a non-empty list"]
    if spec["type"] == "length":                # any height: the target is scaled to it
        return out + ([] if values == [ANY] else [f"a length has the single value {ANY!r}"])
    for value in values:
        problem = value_problem(spec["type"], value)
        if problem or value == ANY:
            out.append(f"value {value!r} {problem or 'is reserved'}")
    if any(_equal(a, b) for i, a in enumerate(values) for b in values[:i]):
        out.append("values must be distinct")
    return out


def _group_problems(group, names):
    if not isinstance(group, dict) or not {"reason", "specRefs", "lilypondRefs"} <= set(group) \
            or set(group) - {"reason", "specRefs", "lilypondRefs", "rejected"}:
        return ["needs reason, specRefs, lilypondRefs and at most rejected"]
    out = []
    if not _is_text(group["reason"]):
        out.append("reason must be a non-empty string")
    if not _is_texts(group["specRefs"]):
        out.append("specRefs must be a non-empty list of distinct strings")
    if not _is_texts(group["lilypondRefs"], empty=True):
        out.append("lilypondRefs must be a list of distinct strings")
    rejected = group.get("rejected", [])
    if not isinstance(rejected, list) or not all(
            isinstance(r, dict) and set(r) == {"glyph", "reason"} and _is_text(r["reason"])
            and _is_text(r["glyph"]) and r["glyph"] in names for r in rejected):
        out.append("rejected must list SMuFL glyphs, each with a reason")
    return out


def count_statuses(elements, version) -> dict:
    """``family -> status -> elements`` of one LilyPond version, counted on the records."""
    counts = Counter((e["family"], e["status"]) for e in elements if version in e["versions"])
    return {f: {s: counts[f, s] for s in STATUSES} for f in {e["family"] for e in elements}}


def _header_problems(value):
    """Fields that describe the table; nothing is looked up in them, but they are printed."""
    out = [("/" + k, "must be a non-empty string") for k in ("generator", "note")
           if not _is_text(value[k])]
    spec = value["specification"]
    if not isinstance(spec, dict) or set(spec) != {"root", "commit"} or not _is_text(spec["root"]) \
            or not isinstance(spec["commit"], str) or not re.fullmatch(r"[0-9a-f]{40}", spec["commit"]):
        out.append(("/specification", "needs exactly root and commit"))
    method = value["metricMethod"]
    if not isinstance(method, dict) or set(method) != {
            "unit", "emmentalerSize", "positionTolerance", "sizeTolerance", "classes"} \
            or not _is_text(method["unit"]) or method["classes"] != list(METRIC_CLASSES) or not all(
                _is_number(method[k]) and method[k] > 0
                for k in ("emmentalerSize", "positionTolerance", "sizeTolerance")):
        out.append(("/metricMethod", "needs unit, positive size and tolerances, and the metric classes"))
    outside = value["outsideDenominator"]
    if set(outside) != {"reason", "names"} or not _is_text(outside["reason"]):
        out.append(("/outsideDenominator", "needs exactly reason and names"))
    return out


def _coverage_problems(coverage, elements):
    """The declared denominators must be those of the elements: no element can vanish."""
    out = []
    versions = {v for e in elements for v in e["versions"]}
    if not isinstance(coverage, dict) or set(coverage) != versions:
        return [("", f"must describe the versions of the elements, {sorted(versions)}")]
    for version, declared in coverage.items():
        matrix = count_statuses(elements, version)
        total = {s: sum(row[s] for row in matrix.values()) for s in STATUSES}
        expected = {"denominator": sum(total.values()), "byFamily": matrix, "total": total}
        if not isinstance(declared, dict) or set(declared) != set(expected):
            out.append((version, f"needs exactly {', '.join(expected)}"))
            continue
        out += [(f"{version}/{key}", "differs from the elements of the table")
                for key, value in expected.items() if declared[key] != value]
    return out


# --------------------------------------------------------------------------- table

@dataclass
class Mapping:
    data: dict
    _by_name: dict = field(repr=False, default_factory=dict)
    source: str = ""
    sha256: str | None = None       # of the bytes that were parsed

    @property
    def groups(self):
        return self.data["groups"]

    @property
    def facets(self):
        return self.data["facets"]

    @property
    def elements(self):
        return self.data["elements"]

    def element(self, name: str):
        """The record of an element, or ``None``.

        Elements without a glyph (``system-start-brace``) have names of ours with a
        hyphen, so the exact name comes first and LilyPond's spelling second.
        """
        if not isinstance(name, str):
            raise _context_error("element-name", "", "an element name must be a string")
        return self._by_name.get(name) or self._by_name.get(normalize(name))

    def lookup(self, name: str, context: dict | None = None, *,
               allow_substitutes: bool = False) -> Resolution:
        """Resolve one element; :class:`ContextError` (a ``ValueError``) for a bad request."""
        context = check_context(context, self.facets)
        rec = self.element(name)
        if rec is None:
            return Resolution("unknown", normalize(name))
        base = {"name": rec["name"], "status": rec["status"], "group": rec["group"]}
        if rec["status"] in ("geometric", "unsupported"):
            return Resolution(rec["status"], **base)
        chosen = rec
        if "cases" in rec:
            implied = rec.get("implied", {})
            if any(k in context and not _equal(context[k], v) for k, v in implied.items()):
                return Resolution("no-case", **base)
            context.update(implied)
            chosen, missing = None, set()
            for index, case in enumerate(rec["cases"]):
                when = case["when"]
                if all(_accepts(v, context[k]) for k, v in when.items() if k in context):
                    absent = when.keys() - context.keys()
                    if absent:
                        missing |= absent
                    else:
                        chosen = case
                        base["case"] = index
                        break
            if chosen is None:
                if missing:
                    return Resolution("needs-context", missing=tuple(sorted(missing)), **base)
                return Resolution("no-case", **base)
        loss = chosen.get("loss", rec.get("loss"))
        if loss and not allow_substitutes:
            return Resolution("substitute", loss=loss, **base)
        target = Target(glyph=chosen.get("glyph"),
                        recipe=tuple(chosen.get("recipe", ())),
                        scale=chosen.get("scale", 1), rotate=chosen.get("rotate", 0),
                        consumes=tuple(chosen.get("consumes", ())),
                        graphic=chosen.get("graphic", rec["graphic"]), loss=loss)
        return Resolution("target", target=target, loss=loss, **base)


_TABLE_KEYS = {"kind", "formatVersion", "smuflVersion", "generator", "note", "inputs",
               "specification", "metricMethod", "facets", "coverage", "groups", "elements",
               "sharedTargets", "outsideDenominator"}


def parse(data: bytes, source: str, registry) -> Mapping:
    """Build a :class:`Mapping` from the generated table; raise :class:`DataError`."""
    value, diags = safejson.loads(data, source, Limits(max_bytes=MAX_BYTES))

    def fatal(code, where, message):
        diags.error(code, source, where, message)
        raise DataError(diags)

    if diags.errors:
        raise DataError(diags)
    if not isinstance(value, dict) or value.get("kind") != KIND:
        fatal("mapping-kind", "/kind", f"not a {KIND}")
    version = value.get("formatVersion")
    if not isinstance(version, list) or not all(map(_is_int, version)) or version != FORMAT_VERSION:
        fatal("mapping-version", "/formatVersion",
              f"must be exactly {FORMAT_VERSION}, not {version!r}"[:200])
    if value.get("smuflVersion") != registry.smufl_version:
        fatal("mapping-smufl-version", "/smuflVersion", "differs from the registry")

    for key in sorted(_TABLE_KEYS - set(value)):
        diags.error("mapping-structure", source, pointer(key), "missing required field")
    for key in sorted(set(value) - _TABLE_KEYS):
        diags.error("mapping-structure", source, pointer(key), "unknown field")
    if diags.errors:
        raise DataError(diags)
    facets, elements, groups = value["facets"], value["elements"], value["groups"]
    for key, kind in (("facets", dict), ("groups", dict), ("elements", list), ("inputs", dict),
                      ("sharedTargets", dict), ("outsideDenominator", dict)):
        if not isinstance(value[key], kind) or not value[key]:
            diags.error("mapping-structure", source, pointer(key),
                        f"must be a non-empty {'list' if kind is list else 'object'}")
    if diags.errors:
        raise DataError(diags)

    names = registry.glyphs
    for facet, spec in facets.items():
        for message in _facet_problems(spec):
            diags.error("mapping-facet", source, pointer("facets", facet), message)
    for gid, group in groups.items():
        for message in _group_problems(group, names):
            diags.error("mapping-group", source, pointer("groups", gid), message)
    for where, message in _header_problems(value):
        diags.error("mapping-structure", source, where, message)
    for path, digest in value["inputs"].items():
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            diags.error("mapping-structure", source, pointer("inputs", path), "must be a SHA-256")
    for i, rec in enumerate(elements):
        if not isinstance(rec, dict) or not _is_text(rec.get("name")):
            diags.error("mapping-structure", source, pointer("elements", i), "needs a name")
    if diags.errors:
        raise DataError(diags)

    by_name = {}
    for i, rec in enumerate(elements):
        if rec["name"] in by_name:
            diags.error("mapping-duplicate", source, pointer("elements", i),
                        f"{rec['name']}: listed twice")
        by_name[rec["name"]] = rec
    for i, rec in enumerate(elements):
        problems = element_problems(rec, names, facets, by_name)
        if _is_text(rec.get("group")) and rec["group"] not in groups:
            problems.append(f"unknown group {rec['group']!r}")
        for message in problems:
            diags.error("mapping-element", source, pointer("elements", i), f"{rec['name']}: {message}")
    if diags.errors:
        raise DataError(diags)

    for where, message in _coverage_problems(value["coverage"], elements):
        diags.error("mapping-coverage", source, "/coverage" + (where and "/" + where), message)
    outside = value["outsideDenominator"]
    if not _is_texts(outside.get("names")) or set(outside["names"]) & set(by_name):
        diags.error("mapping-structure", source, "/outsideDenominator/names",
                    "must list names that are not elements")
    for glyph, users in value["sharedTargets"].items():
        if glyph not in names or not _is_texts(users) or not set(users) <= set(by_name):
            diags.error("mapping-structure", source, pointer("sharedTargets", glyph),
                        "must list elements that share a SMuFL glyph")
    if diags.errors:
        raise DataError(diags)
    return Mapping(value, by_name, source, hashlib.sha256(data).hexdigest())


def load(path, registry, source: str | None = None) -> Mapping:
    """Read and check a table; diagnostics name the file, never its directory."""
    source = source or Path(path).name
    return parse(safejson.read_bounded(path, MAX_BYTES, source), source, registry)
