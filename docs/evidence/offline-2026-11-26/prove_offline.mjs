// With the journeys' offline flags, can Chrome reach another site? It must not; this machine it must.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";

const CHROME = ["C:/Program Files/Google/Chrome/Application/chrome.exe"].find(existsSync);
const BASE = join(resolve(import.meta.dirname, "..", ".."), ".work", "chrome");
mkdirSync(BASE, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const profile = mkdtempSync(join(BASE, "p-"));
const chrome = spawn(CHROME, ["--remote-debugging-port=9399", "--headless=new", `--user-data-dir=${profile}`, "--no-first-run",
  "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE localhost , EXCLUDE 127.0.0.1", "--no-proxy-server", "about:blank"], { stdio: "ignore" });
let targets = [];
for (let i = 0; i < 60 && !targets.some((t) => t.type === "page"); i++) { try { targets = await (await fetch("http://127.0.0.1:9399/json/list")).json(); } catch { await sleep(300); } }
const ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let id = 0; const wait = new Map();
ws.addEventListener("message", (e) => { const m = JSON.parse(e.data); if (m.id) { wait.get(m.id)?.(m); wait.delete(m.id); } });
const send = (method, params = {}) => new Promise((r) => { wait.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
for (const url of ["https://www.google.com/", "https://fonts.googleapis.com/css2?family=Inter", "https://wa.me/", "http://localhost:5175/login"]) {
  const r = await send("Page.navigate", { url });
  console.log(`${url}: ${r.result?.errorText ? "not reached (" + r.result.errorText + ")" : "reached"}`);
  await sleep(1500);
}
ws.close(); chrome.kill(); await sleep(700);
try { rmSync(profile, { recursive: true, force: true, maxRetries: 4, retryDelay: 300 }); } catch { /* left in .work */ }
