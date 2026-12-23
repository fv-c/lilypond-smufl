#!/usr/bin/env python3
"""SVG.01: size and reading time of a file of outlines, for the choice of its form.

  read_cost.py --out DIR [--json FILE]

Two forms: ``numbers`` (one datum for each coordinate, the file of the ``path`` prototype) and
``strings`` (the path data of a glyph in one string, read only for the glyphs that are drawn),
for the glyphs of the mapping and for all the glyphs of the font. Read with the restricted reader
of the adapter (``adapter/ly/smufl/profile.scm``), limits raised; best of five, inside LilyPond.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import proto  # noqa: E402

LY = r"""\version "2.26.0"
#(load "@READER@")
#(define limits '((bytes . 16000000) (depth . 8) (nodes . 9000000) (list-length . 1000000)
                  (string-length . 1000000) (symbol-length . 64) (integer-digits . 9) (fraction-digits . 4)))
#(define (seconds file)
   (let ((start (get-internal-real-time)))
     (smufl-profile:parse (smufl-profile:read-text file limits) limits)
     (/ (- (get-internal-real-time) start) 1.0 internal-time-units-per-second)))
#(for-each (lambda (f) (format #t "READ\t~a\t~a\n" (basename f)
                         (apply min (map (lambda (i) (seconds f)) '(1 2 3 4 5)))))
           '(@FILES@))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", required=True)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    out = Path(args.out).resolve() / "read"
    work, fonts = proto.prepare(out, ["bravura", "leland", "petaluma"])
    files = {}
    for name, font in fonts.items():
        mapped = proto.mapped_codepoints(work / f"{name}.smufl.scm")
        every = {c for c in font.gids if 0xE000 <= c <= 0xF8FF}
        for which, codes in (("mapped", mapped), ("all", every)):
            path = out / f"{name}-{which}-numbers.scm"
            count = proto.write_outlines(font, path, codes)
            files[path.name] = {"glyphs": count, "bytes": path.stat().st_size}
            rows = [f'({c} "{proto.path_data(font.contours(c))}")' for c in sorted(codes)
                    if c in font.gids and font.contours(c)]
            path = out / f"{name}-{which}-strings.scm"
            path.write_text(f"({font.units}\n" + "\n".join(rows) + ")\n", encoding="ascii")
            files[path.name] = {"glyphs": len(rows), "bytes": path.stat().st_size}
    (out / "read.ly").write_text(
        LY.replace("@READER@", str(proto.ROOT / "adapter/ly/smufl/profile.scm"))
        .replace("@FILES@", " ".join(proto.scheme(out / f) for f in files)), encoding="utf-8")
    table = {}
    for version in proto.adapter.VERSIONS:
        r = subprocess.run([str(proto.baseline.binary(version)), "--svg", "-o", str(out), str(out / "read.ly")],
                           env=proto.baseline.clean_env(), capture_output=True, text=True, check=True)
        for name, seconds in re.findall(r"READ\t(\S+)\t(\S+)", r.stdout):
            table.setdefault(name, dict(files[name]))[version] = round(float(seconds), 3)
    for name, row in table.items():
        print(name, json.dumps(row))
    if args.json:
        args.json.write_text(json.dumps(table, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
