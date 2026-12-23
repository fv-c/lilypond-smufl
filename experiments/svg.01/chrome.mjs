// SVG.01: opens the pages of browser_pages.py in headless Chrome over the DevTools protocol.
//   node chrome.mjs OUT [CHROME]      writes OUT/chrome.json and OUT/chrome/*.png
// Own profile, offline from the first request; no package needed (node >= 22 has WebSocket).
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync, existsSync } from "node:fs";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";
import { pathToFileURL } from "node:url";

const out = resolve(process.argv[2]);
const binary = process.argv[3] || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const profile = mkdtempSync(join(tmpdir(), "svg01-chrome-"));
const names = Object.keys(JSON.parse(readFileSync(join(out, "pages.json"))));
mkdirSync(join(out, "chrome"), { recursive: true });
const chrome = spawn(binary, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`,
  "--no-first-run", "--disable-background-networking", "--disable-component-update", "--disable-sync",
  "--force-device-scale-factor=1", "--allow-file-access-from-files", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const portFile = join(profile, "DevToolsActivePort");
for (let i = 0; i < 100 && !existsSync(portFile); i++) await sleep(100);
await sleep(200);
const [port] = readFileSync(portFile, "utf8").split("\n");
const base = `http://127.0.0.1:${port}`;

async function open() {
  const target = await (await fetch(`${base}/json/new?about:blank`, { method: "PUT" })).json();
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise(r => (ws.onopen = r));
  let id = 0; const waiting = new Map(), events = [];
  ws.onmessage = m => {
    const d = JSON.parse(m.data);
    if (d.id) { waiting.get(d.id)(d); waiting.delete(d.id); } else events.push(d);
  };
  const send = (method, params = {}) => new Promise(r => {
    waiting.set(++id, d => r(d.result ?? { error: d.error })); ws.send(JSON.stringify({ id, method, params }));
  });
  for (const domain of ["Page", "Network", "Runtime", "Log", "Performance"]) await send(`${domain}.enable`);
  await send("Network.emulateNetworkConditions", { offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
  await send("Emulation.setDeviceMetricsOverride", { width: 820, height: 1140, deviceScaleFactor: 1, mobile: false });
  return { send, events };
}

async function visit(tab, file, standalone) {
  tab.events.length = 0;
  await tab.send("Page.navigate", { url: pathToFileURL(join(out, file)).href });
  const value = async e => (await tab.send("Runtime.evaluate", { expression: e, returnByValue: true, awaitPromise: true })).result?.value;
  const ready = standalone ? "document.readyState === 'complete'" : "window.svgAudit != null";
  for (let i = 0; i < 300 && !(await value(ready)); i++) await sleep(30);
  const result = standalone ? { fonts: await value("document.fonts.ready.then(() => [...document.fonts].map(f => f.status))"),
    root: await value("document.documentElement.tagName"),
    links: await value("document.querySelectorAll('a').length") } : await value("window.svgAudit");
  // one real mouse click on the first music glyph that is a link
  if (standalone || file.endsWith("-inline.html")) {
    await value(`window.clicked = null; document.addEventListener("click", e => { const a = e.target.closest && e.target.closest("a");
      window.clicked = a && (a.getAttributeNS("http://www.w3.org/1999/xlink", "href")); e.preventDefault(); }, true); 1`);
    const at = await value(`(() => { for (const a of document.querySelectorAll("a")) { if (!a.querySelector("use, path, text")) continue;
      const r = a.getBoundingClientRect(); for (let i = 1; i < 12; i++) for (let j = 1; j < 12; j++) {
      const x = r.left + r.width * i / 12, y = r.top + r.height * j / 12, e = document.elementFromPoint(x, y);
      if (e && e.closest("a") === a) return { x, y, want: a.getAttributeNS("http://www.w3.org/1999/xlink", "href") }; } } return null; })()`);
    if (at) {
      for (const type of ["mousePressed", "mouseReleased"])
        await tab.send("Input.dispatchMouseEvent", { type, x: at.x, y: at.y, button: "left", clickCount: 1 });
      result.real_click = (await value("window.clicked")) === at.want;
    } else result.real_click = null;
  }
  const shot = await tab.send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(out, "chrome", file.replace(/\.\w+$/, "") + ".png"), Buffer.from(shot.data, "base64"));
  const requests = tab.events.filter(e => e.method === "Network.requestWillBeSent").map(e => e.params.request.url)
    .filter(u => !u.startsWith("file:") && !u.startsWith("data:"));
  result.requests = requests.length;
  result.blocked = tab.events.filter(e => e.method === "Log.entryAdded" && /Content Security Policy/.test(e.params.entry.text)).length;
  return result;
}

const queue = [...names.map(n => [n + ".html", false]),
  ...[...new Set(names.map(n => n.replace(/-(inline|img|second|pair|hidden|csp-\w+)$/, "")))].map(v => [`${v}-standalone.svg`, true])];
const results = {};
await Promise.all(Array.from({ length: 4 }, async () => {
  const tab = await open();
  for (let job; (job = queue.shift());) results[job[0].replace(/\.\w+$/, "")] = await visit(tab, ...job);
}));
const version = (await (await fetch(`${base}/json/version`)).json()).Browser;
writeFileSync(join(out, "chrome.json"), JSON.stringify({ engine: version, pages: results }, null, 1));
console.log(version, Object.keys(results).length, "pages");
chrome.kill();
