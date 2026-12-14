"""Command line: ``PYTHONPATH=src python3 -m smufl_core <command>``.

  verify                      check pinned data (both manifests) offline
  build --out FILE            offline build of the catalog IR (smufl-ir 1.0)
  font FONT_ID                parse a versioned font fixture (data/fonts/manifest.json)
  metadata FILE               parse any SMuFL font metadata file
  ir-font (FONT_ID | --file F) --out FILE   font IR of a fixture or of any metadata file
  ir-check FILE [--catalog FILE]            read and validate an IR (or migratable) file
  ir-schema [--out FILE]      machine-readable schema of the IR
  query [--font ID | --font-ir FILE [--catalog FILE]] (TERM | --class NAME)
                              look up a glyph by name or U+XXXX, or a class; JSON output

Exit status: 0 ok, 1 data errors, 2 usage errors. Never uses the network.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
from pathlib import Path

from . import build as b, codepoints as cp, ir, manifest as mf, metadata as md, query as q
from .diagnostics import DataError


def _print(diags, verbose):
    for d in diags:
        if verbose or d.severity == "error":
            print(d, file=sys.stderr)


def cmd_verify(args):
    status = 0
    for path in (args.manifest, args.font_manifest):
        manifest = mf.load(path)
        diags = mf.verify(manifest)
        _print(diags, True)
        print(f"{manifest.path.name}: {len(manifest.files)} files, "
              f"{'OK' if not diags.errors else 'FAILED'}")
        status |= bool(diags.errors)
    return status


def _written(path, warnings):
    data = Path(path).read_bytes()
    print(f"{path}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}, {warnings} warnings")


def cmd_build(args):
    diags = b.build(args.out, args.manifest)
    _print(diags, args.verbose)
    _written(args.out, len(diags))
    return 0


def _catalog(args):
    if getattr(args, "catalog", None):
        result = ir.read(Path(args.catalog).read_bytes(), Path(args.catalog).name)
        if not result.ok or not isinstance(result.ir, ir.CatalogIR):
            _print(result.diagnostics.sorted(), True)
            raise DataError(result.diagnostics.errors or [])
        return result.ir
    return b.load_catalog(args.manifest)


def cmd_ir_font(args):
    catalog = _catalog(args)
    if (args.font_id is None) == (args.file is None):
        print("give a FONT_ID or --file, not both", file=sys.stderr)
        return 2
    try:
        font = b.font_ir(args.font_manifest, args.font_id, catalog) if args.font_id \
            else b.font_ir_from_file(args.file, catalog)
    except KeyError:
        print(f"unknown font id {args.font_id!r}", file=sys.stderr)
        return 2
    b.write_atomic(args.out, ir.serialize(font))
    _print(font.diagnostics, args.verbose)
    _written(args.out, len(font.diagnostics))
    return 0


def cmd_ir_check(args):
    path = Path(args.file)
    with path.open("rb") as handle:
        data = handle.read(ir.LIMITS.max_bytes + 1)
    catalog = _catalog(args)
    result = ir.read(data, path.name, catalog)
    _print(result.diagnostics.sorted(), args.verbose)
    if not result.ok:
        print(f"{path.name}: INVALID ({len(result.diagnostics.errors)} errors)")
        return 1
    x = result.ir
    what = (f"catalog SMuFL {x.smufl_version}, {len(x.registry.glyphs)} glyphs" if isinstance(x, ir.CatalogIR)
            else f"font {x.metadata.font_name} {x.metadata.font_version}")
    migrated = f", migrated from {result.migrated_from[0]} {result.migrated_from[1]}" \
        if result.migrated_from and result.migrated_from[0] != ir.FORMAT else ""
    print(f"{path.name}: OK, {what}, {len(x.diagnostics)} recorded warnings{migrated}")
    return 0


def cmd_ir_schema(args):
    data = ir.dumps(ir.schema_document())
    if args.out:
        b.write_atomic(args.out, data)
    else:
        sys.stdout.write(data.decode("ascii"))
    return 0


def _info(info):
    if info is None:
        return None
    out = {"name": info.name, "kind": info.kind, "codepoint": info.codepoint_text}
    if info.alternate_codepoint is not None:
        out["alternateCodepoint"] = cp.format_(info.alternate_codepoint)
    for key, value in (("description", info.description), ("range", info.range)):
        if value is not None:
            out[key] = value
    out["classes"] = list(info.classes)
    return out


def cmd_query(args):
    catalog = q.Catalog(_catalog(args))
    font = None
    if args.font:
        font = q.Font(catalog, b.font_ir(args.font_manifest, args.font, catalog.ir))
    elif args.font_ir:
        result = ir.read(Path(args.font_ir).read_bytes(), Path(args.font_ir).name, catalog.ir)
        if not result.ok or not isinstance(result.ir, ir.FontIR):
            _print(result.diagnostics.sorted(), True)
            return 1
        font = q.Font(catalog, result.ir)
    target = font or catalog
    if (args.term is None) == (args.cls is None):
        print("give a TERM or --class, not both", file=sys.stderr)
        return 2
    if args.cls is not None:
        out = {"class": args.cls, "members": list(target.members(args.cls))}
    elif args.term.startswith("U+"):
        try:
            value = q.codepoint(args.term)
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 2
        out = {"codepoint": args.term, "glyph": _info(target.by_codepoint(value)),
               "alternateOf": [_info(i) for i in catalog.by_alternate(value)]}
    else:
        info = target.glyph(args.term)
        out = {"name": args.term, "glyph": _info(info)}
        if font is not None and info is not None:
            bbox = font.bbox(args.term)
            out["bbox"] = None if bbox is None else {"bBoxSW": list(bbox.sw), "bBoxNE": list(bbox.ne)}
            out["anchors"] = {k: list(v) for k, v in sorted(font.anchors(args.term).items())}
            out["advanceWidth"] = font.advance_width(args.term)
    print(json.dumps(out, ensure_ascii=True, sort_keys=True, indent=1))
    found = out.get("members") or out.get("glyph") or out.get("alternateOf")
    return 0 if found else 1


def _registry(args):
    registry, diags, _ = b.load_registry(args.manifest)
    if diags.errors:
        raise DataError(diags.sorted())
    return registry


def _report(result, verbose):
    _print(result.diagnostics.sorted(), verbose)
    counts = collections.Counter((d.severity, d.code) for d in result.diagnostics)
    summary = ", ".join(f"{s[0]}:{c}={n}" for (s, c), n in sorted(counts.items()))
    m = result.metadata
    if m is None:
        print(f"unusable: {summary}")
    else:
        print(f"{m.font_name} {m.font_version}: {'OK' if result.ok else 'ERRORS'}; "
              f"bboxes={len(m.bboxes)} anchors={len(m.anchors)} advances={len(m.advance_widths)} "
              f"alternates={len(m.alternates)} ligatures={len(m.ligatures)} sets={len(m.sets)} "
              f"optional={len(m.glyphs.optional)} implicit={len(m.glyphs.implicit)}; {summary}")
    return 0 if result.ok else 1


def cmd_font(args):
    registry = _registry(args)
    try:
        result = b.load_font_metadata(args.font_manifest, args.font_id, registry)
    except KeyError:
        print(f"unknown font id {args.font_id!r}", file=sys.stderr)
        return 2
    return _report(result, args.verbose)


def cmd_metadata(args):
    return _report(md.parse_file(args.file, _registry(args)), args.verbose)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="smufl_core")
    parser.add_argument("--manifest", default=str(b.SPEC_MANIFEST))
    parser.add_argument("--font-manifest", default=str(b.FONT_MANIFEST))
    parser.add_argument("-v", "--verbose", action="store_true", help="print warnings too")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("verify").set_defaults(func=cmd_verify)
    p = sub.add_parser("build")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_build)
    p = sub.add_parser("font")
    p.add_argument("font_id")
    p.set_defaults(func=cmd_font)
    p = sub.add_parser("metadata")
    p.add_argument("file")
    p.set_defaults(func=cmd_metadata)
    p = sub.add_parser("ir-font")
    p.add_argument("font_id", nargs="?")
    p.add_argument("--file")
    p.add_argument("--catalog", help="catalog IR to bind to (default: build from pinned data)")
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_ir_font)
    p = sub.add_parser("ir-check")
    p.add_argument("file")
    p.add_argument("--catalog")
    p.set_defaults(func=cmd_ir_check)
    p = sub.add_parser("ir-schema")
    p.add_argument("--out")
    p.set_defaults(func=cmd_ir_schema)
    p = sub.add_parser("query")
    p.add_argument("term", nargs="?")
    p.add_argument("--class", dest="cls")
    p.add_argument("--font")
    p.add_argument("--font-ir")
    p.add_argument("--catalog")
    p.set_defaults(func=cmd_query)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except DataError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
