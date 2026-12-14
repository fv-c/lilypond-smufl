"""Offline, reproducible build of the standard registry from pinned inputs.

``build`` reads only the files listed in ``data/smufl/manifest.json``, refuses to
run if any size or SHA-256 differs, builds the registry and serialises it
deterministically: the same inputs give the same bytes, independent of hash
seed, locale, time or platform. No timestamps, no absolute paths.

The output format ``smufl-registry-draft`` is a provisional build product of
task 02.01 so that reproducibility can be tested; the versioned IR contract is
defined in task 02.03 and will replace it.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import __version__, codepoints as cp, manifest as mf, metadata as md, registry as reg, safejson
from .diagnostics import DataError, Diagnostics

ROOT = Path(__file__).resolve().parent.parent.parent
SPEC_MANIFEST = ROOT / "data" / "smufl" / "manifest.json"
FONT_MANIFEST = ROOT / "data" / "fonts" / "manifest.json"
DRAFT_FORMAT = "smufl-registry-draft"
DRAFT_FORMAT_VERSION = 0


def load_registry(manifest_path=SPEC_MANIFEST):
    """Verify the pinned inputs and build the registry.

    Return ``(registry, diagnostics, manifest)``; raise :class:`DataError` if the
    inputs do not verify or cannot be parsed. Registry errors are returned, not
    raised, so that all of them can be reported.
    """
    manifest = mf.load(manifest_path)
    if manifest.kind != "smufl-spec":
        raise DataError(_diag("manifest-field", manifest.path.name, "/kind", "not a smufl-spec manifest"))
    checked = mf.verify(manifest)
    if checked.errors:
        raise DataError(checked)
    diags = Diagnostics()
    docs = {}
    for file_id in ("glyphnames", "classes", "ranges"):
        entry = manifest.file(file_id)
        value, found = safejson.load(manifest.resolve(entry), entry.path)
        docs[file_id] = value
        diags.extend(found)
    registry, found = reg.build(docs["glyphnames"], docs["classes"], docs["ranges"],
                                manifest.data["smuflVersion"],
                                tuple(manifest.file(i).path for i in ("glyphnames", "classes", "ranges")))
    diags.extend(found)
    return registry, diags, manifest


def load_font(manifest_path, font_id, registry):
    """Load one font's optional glyphs from the font-metadata manifest."""
    manifest = mf.load(manifest_path)
    if manifest.kind != "font-metadata":
        raise DataError(_diag("manifest-field", manifest.path.name, "/kind", "not a font-metadata manifest"))
    checked = mf.verify(manifest)
    if checked.errors:
        raise DataError(checked)
    entry = manifest.file("metadata", group=font_id)
    value, diags = safejson.load(manifest.resolve(entry), entry.path)
    glyphs, found = reg.font_glyphs(value, registry, entry.path)
    diags.extend(found)
    return glyphs, diags


def load_font_metadata(manifest_path, font_id, registry):
    """Parse one font fixture with the full metadata parser; return a ``metadata.Result``."""
    manifest = mf.load(manifest_path)
    if manifest.kind != "font-metadata":
        raise DataError(_diag("manifest-field", manifest.path.name, "/kind", "not a font-metadata manifest"))
    checked = mf.verify(manifest)
    if checked.errors:
        raise DataError(checked)
    entry = manifest.file("metadata", group=font_id)
    return md.parse_file(manifest.resolve(entry), registry, entry.path)


def serialize(registry, manifest, diagnostics) -> bytes:
    inputs = {e.id: {"path": e.path, "sha256": e.sha256, "size": e.size} for e in manifest.files}
    document = {
        "format": DRAFT_FORMAT,
        "formatVersion": DRAFT_FORMAT_VERSION,
        "generator": f"smufl_core {__version__}",
        "smuflVersion": registry.smufl_version,
        "source": {"commit": manifest.data["source"]["commit"], "inputs": dict(sorted(inputs.items()))},
        "counts": {"glyphs": len(registry.glyphs), "classes": len(registry.classes),
                   "ranges": len(registry.ranges)},
        "glyphs": [_glyph(g) for g in registry.sorted_glyphs()],
        "classes": {name: list(registry.classes[name]) for name in sorted(registry.classes)},
        "ranges": [{"name": r.name, "start": cp.format_(r.start), "end": cp.format_(r.end),
                    "description": r.description, "glyphs": len(r.glyphs)}
                   for r in sorted(registry.ranges.values(), key=lambda r: r.start)],
        "diagnostics": [d.as_dict() for d in diagnostics.sorted()],
    }
    text = json.dumps(document, ensure_ascii=True, indent=1, sort_keys=False, allow_nan=False)
    return (text + "\n").encode("ascii")


def _glyph(g):
    out = {"name": g.name, "codepoint": cp.format_(g.codepoint)}
    if g.alternate_codepoint is not None:
        out["alternateCodepoint"] = cp.format_(g.alternate_codepoint)
    out["description"] = g.description
    out["classes"] = list(g.classes)
    out["range"] = g.range
    return out


def _diag(code, source, where, message):
    d = Diagnostics()
    d.error(code, source, where, message)
    return list(d)


def build(output, manifest_path=SPEC_MANIFEST):
    """Build and write ``output``; return the diagnostics. Nothing is written on error."""
    registry, diags, manifest = load_registry(manifest_path)
    if diags.errors:
        raise DataError(diags.sorted())
    data = serialize(registry, manifest, diags)
    output = Path(output)
    tmp = output.with_name(output.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(output)
    return diags
