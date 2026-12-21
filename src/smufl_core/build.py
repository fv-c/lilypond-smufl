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
import os
import tempfile
from pathlib import Path

from . import codepoints as cp, ir, manifest as mf, metadata as md, registry as reg, safejson
from .diagnostics import DataError, Diagnostics

ROOT = Path(__file__).resolve().parent.parent.parent
DATA = ROOT / "data"
SPEC_MANIFEST = DATA / "smufl" / "manifest.json"
FONT_MANIFEST = DATA / "fonts" / "manifest.json"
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
    font = next((f for f in manifest.fonts if f.id == font_id), None)
    if font is None:
        raise KeyError(font_id)
    entry = manifest.file("metadata", group=font_id)
    value, diags = safejson.load(manifest.resolve(entry), entry.path,
                                 safejson.Limits(max_bytes=min(entry.size, safejson.DEFAULT_LIMITS.max_bytes)))
    glyphs, found = reg.font_glyphs(value, registry, entry.path)
    diags.extend(found)
    for field_name, declared, actual in (("fontName", font.font_name, glyphs.font_name),
                                         ("fontVersion", font.font_version, glyphs.font_version)):
        if declared != actual:
            diags.error("manifest-mismatch", entry.path, "/" + field_name,
                        f"{actual!r} but the manifest declares {declared!r}")
    return glyphs, diags


def _font_manifest(manifest_path):
    manifest = mf.load(manifest_path)
    if manifest.kind != "font-metadata":
        raise DataError(_diag("manifest-field", manifest.path.name, "/kind", "not a font-metadata manifest"))
    checked = mf.verify(manifest)
    if checked.errors:
        raise DataError(checked)
    return manifest


def _fixture(manifest_path, font_id, registry):
    """Read and parse one verified font fixture; ``KeyError`` for an unknown id.

    The bytes parsed are the bytes hashed (no window between verification and
    reading), and the font's name and version must be those the manifest declares.
    """
    manifest = _font_manifest(manifest_path)
    font = next((f for f in manifest.fonts if f.id == font_id), None)
    if font is None:
        raise KeyError(font_id)
    entry = manifest.file("metadata", group=font_id)
    data = safejson.read_bounded(manifest.resolve(entry), entry.size, entry.path)
    if hashlib.sha256(data).hexdigest() != entry.sha256:
        raise DataError(_diag("checksum-mismatch", manifest.path.name, f"{font_id}/metadata",
                              f"{entry.path} changed after verification"))
    result = md.parse(data, entry.path, registry)
    m = result.metadata
    if m is not None:
        for field_name, declared, actual in (("fontName", font.font_name, m.font_name),
                                             ("fontVersion", font.font_version, m.font_version)):
            if declared != actual:
                result.diagnostics.error("manifest-mismatch", entry.path, "/" + field_name,
                                         f"{actual!r} but the manifest declares {declared!r}")
    return manifest, font, entry, result


def load_font_metadata(manifest_path, font_id, registry):
    """Parse one font fixture with the full metadata parser; return a ``metadata.Result``."""
    return _fixture(manifest_path, font_id, registry)[3]


# --------------------------------------------------------------------------- IR (task 02.03)

def load_catalog(manifest_path=SPEC_MANIFEST) -> ir.CatalogIR:
    """Catalog IR of the pinned registry; raise :class:`DataError` on any error."""
    registry, diags, manifest = load_registry(manifest_path)
    if diags.errors:
        raise DataError(diags.sorted())
    return ir.make_catalog(registry, diags, manifest)


def font_ir(manifest_path, font_id, catalog: ir.CatalogIR) -> ir.FontIR:
    """Font IR of a versioned fixture, with origin and licence from the manifest."""
    manifest, font, entry, result = _fixture(manifest_path, font_id, catalog.registry)
    lic = next(e for e in font.files if e.path == font.license_file)   # guaranteed by manifest.load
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
    return font_ir_from_bytes(safejson.read_bounded(path, safejson.DEFAULT_LIMITS.max_bytes), path.name, catalog)


def font_ir_from_bytes(data: bytes, name: str, catalog: ir.CatalogIR) -> ir.FontIR:
    """Font IR of the bytes of a metadata file called ``name``."""
    result = md.parse(data, name, catalog.registry)
    source = ir.Source("metadata", name, hashlib.sha256(data).hexdigest(), len(data))
    return ir.make_font(result, catalog, source)


def write_atomic(output, data: bytes, protected=(DATA,)):
    """Write ``output`` all at once or not at all; raise :class:`DataError` on failure.

    The temporary file is created exclusively (``mkstemp``) next to the output,
    so an existing file or symbolic link with a predictable name is never
    followed, and it is removed if anything fails. Outputs inside ``protected``
    directories (the pinned data) are refused.
    """
    output = Path(output)
    target = output.resolve()
    for root in protected:
        root = Path(root).resolve()
        if target == root or root in target.parents:
            raise DataError(_diag("unsafe-output", output.name, "",
                                  f"refusing to write inside the pinned data directory {root.name}/"))
    try:
        fd, tmp = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=target.parent)
    except OSError as exc:
        raise DataError(_diag("unwritable-output", output.name, "", exc.strerror or str(exc))) from None
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp, target)
    except OSError as exc:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise DataError(_diag("unwritable-output", output.name, "", exc.strerror or str(exc))) from None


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
    write_atomic(output, ir.serialize_checked(catalog))
    return catalog.diagnostics
