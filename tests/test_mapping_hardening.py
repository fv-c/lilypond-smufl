"""Malformed tables and requests given to the mapping loader (consolidation of 03.02)."""

import copy
import json
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import mapping as mp  # noqa: E402
from smufl_core.build import load_registry  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

TABLE = ROOT / "data" / "mapping" / "lilypond-smufl.json"
DROP = object()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load_registry()[0]
        cls.bytes = TABLE.read_bytes()
        cls.value = json.loads(cls.bytes)
        cls.index = {r["name"]: i for i, r in enumerate(cls.value["elements"])}
        cls.table = mp.load(TABLE, cls.registry)

    def changed(self, *path, value):
        """A copy of the table with one value replaced or dropped; a name selects an element."""
        table = copy.deepcopy(self.value)
        node = table
        if path[0] in self.index:
            path = ("elements", self.index[path[0]], *path[1:])
        for key in path[:-1]:
            node = node[key]
        if value is DROP:
            del node[path[-1]]
        else:
            node[path[-1]] = value
        return table

    def codes(self, table):
        data = table if isinstance(table, bytes) else json.dumps(table).encode()
        with self.assertRaises(DataError) as caught:
            mp.parse(data, "table", self.registry)
        self.assertTrue(caught.exception.diagnostics)
        return {d.code for d in caught.exception.diagnostics}


class VersionTest(Base):
    def test_only_the_known_version(self):
        major, minor = mp.FORMAT_VERSION
        for wrong in ([major], [major, minor, 0], [major, minor + 1], [major, minor - 1],
                      [major + 1, minor], [major, "1"], [True, minor], [float(major), minor],
                      [major, None], [[major], minor], f"{major}.{minor}", major, None, {}, []):
            with self.subTest(version=wrong):
                self.assertEqual(self.codes(self.changed("formatVersion", value=wrong)),
                                 {"mapping-version"})
        self.assertEqual(self.codes(self.changed("formatVersion", value=DROP)), {"mapping-version"})


class RecipeTest(Base):
    STEM, NEUME, BRACKET = ("noteheads.dM2", "noteheads.svaticana.cephalicus", "system-start-bracket")

    def test_wrong_parts(self):
        stem = {"primitive": "stem", "side": "left", "direction": "down", "length": "element-bbox"}
        glyph = {"glyph": "noteheadDoubleWhole"}
        for name, recipe in (
                ("side outside the vocabulary", [glyph, {**stem, "side": "middle"}]),
                ("side of another type", [glyph, {**stem, "side": 3}]),
                ("unhashable direction", [glyph, {**stem, "direction": ["down"]}]),
                ("numeric length", [glyph, {**stem, "length": -1}]),
                ("missing length", [glyph, {k: v for k, v in stem.items() if k != "length"}]),
                ("missing side", [glyph, {k: v for k, v in stem.items() if k != "side"}]),
                ("field of another primitive", [glyph, {"primitive": "rectangle", "side": "left",
                                                        "length": "staff-group"}]),
                ("length of another primitive", [glyph, {**stem, "length": "staff-group"}]),
                ("glyph field on a primitive", [glyph, {**stem, "repeat": 2}]),
                ("primitive field on a glyph", [{**glyph, "side": "left"}, stem]),
                ("unknown primitive", [glyph, {"primitive": "circle"}]),
                ("unhashable primitive", [glyph, {"primitive": {}}]),
                ("stem without a head", [stem, glyph]),
                ("two stems", [glyph, stem, stem]),
                ("glyph and primitive", [{**glyph, **stem}]),
                ("neither", [glyph, {}]),
                ("unknown glyph", [{"glyph": "noteheadFoo"}, stem]),
                ("unhashable glyph", [{"glyph": ["noteheadBlack"]}, stem]),
                ("text steps", [{**glyph, "staffSteps": "1"}, stem]),
                ("boolean steps", [{**glyph, "staffSteps": True}, stem]),
                ("fractional steps", [{**glyph, "staffSteps": 0.5}, stem]),
                ("far steps", [{**glyph, "staffSteps": 65}, stem]),
                ("negative repeat", [{**glyph, "repeat": -4}, stem]),
                ("single repeat", [{**glyph, "repeat": 1}, stem]),
                ("huge repeat", [{**glyph, "repeat": 10 ** 9}, stem]),
                ("unknown repeat", [{**glyph, "repeat": "many"}, stem]),
                ("only primitives", [{"primitive": "rectangle", "length": "staff-group"}]),
                ("one plain glyph", [glyph]),
                ("too many parts", [glyph] * (mp.MAX_PARTS + 1)),
                ("empty", []), ("object", {}), ("text", "stem"), ("parts not objects", ["a", "b"])):
            with self.subTest(name):
                self.assertEqual(self.codes(self.changed(self.STEM, "recipe", value=recipe)),
                                 {"mapping-element"})

    def test_recipes_inside_cases(self):
        table = self.changed("percent-repeats", "cases", 2, "recipe",
                             value=[{"glyph": "repeatBarSlash", "repeat": 0}])
        self.assertEqual(self.codes(table), {"mapping-element"})

    def test_declared_recipes_are_accepted(self):
        seen = {p.get("primitive", "glyph") for r in self.table.elements
                for t in [r] + r.get("cases", []) for p in t.get("recipe", [])}
        self.assertEqual(seen, {"glyph", *mp.PRIMITIVES})
        for name in (self.STEM, self.NEUME, self.BRACKET):
            self.assertEqual(self.table.lookup(name).outcome, "target")


