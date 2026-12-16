"""Resolver, font evidence and coverage reports (task 03.03)."""

import contextlib
import dataclasses
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import smufl_coverage as tool  # noqa: E402
from smufl_core import __main__ as cli, build as b, coverage as cov, fontview as fv  # noqa: E402
from smufl_core import mapping as mp, resolver as rs  # noqa: E402
from smufl_core.diagnostics import DataError, ERROR, WARNING  # noqa: E402

FONTS = ("bravura", "leland", "petaluma")
INVENTORY = ROOT / "data" / "mapping" / "lilypond-inventory.json"
# Targets of the mapping that Petaluma describes and maps without drawing them.
BLANK = ["mensuralNoteheadLongaBlack", "mensuralNoteheadLongaBlackVoid", "mensuralNoteheadMaximaBlack",
         "mensuralNoteheadMaximaBlackVoid", "mensuralNoteheadSemibrevisBlack",
         "mensuralNoteheadSemiminimaWhite"]


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = b.load_catalog()
        cls.registry = cls.catalog.registry
        cls.table = mp.load(tool.TABLE, cls.registry)
        snapshots = fv.load_cmaps()
        cls.irs = {f: b.font_ir(b.FONT_MANIFEST, f, cls.catalog) for f in FONTS}
        cls.views = {f: fv.view(cls.irs[f], snapshot=snapshots[f]) for f in FONTS}

    def resolver(self, mode="fallback", font="bravura", **options):
        view = font if isinstance(font, fv.FontView) else self.views[font]
        return rs.Resolver(self.table, self.registry, view, rs.Policy(mode, **options))

    def without(self, *names, boxes=True, cmap=True):
        """Bravura as if it lacked some glyphs, in the metadata or in the cmap."""
        view = self.views["bravura"]
        gone = {self.registry.glyphs[n].codepoint for n in names}
        return dataclasses.replace(
            view, boxes={k: v for k, v in view.boxes.items() if not (boxes and k in names)},
            cmap=view.cmap - gone if cmap else view.cmap)


class ResultTest(Base):
    def test_structured_result(self):
        r = self.resolver()
        out = r.resolve("noteheads.s2")
        self.assertEqual((out.element, out.strategy, out.reason, out.font, out.glyph, out.glyphs),
                         ("noteheads.s2", "smufl-glyph", "mapped", "Bravura", "noteheadBlack",
                          ("noteheadBlack",)))
        self.assertTrue(out.uses_smufl)
        self.assertFalse(out.is_fallback)
        p = out.provenance
        self.assertEqual(p["mapping"]["sha256"], self.table.sha256)
        self.assertEqual((p["mapping"]["group"], p["mapping"]["status"]), ("noteheads-round", "exact"))
        self.assertEqual(p["mapping"]["specRefs"], ["tables/noteheads.md"])
        self.assertEqual(p["smuflVersion"], "1.4")
        self.assertEqual(p["font"]["evidence"], "metadata+cmap")
        self.assertEqual(p["font"]["cmap"]["file"], "Bravura.otf")
        self.assertEqual(r.notices, ())

    def test_every_element_and_declared_case_in_every_policy(self):
        """Strategy, reason and font are always consistent, and the result is JSON."""
        for mode in rs.POLICIES:
            for font in FONTS:
                r = self.resolver(mode, font)
                for rec in self.table.elements:
                    for context in [{}] + [c["when"] for c in rec.get("cases", [])]:
                        context = {k: mp.values_of(v)[0] for k, v in context.items()}
                        context = {k: 4.0 if v == mp.ANY else v for k, v in context.items()}
                        out = r.resolve(rec["name"], context)
                        self.assertIn(out.strategy, rs.STRATEGIES)
                        self.assertIn(out.reason, rs.REASONS)
                        json.dumps(out.as_dict())
                        want = {"geometric": None, "geometric-fallback": None, "none": None,
                                "font-fallback": rs.LEGACY_FONT}.get(out.strategy, r.font.name)
                        self.assertEqual(out.font, want)
                        self.assertEqual(out.uses_smufl, out.target is not None)
                        if mode != "fallback":
                            self.assertFalse(out.is_fallback)
                        for glyph in out.glyphs if out.uses_smufl else ():
                            self.assertIsNone(r.font.problem(self.registry.glyphs[glyph]))

    def test_recipe_whole_or_not_at_all(self):
        out = self.resolver().resolve("noteheads.dM2")
        self.assertEqual((out.strategy, out.glyph, out.glyphs),
                         ("smufl-recipe", None, ("noteheadDoubleWhole",)))
        self.assertEqual([next(iter(p)) for p in out.as_dict()["recipe"]], ["glyph", "primitive"])
        out = self.resolver(font=self.without("bracketBottom")).resolve("system-start-bracket")
        self.assertEqual((out.glyphs, out.target), ((), None))
        self.assertEqual(out.unavailable, (("bracketBottom", "glyph-not-in-font"),))

    def test_transform_and_consumed_glyphs(self):
        out = self.resolver().resolve("pedal.Ped", {"followedBy": "pedal.."}).as_dict()
        self.assertEqual((out["glyph"], out["consumes"]), ("keyboardPedalPed", ["pedal.."]))
        out = self.resolver().resolve("scripts.arpeggio", {"direction": "none"}).as_dict()
        self.assertEqual(out["transform"], {"scale": 1, "rotate": 90})

    def test_bad_requests_are_data_errors(self):
        for name, context in (("brace", {"targetHeight": float("nan")}), (3, {}), ("dots.dot", {"x": 1}),
                              ("dots.dot", [])):
            with self.subTest(name=name, context=context), self.assertRaises(DataError):
                self.resolver().resolve(name, context)


