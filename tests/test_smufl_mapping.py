"""Checks for the LilyPond to SMuFL mapping (task 03.02)."""

import copy
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from smufl_core import mapping as mp  # noqa: E402
from smufl_core import safejson  # noqa: E402
from smufl_core.build import load_registry  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

spec = importlib.util.spec_from_file_location("smufl_mapping", ROOT / "tools/smufl_mapping.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

SPECIFICATION = ROOT / ".cache" / "smufl-spec"
SOURCES = {v: ROOT / ".cache" / "src" / f"lilypond-{v}" for v in ("2.26.0", "2.27.6")}
HAVE_FONTS = tool.SHEET_FONT.is_file() and all(tool.font_dir(v).is_dir() for v in SOURCES)
DENOMINATOR = {"2.26.0": 690, "2.27.6": 694}
BY_FAMILY = {
    "2.26.0": dict(noteheads=237, flags=59, clefs=58, accidentals=42, rests=36, articulations=10,
                   dynamics=8, ornaments=22, special=218),
    "2.27.6": dict(noteheads=237, flags=59, clefs=58, accidentals=42, rests=36, articulations=10,
                   dynamics=8, ornaments=22, special=222)}
# family -> exact, contextual, composite, geometric, fallback, unsupported (2.27.6)
MATRIX = {
    "noteheads": (171, 15, 23, 3, 20, 5), "flags": (34, 0, 0, 1, 0, 24),
    "clefs": (23, 19, 0, 0, 14, 2), "accidentals": (25, 12, 0, 0, 0, 5),
    "rests": (34, 0, 0, 1, 1, 0), "articulations": (6, 4, 0, 0, 0, 0),
    "dynamics": (7, 0, 0, 1, 0, 0), "ornaments": (20, 1, 0, 1, 0, 0),
    "special": (106, 80, 1, 17, 5, 13)}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load_registry()[0]
        cls.inventory = read(tool.INVENTORY)
        cls.rules = read(tool.RULES)
        cls.table = mp.load(tool.TABLE, cls.registry)
        cls.records = {r["name"]: r for r in cls.table.elements}

    def glyph(self, name, substitutes=False, **context):
        """The glyph chosen for a context, or the outcome if there is none."""
        found = self.table.lookup(name, context, allow_substitutes=substitutes)
        return found.target.glyph if found.outcome == "target" else found.outcome


class CoverageTest(Base):
    def test_every_element_classified_once(self):
        elements = {g["name"] for g in self.inventory["glyphs"]}
        elements |= {s["id"] for s in self.inventory["sizeSeries"]}
        elements |= {g["id"] for g in self.inventory["geometric"]}
        listed = [n for g in self.rules["groups"] for n in g["elements"]]
        self.assertEqual(Counter(listed), Counter(elements))
        self.assertEqual([r["name"] for r in self.table.elements], sorted(elements))

    def test_denominator_is_the_inventory_one(self):
        for version, total in DENOMINATOR.items():
            self.assertEqual(self.inventory["coverage"]["denominator"][version]["total"], total)
            coverage = self.table.data["coverage"][version]
            self.assertEqual(coverage["denominator"], total)
            self.assertEqual(sum(coverage["total"].values()), total)
            for family, count in BY_FAMILY[version].items():
                self.assertEqual(sum(coverage["byFamily"][family].values()), count, family)

    def test_matrix_by_family(self):
        """A change of status must be deliberate: it changes this table too."""
        matrix = self.table.data["coverage"]["2.27.6"]["byFamily"]
        self.assertEqual({f: tuple(row[s] for s in mp.STATUSES) for f, row in matrix.items()},
                         MATRIX)
        counted = Counter((r["family"], r["status"]) for r in self.table.elements)
        for family, row in matrix.items():
            for status, n in row.items():
                self.assertEqual(counted[family, status], n)

    def test_versions_follow_the_inventory(self):
        for g in self.inventory["glyphs"]:
            self.assertEqual(self.records[g["name"]]["versions"], list(g["versions"]))
            self.assertEqual(self.records[g["name"]]["family"], g["family"])

    def test_every_resolved_request_is_mapped(self):
        """Names built at run time from direction, duration and style lead to an element."""
        names = {n for r in self.inventory["requests"] for v in r["resolved"].values() for n in v}
        braces = {n for n in names if re.fullmatch(r"brace\d+", n)}
        self.assertEqual({n for n in names - braces if self.table.element(n) is None}, set())

    def test_dead_references_stay_outside(self):
        names = self.table.data["outsideDenominator"]["names"]
        self.assertEqual(len(names), 7)
        for name in names:
            self.assertNotIn(name, self.records)
            self.assertEqual(self.table.lookup(name).outcome, "unknown")


class SafetyTest(Base):
    """No silent or semantically wrong substitution."""

    def test_invariants(self):
        for rec in self.table.elements:
            self.assertEqual(mp.element_problems(rec, self.registry.glyphs, self.table.facets,
                                                 self.records), [], rec["name"])

    def test_reason_and_reference_for_every_group(self):
        for gid, group in self.table.data["groups"].items():
            self.assertGreater(len(group["reason"]), 5, gid)
            self.assertTrue(group["specRefs"], gid)
            for r in group.get("rejected", []):
                self.assertIn(r["glyph"], self.registry.glyphs)
                self.assertTrue(r["reason"], gid)

    def test_rejected_candidates_are_not_targets_of_the_same_element(self):
        """Groups may list a candidate rejected for one element and used for another."""
        shared = {("rests-mensural-maxima", "mensuralRestLongaPerfecta"),
                  ("half-open", "brassMuteHalfClosed"), ("accidentals-ancient", "medRenFlatHardB"),
                  ("figured-bass-raised", "figbass7Raised2"), ("custodes-hufnagel-down",
                                                               "mensuralCustosCheckmark")}
        for gid, glyph in shared:
            self.assertIn(glyph, {r["glyph"] for r in self.table.data["groups"][gid]["rejected"]})
            for rec in self.table.elements:
                if rec["group"] == gid:
                    self.assertNotIn(glyph, json.dumps({k: v for k, v in rec.items()}))

    def test_substitutes_need_consent_and_state_the_loss(self):
        fallbacks = [r for r in self.table.elements if r["status"] == "fallback"]
        self.assertEqual(len(fallbacks), 40)
        for rec in fallbacks:
            refused = self.table.lookup(rec["name"])
            self.assertEqual((refused.outcome, refused.target), ("substitute", None))
            self.assertTrue(refused.loss)
            accepted = self.table.lookup(rec["name"], allow_substitutes=True)
            self.assertEqual(accepted.outcome, "target")
            self.assertEqual(accepted.loss, refused.loss)

    def test_unsupported_and_geometric_never_give_a_glyph(self):
        for rec in self.table.elements:
            if rec["status"] in ("unsupported", "geometric"):
                found = self.table.lookup(rec["name"], allow_substitutes=True)
                self.assertEqual((found.outcome, found.target), (rec["status"], None))

    def test_no_default_case(self):
        """Without context a contextual element gives nothing, unless its name implies it."""
        for rec in self.table.elements:
            if rec["status"] != "contextual":
                continue
            found = self.table.lookup(rec["name"], allow_substitutes=True)
            if found.outcome == "target":
                self.assertEqual(rec.get("implied"), {"size": "change"}, rec["name"])
            else:
                self.assertEqual(found.outcome, "needs-context", rec["name"])
                self.assertTrue(found.missing)

    def test_semantically_wrong_neighbours(self):
        """Pairs that look or sound right and are not; each was a real candidate."""
        wrong = {
            "rests.M3mensural": "mensuralRestLongaPerfecta",
            "figbass.sevenstroked": "figbass7Raised2",
            "accidentals.vaticanaM1": "medRenFlatHardB",
            "scripts.halfopen": "brassMuteHalfClosed",
            "scripts.rvarcomma": "caesuraSingleStroke",
            "scripts.uportato": "articTenutoStaccatoAbove",
            "scripts.dportato": "articTenutoStaccatoBelow",
            "noteheads.sM2ligmensural": "mensuralNoteheadLongaWhite",
            "noteheads.u0arrow": "noteheadLargeArrowUpWhole",
            "noteheads.smedicaea.virga": "chantPunctumVirga",
            "noteheads.shufnagel.punctum": "chantPunctum",
            "hyphen": "timeSigMinus",
            "period": "augmentationDot",
            "accidentals.flatflat.slash": "accidentalThreeQuarterTonesFlatZimmermann",
        }
        for name, glyph in wrong.items():
            rec = self.records[name]
            used = [g for t in [rec] + rec.get("cases", []) for g in tool._glyphs(t)]
            self.assertNotIn(glyph, used, name)

    def test_names_only_no_codepoints(self):
        """Codepoints live in the registry; neither rules, table nor code repeat them."""
        for path in (tool.RULES, tool.TABLE, ROOT / "src/smufl_core/mapping.py",
                     ROOT / "tools/smufl_mapping.py"):
            text = path.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"(?i)(u\+|\\u|0x|uni)[ef][0-9a-f]{3}\b", path.name)
            self.assertFalse([c for c in text if 0xE000 <= ord(c) <= 0xF8FF], path.name)

    def test_targets_are_never_font_specific(self):
        for rec in self.table.elements:
            for target in [rec] + rec.get("cases", []):
                for glyph in tool._glyphs(target):
                    self.assertIn(glyph, self.registry.glyphs)


