#!/usr/bin/env python3
"""What LilyPond really asks for in the essential corpus (GATE-03).

Compiles ``corpus/essential/*.ly`` with the pinned LilyPond binaries and the read-only
probe ``corpus/probe.ily``, which prints the glyphs of every grob and the properties they
depend on; turns each into an element of the inventory with its mapping context; writes
the distinct requests to ``data/mapping/essential-requests.json``. The context is derived
here only as evidence: the adapter (phase 05) must do it inside LilyPond.

  corpus_requests.py generate        compile and write (needs .cache)
  corpus_requests.py check           compile and compare the bytes
  corpus_requests.py sheet [--check] Emmentaler and Bravura side by side (needs .cache)
  corpus_requests.py resolve [FONT]  resolve the recorded requests (offline)

A grob that prints something without a rule here fails the generation: nothing is left
out silently. Exit codes: 0 ok, 1 inconsistency or difference, 3 binaries not available.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from collections import Counter
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import baseline  # noqa: E402
import smufl_mapping  # noqa: E402
from smufl_core import build as b, fontview, mapping as mp, resolver as rs, safejson  # noqa: E402

CORPUS = ROOT / "corpus" / "essential"
PROBE = ROOT / "corpus" / "probe.ily"
OUTPUT = ROOT / "data" / "mapping" / "essential-requests.json"
SHEET = ROOT / "docs" / "implementation" / "contract" / "03.03-corpus" / "essential.svg"
TABLE = ROOT / "data" / "mapping" / "lilypond-smufl.json"
DIRECTIONS = {1: "up", -1: "down", 0: "none", None: "none"}
# Grobs that draw without glyphs, and the geometric element of the inventory they are.
DRAWN = {
    "BarLine": "bar-lines", "SpanBar": "bar-lines", "Beam": "beams", "Glissando": "line-spanners",
    "Hairpin": "hairpins", "LedgerLineSpanner": "ledger-lines", "OttavaBracket": "ottava-brackets",
    "MultiMeasureRest": "multi-measure-rest-bar", "PhrasingSlur": "slurs", "Slur": "slurs",
    "StaffSymbol": "staff-lines", "Stem": "stems", "StemTremolo": "stem-tremolo",
    "SystemStartBar": "system-start-bar", "SystemStartBracket": "system-start-bracket",
    "Tie": "ties", "TupletBracket": "tuplet-brackets", "VoltaBracket": "volta-brackets"}
# Grobs whose glyphs have a role in the mapping; the others are looked up by name alone.
ROLES = {"TimeSignature": "time-signature", "Dots": "augmentation", "BarLine": "repeat",
         "BreathingSign": "breath-mark", "MultiMeasureRestNumber": "multi-measure-rest-number",
         "VoltaBracket": "volta-number"}
TECHNIQUES = {"scripts.stopped": "brass-mute", "scripts.open": "brass-mute"}
GLYPH_GROBS = {"Accidental", "AccidentalCautionary", "Arpeggio", "Clef", "CodaMark", "DynamicText",
               "Flag", "KeyCancellation", "KeySignature", "NoteHead", "Rest", "Script", "SegnoMark",
               "SustainPedal", "SystemStartBrace", "SystemStartBracket", "MultiMeasureRest", *ROLES}
BLANK_GROBS = {"LeftEdge"}                # an extent without ink, to anchor the left edge
TEXT_GROBS = {"BarNumber", "ClefModifier", "OttavaBracket", "TupletNumber"}
_TOKEN = re.compile(r'\s*(?:([()])|"((?:[^"\\]|\\.)*)"|([^\s()"]+))')


class CorpusError(Exception):
    pass


def parse(text):
    """One ``write``-n datum of the probe: lists, strings, symbols, numbers, #f."""
    stack, pos = [[]], 0
    while pos < len(text.rstrip()):
        found = _TOKEN.match(text, pos)
        if found is None:
            raise CorpusError(f"unreadable probe line: {text[:80]}")
        pos = found.end()
        bracket, string, atom = found.groups()
        if bracket == "(":
            stack.append([])
        elif bracket == ")":
            done = stack.pop()
            if not stack:
                raise CorpusError(f"unbalanced probe line: {text[:80]}")
            stack[-1].append(done)
        elif string is not None:
            stack[-1].append(string)
        elif atom in ("#f", "#t"):
            stack[-1].append(atom == "#t" or None)
        elif re.fullmatch(r"-?\d+(/\d+)?", atom):
            stack[-1].append(Fraction(atom))
        elif re.fullmatch(r"-?\d*\.\d+", atom):
            stack[-1].append(float(atom))
        else:
            stack[-1].append(atom)
    if len(stack) != 1 or len(stack[0]) != 1:
        raise CorpusError(f"unbalanced probe line: {text[:80]}")
    return stack[0][0]


