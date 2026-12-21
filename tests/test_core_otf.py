"""Tests for the bounded OpenType/CFF reader (task 03.01)."""

import random
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import otf  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

CACHE_FONTS = sorted((ROOT / ".cache" / "lilypond").glob(
    "*/darwin-x86_64/*/share/lilypond/*/fonts/otf/emmentaler-*.otf"))
SMUFL_FONTS = sorted((ROOT / ".cache" / "fonts" / "otf").glob("*.otf"))

try:  # optional oracle, never a dependency of the core
    from fontTools.ttLib import TTFont
except ImportError:  # pragma: no cover - depends on the host
    TTFont = None


def index(items):
    if not items:
        return struct.pack(">H", 0)
    offsets, pos = [1], 1
    for item in items:
        pos += len(item)
        offsets.append(pos)
    return (struct.pack(">HB", len(items), 4) + b"".join(struct.pack(">I", o) for o in offsets)
            + b"".join(items))


def dict_int(value, op):
    return b"\x1d" + struct.pack(">i", value) + bytes([op])


def make_cff(names, programs=None, top_extra=b"", subrs=()):
    """CFF with .notdef + ``names`` (custom strings), charset format 0.

    ``programs``: one charstring per glyph, .notdef included; empty glyphs without it.
    ``subrs``: global subroutines."""
    header = bytes([1, 0, 4, 1])
    name_index = index([b"Test"])
    strings = index([n.encode() for n in names])
    gsubrs = index(list(subrs))
    charstrings = index(programs or [b"\x0e"] * (len(names) + 1))
    charset = b"\x00" + b"".join(struct.pack(">H", 391 + k) for k in range(len(names)))
    top_len = len(index([dict_int(0, 15) + dict_int(0, 17) + top_extra]))
    base = len(header) + len(name_index) + top_len + len(strings) + len(gsubrs)
    charset_at, charstrings_at = base, base + len(charset)
    top = index([dict_int(charset_at, 15) + dict_int(charstrings_at, 17) + top_extra])
    assert len(top) == top_len
    return header + name_index + top + strings + gsubrs + charset + charstrings


def make_cmap(mapping):
    """cmap with one (3,1) format 4 subtable, one segment per codepoint."""
    segs = sorted(mapping.items()) + [(0xFFFF, 0)]
    n = len(segs)
    ends = b"".join(struct.pack(">H", cp) for cp, _ in segs)
    starts = b"".join(struct.pack(">H", cp) for cp, _ in segs)
    deltas = b"".join(struct.pack(">H", (gid - cp) & 0xFFFF if gid else 1) for cp, gid in segs)
    ranges = b"\x00\x00" * n
    body = (struct.pack(">HHH", 2 * n, 0, 0) + struct.pack(">H", 0) + ends + b"\x00\x00"
            + starts + deltas + ranges)
    sub = struct.pack(">HHH", 4, 6 + len(body), 0) + body
    return struct.pack(">HHHHI", 0, 1, 3, 1, 12) + sub


def make_gsub(tag, gid_from, gid_to):
    """GSUB with one feature -> one single substitution (format 2)."""
    coverage = struct.pack(">HHH", 1, 1, gid_from)
    single = struct.pack(">HHHH", 2, 8, 1, gid_to) + coverage
    lookup = struct.pack(">HHHH", 1, 0, 1, 8) + single
    lookup_list = struct.pack(">HH", 1, 4) + lookup
    feature = struct.pack(">HHH", 0, 1, 0)
    feature_list = struct.pack(">H4sH", 1, tag, 8) + feature
    script_list = struct.pack(">H", 0)
    header_len = 10
    fl_at = header_len + len(script_list)
    ll_at = fl_at + len(feature_list)
    return struct.pack(">HHHHH", 1, 0, header_len, fl_at, ll_at) + script_list + feature_list \
        + lookup_list


