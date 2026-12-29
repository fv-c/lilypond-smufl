"""Cache of font files, their metadata and their scaled glyphs, for one document (task 04.03).

One :class:`FontCache` belongs to one document, or one compilation: there is no cache at module
level, so documents never see each other's fonts, budgets or failures, and dropping the object
frees everything. Nothing is written to disk and no file handle stays open.

Four layers, each with its own key:

``path``      the file (device and inode, or real path) -> what it was when it was last read:
              device, inode, size, modification and change times from ``stat`` (the
              *fingerprint*), and the SHA-256 of its bytes. The same fingerprint is a hit and the file is not read again; with
              ``revalidate="content"`` it is always read and hashed again.
``face``      SHA-256 -> the parsed font (:class:`.fontmetrics.Metrics`): identity, ``cmap``,
              advances, outlines, and the glyphs already measured. The same bytes under two
              paths, or a file touched without changing, are parsed once.
``metadata``  (font SHA-256, metadata SHA-256, catalog hashes, version policy) -> the font IR
              and the result of checking that it describes the font. The metadata revision is
              its content hash; another catalog is another key.
``scale``     (font SHA-256, glyph, staff size, font-size) -> the glyph in millimetres.

Any change of input is a change of key, so nothing has to be invalidated by hand: a file
rewritten, renamed over or touched gets a new fingerprint and is read again; other bytes get
another SHA-256. A file that cannot be used is remembered as such, under its fingerprint and
its hash, until it changes.

Limits (:class:`Limits`): faces kept and the bytes they hold, entries of the other layers
(least recently used ones are dropped), and the work spent on the glyphs of one face
(:data:`.fontmetrics.MAX_FONT_WORK`). A file larger than :data:`.otf.MAX_FONT_BYTES` is never
read.

Errors: the readers of this package signal a bad font with :class:`.DataError`. Any other
exception they raise on a font is a defect of the reader, not of the caller: it becomes
``font-reader-error`` for that font, and the cache stays usable. ``MemoryError`` is not caught.

A font without metadata gives its physical metrics only (:meth:`FontCache.load` with no
metadata file): identity, ``cmap``, advances and ink. Anchors, engraving defaults, optional
glyphs and the coverage of :mod:`.fontview` need metadata and refuse such a font.
"""

from __future__ import annotations

import hashlib
import math
import os
import stat
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

from . import build, fontfile, fontmetrics, fontview, otf, safejson, units
from .diagnostics import DataError, Diagnostic, ERROR, WARNING

STAT, CONTENT = "stat", "content"
STAFF_SIZES = (1.0, 1000.0)             # points, as the ``metrics`` command
FONT_SIZES = (-60.0, 60.0)              # relative steps


@dataclass(frozen=True)
class Limits:
    max_faces: int = 16                 # parsed fonts kept, failures included
    max_bytes: int = 128 * 1024 * 1024  # font bytes those fonts hold
    max_paths: int = 1024               # fingerprints kept
    max_metadata: int = 32              # font IRs kept
    max_scaled: int = 65536             # scaled glyphs kept
    max_face_work: int = fontmetrics.MAX_FONT_WORK

    def __post_init__(self):
        for name, value in self.__dict__.items():
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")


@dataclass
class Stats:
    """Counters of one cache; ``hits``/``misses`` are per layer."""
    hits: dict = field(default_factory=lambda: dict.fromkeys(LAYERS, 0))
    misses: dict = field(default_factory=lambda: dict.fromkeys(LAYERS, 0))
    evictions: dict = field(default_factory=lambda: dict.fromkeys(LAYERS, 0))
    failures: int = 0                   # files or metadata found unusable (each time it was found)
    bytes_read: int = 0                 # font and metadata bytes read from disk

    def as_dict(self):
        return {"hits": dict(self.hits), "misses": dict(self.misses), "evictions": dict(self.evictions),
                "failures": self.failures, "bytesRead": self.bytes_read}


LAYERS = ("path", "face", "metadata", "scale")