class ContextTest(Base):
    def test_direction(self):
        self.assertEqual(self.glyph("scripts.staccato", direction="up"), "articStaccatoAbove")
        self.assertEqual(self.glyph("scripts.staccato", direction="down"), "articStaccatoBelow")
        self.assertEqual(self.glyph("scripts.staccato", direction="none"), "no-case")
        self.assertEqual(self.glyph("scripts.staccato"), "needs-context")
        self.assertEqual(self.glyph("scripts.arpeggio", direction="none"), "wiggleArpeggiatoUp")

    def test_direction_in_the_name(self):
        self.assertEqual(self.glyph("scripts.ufermata"), "fermataAbove")
        self.assertEqual(self.glyph("scripts.dfermata"), "fermataBelow")
        # script.scm prints uportato below the note: dot above, line below
        self.assertEqual(self.glyph("scripts.uportato"), "articTenutoStaccatoBelow")
        self.assertEqual(self.glyph("flags.u3"), "flag8thUp")
        self.assertEqual(self.glyph("flags.d10"), "flag1024thDown")

    def test_duration(self):
        for log, suffix in ((-1, "DoubleWhole"), (0, "Whole"), (1, "Half")):
            self.assertEqual(self.glyph("noteheads.d0arrow", duration=log),
                             "noteheadLargeArrowUp" + suffix)
        self.assertEqual(self.glyph("noteheads.d0arrow", duration=2), "no-case")
        self.assertEqual(self.glyph("noteheads.d0arrow", duration="0"), "no-case")
        self.assertEqual(self.glyph("noteheads.d0arrow", duration=True), "no-case")

    def test_style_decides_whether_duration_matters(self):
        head = "noteheads.s0harmonic"
        self.assertEqual(self.glyph(head, style="harmonic"), "noteheadDiamondWhite")
        self.assertEqual(self.glyph(head, style="harmonic-mixed", duration=1),
                         "noteheadDiamondHalf")
        found = self.table.lookup(head, {"style": "harmonic-mixed"})
        self.assertEqual((found.outcome, found.missing), ("needs-context", ("duration",)))
        self.assertEqual(self.table.lookup(head).missing, ("duration", "style"))

    def test_notation(self):
        self.assertEqual(self.glyph("noteheads.s0mensural", notation="mensural"),
                         "mensuralWhiteSemibrevis")
        self.assertEqual(self.glyph("noteheads.s0mensural", notation="common"),
                         "noteheadDiamondWhole")
        self.assertEqual(self.glyph("noteheads.sM1neomensural", notation="common"),
                         "noteheadDoubleWholeSquare")

    def test_alteration_table(self):
        for table, flat, sharp in (
                ("standard", "accidentalFlat", "accidentalSharp"),
                ("arabic", "accidentalFlat", "accidentalSharp"),
                ("makam", "accidentalKucukMucennebFlat", "accidentalBakiyeSharp"),
                ("turkish-makam", "accidentalKucukMucennebFlat", "accidentalBakiyeSharp")):
            self.assertEqual(self.glyph("accidentals.flat", alterationTable=table), flat)
            self.assertEqual(self.glyph("accidentals.sharp", alterationTable=table), sharp)
        self.assertEqual(self.glyph("accidentals.flat"), "needs-context")

    def test_alterations_without_a_smufl_sign(self):
        """makam.ly draws -5/18 with the koma flat: the sign would state another interval."""
        flat = "accidentals.mirroredflat"
        self.assertEqual(self.glyph(flat, alterationTable="makam", alteration="-1/9"),
                         "accidentalKomaFlat")
        self.assertEqual(self.glyph(flat, alterationTable="makam", alteration="-5/18"), "no-case")
        self.assertEqual(self.glyph(flat, alterationTable="makam"), "needs-context")
        self.assertEqual(self.glyph("accidentals.sharp.arrowdown",
                                    alterationTable="turkish-makam", alteration="4/12"), "no-case")

    def test_size(self):
        for name in ("clefs.C", "clefs.F", "clefs.G"):
            small = name[6:].lower() + "ClefChange"
            self.assertEqual(self.glyph(name + "_change"), small)
        found = self.table.lookup("clefs.percussion_change")
        self.assertEqual((found.target.glyph, found.target.scale), ("unpitchedPercussionClef1", .8))
        self.assertEqual(self.table.lookup("clefs.percussion").target.scale, 1)
        brace = self.table.lookup("brace", {"targetHeight": 12})
        self.assertEqual((brace.target.glyph, brace.target.scale), ("brace", "target-height"))
        self.assertEqual(self.table.lookup("brace").missing, ("targetHeight",))

    def test_scale_of_clef_changes_matches_the_fonts(self):
        ink = {n: g["ink"] for n, g in read(tool.METRICS)["glyphs"].items()}
        seen = 0
        for name, rec in self.records.items():
            if not name.endswith("_change") or "cases" not in rec:
                continue
            full, small = ink[name[:-len("_change")]], ink[name]
            for case in rec["cases"]:
                self.assertAlmostEqual((small[2] - small[0]) / (full[2] - full[0]),
                                       case["scale"], delta=0.03, msg=name)
                seen += 1
        self.assertEqual(seen, 26)

    def test_implied_context_cannot_be_contradicted(self):
        self.assertEqual(self.glyph("clefs.tab_change", staffLines=6), "6stringTabClef")
        self.assertEqual(self.glyph("clefs.tab", staffLines=5), "no-case")
        table = copy.deepcopy(self.table)
        table.data["facets"]["size"]["values"].append("full")
        self.assertEqual(table.lookup("clefs.GG_change", {"size": "full"}).outcome, "no-case")

    def test_role(self):
        for role, glyph in (("time-signature", "timeSig4"), ("figured-bass", "figbass4"),
                            ("fingering", "fingering4"), ("volta", "no-case")):
            self.assertEqual(self.glyph("four", role=role), glyph)
        self.assertEqual(self.glyph("dots.dot", role="repeat"), "repeatDot")
        self.assertEqual(self.glyph("scripts.uupbow", role="breath-mark"), "breathMarkUpbow")

    def test_ambiguous_signs_need_the_technique(self):
        self.assertEqual(self.glyph("scripts.stopped"), "needs-context")
        self.assertEqual(self.glyph("scripts.stopped", technique="brass-mute"), "brassMuteClosed")
        self.assertEqual(self.glyph("scripts.open", technique="open-string"), "fingering0")

    def test_case_with_a_mirrored_drawing_is_declared(self):
        up = self.table.lookup("scripts.uaccentus", {"direction": "up"})
        self.assertEqual((up.target.glyph, up.loss), ("chantAccentusAbove", None))
        self.assertEqual(self.glyph("scripts.uaccentus", direction="down"), "substitute")
        self.assertEqual(self.glyph("scripts.uaccentus", substitutes=True, direction="down"),
                         "chantAccentusBelow")

    def test_unknown_facet_is_an_error(self):
        with self.assertRaises(ValueError):
            self.table.lookup("clefs.G", {"colour": "red"})


