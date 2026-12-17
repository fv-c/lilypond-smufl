"""Find a SMuFL font and the metadata written for it (task 04.01, ADR-0007).

Only the places the caller names are searched: directories it configures and, if it asks
for them, the font and SMuFL metadata directories of the platform
(:func:`platform_locations`). Nothing is downloaded, installed, cached or written, and no
external program is run.

Fonts are found by the names inside the files, metadata by their ``fontName``; file names
never matter. Nothing is chosen silently:

* the same bytes in several places are one font;
* two different fonts (or metadata files) with one name in the same tier are an error that
  lists them; a version or a SHA-256 selects one;
* a configured directory has precedence over the user's, and that over the system's, as the
  SMuFL specification asks for metadata; the fonts hidden this way are reported;
* metadata of another font are never used, and those of another version only on request.
"""

from __future__ import annotations

import hashlib
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

from . import build, fontfile as ff, safejson
from .diagnostics import DataError, Diagnostic, ERROR, WARNING

CONFIGURED, USER, SYSTEM = TIERS = ("configured", "user", "system")
FONT_SUFFIXES = (".otf", ".ttf", ".otc", ".ttc")
MAX_DEPTH = 12
MAX_ENTRIES = 50_000            # directory entries per scan
MAX_JSON = 2_000                # JSON files opened per scan
MAX_SAME_NAME = 64              # files with one name that are read in full


@dataclass(frozen=True)
class Location:
    path: Path
    tier: str = CONFIGURED
    fonts: bool = True
    metadata: bool = True


@dataclass(frozen=True)
class FontEntry:
    path: Path
    tier: str
    faces: tuple                # fontfile.Names
    refusal: str | None

    def has(self, key):
        return any(key in face.keys for face in self.faces)


@dataclass(frozen=True)
class MetadataEntry:
    path: Path
    tier: str
    font_name: str
    font_version: str
    sha256: str


@dataclass(frozen=True)
class FoundFont:
    file: ff.FontFile
    path: Path
    tier: str
    copies: tuple               # other paths with the same bytes
    diagnostics: tuple = ()


@dataclass(frozen=True)
class Loaded:
    """A font file and the IR of the metadata that describe it."""
    font: FoundFont
    metadata_path: Path
    metadata: object            # ir.FontIR
    versions: str               # "equal" | "different" (accepted) | "unknown"
    diagnostics: tuple = ()


def _fail(code, source, message):
    return DataError([Diagnostic(ERROR, code, str(source), "", message)])


# --- where to look ----------------------------------------------------------

def platform_locations(platform=None, env=None, home=None) -> tuple:
    """Standard font directories and SMuFL metadata directories; they may not exist.

    Font directories are the defaults of each system; a customised fontconfig is not read.
    Metadata directories are those of the SMuFL 1.4 specification.
    """
    platform = sys.platform if platform is None else platform
    env = os.environ if env is None else env
    home = Path.home() if home is None else Path(home)
    fonts, metadata = [], []

    def directory(name, *parts):
        base = env.get(name)
        return [Path(base, *parts)] if base and os.path.isabs(base) else []

    if platform == "darwin":
        fonts = [(USER, home / "Library/Fonts"), (SYSTEM, Path("/Library/Fonts")),
                 (SYSTEM, Path("/System/Library/Fonts"))]
        support = Path("Library/Application Support/SMuFL/Fonts")
        metadata = [(USER, home / support), (SYSTEM, "/" / support)]
    elif platform == "win32":
        fonts = [(USER, p) for p in directory("LOCALAPPDATA", "Microsoft", "Windows", "Fonts")]
        fonts += [(SYSTEM, p) for p in directory("SYSTEMROOT", "Fonts")]
        metadata = [(USER, p) for p in directory("LOCALAPPDATA", "SMuFL", "Fonts")]
        metadata += [(SYSTEM, p) for p in directory("COMMONPROGRAMFILES", "SMuFL", "Fonts")]
    else:
        data_home = (directory("XDG_DATA_HOME") or [home / ".local/share"])[0]
        shared = env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
        shared = [Path(p) for p in shared.split(":") if p.startswith("/")]
        fonts = [(USER, data_home / "fonts"), (USER, home / ".fonts")]
        fonts += [(SYSTEM, p / "fonts") for p in shared]
        metadata = [(USER, data_home / "SMuFL/Fonts")] + [(SYSTEM, p / "SMuFL/Fonts") for p in shared]
    return tuple([Location(p, t, True, False) for t, p in fonts]
                 + [Location(p, t, False, True) for t, p in metadata])


# --- scanning ---------------------------------------------------------------

