"""Outlines of CFF and TrueType glyphs, by glyph index, in font units (task 04.02).

Only what exact ink bounds need: contours as lists of segments

    ``("M", x, y)``  ``("L", x, y)``  ``("Q", x1, y1, x, y)``  ``("C", x1, y1, x2, y2, x, y)``

Type 2 charstrings are interpreted as in Adobe Technical Note #5177, without the arithmetic
and storage operators and the deprecated ``seac`` form of ``endchar``; TrueType glyphs, also
composite, as in the OpenType ``glyf`` chapter, without instructions: hinting moves points
for a pixel grid, and these are the metrics of the design. Nothing needs a glyph name, so
CID-keyed fonts are read too.

Fonts are untrusted: every read is bounded by :mod:`.otf`, and the work per glyph by the
limits below. A malformed glyph raises ``otf._Bad``, an unsupported one ``otf._Unsupported``;
:mod:`.fontmetrics` turns both into diagnostics.
"""

from __future__ import annotations

import math

from . import otf

MAX_STEPS = 200_000             # charstring operators and operands per glyph
MAX_SUBR_DEPTH = 10             # Technical Note #5177, Appendix B
MAX_POINTS = 100_000            # points of a TrueType glyph, components included
MAX_COMPONENTS = 512            # per glyph, nested ones included
MAX_COMPONENT_DEPTH = 8
MATRIX_TOLERANCE = 1e-3         # relative: 1/1024 is written 0.000976562

FONT_MATRIX, FD_ARRAY, FD_SELECT, ROS = 1207, 1236, 1237, 1230
CHARSTRINGS, PRIVATE, SUBRS = 17, 18, 19


def bounds(contours):
    """Exact box ``(x0, y0, x1, y1)`` of the curves, not of their control points, or ``None``."""
    xs, ys = [], []
    for contour in contours:
        x = y = 0.0
        for seg in contour:
            if seg[0] == "C":
                _, x1, y1, x2, y2, x3, y3 = seg
                xs += _extremes(x, x1, x2, x3)
                ys += _extremes(y, y1, y2, y3)
            elif seg[0] == "Q":
                xs += _quadratic_extreme(x, seg[1], seg[3])
                ys += _quadratic_extreme(y, seg[2], seg[4])
            xs.append(seg[-2])
            ys.append(seg[-1])
            x, y = seg[-2], seg[-1]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else None


