#!/usr/bin/env python3
"""LilyPond to SMuFL mapping: generator, checks, measurements, comparison sheets (03.02).

Inputs:
  - ``data/mapping/smufl-rules.json``: the curated rules, the only file edited by hand;
  - ``data/mapping/lilypond-inventory.json``: the elements and the denominator (03.01);
  - the SMuFL 1.4 registry and the pinned metadata of Bravura, Leland and Petaluma;
  - ``data/mapping/emmentaler-metrics.json``: ink boxes measured on the pinned fonts.

Output: ``data/mapping/lilypond-smufl.json``, deterministic, read by
``smufl_core.mapping``. ``generate`` and ``check`` work offline, without ``.cache``.

  smufl_mapping.py generate [--out PATH]   write the table
  smufl_mapping.py check                   regenerate in memory, compare bytes
  smufl_mapping.py summary                 Markdown tables for the documentation
  smufl_mapping.py lookup NAME [facet=value ...] [--allow-substitutes]
  smufl_mapping.py metrics [--check]       measure the pinned Emmentaler fonts
  smufl_mapping.py sheets [--check]        draw the comparison sheets

Exit codes: 0 ok, 1 inconsistency or difference, 2 usage error, 3 pinned inputs not
available (``metrics`` and ``sheets`` need ``.cache``).
"""

from __future__ import annotations

import argparse
import html
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from lily_inventory import INVENTORY, Unavailable, font_dir, sha256  # noqa: E402
from smufl_core import mapping as mp  # noqa: E402
from smufl_core import safejson  # noqa: E402
from smufl_core.build import FONT_MANIFEST, load_registry, write_atomic  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

DATA = ROOT / "data" / "mapping"
RULES = DATA / "smufl-rules.json"
METRICS = DATA / "emmentaler-metrics.json"
TABLE = DATA / "lilypond-smufl.json"
SHEETS = ROOT / "docs" / "implementation" / "contract" / "03.02-confronto"
REFERENCE_FONTS = ("bravura", "leland", "petaluma")
SHEET_FONT = ROOT / ".cache" / "fonts" / "otf" / "Bravura.otf"
SIZES = (11, 13, 14, 16, 18, 20, 23, 26)
REFERENCE_SIZE = 20
POSITION_TOLERANCE = 0.1      # staff spaces, every edge of the ink box
SIZE_TOLERANCE = 0.1          # fraction of the width and height, at least 0.1 staff spaces
METRIC_CLASSES = ("compatible", "repositioned", "different-size", "no-bbox")
GROUP_KEYS = {"id", "status", "semantic", "graphic", "reason", "specRefs", "lilypondRefs",
              "rejected", "elements", "cases", "loss", "implied"}
OVERRIDE_KEYS = {"glyph", "recipe", "cases", "graphic", "loss", "implied", "rejected",
                 "scale", "rotate", "arg"}


class MappingError(Exception):
    """Rules and inputs disagree; the message lists every problem."""


def _load(path, max_depth=safejson.DEFAULT_LIMITS.max_depth):
    data = safejson.read_bounded(path, 16 * 1024 * 1024)
    value, diags = safejson.loads(data, path.name, safejson.Limits(max_depth=max_depth))
    if diags.errors:
        raise DataError(diags)
    return data, value


def _names(inventory):
    """Every element of the denominator: ``name -> (family, versions)``."""
    versions = list(inventory["versions"])
    out = {g["name"]: (g["family"], [v for v in versions if v in g["versions"]])
           for g in inventory["glyphs"]}
    for s in inventory["sizeSeries"]:
        out[s["id"]] = (s["family"], [v for v in versions if v in s["versions"]])
    for item in inventory["geometric"]:
        out[item["id"]] = (item["family"], versions)
    return out


# --------------------------------------------------------------------------- generation

def _expand(value, arg):
    """Replace ``{}`` in the glyph names of a group template."""
    if isinstance(value, dict):
        return {k: (v.replace("{}", arg) if k == "glyph" else _expand(v, arg))
                for k, v in value.items()}
    return [_expand(v, arg) for v in value] if isinstance(value, list) else value


