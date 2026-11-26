// The sign-in and landing pages with the internet, with none, and with a line that never answers: how soon each is drawn, which fonts loaded, and from where.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";

const APP = process.env.APP || "http://localhost:5175";
const CHROME = ["C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
const BASE = join(resolve(import.meta.dirname, "..", ".."), ".work", "chrome");
mkdirSync(BASE, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const CASES = { "with the internet": "", "with none": "MAP * ~NOTFOUND , EXCLUDE localhost , EXCLUDE 127.0.0.1",
  "Google's font service never answers (22.6 s before the fonts moved)": "MAP fonts.googleapis.com 10.255.255.1 , MAP fonts.gstatic.com 10.255.255.1",
  "every other site never answers": "MAP * 10.255.255.1 , EXCLUDE localhost , EXCLUDE 127.0.0.1" };
// --no-proxy-server in every case: with every name sent nowhere, Chrome's own search for a proxy (wpad) waited 21 s before each first page, the app or not.
let port = 9390;
let bad = 0;
for (const [name, rules] of Object.entries(CASES)) {
  for (const page of ["/login", "/"]) {
    port += 1;
    const profile = mkdtempSync(join(BASE, "p-"));
    const chrome = spawn(CHROME, [`--remote-debugging-port=${port}`, "--headless=new", `--user-data-dir=${profile}`, "--no-first-run", "--no-proxy-server", ...(rules ? [`--host-resolver-rules=${rules}`] : []), "about:blank"], { stdio: "ignore" });
    let targets = [];
    for (let i = 0; i < 60 && !targets.some((t) => t.type === "page"); i++) { try { targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); } catch { await sleep(300); } }
    const ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
    await new Promise((r) => ws.addEventListener("open", r));
    let id = 0; const wait = new Map(); const blocked = [];
    ws.addEventListener("message", (e) => { const m = JSON.parse(e.data); if (m.id) { wait.get(m.id)?.(m); wait.delete(m.id); } else if (m.method === "Log.entryAdded" && /Content Security Policy|font/i.test(m.params.entry.text)) blocked.push(m.params.entry.text.slice(0, 140)); });
    const send = (method, params = {}) => new Promise((r) => { wait.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
    await send("Page.enable"); await send("Log.enable");
    const started = Date.now();
    void send("Page.navigate", { url: APP + page });
    let painted = null;
    while (Date.now() - started < 60000) {
      const v = (await send("Runtime.evaluate", { expression: "performance.getEntriesByName('first-contentful-paint')[0]?.startTime ?? -1", returnByValue: true })).result?.result?.value;
      if (v > 0) { painted = v; break; }
      await sleep(250);
    }
    await sleep(3000);
    const seen = (await send("Runtime.evaluate", { awaitPromise: true, returnByValue: true, expression: `document.fonts.ready.then(() => ({
      loaded: [...new Set([...document.fonts].filter((f) => f.status === "loaded").map((f) => f.family.replace(/"/g, "")))],
      from: [...new Set(performance.getEntriesByType("resource").filter((e) => /woff2|font/.test(e.name)).map((e) => new URL(e.name, location.href).host))],
      other: [...new Set(performance.getEntriesByType("resource").map((e) => new URL(e.name, location.href).host).filter((h) => !/^localhost/.test(h)))] }))` })).result?.result?.value;
    const ok = painted !== null && painted < 5000 && seen.loaded.length > 0 && seen.from.every((h) => h.startsWith("localhost")) && seen.other.length === 0 && blocked.length === 0;
    if (!ok) bad += 1;
    console.log(`${ok ? "OK  " : "FAIL"} ${name}, ${page}: ${painted === null ? "nothing drawn in 60 s" : `drawn after ${(painted / 1000).toFixed(1)} s`}; fonts loaded: ${seen.loaded.join(", ") || "none"}; font files from: ${seen.from.join(", ") || "-"}; other sites asked: ${seen.other.join(", ") || "none"}${blocked.length ? "; console: " + blocked.join(" | ") : ""}`);
    ws.close(); chrome.kill(); await sleep(700);
    try { rmSync(profile, { recursive: true, force: true, maxRetries: 4, retryDelay: 300 }); } catch { /* left in .work */ }
  }
}
console.log(bad ? `FONTS: ${bad} case(s) failed` : "FONTS: every case drawn at once, with the app's own fonts, asking no other site");