class StructureTest(Base):
    def test_table(self):
        for path, value, code in (
                (("elements",), {}, "mapping-structure"), (("elements",), [], "mapping-structure"),
                (("facets",), [], "mapping-structure"), (("groups",), None, "mapping-structure"),
                (("coverage",), DROP, "mapping-structure"), (("extra",), 1, "mapping-structure"),
                (("inputs", "x"), "abc", "mapping-structure"),
                (("sharedTargets", "gClef"), ["nope"], "mapping-structure"),
                (("outsideDenominator", "names"), ["clefs.G"], "mapping-structure"),
                (("elements", 0), 3, "mapping-structure"),
                (("elements", 0, "name"), 3, "mapping-structure"),
                (("facets", "direction", "type"), 3, "mapping-facet"),
                (("facets", "direction", "values"), [["up"]], "mapping-facet"),
                (("facets", "direction", "values"), ["up", "up", "down", "none"], "mapping-facet"),
                (("facets", "duration", "values"), [-1, 0, True], "mapping-facet"),
                (("facets", "alteration", "values"), ["2/4"], "mapping-facet"),
                (("facets", "targetHeight", "values"), [12], "mapping-facet"),
                (("groups", "clefs-standard"), 3, "mapping-group"),
                (("groups", "clefs-standard", "reason"), "", "mapping-group"),
                (("groups", "clefs-standard", "specRefs"), [], "mapping-group"),
                (("groups", "clefs-standard", "rejected"), [{"glyph": []}], "mapping-group")):
            with self.subTest(path=path, value=value):
                self.assertEqual(self.codes(self.changed(*path, value=value)), {code})

    def test_elements(self):
        for path, value in (
                (("clefs.G", "glyph"), ["gClef"]), (("clefs.G", "glyph"), None),
                (("clefs.G", "versions"), "2.26.0"), (("clefs.G", "versions"), []),
                (("clefs.G", "family"), DROP), (("clefs.G", "origin"), DROP),
                (("clefs.G", "origin"), "font"), (("clefs.G", "group"), [1]),
                (("clefs.G", "group"), "nope"), (("clefs.G", "status"), ["exact"]),
                (("clefs.G", "scale"), True), (("clefs.G", "scale"), "big"),
                (("clefs.G", "scale"), [1]), (("clefs.G", "rotate"), [90]),
                (("clefs.G", "rotate"), True), (("clefs.G", "consumes"), 3),
                (("clefs.G", "consumes"), ["nope"]), (("clefs.G", "metric"), 3),
                (("clefs.G", "metric"), {"gClef": {"bravura": "perfect"}}),
                (("clefs.varC", "loss"), 3), (("clefs.varC", "loss"), ""),
                (("four", "cases"), 3), (("four", "cases"), []), (("four", "cases", 0), "x"),
                (("four", "cases", 0, "when"), []), (("four", "cases", 0, "when"), {"role": []}),
                (("four", "cases", 0, "when"), {"role": ["fingering", "fingering"]}),
                (("four", "cases", 0, "when"), {"role": [["fingering"]]}),
                (("clefs.G_change", "implied"), []), (("four", "implied"), {"role": 3})):
            with self.subTest(path=path, value=value):
                self.assertEqual(self.codes(self.changed(*path, value=value)), {"mapping-element"})

    def test_denominator_is_protected(self):
        """Neither the declared totals nor the list of elements can change alone."""
        table = copy.deepcopy(self.value)
        table["elements"] = [e for e in table["elements"] if e["name"] != "accordion.oldEE"]
        self.assertEqual(self.codes(table), {"mapping-coverage"})
        for value in (689, "690", None):
            self.assertEqual(self.codes(self.changed("coverage", "2.26.0", "denominator", value=value)),
                             {"mapping-coverage"})
        self.assertEqual(self.codes(self.changed("coverage", "2.26.0", value=DROP)),
                         {"mapping-coverage"})
        self.assertEqual(self.codes(self.changed("coverage", value=[])), {"mapping-coverage"})

    def test_every_problem_is_reported(self):
        table = self.changed("clefs.G", "glyph", value="a")
        table["elements"][self.index["clefs.F"]]["glyph"] = "b"
        with self.assertRaises(DataError) as caught:
            mp.parse(json.dumps(table).encode(), "table", self.registry)
        self.assertEqual([d.pointer for d in caught.exception.diagnostics],
                         [f"/elements/{self.index[n]}" for n in ("clefs.F", "clefs.G")])

    def test_bytes_that_are_not_a_table(self):
        for data in (b"", b"[]", b"3", b"{", b"\xff", b"null", b'{"kind": NaN}',
                     b"[" * 100 + b"]" * 100, b'{"kind": "lilypond-smufl-mapping"}'):
            self.codes(data)

    def test_source_is_a_file_name(self):
        self.assertEqual(self.table.source, TABLE.name)
        self.assertEqual(len(self.table.sha256), 64)
        with self.assertRaises(DataError) as caught:
            mp.load(TABLE.with_name("missing.json"), self.registry)
        self.assertEqual(caught.exception.diagnostics[0].source, "missing.json")

    def test_fuzz(self):
        """Any value in the place of any other: a diagnostic, never a crash. Only a text may
        replace a text unnoticed (a note, a reason), or a small positive number a tolerance."""
        rng = random.Random(33)
        junk = [None, True, 0, -1, 1.5, 10 ** 19, "", "x", "*", [], {}, [[]], [None], {"a": 1},
                {"glyph": "gClef"}, ["up"], [{}]]
        small = copy.deepcopy(self.value)
        rejected = 0
        for _ in range(250):
            node, path = small, []
            while True:
                key = rng.choice(list(node) if isinstance(node, dict) else range(len(node)))
                child = node[key]
                path.append(key)
                if not isinstance(child, (dict, list)) or not child or len(path) > 1 and rng.random() < .3:
                    break
                node = child
            node[key] = value = rng.choice(junk)
            try:
                mp.parse(json.dumps(small).encode(), "fuzz", self.registry)
                if value != child or type(value) is not type(child):
                    self.assertTrue(isinstance(value, str) and isinstance(child, str)
                                    or path[0] == "metricMethod", (path, value))
            except DataError:
                rejected += 1
            node[key] = child
        self.assertEqual(small, self.value)
        self.assertGreater(rejected, 150)


