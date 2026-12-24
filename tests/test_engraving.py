"""``engravingDefaults`` in LilyPond: the table, and what 2.26.0 and 2.27.6 print (task 07.01)."""

import contextlib
import io
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import baseline  # noqa: E402
import engraving_check as tool  # noqa: E402
from smufl_core import metadata  # noqa: E402

LENGTHS = set(metadata._ENGRAVING_1_4)          # every entry of SMuFL 1.4 but textFontFamily
DOCUMENT = ROOT / "docs" / "implementation" / "contract" / "07.01-engraving-defaults.md"
SOURCES = {v: baseline.CACHE / "src" / f"lilypond-{v}" for v in tool.VERSIONS}
HAVE = all(baseline.binary(v).exists() for v in tool.VERSIONS)


def targets():
    return [(p["key"], t) for p in tool.table()["parameters"] for t in p["targets"]
            if "grob" in t]


class TableTest(unittest.TestCase):
    def test_every_entry_of_the_specification_once(self):
        keys = [p["key"] for p in tool.table()["parameters"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(set(keys), LENGTHS | {"textFontFamily"})

    def test_every_entry_is_complete(self):
        table = tool.table()
        for p in table["parameters"]:
            with self.subTest(p["key"]):
                self.assertIn(p["status"], table["statuses"])
                self.assertTrue(p["source"])
                self.assertEqual(bool(p["targets"]), p["status"] != "unsupported")
                if p["status"] != "supported":
                    self.assertTrue(p["limits"])
                if p["key"] in LENGTHS:
                    self.assertTrue(p["lilypondDefault"])
                    for target in p["targets"]:
                        self.assertIn(target["unit"], table["units"])
                        if "procedureFails" in target:
                            self.assertIn(target["procedureFails"], table["procedureFails"])

    def test_the_scheme_converts_every_unit_of_the_table(self):
        converted = re.findall(r"^\s+\(\(([a-z-]+)\) ", tool.UNITS.read_text(encoding="utf-8"), re.M)
        self.assertEqual(sorted(converted), sorted(tool.table()["units"]))

    def test_measures_and_test_values_cover_every_length(self):
        self.assertEqual(set(tool.MEASURES), LENGTHS)
        self.assertEqual(set(tool.SYNTHETIC), LENGTHS)
        values = sorted(tool.SYNTHETIC.values())
        self.assertTrue(all(b - a > tool.TOLERANCE for a, b in zip(values, values[1:])))
        for key, value in tool.SYNTHETIC.items():     # else no override would look applied
            for default in tool.parameters()[key]["lilypondDefault"]:
                self.assertGreater(abs(value - default), tool.TOLERANCE, key)

    def test_every_target_is_set_and_the_conditional_ones_last(self):
        for font in tool.FONTS:             # the metadata list the keys in their own order
            values = tool.metadata_values(font)
            text = tool.overrides(values)
            for key, target in targets():
                if key in values:
                    name = f"\\override {target['grob']}.{target['property']} = "
                    self.assertIn(name, text, f"{font} {key}")
            always = text.index("\\override BarLine.hair-thickness = #(engraving-always")
            only = text.index("\\override BarLine.hair-thickness = #(engraving-for")
            self.assertLess(always, only, font)
        self.assertNotIn("\\override Score.", tool.overrides(tool.SYNTHETIC))

    def test_the_document_lists_the_table(self):
        rows = dict(re.findall(r"^\| `(\w+)` \| (\w+) \|", DOCUMENT.read_text(encoding="utf-8"), re.M))
        self.assertEqual(rows, {p["key"]: p["status"] for p in tool.table()["parameters"]})


@unittest.skipUnless(all(d.is_dir() for d in SOURCES.values()), "LilyPond sources not in .cache/src")
class SourceTest(unittest.TestCase):
    def test_every_source_reference_is_there(self):
        for version, folder in SOURCES.items():
            for p in tool.table()["parameters"]:
                for reference in p["source"]:
                    with self.subTest(version=version, key=p["key"], file=reference["file"]):
                        text = (folder / reference["file"]).read_text(encoding="utf-8")
                        self.assertIn(reference["find"], text)


@unittest.skipUnless(HAVE or os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1",
                     "pinned LilyPond binaries not in .cache")
class LilyPondTest(unittest.TestCase):
    def grobs(self, version, music, settings=""):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp).resolve() / "case.ly"
            source.write_text('\\version "2.26.0"\n' + music + "\n", encoding="utf-8")
            return tool.compile_(version, source, Path(tmp) / "out", settings)

    def test_what_is_printed_is_what_the_table_asks(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = tool.check()
        self.assertEqual(status, 0, output.getvalue())

    def test_the_measures_see_a_value_that_was_not_applied(self):
        scenario = tool.scenarios()[1]
        with tempfile.TemporaryDirectory() as tmp:
            grobs = tool.compile_(tool.VERSIONS[0], tool.source_of(scenario), tmp)
        self.assertEqual(len(tool.compare(scenario, grobs)), len(LENGTHS))

    def test_procedure_fails_where_lilypond_multiplies(self):
        for version in tool.VERSIONS:
            share = baseline.binary(version).parents[1] / "share" / "lilypond" / version
            text = (share / "ly" / "music-functions-init.ly").read_text(encoding="utf-8")
            for function in ("magnifyMusic", "magnifyStaff"):
                body = re.search(rf"^{function} =\n.*?^   #}}\)", text, re.M | re.S).group(0)
                body = re.sub(r"^\s*;.*$", "", body, flags=re.M)       # commented out
                multiplied = set(re.findall(r"\(([A-Z]\w+) ([a-z-]+)\)", body))
                if function == "magnifyMusic":          # done apart, by scale-beam-thickness
                    multiplied.add(("Beam", "beam-thickness"))
                for key, target in targets():
                    with self.subTest(version=version, function=function, key=key,
                                      grob=target["grob"], property=target["property"]):
                        self.assertEqual((target["grob"], target["property"]) in multiplied,
                                         target.get("procedureFails") == function)

    def test_what_each_version_does_with_a_procedure_there(self):
        plain = "#(lambda (g) {0})"
        transformer = "#(grob-transformer '{1} (lambda (g old) {0}))"
        cases = (       # context command, property, value: versions that fail
            (r"\magnifyMusic #0.63", "Stem.thickness", plain, ("2.26.0",)),
            (r"\magnifyMusic #0.63", "Stem.thickness", transformer, tool.VERSIONS),
            (r"\magnifyMusic #0.63", "Beam.beam-thickness", plain, tool.VERSIONS),
            (r"\magnifyStaff #2/3", "BarLine.hair-thickness", plain, ("2.26.0",)),
            (r"\magnifyStaff #2/3", "BarLine.hair-thickness", transformer, tool.VERSIONS),
        )
        for command, name, value, failing in cases:
            value = value.format("0.5", name.split(".")[1])
            start = rf"\new Staff \with {{ \override {name} = {value} }} "
            music = (rf"{start}{{ {command} {{ c''8 d'' }} }}" if "Music" in command
                     else rf"{start}{{ {command} c''1 }}")
            for version in tool.VERSIONS:
                with self.subTest(version=version, command=command, name=name, value=value):
                    if version in failing:
                        with self.assertRaises(RuntimeError):
                            self.grobs(version, music)
                    else:
                        self.assertTrue(self.grobs(version, music))

    def test_the_box_of_a_markup_takes_no_procedure(self):
        music = (r"{ \override Score.RehearsalMark.thickness = #(lambda (g) 1.0)"
                 r' \mark \markup \box "A" c' + "''1 }")
        for version in tool.VERSIONS:
            with self.subTest(version=version):
                with self.assertRaises(RuntimeError):
                    self.grobs(version, music)

    def test_2_26_ignores_the_context_name_inside_its_own_block(self):
        settings = "\\layout { \\context { \\Score \\override Score.Stem.thickness = #5 } }\n"
        widths = {}
        for version in tool.VERSIONS:
            found = tool.measure("stemThickness", self.grobs(version, "{ c''4 }", settings))
            widths[version] = round(found[0], 4)
        self.assertEqual(widths, {"2.26.0": 0.13, "2.27.6": 0.5})


if __name__ == "__main__":
    unittest.main()