class _Scan:
    def __init__(self):
        self.entries = self.json = 0
        self.diagnostics = []

    def warn(self, code, path, message):
        self.diagnostics.append(Diagnostic(WARNING, code, str(path), "", message))

    def relay(self, exc):
        self.diagnostics += [Diagnostic(WARNING, d.code, d.source, d.pointer, d.message)
                             for d in exc.diagnostics]

    def files(self, root):
        """Regular files below ``root``, in a fixed order; a directory is entered once."""
        stack, seen = [(Path(root), 0)], set()
        while stack:
            folder, depth = stack.pop()
            try:
                real = os.path.realpath(folder)
                if real in seen:            # symbolic link loop, or two links to one place
                    continue
                seen.add(real)
                with os.scandir(folder) as listing:
                    found = []
                    for item in listing:
                        self.entries += 1
                        if self.entries > MAX_ENTRIES:
                            raise _fail("scan-limit", root, f"more than {MAX_ENTRIES} entries: "
                                                            "name a smaller directory")
                        found.append(item.name)
            except OSError as exc:
                self.warn("unreadable-directory", folder, exc.strerror or type(exc).__name__)
                continue
            folders = []
            for name in sorted(found):
                if name.startswith("."):    # includes the "._Font.otf" companions of macOS
                    continue
                path = folder / name
                try:
                    mode = os.stat(path).st_mode
                except OSError as exc:
                    if Path(name).suffix.lower() in FONT_SUFFIXES + (".json",):
                        self.warn("unreadable-file", path, exc.strerror or type(exc).__name__)
                    continue
                if stat.S_ISDIR(mode):
                    folders.append((path, depth + 1))
                elif stat.S_ISREG(mode):
                    yield path
            if folders and depth >= MAX_DEPTH:
                raise _fail("scan-limit", folder, f"more than {MAX_DEPTH} levels of directories")
            stack += reversed(folders)

    def metadata(self, path, tier):
        """Entry for a JSON file that names a font; ``None`` for any other JSON file."""
        self.json += 1
        if self.json > MAX_JSON:
            raise _fail("scan-limit", path, f"more than {MAX_JSON} JSON files: name a smaller directory")
        source = str(path)
        try:
            data = safejson.read_bounded(path, safejson.DEFAULT_LIMITS.max_bytes, source)
            if b'"fontName"' not in data:
                return None
            document, found = safejson.loads(data, source)
            if found.errors:
                raise DataError(found.errors)
        except DataError as exc:
            self.relay(exc)
            return None
        name = document.get("fontName") if isinstance(document, dict) else None
        version = document.get("fontVersion") if name is not None else None
        if not isinstance(name, str) or not name.strip() or isinstance(version, bool) \
                or not isinstance(version, (str, int, float)):
            self.warn("invalid-metadata", path, "fontName and fontVersion are missing or of a wrong type")
            return None
        return MetadataEntry(path, tier, name, version if isinstance(version, str) else repr(version),
                             hashlib.sha256(data).hexdigest())


def scan(locations) -> "Index":
    """Read the names of the fonts and metadata in ``locations``.

    A configured directory that does not exist is an error; a platform one is skipped.
    Files that cannot be read are reported in ``Index.diagnostics``, never ignored. A scan
    that would exceed the limits fails: a partial one could hide a homonym.
    """
    work, fonts, metadata, done = _Scan(), [], [], set()
    for location in sorted(locations, key=lambda l: (TIERS.index(l.tier), str(l.path))):
        if not location.path.is_dir():
            if location.tier == CONFIGURED:
                raise _fail("missing-directory", location.path, "not a directory")
            continue
        for path in work.files(location.path):
            suffix = path.suffix.lower()
            is_font = location.fonts and suffix in FONT_SUFFIXES
            if not is_font and not (location.metadata and suffix == ".json"):
                continue
            real = os.path.realpath(path)
            if real in done:                # overlapping locations: the first tier counts
                continue
            done.add(real)
            if is_font:
                try:
                    found = ff.peek(path, str(path))
                    fonts.append(FontEntry(path, location.tier, found.names, found.refusal))
                except DataError as exc:
                    work.relay(exc)
            elif (entry := work.metadata(path, location.tier)) is not None:
                metadata.append(entry)
    return Index(tuple(fonts), tuple(metadata), tuple(work.diagnostics))


# --- choosing ---------------------------------------------------------------

def _rank(tier):
    return TIERS.index(tier)


def _listing(items):
    return "; ".join(items[:8]) + (f"; and {len(items) - 8} more" if len(items) > 8 else "")