class ContextValueTest(Base):
    def refused(self, name, context, code):
        with self.assertRaises(mp.ContextError) as caught:
            self.table.lookup(name, context)
        self.assertEqual([d.code for d in caught.exception.diagnostics], [code])

    def test_target_height(self):
        for height in (0.001, 1, 12.5, mp.MAX_HEIGHT):
            self.assertEqual(self.table.lookup("brace", {"targetHeight": height}).outcome, "target")
        for height in (0, -1, -0.0, math.nan, math.inf, -math.inf, "12", "*", None, True, [12],
                       {}, 10 ** 400, mp.MAX_HEIGHT * 1.01):
            with self.subTest(height=str(height)[:20]):
                self.refused("brace", {"targetHeight": height}, "context-value")

    def test_types(self):
        for facet, values in (("duration", ("0", 0.0, True, None, [0], 10 ** 30)),
                              ("staffLines", ("6", 6.0)),
                              ("direction", (1, None, ["up"], "", "u" * 65)),
                              ("alteration", (-0.25, 1, "0.25", "2/4", "1/0", "1/1", "+1/4", "-0",
                                              " 1/4", "1/4\n", ["1/4"]))):
            for value in values:
                with self.subTest(facet=facet, value=value):
                    self.refused("clefs.G", {facet: value}, "context-value")

    def test_well_formed_values_without_a_case(self):
        self.assertEqual(self.table.lookup("noteheads.d0arrow", {"duration": 2}).outcome, "no-case")
        self.assertEqual(self.table.lookup("four", {"role": "volta"}).outcome, "no-case")
        for fraction in ("0", "1", "-5/18", "1/3"):
            self.assertEqual(self.table.lookup("accidentals.sharp.arrowdown", {
                "alterationTable": "turkish-makam", "alteration": fraction}).outcome, "no-case")

    def test_request_shape(self):
        for name in (None, 3, ["clefs.G"], b"clefs.G"):
            self.refused(name, {}, "element-name")
            with self.assertRaises(mp.ContextError):
                self.table.element(name)
        for context in ([1], "up", 3):
            self.refused("clefs.G", context, "context-type")
        for context in ({3: 1}, {"colour": "red"}, {None: 1}):
            self.refused("clefs.G", context, "unknown-facet")

    def test_context_is_not_modified(self):
        context = {"staffLines": 6}
        self.table.lookup("clefs.tab_change", context)
        self.assertEqual(context, {"staffLines": 6})

    def test_text_form(self):
        read = mp.context_from_text
        self.assertEqual(read(["duration=-1", "targetHeight=2.5", "alteration=-1/4", "role=volta"],
                              self.table.facets),
                         {"duration": -1, "targetHeight": 2.5, "alteration": "-1/4", "role": "volta"})
        for pairs in (["duration"], ["duration=x"], ["targetHeight=nan"], ["targetHeight=1e999"],
                      ["duration=1", "duration=1"], ["colour=red"], ["=1"]):
            with self.subTest(pairs=pairs), self.assertRaises(mp.ContextError):
                read(pairs, self.table.facets)


if __name__ == "__main__":
    unittest.main()
