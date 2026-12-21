"""Restricted S-expressions: the grammar of SMuFL profiles and of their schema (GATE-04).

The same grammar, the same limits and the same errors, at the same offsets, are implemented
in Scheme by ``adapter/ly/smufl/profile.scm``; the hostile corpus in ``corpus/hostile/profile``
checks that the two agree. The specification is in
``docs/implementation/contract/gate-04-profilo.md``.

Grammar (bytes, not characters: anything outside printable ASCII is an error)::

    datum    = list | string | number | symbol
    list     = "(" { space | comment | datum } ")"
    string   = '"' { printable ASCII except '"' and backslash } '"'     no escapes
    number   = ["-"] ("0" | [1-9][0-9]*) ["." [0-9]* [1-9]]                canonical only, not "-0"
    symbol   = [A-Za-z0-9] [A-Za-z0-9-]*                                   not a number
    space    = " " | line feed
    comment  = ";" { printable ASCII } (line feed | end)

There is nothing else: no ``#``, quote, quasiquote, vector, character, escape, exponent,
rational, keyword, bracket, tab or carriage return. A file is one datum.

Limits are checked while reading, before a value is built: bytes, depth, nodes (lists and
atoms), elements of one list, length of strings and of atoms, digits of numbers. The first
problem in file order is the error; its offset is the byte where the offending token, or the
offending byte, starts.
"""

from __future__ import annotations

from dataclasses import dataclass

from .diagnostics import DataError, Diagnostic, ERROR


class Symbol(str):
    """A symbol, distinct from a string with the same text."""
    __slots__ = ()

    def __repr__(self):
        return f"Symbol({str.__repr__(self)})"


@dataclass(frozen=True)
class Limits:
    bytes: int = 4 * 1024 * 1024
    depth: int = 8
    nodes: int = 262_144
    list_length: int = 4096
    string_length: int = 256
    symbol_length: int = 64          # every atom: symbols and numbers
    integer_digits: int = 9
    fraction_digits: int = 4

    @classmethod
    def from_schema(cls, table: dict) -> "Limits":
        return cls(**{k.replace("-", "_"): v for k, v in table.items()})


# The schema itself is read with these, identical in profile.scm.
SCHEMA_LIMITS = Limits(bytes=65536, depth=8, nodes=4096, list_length=256, string_length=256,
                       symbol_length=64, integer_digits=9, fraction_digits=4)

_SPACE = b" \n"
_DELIMITERS = frozenset(b' \n()";')
_ATOM = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.-")
_NUMERIC = frozenset(b"0123456789.-")
_ALNUM = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789")


class ReadError(Exception):
    """A rejected file: ``code`` and the byte ``offset`` where the problem starts."""

    def __init__(self, code: str, offset: int, message: str = ""):
        super().__init__(code, offset, message)
        self.code, self.offset, self.message = code, offset, message

    def diagnostic(self, source) -> Diagnostic:
        return Diagnostic(ERROR, self.code, source, f"@{self.offset}", self.message or self.code)


def _printable(byte):
    return 0x20 <= byte <= 0x7E


def number(token: bytes, limits: Limits):
    """The value of a numeric token, or ``None`` if it is not canonical or too long."""
    text = token.decode("ascii")
    negative = text.startswith("-")
    body = text[1:] if negative else text
    whole, dot, fraction = body.partition(".")
    if not whole.isdigit() or not whole.isascii() or len(whole) > limits.integer_digits:
        return None
    if len(whole) > 1 and whole[0] == "0":
        return None
    if dot:
        if not fraction or not fraction.isdigit() or fraction[-1] == "0" \
                or len(fraction) > limits.fraction_digits:
            return None
        return float(text)
    if negative and whole == "0":
        return None
    return int(text)