def _record(name, family, versions, group, value):
    rec = {"name": name, "family": family, "versions": versions, "group": group["id"],
           "status": group["status"], "semantic": group["semantic"], "graphic": group["graphic"]}
    for key in ("implied", "cases", "loss"):
        if key in group:
            rec[key] = group[key]
    if isinstance(value, str):
        rec["glyph"] = value
    elif value is not None:
        rec.update({k: v for k, v in value.items() if k not in ("arg", "rejected")})
        if "arg" in value:
            rec["cases"] = _expand(rec["cases"], value["arg"])
    return rec


def _transform(box, scale, rotate):
    if rotate:
        x0, y0, x1, y1 = box
        corners = {90: [(-y0, x0), (-y1, x1)], -90: [(y0, -x0), (y1, -x1)],
                   180: [(-x0, -y0), (-x1, -y1)]}[rotate]
        xs, ys = zip(*corners)
        box = (min(xs), min(ys), max(xs), max(ys))
    return tuple(v * scale for v in box)


def compare_boxes(old, new):
    """Metric class of a replacement, from two ink boxes in staff spaces."""
    for axis in (0, 1):
        a, b = old[axis + 2] - old[axis], new[axis + 2] - new[axis]
        if abs(a - b) > max(POSITION_TOLERANCE, SIZE_TOLERANCE * a) + 1e-9:
            return "different-size"
    if all(abs(a - b) <= POSITION_TOLERANCE + 1e-9 for a, b in zip(old, new)):
        return "compatible"
    return "repositioned"


def _metric(rec, ink, boxes):
    """Measured class per single-glyph target and reference font; never a judgement."""
    out = {}
    for target in [rec] + rec.get("cases", []):
        glyph = target.get("glyph")
        scale = target.get("scale", 1)
        if glyph is None or ink is None or scale == "target-height":
            continue
        out[glyph] = {font: (compare_boxes(ink, _transform(boxes[font][glyph], scale,
                                                           target.get("rotate", 0)))
                             if glyph in boxes[font] else "no-bbox")
                      for font in REFERENCE_FONTS}
    return out


def _font_boxes():
    manifest = json.loads(safejson.read_bounded(FONT_MANIFEST, 1024 * 1024))
    boxes, inputs = {}, {}
    for font in REFERENCE_FONTS:
        path = FONT_MANIFEST.parent / font / f"{font}_metadata.json"
        data, value = _load(path)
        if sha256(data) not in json.dumps(manifest):
            raise MappingError(f"{path.name}: not the pinned metadata")
        boxes[font] = {g: (*b["bBoxSW"], *b["bBoxNE"]) for g, b in value["glyphBBoxes"].items()}
        inputs[path.relative_to(ROOT).as_posix()] = sha256(data)
    return boxes, inputs