def requests(record, table):
    """``[(grob, element, context)]`` of one probe record."""
    grob, items, direction, duration, style, alteration, height, space = record
    out = []
    glyphs = [i[2] for i in items if i[0] == "glyph"]
    if any(i[0] == "draw" for i in items):
        if grob not in DRAWN:
            raise CorpusError(f"{grob}: draws {items} and has no rule")
        out.append((grob, DRAWN[grob], {}))
    if any(i[0] == "text-font" for i in items) and grob not in TEXT_GROBS:
        raise CorpusError(f"{grob}: prints text and has no rule")
    if glyphs and grob not in GLYPH_GROBS:
        raise CorpusError(f"{grob}: prints {glyphs} and has no rule")
    if grob == "SustainPedal":          # the probe lists the parts of a stencil from the last
        glyphs = glyphs[::-1]
    if grob == "SystemStartBracket":    # its tips belong to the bracket, already listed
        glyphs = []
    skip = 0
    for i, glyph in enumerate(glyphs):
        if skip:
            skip -= 1
            continue
        if re.fullmatch(r"brace\d+", glyph):
            out.append((grob, "brace", {"targetHeight": round(height / space, 1)}))
            continue
        element = table.element(glyph)
        if element is None:
            raise CorpusError(f"{grob}: {glyph} is not in the inventory")
        facets = {f for c in element.get("cases", []) for f in c["when"]}
        following = glyphs[i + 1] if i + 1 < len(glyphs) else None
        known = {
            "direction": DIRECTIONS[direction], "style": style, "notation": "common",
            "duration": None if duration is None else int(duration),
            "alterationTable": "standard", "technique": TECHNIQUES.get(glyph),
            "alteration": None if alteration is None else str(alteration),
            "role": "bowing" if glyph == "scripts.uupbow" and grob == "Script" else ROLES.get(grob),
            "followedBy": "pedal.." if following == "pedal.." else "other"}
        context = {f: known[f] for f in sorted(facets - {"size"}) if known.get(f) is not None}
        found = table.lookup(glyph, context, allow_substitutes=True)
        if found.target is not None:
            skip = len(found.target.consumes)
        out.append((grob, glyph, context))
    if not items and grob not in BLANK_GROBS:
        raise CorpusError(f"{grob}: prints something the probe does not read")
    return out


def compile_corpus(version, table):
    binary = baseline.binary(version)
    if not binary.exists():
        raise FileNotFoundError(binary)
    counts = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        for source in sorted(CORPUS.glob("*.ly")):
            result = baseline.run([str(binary), f"-dinclude-settings={PROBE}", "-dno-point-and-click",
                                   "-o", str(Path(tmp) / source.stem), source.name], cwd=CORPUS)
            log = [line for line in result.stderr.splitlines()
                   if re.search(r"\b(warning|error|programming error):", line)]
            lines = [x[6:] for x in result.stdout.splitlines() if x.startswith("PROBE ")]
            if result.returncode or log or not lines:
                raise CorpusError(f"{version} {source.name}: exit {result.returncode}, "
                                  f"{len(lines)} records, {log[:3]}")
            for line in lines:
                for grob, element, context in requests(parse(line), table):
                    counts[element, json.dumps(context, sort_keys=True), grob, source.stem[:2]] += 1
    return counts


