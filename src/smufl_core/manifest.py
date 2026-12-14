"""Data manifests: where pinned inputs come from and how to verify them offline.

Two kinds, kept apart on purpose (task 02.01):

* ``smufl-spec`` — the standard registry (``data/smufl/manifest.json``);
* ``font-metadata`` — metadata of individual fonts (``data/fonts/manifest.json``).

Verification never touches the network: it only reads the files named by the
manifest, inside the manifest's directory, and compares size and SHA-256.
Downloading is a separate, explicit step (``tools/smufl_fetch.py``).

``load`` validates the whole manifest before anything uses it (GATE-02): the
file ids a kind requires (``glyphnames``, ``classes``, ``ranges`` for
``smufl-spec``), unique ids and paths (also ignoring case, for case-insensitive
file systems), ``references`` (fetched, never read by the build), types, URLs,
sizes and digests. ``verify`` refuses symbolic links anywhere below the
manifest directory.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from . import safejson
from .diagnostics import DataError, Diagnostics, pointer

SCHEMA_VERSION = 1
REQUIRED_FILES = {"smufl-spec": ("glyphnames", "classes", "ranges"), "font-metadata": ()}
_ID = re.compile(r"[a-z][a-z0-9-]{0,63}")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_URL = re.compile(r"https://[A-Za-z0-9.-]+/[A-Za-z0-9._~/%-]+")
_MAX_FILE = 16 * 1024 * 1024


@dataclass(frozen=True)
class FileEntry:
    group: str          # "smufl-spec" or the font id
    id: str
    path: str           # relative to the manifest directory, POSIX
    url: str
    sha256: str
    size: int


@dataclass(frozen=True)
class Reference:
    """A pinned document that is fetched and checked but never read by the build."""
    id: str
    url: str
    sha256: str
    size: int


@dataclass(frozen=True)
class FontEntry:
    id: str
    font_name: str
    font_version: str
    license_id: str
    license_file: str
    files: tuple


@dataclass(frozen=True)
class Manifest:
    kind: str
    path: Path
    data: dict
    files: tuple
    fonts: tuple = ()
    references: tuple = ()

    @property
    def base(self) -> Path:
        return self.path.parent

    def file(self, file_id, group=None) -> FileEntry:
        for entry in self.files:
            if entry.id == file_id and (group is None or entry.group == group):
                return entry
        raise KeyError(file_id)

    def resolve(self, entry: FileEntry) -> Path:
        return self.base.joinpath(*PurePosixPath(entry.path).parts)


def safe_relative_path(text) -> str | None:
    """Return why ``text`` is not a safe relative POSIX path, or None."""
    if not isinstance(text, str) or not text:
        return "path must be a non-empty string"
    if "\\" in text or "\x00" in text or ":" in text:
        return "path must not contain backslash, colon or NUL"
    pure = PurePosixPath(text)
    if pure.is_absolute():
        return "path must be relative"
    if any(part in ("", ".", "..") for part in text.split("/")):
        return "path must not contain empty, '.' or '..' components"
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", text):
        return "path contains characters outside [A-Za-z0-9._/-]"
    return None


def _string(obj, key, where, source, diags, pattern=None):
    value = obj.get(key) if isinstance(obj, dict) else None
    if not isinstance(value, str) or not value:
        diags.error("manifest-field", source, pointer(*where, key), "missing or not a string")
        return None
    if pattern is not None and not pattern.fullmatch(value):
        diags.error("manifest-field", source, pointer(*where, key), f"invalid value {value[:80]!r}")
        return None
    return value


def _size(item, at, source, diags):
    size = item.get("size") if isinstance(item, dict) else None
    if not isinstance(size, int) or isinstance(size, bool) or not 0 < size <= _MAX_FILE:
        diags.error("manifest-field", source, pointer(*at, "size"), f"must be an integer in 1..{_MAX_FILE}")
        return None
    return size


def _files(items, group, where, source, diags, paths):
    out = []
    if not isinstance(items, list) or not items:
        diags.error("manifest-field", source, pointer(*where), "must be a non-empty list")
        return out
    seen = set()
    for index, item in enumerate(items):
        at = where + (index,)
        if not isinstance(item, dict):
            diags.error("manifest-field", source, pointer(*at), "file entry must be an object")
            continue
        file_id = _string(item, "id", at, source, diags, _ID)
        path = _string(item, "path", at, source, diags)
        if path is not None and (why := safe_relative_path(path)):
            diags.error("unsafe-path", source, pointer(*at, "path"), why)
            path = None
        if path is not None:
            if path.casefold() in paths:
                diags.error("duplicate-path", source, pointer(*at, "path"),
                            f"{path} already listed as {paths[path.casefold()]}")
            paths.setdefault(path.casefold(), path)
        url = _string(item, "url", at, source, diags, _URL)
        digest = _string(item, "sha256", at, source, diags, _SHA256)
        size = _size(item, at, source, diags)
        if file_id is not None and file_id in seen:
            diags.error("duplicate-id", source, pointer(*at, "id"), f"file id {file_id!r} repeated")
        seen.add(file_id)
        if None not in (file_id, path, url, digest, size):
            out.append(FileEntry(group, file_id, path, url, digest, size))
    return out


def _references(items, source, diags):
    if items is None:
        return ()
    if not isinstance(items, list):
        diags.error("manifest-field", source, "/references", "must be a list")
        return ()
    out, seen = [], set()
    for index, item in enumerate(items):
        at = ("references", index)
        if not isinstance(item, dict):
            diags.error("manifest-field", source, pointer(*at), "reference must be an object")
            continue
        ref_id = _string(item, "id", at, source, diags, _ID)
        url = _string(item, "url", at, source, diags, _URL)
        digest = _string(item, "sha256", at, source, diags, _SHA256)
        size = _size(item, at, source, diags)
        if ref_id is not None and ref_id in seen:
            diags.error("duplicate-id", source, pointer(*at, "id"), f"reference id {ref_id!r} repeated")
        seen.add(ref_id)
        if None not in (ref_id, url, digest, size):
            out.append(Reference(ref_id, url, digest, size))
    return tuple(out)


def load(path) -> Manifest:
    """Load and validate a manifest; raise :class:`DataError` if it is unusable."""
    path = Path(path)
    source = path.name
    data, diags = safejson.load(path, source, safejson.Limits(max_bytes=1024 * 1024))
    if not isinstance(data, dict):
        raise DataError([*diags, *_one("manifest-field", source, "", "root must be an object")])
    version = data.get("schemaVersion")
    if type(version) is not int or version != SCHEMA_VERSION:   # True == 1 in Python
        diags.error("unsupported-schema", source, "/schemaVersion",
                    f"expected {SCHEMA_VERSION}, got {str(version)[:16]!r}")
    kind = data.get("kind")
    files, fonts, paths = [], [], {}
    if kind == "smufl-spec":
        _string(data, "smuflVersion", (), source, diags, re.compile(r"[0-9]+\.[0-9]+"))
        _string(data.get("source"), "commit", ("source",), source, diags, re.compile(r"[0-9a-f]{40}"))
        _string(data.get("license"), "id", ("license",), source, diags)
        files = _files(data.get("files"), "smufl-spec", ("files",), source, diags, paths)
    elif kind == "font-metadata":
        fonts_data = data.get("fonts")
        if not isinstance(fonts_data, list) or not fonts_data:
            diags.error("manifest-field", source, "/fonts", "must be a non-empty list")
            fonts_data = []
        seen = set()
        for index, font in enumerate(fonts_data):
            at = ("fonts", index)
            font_id = _string(font, "id", at, source, diags, _ID)
            if font_id in seen:
                diags.error("duplicate-id", source, pointer(*at, "id"), f"font id {font_id!r} repeated")
            seen.add(font_id)
            name = _string(font, "fontName", at, source, diags)
            version = _string(font, "fontVersion", at, source, diags)
            lic = font.get("license") if isinstance(font, dict) else None
            lic_id = _string(lic, "id", at + ("license",), source, diags)
            lic_file = _string(lic, "file", at + ("license",), source, diags)
            if lic_file is not None and (why := safe_relative_path(lic_file)):
                diags.error("unsafe-path", source, pointer(*at, "license", "file"), why)
            entries = _files(font.get("files") if isinstance(font, dict) else None,
                             font_id or "?", at + ("files",), source, diags, paths)
            if not any(e.id == "metadata" for e in entries):
                diags.error("manifest-field", source, pointer(*at, "files"), "no 'metadata' file")
            if lic_file is not None and not any(e.path == lic_file for e in entries):
                diags.error("manifest-field", source, pointer(*at, "license", "file"),
                            "license file is not listed (and hashed) in files")
            files.extend(entries)
            if None not in (font_id, name, version, lic_id, lic_file):
                fonts.append(FontEntry(font_id, name, version, lic_id, lic_file, tuple(entries)))
    else:
        diags.error("manifest-field", source, "/kind", f"unknown manifest kind {str(kind)[:32]!r}")
    ids = [e.id for e in files]
    for required in REQUIRED_FILES.get(kind, ()) if isinstance(kind, str) else ():
        if required not in ids:
            diags.error("manifest-field", source, "/files", f"required file id {required!r} missing")
    references = _references(data.get("references"), source, diags)
    if diags.errors:
        raise DataError(diags)
    return Manifest(kind, path, data, tuple(files), tuple(fonts), references)


def _one(code, source, where, message):
    d = Diagnostics()
    d.error(code, source, where, message)
    return list(d)


def sha256_file(path, limit):
    digest = hashlib.sha256()
    size = 0
    with Path(path).open("rb") as handle:
        while chunk := handle.read(65536):
            size += len(chunk)
            if size > limit:
                return None, size
            digest.update(chunk)
    return digest.hexdigest(), size


def verify(manifest: Manifest) -> Diagnostics:
    """Check every listed file offline; return diagnostics (empty means verified)."""
    diags = Diagnostics()
    source = manifest.path.name
    base = manifest.base.resolve()
    for entry in manifest.files:
        target = manifest.resolve(entry)
        where = f"{entry.group}/{entry.id}"
        try:
            real = target.resolve(strict=True)
        except FileNotFoundError:
            diags.error("missing-file", source, where, f"{entry.path} not found")
            continue
        except (OSError, RuntimeError) as exc:   # e.g. a symbolic link loop
            diags.error("unsafe-path", source, where, f"{entry.path}: {type(exc).__name__}")
            continue
        if base not in real.parents or not real.is_file():
            diags.error("unsafe-path", source, where, f"{entry.path} leaves the data directory")
            continue
        if real != base.joinpath(*PurePosixPath(entry.path).parts):
            diags.error("unsafe-path", source, where, f"{entry.path} goes through a symbolic link")
            continue
        digest, size = sha256_file(real, entry.size)
        if digest is None or size != entry.size:
            diags.error("size-mismatch", source, where, f"{entry.path}: {size} bytes, expected {entry.size}")
        elif digest != entry.sha256:
            diags.error("checksum-mismatch", source, where, f"{entry.path}: sha256 {digest}")
    return diags
