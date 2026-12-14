#!/usr/bin/env python3
"""Explicit download of the pinned SMuFL and font-metadata inputs (task 02.01).

  python3 tools/smufl_fetch.py [--dest DIR]

Downloads every file listed in data/smufl/manifest.json (files and references)
and data/fonts/manifest.json into DIR (default .cache/smufl-fetch), checks size
and SHA-256 against the manifest and compares each file with the copy versioned
in data/. It never writes into data/: updating pinned data is a reviewed change
of the manifest and the files together.

This is the only network access of the data pipeline; the build
(`python3 -m smufl_core build`) is offline. Downloads use curl with HTTPS only
and the system trust store (some Python installations lack CA certificates,
see task 01.01), arguments passed as a list (no shell).
"""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import manifest as mf  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

MANIFESTS = (ROOT / "data" / "smufl" / "manifest.json", ROOT / "data" / "fonts" / "manifest.json")
DATA = ROOT / "data"


class FetchError(Exception):
    pass


def destination(dest: Path, *parts) -> Path:
    """``dest/parts…``, refused if it leaves ``dest`` (parts come from validated
    manifests, this is a second line of defence)."""
    target = dest.joinpath(*parts).resolve()
    if dest not in target.parents:
        raise FetchError(f"{'/'.join(parts)} leaves the destination directory")
    return target


def download(url, target, size):
    """Download into an exclusively created temporary file, then rename; nothing
    is left behind on failure."""
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, partial = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".part", dir=target.parent)
    os.close(fd)
    try:
        result = subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                                 "--proto", "=https", "--proto-redir", "=https",
                                 "--max-filesize", str(size), "--output", partial, url],
                                capture_output=True, text=True)
        if result.returncode != 0:
            raise FetchError(f"curl exit {result.returncode}: {result.stderr.strip()[:200]}")
        os.replace(partial, target)
    except OSError as exc:
        raise FetchError(f"{type(exc).__name__}: {exc}") from None
    finally:
        if os.path.exists(partial):
            os.unlink(partial)


def check(target, sha256, size):
    digest, actual = mf.sha256_file(target, size)
    return digest == sha256 and actual == size


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dest", default=str(ROOT / ".cache" / "smufl-fetch"))
    args = parser.parse_args(argv)
    dest = Path(args.dest).resolve()
    data = DATA.resolve()
    if dest == data or data in dest.parents:
        print(f"refusing to download into the pinned data directory {data}", file=sys.stderr)
        return 2
    failures = 0
    for path in MANIFESTS:
        try:
            manifest = mf.load(path)
        except DataError as exc:
            print(exc, file=sys.stderr)
            return 1
        items = [(e.group, e.path, e.url, e.sha256, e.size, manifest.resolve(e)) for e in manifest.files]
        items += [("references", r.id, r.url, r.sha256, r.size, None) for r in manifest.references]
        for group, rel, url, sha256, size, vendored in items:
            label = f"{manifest.kind}/{group}/{rel}"
            try:
                target = destination(dest, manifest.kind, group, *rel.split("/"))
                download(url, target, size)
            except FetchError as exc:
                failures += 1
                print(f"BAD {label} {exc}")
                continue
            ok = check(target, sha256, size)
            # the versioned copy is compared by digest (its own size/hash: smufl_core verify)
            same = vendored is None or (vendored.is_file() and check(vendored, sha256, size))
            failures += (not ok) + (not same)
            print(f"{'OK ' if ok and same else 'BAD'} {label}"
                  + ("" if ok else " checksum/size mismatch")
                  + ("" if same else " differs from the versioned copy"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
