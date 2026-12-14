#!/usr/bin/env python3
"""Inventory of the glyphs LilyPond requests from its music font (task 03.01).

Inputs, all pinned:
  - the Emmentaler fonts of the official binaries (``.cache/lilypond``, package
    SHA-256 in ``baseline/pins.json``), read with ``smufl_core.otf``;
  - the LilyPond sources at the tag commits (``.cache/src/lilypond-<version>``);
  - the curated catalog ``data/mapping/lilypond-requests.json``: dynamic and text
    call sites, annotations, family rules and geometric elements.

Output: ``data/mapping/lilypond-inventory.json``, deterministic. It says which
glyphs exist, who requests them and how; it contains no SMuFL name or mapping.

  lily_inventory.py generate [--out PATH]   write the inventory
  lily_inventory.py check                   regenerate in memory, compare bytes
  lily_inventory.py summary                 Markdown tables for the documentation

Exit codes: 0 ok, 1 inconsistency (stale catalog, uncovered literal, difference),
2 usage error, 3 pinned inputs not available (no ``.cache``).
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import otf, safejson  # noqa: E402
from smufl_core.build import write_atomic  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

CATALOG = ROOT / "data" / "mapping" / "lilypond-requests.json"
INVENTORY = ROOT / "data" / "mapping" / "lilypond-inventory.json"
PINS = ROOT / "baseline" / "pins.json"
CACHE = ROOT / ".cache"
PLATFORM = "darwin-x86_64"  # packages actually run on the baseline host (pins.json)
MAX_SOURCE_BYTES = 4 * 1024 * 1024
REACH_ORDER = ("static", "enumerated", "pattern", "text", "open")


class InventoryError(Exception):
    """The catalog and the pinned inputs disagree; the message lists every problem."""


class Unavailable(Exception):
    """A pinned input is not present locally."""


# --- inputs -----------------------------------------------------------------

def _json(path):
    data = safejson.read_bounded(path, 8 * 1024 * 1024)
    value, _diags = safejson.loads(data, path.name)
    return value


def source_root(version):
    return CACHE / "src" / f"lilypond-{version}"


def font_dir(version):
    return (CACHE / "lilypond" / version / PLATFORM / f"lilypond-{version}" / "share"
            / "lilypond" / version / "fonts" / "otf")


def git_head(path):
    result = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"],
                            capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise Unavailable(f"{path}: not a git checkout ({result.stderr.strip()})")
    dirty = subprocess.run(["git", "-C", str(path), "status", "--porcelain"],
                           capture_output=True, text=True, check=False)
    if dirty.returncode != 0 or dirty.stdout.strip():
        raise InventoryError(f"{path}: working tree is not clean")
    return result.stdout.strip()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


# --- lexing -----------------------------------------------------------------

def _lex(text, line_comment, block, char_prefix):
    """Yield (line, literal) for double-quoted string literals outside comments."""
    out = []
    i, n, line = 0, len(text), 1
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            i += 1
        elif block and text.startswith(block[0], i):
            end = text.find(block[1], i + len(block[0]))
            end = n if end < 0 else end + len(block[1])
            line += text.count("\n", i, end)
            i = end
        elif text.startswith(line_comment, i):
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif char_prefix == "'" and c == "'":
            end = i + 1
            while end < n and text[end] != "'" and text[end] != "\n":
                end += 2 if text[end] == "\\" else 1
            i = end + 1
        elif char_prefix == "#\\" and text.startswith("#\\", i):
            i += 3
            while i < n and text[i].isalnum():
                i += 1
        elif c == '"':
            start_line, buf, i = line, [], i + 1
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    buf.append(text[i + 1] if text[i + 1] in '"\\' else text[i:i + 2])
                    if text[i + 1] == "\n":
                        line += 1
                    i += 2
                    continue
                if text[i] == "\n":
                    line += 1
                buf.append(text[i])
                i += 1
            i += 1
            out.append((start_line, "".join(buf)))
        else:
            i += 1
    return out


def literals(path, text):
    if path.endswith((".cc", ".hh")):
        return _lex(text, "//", ("/*", "*/"), "'")
    if path.endswith(".scm"):
        return _lex(text, ";", ("#|", "|#"), "#\\")
    return _lex(text, "%", ("%{", "%}"), "#\\")  # .ly


_DEF_CC = re.compile(r"^(?:[A-Za-z_][\w:]*::~?[A-Za-z_]\w*|[a-z_]\w*) \(")
_DEF_SCM = re.compile(r"^#?\((?:define[\w-]*|define-markup-command|define-scheme-function)"
                      r"\s+\(?([^\s()]+)")
_DEF_LY = re.compile(r"^([A-Za-z][A-Za-z-]*)\s*=")


def enclosing(path, lines, lineno):
    """Name of the top-level definition that contains ``lineno`` (best effort)."""
    for k in range(lineno - 1, -1, -1):
        text = lines[k]
        if path.endswith((".cc", ".hh")):
            m = _DEF_CC.match(text)
            if m:
                return text.split(" (")[0]
        elif path.endswith(".scm") or path.endswith(".ly"):
            m = _DEF_SCM.match(text) or (path.endswith(".ly") and _DEF_LY.match(text))
            if m:
                return m.group(1)
    return None


# --- versions ---------------------------------------------------------------

class Version:
    def __init__(self, name, pin, catalog):
        self.name = name
        self.pin = pin
        root = source_root(name)
        fonts = font_dir(name)
        if not root.is_dir() or not fonts.is_dir():
            raise Unavailable(f"{name}: missing {root if not root.is_dir() else fonts}")
        self.root = root
        head = git_head(root)
        if head != pin["commit"]:
            raise InventoryError(f"{name}: source HEAD {head} differs from pin {pin['commit']}")
        spec = catalog["fonts"]
        self.fonts = []
        names = None
        for size in spec["designSizes"]:
            path = fonts / spec["music"].format(size=size)
            font, record = self._font(path, size)
            if names is None:
                names = font.glyph_names
            elif font.glyph_names != names:
                raise InventoryError(f"{name}: {path.name} has a different glyph set")
            if size == spec["reference"]:
                self.music = font
            self.fonts.append(record)
        self.brace, record = self._font(fonts / spec["brace"], None)
        self.fonts.append(record)
        self.music_names = set(self.music.glyph_names) - {".notdef"}
        self.brace_names = set(self.brace.glyph_names) - {".notdef"}
        self.files = {}
        for pattern in catalog["scope"]["globs"]:
            for path in sorted(root.glob(pattern)):
                rel = path.relative_to(root).as_posix()
                data = safejson.read_bounded(path, MAX_SOURCE_BYTES, rel)
                self.files[rel] = data.decode("utf-8", errors="replace")
        self.lines = {}

    def _font(self, path, size):
        data = safejson.read_bounded(path, otf.MAX_FONT_BYTES, path.name)
        font = otf.parse(data, path.name)
        record = {"file": path.name, "sha256": sha256(data), "bytes": len(data),
                  "glyphs": len(font.glyph_names)}
        if size is not None:
            record["designSize"] = size
        return font, record

    def text(self, rel):
        if rel not in self.files:
            path = self.root / rel
            if not path.is_file():
                return None
            self.files[rel] = safejson.read_bounded(path, MAX_SOURCE_BYTES, rel).decode(
                "utf-8", errors="replace")
        return self.files[rel]

    def split(self, rel):
        if rel not in self.lines:
            self.lines[rel] = self.text(rel).splitlines()
        return self.lines[rel]

    def anchor_lines(self, rel, anchor):
        text = self.text(rel)
        if text is None:
            return []
        return [k + 1 for k, line in enumerate(self.split(rel)) if anchor in line]


def normalize(name):
    """``Font_metric::find_by_name`` replaces every ``-`` with ``M`` before the lookup."""
    return name.replace("-", "M")


# --- generation ---------------------------------------------------------------

def _anchor_for(site, version):
    anchor = site["anchor"]
    return anchor.get(version) if isinstance(anchor, dict) else anchor


def generate(catalog_path=CATALOG):
    catalog_bytes = safejson.read_bounded(catalog_path, 4 * 1024 * 1024)
    catalog, _ = safejson.loads(catalog_bytes, catalog_path.name)
    pins = _json(PINS)["lilypond"]["releases"]
    versions = {}
    for name in catalog["versions"]:
        versions[name] = Version(name, pins[name], catalog)
    problems = []
    prefixes = _prefixes(versions)
    requests, glyph_requests, brace_requests, unresolved = [], {}, {}, []
    universal = set()
    variants = {}

    def credit(table, version, glyph, request_id, reach):
        table.setdefault(glyph, {}).setdefault(version, []).append((request_id, reach))

    # 1. literal scan -> static requests; fragments must be covered by the catalog
    fragments = {}
    for req in catalog["requests"]:
        for frag in req.get("fragments", []):
            fragments.setdefault((req["site"]["file"], frag), []).append(req["id"])
    annotations = {(a["file"], a["literal"]): a for a in catalog["annotations"]}
    used_fragments, used_annotations = set(), set()
    static, dead = {}, {}
    for vname, v in versions.items():
        for rel in sorted(v.files):
            for line, lit in literals(rel, v.files[rel]):
                if not lit or len(lit) > 128:
                    continue
                key = (rel, lit)
                looks = prefixes.match(lit) is not None
                if lit in v.music_names and "." in lit or lit in v.brace_names:
                    if key in annotations and annotations[key]["role"] == "not-a-request":
                        used_annotations.add(key)
                        continue
                    static.setdefault(key, {}).setdefault(vname, []).append(line)
                elif looks:
                    if key in fragments:
                        used_fragments.add(key)
                    elif key in annotations and _applies(annotations[key], vname):
                        used_annotations.add(key)
                        ann = annotations[key]
                        if ann["role"] == "missing-glyph":
                            static.setdefault(key, {}).setdefault(vname, []).append(line)
                        elif ann["role"] == "dead-reference":
                            dead.setdefault((rel, lit, vname), []).append(line)
                    else:
                        problems.append(f"{vname} {rel}:{line}: literal {lit!r} looks like a "
                                        "glyph name and is not covered by the catalog")
    for key in fragments:
        if key not in used_fragments:
            problems.append(f"catalog fragment {key[1]!r} not found in {key[0]}")
    for key in annotations:
        if key not in used_annotations:
            problems.append(f"annotation {key[1]!r} in {key[0]} never applies")

    for (rel, lit, vname), lines in sorted(dead.items()):
        unresolved.append({"request": f"reference:{rel}:{lit}", "version": vname,
                           "kind": "dead-reference", "names": [lit],
                           "reason": annotations[(rel, lit)]["note"]})

    for (rel, lit), by_version in sorted(static.items()):
        rid = f"static:{rel}:{lit}"
        record = {"id": rid, "origin": "scan", "kind": "static", "file": rel, "literal": lit,
                  "lines": {}, "contexts": {}, "resolved": {}, "missing": {}}
        ann = annotations.get((rel, lit))
        if ann:
            record["note"] = ann["note"]
        for vname, lines in sorted(by_version.items()):
            v = versions[vname]
            record["lines"][vname] = lines
            record["contexts"][vname] = sorted({c for c in (enclosing(rel, v.split(rel), ln)
                                                            for ln in lines) if c})
            if lit in v.music_names:
                record["resolved"][vname] = [lit]
                credit(glyph_requests, vname, lit, rid, "static")
            elif lit in v.brace_names:
                record["resolved"][vname] = [lit]
                credit(brace_requests, vname, lit, rid, "static")
            else:
                record["missing"][vname] = [lit]
                unresolved.append({"request": rid, "version": vname, "kind": "missing-glyph",
                                   "names": [lit], "reason": ann["note"] if ann else ""})
        requests.append(record)

    # 2. catalog requests
    for req in catalog["requests"]:
        record = {"id": req["id"], "origin": "catalog", "kind": req["kind"],
                  "file": req["site"]["file"], "family": req["family"],
                  "contexts": req["contexts"], "construction": req["construction"],
                  "closed": req["closed"], "lines": {}, "resolved": {}, "missing": {}}
        if not req["closed"]:
            record["openReason"] = req["openReason"]
        for vname, v in versions.items():
            if "versions" in req and vname not in req["versions"]:
                continue
            anchor = _anchor_for(req["site"], vname)
            found = v.anchor_lines(req["site"]["file"], anchor) if anchor else []
            if len(found) != req["site"].get("occurrences", 1):
                problems.append(f"{vname} {req['id']}: anchor {anchor!r} found {len(found)} "
                                f"times in {req['site']['file']}")
                continue
            record["lines"][vname] = found
            names, missing, reach, font = _domain(req, v, problems)
            if req["domain"]["kind"] == "any":
                # reaches every glyph of the font: recorded once, not on each glyph
                record["reachesAll"] = font
                record["resolved"][vname] = []
                if font == "music":
                    universal.add(req["id"])
                    if not req["closed"]:
                        unresolved.append({"request": req["id"], "version": vname,
                                           "kind": "open-domain", "names": [],
                                           "reason": req["openReason"]})
                    continue
            record["resolved"][vname] = sorted(names)
            if missing:
                record["missing"][vname] = sorted(missing)
                unresolved.append({"request": req["id"], "version": vname,
                                   "kind": "missing-glyph", "names": sorted(missing),
                                   "reason": req.get("missingReason", "")})
            if not req["closed"]:
                unresolved.append({"request": req["id"], "version": vname,
                                   "kind": "open-domain", "names": [],
                                   "reason": req["openReason"]})
            table = brace_requests if font == "brace" else glyph_requests
            for g in names:
                credit(table, vname, g, req["id"], reach)
            for g, of in _variants(req, names, v).items():
                variants.setdefault(g, {}).setdefault(vname, []).append(of)
        requests.append(record)

    if problems:
        raise InventoryError("\n".join(problems))

    families = _families(catalog, versions, glyph_requests)
    glyphs = []
    all_names = sorted(set().union(*(v.music_names for v in versions.values())))
    for g in all_names:
        family, subfamily = families[g]
        entry = {"name": g, "family": family, "versions": {}}
        if subfamily:
            entry["subfamily"] = subfamily
        for vname, v in versions.items():
            if g not in v.music_names:
                continue
            reqs = glyph_requests.get(g, {}).get(vname, [])
            info = {"requests": sorted({r for r, _ in reqs}),
                    "reach": min((reach for _, reach in reqs), key=REACH_ORDER.index,
                                 default="open")}
            cps = sorted(cp for cp, name in v.music.cmap.items() if name == g)
            if cps:
                info["codepoints"] = [f"U+{cp:04X}" for cp in cps]
            gsub = [{"feature": s.feature, "kind": s.kind, "from": list(s.inputs)}
                    for s in v.music.substitutions if s.output == g]
            if gsub:
                info["gsub"] = gsub
            if g in variants and vname in variants[g]:
                info["variantOf"] = sorted({tuple(x) for x in variants[g][vname]})
                info["variantOf"] = [{"glyph": a, "kind": b, "request": c}
                                     for a, b, c in info["variantOf"]]
            entry["versions"][vname] = info
        glyphs.append(entry)

    series = []
    for sid, spec in catalog["sizeSeries"].items():
        entry = {"id": sid, "family": spec["family"], "subfamily": spec["subfamily"],
                 "font": catalog["fonts"]["brace"], "versions": {}}
        for vname, v in versions.items():
            members = sorted(v.brace_names, key=lambda s: (len(s), s))
            reqs = sorted({r for g in members for r, _ in brace_requests.get(g, {}).get(vname, [])})
            entry["versions"][vname] = {"members": len(members), "first": members[0],
                                        "last": members[-1], "requests": reqs}
        series.append(entry)

    geometric = []
    for item in catalog["geometric"]:
        record = {"id": item["id"], "label": item["label"], "family": item["family"],
                  "construction": item["construction"], "sites": []}
        if "subfamily" in item:
            record["subfamily"] = item["subfamily"]
        if "glyphs" in item:
            record["glyphs"] = item["glyphs"]
        for site in item["sites"]:
            out = {"file": site["file"], "anchor": site["anchor"], "lines": {}}
            for vname, v in versions.items():
                found = v.anchor_lines(site["file"], site["anchor"])
                if len(found) != 1:
                    problems.append(f"{vname} geometric {item['id']}: anchor "
                                    f"{site['anchor']!r} found {len(found)} times")
                    continue
                out["lines"][vname] = found[0]
            record["sites"].append(out)
        for g in item.get("glyphs", []):
            if not any(g in v.music_names for v in versions.values()):
                problems.append(f"geometric {item['id']}: glyph {g!r} not in the font")
        geometric.append(record)
    if problems:
        raise InventoryError("\n".join(problems))

    coverage = _coverage(catalog, versions, glyphs, series, geometric)
    unresolved.sort(key=lambda u: (u["kind"], u["request"], u["version"]))
    inventory = {
        "kind": "lilypond-inventory",
        "formatVersion": [1, 0],
        "generator": "tools/lily_inventory.py",
        "note": catalog["note"],
        "catalog": {"path": "data/mapping/lilypond-requests.json",
                    "sha256": sha256(catalog_bytes)},
        "scope": catalog["scope"],
        "nameNormalization": catalog["nameNormalization"],
        "versions": {vname: {"commit": v.pin["commit"], "tag": v.pin["tag"],
                             "package": {"file": v.pin["packages"][PLATFORM]["file"],
                                         "sha256": v.pin["packages"][PLATFORM]["sha256"]},
                             "fonts": v.fonts,
                             "designSizesIdenticalGlyphSets": True,
                             "gsubFeatures": list(v.music.features),
                             "fontWarnings": [str(w) for w in v.music.warnings],
                             "sourceFiles": len([f for f in v.files
                                                 if any(fnmatch.fnmatch(f, g)
                                                        for g in catalog["scope"]["globs"])])}
                     for vname, v in versions.items()},
        "universalRequests": sorted(universal),
        "families": catalog["families"],
        "coverage": coverage,
        "glyphs": glyphs,
        "sizeSeries": series,
        "geometric": geometric,
        "requests": sorted(requests, key=lambda r: r["id"]),
        "annotations": catalog["annotations"],
        "unresolved": unresolved,
    }
    return (json.dumps(inventory, indent=1, ensure_ascii=True, sort_keys=False) + "\n").encode()


def _applies(annotation, version):
    return "versions" not in annotation or version in annotation["versions"]


def _prefixes(versions):
    """Literals that look like glyph names: ``<family>.`` / ``<family>~`` with a family
    read from the fonts' dotted names, and ``brace``/``brace<N>``."""
    heads = set()
    for v in versions.values():
        for name in v.music_names:
            head = name.split(".")[0]
            if "." in name and head and head not in v.music_names:
                heads.add(head)
    alternatives = "|".join(sorted(re.escape(h) for h in heads))
    return re.compile(rf"^(?:(?:{alternatives})[.~]|brace(?:\d|$|~))")


