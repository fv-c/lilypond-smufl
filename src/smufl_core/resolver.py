"""Resolver: from a LilyPond element and its context to what must be printed (task 03.03).

:mod:`.mapping` says which SMuFL glyph has the same meaning; :mod:`.fontview` says
whether a font can print it; this module joins the two under an explicit policy and
never chooses anything that neither declares. Every answer is a :class:`Resolved`:

=====================  =========================================================
strategy               who prints the element
=====================  =========================================================
``smufl-glyph``        one glyph of the SMuFL font
``smufl-recipe``       several parts: glyphs of the SMuFL font, and primitives
``smufl-substitute``   a declared substitute, with a stated loss (opt-in)
``geometric``          LilyPond draws it, by design: SMuFL asks for primitives
``geometric-fallback`` LilyPond draws it as without SMuFL, for lack of a glyph
``font-fallback``      the glyph of Emmentaler
``none``               nothing: refused (strict) or left out (unsupported)
=====================  =========================================================

Policies (contract, §2) decide only what happens when there is no SMuFL glyph to print:

``strict``       an error for each such element, nothing in its place;
``fallback``     LilyPond's own glyph or drawing, as without SMuFL (the default);
``unsupported``  nothing in its place, with a warning: the gaps stay visible.

A recipe is printed whole or not at all. Notices are collected once per element, reason
and missing glyphs, with the number of occurrences, whatever the number of requests.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from . import codepoints as cp, mapping as mp
from .diagnostics import DataError, Diagnostic, ERROR, WARNING, pointer
from .fontview import REASONS as FONT_REASONS

POLICIES = ("strict", "fallback", "unsupported")
STRATEGIES = ("smufl-glyph", "smufl-recipe", "smufl-substitute", "geometric", "geometric-fallback",
              "font-fallback", "none")
LEGACY_FONT = "Emmentaler"
# Outcomes of the mapping that leave no target, and the reason reported for each.
_WITHOUT_TARGET = {"unsupported": "no-smufl-equivalent", "no-case": "no-declared-case",
                   "needs-context": "context-missing", "substitute": "substitute-not-accepted",
                   "unknown": "unknown-element"}
REASONS = ("mapped", "substitute-accepted", "drawn-by-design", *_WITHOUT_TARGET.values(), *FONT_REASONS)
# Elements known to have no mapping (level L0) keep Emmentaler without a warning; they are
# listed by the report.
QUIET = ("no-smufl-equivalent", "no-declared-case", "substitute-not-accepted")
_MESSAGES = {
    "substitute-accepted": "printed with a substitute",
    "no-smufl-equivalent": "SMuFL 1.4 has no glyph with this meaning",
    "no-declared-case": "no glyph is declared for this context",
    "context-missing": "the glyph depends on context that was not given",
    "substitute-not-accepted": "only a substitute exists and substitutes are not accepted",
    "unknown-element": "not an element of the inventory",
    "glyph-not-in-font": "the font does not have the glyph",
    "glyph-not-in-cmap": "the metadata declare a glyph that the font file does not map",
    "glyph-without-metrics": "the font maps a glyph that its metadata do not describe",
    "glyph-blank": "the glyph of the font has no outline",
}


@dataclass(frozen=True)
class Policy:
    mode: str = "fallback"
    allow_substitutes: bool = False

    def __post_init__(self):
        if self.mode not in POLICIES:
            raise ValueError(f"unknown policy {self.mode!r}: use one of {', '.join(POLICIES)}")
        if not isinstance(self.allow_substitutes, bool):
            raise ValueError("allow_substitutes must be a boolean")
        if self.mode == "strict" and self.allow_substitutes:
            raise ValueError("the strict policy does not accept substitutes")


@dataclass(frozen=True)
class Resolved:
    element: str
    strategy: str
    reason: str
    font: str | None                # font that prints it; None if drawn or not printed
    glyph: str | None = None        # the glyph, if it is exactly one
    glyphs: tuple = ()              # every glyph of ``font`` used
    target: mp.Target | None = None  # the declared target, with its transform
    loss: str | None = None
    unavailable: tuple = ()         # ((SMuFL glyph, reason), ...): why the target failed
    missing_context: tuple = ()
    provenance: dict = field(default_factory=dict)

    @property
    def uses_smufl(self):
        return self.strategy.startswith("smufl-")

    @property
    def is_fallback(self):
        return self.strategy in ("font-fallback", "geometric-fallback")

    def as_dict(self) -> dict:
        out = {"element": self.element, "strategy": self.strategy, "reason": self.reason,
               "font": self.font, "glyph": self.glyph, "glyphs": list(self.glyphs), "loss": self.loss,
               "unavailable": [{"glyph": g, "reason": r} for g, r in self.unavailable],
               "missingContext": list(self.missing_context), "provenance": self.provenance}
        if self.target is not None:
            out["transform"] = {"scale": self.target.scale, "rotate": self.target.rotate}
            out["consumes"] = list(self.target.consumes)
            if self.target.recipe:
                out["recipe"] = [dict(p) for p in self.target.recipe]
        return out


@dataclass(frozen=True)
class Notice:
    diagnostic: Diagnostic
    occurrences: int


def unavailable(target, font, registry) -> tuple:
    """``((glyph, reason), ...)`` for the glyphs of a target that the font cannot print."""
    found = []
    for name in dict.fromkeys(target.glyphs):
        problem = font.problem(registry.glyphs[name])
        if problem:
            found.append((name, problem))
    return tuple(found)


class Resolver:
    """Resolve elements for one mapping, font and policy; collect deduplicated notices."""

    def __init__(self, mapping: mp.Mapping, registry, font, policy: Policy = Policy()):
        self.mapping, self.registry, self.font, self.policy = mapping, registry, font, policy
        self._notices = {}

    @property
    def notices(self) -> tuple:
        """Notices in the order of their first occurrence."""
        return tuple(Notice(d, n) for d, n in self._notices.values())

    @property
    def errors(self) -> list:
        return [n.diagnostic for n in self.notices if n.diagnostic.severity == ERROR]

    def check(self):
        """Raise :class:`DataError` if the strict policy refused anything so far."""
        if self.errors:
            raise DataError(self.errors)

    def resolve(self, name: str, context: dict | None = None) -> Resolved:
        """What prints ``name`` in ``context``; ``mapping.ContextError`` for a bad request."""
        found = self.mapping.lookup(name, context, allow_substitutes=self.policy.allow_substitutes)
        record = self.mapping.element(name)
        provenance = self._provenance(found)
        if found.outcome == "geometric":
            return Resolved(found.name, "geometric", "drawn-by-design", None, provenance=provenance)
        failed = ()
        if found.outcome == "target":
            failed = unavailable(found.target, self.font, self.registry)
            if not failed:
                return self._smufl(found, provenance)
            reason = failed[0][1]
        else:
            reason = _WITHOUT_TARGET[found.outcome]
        out = self._without_smufl(found, record, reason, failed, provenance)
        detail = ", ".join(f"{g} ({r})" for g, r in failed) or ", ".join(found.missing) \
            or (found.loss if reason == "substitute-not-accepted" else None)
        if self.policy.mode == "strict":
            self._note(ERROR, out, detail)
        elif self.policy.mode == "unsupported" or reason not in QUIET:
            self._note(WARNING, out, detail)
        return out

    def _smufl(self, found, provenance):
        target = found.target
        strategy = ("smufl-substitute" if found.loss else
                    "smufl-recipe" if target.recipe else "smufl-glyph")
        out = Resolved(found.name, strategy, "substitute-accepted" if found.loss else "mapped",
                       self.font.name, target.glyph, target.glyphs, target, found.loss,
                       provenance=provenance)
        if found.loss:
            self._note(WARNING, out, found.loss)
        return out

    def _without_smufl(self, found, record, reason, failed, provenance):
        strategy, font, glyph = "none", None, None
        if self.policy.mode == "fallback":
            if record is not None and record["origin"] == "drawn":
                strategy = "geometric-fallback"
            else:                   # an unknown name too: LilyPond answers for its own font
                strategy, font = "font-fallback", LEGACY_FONT
                glyph = found.name if record is None or record["origin"] == "glyph" else None
        return Resolved(found.name, strategy, reason, font, glyph, (glyph,) if glyph else (), None,
                        None, failed, found.missing, provenance)

    def _provenance(self, found):
        group = self.mapping.groups.get(found.group)
        return {
            "mapping": {"source": self.mapping.source, "sha256": self.mapping.sha256,
                        "group": found.group, "status": found.status, "case": found.case,
                        "specRefs": list(group["specRefs"]) if group else []},
            "smuflVersion": self.registry.smufl_version,
            "font": {"name": self.font.name, "version": self.font.version,
                     "evidence": self.font.evidence, **self.font.provenance},
        }

    def _note(self, severity, out, detail):
        key = (out.element, out.reason, out.unavailable or out.missing_context or out.loss)
        if key in self._notices:
            self._notices[key][1] += 1
            return
        what = {"font-fallback": f"; {LEGACY_FONT} is used", "none": "; nothing is printed",
                "geometric-fallback": "; LilyPond draws it as without SMuFL"}.get(out.strategy, "")
        if out.reason == "unknown-element" and out.is_fallback:
            what = "; left to LilyPond"
        message = f"{out.element}: {_MESSAGES[out.reason]}" + (f": {detail}" if detail else "") + what
        self._notices[key] = [Diagnostic(severity, out.reason, self.font.name, pointer(out.element),
                                         message), 1]


def codepoint_text(registry, name) -> str:
    """``U+XXXX`` of a SMuFL glyph, from the registry: results carry names only."""
    return cp.format_(registry.glyphs[name].codepoint)