class CorrespondenceTest(Base):
    def test_many_to_one(self):
        shared = self.table.data["sharedTargets"]
        self.assertEqual(shared["mensuralGclefPetrucci"],
                         ["clefs.mensural.g", "clefs.mensural.g_change", "clefs.petrucci.g",
                          "clefs.petrucci.g_change"])
        self.assertIn("timesig.C44.text", shared["timeSigCommon"])
        expected = {}
        for rec in self.table.elements:
            for target in [rec] + rec.get("cases", []):
                for glyph in tool._glyphs(target):
                    expected.setdefault(glyph, set()).add(rec["name"])
        self.assertEqual(shared, {g: sorted(n) for g, n in expected.items() if len(n) > 1})

    def test_one_to_many(self):
        rec = self.records["scripts.stopped"]
        self.assertEqual(len({c["glyph"] for c in rec["cases"]}), 3)

    def test_name_aliases(self):
        """``find_by_name`` turns ``-`` into ``M``: both spellings are one element."""
        self.assertIs(self.table.element("noteheads.s-1"), self.table.element("noteheads.sM1"))
        self.assertEqual(self.glyph("rests.-2"), "restLonga")
        self.assertEqual(self.glyph("scripts.arpeggio.arrow.-1"), "wiggleArpeggiatoDownArrow")
        self.assertEqual(self.table.lookup("noteheads.s-1").name, "noteheads.sM1")

    def test_elements_without_glyph_keep_their_hyphen(self):
        for g in self.inventory["geometric"]:
            self.assertEqual(self.table.lookup(g["id"]).name, g["id"])

    def test_design_alternates_share_the_meaning(self):
        base = [c["glyph"] for c in self.records["four"]["cases"]]
        for name in ("four.alt", "fixedwidth.four", "fattened.four", "fattened.fixedwidth.four.alt"):
            self.assertEqual([c["glyph"] for c in self.records[name]["cases"]], base)

    def test_missing_elements(self):
        for name in ("", "clefs.H", "noteheads.s5", "gClef", "clefs.G ", "CLEFS.G"):
            self.assertEqual(self.table.lookup(name).outcome, "unknown", name)
            self.assertIsNone(self.table.element(name))

    def test_composites(self):
        longa = self.table.lookup("noteheads.uM2").target
        self.assertIsNone(longa.glyph)
        self.assertEqual(longa.glyphs, ("noteheadDoubleWhole",))
        self.assertEqual([p["direction"] for p in longa.recipe if p.get("primitive") == "stem"],
                         ["up"])
        down = self.table.lookup("noteheads.dM2").target.recipe[1]
        self.assertEqual((down["side"], down["direction"]), ("left", "down"))
        neume = self.table.lookup("noteheads.svaticana.cephalicus").target
        self.assertEqual(neume.glyphs, ("chantConnectingLineAsc3rd", "chantAuctumDesc"))
        bracket = self.table.lookup("system-start-bracket").target
        self.assertEqual(bracket.glyphs, ("bracketTop", "bracketBottom"))

    def test_composite_in_context(self):
        mark = self.table.lookup("pedal.Ped", {"followedBy": "pedal.."}).target
        self.assertEqual((mark.glyph, mark.consumes), ("keyboardPedalPed", ("pedal..",)))
        letters = self.table.lookup("pedal.Ped", {"followedBy": "other"}).target
        self.assertEqual(letters.glyphs, ("keyboardPedalP", "keyboardPedalE", "keyboardPedalD"))
        self.assertEqual(letters.consumes, ())
        slashes = self.table.lookup("percent-repeats", {"repeatUnit": "beat"}).target
        self.assertEqual(slashes.recipe[0]["repeat"], "slash-count")

    def test_arpeggio_is_rotated(self):
        for name in ("scripts.arpeggio.arrow.1", "scripts.arpeggio.arrow.M1"):
            self.assertEqual(self.table.lookup(name).target.rotate, 90)


