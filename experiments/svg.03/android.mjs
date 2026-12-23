// SVG.03: the pages of browsers.py on a real Android device, in its Chrome, over USB.
//   node android.mjs WEBDIR ADB SERIAL [--only REGEX] [--limit N] [--os-taps N]
// The pages are served on 127.0.0.1 of this computer and reach the device through `adb reverse`:
// nothing is exposed to the network. Chrome is driven through its DevTools socket (`adb forward`),
// in tabs of its own, closed at the end; of the list of tabs only the address of each is
// compared with the origin of the test, and nothing else of the others is read or kept. On every
// inline page each linked glyph is tapped with a touch event inside Chrome; a sample (--os-taps per
// page, on the first inline page of each font) is also tapped by Android itself (`adb input tap`).
// Chrome gives the click of a tap at whole CSS pixels, so the taps aim at whole pixels of the ink
// (as with Firefox in drive.mjs), a quarter of a pixel inside them. Writes WEBDIR/android.json and WEBDIR/android/*.png.
import { createServer } from "node:http";
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve, basename } from "node:path";

const [dirArg, adb, serial, ...rest] = process.argv.slice(2);
const option = (name, value) => (rest.includes(name) ? +rest[rest.indexOf(name) + 1] : value);
const dir = resolve(dirArg), limit = option("--limit", Infinity), osTaps = option("--os-taps", 25);
const only = new RegExp(rest.includes("--only") ? rest[rest.indexOf("--only") + 1] : "");
const PORT = 8765, DEBUG = 9333, ORIGIN = `http://localhost:${PORT}/`;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const device = (...args) => execFileSync(adb, ["-s", serial, ...args], { maxBuffer: 64 << 20 });
const shell = command => device("shell", command).toString().trim();
const wake = () => shell("input keyevent 224");

const manifest = JSON.parse(readFileSync(join(dir, "manifest.json")));
mkdirSync(join(dir, "android"), { recursive: true });

const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg==", "base64");
const served = [];
const server = createServer((request, response) => {
  const name = basename(decodeURIComponent(request.url.split("?")[0]));
  served.push(`${request.method} /${name}`);
  let body, type = name.endsWith(".svg") ? "image/svg+xml" : "text/html; charset=utf-8";
  if (name === "probe.png") [body, type] = [PNG, "image/png"];
  else if (name === "blank.html") body = "<!DOCTYPE html><title>SVG.03</title>";
  else if (manifest.pages.some(p => p.file === name) || name === "kit.html")
    body = readFileSync(join(dir, name === "kit.html" ? "../svg03-kit.html" : name));
  if (!body) { response.writeHead(404).end(); return; }
  response.writeHead(200, { "Content-Type": type, "Cache-Control": "no-store" }).end(body);
});
await new Promise(r => server.listen(PORT, "127.0.0.1", r));

device("reverse", `tcp:${PORT}`, `tcp:${PORT}`);
device("forward", `tcp:${DEBUG}`, "localabstract:chrome_devtools_remote");
wake();
shell(`am start -a android.intent.action.VIEW -d ${ORIGIN}blank.html --es com.android.browser.application_id svg03 com.android.chrome`);
let tab;
for (let i = 0; i < 40 && !tab; i++) {
  await sleep(500);
  tab = await fetch(`http://127.0.0.1:${DEBUG}/json/new?${ORIGIN}blank.html`, { method: "PUT" })
    .then(r => r.json()).catch(() => undefined);
}
if (!tab) throw new Error("Chrome did not answer on its DevTools socket (first-run screen? locked?)");
const version = await (await fetch(`http://127.0.0.1:${DEBUG}/json/version`)).json();

const ws = new WebSocket(tab.webSocketDebuggerUrl);
let id = 0; const waiting = new Map(); const requests = [];
ws.onmessage = m => {
  const d = JSON.parse(m.data);
  if (d.id) { waiting.get(d.id)?.(d); waiting.delete(d.id); }
  else if (d.method === "Network.requestWillBeSent") requests.push(d.params.request.url);
};
await new Promise(r => (ws.onopen = r));
const send = (method, params = {}) => new Promise((ok, no) => {
  const timer = setTimeout(() => no(new Error(`${method}: no answer`)), 60000);
  waiting.set(++id, d => { clearTimeout(timer); d.error ? no(new Error(`${method}: ${d.error.message}`)) : ok(d.result); });
  ws.send(JSON.stringify({ id, method, params }));
});
await send("Page.enable"); await send("Network.enable"); await send("Runtime.enable");
await send("Network.setCacheDisabled", { cacheDisabled: true });
await send("Page.bringToFront");
const value = async e => JSON.parse((await send("Runtime.evaluate",
  { expression: `Promise.resolve(${e}).then(v => JSON.stringify(v ?? null))`, returnByValue: true, awaitPromise: true }))
  .result?.value ?? "null");
