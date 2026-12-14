#!/usr/bin/env python3
"""Spike 01.03 (NOT production): measure the feasibility of a data-driven adapter.

  run.py fetch   clone SMuFL at the pinned commit (data/smufl/pins.json), check hashes
  run.py run     generate data, compile every case on both LilyPond versions,
                 write results.json and logs/

Needs the fonts and LilyPond builds prepared by tasks 01.01 and 01.02
(`tools/baseline.py fetch`, `experiments/01.02/run.py fetch`). LilyPond runs in
the same macOS sandbox as 01.02: no network, writes only to its work directory.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CACHE = ROOT / ".cache"
SPEC = CACHE / "smufl-spec"
FONTS = CACHE / "fonts"
WORK = CACHE / "exp-01.03"
PINS = json.loads((ROOT / "data" / "smufl" / "pins.json").read_text(encoding="utf-8"))
SOURCES = json.loads((ROOT / "audit" / "sources.json").read_text(encoding="utf-8"))
VERSIONS = ("2.26.0", "2.27.6")
PROFILES = {"bravura": "Bravura/bravura", "leland": "Leland/leland",
            "petaluma": "Petaluma/petaluma"}
CASES = ("emmentaler", "bravura", "leland", "petaluma", "fallback",
         "hostile-readeval", "hostile-types", "hostile-oversize")
SVG_CASES = ("bravura",)
BENCH = ("bench-emmentaler", "bench-bravura")
BENCH_RUNS = 3


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fetch(_args):
    if not SPEC.exists():
        subprocess.run(["git", "clone", "--quiet", PINS["repository"], str(SPEC)], check=True)
    subprocess.run(["git", "-C", str(SPEC), "checkout", "--quiet", PINS["commit"]], check=True)
    check_inputs()
    print("SMuFL", PINS["smuflVersion"], PINS["commit"], "ok")


def check_inputs():
    head = subprocess.run(["git", "-C", str(SPEC), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    if head != PINS["commit"]:
        sys.exit(f"smufl-spec: HEAD {head} differs from pinned {PINS['commit']}")
    for name, item in PINS["files"].items():
        if sha256(SPEC / name) != item["sha256"]:
            sys.exit(f"checksum mismatch: {name}")
    for name, item in SOURCES["files"].items():
        if name.startswith("meta/") and sha256(FONTS / name) != item["sha256"]:
            sys.exit(f"checksum mismatch: {name} (run experiments/01.02/run.py fetch)")


def generate(out):
    """Generate mapping and profiles; return their hashes. Run twice to prove determinism."""
    gen = [sys.executable, "-I", str(HERE / "gen_profile.py")]
    glyphnames = str(SPEC / "metadata" / "glyphnames.json")
    mapping = str(HERE / "mapping.json")
    def meta(key):
        return str(FONTS / "meta" / f"{key}_metadata.json")

    jobs = {"mapping.scm": (["mapping", mapping, glyphnames], [])}
    for key, path in PROFILES.items():
        jobs[f"profile-{key}.scm"] = (["profile", meta(path), glyphnames, mapping], [])
    jobs["profile-dropped.scm"] = (["profile", meta(PROFILES["bravura"]), glyphnames, mapping],
                                   ["--drop", "noteheadWhole", "--drop", "restHalf"])
    hashes = {}
    for name, (positional, options) in jobs.items():
        target = out / name
        subprocess.run([*gen, *positional, str(target), *options], check=True)
        hashes[name] = sha256(target)
    return hashes


def embedded_fonts(pdf):
    data = pdf.read_bytes()
    chunks = [data]
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            chunks.append(zlib.decompress(match.group(1)))
        except zlib.error:
            pass
    names = set()
    for chunk in chunks:
        names.update(re.findall(rb"/(?:BaseFont|FontName)\s*/(?:[A-Z]{6}\+)?([A-Za-z0-9_-]+)", chunk))
    return sorted(n.decode() for n in names if not n.startswith((b"C059", b"Nimbus", b"TeXGyre")))


def sandbox_profile(writable):
    paths = " ".join(f'(subpath "{os.path.realpath(p)}")' for p in writable)
    return ('(version 1)(allow default)(deny network*)(deny file-write*)'
            f'(allow file-write* {paths} (literal "/dev/null"))')


def scrub(text):
    return text.replace(str(ROOT), "<repo>").replace(str(Path.home()), "<home>")


def exe(version):
    return CACHE / "lilypond" / version / "darwin-x86_64" / f"lilypond-{version}" / "bin" / "lilypond"


def prepare(version, case, data):
    work = WORK / version / case
    shutil.rmtree(work, ignore_errors=True)
    (work / "home").mkdir(parents=True)
    for source in ("music.ily", f"{case}.ly"):
        shutil.copyfile(HERE / "cases" / source, work / source)
    shutil.copyfile(HERE / "smufl-spike.ily", work / "smufl-spike.ily")
    for item in data.iterdir():
        shutil.copyfile(item, work / item.name)
    for name in ("readeval", "types"):
        shutil.copyfile(HERE / "cases" / f"hostile-{name}.scm", work / f"profile-hostile-{name}.scm")
    # 5 MiB of whitespace before a valid profile: must be refused by size
    (work / "profile-hostile-oversize.scm").write_text(
        " " * (5 * 1024 * 1024) + (data / "profile-bravura.scm").read_text(encoding="utf-8"))
    lines = [f'#(ly:font-config-add-directory "{FONTS / "otf"}")',
             '#(define spike-mapping "mapping.scm")']
    for key in (*PROFILES, "dropped", "hostile-readeval", "hostile-types", "hostile-oversize"):
        lines.append(f'#(define spike-profile-{key} "profile-{key}.scm")')
    (work / "paths.ily").write_text("\n".join(lines) + "\n")
    return work


def lilypond(version, work, case, *options):
    command = [str(exe(version)), *options, "-dno-point-and-click", "-o", case, f"{case}.ly"]
    env = {"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C", "HOME": str(work / "home"),
           "TMPDIR": tempfile.gettempdir()}
    start = time.monotonic()
    result = subprocess.run(
        ["/usr/bin/sandbox-exec", "-p", sandbox_profile([work, tempfile.gettempdir()]), *command],
        cwd=work, env=env, capture_output=True, text=True, errors="replace", timeout=900)
    return result, time.monotonic() - start, command


def parse_spike(log):
    out = []
    for line in re.findall(r"^SPIKE (.*)$", log, re.M):
        fields = line.split()
        entry = {"kind": fields[0], "args": [f for f in fields[1:] if "=" not in f]}
        entry.update(f.split("=", 1) for f in fields[1:] if "=" in f)
        out.append(entry)
    return out


def write_log(name, command, result):
    text = scrub(result.stdout + result.stderr)
    (HERE / "logs" / f"{name}.log").write_text(
        f"$ {scrub(' '.join(command))}\n{text}exit={result.returncode}\n")
    return text


def run_case(version, case, data):
    work = prepare(version, case, data)
    result, _, command = lilypond(version, work, case, "--pdf")
    log = write_log(f"{case}-{version}", command, result)
    pdf = work / f"{case}.pdf"
    entry = {"case": case, "version": version, "exitCode": result.returncode,
             "pdf": pdf.exists(), "warnings": len(re.findall(r"\bwarning:", log)),
             "embeddedFonts": embedded_fonts(pdf) if pdf.exists() else [],
             "spike": parse_spike(log),
             "pwned": (work / "PWNED").exists()}
    if case in SVG_CASES:
        entry["svg"] = {}
        for label, options in (("svg", ["--svg"]), ("svg-cairo", ["--svg", "-dbackend=cairo"])):
            for old in work.glob("*.svg"):
                old.unlink()
            result, _, command = lilypond(version, work, case, *options)
            log = write_log(f"{case}-{version}-{label}", command, result)
            data_svg = "".join(f.read_text(errors="replace") for f in sorted(work.glob("*.svg")))
            entry["svg"][label] = {
                "exitCode": result.returncode,
                "textElements": len(re.findall(r"<text\b", data_svg)),
                "fontFamilies": sorted(set(re.findall(r'font-family="([^"]+)"', data_svg))),
                "paths": len(re.findall(r"<path\b", data_svg)),
                "warnings": len(re.findall(r"\bwarning:", log))}
    result, _, command = lilypond(version, work, case, "--png", "-dresolution=110")
    preview = CACHE / "preview" / "01.03"
    preview.mkdir(parents=True, exist_ok=True)
    for png in work.glob(f"{case}*.png"):
        shutil.copyfile(png, preview / f"{version}-{png.name}")
    return entry


def bench(version, data):
    out = {}
    for case in BENCH:
        work = prepare(version, case, data)
        times = []
        for _ in range(BENCH_RUNS):
            result, seconds, command = lilypond(version, work, case, "--pdf")
            if result.returncode != 0:
                write_log(f"{case}-{version}", command, result)
                sys.exit(f"benchmark {case} failed on {version}")
            times.append(round(seconds, 2))
        write_log(f"{case}-{version}", command, result)
        out[case] = {"seconds": times, "median": statistics.median(times)}
    out["overhead"] = round(out["bench-bravura"]["median"] / out["bench-emmentaler"]["median"] - 1, 3)
    return out


def run(_args):
    check_inputs()
    (HERE / "logs").mkdir(exist_ok=True)
    first, second = WORK / "data-1", WORK / "data-2"
    for d in (first, second):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    hashes = generate(first)
    deterministic = hashes == generate(second)
    results = {"smufl": {"version": PINS["smuflVersion"], "commit": PINS["commit"]},
               "generated": hashes, "deterministic": deterministic,
               "cases": [run_case(v, c, first) for c in CASES for v in VERSIONS],
               "bench": {v: bench(v, first) for v in VERSIONS}}
    (HERE / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print("deterministic generation:", deterministic)
    for r in results["cases"]:
        kinds = sorted({s["kind"] for s in r["spike"]})
        print(f"{r['case']:18} {r['version']} exit={r['exitCode']} warn={r['warnings']:2} "
              f"fonts={','.join(r['embeddedFonts'])} spike={','.join(kinds)} pwned={r['pwned']}")
    for v, b in results["bench"].items():
        print(v, json.dumps(b))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("fetch", "run"))
    args = parser.parse_args()
    {"fetch": fetch, "run": run}[args.command](args)
