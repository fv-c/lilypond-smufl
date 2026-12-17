"""Identity of one font file, and whether a metadata file describes it (task 04.01).

Reads single-face OpenType fonts with CFF (``.otf``) or TrueType (``.ttf``) outlines:
names and version from the ``name`` table, codepoint -> glyph id from the ``cmap``, size
and SHA-256 of the bytes that were parsed. No glyph name is needed: TrueType fonts may
have none. Metrics are in :mod:`.fontmetrics`.

Refused explicitly, with code ``unsupported-font``: collections, variable fonts (the
metadata describe one set of outlines, not a design space), CFF2, WOFF, Type 1, bitmap
fonts and fonts without a Unicode ``cmap``. Damaged files give ``invalid-font``.

Names are compared as fontconfig, and so LilyPond, compares families: ignoring case and
blanks. A family name identifies a file only if its style is the regular one: the 12-EDO
Ekmelos has family ``Ekmelos`` and style ``12edo``, and is not the font ``Ekmelos``.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
import struct
from dataclasses import dataclass, field
from pathlib import Path

from . import otf, safejson
from .diagnostics import DataError, Diagnostic, ERROR, WARNING

MAX_NAME_TABLE = 1024 * 1024
MAX_NAME_RECORDS = 8192
MAX_FACES = 64                  # fonts of a collection whose names are read by peek()
MAX_TEXT = 256
HEAD_MAGIC = 0x5F0F3CF5
REGULAR = frozenset(("", "regular", "roman", "normal", "book", "plain", "standard"))
VARIABLE = "variable fonts are not supported"

_FAMILY, _STYLE, _FULL, _VERSION, _POSTSCRIPT, _TYPO_FAMILY, _TYPO_STYLE = 1, 2, 4, 5, 6, 16, 17
_WANTED = frozenset((_FAMILY, _STYLE, _FULL, _VERSION, _POSTSCRIPT, _TYPO_FAMILY, _TYPO_STYLE))
_NUMBER = re.compile(r"\s*(?:version|v)?\s*([0-9]+(?:\.[0-9]+)*)(?![0-9A-Za-z.])", re.IGNORECASE)


@dataclass(frozen=True)
class Names:
    family: str | None
    style: str | None
    full_name: str | None
    postscript_name: str | None
    version: str | None                         # as written, e.g. "Version 1.482"
    keys: frozenset = field(compare=False)      # every name that identifies this file

    @property
    def display(self):
        return self.full_name or self.family or self.postscript_name or "?"


@dataclass(frozen=True)
class FontFile:
    source: str
    outlines: str                               # "cff" | "truetype"
    names: Names
    glyph_count: int
    cmap: dict                                  # codepoint -> glyph id
    sha256: str
    size: int

    def identity(self) -> dict:
        """JSON-ready identity."""
        n = self.names
        return {"family": n.family, "style": n.style, "fullName": n.full_name,
                "postScriptName": n.postscript_name, "version": n.version, "outlines": self.outlines,
                "glyphCount": self.glyph_count, "sha256": self.sha256, "size": self.size}


@dataclass(frozen=True)
class Peek:
    """Names of a file read without its outlines; ``refusal`` says why it cannot be used."""
    names: tuple                                # one Names per face
    refusal: str | None


def name_key(text: str) -> str:
    return "".join(text.split()).casefold()


def version_key(text):
    """Comparable form of a version, or ``None``: ``Version 1.300`` and ``1.3`` are equal.

    A version with one dot is a decimal number, as in the ``head`` table and in JSON
    numbers; with more dots (Leipzig 5.2.81) each part is a number.
    """
    found = _NUMBER.match(text) if isinstance(text, str) else None
    if not found:
        return None
    parts = found[1].split(".")
    if len(parts) <= 2:
        return (parts[0].lstrip("0") or "0", (parts + [""])[1].rstrip("0"))
    return tuple(p.lstrip("0") or "0" for p in parts)


def compare_versions(a, b) -> str:
    """``equal``, ``different`` or ``unknown`` (one of them is absent or not a number)."""
    a, b = version_key(a), version_key(b)
    return "unknown" if a is None or b is None else "equal" if a == b else "different"


# --- name table -------------------------------------------------------------

def _text(raw, codec):
    try:
        text = raw.decode(codec).strip().strip("\0")
    except UnicodeDecodeError:
        return None
    if not text or len(text) > MAX_TEXT or any(ord(c) < 0x20 or 0x7F <= ord(c) < 0xA0 for c in text):
        return None
    return text


def _names(r) -> Names:
    count, strings = r.unpack(">HH", 2)
    if count > MAX_NAME_RECORDS:
        raise otf._Bad(f"{count} name records")
    best, all_texts = {}, {}
    for i in range(count):
        platform, encoding, language, name_id, length, offset = r.unpack(">6H", 6 + 12 * i)
        if name_id not in _WANTED:
            continue
        if platform == 3 and encoding in (0, 1, 10):
            rank, codec = (0 if language == 0x409 else 1), "utf-16-be"
        elif platform == 0:
            rank, codec = 2, "utf-16-be"
        elif (platform, encoding) == (1, 0):
            rank, codec = (3 if language == 0 else 4), "mac-roman"
        else:
            continue
        text = _text(r.bytes(strings + offset, length), codec)
        if text is None:
            continue
        all_texts.setdefault(name_id, set()).add(text)
        best.setdefault(name_id, (rank, text))
        if rank < best[name_id][0]:
            best[name_id] = (rank, text)
    get = {k: v[1] for k, v in best.items()}.get
    style = get(_TYPO_STYLE) or get(_STYLE)
    identifying = [_FULL, _POSTSCRIPT]
    if name_key(style or "") in REGULAR:
        identifying += [_FAMILY, _TYPO_FAMILY]
    keys = frozenset(name_key(t) for i in identifying for t in all_texts.get(i, ()))
    if not keys:
        raise otf._Bad("no usable name in the name table")
    return Names(get(_TYPO_FAMILY) or get(_FAMILY), style, get(_FULL), get(_POSTSCRIPT),
                 get(_VERSION), keys)


# --- whole file -------------------------------------------------------------

def _refusal(tags):
    if "fvar" in tags:
        return VARIABLE
    if "CFF2" in tags:
        return "CFF2 outlines are not supported"
    if "CFF " not in tags and not {"glyf", "loca"} <= set(tags):
        return "no CFF or TrueType outlines"
    return None


def _parse(data, source):
    tables = otf._tables(otf._Reader(data))
    why = _refusal(tables)
    if why:
        raise otf._Unsupported(why)
    for tag in ("cmap", "head", "maxp", "name"):
        if tag not in tables:
            raise otf._Bad(f"no {tag!r} table")
    if tables["head"].u32(12) != HEAD_MAGIC:
        raise otf._Bad("wrong magic number in the 'head' table")
    glyph_count = tables["maxp"].u16(4)
    if glyph_count == 0:
        raise otf._Bad("no glyphs")
    names = _names(tables["name"])
    cmap = otf._cmap_gids(tables["cmap"], glyph_count)
    if cmap is None:
        raise otf._Unsupported("no Unicode cmap (format 4 or 12)")
    return FontFile(source, "cff" if "CFF " in tables else "truetype", names, glyph_count, cmap,
                    hashlib.sha256(data).hexdigest(), len(data))


def _guard(source, function, *args):
    try:
        return function(*args)
    except otf._Unsupported as exc:
        raise otf._fail(source, "unsupported-font", str(exc)) from None
    except (otf._Bad, struct.error) as exc:
        raise otf._fail(source, "invalid-font", str(exc) or type(exc).__name__) from None


def parse(data: bytes, source: str) -> FontFile:
    """Identify a font from its bytes; raise :class:`DataError` if it cannot be used."""
    if len(data) > otf.MAX_FONT_BYTES:
        raise otf._fail(source, "file-too-large", f"more than {otf.MAX_FONT_BYTES} bytes")
    return _guard(source, _parse, data, source)


def read(path, source: str | None = None) -> FontFile:
    """Identify a font file; the bytes hashed are the bytes parsed."""
    source = source or Path(path).name
    return parse(safejson.read_bounded(path, otf.MAX_FONT_BYTES, source), source)


# --- names only, for directory scans ----------------------------------------

def _peek(handle, size):
    def at(offset, length):
        if offset + length > size:
            raise otf._Bad("table outside the file")
        handle.seek(offset)
        return otf._Reader(handle.read(length))

    def face(offset):
        count = at(offset, 12).u16(4)
        if count > otf.MAX_TABLES:
            raise otf._Bad(f"{count} tables")
        directory = at(offset + 12, 16 * count)
        tables = {}
        for i in range(count):
            tag, _checksum, start, length = directory.unpack(">4sIII", 16 * i)
            tables[tag.decode("latin-1")] = (start, length)
        if "name" not in tables:
            raise otf._Bad("no 'name' table")
        start, length = tables["name"]
        if length > MAX_NAME_TABLE:
            raise otf._Bad(f"name table of {length} bytes")
        return _names(at(start, length)), _refusal(tables)

    magic = at(0, 4).u32(0)
    if magic == 0x74746366:
        count = at(8, 4).u32(0)
        if not 0 < count <= MAX_FACES:
            raise otf._Bad(f"collection of {count} fonts")
        offsets = at(12, 4 * count)
        return Peek(tuple(face(offsets.u32(4 * i))[0] for i in range(count)), otf.NOT_SINGLE_FONTS[magic])
    if magic in otf.NOT_SINGLE_FONTS:
        raise otf._Unsupported(otf.NOT_SINGLE_FONTS[magic])
    if magic not in (0x4F54544F, 0x00010000, 0x74727565):
        raise otf._Bad("not an OpenType font")
    names, refusal = face(0)
    return Peek((names,), refusal)


def peek(path, source: str | None = None) -> Peek:
    """Read only the table directory and the names, whatever the size of the file."""
    source = source or Path(path).name
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):     # never open a FIFO or a device
            raise otf._fail(source, "unreadable-file", "not a regular file")
        with open(path, "rb") as handle:
            return _guard(source, _peek, handle, os.fstat(handle.fileno()).st_size)
    except OSError as exc:
        raise otf._fail(source, "unreadable-file", exc.strerror or type(exc).__name__) from None


# --- association ------------------------------------------------------------

def check_metadata(font: FontFile, font_name: str, font_version: str, source: str,
                   allow_version_mismatch=False) -> str:
    """Refuse metadata written for another font; return how the versions compare.

    Boxes and anchors of another version can be wrong without any visible sign, so a
    different version is an error unless the caller accepts it.
    """
    if name_key(font_name) not in font.names.keys:
        raise DataError([Diagnostic(ERROR, "font-metadata-mismatch", source, "/fontName",
                                    f"metadata of {font_name!r}, but {font.source} is {font.names.display!r}")])
    versions = compare_versions(font.names.version, font_version)
    if versions == "different" and not allow_version_mismatch:
        raise DataError([Diagnostic(ERROR, "font-version-mismatch", source, "/fontVersion",
                                    f"metadata of version {font_version}, but {font.source} is "
                                    f"{font.names.version!r}")])
    return versions


def version_warning(font: FontFile, font_version: str, source: str, versions: str) -> list:
    """The warning an accepted but unequal version leaves behind."""
    if versions == "equal":
        return []
    code = "font-version-mismatch" if versions == "different" else "font-version-unknown"
    return [Diagnostic(WARNING, code, source, "/fontVersion",
                       f"metadata version {font_version}, font version {font.names.version!r}")]
