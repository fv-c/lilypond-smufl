// SVG.03: opens the pages of browsers.py in headless Chrome (DevTools protocol) or in Firefox
// (WebDriver BiDi), both with a new profile; no package needed (node >= 22 has WebSocket).
//   node drive.mjs DIR chrome|firefox BINARY [--headless]
// Writes DIR/<engine>.json and DIR/<engine>/*.png. On every inline page each glyph is also
// clicked with the mouse of the protocol, and the link that got the click is compared.
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync, existsSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";
import { tmpdir } from "node:os";
import { pathToFileURL } from "node:url";

const [dir, engine, binary] = [resolve(process.argv[2]), process.argv[3], process.argv[4]];
const headless = process.argv.includes("--headless");
const manifest = JSON.parse(readFileSync(join(dir, "manifest.json")));
const profile = mkdtempSync(join(tmpdir(), `svg03-${engine}-`));
mkdirSync(join(dir, engine), { recursive: true });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const SIZE = { width: 820, height: 1140 };

function socket(url) {
  const ws = new WebSocket(url);
  let id = 0; const waiting = new Map(), listeners = [];
  ws.onmessage = m => {
    const d = JSON.parse(m.data);
    if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d); waiting.delete(d.id); } else listeners.forEach(f => f(d));
  };
  const send = (method, params = {}) => new Promise((ok, no) => {
    waiting.set(++id, d => d.error ? no(new Error(`${method}: ${JSON.stringify(d.error)} ${d.message ?? ""}`)) : ok(d.result));
    ws.send(JSON.stringify({ id, method, params }));
  });
  return new Promise(r => (ws.onopen = () => r({ send, listeners })));
}

async function chrome() {
  const child = spawn(binary, [...(headless ? ["--headless=new"] : []), "--remote-debugging-port=0",
    `--user-data-dir=${profile}`, "--no-first-run", "--disable-background-networking", "--disable-component-update",
    "--disable-sync", "--force-device-scale-factor=1", "about:blank"], { stdio: "ignore" });
  const portFile = join(profile, "DevToolsActivePort");
  for (let i = 0; i < 100 && !existsSync(portFile); i++) await sleep(100);
  await sleep(200);
  const [port] = readFileSync(portFile, "utf8").split("\n");
  const target = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  const { send, listeners } = await socket(target.webSocketDebuggerUrl);
  const requests = [];
  listeners.push(d => { if (d.method === "Network.requestWillBeSent") requests.push(d.params.request.url); });
  await send("Page.enable"); await send("Network.enable"); await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", { ...SIZE, deviceScaleFactor: 1, mobile: false });
  const value = async e => (await send("Runtime.evaluate",
    { expression: `Promise.resolve(${e}).then(v => JSON.stringify(v ?? null))`, returnByValue: true, awaitPromise: true })).result?.value;
  return {
    name: (await (await fetch(`http://127.0.0.1:${port}/json/version`)).json()).Browser,
    requests, value: async e => JSON.parse(await value(e) ?? "null"),
    go: url => send("Page.navigate", { url }),
    shot: async () => (await send("Page.captureScreenshot", { format: "png" })).data,
    click: async (x, y) => {
      for (const type of ["mousePressed", "mouseReleased"])
        await send("Input.dispatchMouseEvent", { type, x, y, button: "left", clickCount: 1 });
    },
    close: () => child.kill(),
  };
}

