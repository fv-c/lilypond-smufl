#!/usr/bin/env python3
"""Versioned evidence of the resolver (task 03.03).

  smufl_coverage.py cmaps [--check]     codepoints mapped by the pinned font files,
                                        data/mapping/reference-cmaps.json (needs .cache)
  smufl_coverage.py reports [--check]   coverage of Bravura, Leland and Petaluma, JSON and
                                        Markdown, from versioned files only
  smufl_coverage.py catalog [--check]   catalogue of the glyphs of the three fonts, JSON and
                                        Markdown, from versioned files only (task 08.03)

Exit codes: 0 ok, 1 inconsistency or difference, 2 usage error, 3 pinned inputs not
available.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import build as b, catalogue, coverage, fontview, mapping as mp, otf, safejson  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

TABLE = ROOT / "data" / "mapping" / "lilypond-smufl.json"
REPORTS = ROOT / "docs" / "implementation" / "contract" / "03.03-copertura"
CATALOGUES = ROOT / "docs" / "implementation" / "contract" / "08.03-catalogo"
PINS = ROOT / "audit" / "sources.json"
FONT_FILES = {"bravura": "Bravura", "leland": "Leland", "petaluma": "Petaluma"}
CACHE = ROOT / ".cache" / "fonts"


class Unavailable(Exception):
    pass


def cmaps() -> bytes:
    pins = json.loads(PINS.read_text(encoding="utf-8"))["files"]
    rows = []
    for font_id, name in FONT_FILES.items():
        path = CACHE / "otf" / f"{name}.otf"
        if not path.is_file():
            raise Unavailable(str(path))
        data = safejson.read_bounded(path, otf.MAX_FONT_BYTES)
        digest = hashlib.sha256(data).hexdigest()
        if digest != pins[f"otf/{name}.otf"]["sha256"]:
            raise DataError([f"{path.name}: not the pinned font"])
        record = {"file": path.name, "sha256": digest,
                  "metadataSha256": pins[f"meta/{name}/{font_id}_metadata.json"]["sha256"],
                  "codepoints": fontview.ranges(otf.parse(data, path.name).cmap)}
        rows.append(f"  {json.dumps(font_id)}: {json.dumps(record)}")
    head = {"kind": fontview.CMAPS_KIND, "formatVersion": fontview.CMAPS_VERSION,
            "generator": "tools/smufl_coverage.py cmaps",
            "note": "Codepoints mapped by the cmap of the pinned font files (audit/sources.json), "
                    "which are not in the repository. Facts about the files, no outlines."}
    lines = [f" {json.dumps(k)}: {json.dumps(v)}," for k, v in head.items()]
    return ("{\n" + "\n".join(lines) + '\n "fonts": {\n' + ",\n".join(rows) + "\n }\n}\n").encode("ascii")


def reports() -> dict:
    catalog = b.load_catalog()
    table = mp.load(TABLE, catalog.registry)
    snapshots = fontview.load_cmaps()
    files = {}
    for font_id in FONT_FILES:
        view = fontview.view(b.font_ir(b.FONT_MANIFEST, font_id, catalog), snapshot=snapshots[font_id])
        document = coverage.report(table, catalog.registry, view)
        files[f"{font_id}.json"] = coverage.dumps(document)
        files[f"{font_id}.md"] = coverage.markdown(document).encode("utf-8")
    return files


def catalogues() -> dict:
    catalog = b.load_catalog()
    table = mp.load(TABLE, catalog.registry)
    snapshots = fontview.load_cmaps()
    files = {}
    for font_id in FONT_FILES:
        font_ir = b.font_ir(b.FONT_MANIFEST, font_id, catalog)
        view = fontview.view(font_ir, snapshot=snapshots[font_id])
        document = catalogue.report(table, catalog.registry, font_ir, view)
        files[f"{font_id}.json"] = catalogue.dumps(document)
        files[f"{font_id}.md"] = catalogue.markdown(document).encode("utf-8")
    return files


def write_or_check(path, data, check):
    if check:
        same = path.is_file() and path.read_bytes() == data
        print(f"{path.name}: " + ("identical" if same else "differs"))
        return same
    path.parent.mkdir(parents=True, exist_ok=True)
    b.write_atomic(path, data, protected=())
    print(f"{path.name}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}")
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("cmaps", "reports", "catalog"):
        sub.add_parser(name).add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "cmaps":
            return 0 if write_or_check(fontview.CMAPS, cmaps(), args.check) else 1
        folder, files = (REPORTS, reports()) if args.command == "reports" else (CATALOGUES, catalogues())
        ok = [write_or_check(folder / name, data, args.check) for name, data in files.items()]
        extra = {p.name for p in folder.glob("*")} - set(files)
        if extra:
            print(f"stale {args.command}: {sorted(extra)}", file=sys.stderr)
        return 0 if all(ok) and not extra else 1
    except Unavailable as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3
    except DataError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
