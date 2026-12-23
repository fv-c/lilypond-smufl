#!/usr/bin/env python3
"""What it costs to check every outline before anything is drawn (SVG.02).

    python3 preflight_cost.py [--base REV] [--repeat N] [--json FILE]

Two measures, for the three pinned fonts and both versions of LilyPond. ``check``: the time of
``smufl::path?`` on every string of the outline file, inside LilyPond. ``compile``: the time of
``lilypond --svg`` with the adapter of the working tree and with that of ``REV``, which read a
string only when its glyph was first drawn, one after the other on the same scores of
bench.py, ``repeat`` times. Run it alone, on an idle machine.
"""

import argparse
import json
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402
import proto  # noqa: E402

import invariance_check  # noqa: E402
import profile_corpus  # noqa: E402
from smufl_core import outlinefile  # noqa: E402

adapter, baseline = proto.adapter, proto.baseline
BASE = "87485c0aa8801b935a359182ed9f1cea2eda8aa0"     # outlines read when first drawn

DRIVER = r"""\version "2.24.0"
#(load %(profile)s)
#(load %(outlines)s)
#(define schema (smufl-profile:load-schema %(schema)s))
#(for-each
  (lambda (name file)
    (let* ((found (smufl-profile:load file schema))
           (texts (map cadr (cdr (assq 'glyphs (cddr found))))))
      (do ((turn 0 (+ turn 1))) ((= turn %(repeat)d))
        (let* ((start (get-internal-real-time))
               (bad (length (filter (lambda (text) (not (smufl::path? text))) texts))))
          (format (current-error-port) "CHECK ~a ~a ~a ~a\n" name (length texts) bad
                  (exact->inexact (/ (- (get-internal-real-time) start)
                                     internal-time-units-per-second)))))))
  (list %(names)s) (list %(files)s))
"""


def check_times(version, outlines, repeat, work) -> dict:
    directory = proto.ROOT / "adapter" / "ly" / "smufl"
    quote = profile_corpus.scheme_string
    source = work / "driver.ly"
    source.write_text(DRIVER % {
        "profile": quote(directory / "profile.scm"), "outlines": quote(directory / "outlines.scm"),
        "schema": quote(directory / "outlines-schema-1.scm"), "repeat": repeat,
        "names": " ".join(quote(n) for n in outlines), "files": " ".join(quote(p) for p in outlines.values())},
        encoding="utf-8")
    run = subprocess.run([str(baseline.binary(version)), "-dno-print-pages", "-o", str(work / "driver"),
                          str(source)], cwd=work, env=baseline.clean_env(), capture_output=True,
                         text=True, errors="replace")
    if run.returncode:
        raise SystemExit(f"{version}: {run.stderr[-2000:]}")
    found = {}
    for name, glyphs, bad, seconds in re.findall(r"CHECK (\w+) (\d+) (\d+) (\S+)$", run.stderr, re.M):
        if int(bad):
            raise SystemExit(f"{version} {name}: {bad} strings refused")
        found.setdefault(name, {"glyphs": int(glyphs), "times": []})["times"].append(float(seconds))
    return {n: {"glyphs": v["glyphs"], "seconds": round(statistics.median(v["times"]), 4)}
            for n, v in found.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base", default=BASE)
    parser.add_argument("--repeat", type=int, default=7)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        adapters = {"before": invariance_check.export_adapter(args.base, work / "base"),
                    "after": adapter.ADAPTER}
        fonts, outlines, settings = sorted(adapter.FONTS), {}, {}
        for font_id in fonts:
            (work / font_id).mkdir()
            font, profile_file = adapter.write_outlines(font_id, work / font_id)
            outlines[font_id] = outlinefile.name_for(profile_file)
            for side, ily in adapters.items():
                text = adapter.settings(font, profile_file, probe=False)
                settings[side, font_id] = work / f"{side}-{font_id}.ily"
                settings[side, font_id].write_text(
                    text.replace(adapter.scheme_string(adapter.ADAPTER), adapter.scheme_string(ily)), "utf-8")
        scores = {"16 bars": bench.score(16), "256 bars": bench.score(256)}
        for n, text in enumerate(scores.values()):
            (work / f"score{n}.ly").write_text(text, encoding="utf-8")
        report = {"base": args.base, "repeat": args.repeat, "check": {}, "compile": {}}
        for version in adapter.VERSIONS:
            report["check"][version] = check_times(version, outlines, args.repeat, work)
            for name, found in report["check"][version].items():
                print(f"{version} {name}: check of {found['glyphs']} strings {found['seconds']:.3f} s", flush=True)
            for n, score in enumerate(scores):
                for font_id in fonts:
                    times = {side: [] for side in adapters}
                    for _ in range(args.repeat):
                        for side in adapters:               # one after the other, one process at a time
                            command = [str(baseline.binary(version)), "--svg",
                                       f"-dinclude-settings={settings[side, font_id]}",
                                       "-o", str(work / "out"), str(work / f"score{n}.ly")]
                            start = time.perf_counter()
                            run = subprocess.run(command, cwd=work, env=baseline.clean_env(),
                                                 capture_output=True, text=True, errors="replace")
                            times[side].append(time.perf_counter() - start)
                            if run.returncode or "smufl:" in run.stderr:
                                raise SystemExit(f"{version} {font_id} {side}: {run.stderr[-2000:]}")
                    row = {side: {"seconds": round(statistics.median(v), 3), "min": round(min(v), 3),
                                  "max": round(max(v), 3)} for side, v in times.items()}
                    report["compile"].setdefault(version, {}).setdefault(score, {})[font_id] = row
                    before, after = row["before"]["seconds"], row["after"]["seconds"]
                    print(f"{version} {score} {font_id}: before {before:.3f} s, after {after:.3f} s, "
                          f"{(after - before) * 1000:+.0f} ms ({(after / before - 1) * 100:+.1f} %)", flush=True)
    if args.json:
        args.json.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
