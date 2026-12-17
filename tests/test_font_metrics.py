"""Glyph metrics, units and scaling (task 04.02).

Fonts are built in memory, so every expected number is known from the drawing. The pinned
real fonts, fontTools and the LilyPond binaries are used when they are there.
"""

import contextlib
import io
import json
import math
import os
import random
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for entry in (ROOT / "src", ROOT / "tests", ROOT / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

import baseline  # noqa: E402
import font_metrics as tool  # noqa: E402
import test_core_otf as build_otf  # noqa: E402
import test_font_discovery as discovery  # noqa: E402
from smufl_core import __main__ as cli, build as b, fontmetrics as fm, otf, outline, units  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

NOTEHEAD, CLEF, SHARP = 0xE0A4, 0xE050, 0xE262
PINNED = discovery.PINNED

# --- charstrings ---

MOVE, HMOVE, LINE, CURVE, END = b"\x15", b"\x16", b"\x05", b"\x08", b"\x0e"


def num(*values):
    """Charstring operands: integers as int16, other numbers as 16.16."""
    return b"".join(b"\x1c" + struct.pack(">h", v) if isinstance(v, int)
                    else b"\xff" + struct.pack(">i", round(v * 65536)) for v in values)


def rectangle(x0, y0, x1, y1, width=()):
    return num(*width, x0, y0) + MOVE + num(x1 - x0, 0, 0, y1 - y0, x0 - x1, 0) + LINE + END


def real(text):
    """A DICT real number."""
    nibbles = [{".": 10, "-": 14}.get(c) if not c.isdigit() else int(c) for c in text] + [15]
    nibbles += [15] * (len(nibbles) % 2)
    return b"\x1e" + bytes(a << 4 | b for a, b in zip(nibbles[::2], nibbles[1::2]))


def matrix(scale, skew="0"):
    return b"".join(real(v) for v in (scale, skew, "0", scale, "0", "0")) + b"\x0c\x07"


# --- TrueType glyphs ---

def simple(*contours, header=None):
    """A glyph from contours of ``(x, y, on curve)``; ``header`` replaces its declared box."""
    points = [p for c in contours for p in c]
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    box = header or (min(xs), min(ys), max(xs), max(ys))
    ends, total = [], -1
    for c in contours:
        total += len(c)
        ends.append(total)

    def deltas(values):
        return b"".join(struct.pack(">h", v - w) for v, w in zip(values, [0] + values))
    return struct.pack(">5h", len(contours), *box) + struct.pack(f">{len(ends)}HH", *ends, 0) \
        + bytes(int(p[2]) for p in points) + deltas(xs) + deltas(ys)


def composite(*parts, box=(0, 0, 0, 0)):
    """``parts``: (flags, glyph, argument 1, argument 2, transform values)."""
    out = struct.pack(">5h", -1, *box)
    for i, (flags, gid, one, two, *transform) in enumerate(parts):
        flags |= 1 | (0x20 if i < len(parts) - 1 else 0)
        out += struct.pack(">HHhh", flags, gid, one, two)
        out += b"".join(struct.pack(">h", round(v * 16384)) for v in transform)
    return out


def square(x0, y0, x1, y1, **kw):
    return simple([(x0, y0, 1), (x1, y0, 1), (x1, y1, 1), (x0, y1, 1)], **kw)


# --- fonts ---

def font(glyphs, advances, units_per_em=1000, cmap=None, bearings=None, full=None, family="Alpha",
         truetype=False, top_extra=b"", extra=None, drop=()):
    """``glyphs`` after .notdef; ``advances`` for all of them, .notdef included."""
    count = len(glyphs) + 1
    head = bytearray(discovery.HEAD)
    struct.pack_into(">H", head, 18, units_per_em)
    struct.pack_into(">H", head, 50, 1)
    full = full or count
    bearings = bearings or [0] * count
    hmtx = b"".join(struct.pack(">Hh", a, s) for a, s in zip(advances[:full], bearings)) \
        + b"".join(struct.pack(">h", s) for s in bearings[full:])
    tables = {"head": bytes(head), "hmtx": hmtx, "maxp": struct.pack(">IH", 0x00010000 if truetype else 0x00005000, count)
              + bytes(26 if truetype else 0),
              # HarfBuzz refuses a 'maxp' of the wrong length
              "hhea": struct.pack(">Ihh", 0x00010000, 800, -200) + b"\0" * 26 + struct.pack(">H", full),
              "name": discovery.names(family),
              "cmap": build_otf.make_cmap(cmap or {NOTEHEAD + i: i + 1 for i in range(len(glyphs))})}
    if truetype:
        offsets, data = [0, 0], b""
        for glyph in glyphs:
            data += glyph + b"\0" * (-len(glyph) % 4)
            offsets.append(len(data))
        tables.update(glyf=data or b"\0", loca=struct.pack(f">{len(offsets)}I", *offsets))
    else:
        tables["CFF "] = build_otf.make_cff([f"g{i}" for i in range(1, count)], [END, *glyphs], top_extra)
    tables.update(extra or {})
    data = build_otf.make_font({k: v for k, v in tables.items() if k not in drop})
    return (struct.pack(">I", 0x00010000) + data[4:]) if truetype else data


def cid_cff(programs):
    """A CID-keyed CFF without glyph names: two font DICTs, the second with a local subroutine."""
    header, names = bytes([1, 0, 4, 1]), build_otf.index([b"Test"])
    strings, gsubrs = build_otf.index([b"Adobe", b"Identity"]), build_otf.index([])
    chars = build_otf.index([END, *programs])
    select = bytes([3]) + struct.pack(">HHBHBH", 2, 0, 0, 2, 1, len(programs) + 1)
    private = b"\x8d\x13"                               # Subrs, 2 bytes after the Private DICT
    subrs = build_otf.index([num(100, 100) + MOVE + num(50, 0, 0, 50, -50, 0) + LINE + b"\x0b"])

    def top(at=(0, 0, 0)):
        return build_otf.index([num_dict(391) + num_dict(392) + num_dict(0) + b"\x0c\x1e"
                                + build_otf.dict_int(at[0], 17) + num_dict(at[1]) + b"\x0c\x24"
                                + num_dict(at[2]) + b"\x0c\x25"])
    start = len(header + names + top() + strings + gsubrs)
    private_at = start + len(chars) + len(select)
    fonts = build_otf.index([b"", num_dict(len(private)) + num_dict(private_at) + b"\x12"])
    return header + names + top((start, private_at + len(private) + len(subrs), start + len(chars))) \
        + strings + gsubrs + chars + select + private + subrs + fonts


def num_dict(value):
    return b"\x1d" + struct.pack(">i", value)


class Base(discovery.Base):
    def close(self, got, wanted, places=9):
        self.assertEqual(len(got), len(wanted))
        for a, w in zip(got, wanted):
            self.assertAlmostEqual(a, w, places=places, msg=f"{got} != {wanted}")

    def ink(self, data, gid=1):
        return fm.parse(data, "x").glyph(gid).ink.edges


class UnitsTest(Base):
    def test_one_em_is_four_staff_spaces_whatever_the_em(self):
        for upem in (16, 400, 1000, 1024, 2048, 2600, 16384):
            self.assertEqual(units.staff_spaces(upem, upem), 4)
            self.assertEqual(units.staff_spaces(-upem / 8, upem), -0.5)
            for value in (-2.632, -0.5, 0, 1.18, 4.392, 80.032):
                self.assertAlmostEqual(units.staff_spaces(units.font_units(value, upem), upem), value, places=12)
        self.assertEqual((units.staff_spaces(250, 1000), units.staff_spaces(512, 2048)), (1, 1))  # the specification
        self.assertEqual(units.staff_spaces(295, 1000), 1.18)

    def test_scaling_a_box_keeps_the_signs(self):
        box = units.Box(-10, -300, 20, -100)
        self.assertEqual((box.width, box.height), (30, 200))
        self.assertEqual(box.scaled(4, 1000).edges, (-0.04, -1.2, 0.08, -0.4))

    def test_lilypond_font_size(self):
        self.assertAlmostEqual(units.SMUFL_FONT_SIZE, 5.174978857500391, places=12)     # printed by LilyPond
        self.assertAlmostEqual(units.lilypond_em(units.lilypond_font_size()), 4, places=12)
        self.assertAlmostEqual(units.lilypond_em(units.lilypond_font_size(-6)), 2, places=12)
        self.assertEqual([units.magstep(s) for s in (-6, 0, 6, 12)], [0.5, 1, 2, 4])

    def test_physical_staff_space(self):
        self.assertAlmostEqual(units.staff_space_mm(20), 1.7572990175729903, places=14)     # output-scale
        self.assertAlmostEqual(units.staff_space_mm(11), 0.9665144596651446, places=14)


class CffTest(Base):
    def test_advance_and_ink_are_different_things(self):
        # ink from -30 to 250, below the baseline; advance 200; another width in the charstring
        data = font([rectangle(-30, -410, 250, -10, width=(77,))], [500, 200], bearings=[0, 55])
        metrics = fm.parse(data, "x")
        glyph = metrics.codepoint(NOTEHEAD)
        self.assertEqual((glyph.gid, glyph.advance, glyph.ink.edges), (1, 200, (-30, -410, 250, -10)))
        self.assertEqual(glyph.right_bearing, -50)
        spaces = metrics.staff_spaces(glyph)
        self.assertEqual((spaces.advance, spaces.ink.edges), (0.8, (-0.12, -1.64, 1.0, -0.04)))
        self.assertIsNone(metrics.codepoint(CLEF))

    def test_same_drawing_at_other_units_per_em(self):
        wanted = (-0.16, -1.5, 1.18, 0.5)
        for upem in (400, 1000, 1024, 2048, 8000):
            x0, y0, x1, y1 = (units.font_units(v, upem) for v in wanted)
            extra = matrix(f"{1 / upem:.9f}") if upem != 1000 else b""
            metrics = fm.parse(font([rectangle(x0, y0, x1, y1)], [0, round(upem / 4)], upem, top_extra=extra), "x")
            glyph = metrics.staff_spaces(metrics.glyph(1))
            self.assertEqual(metrics.units_per_em, upem)
            self.assertAlmostEqual(glyph.advance, 1.0)
            self.close(glyph.ink.edges, wanted, places=5)           # 16.16 operands

    def test_ink_is_the_curve_not_its_control_points(self):
        # x(t) = 3t(1-t)^2 100 + 3t^2(1-t) 100, y from 0 to 300: largest x is 75 at t = 1/2
        arc = num(0, 0) + MOVE + num(100, 100, 0, 100, -100, 100) + CURVE + END
        self.close(self.ink(font([arc], [0, 0])), (0, 0, 75, 300))
        contour = fm.parse(font([arc], [0, 0]), "x").contours(1)
        self.assertEqual(contour, [[("M", 0, 0), ("C", 100, 100, 100, 200, 0, 300)]])

    def test_glyph_without_ink(self):
        glyph = fm.parse(font([END, num(10, 10) + MOVE + END], [0, 300, 0]), "x")
        self.assertEqual([(glyph.glyph(i).advance, glyph.glyph(i).ink) for i in (1, 2)], [(300, None), (0, None)])
        self.assertIsNone(glyph.glyph(1).right_bearing)
        self.assertIsNone(glyph.staff_spaces(glyph.glyph(1)).ink)

    def test_last_advance_is_repeated(self):
        metrics = fm.parse(font([END] * 4, [10, 20, 30], full=3), "x")
        self.assertEqual([metrics.glyph(i).advance for i in range(5)], [10, 20, 30, 30, 30])
        with self.assertRaises(IndexError):
            metrics.glyph(5)
        with self.assertRaises(IndexError):
            metrics.glyph(-1)

    def test_cid_keyed_font_without_glyph_names(self):
        cff = cid_cff([rectangle(-5, 0, 10, 20), num(-107) + b"\x0a" + END])
        data = font([b""] * 2, [0, 10, 20], extra={"CFF ": cff})
        self.assertEqual(self.ink(data), (-5, 0, 10, 20))
        self.assertEqual(self.ink(data, 2), (100, 100, 150, 150))
        self.fails("unsupported-font", otf.parse, data, "x")       # the reader of names cannot

    def test_font_matrix(self):
        good = rectangle(0, 0, 256, 256)
        self.assertEqual(self.ink(font([good], [0, 0], 1024, top_extra=matrix(".000976562"))), (0, 0, 256, 256))
        for upem, extra in ((1000, matrix("0.002")), (2048, matrix("0.001")), (1000, matrix("0.001", "0.0002"))):
            self.assertIn("FontMatrix", self.fails("unsupported-font", fm.parse,
                                                   font([good], [0, 0], upem, top_extra=extra), "x"))

    def test_damaged_and_unsupported_charstrings(self):
        for program, code in ((num(1) + MOVE + END, "invalid-font"), (num(5, 5) + LINE + END, "invalid-font"),
                              (b"\x0a" + END, "invalid-font"), (num(0, 0) + MOVE + num(1, 2, 3) + CURVE, "invalid-font"),
                              (num(*[1] * 99), "invalid-font"), (b"\x1c\x00", "invalid-font"),
                              (num(0, 0, 65, 66) + END, "unsupported-font"), (num(1, 2) + b"\x0c\x0a" + END, "unsupported-font")):
            metrics = fm.parse(font([program, rectangle(0, 0, 1, 1)], [0, 0, 0]), "x.otf")
            with self.subTest(program=program):
                self.assertIn("glyph 1", self.fails(code, metrics.glyph, 1))
                self.assertEqual(metrics.glyph(2).ink.edges, (0, 0, 1, 1))      # the others still work


    def test_font_matrices_of_a_cid_font_are_multiplied(self):
        def scale(value):
            return [value, 0, 0, value, 0, 0]
        outline._check_matrix([scale(1), scale(0.001)], 1000)
        outline._check_matrix([scale(0.01), scale(0.1)], 1000)
        for pair in ([scale(0.001), scale(0.001)], [scale(0.5), scale(0.001)]):
            with self.assertRaises(otf._Unsupported):
                outline._check_matrix(pair, 1000)

    def test_work_is_bounded(self):
        def call(k):
            return num(k - 107) + b"\x1d"
        nested = [call(k + 1) for k in range(outline.MAX_SUBR_DEPTH)] + [b"\x0b"]      # one level too many
        wide = [call(k + 1) * 20 for k in range(5)] + [b"\x0b"]                        # 20^5 calls
        for subrs, message in ((nested, "too deeply"), ([call(0)], "too deeply"), (wide, "too long")):
            cff = build_otf.make_cff(["a", "b"], [END, call(0) + END, call(len(subrs) - 1) + END], subrs=subrs)
            metrics = fm.parse(font([b""] * 2, [0, 1, 2], extra={"CFF ": cff}), "x")
            with self.subTest(message=message, subrs=len(subrs)):
                self.assertIn(message, self.fails("invalid-font", metrics.glyph, 1))
        allowed = build_otf.make_cff(["a"], [END, call(1) + END], subrs=nested)
        self.assertIsNone(fm.parse(font([b""], [0, 1], extra={"CFF ": allowed}), "x").glyph(1).ink)


class TrueTypeTest(Base):
    def test_quadratic_curves(self):
        # control points at y 200 and y -80: the curves reach 100 and -40
        glyph = simple([(0, 0, 1), (50, 200, 0), (100, 0, 1), (50, -80, 0)])
        self.close(self.ink(font([glyph], [0, 0], 2048, truetype=True)), (0, -40, 100, 100))

    def test_contour_without_points_on_the_curve(self):
        glyph = simple([(0, 0, 0), (200, 0, 0), (200, 200, 0), (0, 200, 0)])
        self.close(self.ink(font([glyph], [0, 0], truetype=True)), (0, 0, 200, 200))
        self.assertEqual(outline._quadratic_contour([(0, 0, False), (200, 0, False)])[0], ("M", 100.0, 0.0))

    def test_the_declared_bearing_places_the_glyph(self):
        data = font([square(30, -20, 130, 80)], [0, 90], bearings=[0, -12], truetype=True)
        self.assertEqual(self.ink(data), (-12, -20, 88, 80))
        # after the last advance 'hmtx' goes on with bearings alone
        data = font([square(30, 0, 40, 9)] * 3, [0, 90], bearings=[0, 1, 2, 3], full=2, truetype=True)
        self.assertEqual([self.ink(data, gid) for gid in (1, 2, 3)], [(k, 0, k + 10, 9) for k in (1, 2, 3)])

    def test_composites(self):
        base = square(0, 0, 100, 50)
        cases = {
            "offset": ([(2, 1, -40, 10)], (-40, 10, 60, 60)),
            "two parts": ([(2, 1, 0, 0), (2, 1, 300, -200)], (0, -200, 400, 50)),
            "scale": ([(2 | 8, 1, 10, 0, 0.5)], (10, 0, 60, 25)),
            "mirror": ([(2 | 0x40, 1, 0, 0, -1.0, 1.5)], (-100, 0, 0, 75)),
            "quarter turn": ([(2 | 0x80, 1, 0, 0, 0.0, 1.0, -1.0, 0.0)], (-50, 0, 0, 100)),
            "scaled offset": ([(2 | 8 | 0x800, 1, 10, 20, 0.5)], (5, 10, 55, 35)),
            "points": ([(2, 1, 0, 0), (0, 1, 2, 0)], (0, 0, 200, 100))}
        for name, (parts, wanted) in cases.items():
            with self.subTest(name):
                data = font([base, composite(*parts, box=(0, 0, 0, 0))], [0, 0, 0], truetype=True)
                self.close(self.ink(data, 2), wanted)

    def test_a_component_can_give_the_bearing(self):
        base = square(20, 0, 120, 50)                                           # bearing 25: moved by 5
        parts = [(2 | 0x200, 1, 0, 0), (2, 1, -100, 0)]
        for own, wanted in ((parts, (-75, 0, 125, 50)), ([(2, 1, 0, 0), parts[1]], (-70, 0, 130, 50))):
            data = font([base, composite(*own, box=(-80, 0, 120, 50))], [0, 0, 0], bearings=[0, 25, -70],
                        truetype=True)
            self.close(self.ink(data, 2), wanted)

    def test_damaged_glyphs(self):
        ring = composite((2, 1, 0, 0))
        many = composite(*[(2, 2, 0, 0)] * (outline.MAX_COMPONENTS + 1))
        cases = [ring, composite((2, 9, 0, 0)), composite((0, 2, 7, 0)), many, struct.pack(">5hHH", 2, 0, 0, 0, 0, 3, 3),
                 square(0, 0, 9, 9)[:20]]
        for i, glyph in enumerate(cases):
            with self.subTest(case=i):
                metrics = fm.parse(font([glyph, square(0, 0, 5, 5)], [0, 0, 0], truetype=True), "x")
                self.fails("invalid-font", metrics.glyph, 1)
                self.assertEqual(metrics.glyph(2).ink.edges, (0, 0, 5, 5))

    def test_points_are_bounded(self):
        many = simple([(k % 7, k % 5, 1) for k in range(1000)])
        for count, works in ((100, True), (101, False)):
            data = font([many, composite(*[(2, 1, 0, 0)] * count)], [0, 0, 0], truetype=True)
            metrics = fm.parse(data, "x")
            if works:
                self.assertEqual(metrics.glyph(2).ink.edges, (0, 0, 6, 4))
            else:
                self.assertIn("too many points", self.fails("invalid-font", metrics.glyph, 2))

    def test_empty_glyph(self):
        metrics = fm.parse(font([b"", composite((2 | 0x200, 1, 0, 0))], [0, 7, 8], truetype=True), "x")
        self.assertEqual([(metrics.glyph(i).advance, metrics.glyph(i).ink) for i in (1, 2)], [(7, None), (8, None)])


class FileTest(Base):
    def test_tables_that_do_not_fit(self):
        one = [rectangle(0, 0, 1, 1)]
        cases = [font(one, [0, 0], upem) for upem in (0, 15, 16385)]
        cases += [font(one, [0, 0], drop=(tag,)) for tag in ("hhea", "hmtx")]
        cases += [font(one, [0, 0], extra={"hmtx": b"\0" * 7}), font(one, [0, 0], full=3),
                  font(one, [0, 0], extra={"maxp": struct.pack(">IH", 0x00010000, 3), "hmtx": b"\0" * 20}),
                  font([square(0, 0, 1, 1)], [0, 0], truetype=True, extra={"loca": b"\0" * 4})]
        for i, data in enumerate(cases):
            with self.subTest(case=i):
                self.fails("invalid-font", fm.parse, data, "x")

    def test_identity_and_metrics_come_from_the_same_bytes(self):
        path = self.put("a.otf", font([rectangle(0, 0, 1, 1)], [0, 1]))
        metrics = fm.read(path)
        self.assertEqual(metrics.file, discovery.ff.read(path))

    def test_mutations_never_crash(self):
        rng = random.Random(402)
        arc = num(0, 0) + MOVE + num(100, 100, 0, 100, -100, 100) + CURVE + END
        parts = [square(0, 0, 100, 50), composite((2, 1, 5, 5), (2 | 8, 1, 0, 0, 0.5))]
        for good in (font([rectangle(0, 0, 9, 9), arc], [0, 1, 2], 1024, top_extra=matrix(".000976562")),
                     font([b""] * 2, [0, 10, 20], extra={"CFF ": cid_cff([arc, num(-107) + b"\x0a" + END])}),
                     font(parts, [0, 1, 2], truetype=True)):
            for _ in range(500):
                data = bytearray(good)
                for _ in range(rng.randint(1, 6)):
                    data[rng.randrange(len(data))] = rng.randrange(256)
                with contextlib.suppress(DataError):
                    metrics = fm.parse(bytes(data), "m")
                    for gid in range(min(metrics.file.glyph_count, 8)):
                        with contextlib.suppress(DataError):
                            self.assertTrue(all(map(math.isfinite, (metrics.glyph(gid).ink or units.Box(0, 0, 0, 0)).edges)))

    def test_dict_numbers(self):
        for text, value in (("0.000976562", 0.000976562), ("-2.5", -2.5), ("12", 12.0)):
            self.assertEqual(otf._dict(otf._Reader(real(text) + b"\x05")), {5: [value]})
        for raw in (b"\x1e\xa1\xa1\xff", b"\x1e\xff", b"\x1e\x1b\x99\x99\xff", b"\x1e" + b"\x11" * 60):
            with self.assertRaises(otf._Bad):
                otf._dict(otf._Reader(raw + b"\x05"))
        # a charset offset that is missing or not an integer was an uncaught exception
        for extra in (b"\x0f", real("5") + b"\x0f"):
            self.fails("invalid-font", otf.parse, build_otf.make_font(
                {"CFF ": build_otf.make_cff(["a"], top_extra=extra)}), "x")
        # without any the glyphs have the standard names, in order
        cff = build_otf.make_cff(["a", "b"])
        at = cff.index(b"\x0f", cff.index(b"Test"))
        names = otf._cff_names(otf._Reader(cff[:at] + b"\x0d" + cff[at + 1:]))      # 13: UniqueID
        self.assertEqual(names, (".notdef", "space", "exclam"))


class CompareTest(Base):
    def rows(self, **sections):
        meta = self.put("m.json", discovery.metadata(**sections))
        glyphs = [rectangle(0, -125, 295, 125), END]
        metrics = fm.parse(font(glyphs, [0, 300, 100], cmap={NOTEHEAD: 1, 0xE0A5: 2}), "x")
        data = b.font_ir_from_file(meta, self.catalog()).metadata
        return fm.compare(metrics, data, self.catalog().registry), data

    @staticmethod
    def box(x0, y0, x1, y1):
        return {"bBoxSW": [x0, y0], "bBoxNE": [x1, y1]}

    def test_agreement_and_tolerance(self):
        for right, codes in ((1.18, []), (1.19, []), (1.191, ["font-box-mismatch"])):
            rows, _ = self.rows(glyphBBoxes={"noteheadBlack": self.box(0, -0.5, right, 0.5)})
            found = fm.disagreements(rows, "m.json")
            self.assertEqual([d.code for d in found], codes)
            self.assertAlmostEqual(rows[0].worst, right - 1.18)
        self.assertEqual(found[0].pointer, "/glyphBBoxes/noteheadBlack")

    def test_advance_is_compared_with_the_advance(self):
        rows, _ = self.rows(glyphBBoxes={}, glyphAdvanceWidths={"noteheadBlack": 1.25})
        self.assertIsNone(rows[0].box)
        self.assertEqual([d.code for d in fm.disagreements(rows, "m")], ["font-advance-mismatch"])
        for declared, codes in ((1.2, []), (1.18, ["font-advance-mismatch"])):      # 1.18 is the ink
            rows, _ = self.rows(glyphBBoxes={}, glyphAdvanceWidths={"noteheadBlack": declared})
            self.assertEqual([d.code for d in fm.disagreements(rows, "m")], codes)

    def test_box_declared_for_a_glyph_without_ink(self):
        rows, _ = self.rows(glyphBBoxes={"noteheadHalf": self.box(0, 0, 0, 0), "gClef": self.box(0, 0, 1, 1)})
        self.assertEqual([(r.name, r.font.ink) for r in rows], [])          # U+E0A3 and U+E050 are not mapped
        rows, _ = self.rows(glyphBBoxes={"noteheadNull": self.box(0, 0, 0, 0)})
        self.assertEqual([(r.name, r.font.ink, r.worst) for r in rows], [("noteheadNull", None, 0)])
        rows, _ = self.rows(glyphBBoxes={"noteheadNull": self.box(0, 0, 1, 1)})
        self.assertEqual([d.code for d in fm.disagreements(rows, "m")], ["font-box-mismatch"])

    def test_optical_metrics_are_only_declarations(self):
        plain = fm.optical(self.rows()[1])
        self.assertEqual(plain, {"designSizePt": None, "sizeRangePt": None, "opticalCenters": {}})
        rows, data = self.rows(designSize=205, sizeRange=[160, 240], glyphsWithAnchors={
            "noteheadBlack": {"opticalCenter": [0.6, 0.1], "stemUpSE": [1.18, 0.168]}})
        self.assertEqual(fm.optical(data), {"designSizePt": 20.5, "sizeRangePt": [16.0, 24.0],
                                            "opticalCenters": {"noteheadBlack": [0.6, 0.1]}})
        self.assertEqual(rows[0].font, self.rows()[0][0].font)              # nothing is scaled by them


class CommandTest(Base):
    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = cli.main(["metrics", *map(str, args)])
        return status, out.getvalue(), err.getvalue()

    def test_metrics(self):
        path = self.put("un font é.otf", font([rectangle(-10, -125, 295, 125)], [0, 300]))
        status, out, _ = self.cli(path, "noteheadBlack", "U+E0A4", "--staff-size", 40, "--font-size", -6)
        document = json.loads(out)
        self.assertEqual((status, document["unitsPerEm"]), (0, 1000))
        glyph = document["glyphs"]["noteheadBlack"]
        self.assertEqual(glyph, document["glyphs"]["U+E0A4"])
        self.assertEqual(glyph["fontUnits"], {"advance": 300, "ink": [-10, -125, 295, 125]})
        self.assertEqual(glyph["staffSpaces"], {"advance": 1.2, "ink": [-0.04, -0.5, 1.18, 0.5]})
        self.assertAlmostEqual(glyph["millimetres"]["advance"], 1.2 * 1.7572990175729903)
        self.assertEqual(self.cli(path, "gClef")[0], 1)
        for wrong in ((path, "noSuchGlyph"), (path, "U+zz"), (path, "--staff-size", "nan"), (path, "--font-size", 99)):
            self.assertEqual(self.cli(*wrong)[0], 2, wrong)

    def test_metadata(self):
        path = self.put("a.otf", font([rectangle(0, -125, 295, 125)], [0, 295]))
        meta = self.put("a.json", discovery.metadata(glyphBBoxes={"noteheadBlack": CompareTest.box(0, 0, 1.18, 0.5)}))
        status, out, err = self.cli(path, "--metadata", meta)
        self.assertEqual((status, json.loads(out)["metadata"]["disagreements"]), (0, 1))
        self.assertIn("[font-box-mismatch]", err)
        other = self.put("b.json", discovery.metadata("Beta"))
        self.assertIn("[font-metadata-mismatch]", self.cli(path, "--metadata", other)[2])


@unittest.skipUnless(PINNED.is_dir(), "pinned fonts not in .cache")
class PinnedFontTest(Base):
    def test_report_is_current(self):
        self.assertEqual(tool.REPORT.read_bytes(), tool.report())

    @unittest.skipUnless(build_otf.TTFont, "fontTools not available")
    def test_same_as_fonttools(self):
        from fontTools.pens.boundsPen import BoundsPen
        for path in sorted(PINNED.glob("*.otf")):
            metrics, ref = fm.read(path), build_otf.TTFont(str(path))
            glyphs, order = ref.getGlyphSet(), ref.getGlyphOrder()
            self.assertEqual(metrics.units_per_em, ref["head"].unitsPerEm)
            for gid in range(0, len(order), 1 if len(order) < 2000 else 3):
                pen = BoundsPen(glyphs, ignoreSinglePoints=True)
                glyphs[order[gid]].draw(pen)
                mine = metrics.glyph(gid)
                self.assertEqual(mine.advance, ref["hmtx"][order[gid]][0])
                self.assertEqual(mine.ink is None, pen.bounds is None, order[gid])
                if mine.ink:
                    self.close(mine.ink.edges, pen.bounds, places=6)


class ReportTest(Base):
    def test_versioned_report(self):
        """Without the fonts: which glyphs of the pinned fonts disagree with their metadata."""
        fonts = json.loads(tool.REPORT.read_text(encoding="ascii"))["fonts"]
        self.assertEqual({k: [g["glyph"] for g in v["disagreements"]] for k, v in fonts.items()}, {
            "bravura": ["caesuraSingleStroke"],
            "leland": ["accidentalFlatParens", "accidentalNaturalParens"], "petaluma": []})
        for font_id, record in fonts.items():
            self.assertLessEqual(record["largestDifferenceWithinTolerance"], fm.TOLERANCE)
            ir = b.font_ir(b.FONT_MANIFEST, font_id, self.catalog())
            self.assertEqual(ir.sources["metadata"].sha256, record["metadataSha256"])


HAVE = all(baseline.binary(v).exists() for v in tool.VERSIONS)


@unittest.skipUnless(HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1", "pinned LilyPond binaries not in .cache")
class LilyPondTest(Base):
    """What LilyPond measures is what this module says, at every scale."""

    def check(self, path, **kw):
        readings = tool.lilypond(path, **kw)
        self.assertEqual({r.file for r in readings}, {Path(path)})
        self.assertEqual([r for r in readings if not r.ok], [])
        return readings

    def test_fonts_with_different_units_per_em(self):
        shapes = [(0, -0.5, 1.18, 0.5), (-0.3, -2.75, 2.5, 4.25), (0.2, 1.5, 0.8, 1.75), (0, -3, 1, -1.25)]
        advances = (1.25, 2.0, 1.0, 0.75)
        for upem in (1000, 2048):
            boxes = [[round(units.font_units(v, upem)) for v in shape] for shape in shapes]
            truetype = upem == 2048
            data = font([square(*x) if truetype else rectangle(*x) for x in boxes],
                        [0, *(round(units.font_units(v, upem)) for v in advances)], upem, family=f"Smuflprobe {upem}",
                        truetype=truetype, bearings=[0, *(x[0] for x in boxes)])
            path = self.put(f"probe{upem}.{'ttf' if truetype else 'otf'}", data)
            readings = self.check(path)
            self.assertEqual(len(readings), 2 * 3 * 2 * 3 * 4)       # versions, staffs, blocks, sizes, glyphs
            for shape, advance, code in zip(shapes, advances, range(NOTEHEAD, NOTEHEAD + 4)):
                plain = [r for r in readings if r.codepoint == code and r.font_size == 0]
                for r in plain:                                         # against the drawing itself
                    self.assertAlmostEqual(r.measured[0], advance, delta=r.allowed[0] + 2 / upem)
                    self.close(r.measured[1:], (shape[1], shape[3]), places=2)

    def test_pinned_font(self):
        path = PINNED / "Petaluma.otf"
        if not path.is_file():
            self.skipTest("pinned fonts not in .cache")
        self.check(path, versions=("2.26.0",), staff_sizes=(20.0,))


if __name__ == "__main__":
    unittest.main()
