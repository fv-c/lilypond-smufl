#!/usr/bin/env python3
"""Task 01.02 experiments: try each SMuFL alternative on the pinned LilyPond builds.

  run.py fetch   clone the audited repositories and fonts at the pinned revisions
  run.py run     compile every case, write results.json and logs/

Third-party Scheme code runs inside a macOS sandbox: no network, writes only to
the work directory and the temporary directory, throw-away HOME.
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CACHE = ROOT / ".cache"
ECO = CACHE / "eco"
FONTS = CACHE / "fonts"
WORK = CACHE / "exp-01.02"
SOURCES = json.loads((ROOT / "audit" / "sources.json").read_text(encoding="utf-8"))
VERSIONS = ("2.26.0", "2.27.6")

SVG_CASES = ("esmuflily-bravura", "cosmufl-bravura", "native-emmentaler", "bmusicfonts-datadir")

INCLUDES = {
    "esmuflily": ["esmuflily/ly", "ekmelily/ly"],
    "ekmelily": ["ekmelily/ly"],
    "cosmufl": ["esmuflily/ly", "ekmelily/ly"],
    "lilysmufl-openlilylib": ["openlilylib-snippets/custom-music-fonts/smufl"],
    "lyp-smufl": ["lyp-smufl"],
    "lilysmufl-nhthn": ["lilysmufl"],
    "smufl-example": ["smufl-example"],
    "bmusicfonts": ["bmusicfonts"],
    "native": [],
}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fetch(_args):
    for name, repo in SOURCES["repositories"].items():
        target = ECO / name
        if not target.exists():
            subprocess.run(["git", "clone", "--quiet", repo["url"], str(target)], check=True)
            subprocess.run(["git", "-C", str(target), "checkout", "--quiet",
                            repo["commit"]], check=True)
    for name, item in SOURCES["files"].items():
        target = FONTS / name
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            if "url" in item:
                subprocess.run(["curl", "--fail", "--silent", "--location", "--proto",
                                "=https", "--output", str(target), item["url"]], check=True)
            else:
                repo, inner = item["from"].split(":", 1)
                shutil.copyfile(ECO / repo / inner, target)
        if sha256(target) != item["sha256"]:
            sys.exit(f"checksum mismatch: {target}")
    check_repositories()


def check_repositories():
    for name, repo in SOURCES["repositories"].items():
        head = subprocess.run(["git", "-C", str(ECO / name), "rev-parse", "HEAD"],
                              capture_output=True, text=True, check=True).stdout.strip()
        if head != repo["commit"]:
            sys.exit(f"{name}: HEAD {head} differs from pinned {repo['commit']}")


def embedded_fonts(pdf):
    """Base names of the fonts embedded in a PDF (subset prefix removed)."""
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
    return sorted(n.decode() for n in names)


def sandbox_profile(writable):
    paths = " ".join(f'(subpath "{os.path.realpath(p)}")' for p in writable)
    return ('(version 1)(allow default)(deny network*)(deny file-write*)'
            f'(allow file-write* {paths} (literal "/dev/null"))')


def scrub(text):
    return text.replace(str(ROOT), "<repo>").replace(str(Path.home()), "<home>")


def run_case(case, version):
    family = next(k for k in INCLUDES if case.stem.startswith(k))
    work = WORK / version / case.stem
    shutil.rmtree(work, ignore_errors=True)
    home = work / "home"
    home.mkdir(parents=True)
    for source in (case, HERE / "cases" / "music.ily"):
        shutil.copyfile(source, work / source.name)
    (work / "fontdir.ily").write_text(
        f'#(ly:font-config-add-directory "{FONTS / "otf"}")\n'
        f'#(define smufl-meta "{FONTS / "meta"}")\n')
    exe = CACHE / "lilypond" / version / "darwin-x86_64" / f"lilypond-{version}" / "bin" / "lilypond"
    paths = [ECO / path for path in INCLUDES[family]]
    if case.stem == "esmuflily-bravura-json":
        # it regenerates its glyph table and writes it next to itself
        shutil.copytree(paths[0], work / "esmuflily-ly")
        paths[0] = work / "esmuflily-ly"
    if case.stem == "bmusicfonts-datadir":
        # music fonts are only searched in LilyPond's data directory, so use a
        # private copy of the installation; the shared one stays untouched
        private = work / "lilypond"
        shutil.copytree(exe.parent.parent, private, symlinks=True)
        datadir = private / "share" / "lilypond" / version / "fonts" / "otf"
        for font in (ECO / "bmusicfonts" / "music-fonts").glob("*.otf"):
            shutil.copyfile(font, datadir / font.name)
        exe = private / "bin" / "lilypond"
    includes = [arg for path in paths for arg in ("-I", str(path))]
    command = [str(exe), "--pdf", "-dno-point-and-click", *includes, "-o", case.stem, case.name]
    env = {"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C", "HOME": str(home),
           "TMPDIR": tempfile.gettempdir()}
    result = subprocess.run(
        ["/usr/bin/sandbox-exec", "-p",
         sandbox_profile([work, tempfile.gettempdir()]), *command],
        cwd=work, env=env, capture_output=True, text=True, errors="replace", timeout=900)
    log = scrub(result.stdout + result.stderr)
    (HERE / "logs" / f"{case.stem}-{version}.log").write_text(
        f"$ {scrub(' '.join(command))}\n{log}exit={result.returncode}\n")
    pdf = work / f"{case.stem}.pdf"
    fonts = embedded_fonts(pdf) if pdf.exists() else []
    svg = None
    if case.stem in SVG_CASES:
        svg_command = [c if c != "--pdf" else "--svg" for c in command]
        second = subprocess.run(
            ["/usr/bin/sandbox-exec", "-p",
             sandbox_profile([work, tempfile.gettempdir()]), *svg_command],
            cwd=work, env=env, capture_output=True, text=True, errors="replace", timeout=900)
        svg_log = scrub(second.stdout + second.stderr)
        (HERE / "logs" / f"{case.stem}-{version}-svg.log").write_text(
            f"$ {scrub(' '.join(svg_command))}\n{svg_log}exit={second.returncode}\n")
        data = "".join(f.read_text(errors="replace") for f in sorted(work.glob("*.svg")))
        families = sorted(set(re.findall(r'font-family="([^"]+)"', data)))
        svg = {"exitCode": second.returncode,
               "textElements": len(re.findall(r"<text\b", data)),
               "fontFamilies": families,
               "embedsFont": "@font-face" in data,
               "warnings": len(re.findall(r"\bwarning:", svg_log))}
    shutil.rmtree(work / "lilypond", ignore_errors=True)  # private copy, if any
    errors = re.findall(r"^.*(?:\berror:|Unbound variable|Wrong type|fatal).*$", log, re.M | re.I)
    return {
        "case": case.stem, "version": version, "exitCode": result.returncode,
        "pdf": pdf.exists(), "warnings": len(re.findall(r"\bwarning:", log)),
        "embeddedFonts": fonts, "svg": svg, "firstError": errors[0][-220:] if errors else None,
    }


def run(_args):
    check_repositories()
    (HERE / "logs").mkdir(exist_ok=True)
    results = [run_case(case, version)
               for case in sorted((HERE / "cases").glob("*.ly")) for version in VERSIONS]
    (HERE / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    for r in results:
        print(f"{r['case']:32} {r['version']} exit={r['exitCode']} warn={r['warnings']:3} "
              f"fonts={','.join(f for f in r['embeddedFonts'] if not f.startswith(('C059', 'Nimbus', 'TeXGyre')))}"
              f"{'  ' + r['firstError'][:110] if r['firstError'] else ''}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("fetch", "run"))
    args = parser.parse_args()
    {"fetch": fetch, "run": run}[args.command](args)
