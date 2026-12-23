#!/usr/bin/env python3
"""SVG.03: the pages of browsers.py on a tablet that nothing drives, opened by hand.

  ipad.py OUT ADDRESS [--port N] [--minutes N] [--code TEXT]      after browsers.py build and kit.py

Serves on ADDRESS, only under a random path, only the test pages and the kit, and prints the
address to open. The pages walk themselves as in Safari on the Mac; their results go to
OUT/ipad/safari.json. The last page links to the kit, where a person taps symbols by hand and
presses the button: taps and report go to OUT/ipad/kit.json. The server ends when that report
arrives, or after ``minutes``. Use the address of a USB link if the tablet can reach it; any
other address shows the pages to the whole network it belongs to.
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import browsers  # noqa: E402

# what a person does in the kit, sent back to this server
SPY = """<script>
(() => {
  const taps = [], send = (to, body) => fetch(to, { method: "POST", body });
  send("opened", navigator.userAgent);
  document.addEventListener("click", e => {
    if (e.target.closest && e.target.closest("button, p > a")) return;
    // the kit says nothing of a tap outside the links: record it too
    taps.push(e.target.closest && e.target.closest("a") ? document.getElementById("tap").textContent
      : "a vuoto (" + e.target.tagName + " in " + (e.target.closest("#a, #c, #d")?.id ?? "pagina") + ")");
    send("tap", taps.at(-1));
  }, true);
  document.getElementById("run").addEventListener("click", () => setTimeout(() =>
    send("report", JSON.stringify({ report: document.getElementById("report").textContent.split("\\n"), taps })), 300));
})();
</script></body></html>"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("address")
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--minutes", type=float, default=30)
    parser.add_argument("--code", default=secrets.token_hex(2), help="the path under which to serve")
    args = parser.parse_args(argv)
    out = args.out.resolve()
    web, results = out / "web", out / "ipad"
    results.mkdir(exist_ok=True)
    pages = {p["file"] for p in json.loads((web / "manifest.json").read_text())["pages"]} | {"start.html"}
    prefix = f"/{args.code}/"
    done = threading.Event()

    class Server(browsers.Collector):
        def note(self, text):
            print(time.strftime("%H:%M:%S"), self.client_address[0], text, flush=True)

        def do_GET(self):
            if not self.path.startswith(prefix):
                self.note("an address without the code of this run")
                return self.send_error(404)
            name = self.path[len(prefix):].split("?")[0].split("#")[0]
            self.log.append(f"GET {name}")
            if name == "probe.png":
                return self.reply(browsers.PNG, "image/png")
            if name == "kit.html":
                self.note("the kit is open")
                return self.reply((out / "svg03-kit.html").read_text("utf-8").replace("</body></html>", SPY)
                                  .encode(), "text/html; charset=utf-8")
            if name not in pages:
                return self.send_error(404)
            if name == "start.html":
                self.note("start: the pages are walking")
            text = (web / name).read_text("utf-8")
            # the collector of the pages is this server, not the loopback of the tablet
            text = text.replace("http://127.0.0.1:${META.port}/", prefix).replace(
                f"http://127.0.0.1:{browsers.PORT}/", prefix)
            return self.reply(text.encode(), "image/svg+xml" if name.endswith(".svg") else "text/html; charset=utf-8")

        def do_POST(self):
            if not self.path.startswith(prefix):
                return self.send_error(404)
            self.path = "/" + self.path[len(prefix):]
            if self.path.split("?")[0] in ("/png", "/results"):
                if self.path == "/results":
                    self.note("results of the pages received")
                    self.reply = lambda data=b"", kind="text/plain": browsers.Collector.reply(
                        self, f'<!DOCTYPE html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                              f'<body style="font:20px -apple-system;padding:20px"><p>Controllo automatico finito.</p>'
                              f'<p><a href="{prefix}kit.html">Apri la prova a mano</a></p>'.encode(), "text/html")
                return super().do_POST()
            size = int(self.headers.get("Content-Length", 0))
            if size > 1 << 20:
                return self.send_error(413)
            body = self.rfile.read(size).decode("utf-8", "replace")
            self.note(f"{self.path[1:]}: {body[:2000]}")
            if self.path == "/report":
                (results / "kit.json").write_text(json.dumps(json.loads(body), indent=1, ensure_ascii=False) + "\n", "utf-8")
                done.set()
            return self.reply()

    Server.web, Server.done, Server.log = results, threading.Event(), []
    server = ThreadingHTTPServer((args.address, args.port), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"open on the tablet: http://{args.address}:{args.port}{prefix}start.html", flush=True)
    finished = done.wait(args.minutes * 60)
    server.shutdown()
    print("report of the kit received" if finished else "no report: time is over", flush=True)
    return 0 if finished else 1


if __name__ == "__main__":
    sys.exit(main())
