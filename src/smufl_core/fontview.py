"""What one SMuFL font can really print (task 03.03).

A glyph counts as available only if every piece of evidence agrees: the metadata give
it a bounding box with an area, and the font's ``cmap`` maps its SMuFL codepoint. The
two can disagree, and a box can be empty (Petaluma 1.065 declares and maps eleven
mensural heads that have no outline; six are targets of the mapping), so each way of
failing has its own reason:

``glyph-not-in-font``      neither the metadata nor the ``cmap`` know it;
``glyph-not-in-cmap``      the metadata describe a glyph that the font does not map;
``glyph-without-metrics``  the font maps a glyph that the metadata do not describe;
``glyph-blank``            described and mapped, but its box has no area.
                           Right for ``noteheadNull`` or a combining control,
                           which are not targets; a target must leave ink.

The ``cmap`` comes from the font file (:mod:`.fontfile`) or, for the versioned fixtures, whose
font files are not in the repository, from the snapshot
``data/mapping/reference-cmaps.json``: the mapped codepoints of the pinned files, bound
to the file and to the metadata by SHA-256. Without either, ``evidence`` is ``metadata``
and nothing can be said about the font file. Only canonical SMuFL names are looked up:
optional glyphs and stylistic sets of a font are never used implicitly (contract, §2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from . import build, fontfile, safejson
from .diagnostics import DataError, Diagnostic, ERROR, pointer

CMAPS = build.DATA / "mapping" / "reference-cmaps.json"
CMAPS_KIND = "reference-cmaps"
CMAPS_VERSION = [1, 0]
MAX_CMAPS_BYTES = 1024 * 1024
REASONS = ("glyph-not-in-font", "glyph-not-in-cmap", "glyph-without-metrics", "glyph-blank")
_RANGE = re.compile(r"([0-9A-F]{4,6})(?:-([0-9A-F]{4,6}))?")


@dataclass(frozen=True)
class FontView:
    name: str
    version: str
    boxes: dict                     # SMuFL name -> metadata.BBox
    cmap: frozenset | None          # mapped codepoints, None if no font file was read
    provenance: dict                # JSON-ready: metadata and cmap sources

    @property
    def evidence(self):
        return "metadata" if self.cmap is None else "metadata+cmap"

    def problem(self, glyph) -> str | None:
        """Why a registry glyph cannot be printed with this font; ``None`` if it can."""
        box = self.boxes.get(glyph.name)
        mapped = self.cmap is None or glyph.codepoint in self.cmap
        if box is None:
            found = self.cmap is not None and mapped
            return "glyph-without-metrics" if found else "glyph-not-in-font"
        if not mapped:
            return "glyph-not-in-cmap"
        if not (box.ne[0] > box.sw[0] and box.ne[1] > box.sw[1]):
            return "glyph-blank"
        return None


def ranges(codepoints) -> list:
    """Sorted ``["E000-E01C", "E050"]`` form of a set of codepoints."""
    out, run = [], []
    for value in sorted(codepoints):
        if run and value == run[1] + 1:
            run[1] = value
        else:
            run = [value, value]
            out.append(run)
    return [f"{a:04X}" if a == b else f"{a:04X}-{b:04X}" for a, b in out]


def _fail(source, code, where, message):
    return DataError([Diagnostic(ERROR, code, source, where, message)])


def _codepoints(value, source, where):
    if not isinstance(value, list) or not value:
        raise _fail(source, "cmaps-field", where, "must be a non-empty list of ranges")
    out, last = set(), -1
    for i, text in enumerate(value):
        found = _RANGE.fullmatch(text) if isinstance(text, str) else None
        start, end = (int(found[1], 16), int(found[2] or found[1], 16)) if found else (0, -1)
        if not last < start <= end <= 0x10FFFF:
            raise _fail(source, "cmaps-field", f"{where}/{i}", "must be an increasing range XXXX-XXXX")
        out.update(range(start, end + 1))
        last = end
    return frozenset(out)


def load_cmaps(path=CMAPS) -> dict:
    """The snapshot, checked: ``font id -> (codepoints, record)``."""
    path = Path(path)
    data = safejson.read_bounded(path, MAX_CMAPS_BYTES)
    value, diags = safejson.loads(data, path.name)
    if diags.errors:
        raise DataError(diags)
    if not isinstance(value, dict) or value.get("kind") != CMAPS_KIND \
            or value.get("formatVersion") != CMAPS_VERSION or not isinstance(value.get("fonts"), dict):
        raise _fail(path.name, "cmaps-kind", "", f"not a {CMAPS_KIND} {CMAPS_VERSION} document")
    out = {}
    for font_id, record in value["fonts"].items():
        where = pointer("fonts", font_id)
        if not isinstance(record, dict) or set(record) != {"file", "sha256", "metadataSha256", "codepoints"} \
                or not all(isinstance(record[k], str) and re.fullmatch(p, record[k]) for k, p in (
                    ("file", r"[A-Za-z0-9._-]{1,128}"), ("sha256", "[0-9a-f]{64}"),
                    ("metadataSha256", "[0-9a-f]{64}"))):
            raise _fail(path.name, "cmaps-field", where, "needs file, sha256, metadataSha256, codepoints")
        out[font_id] = (_codepoints(record["codepoints"], path.name, where + "/codepoints"), record)
    return out


def view(font_ir, font_file=None, snapshot=None, allow_version_mismatch=False) -> FontView:
    """View of a font IR, with the ``cmap`` of ``font_file`` or of a snapshot entry.

    ``font_file`` is a path or an already read :class:`.fontfile.FontFile`. A file that the
    metadata do not describe is refused (task 04.01).
    """
    m, source = font_ir.metadata, font_ir.sources["metadata"]
    provenance = {"metadata": {"path": source.path, "sha256": source.sha256}, "cmap": None}
    cmap = None
    if font_file is not None:
        file = font_file if isinstance(font_file, fontfile.FontFile) else fontfile.read(font_file)
        fontfile.check_metadata(file, m.font_name, m.font_version, source.path, allow_version_mismatch)
        cmap = frozenset(file.cmap)
        provenance["cmap"] = {"from": "font-file", "file": Path(file.source).name, "sha256": file.sha256}
    elif snapshot is not None:
        cmap, record = snapshot
        if record["metadataSha256"] != source.sha256:
            raise _fail(record["file"], "cmaps-mismatch", "", "the snapshot belongs to other metadata")
        provenance["cmap"] = {"from": "snapshot", "file": record["file"], "sha256": record["sha256"]}
    return FontView(m.font_name, m.font_version, m.bboxes, cmap, provenance)