def read(data: bytes, limits: Limits = Limits()):
    """The one datum in ``data``; :class:`ReadError` at the first problem."""
    if len(data) > limits.bytes:
        raise ReadError("file-too-large", limits.bytes, f"more than {limits.bytes} bytes")
    stack = []                       # open lists, innermost last
    done, result, nodes, i, n = False, None, 0, 0, len(data)

    def node(at, is_list=False):
        nonlocal nodes
        if not stack and done:
            raise ReadError("trailing-data", at, "more than one datum")
        if stack and len(stack[-1]) >= limits.list_length:
            raise ReadError("list-too-long", at, f"more than {limits.list_length} elements")
        nodes += 1
        if nodes > limits.nodes:
            raise ReadError("too-many-nodes", at, f"more than {limits.nodes} values")
        if is_list and len(stack) + 1 > limits.depth:
            raise ReadError("too-deep", at, f"more than {limits.depth} nested lists")

    def finish(value):
        nonlocal done, result
        if stack:
            stack[-1].append(value)
        else:
            done, result = True, value

    while i < n:
        c = data[i]
        if c in _SPACE:
            i += 1
        elif c == 0x3B:                                  # ; comment
            i += 1
            while i < n and data[i] != 0x0A:
                if not _printable(data[i]):
                    raise ReadError("bad-character", i, f"byte {data[i]} in a comment")
                i += 1
        elif c == 0x28:                                  # (
            node(i, True)
            stack.append([])
            i += 1
        elif c == 0x29:                                  # )
            if not stack:
                raise ReadError("unbalanced", i, "closing parenthesis without an opening one")
            finish(stack.pop())
            i += 1
        elif c == 0x22:                                  # "
            node(i)
            start, j = i, i + 1
            while True:
                if j >= n:
                    raise ReadError("unterminated", start, "string not closed")
                b = data[j]
                if b == 0x22:
                    break
                if not _printable(b) or b == 0x5C:
                    raise ReadError("bad-character", j, f"byte {b} in a string")
                if j - start > limits.string_length:
                    raise ReadError("string-too-long", start,
                                    f"more than {limits.string_length} characters")
                j += 1
            finish(data[start + 1:j].decode("ascii"))
            i = j + 1
        elif c in _ATOM:
            node(i)
            start, j = i, i
            while j < n and data[j] in _ATOM:
                j += 1
                if j - start > limits.symbol_length:
                    raise ReadError("token-too-long", start,
                                    f"more than {limits.symbol_length} characters")
            token = data[start:j]
            if all(b in _NUMERIC for b in token):
                value = number(token, limits)
                if value is None:
                    raise ReadError("bad-number", start, f"{token.decode()!r} is not a canonical number")
            elif token[0] not in _ALNUM or 0x2E in token:
                raise ReadError("bad-token", start, f"{token.decode()!r} is neither a number nor a symbol")
            else:
                value = Symbol(token.decode("ascii"))
            finish(value)
            i = j
        else:
            raise ReadError("bad-character", i, f"byte {c}")
    if stack:
        raise ReadError("unterminated", n, "list not closed")
    if not done:
        raise ReadError("empty", n, "no datum")
    return result


def read_file(path, limits: Limits = Limits()):
    """Read at most ``limits.bytes`` + 1 bytes of ``path`` and parse them."""
    with open(path, "rb") as handle:
        data = handle.read(limits.bytes + 1)
    return read(data, limits)


# --------------------------------------------------------------------------- writing

def format_number(value) -> str:
    """Canonical text of a number: integers as they are, reals with at most 4 decimals."""
    if isinstance(value, bool):
        raise TypeError("a boolean is not a number")
    if isinstance(value, int):
        return str(value)
    text = ("%.4f" % value).rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def atom(value) -> str:
    if isinstance(value, Symbol):
        return str(value)
    if isinstance(value, str):
        if any(not _printable(ord(ch)) or ch in '"\\' for ch in value):
            raise ValueError(f"{value!r} cannot be written as a profile string")
        return f'"{value}"'
    return format_number(value)


def write(value) -> str:
    """One line, canonical: atoms separated by one space."""
    if isinstance(value, list):
        return "(" + " ".join(write(v) for v in value) + ")"
    return atom(value)


def error(code, source, message, where="") -> DataError:
    return DataError([Diagnostic(ERROR, code, source, where, message)])
