"""Font cache: keys, invalidation, limits, isolation and damaged fonts (task 04.03).

Fonts are built in memory as in the tests of 04.01 and 04.02; the pinned real fonts are used
when ``.cache`` has them.
"""

import contextlib
import gc
import json
import os
import random
import struct
import sys
import time
import unittest
import weakref
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for entry in (ROOT / "src", ROOT / "tests", ROOT / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

import font_cache as tool  # noqa: E402
import test_font_discovery as discovery  # noqa: E402
import test_font_metrics as metrics_test  # noqa: E402
from smufl_core import fontcache as fc, fontmetrics as fm, otf, outline  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

NOTEHEAD = metrics_test.NOTEHEAD
WINDOWS = os.name == "nt"
PINNED = discovery.PINNED
rectangle, square = metrics_test.rectangle, metrics_test.square


def cff_font(family="Alpha", width=200, glyphs=2):
    shapes = [rectangle(0, -125 + i, width, 125 + i) for i in range(glyphs)]
    return metrics_test.font(shapes, [500] + [width] * glyphs, family=family)


def tt_font(family="Alpha"):
    return metrics_test.font([square(10, -125, 300, 125)], [500, 310], bearings=[0, 10], family=family,
                             truetype=True)


def meta(name="Alpha", version=1.0):
    return discovery.metadata(name, version)


class Base(discovery.Base):
    def cache(self, **kw):
        limits = kw.pop("limits", None)
        return fc.FontCache(self.catalog(), limits, **kw)

    def counts(self, cache, layer):
        return cache.stats.hits[layer], cache.stats.misses[layer]

    def rewrite(self, path, data, keep_mtime=not WINDOWS):
        """New contents, by default with the old modification time: only size or ctime can tell.

        On Windows ``st_ctime`` is the creation time, so there the modification time moves.
        """
        info = os.stat(path)
        path.write_bytes(data)
        mtime = info.st_mtime_ns if keep_mtime else info.st_mtime_ns + 2_000_000_000
        os.utime(path, ns=(info.st_atime_ns, mtime))


class HitMissTest(Base):
    def test_second_read_is_a_hit_and_reads_nothing(self):
        path = self.put("Alpha.otf", cff_font())
        cache = self.cache()
        first = cache.metrics(path)
        read = cache.stats.bytes_read
        self.assertEqual((self.counts(cache, "path"), self.counts(cache, "face")), ((0, 1), (0, 1)))
        self.assertIs(cache.metrics(path), first)
        self.assertEqual((self.counts(cache, "path"), cache.stats.bytes_read), ((1, 1), read))

    def test_same_bytes_under_two_paths_are_parsed_once(self):
        data = cff_font()
        one, two = self.put("a/Alpha.otf", data), self.put("b/Ålpha copy.otf", data)
        cache = self.cache()
        self.assertIs(cache.metrics(one), cache.metrics(two))
        self.assertEqual(self.counts(cache, "face"), (1, 1))

    def test_links_are_one_path(self):
        path = self.put("Alpha.otf", cff_font())
        link = self.tmp / "link.otf"
        try:
            os.symlink(path, link)
        except (OSError, NotImplementedError):
            self.skipTest("no symbolic links here")
        cache = self.cache()
        cache.metrics(path)
        cache.metrics(link)
        self.assertEqual(self.counts(cache, "path"), (1, 1))

    def test_fstat_and_stat_may_disagree(self):
        """As on Windows with Python 3.12+: ``fstat`` gives another inode than ``stat``."""
        font, data = self.put("Alpha.otf", cff_font()), self.put("alpha.json", meta())
        real_fstat = os.fstat

        def other_inode(fd):
            values = list(real_fstat(fd)[:10])
            values[1] += 1
            return os.stat_result(values)
        cache = self.cache()
        with discovery.patched(os, "fstat", other_inode):
            for _ in range(2):
                cache.load(font, data)
        self.assertEqual(self.counts(cache, "path"), (2, 2))

    def test_metadata_hit_and_miss(self):
        font, data = self.put("Alpha.otf", cff_font()), self.put("alpha.json", meta())
        cache = self.cache()
        entry = cache.load(font, data)
        self.assertEqual((entry.versions, entry.diagnostics), ("equal", ()))
        again = cache.load(font, data)
        self.assertIs(again.font_ir, entry.font_ir)
        self.assertEqual(self.counts(cache, "metadata"), (1, 1))
        self.assertEqual(entry.view().evidence, "metadata+cmap")

    def test_scale_hit_and_miss(self):
        cache = self.cache()
        metrics = cache.metrics(self.put("Alpha.otf", cff_font()))
        small = fc.Scale(16, -2)
        first = cache.scaled(metrics, NOTEHEAD)
        self.assertIs(cache.scaled(metrics, NOTEHEAD), first)
        other = cache.scaled(metrics, NOTEHEAD, small)
        self.assertEqual(self.counts(cache, "scale"), (1, 2))
        wanted = metrics.millimetres(metrics.codepoint(NOTEHEAD), 16, -2)
        self.assertEqual(other.ink.edges, wanted.ink.edges)
        self.assertEqual((first.advance, other.advance), (metrics.millimetres(metrics.codepoint(NOTEHEAD)).advance,
                                                          wanted.advance))
        self.assertIsNone(cache.scaled(metrics, 0xE050))
        self.assertEqual(fc.Scale(20, 0), fc.Scale(20.0, 0.0))      # one key for 20 and 20.0


class InvalidationTest(Base):
    def test_another_font_at_the_same_path(self):
        path = self.put("Alpha.otf", cff_font(width=200))
        cache = self.cache()
        old = cache.metrics(path)
        self.rewrite(path, cff_font(width=300))         # same size, same modification time
        new = cache.metrics(path)
        self.assertNotEqual(new.file.sha256, old.file.sha256)
        self.assertEqual(new.codepoint(NOTEHEAD).advance, 300)
        self.assertEqual(self.counts(cache, "face"), (0, 2))

    def test_a_touched_file_is_read_again_but_not_parsed(self):
        path = self.put("Alpha.otf", cff_font())
        cache = self.cache()
        old = cache.metrics(path)
        later = time.time() + 5
        os.utime(path, (later, later))
        self.assertIs(cache.metrics(path), old)
        self.assertEqual((self.counts(cache, "path"), self.counts(cache, "face")), ((0, 2), (1, 1)))

    def test_a_file_replaced_by_rename(self):
        path = self.put("Alpha.otf", cff_font(width=200))
        cache = self.cache()
        cache.metrics(path)
        os.replace(self.put("new.otf", cff_font(width=300)), path)
        self.assertEqual(cache.metrics(path).codepoint(NOTEHEAD).advance, 300)

    def test_content_revalidation_reads_every_time(self):
        path = self.put("Alpha.otf", cff_font())
        cache = self.cache(revalidate=fc.CONTENT)
        first = cache.metrics(path)
        self.assertIs(cache.metrics(path), first)
        self.assertEqual((self.counts(cache, "path"), self.counts(cache, "face")), ((0, 2), (1, 1)))
        self.assertEqual(cache.stats.bytes_read, 2 * len(path.read_bytes()))

    def test_what_only_the_content_shows(self):
        """Same size and modification time: seen through ctime, except on Windows (see 04.03)."""
        path = self.put("Alpha.otf", cff_font(width=200))
        stat_cache, content_cache = self.cache(), self.cache(revalidate=fc.CONTENT)
        for cache in (stat_cache, content_cache):
            cache.metrics(path)
        self.rewrite(path, cff_font(width=300), keep_mtime=True)
        self.assertEqual(content_cache.metrics(path).codepoint(NOTEHEAD).advance, 300)
        self.assertEqual(stat_cache.metrics(path).codepoint(NOTEHEAD).advance, 200 if WINDOWS else 300)

    def test_changed_metadata(self):
        font, data = self.put("Alpha.otf", cff_font()), self.put("alpha.json", meta())
        cache = self.cache()
        first = cache.load(font, data)
        self.rewrite(data, meta().replace(b"1.18", b"1.19"))
        second = cache.load(font, data)
        self.assertNotEqual(first.font_ir.sources["metadata"].sha256, second.font_ir.sources["metadata"].sha256)
        self.assertEqual(second.font_ir.metadata.bboxes["noteheadBlack"].ne, (1.19, 0.5))
        self.assertEqual(self.counts(cache, "metadata"), (0, 2))

    def test_metadata_of_another_version_are_another_key(self):
        font, data = self.put("Alpha.otf", cff_font()), self.put("alpha.json", meta(version=2.0))
        cache = self.cache()
        self.fails("font-version-mismatch", cache.load, font, data)
        self.fails("font-version-mismatch", cache.load, font, data)         # remembered
        self.assertEqual(self.counts(cache, "metadata"), (1, 1))
        entry = cache.load(font, data, allow_version_mismatch=True)
        self.assertEqual((entry.versions, [d.code for d in entry.diagnostics]),
                         ("different", ["font-version-mismatch"]))
        self.assertEqual(entry.view().evidence, "metadata+cmap")     # what was accepted stays accepted
        self.assertEqual(self.counts(cache, "metadata"), (1, 2))

    def test_another_catalog_is_another_key(self):
        font, data = self.put("Alpha.otf", cff_font()), self.put("alpha.json", meta())
        catalog = self.catalog()
        cache = fc.FontCache(catalog)
        cache.load(font, data)
        real = catalog.binding

        def other():
            return {**real(), "glyphnames": "0" * 64}
        with discovery.patched(catalog, "binding", other):
            cache.load(font, data)
        self.assertEqual(self.counts(cache, "metadata"), (0, 2))

    def test_the_metadata_of_another_font(self):
        font, data = self.put("Alpha.otf", cff_font()), self.put("beta.json", meta("Beta"))
        self.fails("font-metadata-mismatch", self.cache().load, font, data)

    def test_dropped_metadata_are_read_again(self):
        font = self.put("Alpha.otf", cff_font())
        files = [self.put(f"m{i}.json", meta()[:-1] + b', "x%d": 1}' % i) for i in range(3)]
        cache = self.cache(limits=fc.Limits(max_metadata=1))
        for path in files + files:
            self.assertEqual(cache.load(font, path).versions, "equal")
        self.assertEqual(self.counts(cache, "metadata"), (0, 6))
        self.assertEqual(cache.stats.evictions["metadata"], 5)


class LimitsTest(Base):
    def test_least_recently_used_faces_are_dropped(self):
        paths = [self.put(f"{name}.otf", cff_font(name)) for name in ("Alpha", "Beta", "Gamma")]
        cache = self.cache(limits=fc.Limits(max_faces=2))
        for path in paths:
            cache.metrics(path)
        self.assertEqual((cache.sizes()["face"], cache.stats.evictions["face"]), (2, 1))
        cache.metrics(paths[2])
        self.assertEqual(self.counts(cache, "path"), (1, 3))
        cache.metrics(paths[0])                         # dropped: parsed again
        self.assertEqual(self.counts(cache, "face"), (0, 4))

    def test_bytes_held_are_bounded(self):
        data = [cff_font(name) for name in ("Alpha", "Beta", "Gamma")]
        limit = len(data[0]) + len(data[1]) + 10
        cache = self.cache(limits=fc.Limits(max_bytes=limit))
        for i, d in enumerate(data):
            cache.metrics(self.put(f"{i}.otf", d))
            self.assertLessEqual(cache.held_bytes, limit)
        self.assertEqual(cache.stats.evictions["face"], 1)

    def test_a_font_larger_than_the_cache(self):
        path = self.put("Alpha.otf", cff_font())
        self.fails("cache-limit", self.cache(limits=fc.Limits(max_bytes=100)).metrics, path)

    def test_files_larger_than_the_limit_are_never_read(self):
        path = self.put("big.otf", b"OTTO")
        with open(path, "r+b") as handle:
            handle.truncate(otf.MAX_FONT_BYTES + 1)
        cache = self.cache()
        self.fails("file-too-large", cache.metrics, path)
        self.assertEqual(cache.stats.bytes_read, 0)

    def test_work_per_font_is_bounded(self):
        path = self.put("Alpha.otf", cff_font(glyphs=6))
        cache = self.cache(limits=fc.Limits(max_face_work=30))
        metrics = cache.metrics(path)
        spent = []
        for gid in (1, 2, 3):                           # 11 steps each: 11, 22, 33
            metrics.glyph(gid)
            spent.append(metrics.work)
        self.assertEqual(spent, [11, 22, 33])
        self.fails("font-work-limit", metrics.glyph, 4)
        self.assertEqual(metrics.work, 33)              # refused before any work
        metrics.glyph(1)                                # glyphs already measured stay available
        self.fails("font-work-limit", metrics.glyph, 6)
        other = self.cache().metrics(path)              # another document has its own budget
        self.assertEqual(other.glyph(6).advance, 200)

    def test_the_default_budget_covers_real_fonts(self):
        self.assertEqual(fc.Limits().max_face_work, fm.MAX_FONT_WORK)
        self.assertGreater(fm.MAX_FONT_WORK, 3 * 4_423_151)     # Noto Sans JP Thin, all glyphs (04.03)
        self.assertLess(fm.MAX_FONT_WORK, otf.MAX_GLYPHS * outline.MAX_STEPS // 100)

    def test_paths_are_bounded(self):
        cache = self.cache(limits=fc.Limits(max_paths=2))
        data = cff_font()
        for i in range(4):
            cache.metrics(self.put(f"{i}.otf", data))
        self.assertEqual((cache.sizes()["path"], cache.stats.evictions["path"]), (2, 2))

    def test_limits_are_checked(self):
        for bad in (0, -1, 1.5, True, None):
            with self.assertRaises(ValueError):
                fc.Limits(max_faces=bad)
        with self.assertRaises(ValueError):
            fc.FontCache(revalidate="never")

    def test_scales_are_checked(self):
        for staff, size in ((float("nan"), 0), (20, float("inf")), (0, 0), (1001, 0), (20, 61), ("20", 0), (True, 0)):
            self.fails("invalid-scale", fc.Scale, staff, size)
        cache = self.cache()
        metrics = cache.metrics(self.put("Alpha.otf", cff_font()))
        with self.assertRaises(TypeError):
            cache.scaled(metrics, NOTEHEAD, (20, 0))

    def test_scaled_glyphs_are_bounded(self):
        cache = self.cache(limits=fc.Limits(max_scaled=3))
        metrics = cache.metrics(self.put("Alpha.otf", cff_font()))
        for size in range(6):
            cache.scaled(metrics, NOTEHEAD, fc.Scale(20, size))
        self.assertEqual((cache.sizes()["scale"], cache.stats.evictions["scale"]), (3, 3))


class DamagedFontTest(Base):
    def test_damaged_files_are_errors_and_are_remembered(self):
        cases = {"empty.otf": b"", "text.otf": b"not a font at all", "short.otf": cff_font()[:40],
                 "cut.otf": cff_font()[:-30], "collection.ttc": discovery.collection(cff_font())}
        cache = self.cache()
        for name, data in cases.items():
            path = self.put(name, data)
            with self.subTest(name):
                with self.assertRaises(DataError) as caught:
                    cache.metrics(path)
                code = caught.exception.diagnostics[0].code
                self.assertIn(code, ("invalid-font", "unsupported-font"))
                read = cache.stats.bytes_read
                self.fails(code, cache.metrics, path)
                self.assertEqual(cache.stats.bytes_read, read)          # not read again
        self.assertEqual(cache.stats.failures, 2 * len(cases))
        self.assertEqual(cache.stats.misses["face"], len(cases))

    def test_a_repaired_file_is_read_again(self):
        path = self.put("Alpha.otf", cff_font()[:-30])
        cache = self.cache()
        self.fails("invalid-font", cache.metrics, path)
        path.write_bytes(cff_font())
        self.assertEqual(cache.metrics(path).codepoint(NOTEHEAD).advance, 200)

    def test_files_that_are_not_regular(self):
        cache = self.cache()
        self.fails("unreadable-file", cache.metrics, self.tmp / "missing.otf")
        self.fails("unreadable-file", cache.metrics, self.tmp)
        self.fails("unreadable-file", cache.metrics, "bad\0path.otf")
        if hasattr(os, "mkfifo"):
            fifo = self.tmp / "pipe.otf"
            os.mkfifo(fifo)
            self.fails("unreadable-file", cache.metrics, fifo)     # never opened, so never blocks

    def test_a_file_that_changes_while_it_is_read(self):
        path = self.put("Alpha.otf", cff_font())
        real_fstat, calls = os.fstat, []

        def moving(fd):
            info = real_fstat(fd)
            calls.append(1)
            values = list(info[:10])
            values[6] += len(calls)                     # st_size: grows between the two looks
            return os.stat_result(values)
        cache = self.cache()
        with discovery.patched(os, "fstat", moving):
            self.fails("file-changed", cache.metrics, path)
        self.assertEqual(cache.metrics(path).codepoint(NOTEHEAD).advance, 200)  # not remembered

    def test_a_damaged_glyph_fails_alone_and_once(self):
        broken = metrics_test.num(1, 2) + metrics_test.LINE + metrics_test.END     # a line before any move
        data = metrics_test.font([rectangle(0, 0, 100, 100), broken], [500, 100, 100])
        metrics = self.cache().metrics(self.put("Alpha.otf", data))
        self.assertEqual(metrics.glyph(1).advance, 100)
        self.fails("invalid-font", metrics.glyph, 2)
        work = metrics.work
        self.fails("invalid-font", metrics.glyph, 2)
        self.assertEqual(metrics.work, work)            # not decoded again

    def test_errors_of_the_reader_are_contained(self):
        path, good = self.put("Alpha.otf", cff_font()), self.put("Beta.otf", cff_font("Beta"))

        def broken(*_args):
            raise ZeroDivisionError("defect")
        cache = self.cache()
        with discovery.patched(fm, "parse", broken):
            message = self.fails("font-reader-error", cache.metrics, path)
        self.assertIn("ZeroDivisionError", message)
        self.fails("font-reader-error", cache.metrics, path)            # remembered for these bytes
        self.assertEqual(cache.metrics(good).file.names.family, "Beta")  # the cache still works
        metrics = cache.metrics(good)
        with discovery.patched(metrics, "codepoint", broken):
            self.fails("font-reader-error", cache.glyph, metrics, NOTEHEAD)

    def test_memory_errors_are_not_hidden(self):
        def exhausted(*_args):
            raise MemoryError
        with discovery.patched(fm, "parse", exhausted), self.assertRaises(MemoryError):
            self.cache().metrics(self.put("Alpha.otf", cff_font()))

    def test_mutations_never_crash(self):
        """Random damage: only DataError, never a defect of the reader, never a hang."""
        rng = random.Random(403)
        cache = self.cache(limits=fc.Limits(max_faces=4))
        codes = set()
        for good in (cff_font(glyphs=3), tt_font()):
            for i in range(300):
                data = bytearray(good)
                for _ in range(rng.randint(1, 8)):
                    data[rng.randrange(len(data))] = rng.randrange(256)
                data = bytes(data[:rng.randrange(len(data))] if rng.random() < 0.15 else data)
                path = self.put(f"m{i % 7}.otf", data)
                try:
                    metrics = cache.metrics(path)
                    for gid in range(metrics.file.glyph_count):
                        with contextlib.suppress(DataError):
                            metrics.glyph(gid)
                    for codepoint in list(metrics.file.cmap)[:8]:
                        with contextlib.suppress(DataError):
                            cache.scaled(metrics, codepoint)
                except DataError as exc:
                    codes.add(exc.diagnostics[0].code)
        self.assertLessEqual(codes, {"invalid-font", "unsupported-font", "file-too-large"})
        self.assertIn("invalid-font", codes)

    @unittest.skipUnless(PINNED.is_dir(), "pinned fonts not in .cache")
    def test_damaged_real_fonts(self):
        rng = random.Random(1482)
        cache = self.cache(limits=fc.Limits(max_faces=2))
        for name in ("Bravura", "Leland", "Petaluma"):
            good = (PINNED / f"{name}.otf").read_bytes()
            for i in range(25):
                data = bytearray(good)
                for _ in range(rng.randint(1, 30)):
                    data[rng.randrange(6000 if rng.random() < 0.5 else len(data))] = rng.randrange(256)
                try:
                    metrics = cache.metrics(self.put(f"{name}{i}.otf", bytes(data)))
                    for gid in rng.sample(range(metrics.file.glyph_count), 150):
                        with contextlib.suppress(DataError):
                            metrics.glyph(gid)
                except DataError as exc:
                    self.assertIn(exc.diagnostics[0].code, ("invalid-font", "unsupported-font"))


class MetadataPolicyTest(Base):
    def test_a_font_without_metadata_has_physical_metrics_only(self):
        cache = self.cache()
        entry = cache.load(self.put("Alpha.otf", tt_font()))
        self.assertIsNone(entry.font_ir)
        self.assertEqual((entry.versions, [d.code for d in entry.diagnostics]), ("absent", ["metadata-absent"]))
        self.assertEqual(entry.diagnostics[0].severity, "warning")
        self.assertEqual(entry.metrics.codepoint(NOTEHEAD).ink.edges, (10, -125, 300, 125))
        self.assertIsNotNone(cache.scaled(entry.metrics, NOTEHEAD))
        self.fails("metadata-not-found", entry.view)

    def test_invalid_metadata_are_remembered(self):
        font, data = self.put("Alpha.otf", cff_font()), self.put("alpha.json", b'{"fontName": 3}')
        cache = self.cache()
        with self.assertRaises(DataError):
            cache.load(font, data)
        with self.assertRaises(DataError):
            cache.load(font, data)
        self.assertEqual((self.counts(cache, "metadata"), cache.stats.failures), ((1, 1), 2))
        self.fails("unreadable-file", cache.load, font, self.tmp / "missing.json")


class IsolationTest(Base):
    def test_two_documents_share_nothing(self):
        path = self.put("Alpha.otf", cff_font())
        one, two = self.cache(), self.cache()
        a, b = one.metrics(path), two.metrics(path)
        self.assertIsNot(a, b)
        a.glyph(1)
        self.assertEqual((a.work > 0, b.work), (True, 0))
        one.clear()
        self.assertIs(two.metrics(path), b)
        self.assertEqual((one.sizes()["face"], two.stats.hits["path"]), (0, 1))

    def test_no_state_at_module_level(self):
        before = {k: id(v) for k, v in vars(fc).items()}
        self.cache().load(self.put("Alpha.otf", cff_font()), self.put("alpha.json", meta()))
        self.assertEqual({k: id(v) for k, v in vars(fc).items()}, before)

    def test_dropping_the_cache_frees_the_fonts(self):
        cache = self.cache()
        metrics = weakref.ref(cache.metrics(self.put("Alpha.otf", cff_font())))
        del cache
        gc.collect()
        self.assertIsNone(metrics())

    def test_no_network_no_process_no_writes_no_open_files(self):
        font, data = self.put("Alpha.otf", cff_font()), self.put("alpha.json", meta())
        cache = self.cache()
        real_open, opened = open, []

        def reading_only(file, mode="r", *args, **kw):
            if any(c in mode for c in "wax+"):
                raise AssertionError(f"write to {file}")
            handle = real_open(file, mode, *args, **kw)
            opened.append(handle)
            return handle
        guards = [(os, "system", discovery.refuse), (os, "remove", discovery.refuse),
                  (os, "replace", discovery.refuse)]
        if discovery.socket is not None:
            guards.append((discovery.socket, "socket", discovery.refuse))
        import builtins
        with contextlib.ExitStack() as stack:
            for owner, name, value in guards + [(builtins, "open", reading_only)]:
                stack.enter_context(discovery.patched(owner, name, value))
            entry = cache.load(font, data)
            cache.scaled(entry.metrics, NOTEHEAD)
        self.assertTrue(opened and all(h.closed for h in opened))


class BenchmarkTest(Base):
    def test_tool_on_synthetic_fonts(self):
        font, data = self.put("Alpha.otf", cff_font(glyphs=3)), self.put("alpha.json", meta())
        bare = self.put("Beta.ttf", tt_font("Beta"))
        result = tool.run([(font, data, None), (bare, None, None)], 2)
        self.assertEqual([f["scaledGlyphs"] for f in result["fonts"]], [6, 2])
        self.assertEqual([f["metadata"] for f in result["fonts"]], ["equal", "absent"])
        counters = result["counters"]
        self.assertEqual(counters["afterWarm"]["misses"], counters["afterCold"]["misses"])
        self.assertEqual(counters["afterWarm"]["bytesRead"], counters["afterCold"]["bytesRead"])
        self.assertEqual(counters["afterWarm"]["hits"], {"path": 3, "face": 0, "metadata": 1, "scale": 8})
        self.assertEqual(counters["contentWarm"]["hits"]["face"], 2)
        self.assertLessEqual(result["memory"]["leftAfterClearKiB"], 64)
        self.assertEqual(set(result["times"]), {"cold", "warm", "content"})

    def test_recorded_benchmark_is_well_formed(self):
        recorded = json.loads(tool.RECORD.read_text(encoding="utf-8"))
        self.assertEqual((recorded["kind"], recorded["formatVersion"]), (tool.KIND, tool.FORMAT))
        self.assertEqual([f["file"] for f in recorded["fonts"]], ["Bravura.otf", "Leland.otf", "Petaluma.otf"])
        warm = recorded["counters"]["afterWarm"]
        self.assertEqual(warm["misses"], recorded["counters"]["afterCold"]["misses"])
        self.assertLess(recorded["times"]["warm"]["medianMs"], recorded["times"]["cold"]["medianMs"])

    @unittest.skipUnless(PINNED.is_dir(), "pinned fonts not in .cache")
    def test_pinned_counters_are_current(self):
        with contextlib.redirect_stdout(open(os.devnull, "w")) as sink:
            status = tool.main(["bench", "--repeat", "1", "--check"])
        sink.close()
        self.assertEqual(status, 0)


if __name__ == "__main__":
    unittest.main()
