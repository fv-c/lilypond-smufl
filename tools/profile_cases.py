#!/usr/bin/env python3
"""Writer of the versioned hostile corpus of profile format 1 (GATE-04).

  profile_cases.py write          rewrite corpus/hostile/profile (files and expected.json)
  profile_cases.py check          compare with what is versioned, byte for byte

Each case is a variant of one valid profile. The expected verdict is written from the
specification (contract/gate-04-profilo.md), not from what a reader answers: a reading error at
the byte where the offending token or byte starts, found here by searching the text; a schema
error at the path of keys of the field. The large cases are built by profile_corpus.py.
"""
import filecmp
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "corpus" / "hostile" / "profile"


def write(OUT):
    OUT = Path(OUT)
    OUT.mkdir(parents=True, exist_ok=True)
    A, B, C, D, E = ("a" * 64, "b" * 64, "c" * 64, "d" * 64, "e" * 64)

    FIELDS = {
        "format": "(format 1 0)",
        "smufl-version": '(smufl-version "1.4")',
        "generator": '(generator "corpus")',
        "catalog": f'(catalog (glyphnames "{A}") (classes "{B}") (ranges "{C}"))',
        "font": f'(font (family "Test") (version "Version 1") (sha256 "{D}") (size 1000) (units-per-em 1000) (outlines cff))',
        "metadata": f'(metadata (font-name "Test") (font-version "1") (sha256 "{E}") (versions equal))',
        "engraving-defaults": "(engraving-defaults (staffLineThickness 0.13))",
        "glyphs": "(glyphs (noteheadBlack 57508 (advance 1.18) (bbox 0 -0.5 1.18 0.5) (anchors (stemUpSE 1.18 0.168))))",
    }


    def profile(**changes):
        fields = dict(FIELDS)
        extra = changes.pop("_extra", [])
        for k, v in changes.items():
            k = k.replace("_", "-")
            if v is None:
                fields.pop(k)
            else:
                fields[k] = v
        return "(smufl-profile\n " + "\n ".join(list(fields.values()) + extra) + ")\n"


    VALID = profile()
    cases = {}


    def put(name, text, expected):
        data = text if isinstance(text, bytes) else text.encode("ascii")
        (OUT / name).write_bytes(data)
        cases[name] = expected


    def at(text, marker, code, delta=0):
        data = text if isinstance(text, bytes) else text.encode("ascii")
        return f"{code} {data.index(marker if isinstance(marker, bytes) else marker.encode()) + delta}"


    def swap(old, new, text=VALID):
        assert text.count(old) == 1, old
        return text.replace(old, new)


    put("valid-minimal.scm", VALID, "ok")
    put("valid-comments-and-order.scm",
        "; a comment\n" + profile(glyphs="(glyphs ; glyphs follow\n  (noteheadBlack 57508 (anchors (stemUpSE 1.18 0.168)) (bbox 0 -0.5 1.18 0.5) (advance 1.18)))")
        .replace("(smufl-profile\n (format 1 0)", "(smufl-profile\n (glyphs-placeholder)").replace(" (glyphs-placeholder)", " (format 1 0)") + "; end\n", "ok")
    put("valid-fields-shuffled.scm",
        "(smufl-profile\n " + "\n ".join(reversed(list(FIELDS.values()))) + ")\n", "ok")
    put("valid-no-ink-no-anchors.scm", profile(glyphs="(glyphs (space 57344 (advance 1)))"), "ok")
    put("valid-empty-tables.scm", profile(engraving_defaults="(engraving-defaults)", glyphs="(glyphs)"), "ok")
    put("valid-digit-name.scm", profile(glyphs="(glyphs (4stringTabClef 57452 (advance 1.5)))"), "ok")
    put("valid-future-minor.scm", profile(
        format="(format 1 7)",
        engraving_defaults="(engraving-defaults (staffLineThickness 0.13) (newThickness 0.2))",
        glyphs="(glyphs (noteheadBlack 57508 (advance 1.18) (shading 3 \"x\" (deep (deeper))) (anchors (stemUpSE 1.18 0.168) (newAnchor 1 2))))",
        _extra=['(future-field 1 "two" (three))']), "ok")

    # ---- reader: characters that the grammar does not have
    t = swap("57508", "#.(system \"touch PWNED\")"); put("read-eval.scm", t, at(t, "#.", "bad-character"))
    t = swap("(versions equal)", "(versions #t)"); put("hash-boolean.scm", t, at(t, "#t", "bad-character"))
    t = swap("(outlines cff)", "(outlines 'cff)"); put("quote.scm", t, at(t, "'", "bad-character"))
    t = swap("(outlines cff)", "(outlines `cff)"); put("quasiquote.scm", t, at(t, "`", "bad-character"))
    t = swap("(size 1000)", "(size ,1000)"); put("unquote.scm", t, at(t, ",", "bad-character"))
    t = swap("(bbox 0 -0.5 1.18 0.5)", "(bbox #(0 -0.5 1.18 0.5))"); put("vector.scm", t, at(t, "#(", "bad-character"))
    t = swap("(bbox 0 -0.5 1.18 0.5)", "[bbox 0 -0.5 1.18 0.5]"); put("square-brackets.scm", t, at(t, "[", "bad-character"))
    t = swap("(bbox 0 -0.5 1.18 0.5)", "{bbox 0 -0.5 1.18 0.5}"); put("curly-brackets.scm", t, at(t, "{", "bad-character"))
    t = swap('(family "Test")', '(family "Te\\"st")'); put("string-escape.scm", t, at(t, "\\", "bad-character"))
    t = swap('(family "Test")', '(family "Te\tst")'); put("string-tab.scm", t, at(t, "\t", "bad-character"))
    t = swap('(family "Test")', '(family "Te\nst")'); put("string-newline.scm", t, at(t, "e\nst", "bad-character", 1))
    t = swap('(family "Test")', '(family "Tést")').encode("utf-8"); put("string-utf8.scm", t, at(t, "\xe9".encode("utf-8"), "bad-character"))
    t = swap('(family "Test")', '(family "TestX")').encode("ascii").replace(b"TestX", b"Test\xff")
    put("string-invalid-utf8.scm", t, at(t, b"\xff", "bad-character"))
    t = swap('(family "Test")', '(family "TestX")').encode("ascii").replace(b"TestX", b"Te\xc3\xa9st") + b"\xff"
    put("utf8-then-invalid.scm", t, at(t, b"\xc3", "bad-character"))
    t = VALID.encode("ascii").replace(b"(font ", b"; \x00\n (font ", 1); put("comment-nul.scm", t, at(t, b"\x00", "bad-character"))
    t = VALID.encode("ascii").replace(b"(font ", b"; caf\xc3\xa9\n (font ", 1); put("comment-utf8.scm", t, at(t, b"\xc3", "bad-character"))
    t = VALID.replace("\n", "\r\n"); put("crlf.scm", t, at(t, "\r", "bad-character"))
    t = VALID.replace("\n ", "\n\t", 1); put("tab.scm", t, at(t, "\t", "bad-character"))
    t = b"\xef\xbb\xbf" + VALID.encode(); put("bom.scm", t, "bad-character 0")
    t = swap("(size 1000)", "(size #x3e8)"); put("hex-number.scm", t, at(t, "#x", "bad-character"))
    t = swap("(size 1000)", "(size 1/2)"); put("rational.scm", t, at(t, "/2", "bad-character"))
    t = swap("(size 1000)", "(size +1000)"); put("plus-sign.scm", t, at(t, "+", "bad-character"))
    t = swap("(staffLineThickness 0.13)", "(staffLineThickness +inf.0)"); put("infinity.scm", t, at(t, "+inf", "bad-character"))
    t = swap("(staffLineThickness 0.13)", "(staffLineThickness +nan.0)"); put("nan.scm", t, at(t, "+nan", "bad-character"))
    t = swap("(outlines cff)", "(outlines #:cff)"); put("keyword-prefix.scm", t, at(t, "#:", "bad-character"))
    t = swap("(outlines cff)", "(outlines cff:)"); put("keyword-suffix.scm", t, at(t, ":)", "bad-character"))
    t = swap("(outlines cff)", "(outlines |cff|)"); put("bar-symbol.scm", t, at(t, "|", "bad-character"))
    t = swap("(outlines cff)", "(outlines #;x cff)"); put("datum-comment.scm", t, at(t, "#;", "bad-character"))
    t = swap("(outlines cff)", "(outlines #| x |# cff)"); put("block-comment.scm", t, at(t, "#|", "bad-character"))
    t = swap("(outlines cff)", "(outlines #\\c)"); put("character.scm", t, at(t, "#\\", "bad-character"))
    t = swap("(size 1000)", "(size 1000)\x7f"); put("delete-byte.scm", t, at(t, "\x7f", "bad-character"))

    # ---- reader: tokens
    for name, token in (("negative-zero", "-0"), ("trailing-zero", "0.50"), ("leading-zero", "05"),
                        ("leading-dot", ".5"), ("trailing-dot", "5."), ("five-decimals", "0.12345"),
                        ("ten-digits", "1234567890"), ("bignum", "123456789012345678901234567890"),
                        ("double-minus", "--1"), ("inner-minus", "1-2"), ("lone-dot", "."), ("dots", "..."),
                        ("lone-minus", "-"), ("two-dots", "1.2.3")):
        t = swap("(staffLineThickness 0.13)", f"(staffLineThickness {token})")
        put(f"number-{name}.scm", t, at(t, token + ")", "bad-number"))
    t = swap("(staffLineThickness 0.13)", "(staffLineThickness 1e5)")
    put("number-exponent.scm", t, "wrong-type engraving-defaults/staffLineThickness")
    t = swap("(staffLineThickness 0.13)", "(staffLineThickness 1.5e3)")
    put("number-exponent-decimal.scm", t, at(t, "1.5e3", "bad-token"))
    t = swap("(staffLineThickness 0.13)", "(staffLineThickness nan)")
    put("number-nan-symbol.scm", t, "wrong-type engraving-defaults/staffLineThickness")
    t = swap("(outlines cff)", "(outlines a.b)"); put("symbol-dot.scm", t, at(t, "a.b", "bad-token"))
    t = swap("(outlines cff)", "(outlines -cff)"); put("symbol-minus-first.scm", t, at(t, "-cff", "bad-token"))
    t = swap("noteheadBlack 57508", "n" * 65 + " 57508"); put("symbol-65.scm", t, at(t, "n" * 65, "token-too-long"))
    t = swap('(generator "corpus")', '(generator "' + "g" * 257 + '")')
    put("string-257.scm", t, at(t, '"ggg', "string-too-long"))
    t = swap('(generator "corpus")', '(generator "' + "g" * 256 + '")')
    put("string-256.scm", t, "ok")

    # ---- reader: structure
    put("empty.scm", "", "empty 0")
    put("only-comment.scm", "; nothing\n", "empty 10")
    put("only-spaces.scm", "  \n \n", "empty 5")
    t = VALID + ")"; put("extra-close.scm", t, f"unbalanced {len(VALID)}")
    t = VALID + "(x)"; put("trailing-list.scm", t, f"trailing-data {len(VALID)}")
    t = VALID + "x"; put("trailing-atom.scm", t, f"trailing-data {len(VALID)}")
    t = VALID.rstrip("\n")[:-1]; put("unclosed-list.scm", t, f"unterminated {len(t)}")
    t = VALID[:VALID.index('"Test"') + 3]; put("unclosed-string.scm", t, at(t, '"Te', "unterminated"))
    t = swap("(advance 1.18)", "(advance (((((1.18))))))"); put("too-deep.scm", t, at(t, "((1.18", "too-deep", 1))

    # ---- schema: root and format
    put("root-other.scm", VALID.replace("smufl-profile", "smufl-font", 1), "wrong-root ")
    put("root-atom.scm", "42", "wrong-root ")
    put("root-string.scm", VALID.replace("smufl-profile", '"smufl-profile"', 1), "wrong-root ")
    put("root-empty-list.scm", "()", "wrong-root ")
    put("format-missing.scm", profile(format=None), "missing-field format")
    put("format-major-2.scm", profile(format="(format 2 0)"), "unknown-format format")
    put("format-major-0.scm", profile(format="(format 0 9)"), "unknown-format format")
    put("format-one-number.scm", profile(format="(format 1)"), "wrong-type format")
    put("format-three-numbers.scm", profile(format="(format 1 0 0)"), "wrong-type format")
    put("format-real.scm", profile(format="(format 1.5 0)"), "wrong-type format")
    put("format-negative.scm", profile(format="(format -1 0)"), "wrong-type format")
    put("format-string.scm", profile(format='(format "1" 0)'), "wrong-type format")
    put("format-twice.scm", profile(_extra=["(format 1 0)"]), "duplicate-field format")
    put("format-big-minor.scm", profile(format="(format 1 10000)"), "out-of-range format")

    # ---- schema: records
    put("field-unknown.scm", profile(_extra=["(future-field 1)"]), "unknown-field future-field")
    put("field-twice.scm", profile(_extra=[FIELDS["font"]]), "duplicate-field font")
    put("field-missing-glyphs.scm", profile(glyphs=None), "missing-field glyphs")
    put("field-missing-nested.scm", profile(font=swap(f' (sha256 "{D}")', "", FIELDS["font"])), "missing-field font/sha256")
    put("field-bare-symbol.scm", profile(_extra=["foo"]), "not-a-field ")
    put("field-string-head.scm", profile(_extra=['("font")']), "not-a-field ")
    put("field-empty-list.scm", profile(_extra=["()"]), "not-a-field ")
    put("field-nested-not-list.scm", profile(font="(font 5)"), "not-a-field font")
    put("field-catalog-empty.scm", profile(catalog="(catalog)"), "missing-field catalog/glyphnames")
    put("arity-more.scm", profile(smufl_version='(smufl-version "1.4" "x")'), "wrong-arity smufl-version")
    put("arity-none.scm", profile(generator="(generator)"), "wrong-arity generator")
    put("type-real-for-string.scm", profile(smufl_version="(smufl-version 1.4)"), "wrong-type smufl-version")
    put("type-symbol-for-string.scm", profile(generator="(generator corpus)"), "wrong-type generator")
    put("type-string-for-integer.scm", profile(font=swap("(size 1000)", '(size "1000")', FIELDS["font"])), "wrong-type font/size")
    put("type-real-for-integer.scm", profile(font=swap("(size 1000)", "(size 1000.5)", FIELDS["font"])), "wrong-type font/size")
    put("range-units-per-em.scm", profile(font=swap("(units-per-em 1000)", "(units-per-em 15)", FIELDS["font"])), "out-of-range font/units-per-em")
    put("range-size-zero.scm", profile(font=swap("(size 1000)", "(size 0)", FIELDS["font"])), "out-of-range font/size")
    put("pattern-sha-upper.scm", profile(font=swap(D, "D" * 64, FIELDS["font"])), "bad-value font/sha256")
    put("pattern-sha-short.scm", profile(font=swap(D, "d" * 63, FIELDS["font"])), "out-of-range font/sha256")
    put("pattern-empty-string.scm", profile(generator='(generator "")'), "out-of-range generator")
    put("enum-outlines.scm", profile(font=swap("(outlines cff)", "(outlines cff2)", FIELDS["font"])), "bad-value font/outlines")
    put("enum-outlines-string.scm", profile(font=swap("(outlines cff)", '(outlines "cff")', FIELDS["font"])), "wrong-type font/outlines")
    put("enum-versions.scm", profile(metadata=swap("(versions equal)", "(versions unknown)", FIELDS["metadata"])), "bad-value metadata/versions")

    # ---- schema: entries
    put("default-unknown.scm", profile(engraving_defaults="(engraving-defaults (fooThickness 1))"), "unknown-entry engraving-defaults/fooThickness")
    put("default-negative.scm", profile(engraving_defaults="(engraving-defaults (staffLineThickness -0.1))"), "out-of-range engraving-defaults/staffLineThickness")
    put("default-twice.scm", profile(engraving_defaults="(engraving-defaults (staffLineThickness 0.1) (staffLineThickness 0.2))"), "duplicate-entry engraving-defaults/staffLineThickness")
    put("default-not-list.scm", profile(engraving_defaults="(engraving-defaults 5)"), "not-an-entry engraving-defaults")
    put("default-number-head.scm", profile(engraving_defaults="(engraving-defaults (5 1))"), "not-an-entry engraving-defaults")
    put("default-too-many.scm", profile(engraving_defaults="(engraving-defaults " + " ".join(["(staffLineThickness 1)"] * 65) + ")"), "too-many-entries engraving-defaults")
    put("default-no-value.scm", profile(engraving_defaults="(engraving-defaults (staffLineThickness))"), "wrong-arity engraving-defaults/staffLineThickness")
    G = FIELDS["glyphs"]
    put("glyph-codepoint-ascii.scm", profile(glyphs=swap("57508", "65", G)), "out-of-range glyphs/noteheadBlack")
    put("glyph-codepoint-real.scm", profile(glyphs=swap("57508", "57508.5", G)), "wrong-type glyphs/noteheadBlack")
    put("glyph-codepoint-missing.scm", profile(glyphs="(glyphs (noteheadBlack))"), "wrong-arity glyphs/noteheadBlack")
    put("glyph-name-dash.scm", profile(glyphs=swap("noteheadBlack", "notehead-black", G)), "bad-value glyphs/notehead-black")
    put("glyph-twice.scm", profile(glyphs="(glyphs (noteheadBlack 57508 (advance 1)) (noteheadBlack 57508 (advance 1)))"), "duplicate-entry glyphs/noteheadBlack")
    put("glyph-bbox-inverted.scm", profile(glyphs=swap("(bbox 0 -0.5 1.18 0.5)", "(bbox 1.18 -0.5 0 0.5)", G)), "out-of-order glyphs/noteheadBlack/bbox")
    put("glyph-bbox-inverted-y.scm", profile(glyphs=swap("(bbox 0 -0.5 1.18 0.5)", "(bbox 0 0.5 1.18 -0.5)", G)), "out-of-order glyphs/noteheadBlack/bbox")
    put("glyph-bbox-three.scm", profile(glyphs=swap("(bbox 0 -0.5 1.18 0.5)", "(bbox 0 -0.5 1.18)", G)), "wrong-arity glyphs/noteheadBlack/bbox")
    put("glyph-bbox-string.scm", profile(glyphs=swap("(bbox 0 -0.5 1.18 0.5)", '(bbox 0 -0.5 "1.18" 0.5)', G)), "wrong-type glyphs/noteheadBlack/bbox")
    put("glyph-bbox-far.scm", profile(glyphs=swap("(bbox 0 -0.5 1.18 0.5)", "(bbox 0 -0.5 300 0.5)", G)), "out-of-range glyphs/noteheadBlack/bbox")
    put("glyph-advance-missing.scm", profile(glyphs=swap("(advance 1.18) ", "", G)), "missing-field glyphs/noteheadBlack/advance")
    put("glyph-part-unknown.scm", profile(glyphs=swap("(advance 1.18)", "(advance 1.18) (color 1)", G)), "unknown-field glyphs/noteheadBlack/color")
    put("anchor-unknown.scm", profile(glyphs=swap("stemUpSE", "stemUp", G)), "unknown-entry glyphs/noteheadBlack/anchors/stemUp")
    put("anchor-three.scm", profile(glyphs=swap("(stemUpSE 1.18 0.168)", "(stemUpSE 1.18 0.168 0)", G)), "wrong-arity glyphs/noteheadBlack/anchors/stemUpSE")
    put("anchor-twice.scm", profile(glyphs=swap("(stemUpSE 1.18 0.168)", "(stemUpSE 1.18 0.168) (stemUpSE 1 1)", G)), "duplicate-entry glyphs/noteheadBlack/anchors/stemUpSE")
    put("open-still-checks-known.scm", profile(format="(format 1 3)", glyphs=swap("(bbox 0 -0.5 1.18 0.5)", "(bbox 0 -0.5 1.18 0.5 9)", G)), "wrong-arity glyphs/noteheadBlack/bbox")
    put("open-still-refuses-duplicates.scm", profile(format="(format 1 3)", _extra=["(future 1)", "(future 2)"]), "duplicate-field future")

    # ---- the two hostile files of the 01.03 spike, in the format 1 envelope
    t = swap("(advance 1.18)", "(advance #.(begin (system \"touch PWNED\") 1))")
    put("spike-readeval.scm", t, at(t, "#.", "bad-character"))
    t = swap("(staffLineThickness 0.13)", "(staffLineThickness +inf.0)").replace("(bbox 0 -0.5 1.18 0.5)", '(bbox 0 -0.5 "wide" 0.5)')
    put("spike-types.scm", t, at(t, "+inf", "bad-character"))

    # bytes, not text: on Windows text mode would write CRLF
    (OUT / "expected.json").write_bytes((json.dumps({
        "note": "Hostile and valid profiles of format 1 (GATE-04), with the verdict that both readers "
                "(smufl_core.profile and adapter/ly/smufl/profile.scm) must give: ok, or the error code "
                "and where (byte offset for reading errors, path of keys for schema errors). Written "
                "from the specification in contract/gate-04-profilo.md; large cases are built by "
                "tools/profile_corpus.py.",
        "cases": dict(sorted(cases.items()))}, indent=1, ensure_ascii=True) + "\n").encode("ascii"))
    return cases



def main(argv=None):
    command = (argv or sys.argv[1:] or ["check"])[0]
    if command == "write":
        for old in CORPUS.glob("*.scm"):
            old.unlink()
        print(len(write(CORPUS)), "cases written")
        return 0
    with tempfile.TemporaryDirectory() as tmp:
        write(tmp)
        made = sorted(p.name for p in Path(tmp).iterdir())
        kept = sorted(p.name for p in CORPUS.iterdir())
        same = made == kept and all(filecmp.cmp(Path(tmp) / n, CORPUS / n, shallow=False) for n in made)
    print("corpus/hostile/profile:", "identical" if same else "DIFFERENT")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
