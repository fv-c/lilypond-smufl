#!/usr/bin/env python3
"""SVG.03: one self-contained page to open on a phone, a tablet or another computer.

  kit.py OUT            after ``browsers.py build OUT``; writes OUT/svg03-kit.html

The page holds the first page of the corpus as the adapter writes it (inline and in ``<img>``), a
two-SVG stack, and a control with the glyphs as text of the font Bravura: where the font is not
installed the control shows empty boxes and the rest must still show music. A tap on a link is
not followed: the page says which place of the source it would open. A button runs the hit test
on every linked glyph and writes a short report to copy. No request leaves the page; the paths of
this computer are taken out of the links. It is not versioned: it holds outlines of a font.
"""

from __future__ import annotations

import base64
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent

PAGE = """<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>SVG.03 prova sul dispositivo</title>
<style>
 body { font: 16px/1.45 -apple-system, Roboto, "Segoe UI", sans-serif; margin: 0; padding: 0 12px 90px;
        background: #fff; color: #111; }
 svg, img { width: 100%%; height: auto; border: 1px solid #bbb; margin-bottom: 8px; background: #fff; }
 h2 { font-size: 18px; margin: 24px 0 6px; }
 #tap { position: fixed; left: 0; right: 0; bottom: 0; background: #111; color: #fff; padding: 10px 12px;
        font-size: 15px; }
 button { font: inherit; padding: 10px 16px; }
 pre { white-space: pre-wrap; background: #f2f2f2; padding: 8px; user-select: all; }
</style></head><body>
<h1>SVG.03: prova sul dispositivo</h1>
<p>Cosa guardare e riportare:</p>
<ol>
 <li><b>Sezioni A, B, C</b>: si vede la musica completa (chiavi, note, alterazioni, pause, dinamiche), senza
     riquadri vuoti? Ingrandisci con due dita: i contorni restano netti?</li>
 <li><b>Sezione A</b>: tocca cinque simboli diversi (testa di nota, alterazione, pausa, dinamica, accento).
     La barra in basso dice riga e colonna. Tocchi il simbolo giusto?</li>
 <li><b>Sezione D (controllo)</b>: al posto della musica ci sono riquadri vuoti o segni sbagliati? Se sì,
     il font Bravura davvero manca sul dispositivo. Se la musica si vede, è installato: dillo.</li>
 <li>Premi <b>Esegui il controllo</b> in fondo e copia (o fotografa) il testo che compare.</li>
</ol>
<h2>A. SVG inline</h2><div id="a">%(one)s</div>
<h2>B. Lo stesso in &lt;img&gt; (qui i link non funzionano, è la regola dei browser)</h2><img alt="" src="%(img)s">
<h2>C. Due SVG nella stessa pagina (la seconda pagina)</h2><div id="c">%(two)s</div>
<h2>D. Controllo: glifi come testo del font Bravura</h2><div id="d">%(text)s</div>
<h2>Controllo automatico</h2>
<p><button id="run">Esegui il controllo</button></p><pre id="report">(non ancora eseguito)</pre>
<div id="tap">Tocca un simbolo della sezione A o C.</div>
<script>
const XLINK = "http://www.w3.org/1999/xlink";
const target = a => a.getAttributeNS(XLINK, "href") || a.getAttribute("href") || "";
let taps = 0;
document.addEventListener("click", e => {
  const a = e.target.closest && e.target.closest("a");
  if (!a) return;
  e.preventDefault();
  taps++;
  const glyph = e.target.tagName === "path" && e.target.getAttribute("stroke-width") === "0";
  document.getElementById("tap").textContent = "Tocco " + taps + ": " + target(a).replace("textedit:///smufl/", "") +
    (glyph ? " (sul glifo)" : " (nel link, non sull'inchiostro del glifo)");
}, true);
function has(font) {
  const g = document.createElement("canvas").getContext("2d"), text = "\\ue050\\ue0a4\\ue1d5\\ue262";
  return ["monospace", "serif"].some(base => {
    g.font = "100px " + base; const w = g.measureText(text).width;
    g.font = '100px "' + font + '", ' + base; return g.measureText(text).width !== w;
  });
}
document.getElementById("run").addEventListener("click", () => {
  const at = window.scrollY, glyphs = [...document.querySelectorAll('#a path[stroke-width="0"], #c path[stroke-width="0"]')];
  const linked = glyphs.filter(p => p.closest("a"));
  let own = 0;
  for (const p of linked) {
    p.scrollIntoView({ block: "center" });
    const r = p.getBoundingClientRect();
    let hit = false;
    for (const n of [6, 24, 48]) {
      for (let i = 1; i < n && !hit; i++) for (let j = 1; j < n && !hit; j++)
        hit = document.elementFromPoint(r.left + r.width * i / n, r.top + r.height * j / n) === p;
      if (hit) break;
    }
    if (hit) own++;
  }
  window.scrollTo(0, at);
  document.getElementById("report").textContent = [
    "SVG.03", navigator.userAgent, "schermo " + screen.width + "x" + screen.height + " @" + devicePixelRatio,
    "glifi in A e C: " + glyphs.length + " (attesi %(expected)d)",
    "glifi con link raggiunti: " + own + " di " + linked.length,
    "font Bravura rilevato: " + (has("Bravura") ? "sì" : "no"),
    "risorse di rete richieste: " + performance.getEntriesByType("resource").filter(e => !e.name.startsWith("data:")).length,
    "tocchi fatti: " + taps].join("\\n");
});
</script></body></html>
"""


def clean(svg):
    """Without the XML prologue, the size in millimetres and the paths of this computer."""
    svg = re.sub(r"^<\?xml[^>]*\?>\s*", "", svg).replace(f"textedit://{ROOT}/", "textedit:///smufl/")
    return re.sub(r'(<svg [^>]*?) width="[\d.]+mm" height="[\d.]+mm"', r"\1", svg, count=1)


def main(out):
    out = Path(out).resolve()
    pages = out / "svg" / "2.26.0" / "bravura" / "notation"
    one, two = (clean((pages / "adapter" / f"notation-{i}.svg").read_text(encoding="utf-8")) for i in (1, 2))
    text = clean((pages / "text" / "notation-1.svg").read_text(encoding="utf-8"))
    img = "data:image/svg+xml;base64," + base64.b64encode(
        re.sub(r"^<\?xml[^>]*\?>\s*", "", (pages / "adapter" / "notation-1.svg").read_text("utf-8")
               .replace(f"textedit://{ROOT}/", "textedit:///smufl/")).encode()).decode()
    expected = one.count('<path stroke-width="0" ') + two.count('<path stroke-width="0" ')
    page = PAGE % {"one": one, "two": two, "text": text, "img": img, "expected": expected}
    if str(ROOT) in page or str(Path.home()) in page:
        raise SystemExit("a path of this computer is still in the page")
    (out / "svg03-kit.html").write_text(page, encoding="utf-8")
    print(f"{out / 'svg03-kit.html'}: {len(page.encode())} bytes, {expected} glyphs expected in A and C")


if __name__ == "__main__":
    main(*sys.argv[1:])
