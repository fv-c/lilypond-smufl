"""Offline reproducible build and package hygiene (task 02.01; ADR-0002, ADR-0006)."""

import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
sys.path.insert(0, str(SRC))

from smufl_core import build  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402

NETWORK_OR_PROCESS = {"socket", "ssl", "urllib", "http", "ftplib", "smtplib", "subprocess",
                      "asyncio", "multiprocessing", "ctypes"}


def run_build(out, env_extra=None, manifest=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "LC_", "LANG"))}
    env.update({"PYTHONPATH": str(SRC)}, **(env_extra or {}))
    cmd = [sys.executable, "-m", "smufl_core"]
    if manifest:
        cmd += ["--manifest", str(manifest)]
    cmd += ["build", "--out", str(out)]
    return subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=tempfile.gettempdir())


class ReproducibleBuildTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def test_same_bytes_across_hash_seeds_and_locales(self):
        outputs = []
        for i, env in enumerate(({"PYTHONHASHSEED": "1"}, {"PYTHONHASHSEED": "4242", "LC_ALL": "C"},
                                 {"PYTHONHASHSEED": "random", "LANG": "it_IT.UTF-8"})):
            out = self.tmp / f"r{i}.json"
            result = run_build(out, env)
            self.assertEqual(result.returncode, 0, result.stderr)
            outputs.append(out.read_bytes())
        self.assertEqual(len(set(outputs)), 1)
        doc = json.loads(outputs[0])
        # Since 02.03 the build writes the catalog IR (smufl-ir 1.0), not the 02.01 draft.
        self.assertEqual((doc["format"], doc["formatVersion"], doc["kind"]), ("smufl-ir", [1, 0], "catalog"))
        self.assertEqual((len(doc["glyphnames"]), len(doc["classes"]), len(doc["ranges"])), (2932, 85, 131))
        self.assertEqual(list(doc["glyphnames"]), sorted(doc["glyphnames"]))
        self.assertNotIn(str(ROOT).encode(), outputs[0])

    def test_tampered_input_is_refused_and_nothing_written(self):
        shutil.copytree(ROOT / "data" / "smufl", self.tmp / "smufl")
        target = self.tmp / "smufl/1.4/metadata/glyphnames.json"
        target.write_bytes(target.read_bytes().replace(b"U+E0A4", b"U+E0A3", 1))
        out = self.tmp / "out.json"
        result = run_build(out, manifest=self.tmp / "smufl/manifest.json")
        self.assertEqual(result.returncode, 1)
        self.assertIn("checksum-mismatch", result.stderr)
        self.assertFalse(out.exists())

    def test_registry_errors_refuse_output(self):
        # A self-consistent manifest over broken data: hashes match, content does not.
        shutil.copytree(ROOT / "data" / "smufl", self.tmp / "smufl")
        target = self.tmp / "smufl/1.4/metadata/glyphnames.json"
        data = target.read_bytes().replace(b'"codepoint": "U+E0A3"', b'"codepoint": "U+E0A4"', 1)
        target.write_bytes(data)
        manifest = json.loads((self.tmp / "smufl/manifest.json").read_text(encoding="utf-8"))
        manifest["files"][0].update(sha256=hashlib.sha256(data).hexdigest(), size=len(data))
        (self.tmp / "smufl/manifest.json").write_text(json.dumps(manifest))
        out = self.tmp / "out.json"
        with self.assertRaises(DataError) as ctx:
            build.build(out, self.tmp / "smufl/manifest.json")
        self.assertIn("duplicate-codepoint", [d.code for d in ctx.exception.diagnostics])
        self.assertFalse(out.exists())


class LilyPondPythonTest(unittest.TestCase):
    """The core must run on the Python bundled with the pinned LilyPond binaries.

    Those binaries are fetched by ``tools/baseline.py fetch`` (task 01.01) into
    ``.cache/``; without them the test is skipped and says why. The bundled
    Python 3.14 of 2.26.0 (macOS) has no ``unicodedata``: found in task 02.01.
    """

    def test_same_output_with_bundled_python(self):
        pythons = sorted((ROOT / ".cache" / "lilypond").glob("*/*/lilypond-*/libexec/python3*"))
        if not pythons:
            if os.environ.get("SMUFL_REQUIRE_LILYPOND") == "1":
                self.fail("SMUFL_REQUIRE_LILYPOND=1 but no pinned LilyPond binaries in .cache")
            self.skipTest("no pinned LilyPond binaries in .cache (run tools/baseline.py fetch)")
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        reference = tmp / "ref.json"
        self.assertEqual(run_build(reference).returncode, 0)
        for python in pythons:
            out = tmp / "out.json"
            env = {"PYTHONPATH": str(SRC), "PATH": os.environ.get("PATH", "")}
            result = subprocess.run([str(python), "-m", "smufl_core", "build", "--out", str(out)],
                                    env=env, capture_output=True, text=True, cwd=tmp)
            self.assertEqual(result.returncode, 0, f"{python}: {result.stderr}")
            self.assertEqual(out.read_bytes(), reference.read_bytes(), str(python))


class PackageHygieneTest(unittest.TestCase):
    def imports(self):
        for path in sorted((SRC / "smufl_core").rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        yield path, alias.name.split(".")[0]
                elif isinstance(node, ast.ImportFrom) and node.level == 0:
                    yield path, node.module.split(".")[0]

    def test_standard_library_only(self):
        stdlib = sys.stdlib_module_names
        bad = [(p.name, m) for p, m in self.imports() if m not in stdlib]
        self.assertEqual(bad, [])

    def test_no_network_or_processes_in_core(self):
        bad = [(p.name, m) for p, m in self.imports() if m in NETWORK_OR_PROCESS]
        self.assertEqual(bad, [])

    def test_no_eval_and_no_experiments(self):
        for path in (SRC / "smufl_core").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            calls = {n.func.id for n in ast.walk(tree)
                     if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
            self.assertFalse(calls & {"eval", "exec", "compile", "__import__"}, path.name)
            self.assertNotIn("experiments", path.read_text(encoding="utf-8"), path.name)


if __name__ == "__main__":
    unittest.main()