def generate() -> bytes:
    table = mp.load(TABLE, b.load_registry()[0])
    merged = {}
    for version in table.data["coverage"]:
        for (element, context, grob, file), n in compile_corpus(version, table).items():
            row = merged.setdefault((element, context), {"grobs": set(), "files": set(), "count": {}})
            row["grobs"].add(grob)
            row["files"].add(file)
            row["count"][version] = row["count"].get(version, 0) + n
    files = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in [*sorted(CORPUS.glob("*.ly")), PROBE]}
    head = {"kind": "essential-requests", "formatVersion": [1, 0],
            "generator": "tools/corpus_requests.py",
            "note": "Distinct requests of the essential corpus, observed in the finished layout of "
                    "LilyPond: element of the inventory, mapping context, grobs, files, occurrences "
                    "per version. \\stopped and \\open are used as signs for brass.", "inputs": files}
    rows = [json.dumps({"element": e, "context": json.loads(c), "grobs": sorted(r["grobs"]),
                        "files": sorted(r["files"]), "count": r["count"]})
            for (e, c), r in sorted(merged.items())]
    lines = [f" {json.dumps(k)}: {json.dumps(v)}," for k, v in head.items()]
    return ("{\n" + "\n".join(lines) + '\n "requests": [\n  ' + ",\n  ".join(rows) + "\n ]\n}\n").encode()


def load_requests():
    value, _ = safejson.loads(safejson.read_bounded(OUTPUT, 1024 * 1024), OUTPUT.name)
    return value


def resolve(font_id, mode="fallback"):
    """``[(request, Resolved)]`` for a versioned font, and the resolver with its notices."""
    catalog = b.load_catalog()
    table = mp.load(TABLE, catalog.registry)
    view = fontview.view(b.font_ir(b.FONT_MANIFEST, font_id, catalog),
                         snapshot=fontview.load_cmaps()[font_id])
    resolver = rs.Resolver(table, catalog.registry, view, rs.Policy(mode))
    return [(r, resolver.resolve(r["element"], r["context"])) for r in load_requests()["requests"]], resolver


def sheet() -> bytes:
    """Every glyph request that the SMuFL font prints, with the target really resolved."""
    old, new, newest = smufl_mapping.sheet_outlines()
    registry = b.load_registry()[0]
    table = mp.load(TABLE, registry)
    rows = {}
    for request, found in resolve("bravura")[0]:
        if not found.uses_smufl or request["element"] not in old.names:
            continue
        record, targets = rows.setdefault(request["element"], (table.element(request["element"]), []))
        for drawing in smufl_mapping.sheet_targets(
                {"glyph": found.target.glyph, "scale": found.target.scale, "rotate": found.target.rotate}
                if found.target.glyph else {"recipe": list(found.target.recipe)}):
            if drawing not in targets:
                targets.append(drawing)
    return smufl_mapping.sheet(f"Essential corpus: Emmentaler {newest} (left) and Bravura",
                               list(rows.values()), old, new, registry)


def write_or_check(path, data, check):
    if check:
        same = path.is_file() and path.read_bytes() == data
        print(f"{path.name}: " + ("identical" if same else "differs"))
        return 0 if same else 1
    path.parent.mkdir(parents=True, exist_ok=True)
    b.write_atomic(path, data, protected=())
    print(f"{path.name}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("generate")
    sub.add_parser("check")
    sub.add_parser("sheet").add_argument("--check", action="store_true")
    sub.add_parser("resolve").add_argument("font", nargs="?", default="bravura")
    args = parser.parse_args(argv)
    try:
        if args.command == "resolve":
            found, resolver = resolve(args.font)
            print(f"{args.font}: {len(found)} requests;",
                  ", ".join(f"{s}={n}" for s, n in sorted(Counter(r.strategy for _, r in found).items())))
            for request, r in found:
                if r.is_fallback:
                    print(f"  {request['element']} {request['context']}: {r.strategy}, {r.reason}")
            return 0
        if args.command == "sheet":
            return write_or_check(SHEET, sheet(), args.check)
        return write_or_check(OUTPUT, generate(), args.command == "check")
    except (FileNotFoundError, smufl_mapping.Unavailable) as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3
    except CorpusError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