def make_font(tables):
    tags = sorted(tables)
    out = struct.pack(">IHHHH", 0x4F54544F, len(tags), 0, 0, 0)
    offset = 12 + 16 * len(tags)
    directory, data = b"", b""
    for tag in tags:
        body = tables[tag]
        directory += struct.pack(">4sIII", tag.encode(), 0, offset + len(data), len(body))
        data += body + b"\x00" * (-len(body) % 4)
    return out + directory + data


def synthetic(names=("glyph.one", "glyph.two")):
    return make_font({"CFF ": make_cff(list(names)), "cmap": make_cmap({0x41: 1}),
                      "GSUB": make_gsub(b"ss01", 1, 2)})


class SyntheticTest(unittest.TestCase):
    def test_reads_names_cmap_and_gsub(self):
        font = otf.parse(synthetic(), "synthetic.otf")
        self.assertEqual(font.glyph_names, (".notdef", "glyph.one", "glyph.two"))
        self.assertEqual(font.cmap, {0x41: "glyph.one"})
        self.assertEqual(font.features, ("ss01",))
        self.assertEqual(font.substitutions,
                         (otf.Substitution("ss01", 0, "single", ("glyph.one",), "glyph.two"),))
        self.assertEqual(font.tables, ("CFF ", "GSUB", "cmap"))

    def test_standard_strings(self):
        self.assertEqual(len(otf.CFF_STANDARD_STRINGS), 391)
        self.assertEqual(otf.CFF_STANDARD_STRINGS[:3], (".notdef", "space", "exclam"))
        self.assertEqual(otf.CFF_STANDARD_STRINGS[-1], "Semibold")

    def test_read_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "f.otf"
            path.write_bytes(synthetic())
            self.assertEqual(otf.read(path).glyph_names[1], "glyph.one")
            with self.assertRaises(DataError) as ctx:
                otf.read(Path(tmp))
            self.assertEqual(ctx.exception.diagnostics[0].code, "unreadable-file")


class HostileTest(unittest.TestCase):
    def code(self, data):
        with self.assertRaises(DataError) as ctx:
            otf.parse(data, "bad.otf")
        return ctx.exception.diagnostics[0].code

    def test_rejections(self):
        good = synthetic()
        self.assertEqual(self.code(b""), "invalid-font")
        self.assertEqual(self.code(b"\x00" * 64), "invalid-font")
        self.assertEqual(self.code(b"ttcf" + good[4:]), "unsupported-font")
        self.assertEqual(self.code(good[:40]), "invalid-font")
        self.assertEqual(self.code(struct.pack(">IH", 0x4F54544F, 5000) + good[6:]),
                         "invalid-font")
        self.assertEqual(self.code(make_font({"cmap": make_cmap({0x41: 1})})), "unsupported-font")
        self.assertEqual(self.code(synthetic(("same.name", "same.name"))), "invalid-font")
        self.assertEqual(self.code(synthetic(("bad name",))), "invalid-font")
        self.assertEqual(self.code(make_font({"CFF ": make_cff(["a.b"]),
                                              "cmap": make_cmap({0x41: 7})})), "invalid-font")

    def test_size_limit(self):
        self.assertEqual(self.code(b"\x00" * (otf.MAX_FONT_BYTES + 1)), "file-too-large")

    def test_mutations_never_crash(self):
        good = synthetic()
        rng = random.Random(3011)
        for _ in range(600):
            data = bytearray(good)
            for _ in range(rng.randint(1, 8)):
                data[rng.randrange(len(data))] = rng.randrange(256)
            if rng.random() < 0.2:
                data = data[: rng.randrange(len(data))]
            try:
                otf.parse(bytes(data), "mutant.otf")
            except DataError:
                pass


