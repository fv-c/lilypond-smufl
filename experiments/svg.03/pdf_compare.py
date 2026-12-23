#!/usr/bin/env python3
"""SVG.03: the SVG with outlines against the PDF of the same score, with the same text fonts.

  pdf_compare.py --out DIR [--font ID ...] [--version V ...] [--json FILE]

The ``svg`` backend of LilyPond asks for generic text fonts, the PDF for its own: widths and line
breaks differ. Here both are told to use three fonts that are installed in the system, which the
browser uses too (``TEXT``). Two comparisons, for the SVG corpus and the essential one:

* layout: every glyph of the finished pages (``truth.ily``), PDF run against ``svg-text keep`` run,
  same font file and glyph, position within the tolerance of SVG.01;
* picture: the PDF drawn by the Ghostscript of LilyPond against the SVG with outlines drawn by
  headless Chrome, both at 200 dpi. ``moved`` is the measure of ``browser_report.py``; as a control
  each page is also compared with the PDF of the same score without the SMuFL font.

The two rasterisers are not the same and the pictures are shifted by a fraction of a millimetre,
so the pictures are a measure and not a verdict: the exit status says whether the layout, the pages
and the absence of private codepoints are right. To tell whether the shift comes from the adapter,
it is measured at 508 dpi on the first page of each score (first font only), both for the pair with
SMuFL and for the pair of LilyPond in Emmentaler alone; ``gap`` is the largest difference of the two.

Needs .cache, Chrome, Node >= 22, Pillow and numpy; only for this experiment.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools"), str(ROOT / "experiments" / "svg.01")]

import adapter_check as adapter  # noqa: E402
import baseline  # noqa: E402
import browser_report  # noqa: E402
import numpy  # noqa: E402
from PIL import Image  # noqa: E402

TEXT = {"serif": "Times New Roman", "sans": "Arial", "typewriter": "Courier New"}
SOURCES = [ROOT / "corpus" / "svg" / "notation.ly", ROOT / "corpus" / "svg" / "two-fonts.ly",
           *sorted((ROOT / "corpus" / "essential").glob("*.ly"))]
DPI, FINE, TOLERANCE = 200, 508, 0.001
A4 = (210 / 25.4 * 96, 297 / 25.4 * 96)         # CSS pixels
Image.MAX_IMAGE_PIXELS = None                   # pages at FINE dpi, made here


def paper() -> str:
    return "\\paper {\n" + "".join(f'  property-defaults.fonts.{k} = "{v}"\n' for k, v in TEXT.items()) + "}\n"


def run(version, work, name, source, settings, svg, include=()):
    out = work / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "settings.ily").write_text(settings, encoding="utf-8")
    env = baseline.clean_env()
    env["GUILE_AUTO_COMPILE"] = "0"
    result = subprocess.run(
        [str(baseline.binary(version)), *(["--svg"] if svg else ["--pdf"]), "-dno-point-and-click",
         *(f"-I{d}" for d in include),
         f"-dinclude-settings={out / 'settings.ily'}", "-o", str(out), str(source)],
        cwd=out, env=env, capture_output=True, text=True, errors="replace", timeout=900)
    if result.returncode:
        raise RuntimeError(f"{name}: exit {result.returncode}: {result.stderr[-600:]}")
    return out, result.stdout


def glyphs(stdout):
    rows = []
    for line in stdout.splitlines():
        kind, *rest = line.split("\t")
        if kind == "GLYPH":
            file, name, size, matrix = rest
            rows.append((Path(file).name, name, [float(size), *map(float, matrix.split())]))
    return rows


def layout_difference(a, b):
    """(glyphs, different identity, beyond the tolerance, largest difference)."""
    if len(a) != len(b):
        return {"glyphs": [len(a), len(b)], "identity": None, "beyond": None, "max": None}
    identity = sum(x[:2] != y[:2] for x, y in zip(a, b))
    deltas = [max(abs(p - q) for p, q in zip(x[2], y[2])) for x, y in zip(a, b)]
    return {"glyphs": len(a), "identity": identity, "beyond": sum(d > TOLERANCE for d in deltas),
            "max": max(deltas, default=0.0)}


def pdf_pictures(version, pdf, directory, dpi=DPI, last=None):
    directory.mkdir(exist_ok=True)
    gs = baseline.binary(version).parent.parent / "libexec" / "gs"
    subprocess.run([str(gs), "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=png16m", f"-r{dpi}",
                    "-dTextAlphaBits=4", "-dGraphicsAlphaBits=4", *([f"-dLastPage={last}"] if last else []),
                    f"-sOutputFile={directory}/%d.png", str(pdf)], check=True, capture_output=True)
    return sorted(directory.glob("*.png"), key=lambda p: int(p.stem))


def shift(a, b):
    """Offset in pixels of profile ``a`` from ``b``, by cross-correlation, with a parabola."""
    n = len(a)
    c = numpy.fft.irfft(numpy.fft.rfft(a - a.mean(), 2 * n) * numpy.conj(numpy.fft.rfft(b - b.mean(), 2 * n)))
    k = int(numpy.argmax(c))
    y0, y1, y2 = c[k - 1], c[k], c[(k + 1) % len(c)]
    return (k if k < n else k - 2 * n) + 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2)


def offsets(pdf_png, svg_png):
    """``{half of the page: (dx, dy) in mm}``; halves without ink are left out."""
    a = browser_report.pixels(pdf_png)
    b = browser_report.pixels(svg_png, (a.shape[1], a.shape[0]))
    h, w = a.shape
    out = {}
    for name, part in (("top", numpy.s_[:h // 2, :]), ("bottom", numpy.s_[h // 2:, :]),
                       ("left", numpy.s_[:, :w // 2]), ("right", numpy.s_[:, w // 2:])):
        one_, two = 1 - a[part], 1 - b[part]
        if one_.sum() >= 100:
            out[name] = tuple(round(shift(two.sum(axis=k), one_.sum(axis=k)) * 25.4 / FINE, 4) for k in (0, 1))
    return out


def one(job):
    version, font_id, source, out = job
    work = out / version / font_id / source.stem
    font = adapter.OTF / f"{adapter.FONTS[font_id]}.otf"
    profile = out / "profiles" / f"{font_id}.smufl.scm"
    truth = f'\\include "{ROOT / "experiments" / "svg.01" / "truth.ily"}"\n'
    if source.stem == "two-fonts":      # it loads its two fonts and switches them on by itself
        head = '\\version "2.26.0"\n' + paper()
        on = head
        keep = head + ('#(define-public (svg-audit-options) '
                       '(ly:parser-include-string "\\\\smuflSet svg-text keep"))\n') + truth
        found = (ROOT / "adapter" / "ly", adapter.OTF, out / "profiles")
        without = (ROOT / "adapter" / "ly",)        # no font to be found: Emmentaler
        off_settings = head
    else:
        on = adapter.settings(font, profile, probe=False) + paper()
        keep = on.replace("\\smuflLoad", "\\smuflSet svg-text keep\n\\smuflLoad") + truth
        found = without = ()
        off_settings = adapter.settings(font, profile, on=False, probe=False) + paper()
    pdf, pdf_truth = run(version, work, "pdf", source, on + truth, svg=False, include=found)
    _, svg_truth = run(version, work, "keep", source, keep, svg=True, include=found)
    svg, _ = run(version, work, "svg", source, on, svg=True, include=found)
    off, _ = run(version, work, "off", source, off_settings, svg=False, include=without)
    plain, _ = run(version, work, "off-svg", source, off_settings, svg=True, include=without)
    files = sorted(svg.glob("*.svg"), key=lambda p: [int(s) for s in p.stem.split("-") if s.isdigit()])
    private = sum(0xE000 <= ord(c) <= 0xF8FF for f in files for c in f.read_text(encoding="utf-8"))
    return {"name": f"{version}/{font_id}/{source.stem}", "version": version,
            "layout": layout_difference(glyphs(pdf_truth), glyphs(svg_truth)),
            "files": files, "private": private,
            "pdf": pdf_pictures(version, next(pdf.glob("*.pdf")), pdf / "png"),
            "off": pdf_pictures(version, next(off.glob("*.pdf")), off / "png"),
            "fine": fine_pictures(version, pdf, files, off, plain)}


def first_page(directory):
    return min(directory.glob("*.svg"), key=lambda p: [int(s) for s in p.stem.split("-") if s.isdigit()])


def fine_pictures(version, pdf, files, off, plain):
    """``{"smufl" | "plain": (PDF page 1 as PNG, SVG page 1)}`` for the measure of the offset."""
    return {"smufl": (pdf_pictures(version, next(pdf.glob("*.pdf")), pdf / "fine", FINE, 1)[0], files[0]),
            "plain": (pdf_pictures(version, next(off.glob("*.pdf")), off / "fine", FINE, 1)[0], first_page(plain))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--font", action="append", choices=sorted(adapter.FONTS))
    parser.add_argument("--version", action="append", choices=adapter.VERSIONS)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    out = args.out.resolve()
    fonts = args.font or sorted(adapter.FONTS)
    (out / "profiles").mkdir(parents=True, exist_ok=True)
    for font_id in fonts:
        adapter.write_profile(font_id, out / "profiles")
        adapter.write_outlines(font_id, out / "profiles")
    jobs = [(v, f, s, out) for v in (args.version or adapter.VERSIONS) for f in fonts for s in SOURCES]
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(one, jobs))
    shots = [{"file": str(f), "png": str(f.with_suffix(".png")), "scale": DPI / 96, "width": A4[0], "height": A4[1]}
             for r in results for f in r["files"]]
    measured = [r for r in results if r["name"].split("/")[1] == fonts[0]]
    shots += [{"file": str(svg), "png": str(svg) + ".fine.png", "scale": FINE / 96, "width": A4[0], "height": A4[1]}
              for r in measured for _pdf, svg in r["fine"].values()]
    (out / "jobs.json").write_text(json.dumps(shots), encoding="utf-8")
    subprocess.run(["node", str(HERE / "shoot.mjs"), str(out / "jobs.json")], check=True)
    table, bad = {}, 0
    for r in results:
        pages = []
        for i, file in enumerate(r["files"]):
            reference = browser_report.pixels(r["pdf"][i])
            drawn = browser_report.pixels(file.with_suffix(".png"), (reference.shape[1], reference.shape[0]))
            plain, moved = browser_report.different(drawn, reference)
            control = browser_report.different(drawn, browser_report.pixels(r["off"][i]))[1] \
                if i < len(r["off"]) else None
            pages.append({"different": round(plain, 5), "moved": round(moved, 5),
                          "control_moved": None if control is None else round(control, 5)})
        row = {"layout": r["layout"], "pages": pages, "pdf_pages": len(r["pdf"]), "svg_pages": len(r["files"]),
               "private_codepoints": r["private"]}
        if r in measured:
            found = {k: offsets(png, str(svg) + ".fine.png") for k, (png, svg) in r["fine"].items()}
            gaps = [abs(p - q) for half in found["smufl"].keys() & found["plain"].keys()
                    for p, q in zip(found["smufl"][half], found["plain"][half])]
            row["offset_mm"] = found
            row["offset_gap_mm"] = round(max(gaps), 4)
        ok = (len(r["pdf"]) == len(r["files"]) and r["layout"]["identity"] == 0 and r["layout"]["beyond"] == 0
              and not r["private"])
        bad += not ok
        table[r["name"]] = row
        print(r["name"], "ok" if ok else "NO", json.dumps(r["layout"]),
              "moved", [p["moved"] for p in pages], "control", [p["control_moved"] for p in pages],
              "gap", row.get("offset_gap_mm"))
    summary = {"scores": len(table), "failed": bad,
               "glyphs": sum(r["layout"]["glyphs"] for r in table.values() if isinstance(r["layout"]["glyphs"], int)),
               "layout_max": max(r["layout"]["max"] or 0 for r in table.values()),
               "moved_max": max(p["moved"] for r in table.values() for p in r["pages"]),
               "control_moved_min": min(p["control_moved"] for r in table.values() for p in r["pages"]
                                        if p["control_moved"] is not None),
               "offset_max_mm": max(abs(v) for r in table.values() for d in r.get("offset_mm", {}).get("smufl", {}).values()
                                    for v in d),
               "offset_gap_max_mm": max(r["offset_gap_mm"] for r in table.values() if "offset_gap_mm" in r),
               "text_fonts": TEXT, "dpi": DPI, "offset_dpi": FINE}
    print(json.dumps(summary))
    if args.json:
        args.json.write_text(json.dumps({"summary": summary, "scores": table}, indent=1) + "\n", encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
