#!/usr/bin/env python3
"""The support matrix of task 08.03 and the specialist corpus behind it.

  specialist_check.py check [--font ID ...] [--keep DIR]   corpus/specialist with real fonts
  specialist_check.py matrix [--check]                     docs/implementation/contract/08.03-matrice.md

The matrix is ``data/mapping/support-matrix.json``, declared by hand. ``check`` compiles every
file of the corpus with each pinned binary and font, the adapter switched on from outside, and
once without it, and fails if
- a file does not compile, or its PDF does not embed the font;
- the Emmentaler glyphs that stay are not those that the matrix declares (``limits``), or those
  that the font lacks, each with its warning;
- a declared limit is not observed;
- a warning that LilyPond does not give without the adapter is not one of the expected ones;
- a glyph that a row says is printed is not, with Bravura.
The stems that a row declares under ``movedStems`` are checked by ``tools/anchor_check.py``.

``matrix`` needs no .cache. ``check`` needs it (binaries, and the pinned fonts). Exit codes:
0 ok, 1 problems, 3 not available.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from fnmatch import fnmatchcase
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import adapter_check as tool  # noqa: E402
from smufl_core import build as b, safejson  # noqa: E402

CORPUS = ROOT / "corpus" / "specialist"
MATRIX = ROOT / "data" / "mapping" / "support-matrix.json"
CATALOGUES = ROOT / "docs" / "implementation" / "contract" / "08.03-catalogo"
DOCUMENT = ROOT / "docs" / "implementation" / "contract" / "08.03-matrice.md"

LEVELS = {"mapping": ("full", "partial", "none"),
          "geometry": ("checked", "tested", "observed", "lilypond"),
          "semantics": ("lilypond", "score", "none")}
# A TabStaff sets the stencil of its clef, which wins over \smuflOn of the score (06.03)
HOOKS = "\n\\layout { \\context { \\TabStaff $(smuflStaffUse smufl::font) } }\n"
MISSING = re.compile(r"^smufl: (\S+): (?:Bravura|Leland|Petaluma) does not have \S+; Emmentaler is used$")


def load(path=MATRIX) -> dict:
    value, diagnostics = safejson.load(path)
    if diagnostics:
        raise ValueError(f"{path.name}: {diagnostics}")
    return value


def problems_of_the_matrix(matrix, registry) -> list:
    """What is wrong with the matrix itself, as text."""
    out, seen = [], set()
    files = {p.name for p in CORPUS.glob("*.ly")}
    for row in matrix["rows"]:
        name = row["id"]
        if name in seen:
            out.append(f"{name}: two rows")
        seen.add(name)
        for key, values in LEVELS.items():
            if row[key] not in values:
                out.append(f"{name}: {key} is {row[key]!r}")
        for glyph in [*row["prints"], *row.get("byName", ())]:
            if glyph not in registry.glyphs:
                out.append(f"{name}: {glyph} is not a glyph of SMuFL")
        for file in row["corpus"]:
            if file not in files:
                out.append(f"{name}: no file {file}")
        for entry in row.get("movedStems", ()):
            if not entry["styles"] or not entry["fonts"] or not set(entry["fonts"]) <= set(tool.FONTS):
                out.append(f"{name}: movedStems wants head styles and pinned fonts")
        if row["mapping"] == "full" and row.get("limits"):
            out.append(f"{name}: mapping is full and it declares limits")
    for file in sorted(files - {f for row in matrix["rows"] for f in row["corpus"]}):
        out.append(f"{file}: in no row")
    return out


def declared(matrix, file) -> list:
    """``(grob, pattern of Emmentaler name)`` that may stay in ``file``."""
    return [(limit["grob"], name) for row in matrix["rows"] if file in row["corpus"]
            for limit in row.get("limits", ()) for name in limit["emmentaler"]]


def matches(pairs, pair) -> bool:
    return any(grob == pair[0] and fnmatchcase(pair[1], pattern) for grob, pattern in pairs)


def left(run) -> set:
    return {(p.grob, name) for p in run.printed for name in p.emmentaler}


def problems_of_a_run(matrix, file, on, off, font) -> list:
    """What differs between a run of ``file`` and the matrix, warnings and leftovers."""
    if on.exit_code or off.exit_code:
        return [f"exit {on.exit_code} with the adapter, {off.exit_code} without: {(on.log or off.log)[-1500:]}"]
    out, lacking = [], set()
    for warning in sorted(set(on.warnings) - set(off.warnings) - tool.WARNINGS):
        found = MISSING.match(warning)
        if found:
            lacking.add(found.group(1))
        else:
            out.append(f"warning: {warning}")
    allowed = declared(matrix, file)
    for pair in sorted(left(on)):
        if not matches(allowed, pair) and pair[1] not in lacking:
            out.append(f"{pair[0]}: {pair[1]} stays and is not declared")
    path = str(font.resolve())
    for p in on.printed:
        for name, code, _em in p.smufl:
            # text fonts have no business with private codepoints, nor the SMuFL font with text
            if (name == path) != (0xE000 <= code <= 0xF8FF):
                out.append(f"{p.grob}: U+{code:04X} from {name}")
    return out


def problems_of_the_rows(matrix, font_id, runs, font, registry) -> list:
    """What the rows claim and their files do not show: ``runs`` is file -> run."""
    path = str(font.resolve())
    names = {g.codepoint: n for n, g in registry.glyphs.items()}
    out = []
    for row in matrix["rows"]:
        if not row["corpus"]:
            continue
        stayed = {pair for file in row["corpus"] for pair in left(runs[file])}
        for limit in row.get("limits", ()):
            for pattern in limit["emmentaler"]:
                if not any(matches([(limit["grob"], pattern)], pair) for pair in stayed):
                    out.append(f"{row['id']}: the limit {limit['grob']}: {pattern} is not observed")
        if font_id == "bravura":
            printed = {names.get(code) for file in row["corpus"] for p in runs[file].printed
                       for name, code, _em in p.smufl if name == path}
            for glyph in row["prints"]:
                if glyph not in printed:
                    out.append(f"{row['id']}: {glyph} is not printed")
    return out


def check(font_ids, keep=None, versions=tool.VERSIONS) -> int:
    matrix = load()
    registry = b.load_registry()[0]
    found = problems_of_the_matrix(matrix, registry)
    for text in found:
        print(text)
    if found:
        return 1
    sources = sorted(CORPUS.glob("*.ly"))
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(max_workers=4) as pool:
        base = Path(keep) if keep else Path(tmp)
        files = {f: tool.write_profile(f, tmp) for f in font_ids}

        def one(job):
            version, font_id, source = job
            out = base / version / (font_id or "off") / source.stem
            if font_id is None:
                text = tool.settings(*files[font_ids[0]], on=False)
            else:
                text = tool.settings(*files[font_id]) + HOOKS
            run = tool.compile_(version, [source], out, text, cwd=CORPUS)
            embedded = (run.exit_code != 0 or font_id is None
                        or tool.FONTS[font_id] in tool.pdf_fonts(out / f"{source.stem}.pdf"))
            return run, embedded

        jobs = [(v, f, s) for v in versions for f in (None, *font_ids) for s in sources]
        results = dict(zip(jobs, pool.map(one, jobs)))
    total = 0
    for version in versions:
        for font_id in font_ids:
            font, problems = files[font_id][0], []
            runs = {s.name: results[version, font_id, s][0] for s in sources}
            for source in sources:
                run, embedded = results[version, font_id, source]
                problems += [f"{source.name}: {text}" for text in problems_of_a_run(
                    matrix, source.name, run, results[version, None, source][0], font)]
                if not embedded:
                    problems.append(f"{source.name}: {tool.FONTS[font_id]} is not embedded")
            if not any(r.exit_code for r in runs.values()):
                problems += problems_of_the_rows(matrix, font_id, runs, font, registry)
            stayed = sum(len(left(r)) for r in runs.values())
            print(f"{version} {font_id}: {len(sources)} files, {stayed} Emmentaler glyphs by grob "
                  f"stay, {len(problems)} problems")
            for text in problems:
                print(f"  {text}")
            total += len(problems)
    return 1 if total else 0


HEADER = r"""# Support matrix (task 08.03)

