"""Structured diagnostics shared by every stage of the core.

A diagnostic names the input (``source``), the place inside it (``pointer``, a
JSON Pointer as in RFC 6901) and a stable machine-readable ``code``. Messages are
for people; tests and tools match on ``code``.
"""

from __future__ import annotations

from dataclasses import dataclass

ERROR = "error"
WARNING = "warning"
_SEVERITIES = (ERROR, WARNING)


@dataclass(frozen=True, order=True)
class Diagnostic:
    severity: str
    code: str
    source: str
    pointer: str
    message: str

    def __post_init__(self):
        if self.severity not in _SEVERITIES:
            raise ValueError(f"unknown severity {self.severity!r}")

    def as_dict(self):
        return {"severity": self.severity, "code": self.code, "source": self.source,
                "pointer": self.pointer, "message": self.message}

    def __str__(self):
        where = f"{self.source}:{self.pointer}" if self.pointer else self.source
        return f"{self.severity}: {where}: [{self.code}] {self.message}"


def pointer(*parts) -> str:
    """Build a JSON Pointer from path components (escaping ``~`` and ``/``)."""
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


class Diagnostics:
    """An ordered collection; ``sorted()`` gives a deterministic order for output."""

    def __init__(self):
        self._items: list[Diagnostic] = []

    def add(self, severity, code, source, where, message):
        self._items.append(Diagnostic(severity, code, source, where, message))

    def error(self, code, source, where, message):
        self.add(ERROR, code, source, where, message)

    def warning(self, code, source, where, message):
        self.add(WARNING, code, source, where, message)

    def extend(self, other):
        self._items.extend(other)

    def __iter__(self):
        return iter(self._items)

    def __len__(self):
        return len(self._items)

    @property
    def errors(self):
        return [d for d in self._items if d.severity == ERROR]

    @property
    def warnings(self):
        return [d for d in self._items if d.severity == WARNING]

    def codes(self):
        return [d.code for d in self._items]

    def sorted(self):
        return sorted(self._items, key=lambda d: (d.source, d.pointer, d.code, d.severity, d.message))


class DataError(Exception):
    """Raised when input cannot be used at all; carries the diagnostics that explain why."""

    def __init__(self, diagnostics):
        self.diagnostics = list(diagnostics)
        super().__init__("\n".join(str(d) for d in self.diagnostics))
