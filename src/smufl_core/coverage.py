"""Coverage of one SMuFL font over the LilyPond inventory (task 03.03).

The denominator is the one of the inventory (690 elements for LilyPond 2.26.0, 694 for
2.27.6), carried and checked by the mapping table. Every element falls in exactly one
class, for a font:

``covered``      one target without loss, and the font can print it;
``contextual``   every declared case, without loss, can be printed: the caller must give
                 the context;
``partial``      some declared cases only, or some of them with a loss;
``substitute``   only a declared substitute, with a loss, can be printed;
``missing``      a target is declared and the font cannot print it;
``geometric``    LilyPond draws it by design;
``unsupported``  SMuFL 1.4 has no glyph with this meaning.

**The numerator is ``covered`` + ``contextual``.** The other classes are never added to
it, and geometric elements stay in the denominator. This is the presence of glyphs that
mean the same, not compatible metrics nor engraving: it makes an element a candidate for
level L1 of the contract, which also asks for a compiled score.
"""

from __future__ import annotations

import json

from . import mapping as mp
from .fontview import REASONS
from .resolver import unavailable

KIND = "smufl-coverage"
FORMAT_VERSION = [1, 0]
CLASSES = ("covered", "contextual", "partial", "substitute", "missing", "geometric", "unsupported")
NUMERATOR = ("covered", "contextual")


def _targets(rec):
    """``[(when, Target)]`` of the declared targets of a record."""
    cases = rec.get("cases")
    out = []
    for item in cases if cases is not None else [rec]:
        if "glyph" in item or "recipe" in item:
            out.append((item.get("when"), mp.Target(item.get("glyph"), tuple(item.get("recipe", ())),
                                                    loss=item.get("loss", rec.get("loss")))))
    return out


def classify(rec, font, registry) -> dict:
    """The row of one element: its class, and what is available or not, and why."""
    row = {"name": rec["name"], "family": rec["family"], "versions": rec["versions"],
           "status": rec["status"]}
    if rec["status"] in ("geometric", "unsupported"):
        row["class"] = rec["status"]
    else:
        clean = lossy = 0
        targets = _targets(rec)
        available, missing = {}, {}
        for _, target in targets:
            failed = unavailable(target, font, registry)
            for glyph in target.glyphs:
                available[glyph] = None
            missing.update(failed)
            if not failed and target.loss:
                lossy += 1
            elif not failed:
                clean += 1
        if clean == len(targets):
            row["class"] = "contextual" if "cases" in rec else "covered"
        else:
            row["class"] = "partial" if clean else "substitute" if lossy else "missing"
        row["cases"] = {"declared": len(targets), "printable": clean, "withLoss": lossy}
        row["available"] = [g for g in available if g not in missing]
        if missing:
            row["unavailable"] = [{"glyph": g, "reason": r} for g, r in missing.items()]
    if row["class"] not in NUMERATOR + ("geometric",):
        row["fallback"] = "geometric" if rec["origin"] == "drawn" else "font"
    return row


def _block(rows):
    counts = {c: sum(r["class"] == c for r in rows) for c in CLASSES}
    return {"numerator": sum(counts[c] for c in NUMERATOR), "denominator": len(rows), "classes": counts}


def report(mapping, registry, font) -> dict:
    """The coverage document of ``font``; JSON-ready and deterministic."""
    rows = [classify(rec, font, registry) for rec in mapping.elements]
    versions = {}
    for version, declared in mapping.data["coverage"].items():
        mine = [r for r in rows if version in r["versions"]]
        block = _block(mine)
        if block["denominator"] != declared["denominator"]:     # guaranteed by mapping.parse
            raise AssertionError(f"{version}: denominator changed")
        block["fallback"] = {k: sum(r.get("fallback") == k for r in mine) for k in ("font", "geometric")}
        block["byFamily"] = {f: _block([r for r in mine if r["family"] == f])
                             for f in declared["byFamily"]}
        versions[version] = block
    reasons = {}
    for row in rows:
        for item in row.get("unavailable", []):
            reasons.setdefault(item["reason"], set()).add(item["glyph"])
    return {
        "kind": KIND, "formatVersion": FORMAT_VERSION, "smuflVersion": registry.smufl_version,
        "note": "numerator = covered + contextual: presence of glyphs with the same meaning, not "
                "compatible metrics nor engraving. fallback counts the elements that may need it, "
                "by who prints them: the font of LilyPond or its drawing code.",
        "mapping": {"source": mapping.source, "sha256": mapping.sha256, "inputs": mapping.data["inputs"]},
        "font": {"name": font.name, "version": font.version, "evidence": font.evidence,
                 **font.provenance},
        "coverage": versions,
        "unavailableGlyphs": {r: sorted(reasons[r]) for r in REASONS if r in reasons},
        "elements": rows,
    }


