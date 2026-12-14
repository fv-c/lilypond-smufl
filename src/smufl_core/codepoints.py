"""Codepoint notation and the SMuFL code-space policy.

SMuFL writes codepoints as ``U+XXXX``. Only the canonical form is accepted:
``U+`` followed by 4–6 upper-case hex digits without superfluous leading zeros,
so that each codepoint has exactly one spelling and string comparison of
codepoints is meaningful.

Code-space policy (SMuFL 1.4, "Recommended characters and optional glyphs"):

* standard (recommended) glyphs: U+E000–U+F3FF, inside the BMP Private Use Area;
* optional, font-specific glyphs: U+F400–U+F8FF;
* ``alternateCodepoint`` points to a regular Unicode character (e.g. Musical
  Symbols U+1D100–U+1D1FF, or U+266D), so it must be an assigned-capable
  scalar value outside every Private Use Area.
"""

from __future__ import annotations

import re

PUA = (0xE000, 0xF8FF)
STANDARD = (0xE000, 0xF3FF)
OPTIONAL = (0xF400, 0xF8FF)
_SUPPLEMENTARY_PUA = ((0xF0000, 0xFFFFD), (0x100000, 0x10FFFD))

_NOTATION = re.compile(r"U\+([0-9A-F]{4,6})")


class CodepointError(ValueError):
    pass


def parse(text) -> int:
    """Parse canonical ``U+XXXX``; raise :class:`CodepointError` otherwise."""
    if not isinstance(text, str):
        raise CodepointError(f"expected a string, got {type(text).__name__}")
    match = _NOTATION.fullmatch(text)
    if not match:
        raise CodepointError(f"{text[:16]!r} is not of the form U+XXXX (upper-case hex)")
    value = int(match.group(1), 16)
    if format_(value) != text:
        raise CodepointError(f"{text!r} is not canonical (expected {format_(value)!r})")
    if value > 0x10FFFF:
        raise CodepointError(f"{text} is beyond U+10FFFF")
    if 0xD800 <= value <= 0xDFFF:
        raise CodepointError(f"{text} is a surrogate, not a character")
    return value


def format_(value: int) -> str:
    return f"U+{value:04X}"


def within(value: int, span) -> bool:
    return span[0] <= value <= span[1]


def is_private_use(value: int) -> bool:
    return within(value, PUA) or any(within(value, s) for s in _SUPPLEMENTARY_PUA)


def check_alternate(value: int) -> str | None:
    """Return why ``value`` is not acceptable as an alternate codepoint, or None."""
    if is_private_use(value):
        return "alternate codepoint must not be in a Private Use Area"
    if value < 0x20 or 0x7F <= value <= 0x9F:
        return "alternate codepoint must not be a control character"
    if (value & 0xFFFE) == 0xFFFE or 0xFDD0 <= value <= 0xFDEF:
        return "alternate codepoint must not be a noncharacter"
    return None
