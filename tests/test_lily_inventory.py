"""Checks for the LilyPond glyph-request inventory (task 03.01)."""

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from smufl_core import safejson  # noqa: E402
from smufl_core.build import load_registry  # noqa: E402

spec = importlib.util.spec_from_file_location("lily_inventory", ROOT / "tools/lily_inventory.py")
inventory_tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory_tool)

INVENTORY = ROOT / "data" / "mapping" / "lilypond-inventory.json"
CATALOG = ROOT / "data" / "mapping" / "lilypond-requests.json"
VERSIONS = ("2.26.0", "2.27.6")
FAMILIES = ("noteheads", "flags", "clefs", "accidentals", "rests", "articulations", "dynamics",
            "ornaments", "special")
HAVE_INPUTS = all(inventory_tool.source_root(v).is_dir() and inventory_tool.font_dir(v).is_dir()
                  for v in VERSIONS)


def load(path):
    value, _ = safejson.loads(safejson.read_bounded(path, 16 * 1024 * 1024), path.name)
    return value


class InventoryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inv = load(INVENTORY)
        cls.catalog = load(CATALOG)
        cls.glyphs = {g["name"]: g for g in cls.inv["glyphs"]}
        cls.requests = {r["id"]: r for r in cls.inv["requests"]}

    def test_header_and_catalog_binding(self):
        self.assertEqual(self.inv["kind"], "lilypond-inventory")
        self.assertEqual(self.inv["formatVersion"], [1, 0])
        digest = hashlib.sha256(CATALOG.read_bytes()).hexdigest()
        self.assertEqual(self.inv["catalog"]["sha256"], digest,
                         "catalog changed: run tools/lily_inventory.py generate")
        self.assertEqual(list(self.inv["versions"]), list(VERSIONS))

    def test_pins_and_fonts(self):
        pins = load(ROOT / "baseline" / "pins.json")["lilypond"]["releases"]
        for v, info in self.inv["versions"].items():
            self.assertEqual(info["commit"], pins[v]["commit"])
            self.assertEqual(info["package"]["sha256"],
                             pins[v]["packages"]["darwin-x86_64"]["sha256"])
            sizes = [f["designSize"] for f in info["fonts"] if "designSize" in f]
            self.assertEqual(sizes, [11, 13, 14, 16, 18, 20, 23, 26])
            self.assertEqual(len({f["glyphs"] for f in info["fonts"] if "designSize" in f}), 1)
            for f in info["fonts"]:
                self.assertRegex(f["sha256"], r"^[0-9a-f]{64}$")
            self.assertTrue(info["designSizesIdenticalGlyphSets"])

    def test_no_smufl_mapping(self):
        """Inventory only: no SMuFL name anywhere, no mapping-like field."""
        smufl = set(load_registry()[0].glyphs)
        names = set(self.glyphs)
        for r in self.inv["requests"]:
            for resolved in r["resolved"].values():
                names.update(resolved)
        self.assertEqual(names & smufl, set())

        def keys(node):
            if isinstance(node, dict):
                for k, value in node.items():
                    yield k
                    yield from keys(value)
            elif isinstance(node, list):
                for value in node:
                    yield from keys(value)
        for k in set(keys(self.inv)) | set(keys(self.catalog)):
            self.assertNotRegex(k.lower(), r"smufl|mapping|target")

    def test_denominator(self):
        cov = self.inv["coverage"]
        for v in VERSIONS:
            present = [g for g in self.inv["glyphs"] if v in g["versions"]]
            d = cov["denominator"][v]
            self.assertEqual(d["glyphs"], len(present))
            self.assertEqual(d["sizeSeries"], len(self.inv["sizeSeries"]))
            self.assertEqual(d["geometric"], len(self.inv["geometric"]))
            self.assertEqual(d["total"], d["glyphs"] + d["sizeSeries"] + d["geometric"])
            self.assertEqual(sum(cov["byFamily"][v].values()), d["total"])
            self.assertEqual(sum(cov["byReach"][v].values()), d["glyphs"])
        self.assertEqual(cov["denominator"]["2.26.0"]["glyphs"], 663)
        self.assertEqual(cov["denominator"]["2.27.6"]["glyphs"], 667)

    def test_every_family_catalogued(self):
        self.assertEqual(tuple(f["id"] for f in self.inv["families"]), FAMILIES)
        for v in VERSIONS:
            for family in FAMILIES:
                self.assertGreater(self.inv["coverage"]["byFamily"][v][family], 0, (v, family))

    def test_every_glyph_has_explicit_state(self):
        for g in self.inv["glyphs"]:
            self.assertIn(g["family"], FAMILIES)
            for v, info in g["versions"].items():
                self.assertIn(info["reach"], inventory_tool.REACH_ORDER, g["name"])
                for rid in info["requests"]:
                    self.assertIn(rid, self.requests)
                    self.assertIn(g["name"], self.requests[rid]["resolved"][v])
                if info["reach"] != "open":
                    self.assertTrue(info["requests"], g["name"])
        for rid in self.inv["universalRequests"]:
            self.assertEqual(self.requests[rid]["reachesAll"], "music")

    def test_requests_resolve_against_the_font(self):
        for r in self.inv["requests"]:
            for v, names in r["resolved"].items():
                for name in names:
                    if name.startswith("brace"):
                        continue
                    self.assertIn(v, self.glyphs[name]["versions"], (r["id"], name))
            for v, names in r["missing"].items():
                for name in names:
                    self.assertTrue(name not in self.glyphs or v not in self.glyphs[name]["versions"])

    def test_unresolved_list(self):
        open_ids = {r["id"] for r in self.inv["requests"]
                    if r["origin"] == "catalog" and not r["closed"]}
        listed = {(u["request"], u["version"]) for u in self.inv["unresolved"]
                  if u["kind"] == "open-domain"}
        self.assertEqual(listed, {(i, v) for i in open_ids for v in self.requests[i]["lines"]})
        for u in self.inv["unresolved"]:
            self.assertIn(u["kind"], ("open-domain", "missing-glyph", "dead-reference"))
            self.assertTrue(u["reason"] or u["names"], u)
            for name in u["names"]:
                self.assertTrue(name not in self.glyphs
                                or u["version"] not in self.glyphs[name]["versions"], name)
        dead = {n for u in self.inv["unresolved"] if u["kind"] == "dead-reference"
                for n in u["names"]}
        self.assertIn("clefs.petrucci.f2", dead)

    def test_version_differences_are_visible(self):
        x = self.glyphs["timesig.X"]["versions"]
        self.assertNotIn("2.26.0", x)
        self.assertEqual(x["2.27.6"]["reach"], "static")
        self.assertIn("static:scm/time-signature.scm:timesig.X", self.requests)

    def test_variants(self):
        change = self.glyphs["clefs.G_change"]["versions"]["2.26.0"]["variantOf"]
        self.assertEqual(change, [{"glyph": "clefs.G", "kind": "size", "request": "clef-glyph"}])
        gsub = self.glyphs["fixedwidth.four.alt"]["versions"]["2.27.6"]["gsub"]
        self.assertIn({"feature": "cv47", "kind": "single", "from": ["fixedwidth.four"]}, gsub)
        brace = self.inv["sizeSeries"][0]["versions"]["2.26.0"]
        self.assertEqual((brace["members"], brace["first"], brace["last"]),
                         (576, "brace0", "brace575"))

    def test_geometric_sites(self):
        ids = [g["id"] for g in self.inv["geometric"]]
        self.assertEqual(len(ids), len(set(ids)))
        for g in self.inv["geometric"]:
            self.assertIn(g["family"], FAMILIES)
            for site in g["sites"]:
                self.assertEqual(set(site["lines"]), set(VERSIONS), (g["id"], site["anchor"]))
            for name in g.get("glyphs", []):
                self.assertIn(name, self.glyphs)

    def test_catalog_shape(self):
        ids = [r["id"] for r in self.catalog["requests"]]
        self.assertEqual(len(ids), len(set(ids)))
        for r in self.catalog["requests"]:
            self.assertIn(r["family"], FAMILIES)
            self.assertIsInstance(r["closed"], bool)
            if not r["closed"]:
                self.assertTrue(r["openReason"], r["id"])
            self.assertIn(r["domain"]["kind"], ("values", "extract", "pattern", "any", "text"))
        for a in self.catalog["annotations"]:
            self.assertIn(a["role"], ("not-a-request", "missing-glyph", "dead-reference"))
            self.assertTrue(a["note"])


