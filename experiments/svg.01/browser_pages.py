#!/usr/bin/env python3
"""SVG.01: HTML pages for the browser checks, from the files of ``proto.py build``.

  browser_pages.py DIR/<version>/<font> OUT

Writes ``OUT/*.html`` and ``OUT/pages.json``: ``{page: {"same_as": reference page}}``. Every page is
self-contained and runs ``checks.js``, which leaves its result in ``window.svgAudit``. The two
drivers (``chrome.mjs``, ``webkit.swift``) open the same pages. The family of the ``text`` variant
is renamed, as on a computer without the font: Bravura may be installed here.
"""

import base64
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VARIANTS = ("path", "text", "font-otf", "font-sub", "font-woff", "svgfont", "path-cairo", "use", "native-use",
            "cairo")
CSP = {"csp-inline": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:",
       "csp-strict": "default-src 'none'; script-src 'unsafe-inline'; img-src data:"}
HEAD = '<!DOCTYPE html><html><head><meta charset="utf-8">{csp}<title>{title}</title></head>'
# presentational attributes: a style attribute would be blocked by the strict policy
BODY = '<body bgcolor="#ffffff" topmargin="0" leftmargin="0" marginwidth="0" marginheight="0">{body}<script>{js}</script></body></html>'


def inline(svg):
    return re.sub(r"^<\?xml[^>]*\?>\s*", "", svg)


def main(source, out):
    source, out = Path(source), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    js = (HERE / "checks.js").read_text(encoding="utf-8")
    pages = {}

    def page(name, body, same_as, csp=None):
        meta = f'<meta http-equiv="Content-Security-Policy" content="{csp}">' if csp else ""
        (out / f"{name}.html").write_text(HEAD.format(csp=meta, title=name) + BODY.format(body=body, js=js), "utf-8")
        pages[name] = {"same_as": same_as}

    for variant in VARIANTS:
        files = sorted((source / variant).glob("*.svg"))
        one, two = (f.read_text(encoding="utf-8") for f in files[:2])
        if variant == "text":
            one, two = (re.sub(r'font-family="(?:Bravura|Leland|Petaluma)"', 'font-family="No Such Music Font"', s)
                        for s in (one, two))
        # the cairo backend draws text with other fonts: compared with itself, alone on a page
        base = "cairo" if variant == "cairo" else "path"
        data = "data:image/svg+xml;base64," + base64.b64encode(one.encode()).decode()
        (out / f"{variant}-standalone.svg").write_text(one, encoding="utf-8")
        page(f"{variant}-inline", inline(one), f"{base}-inline")
        page(f"{variant}-img", f'<img src="{data}">', f"{base}-img")
        page(f"{variant}-second", inline(two), f"{base}-second")
        # both pages of the score in one document; only the second is shown
        page(f"{variant}-pair", f'<div style="position:absolute;left:3000px">{inline(one)}</div>{inline(two)}',
             f"{base}-second")
        page(f"{variant}-hidden", f'<div style="display:none">{inline(one)}</div>{inline(two)}', f"{base}-second")
        for name, policy in CSP.items():
            page(f"{variant}-{name}", inline(one), f"{base}-{name}", policy)
    (out / "pages.json").write_text(json.dumps(pages, indent=1), encoding="utf-8")
    print(f"{len(pages)} pages in {out}")


if __name__ == "__main__":
    main(*sys.argv[1:])