const go = async (name, ready) => {
  requests.length = 0;
  await send("Page.navigate", { url: ORIGIN + name });
  for (let i = 0; i < 600; i++) {
    if (await value(`location.href === ${JSON.stringify(ORIGIN + name)} && (${ready})`).catch(() => false)) return true;
    await sleep(100);
  }
  return false;
};
const shot = async file => writeFileSync(join(dir, "android", file),
  Buffer.from((await send("Page.captureScreenshot", { format: "png" })).data, "base64"));
const clicked = async () => {
  for (let i = 0; i < 60; i++) {
    const got = await value("window.clicked");
    if (got !== null) return got;
    await sleep(30);
  }
  return null;
};
const touch = async (x, y) => {
  await send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] });
  await send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
};
const osTap = (x, y) => shell(`input tap ${Math.round(x)} ${Math.round(y)}`);
const place = url => url && url.split("/").pop();
const count = (tally, got, want) => { if (got === want) tally.right++; else if (got) tally.wrong++; else tally.nothing++; };

// screen pixel -> CSS pixel of the page, from two taps that the page records
async function calibrate(tap, a, b) {
  await value(`(window.svg03Seen = [], window.svg03Listening ||
    (window.svg03Listening = addEventListener("touchstart", e => svg03Seen.push(
      [e.touches[0].clientX, e.touches[0].clientY]), true) || true), true)`);
  await value(`(window.svg03Click || addEventListener("click", e => (window.svg03Click =
    [+e.clientX.toFixed(1), +e.clientY.toFixed(1), e.target.tagName, e.target.getAttribute("fill") ?? e.target.getAttribute("class") ?? ""]), true), true)`);
  for (const p of [a, b]) {
    await value("window.clicked = null");
    await tap(...p);
    await sleep(700);
  }
  const seen = await value("window.svg03Seen");
  if (seen.length !== 2) throw new Error(`calibration: ${seen.length} touches seen`);
  return [0, 1].map(k => {
    const scale = (seen[1][k] - seen[0][k]) / (b[k] - a[k]);
    return { scale, offset: seen[0][k] - scale * a[k] };
  });
}

