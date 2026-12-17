"""Font discovery, identity and association with metadata (task 04.01).

Fonts are built in memory: no font file is in the repository. The pinned real fonts are
used when ``.cache`` has them.
"""

import builtins
import contextlib
import hashlib
import io
import json
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for entry in (ROOT / "src", ROOT / "tests"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

try:
    import socket
except ImportError:     # the Python bundled with LilyPond has no sockets at all
    socket = None
import test_core_otf as build_otf  # noqa: E402  (table builders)
from smufl_core import __main__ as cli, build as b, fontfile as ff, fontfinder as fd, fontview as fv  # noqa: E402
from smufl_core import otf  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

PINNED = ROOT / ".cache" / "fonts" / "otf"
HEAD = struct.pack(">HHIII", 1, 0, 0x00010000, 0, 0x5F0F3CF5) + b"\0" * 38
NOTEHEAD = 0xE0A4


@contextlib.contextmanager
def patched(owner, name, value):
    """``unittest.mock`` needs asyncio, hence sockets, which LilyPond's Python lacks."""
    old = getattr(owner, name)
    setattr(owner, name, value)
    try:
        yield
    finally:
        setattr(owner, name, old)


def refuse(*_args, **_kw):
    raise AssertionError("not allowed")


def name_table(records):
    """``records``: (platform, encoding, language, name id, text or bytes)."""
    strings, rows = b"", b""
    for platform, encoding, language, name_id, text in records:
        raw = text if isinstance(text, bytes) else \
            text.encode("mac-roman" if platform == 1 else "utf-16-be")
        rows += struct.pack(">6H", platform, encoding, language, name_id, len(raw), len(strings))
        strings += raw
    return struct.pack(">3H", 0, len(records), 6 + len(rows)) + rows + strings


def names(family, version="Version 1.0", style="Regular", full=None, postscript=None):
    values = {1: family, 2: style, 4: full or family, 5: version,
              6: postscript or "".join(c for c in family if c.isascii() and c.isalnum()) or "Font"}
    return name_table([(3, 1, 0x409, k, v) for k, v in values.items() if v is not None])


def font(family="Alpha", version="Version 1.0", truetype=False, extra=None, drop=(), cmap=None, **kw):
    tables = {"cmap": build_otf.make_cmap(cmap or {NOTEHEAD: 1}), "head": HEAD,
              "maxp": struct.pack(">IH", 0x00010000, 3), "name": names(family, version, **kw)}
    tables.update({"glyf": b"\0" * 4, "loca": b"\0" * 8} if truetype
                  else {"CFF ": build_otf.make_cff(["a", "b"])})
    tables.update(extra or {})
    data = build_otf.make_font({k: v for k, v in tables.items() if k not in drop})
    return (struct.pack(">I", 0x00010000) + data[4:]) if truetype else data


def collection(*fonts):
    """A ``ttcf`` file: the table offsets of each face are moved to its place."""
    header = 12 + 4 * len(fonts)
    offsets, body = [], b""
    for data in fonts:
        start = header + len(body)
        offsets.append(start)
        moved = bytearray(data)
        for i in range(struct.unpack_from(">H", data, 4)[0]):
            at = 12 + 16 * i + 8
            struct.pack_into(">I", moved, at, struct.unpack_from(">I", data, at)[0] + start)
        body += bytes(moved)
    return b"ttcf" + struct.pack(">II", 0x00010000, len(fonts)) \
        + b"".join(struct.pack(">I", o) for o in offsets) + body


def metadata(name="Alpha", version=1.0, **more):
    return json.dumps({"fontName": name, "fontVersion": version, "glyphBBoxes": {
        "noteheadBlack": {"bBoxSW": [0, -0.5], "bBoxNE": [1.18, 0.5]}}, **more}).encode()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def put(self, path, data):
        path = self.tmp / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def fails(self, code, function, *args, **kw):
        with self.assertRaises(DataError) as caught:
            function(*args, **kw)
        self.assertEqual(caught.exception.diagnostics[0].code, code, str(caught.exception))
        return str(caught.exception)

    def scan(self, *folders):
        return fd.scan([fd.Location(self.tmp / f) for f in folders or (".",)])

    @staticmethod
    def catalog():
        if not hasattr(Base, "_catalog"):
            Base._catalog = b.load_catalog()
        return Base._catalog


class IdentityTest(Base):
    def test_cff_and_truetype(self):
        for truetype, outlines in ((False, "cff"), (True, "truetype")):
            data = font("Alpha", "Version 1.482", truetype)
            got = ff.parse(data, "a")
            self.assertEqual(got.identity(), {
                "family": "Alpha", "style": "Regular", "fullName": "Alpha", "postScriptName": "Alpha",
                "version": "Version 1.482", "outlines": outlines, "glyphCount": 3,
                "sha256": hashlib.sha256(data).hexdigest(), "size": len(data)})
            self.assertEqual(got.cmap, {NOTEHEAD: 1})

    def test_unsupported_files_are_refused_with_the_reason(self):
        cases = {"collection": collection(font(), font("Beta")), "variable": font(extra={"fvar": b"\0" * 16}),
                 "CFF2": font(extra={"CFF2": b"\0"}, drop=("CFF ",)), "WOFF web": b"wOFF" + font()[4:],
                 "WOFF2": b"wOF2" + font()[4:], "Type 1": b"%!PS-AdobeFont-1.0: Alpha",
                 "outlines": font(drop=("CFF ",)),
                 "Unicode cmap": font(extra={"cmap": struct.pack(">HHHHI", 0, 1, 3, 0, 12) + b"\0\4" + b"\0" * 12})}
        for word, data in cases.items():
            with self.subTest(word):
                self.assertIn(word, self.fails("unsupported-font", ff.parse, data, "x"))

    def test_variable_truetype(self):
        data = font(truetype=True, extra={"fvar": b"\0" * 16})
        self.assertIn("variable", self.fails("unsupported-font", ff.parse, data, "x"))
        self.assertEqual(ff.peek(self.put("v.ttf", data)).refusal, ff.VARIABLE)

    def test_damaged_files(self):
        good = font()
        cases = [b"", b"OTTO", b"not a font at all", good[:60], good[:-200], font(extra={"head": b"\0" * 54}),
                 font(extra={"maxp": struct.pack(">IH", 0x00010000, 0)}), font(cmap={NOTEHEAD: 9}),
                 font(extra={"name": name_table([])})]
        cases += [font(drop=(tag,)) for tag in ("cmap", "head", "maxp", "name")]
        for i, data in enumerate(cases):
            with self.subTest(case=i):
                self.fails("invalid-font", ff.parse, data, "x")

    def test_names_in_order_of_preference(self):
        table = name_table([(1, 0, 0, 1, "Mac"), (3, 1, 0x407, 1, "Schrift"), (3, 1, 0x409, 1, "Ünï 楽"),
                            (3, 1, 0x409, 4, b"\xd8\x00"), (3, 1, 0x409, 6, "bad\nname"), (0, 3, 0, 4, "Full")])
        got = ff.parse(font(extra={"name": table}), "x").names
        self.assertEqual((got.family, got.full_name, got.postscript_name), ("Ünï 楽", "Full", None))
        self.assertEqual(got.keys, {"mac", "schrift", "ünï楽", "full"})

    def test_a_family_identifies_only_its_regular_style(self):
        got = ff.parse(font("Ekmelos", style="12edo", full="Ekmelos 12-EDO", postscript="Ekmelos12edo"), "x")
        self.assertEqual(got.names.keys, {"ekmelos12-edo", "ekmelos12edo"})
        table = name_table([(3, 1, 0x409, i, t) for i, t in (
            (1, "Alpha Light"), (2, "Regular"), (16, "Alpha"), (17, "Light"), (4, "Alpha Light"))])
        self.assertEqual(ff.parse(font(extra={"name": table}), "x").names.keys, {"alphalight"})

    def test_versions(self):
        for a, c, result in (("Version 1.482", "1.482", "equal"), ("Version 1.300", "1.3", "equal"),
                             ("Version 1.065;hotconv 1.0.109;makeotfexe 2.5.65596", "1.065", "equal"),
                             ("Version 2.48 ", "2.48", "equal"), ("v1.0", "1", "equal"), ("1.10", "1.1", "equal"),
                             ("Version 0.80", "0.8", "equal"), ("Version 0.80", "0.08", "different"),
                             ("Version 5.2.81", "5.2.81", "equal"), ("Version 5.2.81", "5.2", "different"),
                             ("Version 1.005", "1.4", "different"), ("13.0d2e1", "13.0", "unknown"),
                             (None, "1.0", "unknown"), ("Version ١.٢", "1.2", "unknown"),
                             ("Version " + "9" * 200, "9" * 200, "equal")):
            with self.subTest(a=a, c=c):
                self.assertEqual(ff.compare_versions(a, c), result)

    def test_peek_agrees_with_the_whole_file(self):
        for truetype in (False, True):
            path = self.put("f.otf", font("Αλφα", truetype=truetype))
            peeked, full = ff.peek(path), ff.read(path)
            self.assertEqual((peeked.names, peeked.refusal), ((full.names,), None))
            self.assertEqual(peeked.names[0].keys, full.names.keys)

    def test_mutations_never_crash(self):
        rng = random.Random(401)
        for good in (font(), font(truetype=True), collection(font(), font("Beta"))):
            for _ in range(400):
                data = bytearray(good)
                for _ in range(rng.randint(1, 6)):
                    data[rng.randrange(len(data))] = rng.randrange(256)
                data = bytes(data[:rng.randrange(len(data))] if rng.random() < 0.2 else data)
                path = self.put("m.otf", data)
                for function, value in ((lambda d: ff.parse(d, "m"), data), (ff.peek, path)):
                    with contextlib.suppress(DataError):
                        function(value)

    def test_overlapping_cmap_segments_are_bounded(self):
        n = 32000
        body = struct.pack(">HHHH", 2 * n, 0, 0, 0) + b"\xff\xfe" * n + b"\0\0" + b"\0\0" * n \
            + b"\0\0" * n + b"\0\0" * n
        sub = struct.pack(">HHH", 4, 0, 0) + body
        table = struct.pack(">HHHHI", 0, 1, 3, 1, 12) + sub
        start = time.monotonic()
        self.fails("invalid-font", ff.parse, font(extra={"cmap": table}), "x")
        groups = b"".join(struct.pack(">III", 0, 65535, 0) for _ in range(5000))
        table = struct.pack(">HHHHI", 0, 1, 3, 10, 12) + struct.pack(">HHIII", 12, 0, 0, 0, 5000) + groups
        self.fails("invalid-font", ff.parse, font(extra={"cmap": table}), "x")
        self.assertLess(time.monotonic() - start, 10)

    def test_preferred_cmap_subtable(self):
        one, two = (build_otf.make_cmap({NOTEHEAD: g})[12:] for g in (1, 2))
        table = struct.pack(">HHHHIHHI", 0, 2, 0, 3, 20, 3, 1, 20 + len(one)) + one + two
        self.assertEqual(ff.parse(font(extra={"cmap": table}), "x").cmap, {NOTEHEAD: 2})


class ScanTest(Base):
    def test_spaces_and_unicode_in_paths(self):
        folder = "font di prova/Ünïcödé 楽譜 ♪"
        path = self.put(f"{folder}/Il mio fönt.otf", font("Alpha"))
        meta = self.put(f"{folder}/méta dati.json", metadata())
        index = self.scan("font di prova")
        found = index.font("Alpha")
        loaded = fd.load(found, self.catalog(), index)
        self.assertEqual((found.path, loaded.metadata_path, loaded.versions), (path, meta, "equal"))
        self.assertEqual(index.diagnostics, ())
        self.assertEqual(fd.open_font(path).file, ff.read(path, str(path)))

    def test_names_come_from_the_files_not_from_the_file_names(self):
        self.put("Bravura.otf", font("Alpha"))
        self.put("Bravura.json", metadata("Alpha"))
        index = self.scan()
        self.fails("font-not-found", index.font, "Bravura")
        self.assertEqual(fd.load(index.font("ALPHA"), self.catalog(), index).metadata.metadata.font_name, "Alpha")

    def test_missing_font(self):
        self.put("a.otf", font("Alpha", style="12edo", full="Alpha 12", postscript="Alpha-12"))
        self.put("bad.otf", b"garbage")
        message = self.fails("font-not-found", self.scan().font, "Alpha")
        self.assertIn("similar names: Alpha 12", message)
        self.assertIn("1 files or directories could not be read", message)

    def test_same_bytes_twice_are_one_font(self):
        first, second = (self.put(f"{d}/a.otf", font()) for d in "xy")
        found = self.scan().font("Alpha")
        self.assertEqual((found.path, found.copies, found.diagnostics), (first, (second,), ()))

    def test_homonyms_must_be_chosen(self):
        old, new = (self.put(f"{v}.otf", font(version=f"Version {v}")) for v in ("1.0", "1.1"))
        other = self.put("other.otf", font(version="Version 1.1", cmap={0x41: 1}))
        index = self.scan()
        message = self.fails("ambiguous-font", index.font, "Alpha")
        for path in (old, new, other):
            self.assertIn(str(path), message)
        self.assertEqual(index.font("Alpha", version="1.00").path, old)
        self.fails("ambiguous-font", index.font, "Alpha", version="1.1")
        digest = hashlib.sha256(new.read_bytes()).hexdigest()
        self.assertEqual(index.font("Alpha", sha256=digest.upper()).path, new)
        self.assertIn("Version 1.1", self.fails("font-not-found", index.font, "Alpha", version="3"))
        self.fails("font-not-found", index.font, "Alpha", sha256="0" * 64)

    def test_the_order_of_the_directories_does_not_matter(self):
        self.put("x/a.otf", font(version="Version 1.0"))
        self.put("y/a.otf", font(version="Version 2.0"))
        for order in (("x", "y"), ("y", "x")):
            index = self.scan(*order)
            self.fails("ambiguous-font", index.font, "Alpha")
            self.assertEqual(index.fonts, self.scan("x", "y").fonts)

    def test_tiers(self):
        for tier, version in (("configured", "3"), ("user", "2"), ("system", "1")):
            self.put(f"{tier}/a.otf", font(version=f"Version {version}"))
            self.put(f"{tier}/a.json", metadata(version=version))
        locations = [fd.Location(self.tmp / t, t) for t in reversed(fd.TIERS)]
        index = fd.scan(locations)
        found = index.font("Alpha")
        self.assertEqual((found.tier, found.file.names.version), ("configured", "Version 3"))
        self.assertEqual([d.code for d in found.diagnostics], ["font-shadowed"] * 2)
        index = fd.scan(locations[:2])
        self.assertEqual(index.font("Alpha").tier, "user")
        old = index.font("Alpha", version="1")
        self.assertEqual((old.tier, index.metadata_for(old.file).tier), ("system", "system"))

    def test_unsupported_homonym(self):
        self.put("c.ttc", collection(font("Beta"), font("Alpha")))
        self.assertIn("collections", self.fails("unsupported-font", self.scan().font, "Alpha"))
        good = self.put("a.otf", font("Alpha"))
        found = self.scan().font("Alpha")
        self.assertEqual((found.path, [d.code for d in found.diagnostics]), (good, ["unsupported-font"]))

    def test_invalid_files_are_reported_not_fatal(self):
        self.put("a.otf", font())
        self.put("zero.ttf", b"")
        self.put("text.otf", b"hello")
        self.put("broken.json", b'{"fontName": "Alpha", ')
        self.put("typed.json", b'{"fontName": ["Alpha"], "fontVersion": 1}')
        self.put("twice.json", b'{"fontName": "Alpha", "fontName": "Beta", "fontVersion": 1}')
        self.put("other.json", b'{"anything": 1}')
        self.put("._a.otf", b"macOS companion")
        index = self.scan()
        self.assertEqual(index.font("Alpha").path, self.tmp / "a.otf")
        self.assertEqual(index.metadata, ())
        self.assertEqual(sorted((Path(d.source).name, d.code) for d in index.diagnostics), [
            ("broken.json", "invalid-json"), ("text.otf", "invalid-font"), ("twice.json", "duplicate-key"),
            ("typed.json", "invalid-metadata"), ("zero.ttf", "invalid-font")])

    def test_damage_that_only_the_whole_file_shows(self):
        data = font(cmap={NOTEHEAD: 9})
        self.put("a.otf", data)
        self.fails("invalid-font", self.scan().font, "Alpha")

    def test_limits_fail_instead_of_hiding_files(self):
        for i in range(4):
            self.put(f"{i}.otf", font(f"Font {i}"))
        self.put("j1.json", b"{}")
        self.put("j2.json", b"{}")
        with patched(fd, "MAX_ENTRIES", 5):
            self.fails("scan-limit", self.scan)
        with patched(fd, "MAX_JSON", 1):
            self.fails("scan-limit", self.scan)
        self.put("/".join(["d"] * 4) + "/x.otf", font())
        with patched(fd, "MAX_DEPTH", 3):
            self.fails("scan-limit", self.scan)

    def test_missing_directories(self):
        self.fails("missing-directory", self.scan, "nowhere")
        self.assertEqual(fd.scan([fd.Location(self.tmp / "nowhere", fd.USER)]), fd.Index((), (), ()))

    @unittest.skipIf(os.name == "nt", "symbolic links need a privilege on Windows")
    def test_symbolic_links(self):
        real = self.put("real/a.otf", font())
        (self.tmp / "real/loop").symlink_to(self.tmp, target_is_directory=True)
        (self.tmp / "link.otf").symlink_to(real)
        (self.tmp / "dangling.otf").symlink_to(self.tmp / "gone.otf")
        index = self.scan()
        self.assertEqual(len(index.fonts), 1)
        self.assertEqual([d.code for d in index.diagnostics], ["unreadable-file"])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no FIFOs here")
    def test_special_files_are_never_opened(self):
        os.mkfifo(self.tmp / "pipe.otf")
        self.assertEqual(self.scan().fonts, ())
        self.fails("unreadable-file", ff.peek, self.tmp / "pipe.otf")
        self.fails("unreadable-file", fd.open_font, self.tmp / "pipe.otf")


class AssociationTest(Base):
    def load(self, font_data, meta, **kw):
        found = fd.open_font(self.put("f.otf", font_data))
        return fd.load(found, self.catalog(), metadata=self.put("m.json", meta), **kw)

    def test_identity_version_and_hash(self):
        meta = metadata(version="1.00")
        loaded = self.load(font(), meta)
        self.assertEqual((loaded.versions, loaded.diagnostics), ("equal", ()))
        self.assertEqual(loaded.metadata.sources["metadata"].sha256, hashlib.sha256(meta).hexdigest())

    def test_metadata_of_another_font(self):
        self.fails("font-metadata-mismatch", self.load, font("Alpha"), metadata("Beta"))
        self.fails("font-metadata-mismatch", self.load, font("Alpha"), metadata("Beta"),
                   allow_version_mismatch=True)
        self.fails("font-metadata-mismatch", self.load, font("Alpha", style="Bold", full="Alpha Bold",
                                                              postscript="Alpha-Bold"), metadata("Alpha"))

    def test_metadata_of_another_version(self):
        self.fails("font-version-mismatch", self.load, font(), metadata(version=1.1))
        loaded = self.load(font(), metadata(version=1.1), allow_version_mismatch=True)
        self.assertEqual((loaded.versions, [d.code for d in loaded.diagnostics]),
                         ("different", ["font-version-mismatch"]))

    def test_unknown_version_is_declared(self):
        loaded = self.load(font(version="beta"), metadata())
        self.assertEqual((loaded.versions, [d.code for d in loaded.diagnostics]),
                         ("unknown", ["font-version-unknown"]))

    def test_invalid_metadata_are_not_used(self):
        self.fails("invalid-json", self.load, font(), b"{")
        self.fails("wrong-type", self.load, font(), metadata(glyphBBoxes=[]))

    def test_version_chooses_among_metadata(self):
        self.put("a.otf", font(version="Version 1.1"))
        right = self.put("1.1.json", metadata(version=1.1))
        self.put("1.2.json", metadata(version=1.2))
        index = self.scan()
        file = index.font("Alpha").file
        self.assertEqual(index.metadata_for(file).path, right)
        self.assertEqual(index.metadata_for(file, True).path, right)
        self.put("1.1-copy.json", right.read_bytes())
        self.assertEqual(self.scan().metadata_for(file).sha256, hashlib.sha256(right.read_bytes()).hexdigest())
        self.put("1.1-edited.json", metadata(version=1.1, engravingDefaults={"stemThickness": 1}))
        self.assertIn("1.1-edited.json", self.fails("ambiguous-metadata", self.scan().metadata_for, file))

    def test_no_usable_metadata(self):
        self.put("a.otf", font())
        found = self.scan().font("Alpha")
        self.fails("metadata-not-found", fd.load, found, self.catalog(), self.scan())
        self.fails("metadata-not-found", fd.load, found, self.catalog())
        self.put("a.json", metadata(version=2))
        self.assertIn("2 (", self.fails("font-version-mismatch", fd.load, found, self.catalog(), self.scan()))

    def test_file_changed_after_the_scan(self):
        path, meta = self.put("a.otf", font()), self.put("a.json", metadata())
        index = self.scan()
        found = index.font("Alpha")
        meta.write_bytes(metadata(designSize=20))
        self.fails("file-changed", fd.load, found, self.catalog(), index)
        path.write_bytes(font("Beta"))
        self.fails("file-changed", index.font, "Alpha")

    def test_view_refuses_a_font_the_metadata_do_not_describe(self):
        ir = b.font_ir_from_file(self.put("m.json", metadata(version=2)), self.catalog())
        other, old = self.put("b.otf", font("Beta")), self.put("a.otf", font())
        self.fails("font-metadata-mismatch", fv.view, ir, other)
        self.fails("font-version-mismatch", fv.view, ir, old)
        view = fv.view(ir, old, allow_version_mismatch=True)
        self.assertEqual((view.cmap, view.evidence), ({NOTEHEAD}, "metadata+cmap"))
        self.assertEqual(fv.view(ir, ff.read(old), allow_version_mismatch=True), view)


class PlatformTest(Base):
    def paths(self, *args, **kw):
        return [(x.tier, x.path.as_posix(), x.fonts, x.metadata) for x in fd.platform_locations(*args, **kw)]

    def test_macos(self):
        self.assertEqual(self.paths("darwin", {}, "/Users/x"), [
            ("user", "/Users/x/Library/Fonts", True, False), ("system", "/Library/Fonts", True, False),
            ("system", "/System/Library/Fonts", True, False),
            ("user", "/Users/x/Library/Application Support/SMuFL/Fonts", False, True),
            ("system", "/Library/Application Support/SMuFL/Fonts", False, True)])

    @unittest.skipIf(os.name == "nt", "POSIX paths")
    def test_linux(self):
        self.assertEqual(self.paths("linux", {"XDG_DATA_HOME": "relative", "XDG_DATA_DIRS": "/a:b::/c"}, "/h"), [
            ("user", "/h/.local/share/fonts", True, False), ("user", "/h/.fonts", True, False),
            ("system", "/a/fonts", True, False), ("system", "/c/fonts", True, False),
            ("user", "/h/.local/share/SMuFL/Fonts", False, True), ("system", "/a/SMuFL/Fonts", False, True),
            ("system", "/c/SMuFL/Fonts", False, True)])
        self.assertIn(("system", "/usr/share/fonts", True, False), self.paths("linux", {}, "/h"))

    def test_windows(self):
        root = self.tmp.resolve()               # absolute on the platform running the test
        env = {"LOCALAPPDATA": str(root / "l"), "SYSTEMROOT": str(root / "w"), "COMMONPROGRAMFILES": "relative"}
        self.assertEqual([(t, Path(p)) for t, p, _, _ in self.paths("win32", env, "/h")], [
            ("user", root / "l/Microsoft/Windows/Fonts"), ("system", root / "w/Fonts"),
            ("user", root / "l/SMuFL/Fonts")])


class IsolationTest(Base):
    def test_no_network_no_process_no_writes(self):
        self.put("a.otf", font())
        self.put("a.json", metadata())
        catalog, before = self.catalog(), sorted((p, p.stat().st_mtime_ns) for p in self.tmp.rglob("*"))
        real_open = io.open

        def read_only(file, mode="r", *args, **kw):
            self.assertFalse(set(mode) & set("wax+"), f"{file} opened with {mode}")
            return real_open(file, mode, *args, **kw)

        network = patched(socket, "socket", refuse) if socket else contextlib.nullcontext()
        with network, patched(subprocess, "Popen", refuse), patched(os, "system", refuse), \
                patched(builtins, "open", read_only), patched(io, "open", read_only):
            index = self.scan()
            fd.load(index.font("Alpha"), catalog, index)
        self.assertEqual(sorted((p, p.stat().st_mtime_ns) for p in self.tmp.rglob("*")), before)

    def test_platform_directories_only_on_request(self):
        self.put("a.otf", font())
        with patched(fd, "platform_locations", refuse):
            self.assertEqual(self.cli("fonts", "--font-dir", str(self.tmp))[0], 0)
            with self.assertRaises(AssertionError):
                self.cli("fonts", "--system")

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = cli.main(list(args))
        return status, out.getvalue(), err.getvalue()

    def test_command_line(self):
        folder = str(self.put("di prova é/a.otf", font()).parent)
        status, out, err = self.cli("locate", "Alpha", "--font-dir", folder)
        self.assertEqual((status, json.loads(out)["metadata"]), (1, None))
        self.assertIn("[metadata-not-found]", err)
        meta = self.put("di prova é/a.json", metadata(version=2))
        self.assertIn("[font-version-mismatch]", self.cli("locate", "Alpha", "--font-dir", folder)[2])
        status, out, err = self.cli("locate", "Alpha", "--font-dir", folder, "--allow-version-mismatch")
        self.assertEqual((status, json.loads(out)["metadata"]["versions"]), (0, "different"))
        self.assertIn("warning", err)
        meta.write_bytes(metadata())
        status, out, _ = self.cli("locate", "--file", f"{folder}/a.otf", "--metadata", str(meta))
        self.assertEqual((status, json.loads(out)["font"]["sha256"]), (0, hashlib.sha256(font()).hexdigest()))
        status, out, _ = self.cli("fonts", "--font-dir", folder)
        listing = json.loads(out)
        self.assertEqual((status, len(listing["fonts"]), len(listing["metadata"])), (0, 1, 1))
        for wrong in (("fonts",), ("locate", "Alpha"), ("locate",), ("locate", "A", "--file", "b"),
                      ("locate", "--file", "b", "--version", "1")):
            self.assertEqual(self.cli(*wrong)[0], 2, wrong)
        self.assertEqual(self.cli("locate", "Nope", "--font-dir", folder)[0], 1)

    def test_resolve_refuses_the_font_of_other_metadata(self):
        path = str(self.put("a.otf", font()))
        status, _, err = self.cli("resolve", "--font", "bravura", "--otf", path, "noteheads.s2")
        self.assertEqual(status, 1)
        self.assertIn("[font-metadata-mismatch]", err)


@unittest.skipUnless(PINNED.is_dir(), "pinned fonts not in .cache")
class PinnedFontTest(Base):
    def test_real_fonts_with_their_metadata(self):
        index = fd.scan([fd.Location(PINNED), fd.Location(b.DATA / "fonts")])
        for name, version in (("Bravura", "1.482"), ("Leland", "0.80"), ("Petaluma", "1.065")):
            loaded = fd.load(index.font(name), self.catalog(), index)
            self.assertEqual((loaded.metadata.metadata.font_version, loaded.versions), (version, "equal"))
            snapshot = fv.load_cmaps()[name.lower()]
            self.assertEqual(loaded.font.file.sha256, snapshot[1]["sha256"])
            self.assertEqual(set(loaded.font.file.cmap), snapshot[0])
        self.fails("font-metadata-mismatch", fd.load, index.font("Leland"), self.catalog(),
                   metadata=index.metadata_for(index.font("Bravura").file).path)

    def test_the_family_ekmelos_has_four_files_and_one_font(self):
        index = fd.scan([fd.Location(PINNED)])
        if sum(f.faces[0].family == "Ekmelos" for f in index.fonts) < 4:
            self.skipTest("the Ekmelos fonts are not in .cache")
        self.assertEqual(index.font("Ekmelos").path.name, "Ekmelos.otf")
        self.assertEqual(index.font("Ekmelos 12-EDO").path.name, "Ekmelos12edo.otf")

    @unittest.skipUnless(build_otf.TTFont, "fontTools not available")
    def test_same_as_fonttools(self):
        for path in sorted(PINNED.glob("*.otf")):
            ours, ref = ff.read(path), build_otf.TTFont(str(path))
            self.assertEqual(ours.cmap, {k: ref.getGlyphID(v) for k, v in ref.getBestCmap().items()})
            self.assertEqual(ours.glyph_count, ref["maxp"].numGlyphs)
            self.assertEqual(ours.names.family, ref["name"].getBestFamilyName())


if __name__ == "__main__":
    unittest.main()
