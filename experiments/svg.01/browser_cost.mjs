// SVG.01: what a browser spends to open the pages of a score, headless Chrome, offline.
//   node browser_cost.mjs OUT.json REPEAT NAME=DIR ...
// Every DIR holds the SVG pages of one strategy; they are put inline in one HTML document.
// Reported: median milliseconds from navigation to the second frame after load, DOM nodes.
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync, readdirSync, existsSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { pathToFileURL } from "node:url";

const [output, repeat, ...cases] = process.argv.slice(2);
const work = mkdtempSync(join(tmpdir(), "svg01-cost-"));
const files = cases.map(c => c.split("=")).map(([name, dir]) => {
  const pages = readdirSync(dir).filter(f => f.endsWith(".svg")).sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
  const body = pages.map(f => readFileSync(join(dir, f), "utf8").replace(/^<\?xml[^>]*\?>\s*/, "")).join("\n");
  const file = join(work, `${name}.html`);
  writeFileSync(file, `<!DOCTYPE html><meta charset="utf-8"><body>${body}</body>`);
  return { name, file, pages: pages.length };
});
const chrome = spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", ["--headless=new",
  "--remote-debugging-port=0", `--user-data-dir=${join(work, "profile")}`, "--no-first-run",
  "--disable-background-networking", "--disable-component-update", "--disable-sync", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const portFile = join(work, "profile", "DevToolsActivePort");
for (let i = 0; i < 100 && !existsSync(portFile); i++) await sleep(100);
await sleep(300);
const port = readFileSync(portFile, "utf8").split("\n")[0];
const target = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => (ws.onopen = r));
let id = 0; const waiting = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id) { waiting.get(d.id)(d.result); waiting.delete(d.id); } };
const send = (method, params = {}) => new Promise(r => { waiting.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
await send("Page.enable"); await send("Performance.enable");
await send("Page.addScriptToEvaluateOnNewDocument", { source: `addEventListener("load", () =>
  requestAnimationFrame(() => requestAnimationFrame(() => { window.shown = performance.now(); })));` });
const times = Object.fromEntries(files.map(f => [f.name, []])), nodes = {};
for (let i = 0; i <= +repeat; i++)            // the first round warms up and is dropped
  for (const f of files) {
    await send("Page.navigate", { url: pathToFileURL(f.file).href });
    let v;
    for (let k = 0; k < 600 && !v; k++) {
      await sleep(10);
      v = (await send("Runtime.evaluate", { expression: "document.readyState === 'complete' && location.protocol === 'file:' && window.shown", returnByValue: true }))?.result?.value;
    }
    if (i) times[f.name].push(v);
    nodes[f.name] = (await send("Runtime.evaluate", { expression: "document.querySelectorAll('*').length", returnByValue: true })).result.value;
    await send("Page.navigate", { url: "about:blank" });
    await sleep(50);
  }
const median = a => [...a].sort((x, y) => x - y)[a.length >> 1];
const table = Object.fromEntries(files.map(f => [f.name, { pages: f.pages, elements: nodes[f.name],
  ms: Math.round(median(times[f.name])), min: Math.round(Math.min(...times[f.name])), max: Math.round(Math.max(...times[f.name])) }]));
writeFileSync(output, JSON.stringify(table, null, 1) + "\n");
console.log(JSON.stringify(table, null, 1));
chrome.kill();