@dataclass(frozen=True)
class Index:
    fonts: tuple                # FontEntry
    metadata: tuple             # MetadataEntry
    diagnostics: tuple          # what could not be read, as warnings

    def font(self, name: str, version: str | None = None, sha256: str | None = None) -> FoundFont:
        """The one font called ``name``; raise :class:`DataError` if there is none, or a choice."""
        key = ff.name_key(name)
        named = [e for e in self.fonts if e.has(key)]
        if not named:
            near = sorted({f.display for e in self.fonts for f in e.faces
                           if key and key in ff.name_key(" ".join(filter(None, (f.family, f.full_name))))})
            hint = f"; similar names: {_listing(near)}" if near else ""
            skipped = f"; {len(self.diagnostics)} files or directories could not be read" \
                if self.diagnostics else ""
            raise _fail("font-not-found", name, f"no such font in the directories searched{hint}{skipped}")
        wanted = [e for e in named if version is None or any(
            key in f.keys and ff.compare_versions(f.version, version) == "equal" for f in e.faces)]
        if len(wanted) > MAX_SAME_NAME:
            raise _fail("scan-limit", name, f"{len(wanted)} files have this name")
        good, problems = [], []
        for entry in wanted:
            try:
                if entry.refusal:
                    raise _fail("unsupported-font", entry.path, entry.refusal)
                file = ff.read(entry.path, str(entry.path))
                if key not in file.names.keys:
                    raise _fail("file-changed", entry.path, "changed while it was being read")
                if sha256 is None or file.sha256 == sha256.lower():
                    good.append((entry, file))
            except DataError as exc:
                problems += exc.diagnostics
        if not good:
            if problems:
                raise DataError(problems)
            have = _listing([f"{e.path} ({f.version or 'no version'})"
                             for e in named for f in e.faces if key in f.keys])
            raise _fail("font-not-found", name, f"no font with the version or hash asked for; found {have}")
        top = min(_rank(e.tier) for e, _ in good)
        first = [(e, f) for e, f in good if _rank(e.tier) == top]
        if len({f.sha256 for _, f in first}) > 1:
            raise _fail("ambiguous-font", name, "different fonts have this name, choose one by version or "
                        "SHA-256: " + _listing([f"{e.path} ({f.names.version or 'no version'}, sha256 "
                                                f"{f.sha256})" for e, f in first]))
        entry, file = first[0]
        notes = [Diagnostic(WARNING, d.code, d.source, d.pointer, d.message) for d in problems]
        notes += [Diagnostic(WARNING, "font-shadowed", str(e.path), "",
                             f"another {name!r} ({f.names.version or 'no version'}) is hidden by {entry.path}")
                  for e, f in good if f.sha256 != file.sha256]
        return FoundFont(file, entry.path, entry.tier,
                         tuple(e.path for e, f in good if f.sha256 == file.sha256 and e is not entry),
                         tuple(notes))

    def metadata_for(self, font: ff.FontFile, allow_version_mismatch=False) -> MetadataEntry:
        """The one metadata file written for ``font``."""
        named = [m for m in self.metadata if ff.name_key(m.font_name) in font.names.keys]
        if not named:
            raise _fail("metadata-not-found", font.source,
                        f"no metadata for {font.names.display!r} in the directories searched")
        order = ("equal", "unknown", "different")
        ranked = [((order.index(ff.compare_versions(font.names.version, m.font_version)), _rank(m.tier)), m)
                  for m in named]
        best = min(rank for rank, _ in ranked)
        if order[best[0]] == "different" and not allow_version_mismatch:
            raise _fail("font-version-mismatch", font.source, f"version {font.names.version!r}, but the "
                        "metadata found are for " + _listing([f"{m.font_version} ({m.path})" for m in named]))
        first = [m for rank, m in ranked if rank == best]
        if len({m.sha256 for m in first}) > 1:
            raise _fail("ambiguous-metadata", font.source, "different metadata for this font, name one file: "
                        + _listing([f"{m.path} (sha256 {m.sha256})" for m in first]))
        return first[0]


def open_font(path) -> FoundFont:
    """A font file named by the caller."""
    return FoundFont(ff.read(path, str(path)), Path(path), CONFIGURED, ())


def load(font: FoundFont, catalog, index: Index | None = None, metadata=None,
         allow_version_mismatch=False) -> Loaded:
    """Associate ``font`` with the metadata file ``metadata``, or with the one in ``index``."""
    expected = None
    if metadata is None:
        if index is None:
            raise _fail("metadata-not-found", font.path, "no metadata file and no directory given")
        entry = index.metadata_for(font.file, allow_version_mismatch)
        metadata, expected = entry.path, entry.sha256
    found = build.font_ir_from_file(metadata, catalog)
    if expected is not None and found.sources["metadata"].sha256 != expected:
        raise _fail("file-changed", metadata, "changed while it was being read")
    m = found.metadata
    versions = ff.check_metadata(font.file, m.font_name, m.font_version, str(metadata), allow_version_mismatch)
    return Loaded(font, Path(metadata), found, versions,
                  tuple(ff.version_warning(font.file, m.font_version, str(metadata), versions)))
