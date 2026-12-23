#!/usr/bin/env python3
"""SVG.01: compares the pictures of the browser checks and gathers their results.

  browser_report.py OUT [--json FILE] [--picture FILE]      after chrome.mjs and webkit.swift

``different`` is the part of the inked pixels that differ by more than a quarter of the range.
``moved`` counts only those that no pixel of the 3 x 3 neighbourhood explains: <img> places a page on
other fractions of a pixel, and the text rasteriser of macOS thickens the strokes, without any glyph
being wrong. A page is the ``same`` as its reference when ``moved`` is at most 1 %: the pictures only
tell wrong or missing glyphs, which give 20 % and more; the geometry is measured by inspect_svg.py.
Needs Pillow and numpy, only here.
"""

import argparse
import json
from pathlib import Path

import numpy
from PIL import Image, ImageDraw, ImageFont

LIMIT = 0.01


def pixels(path, size=None):
    image = Image.open(path).convert("L")
    if size and image.size != size:
        image = image.resize(size, Image.LANCZOS)
    return numpy.asarray(image, dtype=float) / 255


def near(a, pick):
    padded = numpy.pad(a, 1, mode="edge")
    shifted = [padded[y:y + a.shape[0], x:x + a.shape[1]] for y in range(3) for x in range(3)]
    return pick(numpy.stack(shifted), axis=0)


def different(a, b):
    ink = max((numpy.minimum(a, b) < 0.75).sum(), 1)
    plain = (numpy.abs(a - b) > 0.25).sum() / ink
    outside = ((a < near(b, numpy.min) - 0.25) | (a > near(b, numpy.max) + 0.25)
               | (b < near(a, numpy.min) - 0.25) | (b > near(a, numpy.max) + 0.25))
    return float(plain), float(outside.sum() / ink)


PICTURE = (("A  testo, font non installato", "text-inline"), ("B  font incorporato (WOFF)", "font-woff-inline"),
           ("B  lo stesso, pagina con CSP", "font-woff-csp-inline"), ("C  path (proposta)", "path-inline"),
           ("D  defs e use", "use-inline"), ("F  patch al backend", "native-use-inline"),
           ("E  Cairo", "cairo-inline"), ("E  Cairo, due pagine nella stessa HTML", "cairo-pair"))
FRAME = {"cairo-inline": (110, 440, 0.75), "cairo-pair": (110, 80, 0.75)}   # left, top, scale


def picture(shots, target):
    """The first system in every strategy, from the snapshots of WebKit (two pixels per CSS pixel)."""
    w, h, label = 1000, 240, ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 26)
    sheet = Image.new("L", (2 * w + 60, len(PICTURE) // 2 * (h + 56) + 20), 255)
    draw = ImageDraw.Draw(sheet)
    for i, (text, name) in enumerate(PICTURE):
        left, top, scale = FRAME.get(name, (190, 590, 1))
        x, y = 20 + i % 2 * (w + 20), 12 + i // 2 * (h + 56)
        page = Image.open(shots / f"{name}.png").convert("L")
        part = page.crop((left, top, left + round(w * scale), top + round(h * scale)))
        draw.text((x, y), text, fill=0, font=label)
        sheet.paste(part.resize((w, h), Image.LANCZOS), (x, y + 36))
        draw.rectangle((x - 1, y + 35, x + w, y + 36 + h), outline=150)
    sheet.quantize(16).save(target, optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--json", type=Path)
    parser.add_argument("--picture", type=Path)
    args = parser.parse_args()
    pages, table = json.loads((args.out / "pages.json").read_text()), {}
    for engine in ("chrome", "webkit"):
        file = args.out / f"{engine}.json"
        if not file.exists():
            continue
        data = json.loads(file.read_text())
        rows = {}
        for name, result in sorted(data["pages"].items()):
            row = dict(result) if isinstance(result, dict) else {"error": result}
            same = pages.get(name, {}).get("same_as")
            if same:
                plain, moved = different(pixels(args.out / engine / f"{name}.png"), pixels(args.out / engine / f"{same}.png"))
                row.update(different=round(plain, 5), moved=round(moved, 5), same=moved <= LIMIT)
            rows[name] = row
        table[engine] = {"engine": data["engine"], "pages": rows}
        print(data["engine"])
        for name, row in rows.items():
            print(f"  {name:24}", " ".join(f"{k}={v}" for k, v in row.items() if v not in (None, [], 0, 0.0)))
    if args.picture:
        picture(args.out / "webkit", args.picture)
    if args.json:
        args.json.write_text(json.dumps(table, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
