"""Bounded JSON loading for untrusted data (stdlib ``json`` only, never eval).

Checks, in this order, so that hostile input is rejected before it costs much:

1. byte size (read at most ``max_bytes + 1`` bytes);
2. strict UTF-8, no BOM;
3. nesting depth, by a linear scan that ignores brackets inside strings
   (``json`` itself is recursive and would raise ``RecursionError``);
4. parsing, with ``NaN``/``Infinity``, non-finite floats (``1e999``) and
   over-long integers rejected;
5. a walk that counts nodes, bounds string lengths and reports duplicate keys
   (``json`` silently keeps the last one) with their JSON Pointer.

Fatal problems raise :class:`DataError`; duplicate keys are returned as error
diagnostics so that the caller can report all of them at once.
"""

from __future__ import annotations

import json
import math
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


def _fatal(source, code, message, where=""):
    return DataError([Diagnostic(ERROR, code, source, where, message)])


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
                             f"string of {len(value)} characters", pointer(*path))
        elif isinstance(value, dict):
            for key, displaced in getattr(value, "duplicates", ()):
                diagnostics.error("duplicate-key", source, pointer(*path, key),
                                  f"key {key!r} appears more than once; the last value would win")
                stack.append((displaced, path + (key,)))   # still checked, limits included
            for key, item in value.items():
                if len(key) > limits.max_string:
                    raise _fatal(source, "string-too-long", "object key too long", pointer(*path))
                stack.append((item, path + (key,)))
        elif isinstance(value, list):
            for index, item in enumerate(value):
                stack.append((item, path + (index,)))


def load(path, source: str | None = None, limits: Limits = DEFAULT_LIMITS):
    """Read a file without reading more than ``limits.max_bytes + 1`` bytes."""
    path = Path(path)
    source = source or path.name
    with path.open("rb") as handle:
        data = handle.read(limits.max_bytes + 1)
    return loads(data, source, limits)