class DimensionsTest(Base):
    """Meaning, drawing and metrics are three answers, not one."""

    def test_exact_does_not_claim_the_metrics(self):
        seen = {(m["bravura"], rec["graphic"]) for rec in self.table.elements
                if rec["status"] == "exact" for m in rec["metric"].values()}
        for metric in ("compatible", "repositioned", "different-size"):
            self.assertIn((metric, "same"), seen)

    def test_metrics_do_not_decide_the_status(self):
        """Same table but for the metric field if every measured box changes."""
        metrics = read(tool.METRICS)
        for g in metrics["glyphs"].values():
            g["ink"] = [0.0, 0.0, 9.0, 9.0]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "metrics.json"
            path.write_text(json.dumps(metrics), encoding="utf-8")
            other = json.loads(tool.generate(metrics_path=path))

        def bare(table):
            return [{k: v for k, v in r.items() if k != "metric"} for r in table["elements"]]
        self.assertEqual(bare(other), bare(self.table.data))
        self.assertEqual(other["coverage"], self.table.data["coverage"])

    def test_classes(self):
        box = (0.0, -0.5, 1.2, 0.5)
        for other, expected in (
                ((0.1, -0.5, 1.3, 0.5), "compatible"),
                ((0.5, 0.0, 1.7, 1.0), "repositioned"),
                ((0.0, -0.5, 1.35, 0.5), "different-size"),
                ((0.0, -1.0, 2.4, 1.0), "different-size")):
            self.assertEqual(tool.compare_boxes(box, other), expected, other)
        self.assertEqual(tool._transform((0, 0, 2, 1), 2, 90), (-2, 0, 0, 4))

    def test_every_single_glyph_target_is_measured(self):
        for rec in self.table.elements:
            for target in [rec] + rec.get("cases", []):
                if "glyph" in target and rec["name"] not in ("brace", "percent-repeats"):
                    self.assertEqual(set(rec["metric"][target["glyph"]]),
                                     set(tool.REFERENCE_FONTS), rec["name"])


