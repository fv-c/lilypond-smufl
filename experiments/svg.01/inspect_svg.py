#!/usr/bin/env python3
"""SVG.01: what is in the SVG files of ``proto.py build``: geometry of every glyph and structure.

  inspect_svg.py geometry DIR [--json FILE]    every music glyph against the finished layout
  inspect_svg.py structure DIR [--json FILE]   elements, links, ids, sizes, references

Geometry: ``truth.tsv`` says font file, glyph, size and matrix of each glyph of the page stencil;
the outline comes from that font file through ``smufl_core.outline``. Its ink box is compared with
the box of the shape found in the SVG, transforms resolved, in staff spaces. Exit 1 if a glyph is
missing; differences beyond the tolerance are reported, not hidden.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import re
import statistics
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))

import proto  # noqa: E402
from smufl_core import outline  # noqa: E402

TOLERANCE = 0.001               # staff spaces; README.md, fixed before measuring
PAGE_TOLERANCE = 0.01           # millimetres
A4 = (210.0, 297.0)
SVG, HREF = "{http://www.w3.org/2000/svg}", "{http://www.w3.org/1999/xlink}href"
MM = {"": 25.4 / 96, "px": 25.4 / 96, "pt": 25.4 / 72, "mm": 1.0}
MATRIX = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def times(m, n):
    a, b, c, d, e, f = m
    return (a * n[0] + c * n[1], b * n[0] + d * n[1], a * n[2] + c * n[3], b * n[2] + d * n[3],
            a * n[4] + c * n[5] + e, b * n[4] + d * n[5] + f)


def moved(m, contours):
    a, b, c, d, e, f = m
    return [[(s[0], *(v for i in range(1, len(s), 2)
                      for v in (a * s[i] + c * s[i + 1] + e, b * s[i] + d * s[i + 1] + f))) for s in contour]
            for contour in contours]


def transform(text):
    out = MATRIX
    for name, args in re.findall(r"(\w+)\(([^)]*)\)", text or ""):
        v = [float(x) for x in re.split(r"[\s,]+", args.strip())]
        if name == "translate":
            step = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale":
            step = (v[0], 0, 0, v[-1], 0, 0)
        elif name == "rotate":
            r, (x, y) = math.radians(v[0]), v[1:] or (0, 0)
            step = times(times((1, 0, 0, 1, x, y), (math.cos(r), math.sin(r), -math.sin(r), math.cos(r), 0, 0)),
                         (1, 0, 0, 1, -x, -y))
        elif name == "matrix":
            step = tuple(v)
        else:
            raise ValueError(name)
        out = times(out, step)
    return out


ARGS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "Z": 0}


@lru_cache(maxsize=None)
def contours_of(data):
    """Path data as the contours of ``smufl_core.outline``, absolute."""
    tokens = re.findall(r"[A-Za-z]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", data)
    out, x, y, sx, sy, control, i, command = [], 0.0, 0.0, 0.0, 0.0, None, 0, None
    while i < len(tokens):
        if tokens[i].isalpha():
            command, i = tokens[i], i + 1
        kind = command.upper()
        n = ARGS[kind]
        v = [float(t) for t in tokens[i:i + n]]
        i += n
        if command.islower():
            base = {"H": [x], "V": [y]}.get(kind, [x, y] * 3)
            v = [a + b for a, b in zip(v, base)]
        if kind == "Z":
            x, y, control = sx, sy, None
            continue
        if kind == "M":
            out.append([])
            sx, sy, command = *v, "l" if command == "m" else "L"
        elif kind in "HV":
            v = [v[0], y] if kind == "H" else [x, v[0]]
            kind = "L"
        elif kind in "ST":
            first = control if control else (x, y)
            v = [2 * x - first[0], 2 * y - first[1], *v]
            kind = {"S": "C", "T": "Q"}[kind]
        if not out[-1] and kind != "M":
            out[-1].append(("M", x, y))
        out[-1].append((kind, *v))
        x, y = v[-2:]
        control = tuple(v[-4:-2]) if kind in "CQ" else None
    return [c for c in out if len(c) > 1]


def shapes(root, cairo):
    """Boxes of the glyphs of a page in drawing order, in the units of the root, y downwards."""
    ids = {e.get("id"): e for e in root.iter() if e.get("id")}
    out = []

    def paths(element, m):
        m = times(m, transform(element.get("transform")))
        found = moved(m, contours_of(element.get("d", ""))) if element.tag == SVG + "path" else []
        for child in element:
            found += paths(child, m)
        return found

    def walk(element, m):
        if element.tag in (SVG + "defs", SVG + "style"):
            return
        m = times(m, transform(element.get("transform")))
        if element.tag == SVG + "use":
            m = times(m, (1, 0, 0, 1, float(element.get("x", 0)), float(element.get("y", 0))))
            out.append(outline.bounds(paths(ids[(element.get(HREF) or element.get("href"))[1:]], m)))
        elif element.tag == SVG + "path" and not cairo and (
                "scale" in element.get("transform", "") or float(element.get("stroke-width", 1)) == 0):
            out.append(outline.bounds(moved(m, contours_of(element.get("d")))))
        for child in element:
            walk(child, m)

    walk(root, MATRIX)
    return out


@lru_cache(maxsize=None)
def font(path):
    return proto.Font(path)


def emmentaler(version, name):
    return next(proto.baseline.binary(version).parent.parent.glob(f"share/lilypond/*/fonts/otf/{name}.otf"))


def truth(path):
    """``[(scale of the page in mm, [(font file, glyph, box or None), ...]), ...]``, y downwards."""
    out, version = [], Path(path).parts[-4]
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        kind, *rest = line.split("\t")
        if kind == "PAGE":
            out.append((float(rest[2]), []))
        elif kind == "GLYPH":
            file, name, size, matrix = rest
            if file.lower().startswith("emmentaler"):       # LilyPond gives the name alone
                file = str(emmentaler(version, file))
            a, b, c, d, e, f = map(float, matrix.split())
            box = None
            if is_music(file):
                source = font(file)
                k = float(size) / source.units
                box = outline.bounds(moved(times((a, -b, c, -d, e, -f), (k, 0, 0, k, 0, 0)), source.contours(name)))
            out[-1][1].append((file, name, box))
    return out


def is_music(file):
    return "emmentaler" in file.lower() or Path(file).stem in proto.adapter.FONTS.values()


def geometry(variant_dir):
    """Differences of one variant, in staff spaces, for SMuFL and Emmentaler glyphs."""
    variant = variant_dir.name
    cairo = variant == "cairo"
    reference = truth((variant_dir if cairo else variant_dir.parent / "text") / "truth.tsv")
    files = proto.pages(variant_dir)
    out = {"pages": [len(files), len(reference)], "missing": 0, "smufl": [], "emmentaler": [], "size": 0.0}
    size_mm = []
    for file, (scale, glyphs) in zip(files, reference):
        root = ElementTree.parse(file).getroot()
        mm = [float(m[1]) * MM[m[2]] for m in (re.fullmatch(r"([\d.]+)(\w*)", root.get(k)) for k in ("width", "height"))]
        size_mm.append([round(x, 3) for x in mm])
        k = (25.4 / 72) / scale if cairo else 1.0
        found = shapes(root, cairo)
        wanted = glyphs if cairo else [g for g in glyphs if is_music(g[0]) and g[2]]
        if len(found) != len(wanted):
            out["missing"] += abs(len(found) - len(wanted))
            continue
        for box, (name_file, _name, expected) in zip(found, wanted):
            if expected is None:
                continue
            got = [v * k for v in box]
            key = "emmentaler" if "emmentaler" in name_file.lower() else "smufl"
            out[key].append(max(abs(g - e) for g, e in zip(got, expected)))
    out["size_mm"] = size_mm
    return out


def summary(values):
    if not values:
        return None
    return {"glyphs": len(values), "beyond": sum(v > TOLERANCE for v in values),
            "median": round(statistics.median(values), 6), "max": round(max(values), 6)}


def structure(variant_dir):
    out = Counter()
    ids, outside, private, href = [], 0, 0, Counter()
    for file in proto.pages(variant_dir):
        data = file.read_bytes()
        out["bytes"] += len(data)
        out["gzip"] += len(gzip.compress(data, 9, mtime=0))
        root = ElementTree.fromstring(data)
        page_ids = [e.get("id") for e in root.iter() if e.get("id")]
        out["duplicate_ids"] += len(page_ids) - len(set(page_ids))
        ids.append(set(page_ids))
        for e in root.iter():
            tag = e.tag.removeprefix(SVG)
            out["elements"] += 1
            out["_" + tag] += 1
            if tag == "text":
                private += sum(0xE000 <= ord(c) <= 0xF8FF for c in "".join(e.itertext()))
            link = e.get(HREF) or e.get("href")
            if link and tag == "a":
                href[link.split(":")[0]] += 1
            elif link and not link.startswith("#"):
                outside += 1
            if tag == "g" and e.get("class") == "chosen":
                out["output_attributes"] += 1
            if tag == "style" and re.search(r"url\((?!\"data:)", e.text or ""):
                outside += 1
    return {**{k: v for k, v in sorted(out.items())}, "links": dict(href), "private_text": private,
            "outside": outside, "ids": sum(map(len, ids)),
            "ids_shared_by_pages": len(set.intersection(*ids)) if len(ids) > 1 else 0}


def one(args):
    what, path = args
    return (geometry if what == "geometry" else structure)(Path(path))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("what", choices=("geometry", "structure"))
    parser.add_argument("dir", type=Path)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    found = [d for d in sorted(args.dir.glob("*/*/*")) if d.name in proto.VARIANTS]
    if args.what == "geometry":         # B and A have no outlines: their text is checked in browsers
        found = [d for d in found if d.name not in ("text", "font-otf", "font-sub", "font-woff")]
    with ProcessPoolExecutor() as pool:
        results = list(pool.map(one, [(args.what, str(d)) for d in found]))
    table, bad = {}, 0
    for d, r in zip(found, results):
        name = "/".join(d.parts[-3:])
        if args.what == "geometry":
            r = {"pages": r["pages"], "missing": r["missing"], "size_mm": r["size_mm"],
                 "size_ok": all(abs(a - b) <= PAGE_TOLERANCE for s in r["size_mm"] for a, b in zip(s, A4)),
                 "smufl": summary(r["smufl"]), "emmentaler": summary(r["emmentaler"])}
            bad += r["missing"] or r["pages"][0] != r["pages"][1]
        table[name] = r
        print(name, json.dumps(r))
    if args.json:
        args.json.write_text(json.dumps(table, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