def _extremes(p0, p1, p2, p3):
    """Values of a cubic at the interior zeros of its derivative."""
    a, b, c = -p0 + 3 * p1 - 3 * p2 + p3, 2 * (p0 - 2 * p1 + p2), p1 - p0
    if abs(a) < 1e-12:
        roots = [-c / b] if abs(b) > 1e-12 else []
    else:
        disc = b * b - 4 * a * c
        roots = [(-b + s * disc ** 0.5) / (2 * a) for s in (1, -1)] if disc >= 0 else []
    return [(1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3
            for t in roots if 0 < t < 1]


def _quadratic_extreme(p0, p1, p2):
    bend = p0 - 2 * p1 + p2
    t = (p0 - p1) / bend if bend else 0
    return [(1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t * t * p2] if 0 < t < 1 else []


# --- CFF --------------------------------------------------------------------

class Cff:
    """Charstrings of a ``CFF`` table."""

    def __init__(self, table, units_per_em):
        _, after = otf._index(table, table.u8(2))
        tops, after = otf._index(table, after)
        if len(tops) != 1:
            raise otf._Unsupported(f"{len(tops)} fonts in the CFF table")
        _, after = otf._index(table, after)
        self._global, _ = otf._index(table, after)
        top = otf._dict(tops[0])
        self._chars, _ = otf._index(table, otf._int_operand(top, CHARSTRINGS, "CharStrings offset"))
        self._select = None
        matrix = top.get(FONT_MATRIX)
        if ROS in top:
            dicts, _ = otf._index(table, otf._int_operand(top, FD_ARRAY, "FDArray offset"))
            fonts = [otf._dict(d) for d in dicts]
            self._select = _fd_select(table, otf._int_operand(top, FD_SELECT, "FDSelect offset"),
                                      len(self._chars))
            if self._select and max(self._select) >= len(fonts):
                raise otf._Bad("FDSelect refers to a missing font DICT")
        else:
            fonts = [top]
        for font in fonts:
            own = font.get(FONT_MATRIX) if font is not top else None
            _check_matrix([m for m in (matrix, own) if m is not None], units_per_em)
        self._local = [_local_subrs(table, font) for font in fonts]
        self.work = 0                       # charstring steps of every glyph read so far

    def __len__(self):
        return len(self._chars)

    def contours(self, gid):
        local = self._local[self._select[gid] if self._select is not None else 0]
        run = _Run(self._global, local)
        try:
            run.execute(self._chars[gid])
        except (IndexError, TypeError, ValueError):     # operands missing or in excess
            raise otf._Bad("malformed charstring") from None
        finally:
            self.work += run.steps
        return [c for c in run.contours if len(c) > 1]


def _check_matrix(matrices, units_per_em):
    """Refuse a font whose ``FontMatrix`` is not the plain 1/unitsPerEm.

    Without any, rasterizers scale by ``head.unitsPerEm``. One that disagrees would make the
    outlines larger or smaller than ``hmtx`` and ``head`` say.
    """
    if not matrices:
        return
    scale_x = scale_y = 1.0
    for m in matrices:
        if len(m) != 6:
            raise otf._Bad("FontMatrix needs six numbers")
        if any(m[i] for i in (1, 2, 4, 5)):
            raise otf._Unsupported("CFF FontMatrix with rotation, slant or offset")
        scale_x, scale_y = scale_x * m[0], scale_y * m[3]
    if any(abs(s * units_per_em - 1) > MATRIX_TOLERANCE for s in (scale_x, scale_y)):
        raise otf._Unsupported(f"CFF FontMatrix does not match {units_per_em} units per em")


def _local_subrs(table, font):
    if PRIVATE not in font:
        return []
    values = font[PRIVATE]
    if len(values) != 2 or not all(isinstance(v, int) and v >= 0 for v in values):
        raise otf._Bad("invalid Private DICT reference")
    size, offset = values
    private = otf._dict(table.sub(offset, size)) if size else {}
    if SUBRS not in private:
        return []
    return otf._index(table, offset + otf._int_operand(private, SUBRS, "Subrs offset"))[0]


def _fd_select(table, offset, count):
    fmt = table.u8(offset)
    if fmt == 0:
        return table.bytes(offset + 1, count)
    if fmt != 3:
        raise otf._Bad(f"FDSelect format {fmt}")
    ranges = table.u16(offset + 1)
    out = bytearray()
    for i in range(ranges):
        first, font, after = table.unpack(">HBH", offset + 3 + 3 * i)
        if first != len(out) or not first < after <= count:
            raise otf._Bad("invalid FDSelect ranges")
        out += bytes([font]) * (after - first)
    if len(out) != count:
        raise otf._Bad("FDSelect does not cover every glyph")
    return bytes(out)


class _Run:
    """One charstring. The advance it may carry is ignored: OpenType fonts use ``hmtx``."""

    def __init__(self, global_subrs, local_subrs):
        self.subrs = (local_subrs, global_subrs)
        self.stack = []
        self.hints = 0
        self.x = self.y = 0
        self.contours = []
        self.steps = 0
        self.width_seen = False
        self.done = False

    # -- path --
    def move(self, dx, dy):
        self.x += dx
        self.y += dy
        self.contours.append([("M", self.x, self.y)])

    def line(self, dx, dy):
        self.x += dx
        self.y += dy
        self.contours[-1].append(("L", self.x, self.y))

    def curve(self, *d):
        points = []
        for i in range(0, 6, 2):
            self.x += d[i]
            self.y += d[i + 1]
            points += [self.x, self.y]
        self.contours[-1].append(("C", *points))

    def take(self, expected=None):
        """Clear the stack; drop the width that may precede the first operator."""
        args, self.stack = self.stack, []
        if not self.width_seen:
            self.width_seen = True
            extra = len(args) % 2 if expected is None else len(args) > expected
            if extra:
                args = args[1:]
        return args

    # -- interpreter --
    def execute(self, code, depth=0):
        if depth > MAX_SUBR_DEPTH:
            raise otf._Bad("subroutines nested too deeply")
        i, end = 0, len(code)
        while i < end and not self.done:
            self.steps += 1
            if self.steps > MAX_STEPS:
                raise otf._Bad("charstring too long")
            b = code.u8(i)
            i += 1
            if b >= 32 or b == 28:
                value, i = self.number(code, b, i)
                self.stack.append(value)
                if len(self.stack) > 96:
                    raise otf._Bad("operand stack overflow")
            elif b in (19, 20):                     # hintmask, cntrmask
                self.hints += len(self.take()) // 2
                i += (self.hints + 7) // 8
            elif b in (10, 29):                     # callsubr, callgsubr
                subrs = self.subrs[b == 29]
                bias = 107 if len(subrs) < 1240 else 1131 if len(subrs) < 33900 else 32768
                index = self.stack.pop() + bias
                if index != int(index) or not 0 <= index < len(subrs):
                    raise otf._Bad("subroutine index out of range")
                self.execute(subrs[int(index)], depth + 1)
            elif b == 11:                           # return
                return
            elif b == 12:
                self.flex(code.u8(i))
                i += 1
            else:
                self.operator(b)

    def number(self, code, b, i):
        if b == 28:
            return code.unpack(">h", i)[0], i + 2
        if b <= 246:
            return b - 139, i
        if b <= 250:
            return (b - 247) * 256 + code.u8(i) + 108, i + 1
        if b <= 254:
            return -(b - 251) * 256 - code.u8(i) - 108, i + 1
        return code.unpack(">i", i)[0] / 65536, i + 4

    def operator(self, b):
        if b in (1, 3, 18, 23):                     # hstem, vstem and hm forms
            self.hints += len(self.take()) // 2
        elif b == 21:                               # rmoveto
            self.move(*self.take(2))
        elif b == 22:                               # hmoveto
            dx, = self.take(1)
            self.move(dx, 0)
        elif b == 4:                                # vmoveto
            dy, = self.take(1)
            self.move(0, dy)
        elif b == 14:                               # endchar
            if len(self.stack) >= 4:                # four operands, or five with the width
                raise otf._Unsupported("seac accents are not supported")
            self.done = True
        else:
            self.path(b, self.take())

    def path(self, b, a):
        if b in (5, 24):                            # rlineto, rcurveline
            while b == 24 and len(a) >= 8:
                self.curve(*a[:6])
                a = a[6:]
            for k in range(0, len(a), 2):
                self.line(a[k], a[k + 1])
        elif b in (6, 7):                           # hlineto, vlineto
            for k, d in enumerate(a):
                self.line(*((d, 0) if (b == 6) == (k % 2 == 0) else (0, d)))
        elif b in (8, 25):                          # rrcurveto, rlinecurve
            while b == 25 and len(a) > 6:
                self.line(a[0], a[1])
                a = a[2:]
            for k in range(0, len(a), 6):
                self.curve(*a[k:k + 6])
        elif b in (26, 27):                         # vvcurveto, hhcurveto
            cross = 0
            if len(a) % 4:
                cross, a = a[0], a[1:]
            for k in range(0, len(a), 4):
                p, q, r, s = a[k:k + 4]
                self.curve(*((cross, p, q, r, 0, s) if b == 26 else (p, cross, q, r, s, 0)))
                cross = 0
        elif b in (30, 31):                         # vhcurveto, hvcurveto
            horizontal = b == 31
            while len(a) >= 4:
                p, q, r, s = a[:4]
                last = a[4] if len(a) == 5 else 0
                self.curve(*((p, 0, q, r, last, s) if horizontal else (0, p, q, r, s, last)))
                a = a[4:] if len(a) != 5 else []
                horizontal = not horizontal
        else:
            raise otf._Unsupported(f"charstring operator {b}")

    def flex(self, b):
        a = self.take()
        if b == 35:                                 # flex
            self.curve(*a[:6])
            self.curve(*a[6:12])
        elif b == 34:                               # hflex
            self.curve(a[0], 0, a[1], a[2], a[3], 0)
            self.curve(a[4], 0, a[5], -a[2], a[6], 0)
        elif b == 36:                               # hflex1
            self.curve(a[0], a[1], a[2], a[3], a[4], 0)
            self.curve(a[5], 0, a[6], a[7], a[8], -(a[1] + a[3] + a[7]))
        elif b == 37:                               # flex1
            dx = sum(a[0:10:2])
            dy = sum(a[1:10:2])
            self.curve(*a[:6])
            end = (a[10], -dy) if abs(dx) > abs(dy) else (-dx, a[10])
            self.curve(*a[6:10], *end)
        elif b != 0:                                # dotsection, deprecated, does nothing
            raise otf._Unsupported(f"charstring operator 12 {b}")


# --- TrueType ---------------------------------------------------------------

class Glyf:
    """Glyphs of the ``glyf`` and ``loca`` tables."""

    def __init__(self, glyf, loca, long_offsets, count):
        self._glyf, self._loca, self._long, self._count = glyf, loca, long_offsets, count
        if len(loca) < (count + 1) * (4 if long_offsets else 2):
            raise otf._Bad("'loca' table shorter than the glyph count")
        self.work = 0                       # points and components of every glyph read so far

    def __len__(self):
        return self._count

    def _data(self, gid):
        if not 0 <= gid < self._count:
            raise otf._Bad(f"component refers to glyph {gid}, of {self._count}")
        start, end = self._loca.unpack(">II", 4 * gid) if self._long \
            else (2 * v for v in self._loca.unpack(">HH", 2 * gid))
        return self._glyf.sub(start, end - start) if end != start else None

    def metrics_glyph(self, gid):
        """The glyph whose bearing places this one: a component with USE_MY_METRICS, or itself."""
        for _ in range(MAX_COMPONENT_DEPTH):
            data = self._data(gid)
            if data is None or data.unpack(">h", 0)[0] >= 0:
                break
            named = [part[0] for part in self._components(data, [0, 0]) if part[1] & 0x200]
            if not named:
                break
            gid = named[-1]
        return gid

    def x_min(self, gid):
        """``xMin`` of the glyph header, or ``None`` for an empty glyph."""
        data = self._data(gid)
        return None if data is None else data.unpack(">h", 2)[0]

    def contours(self, gid):
        out, spent = [], [0, 0]
        try:
            for points in self._points(gid, 0, spent):
                if len(points) > 1:
                    out.append(_quadratic_contour(points))
        finally:
            self.work += spent[0] + spent[1]
        return out

    def _points(self, gid, depth, spent):
        """Contours as lists of ``(x, y, on curve)``; ``spent``: points and components so far."""
        data = self._data(gid)
        if data is None:
            return []
        count = data.unpack(">h", 0)[0]
        if count < 0:
            return self._composite(data, depth, spent)
        return self._simple(data, count, spent) if count else []

    def _simple(self, data, count, spent):
        ends = data.unpack(f">{count}H", 10)
        if any(a >= b for a, b in zip(ends, ends[1:])):
            raise otf._Bad("contour ends do not increase")
        total = ends[-1] + 1
        spent[0] += total
        if spent[0] > MAX_POINTS:
            raise otf._Bad("too many points")
        at = 10 + 2 * count
        at += 2 + data.u16(at)                      # instructions, not executed
        flags = bytearray()
        while len(flags) < total:
            flag = data.u8(at)
            at += 1
            repeat = 1
            if flag & 8:
                repeat += data.u8(at)
                at += 1
            flags += bytes([flag]) * repeat
        if len(flags) > total:
            raise otf._Bad("more flags than points")
        axes = []
        for short, same in ((2, 16), (4, 32)):
            value, values = 0, []
            for flag in flags:
                if flag & short:
                    value += data.u8(at) if flag & same else -data.u8(at)
                    at += 1
                elif not flag & same:
                    value += data.unpack(">h", at)[0]
                    at += 2
                values.append(value)
            axes.append(values)
        points = [(x, y, bool(f & 1)) for x, y, f in zip(*axes, flags)]
        return [points[a:b + 1] for a, b in zip((0, *(e + 1 for e in ends)), ends)]

    @staticmethod
    def _components(data, spent):
        """``(glyph, flags, two arguments, four transform values)`` of each component."""
        at, more = 10, True
        while more:
            spent[1] += 1
            if spent[1] > MAX_COMPONENTS:
                raise otf._Bad("too many components")
            flags, gid = data.unpack(">HH", at)
            at += 4
            words, offsets = flags & 1, flags & 2
            fmt = (">hh" if offsets else ">HH") if words else (">bb" if offsets else ">BB")
            arguments = data.unpack(fmt, at)
            at += 4 if words else 2
            a, b, c, d = 1.0, 0.0, 0.0, 1.0
            if flags & 8:
                a = d = data.unpack(">h", at)[0] / 16384
                at += 2
            elif flags & 0x40:
                a, d = (v / 16384 for v in data.unpack(">hh", at))
                at += 4
            elif flags & 0x80:
                a, b, c, d = (v / 16384 for v in data.unpack(">hhhh", at))
                at += 8
            yield gid, flags, arguments, (a, b, c, d)
            more = flags & 0x20

    def _composite(self, data, depth, spent):
        if depth >= MAX_COMPONENT_DEPTH:
            raise otf._Bad("composite glyphs nested too deeply")
        out = []
        for gid, flags, (first, second), (a, b, c, d) in self._components(data, spent):
            part = [[(a * x + c * y, b * x + d * y, on) for x, y, on in contour]
                    for contour in self._points(gid, depth + 1, spent)]
            if flags & 2:
                dx, dy = first, second
                if flags & 0x1800 == 0x800:         # SCALED_COMPONENT_OFFSET, as FreeType does it
                    dx, dy = dx * math.hypot(a, b), dy * math.hypot(c, d)
            else:                                   # point ``second`` goes onto point ``first``
                there = [p for contour in out for p in contour]
                here = [p for contour in part for p in contour]
                if first >= len(there) or second >= len(here):
                    raise otf._Bad("component attached to a missing point")
                dx, dy = there[first][0] - here[second][0], there[first][1] - here[second][1]
            out += [[(x + dx, y + dy, on) for x, y, on in contour] for contour in part]
        return out


def _quadratic_contour(points):
    """Segments of a closed contour; between two control points lies an implied point."""
    def middle(p, q):
        return ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, True)

    first = next((i for i, p in enumerate(points) if p[2]), None)
    if first is None:
        start, rest = middle(points[-1], points[0]), list(points)
    else:
        start, rest = points[first], points[first + 1:] + points[:first]
    out, control = [("M", *start[:2])], None
    for p in rest + [start]:
        if control is None:
            if p[2]:
                out.append(("L", *p[:2]))
            else:
                control = p
        elif p[2]:
            out.append(("Q", *control[:2], *p[:2]))
            control = None
        else:
            out.append(("Q", *control[:2], *middle(control, p)[:2]))
            control = p
    return out
