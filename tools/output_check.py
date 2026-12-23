#!/usr/bin/env python3
"""The output formats of LilyPond with the SMuFL adapter (task 05.03).

  output_check.py check [--font ID ...] [--keep DIR]

Compiles ``corpus/output/smoke.ly`` and ``corpus/essential/*.ly`` with the pinned binaries, a
SMuFL font switched on from outside, to every target of :data:`TARGETS`, and reads back what
is in the files: which fonts, which SMuFL codepoints (compared with those that the probe of
``adapter_check.py`` reads in the layout), how many pages and how large. The svg backend of
LilyPond is checked, without an outline file, to be refused and to be what the contract says when
the text is asked for; with one (``svg-outlines``) to hold no text of the font, and to be the file
of ``svg-text`` in everything but the glyphs, links included.

Needs .cache (binaries, and the pinned fonts). Exit codes: 0 ok, 1 problems, 3 not available.
"""

from __future__ import annotations

import argparse
import re
import struct
import sys
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import adapter_check as adapter  # noqa: E402
import baseline  # noqa: E402
from smufl_core import profile  # noqa: E402

SMOKE = ROOT / "corpus" / "output" / "smoke.ly"
SMOKE_PAGES = 2
TARGETS = {                             # name -> options of lilypond
    "pdf": ("--pdf",), "ps": ("--ps",), "png": ("--png",),
    "cairo-pdf": ("-dbackend=cairo", "--pdf"), "cairo-ps": ("-dbackend=cairo", "--ps"),
    "cairo-png": ("-dbackend=cairo", "--png"), "cairo-svg": ("-dbackend=cairo", "--svg"),
    "svg": ("--svg",), "svg-text": ("--svg",), "svg-outlines": ("--svg", "-dpoint-and-click"),
}
A4 = (595.28, 841.89)                   # points; the cairo backend rounds to integers
# grobs of the smoke score that must print glyphs of the SMuFL font, and others that must be there
FROM_SMUFL = ("Accidental", "Clef", "Dots", "DynamicText", "Flag", "KeySignature", "NoteHead",
              "Rest", "Script", "TimeSignature")
OTHERS = ("Beam", "LyricText")
UNITS = {"": 1, "pt": 1, "mm": 72 / 25.4}
REFUSAL = "the svg backend does not put the glyphs of"
SVG_TEXT = "\\smuflSet svg-text keep\n"
_SVG = "{http://www.w3.org/2000/svg}"
_HREF = "{http://www.w3.org/1999/xlink}href"
# a glyph of the SMuFL font in an SVG of the svg backend: as an outline, or as text
GLYPH_PATH = re.compile(r'<path stroke-width="0" [^>]*?(?:/>|></path>)\n')
GLYPH_TEXT = re.compile(r'<text [^>]*>\n<tspan>[\ue000-\uf8ff]</tspan>\n</text>\n')


def private(code) -> bool:
    return 0xE000 <= code <= 0xF8FF


def without_glyphs(path) -> str:
    """The text of an SVG, each music glyph replaced by one word, however it is drawn."""
    return GLYPH_TEXT.sub("GLYPH\n", GLYPH_PATH.sub("GLYPH\n", Path(path).read_text(encoding="utf-8")))


def outline_problems(out, text_out, stems, family) -> list:
    """What is wrong in the SVG files that the outlines gave, compared with those of svg-text."""
    found = []
    for stem in stems:
        files, others = pages_of(out, stem, "svg"), pages_of(text_out, stem, "svg")
        if not files or [p.name for p in files] != [p.name for p in others]:
            found.append(f"{stem}: pages {[p.name for p in files]}, as text {[p.name for p in others]}")
            continue
        for path, other in zip(files, others):
            svg, text = read_svg(path), path.read_text(encoding="utf-8")
            if any(private(ord(c)) for c in text) or family in svg["text"]:
                found.append(f"{path.name}: the SMuFL font is left as text")
            if svg["outside"] or svg["missing"]:
                found.append(f"{path.name}: references {svg['outside']} {svg['missing']}")
            if not GLYPH_PATH.search(text) or without_glyphs(path) != without_glyphs(other):
                found.append(f"{path.name}: differs from svg-text in more than the glyphs")
    return found


