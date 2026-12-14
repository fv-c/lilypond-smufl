"""Command line: ``PYTHONPATH=src python3 -m smufl_core <command>``.

  verify                      check pinned data (both manifests) offline
  build --out FILE            offline build of the standard registry (draft format)
  font FONT_ID                report a font fixture's optional / undeclared glyphs

Exit status: 0 ok, 1 data errors, 2 usage errors. Never uses the network.
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import sys

from . import build as b, manifest as mf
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


def cmd_font(args):
    registry, diags, _ = b.load_registry(args.manifest)
    if diags.errors:
        raise DataError(diags.sorted())
    try:
        glyphs, found = b.load_font(args.font_manifest, args.font_id, registry)
    except KeyError:
        print(f"unknown font id {args.font_id!r}", file=sys.stderr)
        return 2
    _print(found.sorted(), args.verbose)
    counts = collections.Counter(found.codes())
    print(f"{glyphs.font_name} {glyphs.font_version}: {len(glyphs.optional)} optional glyphs; "
          + ", ".join(f"{c}={n}" for c, n in sorted(counts.items())))
    return 1 if found.errors else 0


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
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except DataError as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