def _extract(v, domain, problems, rid):
    text = v.text(domain["file"])
    if text is None:
        problems.append(f"{v.name} {rid}: extraction file {domain['file']} missing")
        return []
    pattern = re.compile(domain["regex"], re.M)
    found = []
    for m in pattern.finditer(text):
        found.extend(g for g in m.groups() if g)
    if not found:
        problems.append(f"{v.name} {rid}: extraction regex matched nothing in {domain['file']}")
    return found


def _domain(req, v, problems):
    """Return (resolved names, missing names, reach, font) for one catalog request."""
    d = req["domain"]
    kind = d["kind"]
    font = d.get("font", "music")
    pool = v.brace_names if font == "brace" else v.music_names
    if kind == "values":
        wanted = {normalize(x) for x in d["values"]}
        reach = "enumerated"
    elif kind == "extract":
        parts = _extract(v, d, problems, req["id"])
        for value in d.get("exclude", {}):
            if value not in parts:
                problems.append(f"{v.name} {req['id']}: excluded value {value!r} not extracted")
        parts = [p for p in parts if p not in d.get("exclude", {})]
        wanted = {normalize(d["prefix"] + p + s) for p in parts for s in d.get("suffixes", [""])}
        reach = "enumerated"
    elif kind == "pattern":
        rx = re.compile(d["regex"])
        return {g for g in pool if rx.fullmatch(g)}, set(), "pattern", font
    elif kind == "any":
        return set(pool), set(), "open", font
    elif kind == "text":
        return _text(v, d, problems, req["id"]), set(), ("enumerated" if req["closed"]
                                                          else "text"), font
    else:
        problems.append(f"{req['id']}: unknown domain kind {kind!r}")
        return set(), set(), "open", font
    return wanted & pool, wanted - pool, reach, font


