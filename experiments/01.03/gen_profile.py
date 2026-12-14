#!/usr/bin/env python3
"""Spike 01.03 (NOT production): turn SMuFL JSON into plain Scheme data.

  gen_profile.py mapping  MAPPING.json GLYPHNAMES.json OUT.scm
  gen_profile.py profile  METADATA.json GLYPHNAMES.json MAPPING.json OUT.scm [--drop NAME ...]

The output is a single S-expression made only of lists, symbols, strings and
numbers: the LilyPond side reads it with `read`, never with `eval`. Input JSON is
untrusted: size and nesting are bounded, names, numbers and code points are
validated, and anything unexpected aborts the generation.
"""

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

MAX_BYTES = 16 * 1024 * 1024   # Bravura's metadata is ~1 MiB
MAX_DEPTH = 8                  # SMuFL metadata nests at most 4 levels
MAX_COORD = 64.0               # staff spaces; larger values are not plausible
FORMAT = 1
NAME = re.compile(r"[A-Za-z][A-Za-z0-9]{0,63}\Z")
LILY_NAME = re.compile(r"[a-z]+\.[A-Za-z0-9_.]{1,48}\Z")
FONT_NAME = re.compile(r"[A-Za-z0-9 ._-]{1,64}\Z")
ANCHORS = ("stemUpSE", "stemDownNW", "stemUpNW", "stemDownSW")


class InputError(Exception):
    pass


def depth(value, level=1):
    if level > MAX_DEPTH:
        raise InputError("JSON nesting deeper than %d" % MAX_DEPTH)
    if isinstance(value, dict):
        for item in value.values():
            depth(item, level + 1)
    elif isinstance(value, list):
        for item in value:
            depth(item, level + 1)


def load_json(path):
    path = Path(path)
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise InputError(f"{path.name}: {size} bytes exceeds {MAX_BYTES}")
    raw = path.read_bytes()
    try:
        data = json.loads(raw.decode("utf-8"),
                          parse_constant=lambda c: (_ for _ in ()).throw(InputError(c)))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise InputError(f"{path.name}: {exc}") from None
    if not isinstance(data, dict):
        raise InputError(f"{path.name}: top level is not an object")
    depth(data)
    return data, hashlib.sha256(raw).hexdigest()


def number(value, where):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(f"{where}: not a number")
    value = float(value)
    if not math.isfinite(value) or abs(value) > MAX_COORD:
        raise InputError(f"{where}: out of range")
    return value


def point(value, where):
    if not isinstance(value, list) or len(value) != 2:
        raise InputError(f"{where}: expected [x, y]")
    return number(value[0], where), number(value[1], where)


def codepoint(text, where):
    match = re.fullmatch(r"U\+([0-9A-F]{4,6})", text or "")
    if not match:
        raise InputError(f"{where}: bad code point {text!r}")
    value = int(match.group(1), 16)
    if not (0xE000 <= value <= 0xF8FF or 0x1D100 <= value <= 0x1D1FF):
        raise InputError(f"{where}: code point outside PUA/musical symbols")
    return value


def fmt(x):
    text = ("%.4f" % x).rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def scheme_string(text, pattern, where):
    if not pattern.match(text):
        raise InputError(f"{where}: rejected string {text!r}")
    return '"%s"' % text  # patterns exclude quotes and backslashes


def read_mapping(path, glyphnames):
    data, digest = load_json(path)
    if data.get("schemaVersion") != 1:
        raise InputError("mapping: unsupported schemaVersion")
    entries = []
    for i, entry in enumerate(data.get("entries", [])):
        lily = entry.get("lilypondName", "")
        names = entry.get("smuflNames", [])
        if not LILY_NAME.match(lily) or entry.get("strategy") != "direct" or len(names) != 1:
            raise InputError(f"mapping entry {i}: unsupported")
        if not NAME.match(names[0]) or names[0] not in glyphnames:
            raise InputError(f"mapping entry {i}: {names[0]!r} not in SMuFL glyphnames")
        entries.append((lily, names[0]))
    return entries, digest


