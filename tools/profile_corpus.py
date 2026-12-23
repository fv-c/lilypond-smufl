#!/usr/bin/env python3
"""Profiles read by the core and by LilyPond, compared (GATE-04).

  profile_corpus.py check [--lilypond]       hostile corpus: expected verdicts, Python and Scheme
  profile_corpus.py compare FILE... [--lilypond]   verdicts and data of any files, side by side
  profile_corpus.py bench FILE...            time of the Scheme reader on each file

The corpus is ``corpus/hostile/profile``: small cases as files, listed with their expected
verdict in ``expected.json``, and large cases built by :func:`large_cases` (up to the limits,
and beyond), which are not versioned. A verdict is ``ok`` or ``CODE WHERE``, as
``smufl_core.profile.check`` gives it; for a valid file the data are compared through
:func:`dump`, a flat text in which a real is its value times 10 000, rounded.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import baseline  # noqa: E402
from smufl_core import profile, sexpr  # noqa: E402

CORPUS = ROOT / "corpus" / "hostile" / "profile"
EXPECTED = CORPUS / "expected.json"
SCHEME = ROOT / "adapter" / "ly" / "smufl" / "profile.scm"
VERSIONS = ("2.26.0", "2.27.6")
# The reader must not depend on the locale: text ports would decode UTF-8 (and drop a BOM) in
# the second one, which is what users usually have.
LOCALES = ("C", "en_US.UTF-8")

DRIVER = r"""\version "2.24.0"
#(load %(scheme)s)
#(define schema (smufl-profile:load-schema %(schema)s))
#(define (dump x port)
   (cond ((pair? x)
          (display "(" port)
          (let loop ((xs x) (first #t))
            (if (pair? xs)
                (begin (if (not first) (display " " port)) (dump (car xs) port) (loop (cdr xs) #f))))
          (display ")" port))
         ((null? x) (display "()" port))
         ((symbol? x) (display (symbol->string x) port))
         ((string? x) (display "\"" port) (display x port) (display "\"" port))
         ((exact-integer? x) (display "i" port) (display x port))
         (else (display "r" port) (display (inexact->exact (round (* x 10000))) port))))
#(call-with-output-file %(out)s
   (lambda (port)
     (for-each
      (lambda (path)
        (gc)
        (let* ((heap0 (assq-ref (gc-stats) 'heap-size))
               (t0 (get-internal-real-time))
               (found (smufl-profile:load path schema))
               (ms (/ (- (get-internal-real-time) t0) (/ internal-time-units-per-second 1000.0)))
               (heap (- (assq-ref (gc-stats) 'heap-size) heap0)))
          (display (basename path) port)
          (display "\t" port)
          (display ms port)
          (display "\t" port)
          (display (quotient heap 1024) port)
          (display "\t" port)
          (if (eq? (car found) 'ok)
              (begin (display "ok\t" port) (dump (cdr found) port))
              (begin (display (cadr found) port) (display "\t" port) (display (caddr found) port)))
          (newline port)))
      (list %(files)s))))
"""


def scheme_string(text):
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def dump(value) -> str:
    if isinstance(value, list):
        return "(" + " ".join(dump(v) for v in value) + ")"
    if isinstance(value, sexpr.Symbol):
        return str(value)
    if isinstance(value, str):
        return f'"{value}"'
    if isinstance(value, int):
        return f"i{value}"
    return f"r{round(value * 10000)}"


def python_verdict(path, schema) -> tuple:
    """``("ok", dump)`` or ``(code, where)``, as the Scheme driver writes them."""
    data = Path(path).read_bytes()[:schema.limits.bytes + 1]
    found = profile.check(data, schema)
    if found is None:
        return "ok", dump(sexpr.read(data, schema.limits))
    return found[0], str(found[1])


class Unavailable(Exception):
    pass


def scheme_verdicts(paths, version, locale="C", schema=profile.SCHEMA) -> dict:
    """name -> (verdict, detail, milliseconds, KiB of heap growth), read by LilyPond ``version``
    with the schema file ``schema``."""
    binary = baseline.binary(version)
    if not binary.exists():
        raise Unavailable(str(binary))
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "verdicts.txt"
        source = Path(tmp) / "driver.ly"
        source.write_text(DRIVER % {
            "scheme": scheme_string(SCHEME), "schema": scheme_string(schema),
            "out": scheme_string(out), "files": " ".join(scheme_string(p) for p in paths)},
            encoding="utf-8")
        env = {**baseline.clean_env(), "LANG": locale, "LC_ALL": locale}
        result = subprocess.run([str(binary), "-dno-print-pages", "-o", str(Path(tmp) / "driver"), str(source)],
                                cwd=tmp, env=env, capture_output=True, text=True, errors="replace", timeout=600)
        if result.returncode or not out.exists():
            raise RuntimeError(f"LilyPond {version} ({locale}): exit {result.returncode}\n{result.stderr[-3000:]}")
        if (Path(tmp) / "PWNED").exists():          # what the read-eval cases would create
            raise RuntimeError(f"LilyPond {version}: a profile was evaluated")
        verdicts = {}
        for line in out.read_text(encoding="ascii").splitlines():
            name, ms, heap, verdict, detail = line.split("\t", 4)
            verdicts[name] = (verdict, detail, float(ms), int(heap))
        return verdicts


# --------------------------------------------------------------------------- corpus

def large_cases(directory, limits: sexpr.Limits) -> dict:
    """Cases at the limits and just beyond them, written to ``directory``: name -> expected."""
    d = Path(directory)
    cases = {}

    def put(name, text, expected):
        (d / name).write_bytes(text if isinstance(text, bytes) else text.encode("ascii"))
        cases[name] = expected

    ok_head = (CORPUS / "valid-minimal.scm").read_text(encoding="ascii")
    # size: exactly the limit is read; one byte more is refused before anything else
    pad = limits.bytes - len(ok_head.encode())
    put("large-size-at-limit.scm", ok_head + " " * pad, "ok")
    put("large-size-over-limit.scm", ok_head + " " * (pad + 1), f"file-too-large {limits.bytes}")
    put("large-size-over-limit-and-bad.scm", "#" + ok_head + " " * pad, f"file-too-large {limits.bytes}")
    # whole file of comment, then nothing
    put("large-comment.scm", ";" + "x" * (limits.bytes - 1), f"empty {limits.bytes}")
    # nesting: as deep as allowed is read; one more is refused where it opens
    put("large-depth-at-limit.scm", "(" * limits.depth + ")" * limits.depth, "wrong-root ")
    put("large-depth-over-limit.scm", "(" * (limits.depth + 1) + ")" * (limits.depth + 1),
        f"too-deep {limits.depth}")
    put("large-depth-million.scm", "(" * 1_000_000, f"too-deep {limits.depth}")
    # nodes: the 262 145th value is refused
    width = limits.list_length - 1
    rows, total, text = [], 1, ["("]
    while total + 1 + width <= limits.nodes:
        text.append("(" + " ".join(["a"] * width) + ")")
        total += 1 + width
    body = "".join(text)
    put("large-nodes-at-limit.scm", body + "(" + " ".join(["a"] * (limits.nodes - total - 1)) + "))",
        "wrong-root ")
    over = body + "(" + " ".join(["a"] * (limits.nodes - total)) + "))"
    put("large-nodes-over-limit.scm", over, f"too-many-nodes {len(body) + 1 + 2 * (limits.nodes - total - 1)}")
    # one list: 4096 elements read, the 4097th refused
    put("large-list-at-limit.scm", "(" + " ".join(["1"] * limits.list_length) + ")", "wrong-root ")
    put("large-list-over-limit.scm", "(" + " ".join(["1"] * (limits.list_length + 1)) + ")",
        f"list-too-long {1 + 2 * limits.list_length}")
    # distinct symbols, as many as the nodes allow: interning bounded by the node limit
    names = ["s%x" % k for k in range(limits.list_length - 1)]
    lists, used = [], 1
    while used + len(names) + 1 <= limits.nodes:
        lists.append("(" + " ".join(f"{n}{len(lists)}" for n in names) + ")")
        used += len(names) + 1
    put("large-symbols.scm", "(" + "".join(lists) + ")", "wrong-root ")
    # strings and atoms at their length limits and beyond
    put("large-string-at-limit.scm", '("' + "s" * limits.string_length + '")', "wrong-root ")
    put("large-string-over-limit.scm", '("' + "s" * (limits.string_length + 1) + '")', "string-too-long 1")
    put("large-string-unterminated.scm", '("' + "s" * (limits.bytes - 3), "string-too-long 1")
    put("large-symbol-at-limit.scm", "(" + "s" * limits.symbol_length + ")", "wrong-root ")
    put("large-symbol-over-limit.scm", "(" + "s" * (limits.symbol_length + 1) + ")", "token-too-long 1")
    put("large-digits.scm", "(" + "9" * (limits.bytes - 2) + ")", "token-too-long 1")
    # glyphs: as many entries as the schema allows, and one more
    for count, want in ((4000, "ok"), (4001, "too-many-entries glyphs")):
        glyphs = " ".join(f"(g{k} {0xE000 + k} (advance 1))" for k in range(count))
        put(f"large-glyphs-{count}.scm", ok_head.replace(
            ok_head[ok_head.index("(glyphs"):].rstrip(), f"(glyphs {glyphs}))"), want)
    return cases


def corpus_cases(directory) -> dict:
    """name -> (path, expected) for the versioned cases and the large ones."""
    schema = profile.load_schema()
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))["cases"]
    cases = {name: (CORPUS / name, want) for name, want in expected.items()}
    for name, want in large_cases(directory, schema.limits).items():
        cases[name] = (Path(directory) / name, want)
    return cases


def check(use_lilypond) -> int:
    schema = profile.load_schema()
    problems = 0
    with tempfile.TemporaryDirectory() as tmp:
        cases = corpus_cases(tmp)
        listed = sorted(p.name for p in CORPUS.glob("*.scm"))
        if listed != sorted(n for n in cases if not n.startswith("large-")):
            print("expected.json and the files of the corpus differ")
            problems += 1
        got = {}
        for name, (path, want) in sorted(cases.items()):
            verdict, detail = python_verdict(path, schema)
            got[name] = verdict if verdict == "ok" else f"{verdict} {detail}"
            if got[name] != want:
                print(f"python {name}: {got[name]!r}, expected {want!r}")
                problems += 1
        if use_lilypond:
            for version in VERSIONS:
                for locale in LOCALES:
                    found = scheme_verdicts([str(p) for p, _ in cases.values()], version, locale)
                    for name, (path, want) in sorted(cases.items()):
                        verdict, detail, _ms, _heap = found[name]
                        text = verdict if verdict == "ok" else f"{verdict} {detail}"
                        if text != want:
                            print(f"{version} {locale} {name}: {text!r}, expected {want!r}")
                            problems += 1
                        if verdict == "ok" and detail != python_verdict(path, schema)[1]:
                            print(f"{version} {locale} {name}: data differ from the core's")
                            problems += 1
        print(f"{len(cases)} cases, {problems} problems")
    return 1 if problems else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("check")
    p.add_argument("--lilypond", action="store_true")
    p = sub.add_parser("compare")
    p.add_argument("files", nargs="+")
    p.add_argument("--lilypond", action="store_true")
    p = sub.add_parser("bench")
    p.add_argument("files", nargs="+")
    args = parser.parse_args(argv)
    if args.command == "check":
        return check(args.lilypond)
    schema = profile.load_schema()
    names = {Path(f).name: f for f in args.files}
    if args.command == "bench":
        for version in VERSIONS:
            for name, (verdict, _detail, ms, heap) in sorted(scheme_verdicts(args.files, version).items()):
                print(f"{version}\t{name}\t{verdict}\t{ms:.0f} ms\t+{heap} KiB heap")
        return 0
    status = 0
    found = {v: scheme_verdicts(args.files, v) for v in VERSIONS} if args.lilypond else {}
    for name, path in sorted(names.items()):
        verdict, detail = python_verdict(path, schema)
        line = [name, "python", verdict if verdict == "ok" else f"{verdict} {detail}"]
        for version, table in found.items():
            v, d, ms, _heap = table[name]
            same = (v, d) == (verdict, detail)
            status |= not same
            line += [version, ("same" if same else f"DIFFERENT {v} {d[:60]}") + f" {ms:.0f} ms"]
        print("\t".join(line))
    return status


if __name__ == "__main__":
    sys.exit(main())