def dumps(document) -> bytes:
    """ASCII JSON, one line per element, so that differences are readable."""
    lines = []
    for key, value in document.items():
        if key == "elements":
            rows = ",\n".join("  " + json.dumps(r) for r in value)
            lines.append(f' "elements": [\n{rows}\n ]')
        elif key == "coverage":
            rows = ",\n".join(f"  {json.dumps(v)}: {json.dumps(b)}" for v, b in value.items())
            lines.append(f' "coverage": {{\n{rows}\n }}')
        else:
            lines.append(f" {json.dumps(key)}: {json.dumps(value)}")
    return ("{\n" + ",\n".join(lines) + "\n}\n").encode("ascii")


def percent(block) -> str:
    """One decimal, rounded down: 100.0 only for the whole denominator."""
    tenths = 1000 * block["numerator"] // block["denominator"] if block["denominator"] else 0
    return f"{tenths // 10}.{tenths % 10} %"


def markdown(document) -> str:
    """The same report for people."""
    font = document["font"]
    cmap = font["cmap"]
    where = "not verified, no font file was read" if cmap is None else \
        f"`{cmap['file']}` ({cmap['from']}, sha256 `{cmap['sha256']}`)"
    out = [f"# Coverage of {font['name']} {font['version']}", "",
           f"SMuFL {document['smuflVersion']}; mapping `{document['mapping']['source']}` "
           f"(sha256 `{document['mapping']['sha256']}`).",
           f"Evidence: {font['evidence']}; cmap: {where}.", "",
           "**Numerator = covered + contextual.** It says that the font has glyphs with the same "
           "meaning, not that their metrics fit nor that a score was engraved. Geometric elements "
           "stay in the denominator and are not counted as covered.", ""]
    head = ["numerator", "denominator", "%", *CLASSES]
    for version, block in document["coverage"].items():
        out += [f"## LilyPond {version}: {block['numerator']} / {block['denominator']}", "",
                "| Family | " + " | ".join(head) + " |", "|---|" + "---:|" * len(head)]
        for family, b in [*block["byFamily"].items(), ("**total**", block)]:
            cells = [b["numerator"], b["denominator"], percent(b), *(b["classes"][c] for c in CLASSES)]
            out.append(f"| {family} | " + " | ".join(map(str, cells)) + " |")
        out += ["", f"Elements that need a fallback in some or every context: "
                f"{block['fallback']['font']} printed with Emmentaler, "
                f"{block['fallback']['geometric']} drawn by LilyPond.", ""]
    out += ["## Glyphs that the font cannot print", ""]
    if not document["unavailableGlyphs"]:
        out += ["None of the declared targets.", ""]
    for reason, glyphs in document["unavailableGlyphs"].items():
        out += [f"- `{reason}` ({len(glyphs)}): " + ", ".join(f"`{g}`" for g in glyphs)]
    if document["unavailableGlyphs"]:
        out.append("")
    for name, title in (("partial", "Elements covered in part"),
                        ("substitute", "Elements with a substitute only"),
                        ("missing", "Elements whose glyph is missing"),
                        ("unsupported", "Elements that SMuFL does not support"),
                        ("geometric", "Elements drawn by LilyPond by design")):
        names = [r["name"] for r in document["elements"] if r["class"] == name]
        out += [f"## {title} ({len(names)})", "", ", ".join(f"`{n}`" for n in names) or "None.", ""]
    return "\n".join(out)
