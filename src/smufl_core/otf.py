"""Minimal, bounded reader for OpenType fonts with CFF outlines.

Reads only what the glyph inventory needs: the table directory, glyph names from
the CFF ``charset``, the Unicode ``cmap`` (formats 4 and 12) and the GSUB
single (type 1) and ligature (type 4) substitutions, also behind extension
lookups (type 7). Nothing is rendered, nothing is evaluated.

Fonts are untrusted input: every offset and count is checked against the data
before it is used, the file size is bounded, and a malformed font raises
:class:`~smufl_core.diagnostics.DataError` with code ``invalid-font`` (or
``unsupported-font``) instead of an arbitrary exception. Standard library only.
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field

from .diagnostics import DataError, Diagnostic, ERROR, WARNING
from .safejson import read_bounded

MAX_FONT_BYTES = 32 * 1024 * 1024
MAX_GLYPHS = 65535
MAX_TABLES = 256
MAX_NAME_LENGTH = 255
MAX_CMAP_ENTRIES = 0x40000      # codepoints one cmap subtable may spell out
MAX_COVERAGE = MAX_GLYPHS + 1   # glyph ids one GSUB coverage table may list
MAX_GSUB_RULES = 0x40000        # substitutions of a whole font; BravuraText 1.393 has 15 936
MAX_LIGATURE_COMPONENTS = 64

# Adobe Technical Note #5176 (The Compact Font Format Specification), Appendix A:
# the 391 standard strings, SID 0-390.
CFF_STANDARD_STRINGS = tuple("""
.notdef space exclam quotedbl numbersign dollar percent ampersand quoteright parenleft
parenright asterisk plus comma hyphen period slash zero one two three four five six
seven eight nine colon semicolon less equal greater question at A B C D E F G H I J K L
M N O P Q R S T U V W X Y Z bracketleft backslash bracketright asciicircum underscore
quoteleft a b c d e f g h i j k l m n o p q r s t u v w x y z braceleft bar braceright
asciitilde exclamdown cent sterling fraction yen florin section currency quotesingle
quotedblleft guillemotleft guilsinglleft guilsinglright fi fl endash dagger daggerdbl
periodcentered paragraph bullet quotesinglbase quotedblbase quotedblright guillemotright
ellipsis perthousand questiondown grave acute circumflex tilde macron breve dotaccent
dieresis ring cedilla hungarumlaut ogonek caron emdash AE ordfeminine Lslash Oslash OE
ordmasculine ae dotlessi lslash oslash oe germandbls onesuperior logicalnot mu trademark
Eth onehalf plusminus Thorn onequarter divide brokenbar degree thorn threequarters
twosuperior registered minus eth multiply threesuperior copyright Aacute Acircumflex
Adieresis Agrave Aring Atilde Ccedilla Eacute Ecircumflex Edieresis Egrave Iacute
Icircumflex Idieresis Igrave Ntilde Oacute Ocircumflex Odieresis Ograve Otilde Scaron
Uacute Ucircumflex Udieresis Ugrave Yacute Ydieresis Zcaron aacute acircumflex adieresis
agrave aring atilde ccedilla eacute ecircumflex edieresis egrave iacute icircumflex
idieresis igrave ntilde oacute ocircumflex odieresis ograve otilde scaron uacute
ucircumflex udieresis ugrave yacute ydieresis zcaron exclamsmall Hungarumlautsmall
dollaroldstyle dollarsuperior ampersandsmall Acutesmall parenleftsuperior
parenrightsuperior twodotenleader onedotenleader zerooldstyle oneoldstyle twooldstyle
threeoldstyle fouroldstyle fiveoldstyle sixoldstyle sevenoldstyle eightoldstyle
nineoldstyle commasuperior threequartersemdash periodsuperior questionsmall asuperior
bsuperior centsuperior dsuperior esuperior isuperior lsuperior msuperior nsuperior
osuperior rsuperior ssuperior tsuperior ff ffi ffl parenleftinferior parenrightinferior
Circumflexsmall hyphensuperior Gravesmall Asmall Bsmall Csmall Dsmall Esmall Fsmall
Gsmall Hsmall Ismall Jsmall Ksmall Lsmall Msmall Nsmall Osmall Psmall Qsmall Rsmall
Ssmall Tsmall Usmall Vsmall Wsmall Xsmall Ysmall Zsmall colonmonetary onefitted rupiah
Tildesmall exclamdownsmall centoldstyle Lslashsmall Scaronsmall Zcaronsmall
Dieresissmall Brevesmall Caronsmall Dotaccentsmall Macronsmall figuredash hypheninferior
Ogoneksmall Ringsmall Cedillasmall questiondownsmall oneeighth threeeighths fiveeighths
seveneighths onethird twothirds zerosuperior foursuperior fivesuperior sixsuperior
sevensuperior eightsuperior ninesuperior zeroinferior oneinferior twoinferior
threeinferior fourinferior fiveinferior sixinferior seveninferior eightinferior
nineinferior centinferior dollarinferior periodinferior commainferior Agravesmall
Aacutesmall Acircumflexsmall Atildesmall Adieresissmall Aringsmall AEsmall Ccedillasmall
Egravesmall Eacutesmall Ecircumflexsmall Edieresissmall Igravesmall Iacutesmall
Icircumflexsmall Idieresissmall Ethsmall Ntildesmall Ogravesmall Oacutesmall
Ocircumflexsmall Otildesmall Odieresissmall OEsmall Oslashsmall Ugravesmall Uacutesmall
Ucircumflexsmall Udieresissmall Yacutesmall Thornsmall Ydieresissmall 001.000 001.001
001.002 001.003 Black Bold Book Light Medium Regular Roman Semibold
""".split())
assert len(CFF_STANDARD_STRINGS) == 391


@dataclass(frozen=True)
class Substitution:
    """One GSUB rule: ``inputs`` (glyph names, in order) become ``output``."""
    feature: str
    lookup: int
    kind: str  # "single" | "ligature"
    inputs: tuple
    output: str


@dataclass
class Font:
    source: str
    tables: tuple
    glyph_names: tuple            # by glyph id
    cmap: dict                    # codepoint -> glyph name
    substitutions: tuple          # Substitution, deterministic order
    features: tuple               # GSUB feature tags present, sorted
    warnings: list = field(default_factory=list)

    @property
    def names(self):
        return set(self.glyph_names)


class _Bad(Exception):
    pass


def _fail(source, code, message):
    return DataError([Diagnostic(ERROR, code, source, "", message)])


class _Reader:
    def __init__(self, data: bytes, base: int = 0, end: int | None = None):
        self.data = data
        self.base = base
        self.end = len(data) if end is None else end

    def sub(self, offset, length=None):
        start = self.base + offset
        end = self.end if length is None else start + length
        if offset < 0 or start > self.end or end > self.end or end < start:
            raise _Bad(f"range {offset}+{length} outside its table")
        return _Reader(self.data, start, end)

    def unpack(self, fmt, offset):
        size = struct.calcsize(fmt)
        start = self.base + offset
        if offset < 0 or start + size > self.end:
            raise _Bad(f"read of {size} bytes at {offset} outside its table")
        return struct.unpack_from(fmt, self.data, start)

    def u8(self, offset):
        return self.unpack(">B", offset)[0]

    def u16(self, offset):
        return self.unpack(">H", offset)[0]

    def u32(self, offset):
        return self.unpack(">I", offset)[0]

    def bytes(self, offset, length):
        start = self.base + offset
        if offset < 0 or length < 0 or start + length > self.end:
            raise _Bad("byte range outside its table")
        return self.data[start:start + length]

    def __len__(self):
        return self.end - self.base


# --- sfnt -------------------------------------------------------------------

NOT_SINGLE_FONTS = {            # first four bytes -> why the file is refused
    0x74746366: "font collections are not supported",                           # 'ttcf'
    0x774F4646: "WOFF web fonts are not supported",                             # 'wOFF'
    0x774F4632: "WOFF2 web fonts are not supported",                            # 'wOF2'
    0x74797031: "PostScript Type 1 fonts are not supported",                    # 'typ1'
    0x25215053: "PostScript Type 1 fonts are not supported",                    # '%!PS'
}


def _tables(r: _Reader):
    version = r.u32(0)
    if version in NOT_SINGLE_FONTS:
        raise _Unsupported(NOT_SINGLE_FONTS[version])
    if version not in (0x4F54544F, 0x00010000, 0x74727565):  # 'OTTO', 1.0, 'true'
        raise _Bad("not an OpenType font")
    count = r.u16(4)
    if count > MAX_TABLES:
        raise _Bad(f"{count} tables")
    tables = {}
    for i in range(count):
        tag, _checksum, offset, length = r.unpack(">4sIII", 12 + 16 * i)
        try:
            name = tag.decode("ascii")
        except UnicodeDecodeError:
            raise _Bad("table tag is not ASCII") from None
        if name in tables:
            raise _Bad(f"duplicate table {name!r}")
        tables[name] = r.sub(offset, length)
    return tables


class _Unsupported(Exception):
    pass


# --- CFF --------------------------------------------------------------------

def _index(r: _Reader, offset):
    """Return (list of item readers, offset after the INDEX)."""
    count = r.u16(offset)
    if count == 0:
        return [], offset + 2
    off_size = r.u8(offset + 2)
    if not 1 <= off_size <= 4:
        raise _Bad(f"INDEX offSize {off_size}")
    if count > MAX_GLYPHS + 1:
        raise _Bad(f"INDEX with {count} items")
    offsets_at = offset + 3
    data_at = offsets_at + (count + 1) * off_size - 1

    def off(i):
        raw = r.bytes(offsets_at + i * off_size, off_size)
        return int.from_bytes(raw, "big")

    items = []
    previous = off(0)
    if previous != 1:
        raise _Bad("INDEX does not start at offset 1")
    for i in range(1, count + 1):
        current = off(i)
        if current < previous:
            raise _Bad("INDEX offsets decrease")
        items.append(r.sub(data_at + previous, current - previous))
        previous = current
    return items, data_at + previous


_NIBBLES = "0123456789.EE -"     # 0xb is "E", 0xc "E-", 0xd is reserved, 0xe is "-"


def _real(r: _Reader, i):
    """A DICT real number, as nibbles up to 0xf; return (value, offset after it)."""
    text = ""
    while True:
        byte = r.u8(i)
        i += 1
        for nibble in (byte >> 4, byte & 0xF):
            if nibble == 0xF:
                try:
                    value = float(text)
                except ValueError:
                    raise _Bad(f"invalid real number {text[:20]!r} in a DICT") from None
                if not math.isfinite(value):
                    raise _Bad("real number out of range in a DICT")
                return value, i
            text += "E-" if nibble == 0xC else _NIBBLES[nibble]
        if len(text) > 64:
            raise _Bad("real number too long in a DICT")


def _dict(r: _Reader):
    """Parse a CFF DICT into {operator: [operands]}; operator 12 x becomes 1200 + x."""
    result = {}
    operands = []
    i = 0
    n = len(r)
    while i < n:
        b0 = r.u8(i)
        if b0 <= 21:
            op = b0
            i += 1
            if b0 == 12:
                op = 1200 + r.u8(i)
                i += 1
            result[op] = operands
            operands = []
        elif b0 == 28:
            operands.append(r.unpack(">h", i + 1)[0])
            i += 3
        elif b0 == 29:
            operands.append(r.unpack(">i", i + 1)[0])
            i += 5
        elif b0 == 30:
            value, i = _real(r, i + 1)
            operands.append(value)
        elif 32 <= b0 <= 246:
            operands.append(b0 - 139)
            i += 1
        elif 247 <= b0 <= 250:
            operands.append((b0 - 247) * 256 + r.u8(i + 1) + 108)
            i += 2
        elif 251 <= b0 <= 254:
            operands.append(-(b0 - 251) * 256 - r.u8(i + 1) - 108)
            i += 2
        else:
            raise _Bad(f"reserved DICT byte {b0}")
        if len(operands) > 48:
            raise _Bad("too many DICT operands")
    return result


def _int_operand(top, op, what, default=None):
    values = top.get(op, default)
    if not values or not all(isinstance(v, int) for v in values) or values[-1] < 0:
        raise _Bad(f"missing or invalid {what}")
    return values[-1]


def _cff_names(cff: _Reader):
    major, _minor, hdr_size = cff.unpack(">BBB", 0)
    if major != 1:
        raise _Unsupported(f"CFF major version {major}")
    _names, after = _index(cff, hdr_size)
    top_dicts, after = _index(cff, after)
    strings, _after = _index(cff, after)
    if len(top_dicts) != 1:
        raise _Unsupported(f"{len(top_dicts)} fonts in the CFF table")
    top = _dict(top_dicts[0])
    if 1230 in top:  # ROS
        raise _Unsupported("CID-keyed CFF fonts have no glyph names")
    charstrings, _ = _index(cff, _int_operand(top, 17, "CharStrings offset"))
    count = len(charstrings)
    if not 1 <= count <= MAX_GLYPHS:
        raise _Bad(f"{count} glyphs")
    charset = _int_operand(top, 15, "charset", [0])

    def sid_name(sid):
        if sid < len(CFF_STANDARD_STRINGS):
            return CFF_STANDARD_STRINGS[sid]
        index = sid - len(CFF_STANDARD_STRINGS)
        if index >= len(strings):
            raise _Bad(f"string id {sid} outside the String INDEX")
        raw = strings[index].bytes(0, len(strings[index]))
        if not raw or len(raw) > MAX_NAME_LENGTH or any(c < 0x21 or c > 0x7E for c in raw):
            raise _Bad(f"glyph name for string id {sid} is not printable ASCII")
        return raw.decode("ascii")

    sids = [0]
    if charset == 0:
        sids = list(range(count))
    elif charset in (1, 2):
        raise _Unsupported("predefined Expert charsets are not supported")
    else:
        fmt = cff.u8(charset)
        pos = charset + 1
        if fmt == 0:
            for _ in range(count - 1):
                sids.append(cff.u16(pos))
                pos += 2
        elif fmt in (1, 2):
            while len(sids) < count:
                first = cff.u16(pos)
                left = cff.u8(pos + 2) if fmt == 1 else cff.u16(pos + 2)
                pos += 3 if fmt == 1 else 4
                for k in range(left + 1):
                    if len(sids) == count:
                        raise _Bad("charset range runs past the glyph count")
                    sids.append(first + k)
        else:
            raise _Bad(f"charset format {fmt}")
    names = tuple(sid_name(s) for s in sids)
    if len(set(names)) != len(names):
        raise _Bad("duplicate glyph names in the charset")
    return names


# --- cmap -------------------------------------------------------------------

CMAP_ORDER = ((3, 10), (0, 6), (0, 4), (3, 1), (0, 3), (0, 2), (0, 1), (0, 0))  # (platform, encoding)


def _cmap(r: _Reader, names):
    return {cp: names[gid] for cp, gid in (_cmap_gids(r, len(names)) or {}).items()}


def _cmap_gids(r: _Reader, glyph_count):
    """Codepoint -> glyph id of the best Unicode subtable; ``None`` if there is none.

    Subtables can differ (Chalkduster maps 766 or 621 codepoints), so the order matters: the
    full repertoire first, then Windows before Unicode, as fontTools and HarfBuzz choose.
    """
    count = r.u16(2)
    chosen = []
    for i in range(count):
        platform, encoding, offset = r.unpack(">HHI", 4 + 8 * i)
        sub = r.sub(offset)
        fmt = sub.u16(0)
        if (platform, encoding) in CMAP_ORDER and fmt in (4, 12):
            chosen.append((CMAP_ORDER.index((platform, encoding)), i, fmt, sub))
    if not chosen:
        return None
    _rank, _i, fmt, sub = min(chosen, key=lambda c: c[:2])
    mapping = _cmap12(sub) if fmt == 12 else _cmap4(sub)
    result = {}
    for cp, gid in mapping.items():
        if gid == 0:
            continue
        if gid >= glyph_count:
            raise _Bad(f"cmap maps U+{cp:04X} to glyph id {gid}, beyond the glyph count")
        result[cp] = gid
    return result


def _cmap4(r: _Reader):
    segs = r.u16(6) // 2
    ends = 14
    starts = ends + 2 * segs + 2
    deltas = starts + 2 * segs
    ranges = deltas + 2 * segs
    out = {}
    spelled = 0
    for s in range(segs):
        end, start = r.u16(ends + 2 * s), r.u16(starts + 2 * s)
        delta, rng = r.u16(deltas + 2 * s), r.u16(ranges + 2 * s)
        if start > end or start == 0xFFFF:
            continue
        spelled += end - start + 1          # overlapping segments would cost 2^31 steps
        if spelled > MAX_CMAP_ENTRIES:
            raise _Bad("cmap segments overlap too much")
        for cp in range(start, end + 1):
            if rng == 0:
                gid = (cp + delta) & 0xFFFF
            else:
                at = ranges + 2 * s + rng + 2 * (cp - start)
                gid = r.u16(at)
                if gid:
                    gid = (gid + delta) & 0xFFFF
            out[cp] = gid
    return out


def _cmap12(r: _Reader):
    groups = r.u32(12)
    if groups > MAX_GLYPHS * 4:
        raise _Bad(f"{groups} cmap groups")
    out = {}
    spelled = 0
    for g in range(groups):
        start, end, gid = r.unpack(">III", 16 + 12 * g)
        if start > end or end > 0x10FFFF or end - start > MAX_GLYPHS:
            raise _Bad("invalid cmap group")
        spelled += end - start + 1
        if spelled > MAX_CMAP_ENTRIES:
            raise _Bad(f"cmap groups spell out more than {MAX_CMAP_ENTRIES} codepoints")
        for k in range(end - start + 1):
            out[start + k] = gid + k
    return out


# --- GSUB -------------------------------------------------------------------

def _coverage(r: _Reader):
    fmt = r.u16(0)
    if fmt == 1:
        return [r.u16(4 + 2 * i) for i in range(r.u16(2))]
    if fmt == 2:
        glyphs = []
        for i in range(r.u16(2)):
            start, end, _index_ = r.unpack(">HHH", 4 + 6 * i)
            if end < start or end - start > MAX_GLYPHS:
                raise _Bad("invalid coverage range")
            glyphs.extend(range(start, end + 1))
            if len(glyphs) > MAX_COVERAGE:
                raise _Bad(f"coverage of more than {MAX_COVERAGE} glyphs")
        return glyphs
    raise _Bad(f"coverage format {fmt}")


def _gsub(r: _Reader, names, warnings, source):
    major = r.u16(0)
    if major != 1:
        raise _Unsupported(f"GSUB major version {major}")
    features_at, lookups_at = r.u16(6), r.u16(8)
    flist, llist = r.sub(features_at), r.sub(lookups_at)

    def name(gid):
        if gid >= len(names):
            raise _Bad(f"GSUB refers to glyph id {gid}, beyond the glyph count")
        return names[gid]

    features = []
    for i in range(flist.u16(0)):
        tag, offset = flist.unpack(">4sH", 2 + 6 * i)
        if any(c < 0x20 or c > 0x7E for c in tag):
            warnings.append(Diagnostic(WARNING, "invalid-feature-tag", source,
                                       f"/GSUB/feature/{i}", f"feature tag {tag!r} skipped"))
            continue
        feature = flist.sub(offset)
        lookups = [feature.u16(4 + 2 * k) for k in range(feature.u16(2))]
        features.append((tag.decode("ascii"), lookups))

    lookup_count = llist.u16(0)
    rules = []

    def add(rule):
        # Features may share lookups and lookups subtables: a small file could ask for
        # billions of rules (task 04.03).
        if len(rules) >= MAX_GSUB_RULES:
            raise _Bad(f"more than {MAX_GSUB_RULES} substitutions")
        rules.append(rule)
    for tag, indices in features:
        for index in indices:
            if index >= lookup_count:
                raise _Bad(f"feature {tag!r} refers to lookup {index}, of {lookup_count}")
            lookup = llist.sub(llist.u16(2 + 2 * index))
            kind = lookup.u16(0)
            for k in range(lookup.u16(4)):
                table = lookup.sub(lookup.u16(6 + 2 * k))
                actual = kind
                if kind == 7:
                    actual = table.u16(2)
                    table = table.sub(table.u32(4))
                if actual == 1:
                    fmt = table.u16(0)
                    covered = _coverage(table.sub(table.u16(2)))
                    for n, gid in enumerate(covered):
                        if fmt == 1:
                            out = (gid + table.unpack(">h", 4)[0]) & 0xFFFF
                        elif fmt == 2:
                            if n >= table.u16(4):
                                raise _Bad("single substitution shorter than its coverage")
                            out = table.u16(6 + 2 * n)
                        else:
                            raise _Bad(f"single substitution format {fmt}")
                        add(Substitution(tag, index, "single", (name(gid),), name(out)))
                elif actual == 4:
                    if table.u16(0) != 1:
                        raise _Bad(f"ligature substitution format {table.u16(0)}")
                    covered = _coverage(table.sub(table.u16(2)))
                    if table.u16(4) != len(covered):
                        raise _Bad("ligature set count differs from its coverage")
                    for n, gid in enumerate(covered):
                        ligset = table.sub(table.u16(6 + 2 * n))
                        for m in range(ligset.u16(0)):
                            lig = ligset.sub(ligset.u16(2 + 2 * m))
                            if lig.u16(2) > MAX_LIGATURE_COMPONENTS:
                                raise _Bad(f"ligature of {lig.u16(2)} components")
                            parts = [name(gid)] + [name(lig.u16(4 + 2 * c))
                                                   for c in range(max(lig.u16(2) - 1, 0))]
                            add(Substitution(tag, index, "ligature", tuple(parts), name(lig.u16(0))))
                else:
                    warnings.append(Diagnostic(WARNING, "unsupported-lookup", source,
                                               f"/GSUB/lookup/{index}",
                                               f"GSUB lookup type {actual} not read"))
    rules.sort(key=lambda s: (s.feature, s.lookup, s.inputs, s.output))
    return tuple(sorted({t for t, _ in features})), tuple(rules)


# --- entry points -----------------------------------------------------------

def parse(data: bytes, source: str) -> Font:
    """Parse an OpenType/CFF font from bytes; raise DataError if it cannot be used."""
    if len(data) > MAX_FONT_BYTES:
        raise _fail(source, "file-too-large", f"more than {MAX_FONT_BYTES} bytes")
    try:
        tables = _tables(_Reader(data))
        if "CFF " not in tables:
            raise _Unsupported("no CFF table (only CFF-flavoured OpenType is read)")
        names = _cff_names(tables["CFF "])
        cmap = _cmap(tables["cmap"], names) if "cmap" in tables else {}
        warnings = []
        features, rules = (_gsub(tables["GSUB"], names, warnings, source)
                           if "GSUB" in tables else ((), ()))
    except _Unsupported as exc:
        raise _fail(source, "unsupported-font", str(exc)) from None
    except (_Bad, struct.error, RecursionError) as exc:
        raise _fail(source, "invalid-font", str(exc) or type(exc).__name__) from None
    return Font(source, tuple(sorted(tables)), names, cmap, rules, features, warnings)


def read(path, source: str | None = None) -> Font:
    """Read and parse a font file (bounded read, regular files only)."""
    data = read_bounded(path, MAX_FONT_BYTES, source)
    return parse(data, source or str(path))
