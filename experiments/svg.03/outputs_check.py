#!/usr/bin/env python3
"""SVG.03: ``-dcrop``, ``-dpreview`` and ``lilypond-book`` with the svg backend and the outlines.

  outputs_check.py --out DIR [--font ID ...] [--version V ...] [--json FILE]

Each case is compiled three times: by the adapter with the outlines, by the adapter with
``svg-text keep``, and by LilyPond without the adapter. It passes when the three write the same
files; the first has no private codepoint, has a path for each glyph that the second writes as
text, is otherwise that file byte for byte (``output_check.without_glyphs``), and has as many
``textedit`` links as the third. ``lilypond-book`` is run for HTML with ``--process='lilypond
--svg'``: the image references of its HTML that no file answers are reported, not judged, being
the same without the adapter.

Needs .cache (binaries and fonts). Exit codes: 0 ok, 1 problems.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

import adapter_check as adapter  # noqa: E402
import baseline  # noqa: E402
import output_check as output  # noqa: E402

SCORES = [ROOT / "corpus" / "output" / "smoke.ly", ROOT / "corpus" / "essential" / "09-system.ly"]
# -dcrop, -dpreview: LilyPond options; "book": lilypond-book, without and with point-and-click
CASES = {"crop": ("-dcrop",), "preview": ("-dpreview",), "book": (), "book-links": ("-dpoint-and-click",)}
BOOK = """<html><body>
<lilypond fragment relative=2>c4-.\\mf d8 e16 fis g4-> r | bes2\\fermata b\\trill | \\bar "|."</lilypond>
<lilypond>\\relative c'' { \\clef bass \\key d \\major \\time 3/4 c,8[ d e f] g4 | << { a'2. } \\\\ { c,4 e g } >> }</lilypond>
</body></html>
"""
KINDS = ("outlines", "text", "plain")


def settings(kind, font_id, profiles) -> str:
    if kind == "plain":
        return '\\version "2.26.0"\n'
    text = adapter.settings(adapter.OTF / f"{adapter.FONTS[font_id]}.otf",
                            profiles / f"{font_id}.smufl.scm", probe=False)
    return text.replace("\\smuflLoad", output.SVG_TEXT + "\\smuflLoad", 1) if kind == "text" else text


def run(command, cwd):
    env = baseline.clean_env()
    env["GUILE_AUTO_COMPILE"] = "0"
    result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, errors="replace",
                            timeout=900)
    if result.returncode:
        raise RuntimeError(f"exit {result.returncode}: {result.stderr[-600:]}")
    return result


def compile_case(version, font_id, case, source, kind, work, profiles):
    """Directory with the files of one run."""
    out = work / kind
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    include = work / f"{kind}.ily"
    include.write_text(settings(kind, font_id, profiles), encoding="utf-8")
    binary = baseline.binary(version)
    args = CASES[case]
    if case.startswith("book"):
        document = work / "doc.htmly"
        document.write_text(BOOK, encoding="utf-8")
        process = " ".join([str(binary), "--svg", *args, f"-dinclude-settings={include}"])
        run([str(binary.parent / "lilypond-book"), "-f", "html", "-o", str(out), f"--process={process}",
             str(document)], work)
    else:
        run([str(binary), "--svg", "-dpoint-and-click", *args, f"-dinclude-settings={include}", "-o", str(out),
             str(source)], out)
    return out


def files(directory) -> dict:
    return {str(p.relative_to(directory)): p for p in sorted(directory.rglob("*.svg"))}


def private(text) -> int:
    return sum(0xE000 <= ord(c) <= 0xF8FF for c in text)


def glyph_paths(text) -> int:
    return len(re.findall(r'<path stroke-width="0" ', text))


def one(job):
    version, font_id, case, source, out, profiles = job
    name = f"{version}/{font_id}/{case}/{source.stem if source else 'doc'}"
    work = out / name
    work.mkdir(parents=True, exist_ok=True)
    made = {k: compile_case(version, font_id, case, source, k, work, profiles) for k in KINDS}
    found = {k: files(made[k]) for k in KINDS}
    problems, row = [], {"files": sorted(found["outlines"]), "glyphs": 0, "links": {k: 0 for k in KINDS}}
    if not found["outlines"] or len({tuple(found[k]) for k in KINDS}) != 1:
        problems.append(f"files differ: { {k: sorted(v) for k, v in found.items()} }")
    for file in found["outlines"]:
        text = {k: found[k][file].read_text(encoding="utf-8") for k in KINDS if file in found[k]}
        for kind, value in text.items():
            row["links"][kind] += value.count('xlink:href="textedit:')
        if "text" not in text:
            continue
        glyphs = private(text["text"])
        row["glyphs"] += glyphs
        if private(text["outlines"]):
            problems.append(f"{file}: private codepoints left")
        if glyph_paths(text["outlines"]) != glyphs:
            problems.append(f"{file}: {glyph_paths(text['outlines'])} paths for {glyphs} glyphs")
        if output.without_glyphs(found["outlines"][file]) != output.without_glyphs(found["text"][file]):
            problems.append(f"{file}: differs from svg-text in more than the glyphs")
    if not row["glyphs"]:
        problems.append("no SMuFL glyph in any file")
    if row["links"]["outlines"] != row["links"]["plain"]:
        problems.append(f"links {row['links']}")
    if case.startswith("book"):
        row["html_images_without_a_file"] = {
            k: sum(not (made[k] / ref).is_file()
                   for page in made[k].glob("*.html") for ref in re.findall(r'src="([^"]+)"', page.read_text()))
            for k in KINDS}
    row["problems"] = problems
    return name, row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--font", action="append", choices=sorted(adapter.FONTS))
    parser.add_argument("--version", action="append", choices=adapter.VERSIONS)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    out = args.out.resolve()
    profiles = out / "profiles"
    profiles.mkdir(parents=True, exist_ok=True)
    fonts = args.font or sorted(adapter.FONTS)
    for font_id in fonts:
        adapter.write_profile(font_id, profiles)
        adapter.write_outlines(font_id, profiles)
    jobs = [(v, f, c, s, out, profiles) for v in (args.version or adapter.VERSIONS) for f in fonts for c in CASES
            for s in ([None] if c.startswith("book") else SCORES)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        table = dict(pool.map(one, jobs))
    for name, row in table.items():
        print(name, "NO" if row["problems"] else "ok", f"files={len(row['files'])} glyphs={row['glyphs']}",
              f"links={row['links']}", row.get("html_images_without_a_file", ""), row["problems"][:2] or "")
    bad = sum(bool(r["problems"]) for r in table.values())
    print(f"{len(table)} cases, {bad} with problems")
    if args.json:
        args.json.write_text(json.dumps(table, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