class PolicyTest(Base):
    def test_same_gap_in_the_three_policies(self):
        font = self.without("noteheadBlack")
        expected = {"strict": ("none", None, ERROR), "unsupported": ("none", None, WARNING),
                    "fallback": ("font-fallback", "Emmentaler", WARNING)}
        for mode, (strategy, used, severity) in expected.items():
            with self.subTest(mode=mode):
                r = self.resolver(mode, font)
                out = r.resolve("noteheads.s2")
                self.assertEqual((out.strategy, out.font, out.reason),
                                 (strategy, used, "glyph-not-in-font"))
                self.assertEqual([n.diagnostic.severity for n in r.notices], [severity])
                if mode == "strict":
                    with self.assertRaises(DataError):
                        r.check()
                else:
                    r.check()

    def test_strict_accepts_what_needs_no_fallback(self):
        r = self.resolver("strict")
        self.assertEqual(r.resolve("noteheads.s2").strategy, "smufl-glyph")
        self.assertEqual(r.resolve("stems").strategy, "geometric")
        r.check()

    def test_font_fallback_is_not_geometric_fallback(self):
        r = self.resolver(font=self.without("bracketTop", "noteheadBlack"))
        glyph, drawn, design = (r.resolve(n) for n in ("noteheads.s2", "system-start-bracket", "ties"))
        self.assertEqual((glyph.strategy, glyph.font, glyph.glyph),
                         ("font-fallback", "Emmentaler", "noteheads.s2"))
        self.assertEqual((drawn.strategy, drawn.font, drawn.glyph), ("geometric-fallback", None, None))
        self.assertEqual((design.strategy, design.reason), ("geometric", "drawn-by-design"))
        self.assertEqual([x.is_fallback for x in (glyph, drawn, design)], [True, True, False])
        self.assertEqual(len(r.notices), 2)

    def test_geometric_by_design_in_every_policy(self):
        for mode in rs.POLICIES:
            r = self.resolver(mode)
            for rec in self.table.elements:
                if rec["status"] == "geometric":
                    self.assertEqual(r.resolve(rec["name"]).strategy, "geometric")
            self.assertEqual(r.notices, ())

    def test_unsupported_is_explicit(self):
        names = [e["name"] for e in self.table.elements if e["status"] == "unsupported"]
        self.assertTrue(names)
        for mode, strategy, notices in (("fallback", "font-fallback", 0), ("strict", "none", len(names)),
                                        ("unsupported", "none", len(names))):
            r = self.resolver(mode)
            for name in names:
                out = r.resolve(name)
                self.assertEqual((out.strategy, out.reason), (strategy, "no-smufl-equivalent"))
            self.assertEqual(len(r.notices), notices)       # level L0 is silent by default

    def test_substitutes_are_opt_in(self):
        name = "clefs.blackmensural.c"
        out = self.resolver().resolve(name)
        self.assertEqual((out.strategy, out.reason), ("font-fallback", "substitute-not-accepted"))
        r = self.resolver(allow_substitutes=True)
        out = r.resolve(name)
        self.assertEqual((out.strategy, out.reason, out.glyph),
                         ("smufl-substitute", "substitute-accepted", "mensuralCclef"))
        self.assertTrue(out.loss)
        self.assertIn(out.loss, r.notices[0].diagnostic.message)

    def test_policy_values(self):
        for args in (("loose",), ("strict", True), ("fallback", "yes"), (None,)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                rs.Policy(*args)

    def test_missing_context_and_unknown_elements(self):
        r = self.resolver()
        out = r.resolve("dots.dot")
        self.assertEqual((out.reason, out.missing_context), ("context-missing", ("role",)))
        out = r.resolve("noteheads.nope")
        self.assertEqual((out.reason, out.strategy), ("unknown-element", "font-fallback"))
        self.assertEqual([n.diagnostic.severity for n in r.notices], [WARNING] * 2)


class NoticeTest(Base):
    def test_one_notice_per_gap_with_its_occurrences(self):
        r = self.resolver(font=self.without("noteheadBlack", "noteheadHalf"))
        for name in ["noteheads.s2"] * 5 + ["noteheads.s1"] + ["noteheads.s2"] * 2:
            r.resolve(name)
        self.assertEqual([(n.diagnostic.pointer, n.occurrences) for n in r.notices],
                         [("/noteheads.s2", 7), ("/noteheads.s1", 1)])

    def test_different_missing_glyphs_of_one_element_are_different_notices(self):
        r = self.resolver(font=self.without("articAccentAbove", "articAccentBelow"))
        for _ in range(3):
            r.resolve("scripts.sforzato", {"direction": "up"})
            r.resolve("scripts.sforzato", {"direction": "down"})
        self.assertEqual([n.occurrences for n in r.notices], [3, 3])

    def test_both_spellings_of_a_name_are_one_gap(self):
        r = self.resolver(font=self.without("restDoubleWhole"))
        self.assertEqual(r.resolve("rests.M1"), r.resolve("rests.-1"))
        self.assertEqual([n.occurrences for n in r.notices], [2])


class FontTest(Base):
    def test_each_reason(self):
        glyph = self.registry.glyphs["noteheadBlack"]
        for options, reason in (({}, "glyph-not-in-font"), ({"boxes": False}, "glyph-not-in-cmap"),
                                ({"cmap": False}, "glyph-without-metrics")):
            self.assertEqual(self.without("noteheadBlack", **options).problem(glyph), reason)

    def test_metadata_alone_is_declared_as_such(self):
        view = fv.view(self.irs["bravura"])
        self.assertEqual((view.evidence, view.cmap, view.provenance["cmap"]), ("metadata", None, None))
        self.assertIsNone(view.problem(self.registry.glyphs["noteheadBlack"]))

    def test_blank_glyphs_of_petaluma_are_not_printable(self):
        blank = {f: {g.name for g in self.registry.glyphs.values()
                     if v.problem(g) == "glyph-blank"} for f, v in self.views.items()}
        self.assertEqual((blank["bravura"], blank["leland"]), (set(), {"noteheadNull"}))
        self.assertEqual(len(blank["petaluma"]), 31)    # controls and all the missing heads
        self.assertLess(set(BLANK), blank["petaluma"])

    def test_snapshot_of_other_metadata_is_refused(self):
        with self.assertRaises(DataError):
            fv.view(self.irs["bravura"], snapshot=fv.load_cmaps()["leland"])

    def test_malformed_snapshots(self):
        good = json.loads(fv.CMAPS.read_bytes())
        changes = [lambda d: d.update(kind="x"), lambda d: d.update(formatVersion=[2, 0]),
                   lambda d: d.update(fonts=[]), lambda d: d["fonts"].update(bravura=None),
                   lambda d: d["fonts"]["bravura"].pop("file"),
                   lambda d: d["fonts"]["bravura"].update(file="../x"),
                   lambda d: d["fonts"]["bravura"].update(sha256="0")]
        changes += [lambda d, c=c: d["fonts"]["bravura"].update(codepoints=c) for c in (
            [], "E000", ["E001", "E000"], ["E002-E001"], ["e000"], [57344], ["110000"], ["E000-E002", "E002"])]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "cmaps.json"
            for i, change in enumerate(changes):
                value = json.loads(json.dumps(good))
                change(value)
                path.write_text(json.dumps(value), encoding="utf-8")
                with self.subTest(change=i), self.assertRaises(DataError):
                    fv.load_cmaps(path)
            for raw in (b"", b"[", b'{"a": 1, "a": 2}', b"[]"):
                path.write_bytes(raw)
                with self.subTest(raw=raw), self.assertRaises(DataError):
                    fv.load_cmaps(path)

    def test_ranges_round_trip(self):
        self.assertEqual(fv.ranges({0xE000, 0xE001, 0xE050}), ["E000-E001", "E050"])
        for points, record in fv.load_cmaps().values():
            self.assertEqual(fv.ranges(points), record["codepoints"])

    def test_snapshot_against_the_pinned_files(self):
        try:
            data = tool.cmaps()
        except tool.Unavailable as exc:
            self.skipTest(f"pinned font files not in .cache: {exc}")
        self.assertEqual(fv.CMAPS.read_bytes(), data)
        for font in FONTS:
            path = tool.CACHE / "otf" / f"{tool.FONT_FILES[font]}.otf"
            view = fv.view(self.irs[font], font_file=path)
            self.assertEqual(view.cmap, self.views[font].cmap)
            self.assertEqual(view.provenance["cmap"]["from"], "font-file")


class CoverageTest(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.reports = {f: cov.report(cls.table, cls.registry, cls.views[f]) for f in FONTS}

    def test_the_denominator_is_the_inventory(self):
        """Counted from the inventory file itself, not from the mapping table."""
        inventory = json.loads(INVENTORY.read_bytes())
        # A geometric element exists in the versions of the source lines that draw it.
        items = [{"name": x.get("name", x.get("id")), "family": x["family"],
                  "versions": x.get("versions") or x["sites"][0]["lines"]}
                 for key in ("glyphs", "sizeSeries", "geometric") for x in inventory[key]]
        for version, total in (("2.26.0", 690), ("2.27.6", 694)):
            names = {x["name"] for x in items if version in x["versions"]}
            families = Counter(x["family"] for x in items if version in x["versions"])
            self.assertEqual(len(names), total)
            for report in self.reports.values():
                block = report["coverage"][version]
                self.assertEqual(block["denominator"], total)
                self.assertEqual({r["name"] for r in report["elements"] if version in r["versions"]}, names)
                self.assertEqual({f: x["denominator"] for f, x in block["byFamily"].items()}, families)

    def test_classes_partition_and_numerator(self):
        for report in self.reports.values():
            for version, block in report["coverage"].items():
                for part in (block, *block["byFamily"].values()):
                    self.assertEqual(sum(part["classes"].values()), part["denominator"])
                    self.assertEqual(part["numerator"],
                                     part["classes"]["covered"] + part["classes"]["contextual"])
                for key in ("numerator", "denominator"):
                    self.assertEqual(sum(f[key] for f in block["byFamily"].values()), block[key])

    def test_measured_numerators(self):
        got = {f: [c["numerator"] for c in r["coverage"].values()] for f, r in self.reports.items()}
        self.assertEqual(got, {"bravura": [572, 576], "leland": [173, 175], "petaluma": [376, 380]})

    def test_report_agrees_with_the_resolver(self):
        """Recount covered elements by asking the strict resolver for every declared case."""
        for font, report in self.reports.items():
            covered = {r["name"] for r in report["elements"] if r["class"] in cov.NUMERATOR}
            found = set()
            for rec in self.table.elements:
                if rec["status"] in ("geometric", "unsupported"):
                    continue
                r = self.resolver("strict", font)
                whens = [{k: mp.values_of(v)[0] for k, v in c["when"].items()}
                         for c in rec.get("cases", [{"when": {}}])]
                for when in whens:
                    r.resolve(rec["name"], {k: 4.0 if v == mp.ANY else v for k, v in when.items()})
                if not r.errors:
                    found.add(rec["name"])
            self.assertEqual(found, covered, font)

    def test_gaps_are_listed_by_name(self):
        unsupported = [e["name"] for e in self.table.elements if e["status"] == "unsupported"]
        for report in self.reports.values():
            rows = {r["name"]: r for r in report["elements"]}
            self.assertEqual([n for n, r in rows.items() if r["class"] == "unsupported"], unsupported)
            text = cov.markdown(report)
            for name, row in rows.items():
                if row["class"] not in cov.NUMERATOR:
                    self.assertIn(f"`{name}`", text)
                    self.assertEqual("fallback" in row, row["class"] != "geometric")
        self.assertEqual(self.reports["petaluma"]["unavailableGlyphs"]["glyph-blank"], BLANK)

    def test_document_matrix(self):
        text = (ROOT / "docs/implementation/contract/03.03-resolver.md").read_text(encoding="utf-8")
        for report in self.reports.values():
            for version, block in report["coverage"].items():
                cells = [f"{report['font']['name']} {report['font']['version']}", version,
                         block["numerator"], block["denominator"], cov.percent(block),
                         *block["classes"].values()]
                self.assertIn("| " + " | ".join(map(str, cells)) + " |", text)

    def test_percent_is_never_rounded_up(self):
        self.assertEqual(cov.percent({"numerator": 9999, "denominator": 10000}), "99.9 %")
        self.assertEqual(cov.percent({"numerator": 0, "denominator": 0}), "0.0 %")

    def test_versioned_reports_are_current(self):
        files = tool.reports()
        self.assertEqual({p.name for p in tool.REPORTS.iterdir()}, set(files))
        for name, data in files.items():
            self.assertEqual((tool.REPORTS / name).read_bytes(), data, name)
            json.loads(data) if name.endswith(".json") else data.decode("utf-8")


class DeterminismTest(Base):
    def test_hash_seed_does_not_matter(self):
        out = set()
        for seed in ("0", "1", "4242"):
            run = subprocess.run(
                [sys.executable, "-c", "import sys; sys.path[:0] = ['src', 'tools']\n"
                 "import hashlib, smufl_coverage as t\n"
                 "print({n: hashlib.sha256(d).hexdigest() for n, d in t.reports().items()})"],
                cwd=ROOT, env={**os.environ, "PYTHONHASHSEED": seed}, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            out.add(run.stdout)
        self.assertEqual(len(out), 1)

    def test_order_of_requests_does_not_change_results(self):
        names = [e["name"] for e in self.table.elements]
        a, c = self.resolver(font="leland"), self.resolver(font="leland")
        first = {n: a.resolve(n).as_dict() for n in names}
        second = {n: c.resolve(n).as_dict() for n in reversed(names)}
        self.assertEqual(first, second)
        self.assertEqual({n.diagnostic for n in a.notices}, {n.diagnostic for n in c.notices})


class CommandTest(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = cli.main(list(argv))
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_resolve(self):
        code, out, _ = self.run_cli("resolve", "--font", "bravura", "scripts.sforzato", "direction=up")
        value = json.loads(out)
        self.assertEqual((code, value["glyph"], value["codepoints"]),
                         (0, "articAccentAbove", {"articAccentAbove": "U+E4A0"}))

    def test_policies_and_exit_codes(self):
        for policy, code, strategy in (("strict", 1, "none"), ("fallback", 0, "font-fallback"),
                                       ("unsupported", 0, "none")):
            got, out, _ = self.run_cli("resolve", "--font", "leland", "--policy", policy,
                                       "noteheads.s0harmonic")
            self.assertEqual((got, json.loads(out)["strategy"]), (code, strategy))

    def test_usage_errors(self):
        for argv in (["x"], ["--font", "bravura", "--metadata", "x", "dots.dot"],
                     ["--font", "bravura", "brace", "targetHeight=nan"],
                     ["--font", "bravura", "dots.dot", "role"],
                     ["--font", "bravura", "--policy", "strict", "--allow-substitutes", "dots.dot"]):
            with self.subTest(argv=argv):
                self.assertEqual(self.run_cli("resolve", *argv)[0], 2)

    def test_coverage_writes_the_versioned_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            j, m = Path(tmp) / "a.json", Path(tmp) / "a.md"
            code, out, _ = self.run_cli("coverage", "--font", "leland", "--out", str(j), "--markdown", str(m))
            self.assertEqual(code, 0)
            self.assertIn("173/690", out)
            self.assertEqual(j.read_bytes(), (tool.REPORTS / "leland.json").read_bytes())
            self.assertEqual(m.read_bytes(), (tool.REPORTS / "leland.md").read_bytes())


if __name__ == "__main__":
    unittest.main()