@dataclass(frozen=True)
class Scale:
    """Staff size in points and relative ``font-size``; checked, so they can be keys."""
    staff_size: float = 20.0
    font_size: float = 0.0

    def __post_init__(self):
        for name, value, (low, high) in (("staff size", self.staff_size, STAFF_SIZES),
                                         ("font-size", self.font_size, FONT_SIZES)):
            if isinstance(value, bool) or not isinstance(value, (int, float)) \
                    or not math.isfinite(value) or not low <= value <= high:
                raise DataError([Diagnostic(ERROR, "invalid-scale", "scale", "",
                                            f"{name} must be a number in {low:g}..{high:g}, not {value!r}")])
        object.__setattr__(self, "staff_size", float(self.staff_size))
        object.__setattr__(self, "font_size", float(self.font_size))

    @property
    def millimetres_per_staff_space(self):
        return units.staff_space_mm(self.staff_size) * units.magstep(self.font_size)


@dataclass(frozen=True)
class Entry:
    """A font file and, when there are any, the metadata that describe it."""
    metrics: fontmetrics.Metrics
    font_ir: object | None              # ir.FontIR, or None for a font without metadata
    versions: str                       # "equal" | "different" (accepted) | "unknown" | "absent"
    diagnostics: tuple = ()

    @property
    def file(self) -> fontfile.FontFile:
        return self.metrics.file

    def view(self, **kw) -> fontview.FontView:
        """What the font can print (:mod:`.fontview`); refused without metadata."""
        if self.font_ir is None:
            raise DataError([Diagnostic(ERROR, "metadata-not-found", self.file.source, "",
                                        "a font without metadata has no SMuFL coverage")])
        kw.setdefault("allow_version_mismatch", self.versions == "different")   # accepted by load()
        return fontview.view(self.font_ir, self.file, **kw)


@dataclass(frozen=True)
class _Seen:
    fingerprint: tuple
    sha256: str | None                  # None: the file could not be used
    error: DataError | None = None


class _Lru:
    """Ordered by use; ``cost`` of each entry counts against ``max_cost``."""

    def __init__(self, max_items, max_cost=None):
        self.items, self.cost = OrderedDict(), 0
        self.max_items, self.max_cost = max_items, max_cost

    def get(self, key):
        if key not in self.items:
            return None
        self.items.move_to_end(key)
        return self.items[key][0]

    def put(self, key, value, cost=0) -> int:
        """Store, then drop the least recently used entries over the limits; return how many."""
        if key in self.items:
            self.cost -= self.items.pop(key)[1]
        self.items[key] = (value, cost)
        self.cost += cost
        dropped = 0
        while len(self.items) > self.max_items or (self.max_cost is not None and self.cost > self.max_cost):
            _, (_, old) = self.items.popitem(last=False)
            self.cost -= old
            dropped += 1
        return dropped

    def __len__(self):
        return len(self.items)


def _fail(code, source, message):
    return DataError([Diagnostic(ERROR, code, str(source), "", message)])


def _reader_error(source, exc):
    return _fail("font-reader-error", source, f"unexpected {type(exc).__name__} in the font reader; "
                 "the font is not usable and this is a defect to report")