def _text(v, d, problems, rid):
    """Glyphs reached through Pango: characters via cmap, then the GSUB features."""
    if d["chars"] == "any":
        # user text: any character, except the Private Use Areas, where Emmentaler
        # keeps an internal, version-dependent encoding of every glyph
        glyphs = {name for cp, name in v.music.cmap.items() if not _pua(cp)}
    else:
        chars = set(d["chars"]["literal"] if "literal" in d["chars"]
                    else "".join(_extract(v, d["chars"], problems, rid)))
        glyphs = set()
        for ch in sorted(chars):
            name = v.music.cmap.get(ord(ch))
            if name is None:
                problems.append(f"{v.name} {rid}: character {ch!r} not in the cmap")
            else:
                glyphs.add(name)
    features = set(d["features"])
    changed = True
    while changed:
        changed = False
        for s in v.music.substitutions:
            if s.feature in features and all(x in glyphs for x in s.inputs) \
                    and s.output not in glyphs:
                glyphs.add(s.output)
                changed = True
    return glyphs & v.music_names


def _pua(cp):
    return 0xE000 <= cp <= 0xF8FF or 0xF0000 <= cp <= 0xFFFFD or 0x100000 <= cp <= 0x10FFFD


def _variants(req, names, v):
    out = {}
    d = req["domain"]
    for suffix, kind in d.get("variants", {}).items():
        for g in names:
            if g.endswith(suffix) and g[: -len(suffix)] in v.music_names:
                out[g] = (g[: -len(suffix)], kind, req["id"])
    return out


