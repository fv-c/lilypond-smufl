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
here. Codepoints are not stored in the table: they come from the registry.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import safejson
from .diagnostics import DataError, Diagnostics
from .safejson import Limits

KIND = "lilypond-smufl-mapping"
FORMAT_VERSION = [1, 0]
MAX_BYTES = 4 * 1024 * 1024
STATUSES = ("exact", "contextual", "composite", "geometric", "fallback", "unsupported")
SEMANTIC = ("equivalent", "not-applicable", "none")
GRAPHIC = ("same", "variant", "different", "not-applicable")
PRIMITIVES = ("stem", "rectangle")
ANY = "*"

_TARGET_KEYS = {"glyph", "recipe", "scale", "rotate", "consumes"}
_CASE_KEYS = _TARGET_KEYS | {"when", "graphic", "loss"}
_ELEMENT_KEYS = _TARGET_KEYS | {"name", "family", "versions", "group", "status", "semantic",
                                "graphic", "cases", "implied", "loss", "metric"}
_PART_KEYS = {"glyph", "staffSteps", "repeat", "primitive", "side", "direction", "length"}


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


# --------------------------------------------------------------------------- validation

def _target_problems(rec, names, elements):
    problems = []
    if ("glyph" in rec) == ("recipe" in rec):
        problems.append("needs exactly one of glyph and recipe")
    if "glyph" in rec and rec["glyph"] not in names:
        problems.append(f"{rec['glyph']!r} is not a SMuFL glyph name")
    if "recipe" in rec:
        parts = rec["recipe"]
        if not isinstance(parts, list) or not parts or not all(isinstance(p, dict) for p in parts):
            return problems + ["recipe must be a non-empty list of objects"]
        for part in parts:
            if set(part) - _PART_KEYS:
                problems.append(f"unknown recipe keys {sorted(set(part) - _PART_KEYS)}")
            if ("glyph" in part) == ("primitive" in part):
                problems.append("a recipe part is either a glyph or a primitive")
            elif "glyph" in part and part["glyph"] not in names:
                problems.append(f"{part['glyph']!r} is not a SMuFL glyph name")
            elif "primitive" in part and part["primitive"] not in PRIMITIVES:
                problems.append(f"unknown primitive {part['primitive']!r}")
        if not any("glyph" in p for p in parts):
            problems.append("a recipe without glyphs is geometric")
    scale = rec.get("scale", 1)
    if scale != "target-height" and (isinstance(scale, (bool, str)) or not 0 < scale <= 4):
        problems.append(f"invalid scale {scale!r}")
    if rec.get("rotate", 0) not in (0, 90, -90, 180):
        problems.append(f"invalid rotation {rec['rotate']!r}")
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
    out = []
    if set(rec) - _ELEMENT_KEYS:
        out.append(f"unknown keys {sorted(set(rec) - _ELEMENT_KEYS)}")
    status, semantic, graphic = rec.get("status"), rec.get("semantic"), rec.get("graphic")
    if status not in STATUSES or semantic not in SEMANTIC or graphic not in GRAPHIC:
        return out + [f"invalid status, semantic or graphic: {status}, {semantic}, {graphic}"]
    has_target = "glyph" in rec or "recipe" in rec
    cases = rec.get("cases", [])
    if not isinstance(cases, list) or not all(isinstance(c, dict) and isinstance(c.get("when"), dict)
                                              for c in cases):
        return out + ["cases must be a list of objects with a when clause"]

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
            for value in values_of(wanted):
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


# --------------------------------------------------------------------------- table

@dataclass
class Mapping:
    data: dict
    _by_name: dict = field(repr=False, default_factory=dict)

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
        return self._by_name.get(name) or self._by_name.get(normalize(name))

    def lookup(self, name: str, context: dict | None = None, *,
               allow_substitutes: bool = False) -> Resolution:
        """Resolve one element. Raise ``ValueError`` for a facet that does not exist."""
        context = dict(context or {})
        for facet in context:
            if facet not in self.facets:
                raise ValueError(f"unknown context facet {facet!r}")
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
            for case in rec["cases"]:
                when = case["when"]
                if all(_accepts(v, context[k]) for k, v in when.items() if k in context):
                    absent = when.keys() - context.keys()
                    if absent:
                        missing |= absent
                    else:
                        chosen = case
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
    if not isinstance(version, list) or version[:1] != FORMAT_VERSION[:1]:
        fatal("mapping-version", "/formatVersion", f"unsupported version {version!r}")
    if value.get("smuflVersion") != registry.smufl_version:
        fatal("mapping-smufl-version", "/smuflVersion", "differs from the registry")
    facets, elements, groups = (value.get(k) for k in ("facets", "elements", "groups"))
    if not (isinstance(facets, dict) and isinstance(groups, dict) and isinstance(elements, list)
            and all(isinstance(f, dict) and isinstance(f.get("values"), list)
                    for f in facets.values())
            and all(isinstance(e, dict) and isinstance(e.get("name"), str) for e in elements)):
        fatal("mapping-structure", "", "facets, groups or elements are malformed")
    by_name = {}
    names = set(registry.glyphs)
    for rec in elements:
        by_name[rec["name"]] = rec
    for i, rec in enumerate(elements):
        try:
            problems = element_problems(rec, names, facets, by_name)
        except (TypeError, AttributeError, KeyError, ValueError):
            problems = ["malformed record"]
        if rec.get("group") not in groups:
            problems.append(f"unknown group {rec.get('group')!r}")
        for message in problems:
            diags.error("mapping-element", source, f"/elements/{i}", f"{rec['name']}: {message}")
    if len(by_name) != len(elements):
        diags.error("mapping-duplicate", source, "/elements", "an element is listed twice")
    if diags.errors:
        raise DataError(diags)
    return Mapping(value, by_name)


def load(path, registry, source: str | None = None) -> Mapping:
    data = safejson.read_bounded(path, MAX_BYTES, source)
    return parse(data, source or str(path), registry)