Written by `tools/specialist_check.py matrix` from `data/mapping/support-matrix.json` and the catalogues in `08.03-catalogo/`; do not edit. `tools/specialist_check.py check` compiles `corpus/specialist` and fails if what follows is not what LilyPond 2.26.0 and 2.27.6 print.

Four different things, none of which implies another, and none of which claims that a font or the adapter conforms to SMuFL:

- **Direct access**: `\smuflGlyph` and its relatives print the glyphs of the row, whatever LilyPond does. `n/m`: how many of them the font has.
- **Mapping**: whether the adapter replaces by itself the Emmentaler glyphs of the category: `full`, `partial` (see the limits) or `none`.
- **Geometry**: `checked` by the checks of earlier contracts on real fonts; `tested` by a test that measures the result with a synthetic font; `observed` in the output of the three fonts, with no measure; `lilypond`: nothing is replaced.
- **Semantics**: `lilypond`, its input says which sign is meant; `score`, the score has to say it; `none`, the glyph is a picture.
"""


def present(catalogue, glyphs) -> str:
    if not glyphs:
        return "-"
    printable = {r["name"] for r in catalogue["glyphs"] if r["access"] != "none"}
    return f"{sum(g in printable for g in glyphs)}/{len(glyphs)}"


def document() -> bytes:
    """The text of 08.03-matrice.md, from the matrix and the versioned catalogues."""
    matrix = load()
    catalogues = {f: load(CATALOGUES / f"{f}.json") for f in tool.FONTS}
    fonts = [f"{c['font']['name']} {c['font']['version']}" for c in catalogues.values()]
    lines = [HEADER, "| Category | " + " | ".join(fonts) + " | Mapping | Geometry | Semantics |",
             "|---|" + "---:|" * len(fonts) + "---|---|---|"]
    for row in matrix["rows"]:
        glyphs = [*row["prints"], *row.get("byName", ())]
        lines.append(f"| {row['title']} | " + " | ".join(present(c, glyphs) for c in catalogues.values())
                     + f" | {row['mapping']} | {row['geometry']} | {row['semantics']} |")
    lines += ["", "## Notes and limits", ""]
    for row in matrix["rows"]:
        lines += [f"### {row['title']}", ""]
        if row["corpus"]:
            lines += ["Corpus: " + ", ".join(f"`{f}`" for f in row["corpus"]) + ".", ""]
        if "note" in row:
            lines += [row["note"], ""]
        for limit in row.get("limits", ()):
            names = ", ".join(f"`{n}`" for n in limit["emmentaler"])
            lines.append(f"- `{limit['grob']}` keeps Emmentaler for {names}. {limit['reason']}")
        for entry in row.get("movedStems", ()):
            styles = ", ".join(f"`{s}`" for s in entry["styles"])
            names = " and ".join(tool.FONTS[f] for f in entry["fonts"])
            lines.append(f"- With {names} the stem of the heads of style {styles} is not on the side where "
                         f"LilyPond puts it. {entry['reason']}")
        if "leftGrobs" in row:
            lines.append("- Grobs that keep Emmentaler: " + ", ".join(f"`{g}`" for g in row["leftGrobs"]) + ".")
        if row.get("limits") or "movedStems" in row or "leftGrobs" in row:
            lines.append("")
    lines += ["## Glyphs of the fonts' own, alternates and ligatures", "",
              "Never chosen by the mapping: they are reached by name (`\\smuflGlyph`, `\\smuflAlternate`, "
              "`\\smuflLigature`, `smufl.NAME` in an alteration table), and need the variants file.", "",
              "| Font | own, printable | own, not printable | glyphs with alternates | ligatures declared | "
              "ligatures printable |", "|---|---:|---:|---:|---:|---:|"]
    for name, catalogue in zip(fonts, catalogues.values()):
        counts = catalogue["counts"]
        lines.append(f"| {name} | {counts['own']['variants']} | {counts['own']['none']} | "
                     f"{counts['withAlternates']} | {counts['ligatures']['declared']} | "
                     f"{counts['ligatures']['printable']} |")
    return ("\n".join(lines) + "\n").encode("utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    one = sub.add_parser("check")
    one.add_argument("--font", action="append", choices=sorted(tool.FONTS))
    one.add_argument("--keep", help="directory for the output of the compilations")
    sub.add_parser("matrix").add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "matrix":
        data = document()
        if not args.check:
            DOCUMENT.write_bytes(data)
            print(f"{DOCUMENT.relative_to(ROOT)}: {len(data)} bytes")
            return 0
        same = DOCUMENT.is_file() and DOCUMENT.read_bytes() == data
        print(f"{DOCUMENT.relative_to(ROOT)}: {'up to date' if same else 'DIFFERS'}")
        return 0 if same else 1
    try:
        return check(args.font or sorted(tool.FONTS), args.keep)
    except FileNotFoundError as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