class ValidationTest(Base):
    def problems(self, name, **changes):
        rec = copy.deepcopy(self.records[name])
        for key, value in changes.items():
            if value is None:
                rec.pop(key, None)
            else:
                rec[key] = value
        return " / ".join(mp.element_problems(rec, self.registry.glyphs, self.table.facets,
                                              self.records))

    def test_invariants_reject_wrong_records(self):
        for name, changes, message in (
                ("clefs.G", {"glyph": "gClefFoo"}, "not a SMuFL glyph name"),
                ("clefs.G", {"semantic": "none"}, "same meaning"),
                ("clefs.G", {"graphic": "different"}, "is a fallback"),
                ("clefs.G", {"loss": "x"}, "loss outside"),
                ("clefs.G", {"status": "contextual"}, "requires cases"),
                ("clefs.G", {"status": "composite"}, "requires a recipe"),
                ("clefs.G", {"codepoint": 1}, "unknown keys"),
                ("clefs.G", {"scale": 0}, "invalid scale"),
                ("clefs.varC", {"loss": None}, "documents what is lost"),
                ("stems", {"glyph": "stem"}, "have no target"),
                ("accordion.oldEE", {"semantic": "equivalent"}, "requires semantic none"),
                ("noteheads.uM2", {"status": "exact"}, "exact means one glyph"),
                ("noteheads.uM2", {"recipe": [{"primitive": "stem"}]}, "is geometric"),
                ("dots.dot", {"cases": [{"when": {}, "glyph": "augmentationDot"}]}, "default"),
                ("dots.dot", {"cases": [{"when": {"role": "x"}, "glyph": "augmentationDot"}]},
                 "outside the vocabulary"),
                ("dots.dot", {"cases": [{"when": {"role": "repeat"}, "glyph": "repeatDot"},
                                        {"when": {"direction": "up"}, "glyph": "repeatDot"}]},
                 "can both apply")):
            self.assertIn(message, self.problems(name, **changes), (name, changes))
        self.assertEqual(self.problems("clefs.G"), "")

    def parse(self, change):
        value = read(tool.TABLE)
        change(value)
        return mp.parse(json.dumps(value).encode(), "table", self.registry)

    def test_loader_rejects(self):
        def put(*path, value):
            def change(table):
                for key in path[:-1]:
                    table = table[key]
                table[path[-1]] = value
            return change
        for change, code in (
                (put("kind", value="x"), "mapping-kind"),
                (put("formatVersion", value=[2, 0]), "mapping-version"),
                (put("smuflVersion", value="1.3"), "mapping-smufl-version"),
                (put("elements", value={}), "mapping-structure"),
                (put("elements", 0, "glyph", value="nope"), "mapping-element"),
                (put("elements", 0, "cases", value=3), "mapping-element"),
                (put("elements", 0, "group", value="nope"), "mapping-element"),
                (lambda t: t["elements"].append(t["elements"][0]), "mapping-duplicate")):
            with self.assertRaises(DataError) as caught:
                self.parse(change)
            self.assertIn(code, [d.code for d in caught.exception.diagnostics])
        with self.assertRaises(DataError):
            mp.parse(b'{"kind": "lilypond-smufl-mapping", "kind": 1}', "table", self.registry)

    def generate(self, change):
        rules = copy.deepcopy(self.rules)
        change({g["id"]: g for g in rules["groups"]}, rules)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rules.json"
            path.write_text(json.dumps(rules), encoding="utf-8")
            with self.assertRaises(tool.MappingError) as caught:
                tool.generate(rules_path=path)
        return str(caught.exception)

    def test_generator_rejects_incomplete_or_ambiguous_rules(self):
        def drop(groups, _):
            del groups["clefs-standard"]["elements"]["clefs.G"]

        def twice(groups, _):
            groups["clefs-other"]["elements"]["clefs.G"] = "gClef"

        def unknown(groups, _):
            groups["clefs-standard"]["elements"]["clefs.H"] = "gClef"

        def unjustified(groups, _):
            groups["clefs-standard"]["reason"] = ""

        def typo(groups, _):
            groups["clefs-standard"]["rejected"] = [{"glyph": "gClefX", "reason": "x"}]

        def stale(_, rules):
            rules["facets"]["role"]["values"].append("unused")
        for change, message in ((drop, "clefs.G: in the inventory but not classified"),
                                (twice, "clefs.G: in groups"), (unknown, "not in the inventory"),
                                (unjustified, "mandatory"), (typo, "not a SMuFL glyph"),
                                (stale, "never used")):
            self.assertIn(message, self.generate(change))

    def test_denominator_cannot_be_reduced(self):
        """Removing an element from the inventory does not raise the coverage: it fails."""
        inventory = copy.deepcopy(self.inventory)
        inventory["glyphs"] = [g for g in inventory["glyphs"] if g["name"] != "accordion.oldEE"]
        rules = copy.deepcopy(self.rules)
        rules["groups"] = [g for g in rules["groups"] if g["id"] != "accordion-old-ee"]
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / "i.json", Path(tmp) / "r.json"]
            for path, value in zip(paths, (inventory, rules)):
                path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(tool.MappingError, "classified"):
                tool.generate(rules_path=paths[1], inventory_path=paths[0])