def generate(rules_path=RULES, inventory_path=INVENTORY, metrics_path=METRICS) -> bytes:
    rules_bytes, rules = _load(rules_path, max_depth=9)     # one level more than the table
    inventory_bytes, inventory = _load(inventory_path)
    metrics_bytes, metrics = _load(metrics_path)
    registry, diags, _ = load_registry()
    if diags.errors:
        raise DataError(diags)
    boxes, font_inputs = _font_boxes()
    elements = _names(inventory)
    facets = rules["facets"]
    problems, records, groups, claimed, used = [], {}, {}, {}, {}

    for group in rules["groups"]:
        gid = group["id"]
        if gid in groups:
            problems.append(f"group {gid}: defined twice")
        if set(group) - GROUP_KEYS:
            problems.append(f"group {gid}: unknown keys {sorted(set(group) - GROUP_KEYS)}")
        if not group.get("reason") or not group.get("specRefs"):
            problems.append(f"group {gid}: reason and specRefs are mandatory")
        if not group["elements"]:
            problems.append(f"group {gid}: no elements")
        groups[gid] = {k: group[k] for k in ("reason", "specRefs", "lilypondRefs")}
        rejected = list(group.get("rejected", []))
        for name, value in group["elements"].items():
            if name in claimed:
                problems.append(f"{name}: in groups {claimed[name]} and {gid}")
                continue
            claimed[name] = gid
            if name not in elements:
                problems.append(f"{name}: not in the inventory")
                continue
            if isinstance(value, dict):
                if set(value) - OVERRIDE_KEYS:
                    problems.append(f"{name}: unknown keys {sorted(set(value) - OVERRIDE_KEYS)}")
                rejected += [r for r in value.get("rejected", []) if r not in rejected]
            rec = _record(name, *elements[name], group, value)
            for message in mp.element_problems(rec, registry.glyphs, facets, elements):
                problems.append(f"{name}: {message}")
            rec["metric"] = _metric(rec, metrics["glyphs"].get(name, {}).get("ink"), boxes)
            if not rec["metric"]:
                del rec["metric"]
            records[name] = rec
            for target in [rec] + rec.get("cases", []):
                for f in ("when", "implied"):
                    for facet, wanted in target.get(f, {}).items():
                        used.setdefault(facet, set()).update(map(str, mp.values_of(wanted)))
                for glyph in _glyphs(target):
                    claimed_by = groups[gid].setdefault("_targets", {})
                    claimed_by.setdefault(glyph, []).append(name)
        for r in rejected:
            if r["glyph"] not in registry.glyphs:
                problems.append(f"group {gid}: rejected {r['glyph']!r} is not a SMuFL glyph")
        targets = groups[gid].pop("_targets", {})
        if rejected:
            groups[gid]["rejected"] = rejected
        groups[gid]["_targets"] = targets

    for name in elements:
        if name not in claimed:
            problems.append(f"{name}: in the inventory but not classified")
    for facet, spec in facets.items():
        unused = {str(v) for v in spec["values"]} - used.get(facet, set())
        if unused:
            problems.append(f"facet {facet}: values never used {sorted(unused)}")
    if problems:
        raise MappingError("\n".join(problems))

    shared = {}
    for gid in groups:
        for glyph, names in groups[gid].pop("_targets").items():
            shared.setdefault(glyph, []).extend(names)
    ordered = [records[n] for n in sorted(records)]
    outside = sorted({n for u in inventory["unresolved"] if u["kind"] == "dead-reference"
                      for n in u["names"]})
    table = {
        "kind": mp.KIND,
        "formatVersion": mp.FORMAT_VERSION,
        "smuflVersion": rules["smuflVersion"],
        "generator": "tools/smufl_mapping.py",
        "note": "Generated: edit data/mapping/smufl-rules.json. Glyph names only; codepoints "
                "come from the SMuFL registry. The metric field is measured and does not "
                "decide the status.",
        "inputs": {"data/mapping/smufl-rules.json": sha256(rules_bytes),
                   "data/mapping/lilypond-inventory.json": sha256(inventory_bytes),
                   "data/mapping/emmentaler-metrics.json": sha256(metrics_bytes), **font_inputs},
        "specification": rules["specification"],
        "metricMethod": {"unit": "staff space", "emmentalerSize": REFERENCE_SIZE,
                         "positionTolerance": POSITION_TOLERANCE, "sizeTolerance": SIZE_TOLERANCE,
                         "classes": list(METRIC_CLASSES)},
        "facets": facets,
        "coverage": _coverage(inventory, ordered),
        "groups": dict(sorted(groups.items())),
        "elements": ordered,
        "sharedTargets": {g: sorted(set(n)) for g, n in sorted(shared.items())
                          if len(set(n)) > 1},
        "outsideDenominator": {"reason": "names requested by LilyPond sources that exist in no "
                                         "font; they are not elements and have no target",
                               "names": outside},
    }
    return _dump(table)


def _glyphs(target):
    if "glyph" in target:
        return [target["glyph"]]
    return [p["glyph"] for p in target.get("recipe", []) if "glyph" in p]


def _coverage(inventory, records):
    """Counts per version, family and status. The denominator is the inventory's."""
    families = [f["id"] for f in inventory["families"]]
    out = {}
    for version in inventory["versions"]:
        counts = Counter((r["family"], r["status"]) for r in records if version in r["versions"])
        matrix = {f: {s: counts[f, s] for s in mp.STATUSES} for f in families}
        declared = inventory["coverage"]["byFamily"][version]
        total = inventory["coverage"]["denominator"][version]["total"]
        for f in families:
            if sum(matrix[f].values()) != declared[f]:
                raise MappingError(f"{version} {f}: {sum(matrix[f].values())} classified, "
                                   f"{declared[f]} in the inventory")
        if sum(counts.values()) != total:
            raise MappingError(f"{version}: {sum(counts.values())} classified, {total} expected")
        out[version] = {"denominator": total, "byFamily": matrix,
                        "total": {s: sum(matrix[f][s] for f in families) for s in mp.STATUSES}}
    return out


