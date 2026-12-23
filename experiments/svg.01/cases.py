#!/usr/bin/env python3
"""SVG.01: single questions about the prototypes, each with a small score.

  cases.py --out DIR [--json FILE] [CASE ...]

  fonts        two SMuFL fonts and Emmentaler in one document
  same_layout  everything but the music glyphs is the same with text and with paths
  truetype     a TrueType font made here from Bravura: quadratic curves, 2048 units, composites
  transforms   rotated, scaled, coloured glyphs against the finished layout
  crop         -dcrop and -dpreview of the svg and of the cairo backend
  injection    hostile text, URL, output attributes, file name: what reaches the SVG
  no_gs        svg without Ghostscript and without any other program in PATH
  no_links     -dno-point-and-click

Prints one line per check, ``ok`` or ``NO``; the answers are findings, not a pass or fail of the
task. Needs the files of ``proto.py build --out DIR``. The TrueType font stays in DIR: it is a
modified version of an OFL font and is not distributed; it has another name.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))

import inspect_svg  # noqa: E402
import proto  # noqa: E402

adapter, baseline = proto.adapter, proto.baseline
SCORE = r'\score { { c4 g\mf bes8 fis16 eis r2 } }' + "\n"
HEAD = '\\version "2.26.0"\n\\header { tagline = ##f }\n'


def music(svg):
    """The SVG without what draws music glyphs."""
    svg = proto.TEXT.sub("", svg)
    return re.sub(r'<path [^>]*stroke-width="0(?:\.0+)?"[^>]*(?:/>|></path>)\n', "", svg)


def run(case, name, variant, version, source, args=(), text=None, font_id="bravura", truth=False):
    out = case.out / version / name / variant
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    if not isinstance(source, Path):
        path = out / "score.ly"
        path.write_text(HEAD + source, encoding="utf-8")
        source = path
    code, stdout, stderr = proto.compile_(variant, version, font_id, source, out, case.work, truth=truth,
                                          args=args, text=text)
    if truth:
        (out / "truth.tsv").write_text(stdout, encoding="utf-8")
    return out, code, stderr


def fonts(case, version):
    text = proto.settings
    for variant in ("text", "path", "path-cairo", "svgfont", "native-use", "cairo"):
        body = text(proto.LILYPOND[variant], ["bravura", "leland"], case.data(version, variant), on=False)
        out, code, err = run(case, "fonts", variant, version, proto.ROOT / "corpus/svg/two-fonts.ly",
                             [f"-I{proto.ROOT / 'adapter/ly'}", f"-I{adapter.OTF}"], body)
        warned = [x for x in err.splitlines() if "warning" in x or "error" in x]
        svg = proto.pages(out)[0].read_text("utf-8")
        yield variant, code == 0 and not warned, {"exit": code, "warnings": warned[:2], "bytes": len(svg)}
        if variant == "text":
            loaded = {"Bravura": case.fonts["bravura"], "Leland": case.fonts["leland"]}
            used = {k: len(v) for k, v in proto.text_glyphs(svg).items()}
            new = proto.to_use(svg, loaded)
            ids = re.findall(r'<path id="([^"]+)"', new)
            yield "use", len(ids) == len(set(ids)) == sum(used.values()), {"outlines": used, "ids": len(ids)}
        elif variant in ("path", "path-cairo", "svgfont", "native-use"):
            yield variant + " no text glyph left", not proto.text_glyphs(svg), {}


def same_layout(case, version):
    for font_id in proto.adapter.FONTS:
        for variant in ("path", "path-cairo", "use", "adapter"):
            base = case.build / version / font_id
            if not (base / variant).is_dir():
                continue
            same = [music(a.read_text("utf-8")) == music(
                        re.sub(r"<defs>.*?</defs>\n|<use .*?/>\n", "", b.read_text("utf-8"), flags=re.S))
                    for a, b in zip(proto.pages(base / "text"), proto.pages(base / variant))]
            yield f"{font_id} {variant}", all(same) and len(same) == 2, {"pages": len(same)}


def truetype_font(path):
    from fontTools import subset
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.cu2quPen import Cu2QuPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen
    from fontTools.ttLib import TTFont
    source = TTFont(adapter.OTF / "Bravura.otf")
    options = subset.Options(layout_features=[], glyph_names=True)
    worker = subset.Subsetter(options)
    worker.populate(unicodes=proto.mapped_codepoints(proto_profile("bravura", path.parent)))
    worker.subset(source)
    k, glyphs, order = 2048 / 1000, {}, source.getGlyphOrder()
    cmap, drawn = source.getBestCmap(), source.getGlyphSet()
    for name in order:
        pen = TTGlyphPen(None)
        drawn[name].draw(TransformPen(Cu2QuPen(pen, 0.5, reverse_direction=True), (k, 0, 0, k, 0, 0)))
        glyphs[name] = pen.glyph()
    flat, double = cmap[0xE260], cmap[0xE264]           # a composite: two flats side by side
    pen = TTGlyphPen(dict(glyphs))
    pen.addComponent(flat, (1, 0, 0, 1, 0, 0))
    pen.addComponent(flat, (1, 0, 0, 1, round(0.7 * 512), 0))
    glyphs[double] = pen.glyph()
    builder = FontBuilder(2048, isTTF=True)
    builder.setupGlyphOrder(order)
    builder.setupCharacterMap(cmap)
    builder.setupGlyf(glyphs)
    metrics = {}
    for name in order:
        g = builder.font["glyf"][name]
        g.recalcBounds(builder.font["glyf"])
        metrics[name] = (round(source["hmtx"][name][0] * k), getattr(g, "xMin", 0))
    builder.setupHorizontalMetrics(metrics)
    builder.setupHorizontalHeader(ascent=4000, descent=-4000)
    builder.setupNameTable({"familyName": "SvgAuditTT", "styleName": "Regular", "psName": "SvgAuditTT-Regular",
                            "fullName": "SvgAuditTT", "uniqueFontIdentifier": "SvgAuditTT", "version": "1.482"})
    builder.setupOS2(sTypoAscender=4000, sTypoDescender=-4000, usWinAscent=4000, usWinDescent=4000)
    builder.setupPost()
    builder.save(path)


def proto_profile(font_id, directory):
    return adapter.write_profile(font_id, directory)[1]


def truetype(case, version):
    """Runs the whole pipeline of the core and the prototypes on the TrueType font."""
    work = case.data(version, "truetype")
    file = work / "SvgAuditTT.otf"                      # the adapter asks the profile, not the suffix
    if not file.exists():
        truetype_font(file)
    from smufl_core import fontcache, outlinefile, profile
    catalog = adapter.b.load_catalog()
    meta = json.loads((proto.ROOT / "data/fonts/bravura/bravura_metadata.json").read_text("utf-8"))
    (work / "metadata.json").write_text(json.dumps({**meta, "fontName": "SvgAuditTT"}), encoding="utf-8")
    entry = fontcache.FontCache(catalog).load(file, work / "metadata.json")
    (work / "tt.smufl.scm").write_bytes(profile.generate(entry, catalog))
    font = proto.Font(file)
    codes = proto.mapped_codepoints(work / "tt.smufl.scm")
    count = proto.write_outlines(font, work / "tt.outlines.scm", codes)
    drawn = work / "adapter"                            # the files a user would have
    drawn.mkdir(exist_ok=True)
    (drawn / "tt.smufl.scm").write_bytes((work / "tt.smufl.scm").read_bytes())
    (drawn / "tt.outlines.scm").write_bytes(outlinefile.generate(entry, catalog))
    kinds = {s[0] for c in codes if c in font.gids for k in font.contours(c) for s in k}
    yield "outlines", kinds == {"M", "L", "Q"} and count > 100, {"glyphs": count, "segments": "".join(sorted(kinds))}
    for variant in ("text", "path", "path-cairo", "cairo", "adapter"):
        text = None if variant == "adapter" else "\n".join([
            '\\version "2.26.0"', f"#(define-public svg-proto-mode '{proto.LILYPOND[variant]})",
            f"#(define-public svg-proto-outlines '((\"SvgAuditTT.otf\" . {proto.scheme(work / 'tt.outlines.scm')})))",
            f"\\include {proto.scheme(adapter.ADAPTER)}", "\\smuflSet svg-text keep",
            f"\\smuflLoad {proto.scheme(file)} {proto.scheme(work / 'tt.smufl.scm')}",
            f"\\include {proto.scheme(proto.HERE / 'proto.ily')}", "\\layout { \\context { \\Score \\smuflOn } }",
            f"\\include {proto.scheme(proto.HERE / 'truth.ily')}"]) + "\n"
        if variant == "adapter":
            text = adapter.settings(file, drawn / "tt.smufl.scm", probe=False)
        score = r"\score { { \key es \major c'4-. g'\mf beses'8 fis''16 eisis'' r2 \clef bass c1\trill } }"
        out, code, err = run(case, "truetype", variant, version, score, text=text, truth=True)
        if variant == "text":
            yield "composite used", "\ue264" in proto.pages(out)[0].read_text("utf-8"), {}
            continue
        result = measured(out, file)
        # curves are compared with TrueType outlines; em 2048
        yield variant, code == 0 and not result["missing"] and result["beyond"] == 0, {"exit": code, **result}


def measured(out, *extra):
    """Geometry of one directory, for fonts outside of .cache too. The reference is the layout of
    the ``text`` variant: with paths no glyph is left in the page to ask for."""
    names = {Path(f).stem for f in extra}
    original = inspect_svg.is_music
    inspect_svg.is_music = lambda f: original(f) or Path(f).stem in names
    try:
        g = inspect_svg.geometry(out)
    finally:
        inspect_svg.is_music = original
    return {"missing": g["missing"], **(inspect_svg.summary(g["smufl"]) or {"glyphs": 0, "beyond": -1})}


def transforms(case, version):
    score = r'''\markup \line { \rotate #30 \smuflGlyph "gClef" \scale #'(2 . 0.5) \smuflGlyph "fClef"
      \scale #'(-1 . 1) \rotate #200 \smuflGlyph "flag8thUp" \with-color #red \magnify #3 \smuflGlyph "ornamentTrill" }
      \score { { \override NoteHead.color = #blue c'4 \once \override NoteHead.rotation = #'(45 0 0) c'2-> } }'''
    for variant in ("text", "path", "path-cairo", "native-use", "cairo", "adapter"):
        out, code, err = run(case, "transforms", variant, version, score, truth=True)
        if variant == "text":
            continue
        result = measured(out)
        yield variant, code == 0 and not result["missing"] and result["beyond"] == 0, {"exit": code, **result}


def crop(case, version):
    for variant in ("path", "path-cairo", "native-use", "cairo"):
        out, code, err = run(case, "crop", variant, version, SCORE, ["-dcrop", "-dpreview"])
        for kind in ("cropped", "preview"):
            files = list(out.glob(f"*{kind}*.svg"))
            data = files[0].read_text("utf-8") if files else ""
            glyphs = len(re.findall(r"<use |<path [^>]*transform=\"scale|<path stroke-width=\"0", data))
            yield f"{variant} {kind}", code == 0 and glyphs > 5 and not proto.text_glyphs(data), {
                "exit": code, "files": len(files), "glyph elements": glyphs,
                "size": re.findall(r'(?:width|height|viewBox)="([^"]*)"', data)[:3],
                "links": data.count("<a "), "id": "".join(re.findall(r'id="glyph-0-0"', data)[:1])}


HOSTILE = r'''
\markup { "<script>alert(1)</script> & \"q\" ]]>" }
\markup \with-url "javascript:alert(1)" "link"
\markup \with-url "https://example.org/?a=1&b=\"2\"><script>alert(2)</script>" "link two"
\markup \override #'(font-name . "X\" onload=\"alert(3)") "family"
\score { { \once \override NoteHead.output-attributes = #'((onclick . "alert(4)")) c'4
           \once \override NoteHead.output-attributes = #'((id . "a\"><script>alert(5)</script>")) c'4 } }
'''
PARTS = {"text": r"<script>alert\(1\)", "url with a script scheme": r'href="javascript:',
         "url attribute": r"<script>alert\(2\)", "font family": r'" onload="alert\(3\)',
         "event attribute": r'onclick="alert\(4\)"', "attribute value": r"<script>alert\(5\)"}


def injection(case, version):
    for variant in ("path", "cairo"):
        out, code, err = run(case, "injection", variant, version, HOSTILE)
        svg = "".join(p.read_text("utf-8", "replace") for p in proto.pages(out))
        for name, pattern in PARTS.items():
            yield f"{variant} {name} kept out", not re.search(pattern, svg), {"exit": code}
    # the same document without the adapter: is the hole of LilyPond?
    out, code, err = run(case, "injection", "plain", version, HOSTILE, text='\\version "2.26.0"\n')
    svg = "".join(p.read_text("utf-8", "replace") for p in proto.pages(out))
    for name, pattern in PARTS.items():
        yield f"LilyPond alone, {name} kept out", not re.search(pattern, svg), {"exit": code}
    # a score in a directory with every special character
    folder = case.out / version / "injection" / "a & b \"c\" <d> 'e' %41 #f"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "score.ly").write_text(HEAD + SCORE, encoding="utf-8")
    out, code, err = run(case, "injection", "path-cairo", version, folder / "score.ly")
    try:
        links = [e.get(inspect_svg.HREF) for f in proto.pages(out) for e in ElementTree.parse(f).iter()
                 if e.tag == inspect_svg.SVG + "a"]
        yield "file name", bool(links), {"exit": code, "link": links[0][-80:]}
    except ElementTree.ParseError as error:
        yield "file name", False, {"exit": code, "xml": str(error)}


def no_gs(case, version):
    tree = case.out / f"no-gs-{version}"
    if not tree.exists():
        shutil.copytree(baseline.binary(version).parent.parent, tree, symlinks=True,
                        ignore=shutil.ignore_patterns("gs", "gs*.bin", "ghostscript"))
    original = baseline.binary
    for variant in ("path", "path-cairo", "cairo"):
        out = case.out / version / "no_gs" / variant
        out.mkdir(parents=True, exist_ok=True)
        (out / "score.ly").write_text(HEAD + SCORE, encoding="utf-8")
        text = out / "settings.ily"
        text.write_text(proto.settings(proto.LILYPOND[variant], ["bravura"], case.work, keep=variant != "cairo"))
        env = {"PATH": "/nonexistent", "HOME": str(out), "TMPDIR": str(out), "LANG": "C.UTF-8"}
        r = subprocess.run([str(tree / "bin/lilypond"), *(["-dbackend=cairo"] if variant == "cairo" else []), "--svg",
                            f"-dinclude-settings={text}", f"-I{case.work}", "-o", str(out), str(out / "score.ly")],
                           cwd=out, env=env, capture_output=True, text=True, errors="replace")
        yield variant, r.returncode == 0 and bool(proto.pages(out)), {"exit": r.returncode,
                                                                    "gs": (tree / "libexec/gs").exists()}
    assert baseline.binary is original


def no_links(case, version):
    out, code, err = run(case, "no_links", "path", version, SCORE, ["-dno-point-and-click"])
    svg = proto.pages(out)[0].read_text("utf-8")
    yield "path", code == 0 and "<a " not in svg, {"exit": code, "bytes": len(svg)}


class Case:
    def __init__(self, out):
        self.build = Path(out).resolve()
        self.out = self.build / "cases"
        self.work, self.fonts = proto.prepare(self.build / "work", ["bravura", "leland"])

    def data(self, version, name):
        """A private copy of the profiles and outlines, for the cases that write there."""
        path = self.out / version / "data" / name
        path.mkdir(parents=True, exist_ok=True)
        for f in self.work.glob("*.s*"):
            if f.is_file():
                shutil.copy(f, path)
        return path


CASES = (fonts, same_layout, truetype, transforms, crop, injection, no_gs, no_links)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", required=True)
    parser.add_argument("--json", type=Path)
    parser.add_argument("cases", nargs="*")
    args = parser.parse_args()
    case, chosen = Case(args.out), [c for c in CASES if not args.cases or c.__name__ in args.cases]
    for version in adapter.VERSIONS:
        proto.patched_tree(version, case.work)
    jobs = [(c, v) for c in chosen for v in adapter.VERSIONS]
    with ThreadPoolExecutor(max_workers=6) as pool:
        # one at a time for `truetype` and `transforms`: they change inspect_svg while they measure
        alone = [j for j in jobs if j[0] in (truetype, transforms)]
        futures = {j: pool.submit(lambda j=j: list(j[0](case, j[1]))) for j in jobs if j not in alone}
        results = {j: f.result() for j, f in futures.items()}
    results.update({j: list(j[0](case, j[1])) for j in alone})
    table = {}
    for (c, version), rows in sorted(results.items(), key=lambda x: (CASES.index(x[0][0]), x[0][1])):
        for name, ok, detail in rows:
            table.setdefault(c.__name__, {}).setdefault(version, {})[name] = {"ok": bool(ok), **detail}
            print("ok" if ok else "NO", c.__name__, version, name, json.dumps(detail, ensure_ascii=False))
    if args.json:
        args.json.write_text(json.dumps(table, indent=1, sort_keys=True, ensure_ascii=False) + "\n", "utf-8")


if __name__ == "__main__":
    main()
