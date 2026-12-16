"""Outlines and ink boxes of the glyphs of a CFF font, standard library only.

Evidence tool for the mapping (task 03.02): ``smufl_mapping.py`` uses it to
measure Emmentaler and to draw the comparison sheets. It is not part of the core
and nothing in the core depends on it. Type 2 charstrings are interpreted as in
Adobe Technical Note #5177, without the arithmetic and storage operators, which
the fonts used here do not contain; an unknown operator is an error, not a guess.

The structures around the charstrings are read with ``smufl_core.otf``, whose
bounds checks apply here too.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from smufl_core import otf  # noqa: E402
from smufl_core.safejson import read_bounded  # noqa: E402

MAX_STEPS = 200_000
MAX_SUBR_DEPTH = 10


class OutlineError(Exception):
    """The font cannot be interpreted by this reader."""


class Outlines:
    """Glyphs of one font. Contours are lists of segments in staff spaces.

    A segment is ``("M", x, y)``, ``("L", x, y)`` or ``("C", x1, y1, x2, y2, x, y)``.
    """

    def __init__(self, path):
        data = read_bounded(Path(path), otf.MAX_FONT_BYTES)
        try:
            tables = otf._tables(otf._Reader(data))
            self.units = tables["head"].u16(18)
            cff = tables["CFF "]
            self.names = otf._cff_names(cff)
            _, after = otf._index(cff, cff.u8(2))
            tops, after = otf._index(cff, after)
            _, after = otf._index(cff, after)
            self._global, _ = otf._index(cff, after)
            top = otf._dict(tops[0])
            self._chars, _ = otf._index(cff, top[17][-1])
            self._local = []
            size, offset = top.get(18, [0, 0])
            private = otf._dict(cff.sub(offset, size)) if size else {}
            if 19 in private:
                self._local, _ = otf._index(cff, offset + private[19][-1])
            self.cmap = otf._cmap(tables["cmap"], self.names)
        except (otf._Bad, otf._Unsupported, KeyError) as exc:
            raise OutlineError(f"{Path(path).name}: {exc}") from None
        self._gid = {n: i for i, n in enumerate(self.names)}
        self._cache = {}

    def contours(self, name):
        if name not in self._cache:
            run = _Run(self._global, self._local)
            try:
                run.execute(self._chars[self._gid[name]])
            except (IndexError, otf._Bad) as exc:
                raise OutlineError(f"glyph {name}: {exc}") from None
            k = 4 / self.units
            self._cache[name] = [[(s[0], *(v * k for v in s[1:])) for s in c]
                                 for c in run.contours if len(c) > 1]
        return self._cache[name]

    def ink(self, name):
        """Ink box ``(x0, y0, x1, y1)`` in staff spaces, or ``None`` without ink."""
        return bounds(self.contours(name))


def bounds(contours):
    xs, ys = [], []
    for contour in contours:
        x = y = 0.0
        for seg in contour:
            if seg[0] == "C":
                _, x1, y1, x2, y2, x3, y3 = seg
                xs += _extremes(x, x1, x2, x3)
                ys += _extremes(y, y1, y2, y3)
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


class _Run:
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
            raise OutlineError("subroutines nested too deeply")
        i, end = 0, len(code)
        while i < end and not self.done:
            self.steps += 1
            if self.steps > MAX_STEPS:
                raise OutlineError("charstring too long")
            b = code.u8(i)
            i += 1
            if b >= 32 or b == 28:
                value, i = self.number(code, b, i)
                self.stack.append(value)
                if len(self.stack) > 96:
                    raise OutlineError("operand stack overflow")
            elif b in (19, 20):                     # hintmask, cntrmask
                self.hints += len(self.take()) // 2
                i += (self.hints + 7) // 8
            elif b in (10, 29):                     # callsubr, callgsubr
                subrs = self.subrs[b == 29]
                bias = 107 if len(subrs) < 1240 else 1131 if len(subrs) < 33900 else 32768
                index = self.stack.pop() + bias
                if index != int(index) or not 0 <= index < len(subrs):
                    raise OutlineError("subroutine index out of range")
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
            self.move(self.take(1)[0], 0)
        elif b == 4:                                # vmoveto
            self.move(0, self.take(1)[0])
        elif b == 14:                               # endchar
            if len(self.take(0)) >= 4:
                raise OutlineError("seac accents are not supported")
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
            raise OutlineError(f"charstring operator {b}")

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
        else:
            raise OutlineError(f"charstring operator 12 {b}")
