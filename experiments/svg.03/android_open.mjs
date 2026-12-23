// SVG.03: the measure of ../svg.01/browser_cost.mjs, in the Chrome of an Android device over USB.
//   node android_open.mjs OUT.json ADB SERIAL REPEAT NAME=DIR ...
// Every DIR holds the SVG pages of one strategy, put inline in one HTML document, served on
// 127.0.0.1 through `adb reverse`. Reported: median milliseconds to the second frame after load,
// from the navigation (the transfer over the cable included) and from the end of the response.
// The first round is dropped; the cache is off.
import { createServer } from "node:http";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync, readdirSync } from "node:fs";
import { join } from "node:path";

const [output, adb, serial, repeat, ...cases] = process.argv.slice(2);
const PORT = 8765, DEBUG = 9333, ORIGIN = `http://localhost:${PORT}/`;
const sleep = ms => new Promise(r => setTimeout(r, ms));
const device = (...args) => execFileSync(adb, ["-s", serial, ...args]).toString().trim();

const documents = cases.map(c => c.split("=")).map(([name, dir]) => {
  const pages = readdirSync(dir).filter(f => f.endsWith(".svg")).sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
  const body = pages.map(f => readFileSync(join(dir, f), "utf8").replace(/^<\?xml[^>]*\?>\s*/, "")).join("\n");
  const html = `<!DOCTYPE html><meta charset="utf-8"><body>${body}<script>addEventListener("load", () =>
    requestAnimationFrame(() => requestAnimationFrame(() => { window.shown = performance.now(); })));</script></body>`;
  return { name, pages: pages.length, html };
});
const server = createServer((request, response) => {
  const found = documents.find(d => request.url === `/${d.name}.html`);
  if (!found && request.url !== "/blank.html") { response.writeHead(404).end(); return; }
  response.writeHead(200, { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" })
    .end(found ? found.html : "<!DOCTYPE html><title>SVG.03</title>");
});
await new Promise(r => server.listen(PORT, "127.0.0.1", r));
device("reverse", `tcp:${PORT}`, `tcp:${PORT}`);
device("forward", `tcp:${DEBUG}`, "localabstract:chrome_devtools_remote");
device("shell", "input keyevent 224");
device("shell", `am start -a android.intent.action.VIEW -d ${ORIGIN}blank.html --es com.android.browser.application_id svg03 com.android.chrome`);
let tab;
for (let i = 0; i < 40 && !tab; i++) {
  await sleep(500);
  tab = await fetch(`http://127.0.0.1:${DEBUG}/json/new?${ORIGIN}blank.html`, { method: "PUT" })
    .then(r => r.json()).catch(() => undefined);
}
const version = await (await fetch(`http://127.0.0.1:${DEBUG}/json/version`)).json();
const ws = new WebSocket(tab.webSocketDebuggerUrl);
let id = 0; const waiting = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); waiting.get(d.id)?.(d); waiting.delete(d.id); };
await new Promise(r => (ws.onopen = r));
const send = (method, params = {}) => new Promise((ok, no) => {
  const timer = setTimeout(() => no(new Error(`${method}: no answer`)), 120000);
  waiting.set(++id, d => { clearTimeout(timer); d.error ? no(new Error(d.error.message)) : ok(d.result); });
  ws.send(JSON.stringify({ id, method, params }));
});
await send("Network.enable"); await send("Network.setCacheDisabled", { cacheDisabled: true });
await send("Page.enable"); await send("Page.bringToFront");
const value = async e => (await send("Runtime.evaluate", { expression: e, returnByValue: true })).result?.value;
const times = Object.fromEntries(documents.map(d => [d.name, []]));
for (let i = 0; i <= +repeat; i++)
  for (const d of documents) {
    device("shell", "input keyevent 224");
    await send("Page.navigate", { url: `${ORIGIN}${d.name}.html` });
    let found;
    for (let k = 0; k < 1200 && !found; k++) {
      await sleep(100);
      found = await value(`location.pathname === "/${d.name}.html" && window.shown ?
        JSON.stringify([window.shown, window.shown - performance.getEntriesByType("navigation")[0].responseEnd]) : ""`)
        .catch(() => "");
    }
    if (!found) throw new Error(`${d.name}: not shown`);
    if (i) times[d.name].push(JSON.parse(found));
    await send("Page.navigate", { url: `${ORIGIN}blank.html` });
    await sleep(500);
  }
const median = a => Math.round([...a].sort((x, y) => x - y)[a.length >> 1]);
const table = { engine: version.Browser, repeat: +repeat, ...Object.fromEntries(documents.map(d => [d.name, {
  pages: d.pages, bytes: Buffer.byteLength(d.html),
  ms: median(times[d.name].map(t => t[0])), min: Math.round(Math.min(...times[d.name].map(t => t[0]))),
  max: Math.round(Math.max(...times[d.name].map(t => t[0]))), msAfterResponse: median(times[d.name].map(t => t[1])) }])) };
writeFileSync(output, JSON.stringify(table, null, 1) + "\n");
console.log(JSON.stringify(table));
ws.close();
for (const t of await (await fetch(`http://127.0.0.1:${DEBUG}/json/list`)).json())
  if (t.url.startsWith(ORIGIN)) await fetch(`http://127.0.0.1:${DEBUG}/json/close/${t.id}`).catch(() => {});
device("reverse", "--remove", `tcp:${PORT}`);
device("forward", "--remove", `tcp:${DEBUG}`);
server.close();
process.exit(0);
