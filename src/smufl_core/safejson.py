"""Bounded JSON loading for untrusted data (stdlib ``json`` only, never eval).

Checks, in this order, so that hostile input is rejected before it costs much:

1. byte size (read at most ``max_bytes + 1`` bytes);
2. strict UTF-8, no BOM;
3. nesting depth, by a linear scan that ignores brackets inside strings
   (``json`` itself is recursive and would raise ``RecursionError``);
4. parsing, with ``NaN``/``Infinity``, non-finite floats (``1e999``) and
   over-long integers rejected;
5. a walk that counts nodes, bounds string lengths, rejects lone UTF-16
   surrogates in strings and keys (``json`` accepts escapes such as ``"\\ud800"``;
   valid escaped pairs become one supplementary character and are kept) and
   reports duplicate keys (``json`` silently keeps the last one) with their
   JSON Pointer.

Fatal problems raise :class:`DataError`; duplicate keys are returned as error
diagnostics so that the caller can report all of them at once.

:func:`read_bounded` is the one way the core reads an input file: it checks the
size before reading the content and never reads more than the limit (GATE-02).
"""

from __future__ import annotations

import json
import math
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from .diagnostics import DataError, Diagnostic, Diagnostics, ERROR, pointer


@dataclass(frozen=True)
class Limits:
    max_bytes: int = 16 * 1024 * 1024   # ADR-0003, generator side
    max_depth: int = 8                  # ADR-0003
    max_nodes: int = 2_000_000
    max_string: int = 4096
    max_int_digits: int = 20


DEFAULT_LIMITS = Limits()


class _Object(dict):
    """dict that remembers keys seen more than once, and the values they displaced."""

    __slots__ = ("duplicates",)

    def __init__(self, pairs):
        super().__init__()
        self.duplicates = []
        for key, value in pairs:
            if key in self:
                self.duplicates.append((key, self[key]))
            self[key] = value


class _Reject(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _constant(name):
    raise _Reject("non-finite-number", f"{name} is not allowed")


def _make_float(limits):
    def parse(text):
        value = float(text)
        if not math.isfinite(value):
            raise _Reject("non-finite-number", f"number {text[:32]} is not finite")
        return value
    return parse


def _make_int(limits):
    def parse(text):
        if len(text.lstrip("-")) > limits.max_int_digits:
            raise _Reject("number-too-large", f"integer with {len(text)} digits")
        return int(text)
    return parse


def _depth(text: str) -> int:
    depth = deepest = 0
    in_string = escaped = False
    for ch in text:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch in "[{":
            depth += 1
            if depth > deepest:
                deepest = depth
        elif ch in "]}":
            depth -= 1
    return deepest


_SURROGATE = re.compile("[\ud800-\udfff]")


def _printable(part):
    """A pointer component safe to print: lone surrogates become ``\\udXXX`` text."""
    part = str(part)
    return part.encode("utf-8", "backslashreplace").decode("utf-8") if _SURROGATE.search(part) else part


def _fatal(source, code, message, where=""):
    return DataError([Diagnostic(ERROR, code, source, where, message)])


def read_bounded(path, max_bytes: int, source: str | None = None) -> bytes:
    """Read a regular file of at most ``max_bytes``; raise :class:`DataError` otherwise.

    The size is checked with ``stat`` before the file is opened (so that FIFOs and
    devices are never opened) and again with ``fstat`` once open; at most
    ``max_bytes + 1`` bytes are ever read, so a file that grows is caught too.
    """
    path = Path(path)
    source = source or path.name
    try:
        info = os.stat(path)
        if not stat.S_ISREG(info.st_mode):
            raise _fatal(source, "unreadable-file", "not a regular file")
        if info.st_size > max_bytes:
            raise _fatal(source, "file-too-large", f"{info.st_size} bytes, more than {max_bytes}")
        with path.open("rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
                raise _fatal(source, "file-too-large", f"more than {max_bytes} bytes or not a regular file")
            data = handle.read(max_bytes + 1)
    except OSError as exc:
        raise _fatal(source, "unreadable-file", exc.strerror or type(exc).__name__) from None
    if len(data) > max_bytes:
        raise _fatal(source, "file-too-large", f"more than {max_bytes} bytes")
    return data


def loads(data: bytes, source: str, limits: Limits = DEFAULT_LIMITS):
    """Parse ``data``; return ``(value, diagnostics)`` or raise :class:`DataError`."""
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("loads() takes bytes")
    if len(data) > limits.max_bytes:
        raise _fatal(source, "file-too-large", f"more than {limits.max_bytes} bytes")
    if data.startswith(b"\xef\xbb\xbf"):
        raise _fatal(source, "invalid-encoding", "UTF-8 byte order mark is not allowed")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise _fatal(source, "invalid-encoding", f"not UTF-8 at byte {exc.start}") from None
    deepest = _depth(text)
    if deepest > limits.max_depth:
        raise _fatal(source, "too-deep", f"nesting depth {deepest} exceeds {limits.max_depth}")
    try:
        value = json.loads(text, object_pairs_hook=_Object, parse_constant=_constant,
                           parse_float=_make_float(limits), parse_int=_make_int(limits))
    except _Reject as exc:
        raise _fatal(source, exc.code, str(exc)) from None
    except json.JSONDecodeError as exc:
        raise _fatal(source, "invalid-json",
                     f"{exc.msg} at line {exc.lineno} column {exc.colno}") from None
    diagnostics = Diagnostics()
    _walk(value, source, limits, diagnostics)
    return value, diagnostics


def _walk(root, source, limits, diagnostics):
    nodes = 0
    stack = [(root, ())]
    while stack:
        value, path = stack.pop()
        nodes += 1
        if nodes > limits.max_nodes:
            raise _fatal(source, "too-many-nodes", f"more than {limits.max_nodes} values")
        if isinstance(value, str):
            if len(value) > limits.max_string:
                raise _fatal(source, "string-too-long",
                             f"string of {len(value)} characters", _pointer(path))
            if _SURROGATE.search(value):
                raise _fatal(source, "invalid-unicode", "string contains a lone UTF-16 surrogate",
                             _pointer(path))
        elif isinstance(value, dict):
            for key, displaced in getattr(value, "duplicates", ()):
                if _SURROGATE.search(key):
                    raise _fatal(source, "invalid-unicode", "object key contains a lone UTF-16 surrogate",
                                 _pointer(path + (key,)))
                diagnostics.error("duplicate-key", source, pointer(*path, key),
                                  f"key {key!r} appears more than once; the last value would win")
                stack.append((displaced, path + (key,)))   # still checked, limits included
            for key, item in value.items():
                if len(key) > limits.max_string:
                    raise _fatal(source, "string-too-long", "object key too long", _pointer(path))
                if _SURROGATE.search(key):
                    raise _fatal(source, "invalid-unicode", "object key contains a lone UTF-16 surrogate",
                                 _pointer(path + (key,)))
                stack.append((item, path + (key,)))
        elif isinstance(value, list):
            for index, item in enumerate(value):
                stack.append((item, path + (index,)))


def _pointer(path):
    return pointer(*(_printable(p) for p in path))


def load(path, source: str | None = None, limits: Limits = DEFAULT_LIMITS):
    """Read a file with :func:`read_bounded` and parse it with :func:`loads`."""
    path = Path(path)
    source = source or path.name
    return loads(read_bounded(path, limits.max_bytes, source), source, limits)
