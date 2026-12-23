// SVG.03: draws files with headless Chrome, offline and with its own profile.
//   node shoot.mjs JOBS.json [CHROME]
// JOBS is [{"file": …, "png": …, "scale": 2.0833, "width": 793.7, "height": 1122.52}, …]; sizes are CSS pixels.
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync, existsSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";
import { pathToFileURL } from "node:url";

const jobs = JSON.parse(readFileSync(process.argv[2]));
const binary = process.argv[3] || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const profile = mkdtempSync(join(tmpdir(), "svg03-chrome-"));
const chrome = spawn(binary, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`,
  "--no-first-run", "--disable-background-networking", "--disable-component-update", "--disable-sync",
  "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const portFile = join(profile, "DevToolsActivePort");
for (let i = 0; i < 100 && !existsSync(portFile); i++) await sleep(100);
await sleep(200);
const [port] = readFileSync(portFile, "utf8").split("\n");
const target = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise(r => (ws.onopen = r));
let id = 0; const waiting = new Map();
ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id) { waiting.get(d.id)(d); waiting.delete(d.id); } };
const send = (method, params = {}) => new Promise((ok, no) => {
  waiting.set(++id, d => d.error ? no(new Error(`${method}: ${d.error.message}`)) : ok(d.result));
  ws.send(JSON.stringify({ id, method, params }));
});
await send("Page.enable"); await send("Network.enable");
await send("Network.emulateNetworkConditions", { offline: true, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });
for (const job of jobs) {
  const width = job.width, height = job.height;
  await send("Emulation.setDeviceMetricsOverride",
    { width: Math.ceil(width), height: Math.ceil(height), deviceScaleFactor: 1, mobile: false });
  const url = pathToFileURL(resolve(job.file)).href;
  await send("Page.navigate", { url });
  const ready = `location.href === ${JSON.stringify(url)} && document.readyState === 'complete'`;
  for (let i = 0; i < 300; i++) {
    if ((await send("Runtime.evaluate", { expression: ready, returnByValue: true })).result.value) break;
    await sleep(20);
  }
  await send("Runtime.evaluate", { expression: "document.fonts.ready.then(() => 1)", awaitPromise: true });
  const shot = await send("Page.captureScreenshot",
    { format: "png", captureBeyondViewport: true, clip: { x: 0, y: 0, width, height, scale: job.scale } });
  writeFileSync(job.png, Buffer.from(shot.data, "base64"));
}
console.log(jobs.length, "pictures");
chrome.kill();
await sleep(300);
rmSync(profile, { recursive: true, force: true });
