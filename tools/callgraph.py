#!/usr/bin/env python3
"""Resolve audit/callgraph.json against the pinned LilyPond clones.

  callgraph.py check   fail if a file:symbol is missing from either revision
  callgraph.py table   print the Markdown table with line numbers
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ROOT / ".cache" / "src"
VERSIONS = ("2.26.0", "2.27.6")


def entries():
    return json.loads((ROOT / "audit" / "callgraph.json").read_text(encoding="utf-8"))["entries"]


def line_of(version, entry):
    """First line containing the entry's anchor text, or None."""
    path = SOURCES / f"lilypond-{version}" / entry["file"]
    if not path.exists():
        return None
    anchor = entry.get("anchor", {}).get(version, entry["match"])
    for number, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
        if anchor in line:
            return number
    return None


def table():
    rows = ["| Stadio | file:symbol | riga 2.26.0 | riga 2.27.6 | Ruolo / dato letto |",
            "|---|---|---|---|---|"]
    for e in entries():
        lines = [line_of(v, e) or "—" for v in VERSIONS]
        rows.append(f"| {e['stage']} | `{e['file']}:{e['symbol']}` | {lines[0]} | "
                    f"{lines[1]} | {e['role']} |")
    return "\n".join(rows)


def main():
    if sys.argv[1:] == ["table"]:
        print(table())
    elif sys.argv[1:] == ["check"]:
        missing = [f"{v} {e['file']}:{e['symbol']}" for e in entries()
                   for v in VERSIONS if line_of(v, e) is None]
        print("\n".join(missing) or f"{len(entries())} entries found in both revisions")
        sys.exit(bool(missing))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
