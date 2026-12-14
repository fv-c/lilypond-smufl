"""Command line: ``PYTHONPATH=src python3 -m smufl_core <command>``.

  verify                      check pinned data (both manifests) offline
  build --out FILE            offline build of the standard registry (draft format)
  font FONT_ID                parse a versioned font fixture (data/fonts/manifest.json)
  metadata FILE               parse any SMuFL font metadata file

Exit status: 0 ok, 1 data errors, 2 usage errors. Never uses the network.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import sys

from . import build as b, manifest as mf, metadata as md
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


def cmd_build(args):
    diags = b.build(args.out, args.manifest)
    _print(diags.sorted(), args.verbose)
    data = open(args.out, "rb").read()
    print(f"{args.out}: {len(data)} bytes, sha256 {hashlib.sha256(data).hexdigest()}, "
          f"{len(diags.warnings)} warnings")
    return 0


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
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except DataError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
