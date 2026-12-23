#!/usr/bin/env python3
"""SVG.01 prototypes: the same score as SVG by every strategy of the audit.

  proto.py build --out DIR [--font ID ...] [--version V ...] [--source FILE]

Writes ``DIR/<version>/<font>/<variant>/*.svg`` and prints one line for each. Variants:

  text        A   svg backend, glyphs as text (``svg-text keep``)
  font-otf    B   ``text`` plus the whole font as a data URI in ``@font-face``
  font-sub    B   the same with a subset of the font (OTF); needs fontTools, only here
  font-woff   B   the same subset as WOFF 1.0
  svgfont     C   native: an SVG font next to the score, drawn by the svg backend itself
  path        C   ``path`` stencils from outlines written by the core
  path-cairo  C+E ``path`` stencils, outlines asked to LilyPond's Cairo at run time
  use         D   ``text`` rewritten by :func:`to_use`: ``<defs>`` once, ``<use>`` for each glyph
  native-use  F   ``svgfont`` with the svg backend patched (``native/``) to write defs and use
  cairo       E   the cairo backend
  adapter     C   not a prototype: the adapter as it is (SVG.02), with the outlines of the core

Nothing here is used by the adapter. Needs ``.cache`` (binaries and fonts).
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from xml.sax.saxutils import quoteattr

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

import adapter_check as adapter  # noqa: E402
import baseline  # noqa: E402
from smufl_core import otf, outline  # noqa: E402
from smufl_core.safejson import read_bounded  # noqa: E402

VARIANTS = ("text", "font-otf", "font-sub", "font-woff", "svgfont", "path", "path-cairo", "use",
            "native-use", "cairo", "adapter")
LILYPOND = {"adapter": "adapter", "text": "text", "font-otf": "text", "font-sub": "text", "font-woff": "text", "use": "text",
            "svgfont": "svgfont", "native-use": "svgfont", "path": "path", "path-cairo": "cairo",
            "cairo": "text"}
CORPUS = ROOT / "corpus" / "svg" / "notation.ly"
XLINK = "http://www.w3.org/1999/xlink"


# ------------------------------------------------------------------ outlines

class Font:
    """Outlines of a CFF or TrueType font by codepoint and by glyph name, in font units."""

    def __init__(self, path):
        self.path = Path(path)
        self.data = read_bounded(self.path, otf.MAX_FONT_BYTES)
        tables = otf._tables(otf._Reader(self.data))
        self.units = tables["head"].u16(18)
        count = tables["maxp"].u16(4)
        if "CFF " in tables:
            self.names = otf._cff_names(tables["CFF "])
            self._source = outline.Cff(tables["CFF "], self.units)
        else:
            self.names = []
            self._source = outline.Glyf(tables["glyf"], tables["loca"], bool(tables["head"].u16(50)), count)
        self.gids = otf._cmap_gids(tables["cmap"], count)
        self._by_name = {n: i for i, n in enumerate(self.names)}
        self._cache = {}
        self._sha = hashlib.sha256(self.data).hexdigest()

    def contours(self, key):
        """``key`` is a codepoint, a glyph name or ``("gid", n)``."""
        if not self.names and isinstance(key, str):     # TrueType: LilyPond says uniXXXX
            key = int(key.removeprefix("uni"), 16)
        if key not in self._cache:
            gid = key[1] if isinstance(key, tuple) else \
                self.gids[key] if isinstance(key, int) else self._by_name[key]
            self._cache[key] = self._source.contours(gid)
        return self._cache[key]

    def identity(self):
        return self._sha


def number(value):
    """Shortest text of a coordinate with at most three decimals."""
    text = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def path_data(contours):
    """SVG path data in font units, y upwards; quadratic curves stay quadratic."""
    return "".join(seg[0] + " ".join(number(v) for v in seg[1:]) for c in contours for seg in (*c, ("Z",)))


def commands(contours):
    """The commands of a ``path`` stencil; it has no quadratic curves, which are raised to cubic."""
    out = []
    for contour in contours:
        x = y = 0.0
        for seg in contour:
            if seg[0] == "Q":
                x1, y1, x2, y2 = seg[1:]
                points = (x + 2 * (x1 - x) / 3, y + 2 * (y1 - y) / 3,
                          x2 + 2 * (x1 - x2) / 3, y2 + 2 * (y1 - y2) / 3, x2, y2)
            else:
                points = seg[1:]
            out += [{"M": "moveto", "L": "lineto", "Q": "curveto", "C": "curveto"}[seg[0]],
                    *(number(v) for v in points)]
            x, y = seg[-2:]
        out.append("closepath")
    return " ".join(out)


def write_outlines(font, path, codepoints=None):
    """File of the ``path`` prototype: ``(UNITS (CODEPOINT command ...) ...)``."""
    wanted = sorted(c for c in (codepoints or font.gids) if c in font.gids and 0xE000 <= c <= 0xF8FF)
    rows = [f"({c} {commands(font.contours(c))})" for c in wanted if font.contours(c)]
    Path(path).write_text(f"({font.units}\n" + "\n".join(rows) + ")\n", encoding="ascii")
    return len(rows)


def write_svg_font(font, path, codepoints=None):
    """An SVG font as the svg backend reads it: names of the font file, 1000 units per em."""
    k = 1000 / font.units
    rows = []
    for code in sorted(c for c in (codepoints or font.gids) if 0xE000 <= c <= 0xF8FF and c in font.gids):
        shape = [[(s[0], *(v * k for v in s[1:])) for s in c] for c in font.contours(code)]
        data = f' d="{path_data(shape)}"' if shape else ""
        rows.append(f'<glyph glyph-name="{font.names[font.gids[code]]}" unicode="&#x{code:x};"{data} />')
    Path(path).write_text('<svg xmlns="http://www.w3.org/2000/svg"><defs>\n<font>\n' + "\n".join(rows)
                          + "\n</font>\n</defs></svg>\n", encoding="ascii")


def mapped_codepoints(profile_file):
    """Codepoints of the profile that the mapping of the adapter can ask for."""
    text = (ROOT / "adapter" / "ly" / "smufl" / "mapping.smufl.scm").read_text(encoding="utf-8")
    words = set(re.findall(r"[A-Za-z0-9]+", text))
    return {int(code) for name, code in re.findall(r"\(([A-Za-z0-9]+) (\d{5}) ", profile_file.read_text("utf-8"))
            if name in words}


# ------------------------------------------------------------------ rewriting text glyphs

TEXT = re.compile(r'<text font-family="([^"]*)" font-size="([\d.]+)" text-anchor="start" fill="currentColor">\n'
                  r'<tspan>([\ue000-\uf8ff])</tspan>\n</text>\n')


def text_glyphs(svg):
    """``{family: {codepoint, ...}}`` of the music glyphs written as text."""
    out = {}
    for m in TEXT.finditer(svg):
        out.setdefault(m[1], set()).add(ord(m[3]))
    return out


def with_defs(svg, block):
    """``svg`` with ``block`` before the drawing, which starts after ``</style>``."""
    head, mark, body = svg.partition("</style>\n")
    if not mark:
        raise ValueError("not an SVG of the svg backend")
    return head + mark + block + body


def glyph_id(font, code):
    """An id that says which outline it is: the same id is always the same drawing, so two SVG in
    one HTML page may both hold it."""
    return f"g{font.identity()[:16]}-{code:x}"


def to_use(svg, fonts):
    """Strategy D: ``fonts`` is ``{family: Font}``."""
    used = {}

    def one(match):
        font, code = fonts[match[1]], ord(match[3])
        used[glyph_id(font, code)] = font, code
        scale = repr(round(float(match[2]) / font.units, 9))
        return (f'<use xlink:href="#{glyph_id(font, code)}" transform="scale({scale} -{scale})" '
                'fill="currentColor"/>\n')

    body = TEXT.sub(one, svg)
    defs = "".join(f'<path id="{i}" d="{path_data(f.contours(c))}"/>\n' for i, (f, c) in sorted(used.items()))
    return with_defs(body, f"<defs>\n{defs}</defs>\n")


def subset(font, codepoints, flavor=None):
    from fontTools import subset as sub  # a tool of the experiment, not of the project
    from fontTools.ttLib import TTFont
    options = sub.Options(layout_features=[], name_IDs=["*"], notdef_outline=True, flavor=flavor)
    tt = TTFont(io.BytesIO(font.data), recalcTimestamp=False)
    worker = sub.Subsetter(options)
    worker.populate(unicodes=codepoints)
    worker.subset(tt)
    tt.flavor = flavor
    out = io.BytesIO()
    tt.save(out)
    return out.getvalue()


def to_font_face(svg, fonts, kind):
    """Strategy B. The family is renamed, or an installed Bravura would hide a failure."""
    rules = []
    for family, codes in sorted(text_glyphs(svg).items()):
        font = fonts[family]
        data = font.data if kind == "font-otf" else subset(font, codes, "woff" if kind == "font-woff" else None)
        mime, form = ("font/woff", "woff") if kind == "font-woff" else ("font/otf", "opentype")
        name = f"smufl-{font.identity()[:16]}"
        rules.append(f'@font-face {{ font-family: "{name}"; src: url("data:{mime};base64,'
                     f'{base64.b64encode(data).decode()}") format("{form}"); }}\n')
        svg = svg.replace(f'font-family="{family}"', f"font-family={quoteattr(name)}")
    return svg.replace("tspan { white-space: pre; }\n", "tspan { white-space: pre; }\n" + "".join(rules), 1)


# ------------------------------------------------------------------ compiling

def patched_tree(version, work):
    """A private copy of LilyPond with ``native/output-svg-<version>.patch``; no build is needed, the
    svg backend is Scheme. ``.cache`` is not touched."""
    source = baseline.binary(version).parent.parent
    tree = Path(work) / f"lilypond-{version}-patched"
    if not (tree / "ok").exists():
        shutil.rmtree(tree, ignore_errors=True)
        shutil.copytree(source, tree, symlinks=True)
        script = next(tree.glob("share/lilypond/*/scm/lily/output-svg.scm"))
        subprocess.run(["patch", "-s", str(script), str(HERE / "native" / f"output-svg-{version}.patch")], check=True)
        next(tree.glob("lib/lilypond/*/ccache/lily/output-svg.go")).unlink()
        (tree / "ok").touch()
    return tree / "bin" / "lilypond"


def scheme(text):
    return adapter.scheme_string(text)


def settings(mode, font_ids, data, on=True, truth=False, keep=True):
    """Text for ``-dinclude-settings``; ``on`` switches the first font on for every score."""
    lines = ['\\version "2.26.0"', f"#(define-public svg-proto-mode '{mode})",
             "#(define-public svg-proto-outlines (list " + " ".join(
                 f"(cons {scheme(adapter.FONTS[f] + '.otf')} {scheme(data / (f + '.outlines.scm'))})"
                 for f in font_ids) + "))"]
    if on:
        font_id = font_ids[0]
        lines += [f"\\include {scheme(adapter.ADAPTER)}"]
        lines += ["\\smuflSet svg-text keep"] if keep else []
        lines += [f"\\smuflLoad {scheme(adapter.OTF / (adapter.FONTS[font_id] + '.otf'))} "
                  f"{scheme(data / (font_id + '.smufl.scm'))}",
                  f"\\include {scheme(HERE / 'proto.ily')}",
                  "\\layout { \\context { \\Score \\smuflOn } }"]
    else:
        options = data / "options.ily"      # the file loads the adapter itself, then calls this
        options.write_text(f'\\version "2.26.0"\n\\smuflSet svg-text keep\n\\include {scheme(HERE / "proto.ily")}\n', "utf-8")
        include = scheme(f"\\include {scheme(options)}")
        lines += [f"#(define-public (svg-audit-options) (ly:parser-include-string {include}))"]
    if truth:
        lines.append(f"\\include {scheme(HERE / 'truth.ily')}")
    return "\n".join(lines) + "\n"


def variant_settings(variant, font_id, work, truth=False):
    """Text for ``-dinclude-settings`` of one variant; ``adapter`` has no ``proto.ily`` and asks
    for no text: what it draws is what a user gets."""
    if variant == "adapter":
        return adapter.settings(adapter.OTF / f"{adapter.FONTS[font_id]}.otf",
                                Path(work) / "adapter" / f"{font_id}.smufl.scm", probe=False)
    return settings(LILYPOND[variant], [font_id], work, truth=truth, keep=variant != "cairo")


def prepare(work, font_ids):
    """Profiles, outlines and SVG fonts of the fonts, written once in ``work``."""
    work = Path(work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    fonts = {}
    (work / "adapter").mkdir(exist_ok=True)     # apart: the prototypes have outline files too
    for font_id in font_ids:
        adapter.write_outlines(font_id, work / "adapter")
        _, profile_file = adapter.write_profile(font_id, work)
        font = fonts[font_id] = Font(adapter.OTF / f"{adapter.FONTS[font_id]}.otf")
        write_outlines(font, work / f"{font_id}.outlines.scm", mapped_codepoints(profile_file))
        write_svg_font(font, work / f"{adapter.FONTS[font_id]}.svg")
    return work, fonts


def compile_(variant, version, font_id, source, out, work, truth=False, args=(), text=None):
    """One run of LilyPond for a variant; returns (exit code, stdout, stderr)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    binary = patched_tree(version, work) if variant == "native-use" else baseline.binary(version)
    file = out / "settings.ily"
    file.write_text(text or variant_settings(variant, font_id, work, truth), encoding="utf-8")
    backend = ["-dbackend=cairo"] if variant == "cairo" else []
    env = baseline.clean_env()
    env["GUILE_AUTO_COMPILE"] = "0"
    result = subprocess.run([str(binary), *backend, "--svg", f"-dinclude-settings={file}", f"-I{work}", *args,
                             "-o", str(out), str(source)], cwd=out, env=env, capture_output=True, text=True,
                            errors="replace", timeout=900)
    return result.returncode, result.stdout, result.stderr