async function firefox() {
  writeFileSync(join(profile, "user.js"), ["browser.shell.checkDefaultBrowser", "datareporting.policy.dataSubmissionEnabled",
    "toolkit.telemetry.reportingpolicy.firstRun", "app.update.auto", "browser.aboutwelcome.enabled"]
    .map(k => `user_pref("${k}", false);`).join("\n") + '\nuser_pref("layout.css.devPixelsPerPx", "1.0");\n');
  const child = spawn(binary, [...(headless ? ["--headless"] : []), "--no-remote", "--profile", profile,
    "--remote-debugging-port=0", "about:blank"], { stdio: ["ignore", "pipe", "pipe"] });
  let url, log = "";
  for (const stream of [child.stdout, child.stderr]) stream.on("data", d => {
    log += d; url ??= log.match(/WebDriver BiDi listening on (ws:\/\/\S+)/)?.[1];
  });
  for (let i = 0; i < 300 && !url; i++) await sleep(100);
  if (!url) throw new Error("Firefox did not start BiDi: " + log.slice(-500));
  const { send, listeners } = await socket(url + "/session");
  const session = await send("session.new", { capabilities: {} });
  const requests = [];
  listeners.push(d => { if (d.method === "network.beforeRequestSent") requests.push(d.params.request.url); });
  const { context } = await send("browsingContext.create", { type: "tab" });
  await send("session.subscribe", { events: ["network.beforeRequestSent"], contexts: [context] });
  await send("browsingContext.setViewport", { context, viewport: SIZE, devicePixelRatio: 1 });
  const value = async e => {
    const r = await send("script.evaluate", { expression: `Promise.resolve(${e}).then(v => JSON.stringify(v ?? null))`,
      target: { context }, awaitPromise: true });
    return r.type === "success" ? r.result.value : null;
  };
  return {
    name: `Firefox ${session.capabilities.browserVersion}`,
    requests, value: async e => JSON.parse(await value(e) ?? "null"),
    go: url => send("browsingContext.navigate", { context, url, wait: "complete" }),
    shot: async () => (await send("browsingContext.captureScreenshot", { context })).data,
    click: (x, y) => send("input.performActions", { context, actions: [{ type: "pointer", id: "mouse",
      actions: [{ type: "pointerMove", x, y }, { type: "pointerDown", button: 0 },
        { type: "pointerUp", button: 0 }] }] }),
    close: async () => { await send("browser.close").catch(() => {}); child.kill(); },
  };
}

const browser = await (engine === "chrome" ? chrome : firefox)();
const results = {};
for (const page of manifest.pages) {
  browser.requests.length = 0;
  const url = pathToFileURL(join(dir, page.file)).href;
  await browser.go(url);
  const html = page.file.endsWith(".html");
  const ready = `location.href === ${JSON.stringify(url)} && ` +
    (html ? "window.svgAudit != null" : "document.readyState === 'complete'");
  let ok = false;
  for (let i = 0; i < 1000 && !ok; i++) {
    ok = await browser.value(ready).catch(() => false);
    if (!ok) await sleep(30);
  }
  if (!ok) { results[page.name] = { error: "timeout" }; continue; }
  const result = html ? await browser.value("window.svgAudit") : { root: await browser.value("document.documentElement.tagName"),
    links: await browser.value("document.querySelectorAll('a').length") };
  writeFileSync(join(dir, engine, page.name + ".png"), Buffer.from(await browser.shot(), "base64"));
  if (page.click) {
    const count = await browser.value("window.glyphCount()");
    const clicks = { tried: 0, right: 0, wrong: 0, nothing: 0, noPixel: 0 };
    for (let i = 0; i < count; i++) {
      const at = await browser.value(`window.glyphTarget(${i}, ${engine === "firefox"})`);
      if (!at) { clicks.noPixel++; continue; }
      clicks.tried++;
      await browser.click(at.x, at.y);
      const got = await browser.value("window.clicked");
      if (got === at.want) clicks.right++; else if (got) clicks.wrong++; else clicks.nothing++;
    }
    result.clicks = clicks;
  }
  result.requests = browser.requests.filter(u => !u.startsWith("file:") && !u.startsWith("data:"));
  results[page.name] = result;
}
writeFileSync(join(dir, engine + ".json"), JSON.stringify({ engine: browser.name, headless, pages: results }, null, 1));
console.log(browser.name, Object.keys(results).length, "pages");
await browser.close();
await sleep(1500);
rmSync(profile, { recursive: true, force: true });
process.exit(0);