def settings(target, font, profile_file) -> str:
    text = adapter.settings(font, profile_file)
    if target == "svg-text":            # the option is read by the load
        text = text.replace("\\smuflLoad", SVG_TEXT + "\\smuflLoad", 1)
    return text


# ------------------------------------------------------------------ reading files

@dataclass(frozen=True)
class Pdf:
    pages: int
    boxes: tuple                        # the MediaBoxes, (width, height) in points
    fonts: dict                         # name -> (subset, embedded, private codepoints of ToUnicode)
    glyph_names: dict                   # name -> glyph names of the encoding, without ToUnicode


def read_pdf(path) -> Pdf:
    """Pages and fonts of a PDF as LilyPond writes it (no object streams)."""
    data = Path(path).read_bytes()
    objects = {int(m[1]): m[2] for m in re.finditer(rb"(\d+) 0 obj\b(.*?)\bendobj", data, re.S)}

    def stream(number):
        raw = re.search(rb"stream\r?\n(.*?)\r?\nendstream", objects[number], re.S)[1]
        try:
            return zlib.decompress(raw)
        except zlib.error:
            return raw

    def head(body):
        return body.split(b"stream", 1)[0]

    def ref(body, key):
        found = re.search(rb"/" + key + rb"\s*\[?\s*(\d+) 0 R", body)
        return int(found[1]) if found else None

    if any(b"/ObjStm" in head(b) for b in objects.values()):
        raise ValueError(f"{path}: object streams, this reader does not open them")
    pages = sum(bool(re.search(rb"/Type\s*/Page\b", head(b))) for b in objects.values())
    boxes = tuple((float(m[3]) - float(m[1]), float(m[4]) - float(m[2])) for m in re.finditer(
        rb"/MediaBox\s*\[\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\]", data))
    fonts, glyph_names = {}, {}
    for body in map(head, objects.values()):
        name = re.search(rb"/BaseFont\s*/([^\s/<>\[\]]+)", body)
        if not name or re.search(rb"/Subtype\s*/CIDFontType", body):    # seen with its Type0
            continue
        tag, _, plain = name[1].decode().rpartition("+")
        holder = body
        if ref(body, b"DescendantFonts") is not None:
            holder = head(objects[ref(body, b"DescendantFonts")])
        descriptor = ref(holder, b"FontDescriptor")
        embedded = descriptor is not None and b"/FontFile" in head(objects[descriptor])
        codes = set()
        if ref(body, b"ToUnicode") is None and ref(body, b"Encoding") is not None:
            names = re.search(rb"/Differences\s*\[(.*?)\]", objects[ref(body, b"Encoding")], re.S)
            if names:
                glyph_names[plain] = frozenset(n.decode() for n in re.findall(rb"/([^\s/\[\]]+)", names[1]))
        if ref(body, b"ToUnicode") is not None:
            cmap = stream(ref(body, b"ToUnicode"))
            for block in re.findall(rb"beginbfchar(.*?)endbfchar", cmap, re.S):
                codes |= {int(x, 16) for x in re.findall(rb"<\w+>\s*<(\w{4})>", block)}
            for block in re.findall(rb"beginbfrange(.*?)endbfrange", cmap, re.S):
                for first, last, code in re.findall(rb"<(\w+)>\s*<(\w+)>\s*<(\w{4})>", block):
                    codes |= set(range(int(code, 16), int(code, 16) + int(last, 16) - int(first, 16) + 1))
        fonts[plain] = (len(tag) == 6, embedded, frozenset(filter(private, codes)))
    return Pdf(pages, boxes, fonts, glyph_names)


def font_codes(pdf, family, by_name) -> tuple:
    """``(private codepoints of the font in the PDF, glyph names that say nothing)``. Without a
    ToUnicode map (the ps backend with a font whose glyphs are not named ``uniXXXX``) the
    glyphs are known by their names, those of SMuFL."""
    codes = set(pdf.fonts.get(family, (0, 0, ()))[2])
    names = pdf.glyph_names.get(family, frozenset())
    return codes | {by_name[n] for n in names if n in by_name}, names - by_name.keys() - {".notdef"}