def rewrite(variant, files, out, fonts):
    """The variants made from the files of ``text``."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for path in files:
        svg = path.read_text(encoding="utf-8")
        new = to_use(svg, fonts) if variant == "use" else to_font_face(svg, fonts, variant)
        (out / path.name).write_text(new, encoding="utf-8")


def pages(directory):
    return sorted(Path(directory).glob("*.svg"), key=lambda p: [int(n) for n in re.findall(r"\d+", p.stem)])


def build(out, font_ids, versions, source=CORPUS, variants=VARIANTS, workers=6):
    out = Path(out).resolve()
    work, fonts = prepare(out / "work", font_ids)
    if "native-use" in variants:
        for version in versions:
            patched_tree(version, work)
    made = [v for v in variants if LILYPOND[v] == "text" and v not in ("text", "cairo")]
    compiled = [v for v in VARIANTS if v in variants and v not in made or v == "text" and made]

    def one(job):
        version, font_id, variant = job
        target = out / version / font_id / variant
        code, stdout, stderr = compile_(variant, version, font_id, source, target, work,
                                        truth=variant in ("text", "cairo"))
        if variant in ("text", "cairo"):
            (target / "truth.tsv").write_text(stdout, encoding="utf-8")
        lines = [report(job, code, [x for x in stderr.splitlines() if "warning" in x or "error" in x], target)]
        if variant == "text":
            for name in made:
                rewrite(name, pages(target), target.parent / name, {adapter.FONTS[font_id]: fonts[font_id]})
                lines.append(report((version, font_id, name), 0, [], target.parent / name))
        return lines

    def report(job, code, warned, target):
        files = pages(target)
        return bool(code or warned or not files), (
            f"{' '.join(job)}: exit {code}, {len(files)} pages, {sum(p.stat().st_size for p in files)} bytes "
            f"{warned[:3] or ''}")

    jobs = [(v, f, x) for x in compiled for v in versions for f in font_ids]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = [line for lines in pool.map(one, jobs) for line in lines]
    for _, text in results:
        print(text)
    return 1 if any(bad for bad, _ in results) else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("build")
    p.add_argument("--out", required=True)
    p.add_argument("--font", action="append", choices=sorted(adapter.FONTS))
    p.add_argument("--version", action="append", choices=adapter.VERSIONS)
    p.add_argument("--variant", action="append", choices=VARIANTS)
    p.add_argument("--source", type=Path, default=CORPUS)
    args = parser.parse_args(argv)
    return build(args.out, args.font or sorted(adapter.FONTS), args.version or adapter.VERSIONS,
                 args.source.resolve(), args.variant or VARIANTS)


if __name__ == "__main__":
    sys.exit(main())
