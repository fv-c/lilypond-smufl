"""Offline checks for the source build script. Run: python3 -m unittest discover -s tests -v"""

import hashlib
import importlib.util
import os
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("source_build", ROOT / "tools" / "source_build.py")
source_build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source_build)


class ToolPins(unittest.TestCase):
    def test_every_tool_is_pinned(self):
        tools = source_build.load(source_build.TOOL_PINS)["tools"]
        self.assertEqual(sorted(tools), ["fontforge", "make"])
        for name, pin in tools.items():
            self.assertTrue(pin["url"].startswith("https://"), name)
            self.assertIn(pin["version"], pin["url"], name)
            self.assertRegex(pin["sha256"], re.compile(r"^[0-9a-f]{64}$"), name)
            self.assertGreater(pin["size"], 0, name)
            self.assertTrue(pin["license"], name)

    def test_download_must_match_size_and_digest(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "archive"
            path.write_bytes(b"abc")
            pin = {"size": 3, "sha256": hashlib.sha256(b"abc").hexdigest()}
            self.assertIsNone(source_build.check_download(path, pin))
            self.assertIn("size", source_build.check_download(path, {**pin, "size": 4}))
            self.assertIn("SHA-256",
                          source_build.check_download(path, {**pin, "sha256": "0" * 64}))


class WorkDirectory(unittest.TestCase):
    def test_private_tools_come_first_in_the_path(self):
        with tempfile.TemporaryDirectory() as directory:
            work = source_build.Work(Path(directory), "python3", 1)
            first = work.env["PATH"].split(os.pathsep)[0]
            self.assertEqual(Path(first), work.root / "toolchain" / "bin")
            self.assertEqual(work.env["PYTHON"], "python3")

    def test_nothing_outside_the_work_directory_is_emptied(self):
        with tempfile.TemporaryDirectory() as directory:
            work = source_build.Work(Path(directory) / "work", "python3", 1)
            outside = Path(directory) / "outside"
            outside.mkdir()
            with self.assertRaises(ValueError):
                work.fresh(outside)
            self.assertTrue(outside.is_dir())


class RegressionGroups(unittest.TestCase):
    def test_reads_every_group_of_the_upstream_target(self):
        makefile = ("\ntest-pre: link-tree\n\t$(call make_subdirs,all)\n"
                    "\ntest: test-pre\n\t$(MAKE) -C python local-test\n\t@echo note\n"
                    "\t$(MAKE) -C input/regression/include-path-modification \\\n"
                    "\t\tout=test lysdoc-test\n"
                    "\ntest-baseline-pre:\n\t$(MAKE) -C elsewhere test\n")
        self.assertEqual(source_build.regression_groups(makefile), [
            ("python", ["local-test"]),
            ("input/regression/include-path-modification", ["out=test", "lysdoc-test"])])


if __name__ == "__main__":
    unittest.main()
