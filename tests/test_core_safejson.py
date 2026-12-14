"""Bounded JSON loader and codepoint notation (task 02.01)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from smufl_core import codepoints as cp, safejson  # noqa: E402
from smufl_core.diagnostics import DataError  # noqa: E402


def codes_of(callable_, *args):
    try:
        callable_(*args)
    except DataError as exc:
        return [d.code for d in exc.diagnostics]
    return []


class SafeJsonTest(unittest.TestCase):
    def test_valid(self):
        value, diags = safejson.loads(b'{"a": [1, 2.5, "x", null, true]}', "t")
        self.assertEqual(value, {"a": [1, 2.5, "x", None, True]})
        self.assertEqual(len(diags), 0)

    def test_duplicate_keys_reported_with_pointer(self):
        _, diags = safejson.loads(b'{"g": {"codepoint": "U+E000", "codepoint": "U+E001"}, "g": {}}', "t")
        found = sorted((d.code, d.pointer) for d in diags)
        self.assertEqual(found, [("duplicate-key", "/g"), ("duplicate-key", "/g/codepoint")])
        self.assertTrue(all(d.severity == "error" for d in diags))

    def test_non_finite_numbers(self):
        for text in (b'{"a": NaN}', b'{"a": Infinity}', b'{"a": -Infinity}', b'{"a": 1e999}'):
            self.assertEqual(codes_of(safejson.loads, text, "t"), ["non-finite-number"], text)

    def test_huge_integer(self):
        self.assertEqual(codes_of(safejson.loads, b'[' + b'9' * 50 + b']', "t"), ["number-too-large"])

    def test_oversized(self):
        limits = safejson.Limits(max_bytes=10)
        self.assertEqual(codes_of(safejson.loads, b'{"a": "0123456789"}', "t", limits), ["file-too-large"])

    def test_depth_checked_before_parsing(self):
        deep = b"[" * 100000 + b"]" * 100000
        self.assertEqual(codes_of(safejson.loads, deep, "t"), ["too-deep"])
        # brackets inside strings do not count
        value, _ = safejson.loads(b'{"a": "[[[[[[[[[[[[\\"[[["}', "t")
        self.assertEqual(value["a"], '[[[[[[[[[[[["[[[')

    def test_encoding(self):
        self.assertEqual(codes_of(safejson.loads, b'\xef\xbb\xbf{}', "t"), ["invalid-encoding"])
        self.assertEqual(codes_of(safejson.loads, b'{"a": "\xff"}', "t"), ["invalid-encoding"])

    def test_malformed(self):
        for text in (b'{"a": 1,}', b"{'a': 1}", b"", b'{"a": 1} x'):
            self.assertEqual(codes_of(safejson.loads, text, "t"), ["invalid-json"], text)

    def test_string_and_node_limits(self):
        limits = safejson.Limits(max_string=4, max_nodes=5)
        self.assertEqual(codes_of(safejson.loads, b'["12345"]', "t", limits), ["string-too-long"])
        self.assertEqual(codes_of(safejson.loads, b'[1,2,3,4,5,6]', "t", limits), ["too-many-nodes"])


class CodepointTest(unittest.TestCase):
    def test_canonical(self):
        self.assertEqual(cp.parse("U+E0A4"), 0xE0A4)
        self.assertEqual(cp.parse("U+1D11E"), 0x1D11E)
        self.assertEqual(cp.format_(0xE0A4), "U+E0A4")

    def test_rejected(self):
        for text in ("u+E0A4", "U+e0a4", "E0A4", "U+E0A4 ", " U+E0A4", "U+0E0A4", "U+E0A",
                     "U+D800", "U+110000", "U+1234567", "U+-1", 57508, None, "U+００００"):
            with self.assertRaises(cp.CodepointError, msg=repr(text)):
                cp.parse(text)

    def test_alternate_policy(self):
        self.assertIsNone(cp.check_alternate(0x1D11E))
        self.assertIsNone(cp.check_alternate(0x266D))
        for value in (0xE000, 0xF8FF, 0xF0000, 0x10FFFD, 0x0A, 0x85, 0xFFFE, 0x1FFFF, 0xFDD0):
            self.assertIsNotNone(cp.check_alternate(value), hex(value))


if __name__ == "__main__":
    unittest.main()
