#!/usr/bin/env python3
"""Benchmark and memory profile of the font cache of ``smufl_core`` (task 04.03).

  font_cache.py bench [--repeat N] [--output FILE | --check FILE] [FONT METADATA ...]

Without fonts, the pinned Bravura, Leland and Petaluma of ``.cache`` with their versioned
metadata; otherwise pairs of a font file and a metadata file (``-`` for none).

The work is fixed: load each font with its metadata, then every codepoint of its ``cmap`` in
millimetres at two scales (staff 20, font-size 0; staff 16, font-size -2). It is done

``cold``     in a new cache;
``warm``     again, in the same cache;
``content``  again, in a warm cache that reads and hashes every file each time
             (``revalidate="content"``).

Times are the median and the minimum of ``--repeat`` runs (``time.perf_counter``). Memory is
measured in one more run with ``tracemalloc``: peak and retained after the cold work, peak of
the warm work, and what is left once the cache is cleared and dropped.

Times and memory depend on the machine and on Python; the counters (hits, misses, bytes read,
sizes) and the fonts do not. ``--check`` compares only those, so a run on any machine checks
the recorded file. Exit codes: 0 ok, 1 difference, 2 usage error, 3 pinned inputs not
available in ``.cache``.
"""

from __future__ import annotations

import argparse
import gc
import json
import platform
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from smufl_coverage import CACHE, FONT_FILES, PINS, Unavailable  # noqa: E402
from smufl_core import build as b, fontcache as fc  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

RECORD = ROOT / "docs" / "implementation" / "contract" / "04.03-cache.json"
SCALES = (fc.Scale(20.0, 0.0), fc.Scale(16.0, -2.0))
KIND, FORMAT = "font-cache-benchmark", [1, 0]


def pinned() -> list:
    pins = json.loads(PINS.read_text(encoding="utf-8"))["files"]
    pairs = []
    for font_id, name in FONT_FILES.items():
        font = CACHE / "otf" / f"{name}.otf"
        if not font.is_file():
            raise Unavailable(str(font))
        meta = next((b.FONT_MANIFEST.parent / font_id).glob("*_metadata.json"))
        pairs.append((font, meta, pins[f"otf/{name}.otf"]["sha256"]))
    return pairs


def work(cache, pairs) -> list:
    """The fixed work; returns, for each font, its identity and the glyphs measured."""
    out = []
    for font, meta, _ in pairs:
        entry = cache.load(font, meta)
        measured = 0
        for codepoint in sorted(entry.file.cmap):
            for scale in SCALES:
                measured += cache.scaled(entry.metrics, codepoint, scale) is not None
        out.append({"file": Path(font).name, "sha256": entry.file.sha256, "metadata": entry.versions,
                    "glyphCount": entry.file.glyph_count, "mapped": len(entry.file.cmap),
                    "scaledGlyphs": measured, "work": entry.metrics.work})
    return out


def _timed(function):
    start = time.perf_counter()
    result = function()
    return time.perf_counter() - start, result


def _summary(seconds):
    return {"medianMs": round(statistics.median(seconds) * 1000, 2), "minMs": round(min(seconds) * 1000, 2)}


def bench(pairs, repeat, catalog):
    times = {"cold": [], "warm": [], "content": []}
    fonts = counters = None
    for _ in range(repeat):
        cache = fc.FontCache(catalog)
        seconds, fonts = _timed(lambda: work(cache, pairs))
        times["cold"].append(seconds)
        after_cold = cache.stats.as_dict()
        seconds, again = _timed(lambda: work(cache, pairs))
        times["warm"].append(seconds)
        if again != fonts:
            raise DataError([f"warm results differ from cold ones: {again} != {fonts}"])
        counters = {"afterCold": after_cold, "afterWarm": cache.stats.as_dict(), "sizes": cache.sizes()}
        strict = fc.FontCache(catalog, revalidate=fc.CONTENT)
        work(strict, pairs)
        seconds, _ = _timed(lambda: work(strict, pairs))
        times["content"].append(seconds)
        counters["contentWarm"] = strict.stats.as_dict()
    return fonts, counters, {k: _summary(v) for k, v in times.items()}