class GenerationTest(Base):
    def test_table_is_current(self):
        self.assertEqual(tool.generate(), tool.TABLE.read_bytes(),
                         "run tools/smufl_mapping.py generate")

    def test_inputs_are_bound(self):
        for name, digest in self.table.data["inputs"].items():
            self.assertEqual(hashlib.sha256((ROOT / name).read_bytes()).hexdigest(), digest, name)

    def test_hash_seed_independence(self):
        digests = set()
        for seed in ("0", "4242"):
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "table.json"
                subprocess.run([sys.executable, str(ROOT / "tools/smufl_mapping.py"), "generate",
                                "--out", str(out)], check=True, stdout=subprocess.DEVNULL,
                               env={**os.environ, "PYTHONHASHSEED": seed})
                digests.add(hashlib.sha256(out.read_bytes()).hexdigest())
        self.assertEqual(digests, {hashlib.sha256(tool.TABLE.read_bytes()).hexdigest()})

    def test_order_of_the_rules_does_not_matter(self):
        rules = copy.deepcopy(self.rules)
        rules["groups"].reverse()
        for g in rules["groups"]:
            g["elements"] = dict(reversed(list(g["elements"].items())))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rules.json"
            path.write_text(json.dumps(rules), encoding="utf-8")
            table = json.loads(tool.generate(rules_path=path))
        expected = read(tool.TABLE)
        for value in (table, expected):
            del value["inputs"]
            for group in value["groups"].values():
                group.get("rejected", []).sort(key=lambda r: r["glyph"])
        self.assertEqual(table, expected)

    def test_command_line(self):
        def run(*args):
            return subprocess.run([sys.executable, str(ROOT / "tools/smufl_mapping.py"), *args],
                                  capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(run("check").returncode, 0)
        self.assertIn("| **totale** | 426 |", run("summary").stdout)
        found = run("lookup", "noteheads.d0arrow", "duration=1")
        self.assertEqual(found.returncode, 0)
        self.assertIn("noteheadLargeArrowUpHalf", found.stdout)
        self.assertEqual(run("lookup", "clefs.varC").returncode, 1)
        self.assertEqual(run("lookup", "clefs.G", "colour=red").returncode, 2)

    def test_document_matrix(self):
        """The tables of the document are the output of ``summary``."""
        text = (ROOT / "docs/implementation/contract/03.02-mapping.md").read_text(encoding="utf-8")
        for line in tool.summary(tool.TABLE.read_bytes()).splitlines():
            if line.startswith("|"):
                self.assertIn(line, text)


class EvidenceTest(Base):
    def test_sheets_show_every_non_trivial_pair(self):
        """What was compared is what the table says; drawings only for reviewed families."""
        shown = {}
        for path in sorted(tool.SHEETS.glob("*.svg")):
            for node in ElementTree.parse(path).iter("{http://www.w3.org/2000/svg}g"):
                shown[node.get("data-element")] = node.get("data-targets")
                self.assertGreater(len(list(node)), 3)
        drawn = {g["name"] for g in self.inventory["glyphs"]}
        expected = {r["name"]: " ".join(t[0] for t in tool.sheet_targets(r))
                    for r in self.table.elements if tool.needs_review(r) and r["name"] in drawn}
        self.assertEqual(shown, expected)
        self.assertGreater(len(shown), 500)

    @unittest.skipUnless(SPECIFICATION.is_dir(), "SMuFL specification not in .cache")
    def test_specification_references(self):
        root = SPECIFICATION / self.table.data["specification"]["root"]
        for gid, group in self.table.data["groups"].items():
            for ref in group["specRefs"]:
                self.assertTrue((root / ref).is_file(), f"{gid}: {ref}")

    @unittest.skipUnless(all(p.is_dir() for p in SOURCES.values()),
                         "LilyPond sources not in .cache")
    def test_lilypond_references(self):
        for gid, group in self.table.data["groups"].items():
            for ref in group["lilypondRefs"]:
                name, anchor = ref.split(":", 1)
                for version, root in SOURCES.items():
                    text = (root / name).read_text(encoding="utf-8", errors="replace")
                    self.assertIn(anchor, text, f"{gid}: {ref} in {version}")

    @unittest.skipUnless(HAVE_FONTS, "pinned fonts not in .cache")
    def test_measurements_and_sheets_are_current(self):
        self.assertEqual(tool.measure(), tool.METRICS.read_bytes())
        for name, data in tool.sheets().items():
            self.assertEqual((tool.SHEETS / name).read_bytes(), data, name)

    @unittest.skipUnless(HAVE_FONTS, "pinned fonts not in .cache")
    def test_outlines_against_fonttools(self):
        try:
            from fontTools.pens.boundsPen import BoundsPen
            from fontTools.ttLib import TTFont
        except ImportError:
            self.skipTest("fontTools (optional oracle) not installed")
        from cff_outline import Outlines
        for path in (tool.font_dir("2.27.6") / "emmentaler-20.otf", tool.SHEET_FONT):
            mine, theirs = Outlines(path), TTFont(path)
            glyphs = theirs.getGlyphSet()
            for name in mine.names:
                pen = BoundsPen(glyphs)
                glyphs[name].draw(pen)
                ink = mine.ink(name)
                self.assertEqual(ink is None, pen.bounds is None, name)
                for a, b in zip(ink or (), pen.bounds or ()):
                    self.assertAlmostEqual(a, b * 4 / mine.units, places=6, msg=name)


if __name__ == "__main__":
    unittest.main()
