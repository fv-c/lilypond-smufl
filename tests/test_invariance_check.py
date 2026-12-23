"""tools/invariance_check.py: what it compares and what it does without its base (SVG.02).

The comparison itself needs the pinned fonts and binaries, and has its own control.
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import invariance_check as tool  # noqa: E402
import output_check as output  # noqa: E402


class InvarianceCheckTest(unittest.TestCase):
    def test_every_target_but_the_new_one_is_compared(self):
        compared = [*tool.BYTES, *tool.PAGES]
        self.assertEqual(sorted(compared), sorted(set(output.TARGETS) - {"svg-outlines"}))
        self.assertLessEqual(set(tool.CONTROLS), set(compared))
        self.assertTrue(set(tool.CONTROLS) & set(tool.BYTES) and set(tool.CONTROLS) & set(tool.PAGES))

    def test_a_base_that_is_not_there_is_said(self):
        run = subprocess.run([sys.executable, str(ROOT / "tools" / "invariance_check.py"),
                              "--base", "no-such-revision"], capture_output=True, text=True)
        self.assertEqual(run.returncode, 3, run.stderr)
        self.assertIn("unavailable:", run.stderr)
        self.assertNotIn("Traceback", run.stderr)

    def test_the_adapter_of_the_base_is_the_one_without_outlines(self):
        try:
            tool.git("cat-file", "-e", f"{tool.BASE}^{{commit}}")
        except (tool.Unavailable, FileNotFoundError) as exc:     # a shallow clone, or no git
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory() as tmp:
            entry = tool.export_adapter(tool.BASE, tmp)
            self.assertTrue(entry.is_file())
            self.assertFalse(entry.with_name("outlines.scm").exists())


if __name__ == "__main__":
    unittest.main()