def _script_categories(catalog, versions):
    """Map ``scripts.X`` glyphs to LilyPond's own documented script categories."""
    spec = catalog["scriptCategories"]
    result = {}
    for vname, v in versions.items():
        doc = v.text(spec["documentation"])
        sections, current = {}, None
        for line in doc.splitlines():
            m = re.match(r"@appendixsubsec (.+)$", line)
            if m:
                current = m.group(1).strip() if m.group(1).strip() in spec["sections"] else None
                continue
            if line.startswith("@node ") and current and "scripts" not in line:
                current = None
            m = re.match(r"@funindex \\([A-Za-z]+)$", line)
            if current and m:
                sections.setdefault(current, set()).add(m.group(1))
        commands = {}
        for rel in sorted(f for f in v.files if fnmatch.fnmatch(f, spec["commands"])):
            for cmd, art in re.findall(r"^(\w+) = #\(make-articulation '([\w-]+)",
                                       v.files[rel], re.M):
                commands.setdefault(cmd, art)
        stencils, name = {}, None
        for line in v.text(spec["alist"]).splitlines():
            m = re.match(r"^    \(([a-z][\w-]*)$", line)
            if m:
                name = m.group(1)
            m = re.search(r'\(script-stencil \. \(feta \. \("([^"]+)"\s*\.\s*"([^"]+)"\)\)\)', line)
            if m and name:
                stencils.setdefault(name, set()).update(m.groups())
        for section, cmds in sections.items():
            family, subfamily = spec["sections"][section]
            for cmd in cmds:
                art = commands.get(cmd)
                for part in stencils.get(art, ()):
                    glyph = "scripts." + part
                    if glyph in v.music_names:
                        result.setdefault(glyph, set()).add((family, subfamily))
    return result


