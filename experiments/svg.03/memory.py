#!/usr/bin/env python3
"""SVG.03: where the extra peak memory of the adapter on a short score comes from.

  memory.py --out DIR [--repeat N] [--json FILE]      run it alone

The 16-bar and 64-bar scores of ``bench.py``, ``lilypond --svg``, peak resident memory of
``/usr/bin/time -l`` (median of ``repeat`` runs, the cases in turn). Each case takes one step of
the adapter away, or adds one, by redefining a procedure for that document only:

  keep        adapter, ``svg-text keep``: the outline file is never read
  read        keep, then the outline file read and validated by the restricted reader
  read-check  read, then every string checked by ``smufl::path?``; the result is dropped
  nocheck     adapter with outlines, ``smufl::path?`` accepting everything
  adapter     adapter with outlines, as released
  path        prototype of SVG.01: its own file, only the codepoints of the mapping

for Bravura (1.65 MB of outlines) and Leland (0.28 MB). Needs .cache; macOS.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools"), str(ROOT / "experiments" / "svg.01")]

import adapter_check as adapter  # noqa: E402
import bench  # noqa: E402
import proto  # noqa: E402

CASES = ("keep", "read", "read-check", "nocheck", "adapter", "path")


def settings(case, font_id, work) -> str:
    if case == "path":
        return proto.variant_settings("path", font_id, work)
    directory = ROOT / "adapter" / "ly" / "smufl"
    profile = work / "adapter" / f"{font_id}.smufl.scm"
    text = adapter.settings(adapter.OTF / f"{adapter.FONTS[font_id]}.otf", profile, probe=False)
    if case in ("keep", "read", "read-check"):
        text = text.replace("\\smuflLoad", "\\smuflSet svg-text keep\n\\smuflLoad", 1)
    if case == "nocheck":
        text = text.replace("\\smuflLoad", "#(smufl::load-code)\n#(set! smufl::path? (lambda (text) #t))\n\\smuflLoad", 1)
    if case in ("read", "read-check"):
        read = (f"(smufl-profile:load {proto.scheme(profile.parent / f'{font_id}.outlines.scm')} "
                f"(smufl-profile:load-schema {proto.scheme(directory / 'outlines-schema-1.scm')}))")
        body = f"(define svg03-read {read})"
        if case == "read-check":
            body += ("\n(define svg03-bad (length (filter (lambda (g) (not (smufl::path? (cadr g)))) "
                     "(cdr (assq 'glyphs (cddr svg03-read))))))")
        text += f"#(begin {body})\n"
    return text


def peak(version, source, text, out) -> float:
    out.mkdir(parents=True, exist_ok=True)
    (out / "settings.ily").write_text(text, encoding="utf-8")
    env = proto.baseline.clean_env()
    env["GUILE_AUTO_COMPILE"] = "0"
    result = subprocess.run(
        ["/usr/bin/time", "-l", str(proto.baseline.binary(version)), "--svg",
         f"-dinclude-settings={out / 'settings.ily'}", f"-I{out.parents[2] / 'work'}", "-o", str(out), str(source)],
        cwd=out, env=env, capture_output=True, text=True, errors="replace")
    if result.returncode or "warning: smufl" in result.stderr:
        raise SystemExit(f"{version} {out.name}: exit {result.returncode}\n{result.stderr[-2000:]}")
    return int(re.search(r"(\d+)\s+maximum resident set size", result.stderr)[1]) / 2**20


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repeat", type=int, default=7)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    out = args.out.resolve()
    work, _ = proto.prepare(out / "work", ["bravura", "leland"])
    scores = {"varied-16": bench.score(16), "varied-64": bench.score(64)}
    table = {}
    for name, text in scores.items():
        (out / f"{name}.ly").write_text(text, encoding="utf-8")
    for version in adapter.VERSIONS:
        for font_id in ("bravura", "leland"):
            for name in scores:
                found = {c: [] for c in CASES}
                for _ in range(args.repeat):
                    for case in CASES:
                        found[case].append(peak(version, out / f"{name}.ly", settings(case, font_id, work),
                                                out / version / f"{font_id}-{name}" / case))
                row = {c: {"median": round(statistics.median(v), 1), "min": round(min(v), 1),
                           "max": round(max(v), 1)} for c, v in found.items()}
                table[f"{version}/{font_id}/{name}"] = row
                print(version, font_id, name, " ".join(f"{c}={v['median']}" for c, v in row.items()), flush=True)
    if args.json:
        args.json.write_text(json.dumps({"repeat": args.repeat, "memory_mb": table}, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
