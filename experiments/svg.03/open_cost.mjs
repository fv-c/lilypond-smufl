// SVG.03: the measure of ../svg.01/browser_cost.mjs, in headless Firefox (WebDriver BiDi).
//   node open_cost.mjs OUT.json REPEAT FIREFOX NAME=DIR ...
// Every DIR holds the SVG pages of one strategy, put inline in one HTML document. Reported: median
// milliseconds from navigation to the second frame after load (the first round is dropped).
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync, readdirSync, rmSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { pathToFileURL } from "node:url";

const [output, repeat, binary, ...cases] = process.argv.slice(2);
const work = mkdtempSync(join(tmpdir(), "svg03-open-"));
const files = cases.map(c => c.split("=")).map(([name, dir]) => {
  const pages = readdirSync(dir).filter(f => f.endsWith(".svg")).sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
  const body = pages.map(f => readFileSync(join(dir, f), "utf8").replace(/^<\?xml[^>]*\?>\s*/, "")).join("\n");
  const file = join(work, `${name}.html`);
  writeFileSync(file, `<!DOCTYPE html><meta charset="utf-8"><body>${body}<script>addEventListener("load", () =>
    requestAnimationFrame(() => requestAnimationFrame(() => { window.shown = performance.now(); })));</script></body>`);
  return { name, file, pages: pages.length };
});
const sleep = ms => new Promise(r => setTimeout(r, ms));
const child = spawn(binary, ["--headless", "--no-remote", "--profile", work, "--remote-debugging-port=0", "about:blank"],
  { stdio: ["ignore", "pipe", "pipe"] });
let url, log = "";
for (const stream of [child.stdout, child.stderr]) stream.on("data", d => {
  log += d; url ??= log.match(/WebDriver BiDi listening on (ws:\/\/\S+)/)?.[1];
});
for (let i = 0; i < 300 && !url; i++) await sleep(100);
if (!url) throw new Error("Firefox did not start BiDi: " + log.slice(-500));
const ws = new WebSocket(url + "/session");
await new Promise(r => (ws.onopen = r));
let id = 0; const waiting = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id) { waiting.get(d.id)(d); waiting.delete(d.id); } };
const send = (method, params = {}) => new Promise((ok, no) => {
  waiting.set(++id, d => d.error ? no(new Error(`${method}: ${d.error} ${d.message}`)) : ok(d.result));
  ws.send(JSON.stringify({ id, method, params }));
});
const session = await send("session.new", { capabilities: {} });
const { context } = await send("browsingContext.create", { type: "tab" });
const value = async e => (await send("script.evaluate",
  { expression: e, target: { context }, awaitPromise: true })).result?.value;
const times = Object.fromEntries(files.map(f => [f.name, []]));
for (let i = 0; i <= +repeat; i++)
  for (const f of files) {
    await send("browsingContext.navigate", { context, url: pathToFileURL(f.file).href, wait: "complete" });
    let v;
    for (let k = 0; k < 600 && !v; k++) { v = await value("window.shown"); if (!v) await sleep(10); }
    if (i) times[f.name].push(v);
    await send("browsingContext.navigate", { context, url: "about:blank", wait: "complete" });
  }
const median = a => [...a].sort((x, y) => x - y)[a.length >> 1];
const table = { engine: `Firefox ${session.capabilities.browserVersion}`, ...Object.fromEntries(files.map(f =>
  [f.name, { pages: f.pages, ms: Math.round(median(times[f.name])), min: Math.round(Math.min(...times[f.name])),
    max: Math.round(Math.max(...times[f.name])) }])) };
writeFileSync(output, JSON.stringify(table, null, 1) + "\n");
console.log(JSON.stringify(table, null, 1));
await send("browser.close").catch(() => {});
child.kill();
await sleep(1500);
rmSync(work, { recursive: true, force: true });
process.exit(0);