def cmd_mapping(args):
    glyphnames, gdigest = load_json(args.glyphnames)
    entries, digest = read_mapping(args.mapping, glyphnames)
    lines = [f"(smufl-mapping (format {FORMAT}) (smufl-version \"1.4\")",
             f" (source-sha256 \"{digest}\") (glyphnames-sha256 \"{gdigest}\")",
             " (entries"]
    lines += [f"  (\"{lily}\" {name})" for lily, name in entries]
    lines.append(" ))")
    Path(args.out).write_text("\n".join(lines) + "\n")


def cmd_profile(args):
    glyphnames, gdigest = load_json(args.glyphnames)
    meta, digest = load_json(args.metadata)
    entries, _ = read_mapping(args.mapping, glyphnames)
    font = scheme_string(str(meta.get("fontName", "")), FONT_NAME, "fontName")
    raw_version = meta.get("fontVersion", 0)
    # the spec says number; Leland and Ekmelos ship a string ("0.80")
    if isinstance(raw_version, str) and re.fullmatch(r"\d{1,4}(\.\d{1,6})?", raw_version):
        version = raw_version
    else:
        version = fmt(number(raw_version, "fontVersion"))
    bboxes = meta.get("glyphBBoxes", {})
    anchors = meta.get("glyphsWithAnchors", {})
    defaults = meta.get("engravingDefaults", {})
    if not all(isinstance(x, dict) for x in (bboxes, anchors, defaults)):
        raise InputError("metadata: wrong section types")
    out = [f"(smufl-profile (format {FORMAT}) (smufl-version \"1.4\")",
           f" (font-name {font}) (font-version \"{version}\")",
           f" (source-sha256 \"{digest}\") (glyphnames-sha256 \"{gdigest}\")",
           " (engraving-defaults"]
    for key in sorted(defaults):
        value = defaults[key]
        if NAME.match(key) and isinstance(value, (int, float)) and not isinstance(value, bool):
            out.append(f"  ({key} {fmt(number(value, key))})")
    out.append(" )")
    out.append(" (glyphs")
    missing = []
    for name in sorted({name for _, name in entries}):
        box = bboxes.get(name)
        if box is None or name in args.drop:
            missing.append(name)
            continue
        if not isinstance(box, dict):
            raise InputError(f"{name}: bbox is not an object")
        sw = point(box.get("bBoxSW"), name)
        ne = point(box.get("bBoxNE"), name)
        if sw[0] > ne[0] or sw[1] > ne[1]:
            raise InputError(f"{name}: inverted bbox")
        cp = codepoint(glyphnames[name].get("codepoint"), name)
        item = f"  ({name} {cp} (bbox {' '.join(fmt(v) for v in sw + ne)})"
        for anchor in ANCHORS:
            value = (anchors.get(name) or {}).get(anchor)
            if value is not None:
                item += f" ({anchor} {' '.join(fmt(v) for v in point(value, name))})"
        out.append(item + ")")
    out.append(" )")
    out.append(f" (missing {' '.join(missing)}))")
    Path(args.out).write_text("\n".join(out) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    m = sub.add_parser("mapping")
    m.add_argument("mapping")
    m.add_argument("glyphnames")
    m.add_argument("out")
    p = sub.add_parser("profile")
    p.add_argument("metadata")
    p.add_argument("glyphnames")
    p.add_argument("mapping")
    p.add_argument("out")
    p.add_argument("--drop", action="append", default=[],
                   help="pretend the font lacks this glyph (fallback test)")
    args = parser.parse_args()
    try:
        {"mapping": cmd_mapping, "profile": cmd_profile}[args.command](args)
    except (InputError, OSError) as exc:
        sys.exit(f"gen_profile: {exc}")


if __name__ == "__main__":
    main()
