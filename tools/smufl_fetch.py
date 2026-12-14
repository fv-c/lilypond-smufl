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
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import manifest as mf  # noqa: E402

MANIFESTS = (ROOT / "data" / "smufl" / "manifest.json", ROOT / "data" / "fonts" / "manifest.json")


def download(url, target, size):
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location",
                    "--proto", "=https", "--proto-redir", "=https",
                    "--max-filesize", str(size), "--output", str(partial), url], check=True)
    partial.replace(target)


def check(target, sha256, size):
    digest, actual = mf.sha256_file(target, size)
    return digest == sha256 and actual == size


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dest", default=str(ROOT / ".cache" / "smufl-fetch"))
    args = parser.parse_args(argv)
    dest = Path(args.dest).resolve()
    failures = 0
    for path in MANIFESTS:
        manifest = mf.load(path)
        items = [(e.group, e.path, e.url, e.sha256, e.size, manifest.resolve(e)) for e in manifest.files]
        for ref in manifest.data.get("references", []):
            items.append(("references", ref["id"], ref["url"], ref["sha256"], ref["size"], None))
        for group, rel, url, sha256, size, vendored in items:
            target = dest / manifest.kind / group / rel
            download(url, target, size)
            ok = check(target, sha256, size)
            same = vendored is None or (vendored.exists() and vendored.read_bytes() == target.read_bytes())
            failures += (not ok) + (not same)
            print(f"{'OK ' if ok and same else 'BAD'} {manifest.kind}/{group}/{rel}"
                  + ("" if ok else " checksum/size mismatch")
                  + ("" if same else " differs from the versioned copy"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
