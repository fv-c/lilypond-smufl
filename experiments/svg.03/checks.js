// SVG.03: what a browser does with the SVG of the adapter, asked to the page itself.
// The page gives META = {name, expected, next, port}. The result is left in window.svgAudit; in a
// chain (a browser that nothing drives: Safari) it is also carried to the next page in the fragment
// and, after the last one, posted to the collector on the loopback interface.
window.svgAudit = null;
window.clicked = null;
document.addEventListener("click", e => {
  const a = e.target.closest && e.target.closest("a");
  window.clicked = a ? (a.getAttributeNS("http://www.w3.org/1999/xlink", "href") || a.getAttribute("href")) : "";
  e.preventDefault();
}, true);

(() => {
  const XLINK = "http://www.w3.org/1999/xlink";
  const target = a => a.getAttributeNS(XLINK, "href") || a.getAttribute("href") || "";
  const visible = e => !e.closest("[data-hidden]");
  // glyphs of the outlines: the paths the adapter writes, without a transform of their own
  const glyphs = () => [...document.querySelectorAll('path[stroke-width="0"]:not([transform])')].filter(visible);
  const GRID = 24;

  // a point of the viewport where the engine says the glyph itself is, after scrolling to it
  function point(p) {
    p.scrollIntoView({ block: "center", inline: "center" });
    const r = p.getBoundingClientRect();
    for (const n of [6, GRID, 2 * GRID])
      for (let i = 1; i < n; i++)
        for (let j = 1; j < n; j++) {
          const x = r.left + r.width * i / n, y = r.top + r.height * j / n;
          if (document.elementFromPoint(x, y) === p) return { x, y };
        }
    return null;
  }
  const linked = () => glyphs().filter(p => p.closest("a") && target(p.closest("a")).startsWith("textedit:"));
  window.glyphCount = () => linked().length;
  // the same at whole pixels: Firefox rounds the position of a pointer of the protocol
  function pixel(p) {
    p.scrollIntoView({ block: "center", inline: "center" });
    const r = p.getBoundingClientRect();
    for (let x = Math.ceil(r.left); x <= r.right; x++)
      for (let y = Math.ceil(r.top); y <= r.bottom; y++)
        if (document.elementFromPoint(x, y) === p) return { x, y };
    return null;
  }
  window.glyphTarget = (i, whole) => {
    const p = linked()[i], at = whole ? pixel(p) : point(p);
    window.clicked = null;
    return at && { x: at.x, y: at.y, want: target(p.closest("a")) };
  };

  function audit() {
    const all = glyphs(), links = linked();
    let own = 0, sameGrob = 0, other = 0, miss = 0, empty = 0;
    const lost = [];
    for (const p of links) {
      const r = p.getBoundingClientRect();
      if (!(r.width && r.height)) { empty++; continue; }
      if (point(p)) { own++; continue; }
      // never the glyph itself: what is in the middle of its box?
      const q = p.getBoundingClientRect();
      const e = document.elementFromPoint(q.left + q.width / 2, q.top + q.height / 2);
      const a = e && e.closest && e.closest("a");
      if (a && target(a) === target(p.closest("a"))) sameGrob++; else if (a) other++; else miss++;
      if (lost.length < 5) lost.push(target(p.closest("a")).split("/").pop());
    }
    window.scrollTo(0, 0);
    const resources = performance.getEntriesByType("resource").map(e => e.name)
      .filter(u => !u.startsWith("data:"));
    return {
      agent: navigator.userAgent, svgs: document.querySelectorAll("svg").length, glyphs: all.length,
      colors: [...new Set(all.map(p => getComputedStyle(p).fill))],
      linked: links.length, own, sameGrob, other, miss, empty, lost,
      links: document.querySelectorAll("a").length, chosen: document.querySelectorAll("g.chosen").length,
      fontFaces: [...document.fonts].length, resources,
      privateText: [...document.querySelectorAll("text")].filter(t => /[\ue000-\uf8ff]/.test(t.textContent)).length,
      img: [...document.images].map(i => [i.complete, i.naturalWidth, i.naturalHeight]),
    };
  }

  window.addEventListener("load", () => setTimeout(async () => {
    await document.fonts.ready;
    const result = audit();
    // the picture of an <img>, drawn by this engine: a proof for a browser that cannot be screenshot
    if (META.canvas && document.images.length) {
      const i = document.images[0], c = document.createElement("canvas");
      c.width = i.naturalWidth; c.height = i.naturalHeight;
      try {
        const g = c.getContext("2d");
        g.fillStyle = "white"; g.fillRect(0, 0, c.width, c.height); g.drawImage(i, 0, 0);
        const d = g.getImageData(0, 0, c.width, c.height).data;
        let ink = 0;
        for (let k = 0; k < d.length; k += 4) if (d[k] < 128) ink++;
        result.canvasInk = ink;
        if (location.hash.startsWith("#run="))
          await fetch(`http://127.0.0.1:${META.port}/png?name=${META.name}`,
            { method: "POST", mode: "no-cors", body: c.toDataURL() });
      } catch (e) { result.canvasInk = String(e); }
    }
    window.svgAudit = result;
    const run = location.hash.match(/^#run=(.*)$/);
    if (!run) return;
    const done = JSON.parse(decodeURIComponent(run[1]));
    const { agent, ...short } = result;
    done[META.name] = short;
    if (META.next) { location.href = META.next + "#run=" + encodeURIComponent(JSON.stringify(done)); return; }
    const form = document.createElement("form"), field = document.createElement("input");
    form.method = "POST"; form.action = `http://127.0.0.1:${META.port}/results`;
    field.type = "hidden"; field.name = "d"; field.value = JSON.stringify({ agent, pages: done });
    form.append(field); document.body.append(form); form.submit();
  }, 50));
})();