def _dump(table) -> bytes:
    """One line per element, group and facet, so that differences are readable."""
    lines = ["{"]
    keys = list(table)
    for key in keys:
        comma = "," if key != keys[-1] else ""
        value = table[key]
        if key in ("elements", "groups", "facets", "sharedTargets"):
            is_map = isinstance(value, dict)
            items = [(json.dumps(k) + ": " if is_map else "") + json.dumps(v)
                     for k, v in (value.items() if is_map else ((None, v) for v in value))]
            lines.append(f" {json.dumps(key)}: " + "[{"[is_map])
            lines += [f"  {item}" + ("," if i < len(items) - 1 else "")
                      for i, item in enumerate(items)]
            lines.append(" " + "]}"[is_map] + comma)
        else:
            lines.append(f" {json.dumps(key)}: {json.dumps(value)}{comma}")
    return ("\n".join(lines + ["}"]) + "\n").encode("ascii")


# --------------------------------------------------------------------------- measurements

def measure() -> bytes:
    from cff_outline import Outlines
    _, inventory = _load(INVENTORY)
    fonts, inks = {}, {}
    for version in inventory["versions"]:
        directory = font_dir(version)
        fonts[version] = {}
        for size in SIZES:
            path = directory / f"emmentaler-{size}.otf"
            if not path.is_file():
                raise Unavailable(str(path))
            fonts[version][path.name] = sha256(path.read_bytes())
            if {"file": path.name, "sha256": fonts[version][path.name]} not in [
                    {k: f[k] for k in ("file", "sha256")}
                    for f in inventory["versions"][version]["fonts"]]:
                raise MappingError(f"{version} {path.name}: not the font of the inventory")
            font = Outlines(path)
            for name in font.names:
                inks.setdefault(name, {})[version, size] = font.ink(name)
    glyphs = {}
    for g in inventory["glyphs"]:
        name = g["name"]
        newest = list(g["versions"])[-1]
        ink = inks[name][newest, REFERENCE_SIZE]
        if ink is None:
            glyphs[name] = {"ink": None}
            continue
        glyphs[name] = {"ink": [round(v, 3) + 0.0 for v in ink]}

        def spread(keys):
            return round(max(max(abs(a - b) for a, b in zip(ink, inks[name][k])) for k in keys), 3)
        across_sizes = spread([(newest, s) for s in SIZES])
        across_versions = spread([(v, REFERENCE_SIZE) for v in g["versions"]])
        if across_sizes:
            glyphs[name]["sizeSpread"] = across_sizes
        if across_versions:
            glyphs[name]["versionSpread"] = across_versions
    head = {"kind": "emmentaler-metrics", "formatVersion": [1, 0],
            "generator": "tools/smufl_mapping.py metrics",
            "note": "Ink boxes [x0, y0, x1, y1] of the outlines in staff spaces, design size 20, "
                    "newest version that has the glyph; null without ink. sizeSpread and "
                    "versionSpread: largest change of an edge across the eight design sizes and "
                    "across the versions, omitted when zero.",
            "fonts": fonts}
    lines = [f" {json.dumps(k)}: {json.dumps(v)}," for k, v in head.items()]
    rows = [f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in glyphs.items()]
    return ("{\n" + "\n".join(lines) + '\n "glyphs": {\n' + ",\n".join(rows) + "\n }\n}\n").encode()


# --------------------------------------------------------------------------- sheets

CELL, ROW, LABEL, UNIT, PAGE = 120, 112, 8, 13, 1440


def _attr(text):
    return f'"{html.escape(text)}"'


def needs_review(rec):
    """Pairs that a reader must be able to see: everything not plainly the same sign."""
    return rec["status"] not in ("geometric", "unsupported") and rec["name"] != "brace" and (
        rec["status"] != "exact" or rec["graphic"] != "same")


def sheet_targets(rec):
    """Distinct drawings of a record: ``[(label, parts, transform)]``."""
    out = []
    for target in ([rec] if "cases" not in rec else rec["cases"]):
        parts = target["recipe"] if "recipe" in target else [{"glyph": target["glyph"]}]
        item = ("+".join(p.get("glyph", p.get("primitive")) for p in parts), parts,
                target.get("scale", 1), target.get("rotate", 0))
        if item not in out:
            out.append(item)
    return out


def _path(contours, k, ox, oy):
    d = []
    for contour in contours:
        for seg in contour:
            nums = [f"{(ox + v * k) if i % 2 == 0 else (oy - v * k):.1f}"
                    for i, v in enumerate(seg[1:])]
            d.append(seg[0] + " ".join(nums))
        d.append("Z")
    return "".join(d)