def hostile_gsub(features, references, subtable, kind):
    """``features`` features at one offset, each naming lookup 0 ``references`` times."""
    lookup = struct.pack(">HHHH", kind, 0, 1, 8) + subtable
    lookup_list = struct.pack(">HH", 1, 4) + lookup
    feature = struct.pack(">HH", 0, references) + b"\0\0" * references
    feature_list = struct.pack(">H", features) + struct.pack(">4sH", b"ss01", 2 + 6 * features) * features \
        + feature
    fl_at = 12
    return struct.pack(">HHHHH", 1, 0, 10, fl_at, fl_at + len(feature_list)) + b"\0\0" + feature_list \
        + lookup_list


def gsub_font(gsub):
    return make_font({"CFF ": make_cff(["glyph.one", "glyph.two"]), "cmap": make_cmap({0x41: 1}), "GSUB": gsub})


class GsubLimitsTest(unittest.TestCase):
    """Bounds on the whole GSUB table, not only on each read (task 04.03)."""

    def fails(self, data, words):
        with self.assertRaises(DataError) as ctx:
            otf.parse(data, "hostile.otf")
        self.assertEqual(ctx.exception.diagnostics[0].code, "invalid-font")
        self.assertIn(words, str(ctx.exception))

    def single(self, ranges):
        coverage = struct.pack(">HH", 2, ranges) + struct.pack(">HHH", 1, 2, 0) * ranges
        return struct.pack(">HHh", 1, 6, 0) + coverage

    def test_shared_lookups_cannot_multiply_the_rules(self):
        ok = otf.parse(gsub_font(hostile_gsub(2, 3, self.single(1), 1)), "ok.otf")
        self.assertEqual(len(ok.substitutions), 2 * 3 * 2)
        self.fails(gsub_font(hostile_gsub(5, 30000, self.single(1), 1)), "substitutions")

    def test_coverage_is_bounded(self):
        self.fails(gsub_font(hostile_gsub(1, 1, self.single(40000), 1)), "coverage of more than")

    def test_ligatures_are_bounded(self):
        def ligature(components):
            lig = struct.pack(">HH", 2, components) + struct.pack(">H", 1) * (components - 1)
            ligset = struct.pack(">HH", 1, 4) + lig
            coverage = struct.pack(">HHH", 1, 1, 1)
            return struct.pack(">HHHH", 1, 8, 1, 8 + len(coverage)) + coverage + ligset
        self.assertEqual(otf.parse(gsub_font(hostile_gsub(1, 1, ligature(64), 4)), "ok.otf").substitutions[0].inputs,
                         ("glyph.one",) * 64)
        self.fails(gsub_font(hostile_gsub(1, 1, ligature(65), 4)), "ligature of 65")


@unittest.skipUnless(TTFont and (CACHE_FONTS or SMUFL_FONTS),
                     "fontTools or the pinned fonts in .cache not available")
class OracleTest(unittest.TestCase):
    """Cross-check against fontTools on the real fonts (Emmentaler, SMuFL fonts)."""

    def test_same_as_fonttools(self):
        for path in CACHE_FONTS + SMUFL_FONTS:
            with self.subTest(font=str(path.relative_to(ROOT))):
                ours = otf.read(path)
                ref = TTFont(str(path))
                self.assertEqual(list(ours.glyph_names), ref.getGlyphOrder())
                self.assertEqual(ours.cmap, ref.getBestCmap() or {})
                if "emmentaler" in path.name and "GSUB" in ref:
                    expected = set()
                    table = ref["GSUB"].table
                    for record in table.FeatureList.FeatureRecord:
                        for i in record.Feature.LookupListIndex:
                            lookup = table.LookupList.Lookup[i]
                            for st in lookup.SubTable:
                                if lookup.LookupType == 1:
                                    expected |= {(record.FeatureTag, (a,), b)
                                                 for a, b in st.mapping.items()}
                                elif lookup.LookupType == 4:
                                    expected |= {(record.FeatureTag, (first, *lig.Component),
                                                  lig.LigGlyph)
                                                 for first, ligs in st.ligatures.items()
                                                 for lig in ligs}
                    got = {(s.feature, s.inputs, s.output) for s in ours.substitutions}
                    self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