def _families(catalog, versions, glyph_requests):
    scripts = _script_categories(catalog, versions)
    out, problems = {}, []
    names = sorted(set().union(*(v.music_names for v in versions.values())))
    for g in names:
        chosen = None
        for rule in catalog["familyRules"]:
            hit = None
            if "scripts" in rule and g in scripts:
                cats = sorted(scripts[g], key=lambda c: (c[0], c[1] or ""))
                if len(cats) > 1:
                    problems.append(f"{g}: documented in several script categories {cats}")
                hit = cats[0]
            elif "names" in rule and g in rule["names"]:
                hit = (rule["family"], rule.get("subfamily"))
            elif "request" in rule and any(r == rule["request"]
                                           for reqs in glyph_requests.get(g, {}).values()
                                           for r, _ in reqs):
                hit = (rule["family"], rule.get("subfamily"))
            elif "match" in rule and re.search(rule["match"], g):
                hit = (rule["family"], rule.get("subfamily"))
            if hit:
                chosen = hit
                break
        if chosen is None:
            problems.append(f"glyph {g!r} matches no family rule")
        out[g] = chosen
    for rule in catalog["familyRules"]:
        for g in rule.get("names", []):
            if g not in names:
                problems.append(f"family rule names {g!r}, not in the font")
    if problems:
        raise InventoryError("\n".join(problems))
    return out