def read_png(path) -> tuple:
    """``(width, height, has ink)``; the pixels are not decoded, only seen not to be all one."""
    data = Path(path).read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path}: not a PNG")
    width, height = struct.unpack(">II", data[16:24])
    at, idat = 8, b""
    while at < len(data):
        size, kind = struct.unpack(">I4s", data[at:at + 8])
        if kind == b"IDAT":
            idat += data[at + 8:at + 8 + size]
        at += 12 + size
    raw = zlib.decompress(idat)
    return width, height, len(set(raw[:len(raw) // 2])) > 2


def read_svg(path) -> dict:
    """Size, text by font family, outline references and outside references of an SVG."""
    root = ElementTree.parse(path).getroot()
    text, ids, used, outside = {}, set(), set(), []
    for element in root.iter():
        if "id" in element.attrib:
            ids.add(element.get("id"))
        href = element.get(_HREF) or element.get("href")
        if element.tag == _SVG + "use":
            used.add(href.lstrip("#"))
        if href and not href.startswith("#") and element.tag != _SVG + "a":
            outside.append(href)
        if element.tag == _SVG + "text":
            text.setdefault(element.get("font-family"), set()).update(map(ord, "".join(element.itertext()).strip()))
    lengths = (re.fullmatch(r"([\d.]+)([a-z]*)", root.get(k)) for k in ("width", "height"))
    size = tuple(float(m[1]) * UNITS[m[2]] for m in lengths)
    return {"size": size, "text": text, "missing": used - ids, "used": len(used), "outside": outside}


def ink_boxes(version, path) -> list:
    """Bounding box of the ink of each page, by the Ghostscript that comes with LilyPond."""
    gs = baseline.binary(version).parent.parent / "libexec" / "gs"
    paper = ["-sPAPERSIZE=a4", "-dFIXEDMEDIA"] if path.suffix == ".ps" else []
    result = baseline.run([str(gs), "-q", "-dSAFER", "-dBATCH", "-dNOPAUSE", "-sDEVICE=bbox", *paper, str(path)])
    if result.returncode:
        raise ValueError(f"gs: {result.stderr[-500:]}")
    return [tuple(map(float, m)) for m in
            re.findall(r"%%HiResBoundingBox: (\S+) (\S+) (\S+) (\S+)", result.stderr)]


def pages_of(out, stem, suffix) -> list:
    """The files of a source, one for each page (``x.png``, ``x-page1.png``, ``x-1.svg``)."""
    pattern = re.compile(rf"{re.escape(stem)}(-(page)?\d+)?\.{suffix}")
    return sorted(p for p in out.iterdir() if pattern.fullmatch(p.name))


# ------------------------------------------------------------------ checks

def smoke_problems(target, version, out, run, family, font, plain, by_name, text_out=None) -> list:
    """What is wrong in the files that ``target`` wrote for the smoke score."""
    found = []
    used = {code for p in run.printed for name, code, _em in p.smufl if name == str(font.resolve())}
    legacy = sorted({n for p in run.printed for n in p.emmentaler})

    def need(condition, text):
        if not condition:
            found.append(f"smoke {text}")

    if target == "svg":                 # refused: Emmentaler, and the same bytes as without
        need(not used, "uses the SMuFL font")
        files = pages_of(out, "smoke", "svg")
        need(len(files) == SMOKE_PAGES, f"has {len(files)} files")
        for path in files:
            need(path.read_bytes() == (plain / path.name).read_bytes(), f"{path.name} differs from Emmentaler")
        return found
    with_smufl = {p.grob for p in run.printed if p.smufl and any(private(c) for _, c, _ in p.smufl)}
    there = {p.grob for p in run.printed}
    need(not set(FROM_SMUFL) - with_smufl, f"no SMuFL glyph in {sorted(set(FROM_SMUFL) - with_smufl)}")
    need(not set(OTHERS) - there, f"lacks {sorted(set(OTHERS) - there)}")
    need(not legacy, f"leaves glyphs of Emmentaler: {legacy}")
    if target == "svg-outlines":
        files = pages_of(out, "smoke", "svg")
        need(len(files) == SMOKE_PAGES, f"has {len(files)} files")
        for path in files:
            size = read_svg(path)["size"]
            need(max(abs(a - b) for a, b in zip(size, A4)) < 1, f"{path.name}: size {size}")
        found += outline_problems(out, text_out, ["smoke"], family)
    elif target.endswith("pdf"):
        pdf = read_pdf(out / "smoke.pdf")
        need(pdf.pages == SMOKE_PAGES, f"has {pdf.pages} pages")
        need(pdf.boxes and all(max(abs(a - b) for a, b in zip(box, A4)) < 1 for box in pdf.boxes),
             f"MediaBox {pdf.boxes}")
        need({n for n in pdf.fonts if not n.startswith("C059")} == {family}, f"fonts {sorted(pdf.fonts)}")
        need(all(subset and embedded for subset, embedded, _ in pdf.fonts.values()),
             f"fonts not embedded as subsets: {pdf.fonts}")
        codes, unknown = font_codes(pdf, family, by_name)
        need(not unknown, f"{family} has glyphs of unknown name: {sorted(unknown)}")
        need(codes == used, f"{family} holds {sorted(map(hex, codes))}, printed {sorted(map(hex, used))}")
    elif target.endswith("ps"):
        data = (out / "smoke.ps").read_bytes()
        need(f"%%Pages: {SMOKE_PAGES}".encode() in data, "page count")
        if target == "ps":              # cairo gives its own names to the fonts
            need(f"%%BeginResource: font {family}".encode() in data
                 or f"font {family}\n".encode() in data, f"{family} is not in the file")
    elif target.endswith("png"):
        files = pages_of(out, "smoke", "png")
        need(len(files) == SMOKE_PAGES, f"has {len(files)} files")
        for path in files:
            width, height, ink = read_png(path)
            # LilyPond renders PNG at 101 dpi: A4 is 835x1181 (cairo rounds the page first)
            need(abs(width - 835) <= 2 and abs(height - 1181) <= 2 and ink, f"{path.name}: {width}x{height}")
    else:
        files = pages_of(out, "smoke", "svg")
        need(len(files) == SMOKE_PAGES, f"has {len(files)} files")
        in_text = set()
        for path in files:
            svg = read_svg(path)
            need(max(abs(a - b) for a, b in zip(svg["size"], A4)) < 1, f"{path.name}: size {svg['size']}")
            need(not svg["outside"] and not svg["missing"], f"{path.name}: references {svg['outside']} {svg['missing']}")
            if target == "cairo-svg":   # outlines only, no font needed
                need(not svg["text"] and svg["used"], f"{path.name}: text {sorted(svg['text'])}")
            else:
                need({f for f, c in svg["text"].items() if any(map(private, c))} == {family},
                     f"{path.name}: text fonts {sorted(svg['text'])}")
                in_text |= set(filter(private, svg["text"].get(family, ())))
        if target == "svg-text":
            need(in_text == used, f"text holds {sorted(map(hex, in_text))}, printed {sorted(map(hex, used))}")
    return found


def essential_problems(target, out, sources, run, family, font, by_name) -> list:
    """The essential corpus, one process: every source has its file, the PDFs their glyphs."""
    suffix = target.rsplit("-", 1)[-1]
    found = [f"{s.stem}: no {suffix}" for s in sources if not pages_of(out, s.stem, suffix)]
    if suffix == "pdf" and not found:
        used = {code for p in run.printed for name, code, _em in p.smufl if name == str(font.resolve())}
        codes = set()
        for source in sources:
            pdf = read_pdf(out / f"{source.stem}.pdf")
            fonts = pdf.fonts
            more, unknown = font_codes(pdf, family, by_name)
            codes |= more
            found += [f"{source.stem}: glyph of unknown name {n}" for n in sorted(unknown)]
            found += [f"{source.stem}: {n} is not an embedded subset"
                      for n, (subset, embedded, _) in fonts.items() if not (subset and embedded)]
        if codes != used:
            found.append(f"essential: PDF only {sorted(map(hex, codes - used))}, "
                         f"printed only {sorted(map(hex, used - codes))}")
    return found


def check(font_ids, keep=None, versions=adapter.VERSIONS) -> int:
    essential = sorted(adapter.corpus_requests.CORPUS.glob("*.ly"))
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(keep).resolve() if keep else Path(tmp)
        files = {f: adapter.write_profile(f, tmp) for f in font_ids}
        drawn = Path(tmp) / "with-outlines"       # apart: without the file the backend refuses
        drawn.mkdir()
        outlined = {f: adapter.write_outlines(f, drawn) for f in font_ids}
        # the smoke score in Emmentaler, what a refused backend has to give
        plain = {v: base / v / "emmentaler-svg" for v in versions}
        names = {f: {str(x[0]): x[1] for x in dict((str(y[0]), y[1:]) for y in
                     profile.load(path)[1:])["glyphs"]} for f, (_, path) in files.items()}
        for version, out in plain.items():
            adapter.compile_(version, [SMOKE], out, adapter.settings(on=False), args=TARGETS["svg"])
        jobs = [(f, v, t) for f in font_ids for v in versions for t in TARGETS]

        def one(job):
            font_id, version, target = job
            font, profile_file = (outlined if target == "svg-outlines" else files)[font_id]
            family = adapter.FONTS[font_id]
            out = base / version / font_id / target
            text = settings(target, font, profile_file)
            run = adapter.compile_(version, [SMOKE], out, text, args=TARGETS[target])
            (out / "log.txt").write_text(baseline.scrub(run.log), encoding="utf-8")
            refusals = [w for w in run.warnings if REFUSAL in w]
            if run.exit_code or len(run.warnings) != len(refusals) or len(refusals) != (target == "svg"):
                return [f"smoke: exit {run.exit_code}, warnings {run.warnings} {run.log[-800:]}"]
            text_out = text_settings = None
            if target == "svg-outlines":        # the same score, with the glyphs as text
                text_out = base / version / font_id / "text-for-outlines"
                text_settings = settings("svg-text", font, profile_file)
                adapter.compile_(version, [SMOKE], text_out, text_settings, args=TARGETS[target])
            found = smoke_problems(target, version, out, run, family, font, plain[version], names[font_id],
                                   text_out)
            if target in ("ps", "cairo-ps", "cairo-pdf"):
                # every PostScript and PDF draws the same pages: ink within a point and a half
                other = base / version / font_id / f"pdf-for-{target}"
                adapter.compile_(version, [SMOKE], other, text, args=TARGETS["pdf"])
                a = ink_boxes(version, out / f"smoke.{target.rsplit('-', 1)[-1]}")
                b = ink_boxes(version, other / "smoke.pdf")
                if len(a) != SMOKE_PAGES or len(b) != SMOKE_PAGES or any(
                        max(abs(x - y) for x, y in zip(p, q)) > 1.5 for p, q in zip(a, b)):
                    found.append(f"smoke: ink of {target} {a}, of pdf {b}")
            if not target.startswith("svg"):
                rest = out / "essential"
                run = adapter.compile_(version, essential, rest, text, cwd=adapter.corpus_requests.CORPUS,
                                       args=TARGETS[target])
                if run.exit_code or set(run.warnings) != adapter.WARNINGS:
                    found.append(f"essential: exit {run.exit_code}, warnings {sorted(set(run.warnings))}")
                else:
                    found += essential_problems(target, rest, essential, run, family, font, names[font_id])
            elif target == "svg-outlines":
                rest, rest_text = out / "essential", base / version / font_id / "essential-text"
                run = adapter.compile_(version, essential, rest, text, cwd=adapter.corpus_requests.CORPUS,
                                       args=TARGETS[target])
                adapter.compile_(version, essential, rest_text, text_settings,
                                 cwd=adapter.corpus_requests.CORPUS, args=TARGETS[target])
                if run.exit_code or set(run.warnings) != adapter.WARNINGS:
                    found.append(f"essential: exit {run.exit_code}, warnings {sorted(set(run.warnings))}")
                else:
                    found += outline_problems(rest, rest_text, [s.stem for s in essential], family)
            return found

        total = 0
        with ThreadPoolExecutor(max_workers=4) as pool:
            for (font_id, version, target), found in zip(jobs, pool.map(one, jobs)):
                print(f"{version} {font_id} {target}: {len(found)} problems")
                for text in found:
                    print(f"  {text}")
                total += len(found)
        print(f"check: {len(jobs)} combinations, {total} problems")
    return 1 if total else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check")
    p.add_argument("--font", action="append", choices=sorted(adapter.FONTS))
    p.add_argument("--keep", help="write the output here instead of a temporary directory")
    args = parser.parse_args(argv)
    try:
        return check(args.font or sorted(adapter.FONTS), args.keep)
    except FileNotFoundError as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())