def _apply(contours, scale=1, rotate=0, dx=0.0, dy=0.0):
    cos, sin = {0: (1, 0), 90: (0, 1), -90: (0, -1), 180: (-1, 0)}[rotate]
    out = []
    for contour in contours:
        moved = []
        for seg in contour:
            v = seg[1:]
            pts = []
            for i in range(0, len(v), 2):
                x, y = v[i] * scale, v[i + 1] * scale
                pts += [x * cos - y * sin + dx, x * sin + y * cos + dy]
            moved.append((seg[0], *pts))
        out.append(moved)
    return out


def _box(x0, y0, x1, y1):
    return [[("M", x0, y0), ("L", x1, y0), ("L", x1, y1), ("L", x0, y1)]]


def _draw(parts, scale, rotate, font, registry, ink):
    """Outlines of a target, or ``None`` if the font lacks one of its glyphs."""
    from cff_outline import bounds
    out = []
    pen = 0.0
    inline = sum("glyph" in p for p in parts) > 1 and not any("staffSteps" in p for p in parts)
    for part in parts:
        if "primitive" in part:             # stem of a composite head
            x0, _, x1, _ = bounds(out)
            x0, x1 = ((x1 - 0.12, x1) if part["side"] == "right" else (x0, x0 + 0.12))
            y = (0.0, ink[3]) if part["direction"] == "up" else (ink[1], 0.0)
            out += _box(x0, y[0], x1, y[1])
            continue
        name = font.cmap.get(registry.glyphs[part["glyph"]].codepoint)
        if name is None:
            return None
        glyph = font.contours(name)
        out += _apply(glyph, scale, rotate, pen if inline else 0.0, part.get("staffSteps", 0) / 2)
        if inline:
            pen = bounds(out)[2]
    return out


