"""Offline, reproducible build of the IR from pinned inputs.

``build`` reads only the files listed in ``data/smufl/manifest.json``, refuses to
run if any size or SHA-256 differs, builds the registry and writes the catalog
IR (:mod:`.ir`, task 02.03) deterministically: the same inputs give the same
bytes, independent of hash seed, locale, time or platform. ``build_font`` does
the same for one font's metadata. No timestamps, no absolute paths.

``serialize_draft0`` is the frozen writer of the provisional
``smufl-registry-draft`` 0 of tasks 02.01–02.02. It is no longer used by the
command line; it is kept, unchanged, only so that the migration of that format
to the IR (``ir.MIGRATIONS``) is tested against real output.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import codepoints as cp, ir, manifest as mf, metadata as md, registry as reg, safejson
from .diagnostics import DataError, Diagnostics

ROOT = Path(__file__).resolve().parent.parent.parent
SPEC_MANIFEST = ROOT / "data" / "smufl" / "manifest.json"
FONT_MANIFEST = ROOT / "data" / "fonts" / "manifest.json"
DRAFT_FORMAT = "smufl-registry-draft"
DRAFT_FORMAT_VERSION = 0
DRAFT_GENERATOR = "smufl_core 0.1.0"   # frozen: the draft writer is not maintained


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


def _font_manifest(manifest_path):
    manifest = mf.load(manifest_path)
    if manifest.kind != "font-metadata":
        raise DataError(_diag("manifest-field", manifest.path.name, "/kind", "not a font-metadata manifest"))
    checked = mf.verify(manifest)
    if checked.errors:
        raise DataError(checked)
    return manifest


def load_font_metadata(manifest_path, font_id, registry):
    """Parse one font fixture with the full metadata parser; return a ``metadata.Result``."""
    manifest = _font_manifest(manifest_path)
    entry = manifest.file("metadata", group=font_id)
    return md.parse_file(manifest.resolve(entry), registry, entry.path)


# --------------------------------------------------------------------------- IR (task 02.03)

def load_catalog(manifest_path=SPEC_MANIFEST) -> ir.CatalogIR:
    """Catalog IR of the pinned registry; raise :class:`DataError` on any error."""
    registry, diags, manifest = load_registry(manifest_path)
    if diags.errors:
        raise DataError(diags.sorted())
    return ir.make_catalog(registry, diags, manifest)


def font_ir(manifest_path, font_id, catalog: ir.CatalogIR) -> ir.FontIR:
    """Font IR of a versioned fixture, with origin and licence from the manifest."""
    manifest = _font_manifest(manifest_path)
    font = next((f for f in manifest.fonts if f.id == font_id), None)
    if font is None:
        raise KeyError(font_id)
    entry = manifest.file("metadata", group=font_id)
    data = manifest.resolve(entry).read_bytes()   # size and hash verified above
    result = md.parse(data, entry.path, catalog.registry)
    lic = next(e for e in font.files if e.path == font.license_file)
    raw = next(f for f in manifest.data["fonts"] if f.get("id") == font_id)
    origin = {"license": {"id": font.license_id, "file": font.license_file}}
    src = raw.get("source") if isinstance(raw.get("source"), dict) else {}
    for key in ("repository", "commit"):
        if isinstance(src.get(key), str):
            origin[key] = src[key]
    return ir.make_font(result, catalog, ir.Source("metadata", entry.path, entry.sha256, entry.size, entry.url),
                        origin, ir.Source("license", lic.path, lic.sha256, lic.size, lic.url))


def font_ir_from_file(path, catalog: ir.CatalogIR) -> ir.FontIR:
    """Font IR of any metadata file; its provenance is its base name, size and SHA-256."""
    path = Path(path)
    with path.open("rb") as handle:
        data = handle.read(safejson.DEFAULT_LIMITS.max_bytes + 1)
    result = md.parse(data, path.name, catalog.registry)
    source = ir.Source("metadata", path.name, hashlib.sha256(data).hexdigest(), len(data))
    return ir.make_font(result, catalog, source)


def write_atomic(output, data: bytes):
    output = Path(output)
    tmp = output.with_name(output.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(output)


# --------------------------------------------------------------------------- frozen draft writer

def serialize_draft0(registry, manifest, diagnostics) -> bytes:
    """Frozen writer of ``smufl-registry-draft`` 0 (02.01); only for migration tests."""
    inputs = {e.id: {"path": e.path, "sha256": e.sha256, "size": e.size} for e in manifest.files}
    document = {
        "format": DRAFT_FORMAT,
        "formatVersion": DRAFT_FORMAT_VERSION,
        "generator": DRAFT_GENERATOR,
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
    """Build the catalog IR and write ``output``; return its diagnostics (warnings).
    Nothing is written on error."""
    catalog = load_catalog(manifest_path)
    write_atomic(output, ir.serialize(catalog))
    return catalog.diagnostics
