#!/usr/bin/env python3
"""SVG.01: what every strategy costs. Run it alone: nothing else may load the machine.

  bench.py --out DIR [--version V ...] [--repeat N] [--bars N ...] [--json FILE]

Scores made here: ``bars`` bars for two staves, notes, accidentals, articulations and dynamics
that never come in the same order twice. ``repeated`` is the same note over and over. For each
score every variant is compiled ``repeat`` times, the variants in turn, so that a slow moment of
the machine does not fall on one of them. Reported: median and spread of the elapsed time, peak
resident memory (``/usr/bin/time -l``), size, gzip, elements, outlines, instances. ``plain`` is
LilyPond without the adapter. The svg backend of 2.26.0 searches the whole SVG font again for each
glyph: ``svgfont`` and ``native-use`` take there more than 15 s a page, so they run twice, on the
first score only. This is not the M7 metric, which stays that of adapter_check.py.
"""

import argparse
import json
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import inspect_svg  # noqa: E402
import proto  # noqa: E402

VARIANTS = ("plain", "text", "path", "path-cairo", "svgfont", "native-use", "cairo")
SLOW = {("2.26.0", "svgfont"), ("2.26.0", "native-use")}
PITCHES = "c d ees fis g aes b c' cis' d' e' f'".split()
MARKS = ("", "-.", "", "->", "\\mf", "", "\\trill", "", "\\p", "-_", "")


def bar(n, high):
    out = []
    for i in range(6):
        k = n * 7 + i * 5 + n // 3
        pitch = PITCHES[k % len(PITCHES)] + ("'" if high else ",")
        pitch = pitch.replace("',", "")
        out.append(f"{pitch}{('4', '8', '8', '4', '8', '8')[i]}{MARKS[(k + n) % len(MARKS)]}")
    return " ".join(out)


def score(bars):
    staves = [" | ".join(bar(n, high) for n in range(bars)) for high in (True, False)]
    return ('\\version "2.26.0"\n\\header { tagline = ##f }\n\\score { << '
            f"\\new Staff {{ {staves[0]} }} \\new Staff {{ \\clef bass {staves[1]} }} >> }}\n")


def repeated(bars):
    return ('\\version "2.26.0"\n\\header { tagline = ##f }\n'
            f"\\score {{ \\new Staff {{ \\repeat unfold {bars} {{ cis''16 \\repeat unfold 15 {{ c''16-. }} }} }} }}\n")


def one(variant, version, source, out, work):
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.svg"):
        old.unlink()
    plain = variant == "plain"
    name = "text" if plain else variant
    binary = proto.patched_tree(version, work) if variant == "native-use" else proto.baseline.binary(version)
    settings = out / "settings.ily"
    settings.write_text('\\version "2.26.0"\n' if plain else
                        proto.settings(proto.LILYPOND[name], ["bravura"], work, keep=variant != "cairo"), "utf-8")
    env = proto.baseline.clean_env()
    env["GUILE_AUTO_COMPILE"] = "0"
    command = ["/usr/bin/time", "-l", str(binary), *(["-dbackend=cairo"] if variant == "cairo" else []), "--svg",
               f"-dinclude-settings={settings}", f"-I{work}", "-o", str(out), str(source)]
    start = time.perf_counter()
    r = subprocess.run(command, cwd=out, env=env, capture_output=True, text=True, errors="replace")
    elapsed = time.perf_counter() - start
    if r.returncode:
        raise SystemExit(f"{variant} {version}: exit {r.returncode}\n{r.stderr[-2000:]}")
    return elapsed, int(re.search(r"(\d+)\s+maximum resident set size", r.stderr)[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", required=True)
    parser.add_argument("--version", action="append", choices=proto.adapter.VERSIONS)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--bars", type=int, action="append")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    out = Path(args.out).resolve()
    work, fonts = proto.prepare(out / "work", ["bravura"])
    scores = {f"varied-{n}": score(n) for n in args.bars or (16, 64)}
    scores["repeated-50"] = repeated(50)
    table = {}
    for version in args.version or proto.adapter.VERSIONS:
        proto.patched_tree(version, work)
        for index, (name, text) in enumerate(scores.items()):
            variants = [v for v in VARIANTS if (version, v) not in SLOW or index == 0]
            source = out / f"{name}.ly"
            source.write_text(text, encoding="utf-8")
            base = out / version / name
            times = {v: [] for v in variants}
            for turn in range(args.repeat):
                for v in variants:
                    if (version, v) in SLOW and turn > 1:
                        continue
                    times[v].append(one(v, version, source, base / v, work))
            loaded = {"Bravura": fonts["bravura"]}
            rows = {}
            for v in (*variants, "use", "font-woff"):
                if v in times:
                    seconds, memory = zip(*times[v])
                    row = {"seconds": statistics.median(seconds), "min": min(seconds), "max": max(seconds),
                           "memory_mb": statistics.median(memory) / 2**20}
                else:                                   # the rewriting alone, on the files of `text`
                    spent = []
                    for _ in range(args.repeat):
                        start = time.perf_counter()
                        proto.rewrite(v, proto.pages(base / "text"), base / v, loaded)
                        spent.append(time.perf_counter() - start)
                    row = {"rewrite_seconds": statistics.median(spent)}
                s = inspect_svg.structure(base / v)
                pages = len(proto.pages(base / v))
                row.update(pages=pages, bytes=s["bytes"], gzip=s["gzip"], elements=s["elements"],
                           uses=s.get("_use", 0), paths=s.get("_path", 0))
                rows[v] = {k: round(x, 3) if isinstance(x, float) else x for k, x in row.items()}
                print(version, name, v, json.dumps(rows[v]), flush=True)
            table.setdefault(version, {})[name] = rows
    if args.json:
        args.json.write_text(json.dumps({"repeat": args.repeat, "scores": table}, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
