#!/usr/bin/env python3
"""Golden fixtures of the IR (task 02.03): check them, or update them on purpose.

  python3 tools/ir_golden.py check     # exit 1 and list what differs
  python3 tools/ir_golden.py update    # rewrite the goldens (review the diff!)

Goldens, all under version control:

* ``tests/golden/ir/synthetic.ir.json`` — full bytes of the font IR of the
  hand-written ``synthetic_metadata.json`` (every edge case, small enough to review);
* ``tests/golden/ir/digests.json`` — size and SHA-256 of the catalog IR and of
  the font IR of every versioned font fixture (too large to version in full);
* ``docs/implementation/contract/02.03-ir-schema.json`` — the exported schema.

``tests/test_core_ir.py`` performs the same check. An update is legitimate only
when the IR changes on purpose (new generator version, new format, new data):
record why in the phase log. Offline; writes only the files above.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import build, ir  # noqa: E402

GOLDEN = ROOT / "tests" / "golden" / "ir"
SYNTHETIC = GOLDEN / "synthetic_metadata.json"
SCHEMA = ROOT / "docs" / "implementation" / "contract" / "02.03-ir-schema.json"


def _digest(data):
    return {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}


def generate() -> dict:
    """Path -> expected bytes of every golden file."""
    catalog = build.load_catalog()
    manifest = build.mf.load(build.FONT_MANIFEST)
    digests = {"generator": ir.GENERATOR, "formatVersion": list(ir.VERSION),
               "catalog": _digest(ir.serialize(catalog)), "fonts": {}}
    for font in manifest.fonts:
        digests["fonts"][font.id] = _digest(ir.serialize(build.font_ir(build.FONT_MANIFEST, font.id, catalog)))
    synthetic = ir.serialize(build.font_ir_from_file(SYNTHETIC, catalog))
    digests["synthetic"] = _digest(synthetic)
    return {
        GOLDEN / "synthetic.ir.json": synthetic,
        GOLDEN / "digests.json": (json.dumps(digests, indent=1, sort_keys=True) + "\n").encode("ascii"),
        SCHEMA: ir.dumps(ir.schema_document()),
    }


def differences(expected: dict) -> list:
    out = []
    for path, data in expected.items():
        if not path.exists():
            out.append(f"{path.relative_to(ROOT)}: missing")
        elif path.read_bytes() != data:
            out.append(f"{path.relative_to(ROOT)}: differs")
    return out


def main(argv):
    if argv not in (["check"], ["update"]):
        print(__doc__, file=sys.stderr)
        return 2
    expected = generate()
    diff = differences(expected)
    if argv == ["check"]:
        for line in diff:
            print(line)
        print("goldens OK" if not diff else f"{len(diff)} golden file(s) differ")
        return 1 if diff else 0
    for path, data in expected.items():
        if path.exists() and path.read_bytes() == data:
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        build.write_atomic(path, data)
        print(f"updated {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