def sheets():
    from cff_outline import Outlines, bounds
    if not SHEET_FONT.is_file():
        raise Unavailable(str(SHEET_FONT))
    _, inventory = _load(INVENTORY)
    registry = load_registry()[0]
    table = mp.load(TABLE, registry)
    newest = list(inventory["versions"])[-1]
    old = Outlines(font_dir(newest) / f"emmentaler-{REFERENCE_SIZE}.otf")
    new = Outlines(SHEET_FONT)
    files = {}
    for family in [f["id"] for f in inventory["families"]]:
        rows = [r for r in table.elements
                if r["family"] == family and needs_review(r) and r["name"] in old.names]
        if not rows:
            continue
        block = CELL * max(1 + len(sheet_targets(r)) for r in rows)
        columns = max(1, PAGE // block)
        width, height = block * columns, ROW * -(-len(rows) // columns)
        body = []
        for i, rec in enumerate(rows):
            targets = sheet_targets(rec)
            left = old.contours(rec["name"])
            ink = bounds(left)
            drawn = [(rec["name"], left)] + [
                (label if rotate == 0 else f"{label} {rotate}°",
                 _draw(parts, scale, rotate, new, registry, ink))
                for label, parts, scale, rotate in targets]
            boxes = [bounds(c) for _, c in drawn if c]
            w = max(b[2] - b[0] for b in boxes)
            top, low = max(1.0, *(b[3] for b in boxes)), min(-1.0, *(b[1] for b in boxes))
            k = min(UNIT, (CELL - 12) / w, (ROW - 30) / (top - low))
            oy = 4 + top * k
            cells = []
            for j, (label, contours) in enumerate(drawn):
                x = j * CELL
                lines = "".join(f"M{x + 4} {oy - n * k:.1f}h{CELL - 8}" for n in range(-2, 3)
                                if 2 <= oy - n * k <= ROW - 24)
                cells.append(f'<path class="s" d="{lines}"/>')
                if contours is None:
                    cells.append(f'<text x="{x + 4}" y="{ROW / 2:.0f}">no glyph</text>')
                else:
                    b = bounds(contours)
                    ox = x + CELL / 2 - (b[0] + b[2]) / 2 * k
                    cells.append(f'<path d="{_path(contours, k, ox, oy)}"/>')
                size = min(LABEL, (CELL - 6) / max(1, len(label)) / 0.56)
                cells.append(f'<text x="{x + 3}" y="{ROW - 12}" font-size="{size:.1f}">'
                             f"{html.escape(label)}</text>")
            cells.append(f'<text x="3" y="{ROW - 3}" class="n">{rec["status"]}, '
                         f'{rec["graphic"]}</text>')
            body.append(f'<g transform="translate({i % columns * block} {i // columns * ROW})" '
                        f'data-element={_attr(rec["name"])} '
                        f'data-targets={_attr(" ".join(t[0] for t in targets))}>'
                        + "".join(cells) + "</g>")
        files[f"{family}.svg"] = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" font-family="sans-serif" font-size="{LABEL}">\n'
            f"<title>Emmentaler {newest} (left) and Bravura: {family}</title>\n"
            "<style>.s{stroke:#bbb;stroke-width:.5;fill:none}.n{fill:#666;font-size:7px}</style>\n"
            f'<rect width="{width}" height="{height}" fill="#fff"/>\n'
            + "\n".join(body) + "\n</svg>\n").encode("utf-8")
    return files


# --------------------------------------------------------------------------- commands

def summary(data) -> str:
    table = json.loads(data)
    out = []
    for version, cov in table["coverage"].items():
        out += [f"LilyPond {version}", "",
                "| Famiglia | " + " | ".join(mp.STATUSES) + " | totale |",
                "|---|" + "---:|" * (len(mp.STATUSES) + 1)]
        for family, row in list(cov["byFamily"].items()) + [("**totale**", cov["total"])]:
            out.append(f"| {family} | " + " | ".join(str(row[s]) for s in mp.STATUSES)
                       + f" | {sum(row.values())} |")
        out.append("")
    out += ["| Font | " + " | ".join(METRIC_CLASSES) + " |", "|---|" + "---:|" * len(METRIC_CLASSES)]
    for font in REFERENCE_FONTS:
        counts = Counter(m[font] for e in table["elements"] for m in e.get("metric", {}).values())
        out.append(f"| {font} | " + " | ".join(str(counts[c]) for c in METRIC_CLASSES) + " |")
    return "\n".join(out)


def _context(pairs, facets):
    context = {}
    for pair in pairs:
        facet, sep, text = pair.partition("=")
        if not sep:
            raise ValueError(f"{pair!r} is not facet=value")
        numeric = facets.get(facet, {}).get("type") in ("integer", "length")
        context[facet] = int(text) if numeric else text
    return context


def _write_or_check(path, data, check):
    if check:
        same = path.is_file() and path.read_bytes() == data
        print(f"{path.name}: " + ("identical" if same else "differs"))
        return same
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, data, protected=())
    print(f"{path}: {len(data)} bytes, sha256 {sha256(data)}")
    return True


def run(args):
    if args.command == "summary":
        print(summary(safejson.read_bounded(TABLE, mp.MAX_BYTES)))
        return 0
    if args.command == "lookup":
        table = mp.load(TABLE, load_registry()[0])
        try:
            found = table.lookup(args.name, _context(args.context, table.facets),
                                 allow_substitutes=args.allow_substitutes)
        except ValueError as exc:
            print(exc, file=sys.stderr)
            return 2
        print(found)
        return 0 if found.outcome == "target" else 1
    if args.command == "metrics":
        return 0 if _write_or_check(METRICS, measure(), args.check) else 1
    if args.command == "sheets":
        files = sheets()
        ok = [_write_or_check(SHEETS / name, data, args.check) for name, data in files.items()]
        extra = {p.name for p in SHEETS.glob("*.svg")} - set(files)
        if extra:
            print(f"stale sheets: {sorted(extra)}", file=sys.stderr)
        return 0 if all(ok) and not extra else 1
    data = generate()
    if args.command == "generate":
        out = args.out if args.out.is_absolute() else Path.cwd() / args.out
        return 0 if _write_or_check(out, data, False) else 1
    mp.parse(data, TABLE.name, load_registry()[0])
    return 0 if _write_or_check(TABLE, data, True) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--out", type=Path, default=TABLE)
    sub.add_parser("check")
    sub.add_parser("summary")
    look = sub.add_parser("lookup")
    look.add_argument("name")
    look.add_argument("context", nargs="*")
    look.add_argument("--allow-substitutes", action="store_true")
    for name in ("metrics", "sheets"):
        sub.add_parser(name).add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        return run(args)
    except Unavailable as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3
    except (MappingError, DataError) as exc:
        print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