def memory(pairs, catalog):
    gc.collect()
    tracemalloc.start()
    try:
        base = tracemalloc.get_traced_memory()[0]
        cache = fc.FontCache(catalog)
        work(cache, pairs)
        current, peak = tracemalloc.get_traced_memory()
        held = cache.held_bytes
        by_module = {}
        for stat in tracemalloc.take_snapshot().statistics("filename"):
            name = Path(stat.traceback[0].filename)
            key = name.name if "smufl_core" in name.parts else "other"
            by_module[key] = by_module.get(key, 0) + stat.size
        tracemalloc.reset_peak()
        before_warm = tracemalloc.get_traced_memory()[0]
        work(cache, pairs)
        _, warm_peak = tracemalloc.get_traced_memory()
        cache.clear()
        del cache
        gc.collect()
        left = tracemalloc.get_traced_memory()[0]
    finally:
        tracemalloc.stop()
    kib = 1024
    return {"coldPeakKiB": round((peak - base) / kib), "retainedKiB": round((current - base) / kib),
            "fontBytesHeldKiB": round(held / kib), "warmPeakAboveRetainedKiB": round((warm_peak - before_warm) / kib),
            "leftAfterClearKiB": round((left - base) / kib),
            "retainedByModuleKiB": {k: round(v / kib) for k, v in sorted(by_module.items(), key=lambda i: -i[1])
                                    if v >= 64 * kib}}


def run(pairs, repeat) -> dict:
    catalog = b.load_catalog()
    for font, _, expected in pairs:
        if expected is not None:
            found = fc.FontCache(catalog).metrics(font).file.sha256
            if found != expected:
                raise DataError([f"{font}: not the pinned font ({found})"])
    fonts, counters, times = bench(pairs, repeat, catalog)
    return {"kind": KIND, "formatVersion": FORMAT,
            "work": {"scales": [[s.staff_size, s.font_size] for s in SCALES], "passes": ["cold", "warm", "content"]},
            "fonts": fonts, "counters": counters,
            "machine": {"python": platform.python_version(), "implementation": platform.python_implementation(),
                        "system": platform.system(), "machine": platform.machine(), "repeat": repeat},
            "times": times, "memory": memory(pairs, catalog)}


DETERMINISTIC = ("kind", "formatVersion", "work", "fonts", "counters")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("bench")
    p.add_argument("pairs", nargs="*", metavar="FONT METADATA")
    p.add_argument("--repeat", type=int, default=5)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--output", type=Path)
    group.add_argument("--check", type=Path, nargs="?", const=RECORD)
    args = parser.parse_args(argv)
    if len(args.pairs) % 2 or not 1 <= args.repeat <= 100:
        print("usage error: give pairs of FONT METADATA, and --repeat in 1..100", file=sys.stderr)
        return 2
    try:
        pairs = pinned() if not args.pairs else [
            (Path(f), None if m == "-" else Path(m), None) for f, m in zip(args.pairs[::2], args.pairs[1::2])]
        result = run(pairs, args.repeat)
    except Unavailable as exc:
        print(f"unavailable: {exc}", file=sys.stderr)
        return 3
    except DataError as exc:
        print(exc, file=sys.stderr)
        return 1
    text = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    if args.check is not None:
        recorded = json.loads(args.check.read_text(encoding="utf-8"))
        same = all(recorded.get(k) == result[k] for k in DETERMINISTIC)
        print(f"{args.check.name}: " + ("counters identical" if same else "counters differ"))
        print(json.dumps({"times": result["times"], "memory": result["memory"]}))
        return 0 if same else 1
    if args.output is not None:
        b.write_atomic(args.output, text.encode("utf-8"), protected=())
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
