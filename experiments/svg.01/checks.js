// SVG.01: point-and-click and selection, in the page itself. Real engine, hit-testing API.
window.svgAudit = null;
window.addEventListener("load", () => document.fonts.ready.then(() => {
  const HREF = "http://www.w3.org/1999/xlink";
  const target = e => e.getAttributeNS(HREF, "href") || e.getAttribute("href") || "";
  const shown = [...document.querySelectorAll("svg")].pop();
  const out = { fonts: [...document.fonts].map(f => f.status), svgs: document.querySelectorAll("svg").length };
  if (shown) {
    const links = [...shown.querySelectorAll("a")].filter(a => target(a).startsWith("textedit:"));
    // a painted point of the glyph, searched on a grid over its box
    let hit = 0, wrong = 0, none = 0, box = 0;
    const music = links.filter(a => a.querySelector("use, path[transform], path[stroke-width='0'], text"));
    for (const a of music) {
      a.scrollIntoView({ block: "center" });
      const r = a.getBoundingClientRect();
      if (r.width * r.height === 0) { none++; continue; }
      box++;
      let found = null;
      for (let i = 1; i < 12 && found !== a; i++)
        for (let j = 1; j < 12 && found !== a; j++) {
          const e = document.elementFromPoint(r.left + r.width * i / 12, r.top + r.height * j / 12);
          const at = e && e.closest && e.closest("a");
          if (at) found = at;
        }
      if (found === a) hit++; else if (found) wrong++; else none++;
    }
    out.links = links.length; out.music = music.length; out.hit = hit; out.wrong = wrong; out.none = none;
    const chosen = shown.querySelector("g.chosen");
    out.chosen = chosen ? shown.querySelectorAll("g.chosen").length : 0;
    // highlighting one instance through `color`, the others must not change
    const drawn = "use, text, path:not(defs path)";
    const a = music.find(m => m.querySelector(drawn));
    if (a) {
      const e = a.querySelector(drawn), other = music[music.length - 1].querySelector(drawn);
      const before = getComputedStyle(other).fill;
      a.style.color = "rgb(0, 0, 255)";
      out.highlight = getComputedStyle(e).fill;
      out.highlight_other_changed = getComputedStyle(other).fill !== before;
      a.style.color = "";
    }
    window.scrollTo(0, 0);
  }
  window.svgAudit = out;
}));