def _fingerprint(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _look(path, source):
    """``(key, stat)`` of the file at ``path``, links followed.

    The key is the file, not its name: device and inode, or the real path where the file
    system has no inodes. On Windows a path and a link to it can resolve to two spellings,
    and ``fstat`` reports another inode than ``stat`` (Python 3.12 and later): so only
    ``stat`` results are ever compared with each other.
    """
    try:
        info = os.stat(path)
        key = (info.st_dev, info.st_ino) if info.st_ino else os.path.realpath(path)
    except (OSError, ValueError) as exc:
        raise _fail("unreadable-file", source, getattr(exc, "strerror", None) or type(exc).__name__) from None
    return key, info


def _read(path, info, max_bytes, source):
    """Bytes of the file whose ``stat`` was ``info``; ``file-changed`` if it is not that file any more."""
    data, _ = read_with_fingerprint(path, max_bytes, source)
    try:
        same = _fingerprint(os.stat(path)) == _fingerprint(info)
    except OSError:
        same = False
    if not same:
        raise _fail("file-changed", source, "changed while it was being read")
    return data


def read_with_fingerprint(path, max_bytes, source):
    """Bytes of a regular file and the fingerprint they were read under.

    The file is checked with ``stat`` before it is opened (a FIFO or a device is never opened)
    and with ``fstat`` before and after reading: a file that changes meanwhile is refused.
    """
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            raise _fail("unreadable-file", source, "not a regular file")
        with open(path, "rb") as handle:
            before = os.fstat(handle.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise _fail("unreadable-file", source, "not a regular file")
            if before.st_size > max_bytes:
                raise _fail("file-too-large", source, f"{before.st_size} bytes, more than {max_bytes}")
            data = handle.read(max_bytes + 1)
            after = os.fstat(handle.fileno())
    except OSError as exc:
        raise _fail("unreadable-file", source, exc.strerror or type(exc).__name__) from None
    if len(data) > max_bytes:
        raise _fail("file-too-large", source, f"more than {max_bytes} bytes")
    if _fingerprint(before) != _fingerprint(after) or len(data) != after.st_size:
        raise _fail("file-changed", source, "changed while it was being read")
    return data, _fingerprint(after)


class FontCache:
    """Fonts, metadata and scaled glyphs of one document. Not shared between threads."""

    def __init__(self, catalog=None, limits: Limits | None = None, revalidate: str = STAT):
        if revalidate not in (STAT, CONTENT):
            raise ValueError(f"revalidate must be {STAT!r} or {CONTENT!r}")
        self.limits = limits or Limits()
        self.revalidate = revalidate
        self.stats = Stats()
        self._catalog = catalog
        self._paths = _Lru(self.limits.max_paths)
        self._faces = _Lru(self.limits.max_faces, self.limits.max_bytes)
        self._metadata = _Lru(self.limits.max_metadata)
        self._scaled = _Lru(self.limits.max_scaled)

    # -- bookkeeping --
    def _hit(self, layer):
        self.stats.hits[layer] += 1

    def _miss(self, layer):
        self.stats.misses[layer] += 1

    def _put(self, layer, lru, key, value, cost=0):
        self.stats.evictions[layer] += lru.put(key, value, cost)

    @property
    def held_bytes(self) -> int:
        """Font bytes held by the parsed fonts in the cache."""
        return self._faces.cost

    def sizes(self) -> dict:
        return {"path": len(self._paths), "face": len(self._faces), "metadata": len(self._metadata),
                "scale": len(self._scaled), "heldBytes": self.held_bytes}

    def clear(self):
        """Forget everything; the counters stay."""
        for lru in (self._paths, self._faces, self._metadata, self._scaled):
            lru.items.clear()
            lru.cost = 0

    # -- fonts --
    def metrics(self, path) -> fontmetrics.Metrics:
        """The parsed font at ``path``; :class:`DataError` if it cannot be used."""
        source = str(path)
        real, info = _look(path, source)
        seen = self._paths.get(real)
        if seen is not None and self.revalidate == STAT and seen.fingerprint == _fingerprint(info):
            if seen.error is not None:
                self._hit("path")
                self.stats.failures += 1
                raise seen.error
            face = self._faces.get(seen.sha256)
            if isinstance(face, fontmetrics.Metrics):
                self._hit("path")
                return face
        self._miss("path")
        try:
            data = _read(path, info, otf.MAX_FONT_BYTES, source)
        except DataError as exc:
            self.stats.failures += 1
            if exc.diagnostics[0].code != "file-changed":
                self._put("path", self._paths, real, _Seen(_fingerprint(info), None, exc))
            raise
        self.stats.bytes_read += len(data)
        sha = hashlib.sha256(data).hexdigest()
        try:
            face = self._face(data, sha, source)
        except DataError as exc:
            self._put("path", self._paths, real, _Seen(_fingerprint(info), None, exc))
            raise
        self._put("path", self._paths, real, _Seen(_fingerprint(info), sha))
        return face

    def _face(self, data, sha, source):
        face = self._faces.get(sha)
        if face is not None:
            self._hit("face")
            if isinstance(face, DataError):
                self.stats.failures += 1
                raise face
            return face
        self._miss("face")
        if len(data) > self.limits.max_bytes:
            raise _fail("cache-limit", source, f"{len(data)} bytes, more than the cache holds "
                                               f"({self.limits.max_bytes})")
        try:
            face = fontmetrics.parse(data, source, self.limits.max_face_work)
        except DataError as exc:
            self.stats.failures += 1
            self._put("face", self._faces, sha, exc)
            raise
        except MemoryError:
            raise
        except Exception as exc:                # a defect of the reader, never of the caller
            self.stats.failures += 1
            error = _reader_error(source, exc)
            self._put("face", self._faces, sha, error)
            raise error from None
        self._put("face", self._faces, sha, face, len(data))
        return face

    def glyph(self, metrics: fontmetrics.Metrics, codepoint: int):
        """Glyph of a codepoint in font units, ``None`` if unmapped; errors as :class:`DataError`."""
        try:
            return metrics.codepoint(codepoint)
        except (DataError, MemoryError):
            raise
        except Exception as exc:
            raise _reader_error(f"{metrics.file.source}, U+{codepoint:04X}", exc) from None

    def scaled(self, metrics: fontmetrics.Metrics, codepoint: int, scale: Scale = Scale()):
        """Glyph of a codepoint in millimetres at ``scale``, ``None`` if unmapped."""
        if not isinstance(scale, Scale):
            raise TypeError("scale must be a Scale")
        key = (metrics.file.sha256, codepoint, scale.staff_size, scale.font_size)
        found = self._scaled.get(key)
        if found is not None:
            self._hit("scale")
            return found
        self._miss("scale")
        glyph = self.glyph(metrics, codepoint)
        if glyph is None:
            return None
        found = metrics.staff_spaces(glyph).scaled(scale.millimetres_per_staff_space)
        self._put("scale", self._scaled, key, found)
        return found

    # -- metadata --
    def _metadata_bytes(self, path, name, force=False):
        """``(bytes or None, SHA-256)``: ``None`` when the fingerprint shows the file is unchanged."""
        real, info = _look(path, name)
        key = ("metadata", real)
        seen = self._paths.get(key)
        if not force and seen is not None and self.revalidate == STAT and seen.fingerprint == _fingerprint(info):
            self._hit("path")
            return None, seen.sha256
        self._miss("path")
        data = _read(path, info, safejson.DEFAULT_LIMITS.max_bytes, name)
        self.stats.bytes_read += len(data)
        sha = hashlib.sha256(data).hexdigest()
        self._put("path", self._paths, key, _Seen(_fingerprint(info), sha))
        return data, sha

    def load(self, font_path, metadata_path=None, allow_version_mismatch=False) -> Entry:
        """The font at ``font_path`` with the metadata at ``metadata_path``, if one is given.

        Without metadata the entry has physical metrics only and says so with the warning
        ``metadata-absent``.
        """
        metrics = self.metrics(font_path)
        if metadata_path is None:
            return Entry(metrics, None, "absent", (Diagnostic(
                WARNING, "metadata-absent", str(font_path), "",
                "no metadata: physical metrics only, no anchors, engraving defaults or coverage"),))
        if self._catalog is None:
            self._catalog = build.load_catalog()
        name = Path(metadata_path).name
        data, sha = self._metadata_bytes(metadata_path, name)
        key = (metrics.file.sha256, sha, tuple(sorted(self._catalog.binding().items())),
               bool(allow_version_mismatch))
        found = self._metadata.get(key)
        if found is None and data is None:      # parsed IR dropped, bytes not read: read them now
            data, sha = self._metadata_bytes(metadata_path, name, force=True)
            key = (metrics.file.sha256, sha) + key[2:]
            found = self._metadata.get(key)
        if found is not None:
            self._hit("metadata")
            if isinstance(found, DataError):
                self.stats.failures += 1
                raise found
            font_ir, versions = found
        else:
            self._miss("metadata")
            try:
                font_ir = build.font_ir_from_bytes(data, name, self._catalog)
                m = font_ir.metadata
                versions = fontfile.check_metadata(metrics.file, m.font_name, m.font_version, name,
                                                   allow_version_mismatch)
            except DataError as exc:
                self.stats.failures += 1
                self._put("metadata", self._metadata, key, exc)
                raise
            self._put("metadata", self._metadata, key, (font_ir, versions))
        notes = fontfile.version_warning(metrics.file, font_ir.metadata.font_version, name, versions)
        return Entry(metrics, font_ir, versions, tuple(notes))