class LexerTest(unittest.TestCase):
    def test_comments_and_strings(self):
        scm = '(a "x.y") ; "no.c"\n#| "no.b" |# #\\" "s\\"q" "l\n2"'
        self.assertEqual(inventory_tool.literals("f.scm", scm),
                         [(1, "x.y"), (2, 's"q'), (2, "l\n2")])
        cc = 'f ("a.b"); // "no"\n/* "no" */ c = \'"\'; g ("c")'
        self.assertEqual(inventory_tool.literals("f.cc", cc), [(1, "a.b"), (2, "c")])
        ly = '% "no"\n%{ "no" %} x = "y"'
        self.assertEqual(inventory_tool.literals("f.ly", ly), [(2, "y")])

    def test_normalize(self):
        self.assertEqual(inventory_tool.normalize("rests.-1"), "rests.M1")

    def test_enclosing(self):
        lines = ["Foo::bar (SCM s)", "{", '  x ("a.b");', "}"]
        self.assertEqual(inventory_tool.enclosing("f.cc", lines, 3), "Foo::bar")
        lines = ["(define-public (f x)", '  "a.b")']
        self.assertEqual(inventory_tool.enclosing("f.scm", lines, 2), "f")


@unittest.skipUnless(HAVE_INPUTS, "pinned LilyPond sources and fonts not present in .cache")
class RegenerationTest(unittest.TestCase):
    def test_check_is_byte_identical(self):
        data = inventory_tool.generate()
        self.assertEqual(data, INVENTORY.read_bytes(),
                         "inventory differs from a fresh generation")

    def test_independent_of_hash_seed(self):
        digests = set()
        with tempfile.TemporaryDirectory() as tmp:
            for seed in ("0", "4242"):
                out = Path(tmp) / f"inv-{seed}.json"
                env = dict(os.environ, PYTHONHASHSEED=seed)
                subprocess.run([sys.executable, str(ROOT / "tools/lily_inventory.py"), "generate",
                                "--out", str(out)], check=True, env=env, capture_output=True)
                digests.add(hashlib.sha256(out.read_bytes()).hexdigest())
        self.assertEqual(digests, {hashlib.sha256(INVENTORY.read_bytes()).hexdigest()})

    def test_stale_catalog_is_reported(self):
        catalog = load(CATALOG)
        catalog["annotations"].append({"file": "lily/clef.cc", "literal": "clefs.nothing",
                                       "role": "not-a-request", "note": "test"})
        catalog["requests"][0]["site"]["anchor"] = "no such anchor"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            path.write_text(json.dumps(catalog), encoding="utf-8")
            with self.assertRaises(inventory_tool.InventoryError) as ctx:
                inventory_tool.generate(path)
        message = str(ctx.exception)
        self.assertIn("never applies", message)
        self.assertIn("no such anchor", message)

    def test_uncovered_literal_is_reported(self):
        catalog = load(CATALOG)
        catalog["annotations"] = [a for a in catalog["annotations"]
                                  if a["literal"] != "clefs.petrucci.f2"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "catalog.json"
            path.write_text(json.dumps(catalog), encoding="utf-8")
            with self.assertRaises(inventory_tool.InventoryError) as ctx:
                inventory_tool.generate(path)
        self.assertIn("'clefs.petrucci.f2' looks like a glyph name", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
