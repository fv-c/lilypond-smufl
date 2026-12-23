#!/usr/bin/env python3
"""The other outputs do not change: the adapter of now against that of an earlier commit (SVG.02).

  invariance_check.py [--base REV] [--font ID ...] [--json FILE]

``corpus/output/smoke.ly``, with a SMuFL font switched on and no outline file next to its
profile, is compiled by the adapter of the working tree and by the one of ``REV``, taken from
git: every target of ``output_check.py`` except ``svg-outlines``, for the three fonts and both
versions of LilyPond. ``REV`` is by default the last commit before the outlines of SVG.02.

The targets of :data:`BYTES` are compared byte by byte. LilyPond does not write those of
:data:`PAGES` twice alike, even with the same adapter and ``SOURCE_DATE_EPOCH``: their pages
are compared as images, drawn by the Ghostscript of LilyPond. So that a comparison that can see
nothing does not pass, for each font and version one target of each kind is also compared with
the score without the font, and must differ.

Needs .cache (binaries, and the pinned fonts) and the history of REV. Exit codes: 0 the outputs
are the same, 1 something differs, 3 not available.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import adapter_check as adapter  # noqa: E402
import baseline  # noqa: E402
import output_check as output  # noqa: E402

BASE = "230070c349de53e00f83052936086af9dcac0e13"    # main before SVG.02
BYTES = ("ps", "png", "cairo-png", "cairo-svg", "svg", "svg-text")
PAGES = ("pdf", "cairo-pdf", "cairo-ps")
CONTROLS = ("png", "pdf")                            # one target of each kind
DPI = 200


class Unavailable(Exception):
    pass


def git(*args) -> bytes:
    result = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True)
    if result.returncode:
        raise Unavailable(f"git {' '.join(args)}: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def export_adapter(rev, directory) -> Path:
    """The files of ``adapter/`` at ``rev`` under ``directory``; returns its ``smufl.ily``."""
    for name in git("ls-tree", "-r", "-z", "--name-only", rev, "--", "adapter").decode().split("\0"):
        if name:
            path = Path(directory) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(git("show", f"{rev}:{name}"))
    entry = Path(directory) / adapter.ADAPTER.relative_to(ROOT)
    if not entry.is_file():
        raise Unavailable(f"no {entry.name} at {rev}")
    return entry


def pages_as_images(version, document, directory) -> list:
    """The pages of a PDF or PostScript file, as PNG data."""
    gs = baseline.binary(version).parent.parent / "libexec" / "gs"
    shutil.rmtree(directory, ignore_errors=True)
    directory.mkdir()
    paper = ["-sPAPERSIZE=a4", "-dFIXEDMEDIA"] if document.suffix == ".ps" else []
    result = baseline.run([str(gs), "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=png16m",
                           f"-r{DPI}", *paper, f"-sOutputFile={directory}/%d.png", str(document)])
    if result.returncode:
        raise ValueError(f"gs: {(result.stdout + result.stderr)[-500:]}")
    return [p.read_bytes() for p in sorted(directory.iterdir())]


def produce(version, ily, font, profile_file, target, work) -> list:
    """What ``target`` gives with the adapter ``ily``: the data of its files, or of its pages.
    ``font`` None compiles the score without the font. The directory is the same for every
    adapter, so that a path written in an output does not make a difference."""
    text = adapter.settings(font, profile_file, on=font is not None, probe=False)
    text = text.replace(adapter.scheme_string(adapter.ADAPTER), adapter.scheme_string(ily))
    if target == "svg-text":
        text = text.replace("\\smuflLoad", output.SVG_TEXT + "\\smuflLoad")
    out = work / "out"
    shutil.rmtree(out, ignore_errors=True)
    run = adapter.compile_(version, [output.SMOKE], out, text, args=output.TARGETS[target])
    # without an outline file the svg backend refuses the font, with one warning
    expected = 1 if target == "svg" and font is not None else 0
    if run.exit_code or len(run.warnings) != expected:
        raise ValueError(f"{version} {target}: exit {run.exit_code}, warnings {run.warnings}\n{run.log[-800:]}")
    files = sorted(p for p in out.iterdir() if p.name != "settings.ily")
    if target in PAGES:
        data = [image for p in files for image in pages_as_images(version, p, work / "pages")]
        if len(data) != output.SMOKE_PAGES:
            raise ValueError(f"{version} {target}: {len(data)} pages")
    else:
        data = [p.read_bytes() for p in files]
    if not data:
        raise ValueError(f"{version} {target}: no output")
    return data


def digest(data) -> list:
    return [hashlib.sha256(x).hexdigest() for x in data]


def check(rev, fonts, report) -> int:
    commit = git("rev-parse", "--verify", f"{rev}^{{commit}}").decode().strip()
    comparisons, controls = [], []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        before = export_adapter(commit, work / "base")
        for font_id in fonts:
            font, profile_file = adapter.write_profile(font_id, work)
            for version in adapter.VERSIONS:
                for target in (*BYTES, *PAGES):
                    old = digest(produce(version, before, font, profile_file, target, work))
                    new = digest(produce(version, adapter.ADAPTER, font, profile_file, target, work))
                    comparisons.append({"version": version, "font": font_id, "target": target,
                                        "compared": "pages" if target in PAGES else "bytes",
                                        "before": old, "after": new, "same": old == new})
                    print(f"{version} {font_id} {target}: {'same' if old == new else 'DIFFERENT'}",
                          flush=True)
                    if target in CONTROLS:
                        without = digest(produce(version, adapter.ADAPTER, None, None, target, work))
                        controls.append({"version": version, "font": font_id, "target": target,
                                         "seen": without != new})
                        if without == new:
                            print(f"{version} {font_id} {target}: CONTROL, the font makes no difference")
    different = sum(not c["same"] for c in comparisons)
    blind = sum(not c["seen"] for c in controls)
    if report:
        head = git("rev-parse", "HEAD").decode().strip()
        Path(report).write_text(json.dumps({
            "base": commit, "head": head,
            "uncommitted": bool(git("status", "--porcelain", "--", "adapter", "src", "tools", "corpus").strip()),
            "lilypond": list(adapter.VERSIONS), "dpi": DPI,
            "fonts": {f: hashlib.sha256((adapter.OTF / f"{adapter.FONTS[f]}.otf").read_bytes()).hexdigest()
                      for f in fonts},
            "comparisons": comparisons, "controls": controls}, indent=1) + "\n", encoding="utf-8")
    print(f"invariance: {len(comparisons)} comparisons with {commit[:7]}, {different} different; "
          f"{len(controls)} controls, {blind} blind")
    return 1 if different or blind else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base", default=BASE, help="the commit to compare with (default: %(default).7s)")
    parser.add_argument("--font", action="append", choices=sorted(adapter.FONTS))
    parser.add_argument("--json", help="write the hashes of what was compared here")
    args = parser.parse_args(argv)
    try:
        return check(args.base, args.font or sorted(adapter.FONTS), args.json)
    except (FileNotFoundError, Unavailable) as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