const results = {}, environment = {
  model: shell("getprop ro.product.model"), android: shell("getprop ro.build.version.release"),
  screen: shell("wm size").split(": ").pop(), density: shell("wm density").split(": ").pop(),
};
let done = 0, woke = Date.now();
const osDone = new Set();
for (const page of manifest.pages.filter(p => only.test(p.name)).slice(0, limit)) {
  if (Date.now() - woke > 60000) { wake(); woke = Date.now(); }
  const html = page.file.endsWith(".html");
  if (!await go(page.file, html ? "window.svgAudit != null" : "document.readyState === 'complete'")) {
    results[page.name] = { error: "timeout" };
    continue;
  }
  const result = html ? await value("window.svgAudit") : {
    root: await value("document.documentElement.tagName"), links: await value("document.querySelectorAll('a').length") };
  result.viewport = await value("[innerWidth, innerHeight, devicePixelRatio, visualViewport.scale]");
  await sleep(150);
  await shot(page.name + ".png");
  result.requests = requests.filter(u => u !== ORIGIN + page.file && !u.startsWith("data:") && !u.endsWith("/favicon.ico"));
  // the control: the same taps on LilyPond without the adapter, whose glyphs are paths with a transform
  const plain = page.name === "control-plain-inline";
  if (plain) await value(`(window.glyphCount = () => document.querySelectorAll("a path[transform]").length,
    window.glyphTarget = i => {
      const p = document.querySelectorAll("a path[transform]")[i];
      p.scrollIntoView({ block: "center", inline: "center" });
      const r = p.getBoundingClientRect(); window.clicked = null;
      for (let x = Math.ceil(r.left); x <= r.right; x++) for (let y = Math.ceil(r.top); y <= r.bottom; y++)
        if (document.elementFromPoint(x, y) === p) return { x, y, want: p.closest("a").getAttribute("xlink:href") };
      return null;
    }, true)`);
  if (page.click || plain) {
    const n = await value("window.glyphCount()");
    // where CDP puts a touch: the page says
    const inChrome = await calibrate(touch, [20, 20], [220, 320]);
    // the click is the touched point cut to whole CSS pixels: a quarter inside the pixel keeps it there
    const onPixel = v => v + 0.25;
    const map = (m, x, y) => [(x - m[0].offset) / m[0].scale, (y - m[1].offset) / m[1].scale];
    const clicks = { tried: 0, right: 0, wrong: 0, nothing: 0, noPixel: 0 }, missed = [];
    for (let i = 0; i < n; i++) {
      if (Date.now() - woke > 60000) { wake(); woke = Date.now(); }
      const at = await value(`window.glyphTarget(${i}, true)`);
      if (!at) { clicks.noPixel++; continue; }
      clicks.tried++;
      await touch(...map(inChrome, onPixel(at.x), onPixel(at.y)));
      const got = await clicked();
      count(clicks, got, at.want);
      if (got !== at.want && got) missed.push({ kind: "other link", glyph: i, want: place(at.want), got: place(got) });
      else if (got !== at.want && missed.length < 10) {
        await sleep(600); await value("window.clicked = null"); await touch(...map(inChrome, onPixel(at.x), onPixel(at.y)));
        const again = await clicked();
        missed.push({ kind: got === null ? "no click event" : "click outside links",
                      secondTry: again === at.want, ...await value(`(() => {
        const [x, y] = window.svg03Seen.at(-1) ?? [], e = document.elementFromPoint(x, y);
        const p = [...document.querySelectorAll(${JSON.stringify(plain ? "a path[transform]" : 'path[stroke-width="0"]:not([transform])')})]
          .filter(p => p.closest("a"))[${i}], r = p.getBoundingClientRect();
        return { glyph: ${i}, box: [r.width, r.height].map(v => +v.toFixed(1)), aimed: [${at.x}, ${at.y}].map(v => +v.toFixed(1)),
                 touched: [x, y].map(v => +(v ?? -1).toFixed(1)), there: e && e.tagName, onGlyph: e === p,
                 click: window.svg03Click,
                 glyphAtClick: document.elementFromPoint(window.svg03Click[0], window.svg03Click[1]) === p };
      })()`) });
      }
    }
    result.clicks = clicks;
    result.missed = missed;
    const font = page.name.replace(/-notation-inline-1$/, "");
    if (osTaps && font !== page.name && !osDone.has(font.split("-").pop())) {
      osDone.add(font.split("-").pop());
      await value("window.scrollTo(0, 0)");
      const onScreen = await calibrate(osTap, [300, 320], [900, 620]);   // inside the page, landscape
      const os = { tried: 0, right: 0, wrong: 0, nothing: 0, noPixel: 0 }, osMissed = [];
      for (let i = 0; i < n; i += Math.max(1, Math.floor(n / osTaps))) {
        // a screen pixel whose place on the page is on the ink of the glyph
        const at = await value(`(() => {
          const at = window.glyphTarget(${i}, false); if (!at) return null;
          const [mx, my] = ${JSON.stringify(onScreen)}, p = document.elementFromPoint(at.x, at.y);
          const px = Math.round((at.x - mx.offset) / mx.scale), py = Math.round((at.y - my.offset) / my.scale);
          for (let r = 0; r <= 6; r++) for (let dx = -r; dx <= r; dx++) for (let dy = -r; dy <= r; dy++)
            if (document.elementFromPoint(Math.floor(mx.offset + mx.scale * (px + dx)), Math.floor(my.offset + my.scale * (py + dy))) === p)
              return { x: px + dx, y: py + dy, want: at.want };
          return null; })()`);
        if (!at) { os.noPixel++; continue; }
        os.tried++;
        await value("window.clicked = null");
        osTap(at.x, at.y);
        const got = await clicked();
        count(os, got, at.want);
        if (got !== at.want) osMissed.push({ glyph: i, want: place(at.want), got: place(got) });
      }
      result.osClicks = os;
      result.osMissed = osMissed;
    }
  }
  results[page.name] = result;
  if (++done % 10 === 0) console.log(`${done} pages`);
}
let kit;
if (existsSync(join(dir, "..", "svg03-kit.html"))) {
  wake();
  await go("kit.html", "document.readyState === 'complete' && window.has != null");
  await value("(document.getElementById('run').click(), true)");
  await sleep(1500);
  kit = {
    report: (await value("document.getElementById('report').textContent")).split("\n"),
    fonts: Object.fromEntries(await value(`["Bravura", "Leland", "Petaluma", "No Such Font"].map(f => [f, has(f)])`)),
    fontFiles: { listed: shell("ls /system/fonts").split(/\s+/).length,
      matching: shell("ls /system/fonts").split(/\s+/).filter(f => /bravura|leland|petaluma|emmentaler|smufl/i.test(f)) },
  };
  for (const [name, at] of [["kit-a", "a"], ["kit-d", "d"]]) {
    await value(`(document.getElementById("${at}").previousElementSibling.scrollIntoView(), true)`);
    await sleep(800);
    await shot(name + ".png");
    writeFileSync(join(dir, "android", name + "-screen.png"), device("exec-out", "screencap", "-p"));
  }
}
writeFileSync(join(dir, "android.json"), JSON.stringify(
  { engine: `${version.Browser} on ${environment.model}, Android ${environment.android}`, headless: false, environment, kit, pages: results }, null, 1));
console.log(version.Browser, Object.keys(results).length, "pages;", served.filter(s => s === "GET /probe.png").length, "requests of the control");
ws.close();
for (const t of await (await fetch(`http://127.0.0.1:${DEBUG}/json/list`)).json())
  if (t.url.startsWith(ORIGIN)) await fetch(`http://127.0.0.1:${DEBUG}/json/close/${t.id}`).catch(() => {});
await sleep(1000);
const left = (await (await fetch(`http://127.0.0.1:${DEBUG}/json/list`)).json()).filter(t => t.url.startsWith(ORIGIN)).length;
console.log("test tabs left open:", left);
device("reverse", "--remove", `tcp:${PORT}`);
device("forward", "--remove", `tcp:${DEBUG}`);
server.close();
process.exit(0);