def _coverage(catalog, versions, glyphs, series, geometric):
    fams = [f["id"] for f in catalog["families"]]
    out = {"definition": catalog["coverageDefinition"], "denominator": {}, "byFamily": {},
           "byReach": {}}
    for vname in versions:
        present = [g for g in glyphs if vname in g["versions"]]
        n_geo = len(geometric)
        out["denominator"][vname] = {"glyphs": len(present), "sizeSeries": len(series),
                                     "geometric": n_geo,
                                     "total": len(present) + len(series) + n_geo}
        by_family = {f: 0 for f in fams}
        for g in present:
            by_family[g["family"]] += 1
        for s in series:
            by_family[s["family"]] += 1
        for item in geometric:
            by_family[item["family"]] += 1
        out["byFamily"][vname] = by_family
        by_reach = {r: 0 for r in REACH_ORDER}
        for g in present:
            by_reach[g["versions"][vname]["reach"]] += 1
        out["byReach"][vname] = by_reach
    return out


# --- commands -----------------------------------------------------------------

def summary(data):
    inv = json.loads(data)
    vs = list(inv["versions"])
    rows = ["| Famiglia | " + " | ".join(vs) + " |", "|---|" + "---|" * len(vs)]
    for f in inv["families"]:
        rows.append(f"| {f['id']} ({f['label']}) | "
                    + " | ".join(str(inv["coverage"]["byFamily"][v][f["id"]]) for v in vs) + " |")
    rows.append("| **denominatore** | " + " | ".join(
        str(inv["coverage"]["denominator"][v]["total"]) for v in vs) + " |")
    rows += ["", "| Raggiungibilità | " + " | ".join(vs) + " |", "|---|" + "---|" * len(vs)]
    for r in REACH_ORDER:
        rows.append(f"| {r} | " + " | ".join(str(inv["coverage"]["byReach"][v][r]) for v in vs)
                    + " |")
    rows += ["", "| Richiesta non risolta | Tipo | Versioni | Nomi / motivo |", "|---|---|---|---|"]
    grouped = {}
    for u in inv["unresolved"]:
        key = (u["request"], u["kind"], tuple(u["names"]), u["reason"])
        grouped.setdefault(key, []).append(u["version"])
    for (req, kind, names, reason), versions in grouped.items():
        what = ", ".join(f"`{n}`" for n in names) if names else reason
        rows.append(f"| `{req}` | {kind} | {', '.join(versions)} | {what} |")
    return "\n".join(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate")
    gen.add_argument("--out", type=Path, default=INVENTORY)
    sub.add_parser("check")
    sub.add_parser("summary")
    args = parser.parse_args(argv)
    try:
        if args.command == "summary":
            print(summary(safejson.read_bounded(INVENTORY, 16 * 1024 * 1024)))
            return 0
        data = generate()
    except Unavailable as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3
    except InventoryError as exc:
        print(f"inconsistent:\n{exc}", file=sys.stderr)
        return 1
    except DataError as exc:
        print(exc, file=sys.stderr)
        return 1
    if args.command == "generate":
        out = args.out if args.out.is_absolute() else Path.cwd() / args.out
        write_atomic(out, data, protected=())
        print(f"{out}: {len(data)} bytes, sha256 {sha256(data)}")
        return 0
    current = safejson.read_bounded(INVENTORY, 16 * 1024 * 1024)
    if current != data:
        print(f"{INVENTORY.relative_to(ROOT)} differs from a fresh generation", file=sys.stderr)
        return 1
    print(f"{INVENTORY.relative_to(ROOT)}: identical ({len(data)} bytes, sha256 {sha256(data)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
