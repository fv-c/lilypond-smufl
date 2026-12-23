#!/usr/bin/env python3
"""SVG.03: the SVG of the adapter in real browsers.

  browsers.py build  OUT                        compile the scores and write the pages
  browsers.py run    OUT chrome|firefox BINARY  drive Chrome or Firefox (drive.mjs)
  browsers.py safari OUT                        open the pages in the Safari application
  browsers.py report OUT [--json FILE]          gather the results and compare the pictures

``build`` compiles ``corpus/svg/notation.ly`` and the essential corpus with three fonts and both
versions, and writes self-contained pages in ``OUT/web``: inline, ``<img>``, two SVG in one page,
the first hidden, two content security policies, the SVG alone, and two controls (LilyPond without
the adapter; a page that does ask for something over the network). Each page runs ``checks.js``.

Safari cannot be driven without changing its settings, so it walks the pages by itself and posts
what it found to a collector that listens on 127.0.0.1 only; for the ``<img>`` pages it also posts
the picture its own engine drew. No real click there, and no list of network requests: the pages
report what the Resource Timing API saw, and the control shows whether that can see anything.

Needs .cache, Node >= 22, and for ``report`` Pillow and numpy.
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools"), str(ROOT / "experiments" / "svg.01")]

import adapter_check as adapter  # noqa: E402
import proto  # noqa: E402

PORT = 8765
CSP = {"csp-inline": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:",
       "csp-strict": "default-src 'none'; script-src 'unsafe-inline'; img-src data:"}
SHEET = (slice(0, 1122), slice(0, 793))    # an A4 page in CSS pixels; a scrollbar stays outside
ESSENTIAL = sorted((ROOT / "corpus" / "essential").glob("*.ly"))
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def inline(svg):
    return re.sub(r"^<\?xml[^>]*\?>\s*", "", svg)


def private(svg):
    return sum(0xE000 <= ord(c) <= 0xF8FF for c in svg)


# ------------------------------------------------------------------ pages

def compiled(out):
    """``{(version, font, score): [(svg of the adapter, glyphs that keep writes as text), ...]}``
    and the pages of LilyPond without the adapter."""
    work, _ = proto.prepare(out / "work", sorted(adapter.FONTS))
    jobs = [(v, f, s) for v in adapter.VERSIONS for f in sorted(adapter.FONTS) for s in [proto.CORPUS, *ESSENTIAL]]

    def one(job):
        version, font_id, source = job
        pages = {}
        for variant in ("adapter", "text"):
            target = out / "svg" / version / font_id / source.stem / variant
            code, _, err = proto.compile_(variant, version, font_id, source, target, work)
            if code:
                raise RuntimeError(f"{job} {variant}: {err[-500:]}")
            pages[variant] = [p.read_text(encoding="utf-8") for p in proto.pages(target)]
        return [(a, private(t)) for a, t in zip(pages["adapter"], pages["text"], strict=True)]

    with ThreadPoolExecutor(max_workers=6) as pool:
        found = dict(zip([(v, f, s.stem) for v, f, s in jobs], pool.map(one, jobs)))
    target = out / "svg" / "plain"
    code, _, err = proto.compile_("adapter", "2.26.0", "bravura", proto.CORPUS, target, work,
                                  text=adapter.settings(on=False, probe=False))
    if code:
        raise RuntimeError(err[-500:])
    return found, [p.read_text(encoding="utf-8") for p in proto.pages(target)]


def build(out):
    found, plain = compiled(out)
    web = out / "web"
    shutil.rmtree(web, ignore_errors=True)
    web.mkdir()
    pages = []

    def add(name, body=None, expected=None, svg=None, **more):
        pages.append({"name": name, "file": f"{name}.svg" if svg else f"{name}.html", "body": body,
                      "expected": expected, **more})
        if svg:
            (web / f"{name}.svg").write_text(svg, encoding="utf-8")

    for (version, font_id, score), svgs in sorted(found.items()):
        key = f"{version}-{font_id}-{score}"
        if score != "notation":
            for i, (svg, n) in enumerate(svgs, 1):
                add(f"{key}-inline-{i}", inline(svg), n, click=True)
            continue
        (one, n1), (two, n2) = svgs[:2]
        data = "data:image/svg+xml;base64," + base64.b64encode(one.encode()).decode()
        add(f"{key}-inline-1", inline(one), n1, click=True)
        add(f"{key}-inline-2", inline(two), n2, click=True)
        add(f"{key}-img", f'<img src="{data}" alt="">', 0, same_as=f"{key}-inline-1", canvas=True)
        add(f"{key}-stack", inline(one) + inline(two), n1 + n2, same_as=f"{key}-inline-1")
        add(f"{key}-hidden", f'<div style="display:none" data-hidden>{inline(one)}</div>{inline(two)}', n2,
            same_as=f"{key}-inline-2")
        for name, policy in CSP.items():
            add(f"{key}-{name}", inline(one), n1, csp=policy, same_as=f"{key}-inline-1")
        add(f"{key}-standalone", svg=one, same_as=f"{key}-inline-1")
    add("control-plain-inline", inline(plain[0]), None)
    add("control-plain-csp-strict", inline(plain[0]), None, csp=CSP["csp-strict"], same_as="control-plain-inline")
    add("control-network", f'<p>control</p><img src="http://127.0.0.1:{PORT}/probe.png" alt="">', 0)

    js = (HERE / "checks.js").read_text(encoding="utf-8")
    chain = [p for p in pages if p["body"] is not None]
    for i, page in enumerate(chain):
        meta = {"name": page["name"], "expected": page["expected"], "port": PORT, "canvas": page.get("canvas", False),
                "next": chain[i + 1]["file"] if i + 1 < len(chain) else None}
        csp = f'<meta http-equiv="Content-Security-Policy" content="{page["csp"]}">' if page.get("csp") else ""
        # presentational attributes: a style attribute would be blocked by the strict policy
        (web / page["file"]).write_text(
            f'<!DOCTYPE html><html><head><meta charset="utf-8">{csp}<title>{page["name"]}</title></head>'
            '<body bgcolor="#ffffff" topmargin="0" leftmargin="0" marginwidth="0" marginheight="0">'
            f'{page["body"]}<script>const META = {json.dumps(meta)};\n{js}</script></body></html>', encoding="utf-8")
    (web / "start.html").write_text(f'<!DOCTYPE html><script>location.href = "{chain[0]["file"]}#run=" + '
                                    'encodeURIComponent("{}")</script>', encoding="utf-8")
    (web / "manifest.json").write_text(json.dumps(
        {"pages": [{k: v for k, v in p.items() if k != "body"} for p in pages]}, indent=1), encoding="utf-8")
    print(f"{len(pages)} pages in {web}")


# ------------------------------------------------------------------ collector

class Collector(BaseHTTPRequestHandler):
    web = None
    done = None
    log = []

    def log_message(self, *args):
        pass

    def reply(self, data=b"", kind="text/plain"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.log.append(f"GET {self.path}")
        self.reply(PNG, "image/png")

    def do_POST(self):
        self.log.append(f"POST {urlsplit(self.path).path}")
        size = int(self.headers.get("Content-Length", 0))
        if size > 32 << 20:
            return self.send_error(413)
        data = self.rfile.read(size).decode("utf-8", "replace")
        url = urlsplit(self.path)
        if url.path == "/png":
            name = parse_qs(url.query)["name"][0]
            if re.fullmatch(r"[\w.-]+", name) and data.startswith("data:image/png;base64,"):
                (self.web / "safari").mkdir(exist_ok=True)
                (self.web / "safari" / f"{name}.canvas.png").write_bytes(base64.b64decode(data.split(",", 1)[1]))
            return self.reply()
        if url.path == "/results":
            result = json.loads(parse_qs(data)["d"][0])
            (self.web / "safari.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
            self.reply(b"<!DOCTYPE html><title>done</title><p>SVG.03: done, this window can be closed.", "text/html")
            self.done.set()
            return None
        return self.send_error(404)


def serve(web):
    Collector.web, Collector.done, Collector.log = web, threading.Event(), []
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Collector)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def run(out, engine, binary, headless):
    server = serve(out / "web")
    try:
        code = subprocess.run(["node", str(HERE / "drive.mjs"), str(out / "web"), engine, binary,
                               *(["--headless"] if headless else [])]).returncode
    finally:
        server.shutdown()
    print(f"collector: {Collector.log.count('GET /probe.png')} requests of the control")
    return code


def safari(out):
    web = out / "web"
    (web / "safari.json").unlink(missing_ok=True)
    server = serve(web)
    try:
        subprocess.run(["open", "-a", "Safari", str(web / "start.html")], check=True)
        started = time.time()
        finished = Collector.done.wait(timeout=420)
    finally:
        server.shutdown()
    others = [line for line in Collector.log if line not in ("POST /png", "POST /results")]
    (web / "safari-requests.json").write_text(json.dumps(others), encoding="utf-8")
    version = subprocess.run(["defaults", "read", "/Applications/Safari.app/Contents/Info", "CFBundleShortVersionString"],
                             capture_output=True, text=True).stdout.strip()
    print(f"Safari {version}: {'done' if finished else 'NO ANSWER'} in {time.time() - started:.0f} s; "
          f"collector saw {others}")
    return 0 if finished else 1


# ------------------------------------------------------------------ report

def report(out, target):
    import browser_report
    from PIL import Image
    web = out / "web"
    manifest = {p["name"]: p for p in json.loads((web / "manifest.json").read_text())["pages"]}
    table = {}
    for engine in ("chrome", "firefox", "safari", "android", "ipad"):
        file = web / f"{engine}.json"
        if not file.exists():
            continue
        data = json.loads(file.read_text())
        rows, bad = data["pages"], []
        totals = dict.fromkeys(("glyphs", "linked", "own", "sameGrob", "other", "miss", "empty",
                                "clicked", "right", "wrong", "nothing", "noPixel"), 0)
        compared = {}
        for name, row in rows.items():
            page = manifest[name]
            if "error" in row:
                bad.append(f"{name}: {row['error']}")
                continue
            control = name.startswith("control-")
            if not control and "glyphs" in row:
                if row["glyphs"] != page["expected"]:
                    bad.append(f"{name}: {row['glyphs']} glyphs for {page['expected']}")
                if row["privateText"]:
                    bad.append(f"{name}: text of the font")
                for key in ("glyphs", "linked", "own", "sameGrob", "other", "miss", "empty"):
                    totals[key] += row[key]
                if row["own"] + row["empty"] != row["linked"]:
                    bad.append(f"{name}: {row['linked'] - row['own'] - row['empty']} glyphs not reached {row['lost']}")
                if "clicks" in row:
                    c = row["clicks"]
                    totals["clicked"] += c["tried"]
                    for key in ("right", "wrong", "nothing", "noPixel"):
                        totals[key] += c[key]
                    if c["right"] + c["noPixel"] != row["linked"]:
                        bad.append(f"{name}: clicks {c} for {row['linked']} glyphs")
            if not control and row.get("requests"):
                bad.append(f"{name}: requests {row['requests'][:3]}")
            # a browser asks a server for its icon by itself: not a request of the page
            asked = [u for u in row.get("resources", []) if not u.endswith("/favicon.ico")]
            if not control and asked:
                bad.append(f"{name}: resources {asked[:3]}")
            same = page.get("same_as")
            picture = web / engine / f"{name}.png"
            if same and picture.exists():
                a = browser_report.pixels(picture)[SHEET]
                b = browser_report.pixels(web / engine / f"{same}.png")[SHEET]
                if a.shape == b.shape:
                    compared[name] = round(browser_report.different(a, b)[1], 5)
        kinds = {}
        for name, moved in compared.items():
            kind = "control-plain-csp-strict" if name.startswith("control-") else \
                re.search(r"-(img|stack|hidden|csp-inline|csp-strict|standalone)$", name)[1]
            kinds[kind] = max(kinds.get(kind, 0), moved)
        network = rows.get("control-network", {})
        entry = {"engine": data.get("engine") or data.get("agent"), "headless": data.get("headless"),
                 "pages": len(rows), "totals": totals, "picture_moved_max": kinds, "problems": bad,
                 "control_network_seen": {"requests": len(network.get("requests", [])),
                                          "resources": len(network.get("resources", []))},
                 "csp_strict_fill": sorted({c for n, r in rows.items() if n.endswith("-csp-strict")
                                            for c in r.get("colors", [])}),
                 "other_fill": sorted({c for n, r in rows.items()
                                       if not n.endswith("-csp-strict") and not n.startswith("control-")
                                       for c in r.get("colors", [])})}
        if engine in ("safari", "ipad"):
            canvas = {}
            for path in sorted((web / engine).glob("*.canvas.png")):
                name = path.name.removesuffix(".canvas.png")
                drawn = Image.open(path).convert("RGB")
                reference = web / "chrome" / f"{name}.png"
                if reference.exists():
                    full = Image.open(reference).convert("L")
                    a = browser_report.pixels(path)
                    b = browser_report.pixels(reference)[:a.shape[0], :a.shape[1]]
                    canvas[name] = {"size": drawn.size, "moved_from_chrome": round(browser_report.different(a, b)[1], 5),
                                    "reference_size": full.size}
            entry["img_drawn_by_safari"] = canvas       # read back from a canvas of the page
        table[engine] = entry
        print(engine, json.dumps(entry, indent=1))
    if target:
        target.write_text(json.dumps(table, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 1 if any(e["problems"] for e in table.values()) else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("command", choices=("build", "run", "safari", "report"))
    parser.add_argument("out", type=Path)
    parser.add_argument("engine", nargs="?", choices=("chrome", "firefox"))
    parser.add_argument("binary", nargs="?")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args(argv)
    out = args.out.resolve()
    if args.command == "build":
        out.mkdir(parents=True, exist_ok=True)
        return build(out)
    if args.command == "run":
        return run(out, args.engine, args.binary, args.headless)
    if args.command == "safari":
        return safari(out)
    return report(out, args.json)


if __name__ == "__main__":
    sys.exit(main())
