// SRS PER-5, PER-9, USE-8 (DEC-153): what a page asks for and how long it takes, and what a role reaches in how many clicks.
//
//   node e2e/load.mjs        (the QA copy, like the walkthrough; OVULITE_E2E_APP, OVULITE_E2E_API_PORT)
//
// Each page is opened five times with an empty browser cache; the time is from the navigation to the last answer (half a second with no
// request open). A dashboard must not download the transfers to compute a figure (PER-5); the results pages load within 3 s (PER-9); the
// worklist, the latest estimates, the gradings and the alerts are within three clicks of the home of each role that uses them (USE-8).
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const OUT = join(import.meta.dirname, "out", "load");
const APP = process.env.OVULITE_E2E_APP ?? "http://localhost:5174";
const API_PORT = process.env.OVULITE_E2E_API_PORT ?? "8000";
const CHROME = process.env.CHROME_PATH ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "/usr/bin/google-chrome", "/usr/bin/chromium"].find((p) => existsSync(p));
const PASSWORD = "QaStrongPass2026!";
const PAGES = [["signed out", null, null, [["/results", 3]]], ["viewer", "qa_viewer", PASSWORD, [["/welcome", 3]]], ["admin", "admin", process.env.OVULITE_E2E_ADMIN_PASSWORD ?? "ovulite2026", [["/dashboard", null]]],
  ["embryologist", "qa_lab", PASSWORD, [["/dashboard", null]]], ["veterinarian", "qa_vet", PASSWORD, [["/dashboard", null]]], ["researcher", "qa_research", PASSWORD, [["/dashboard", null], ["/analytics", null]]]];
// USE-8: what each role looks for, and where it is.
const REACH = { admin: ["/activity", "/ai/pregnancy-prediction", "/ai/embryo-grading", "/quality"], embryologist: ["/activity", "/ai/pregnancy-prediction", "/ai/embryo-grading", "/quality"],
  veterinarian: ["/activity", "/ai/pregnancy-prediction"], researcher: ["/analytics", "/ai/model-performance"] };
// The lists of records themselves: a figure is never computed from them in the browser. A page of one row is a count (`total`), not a list.
const WHOLE_LISTS = /^\/(transfers|embryos|recipients|donors|opu-sessions|ivf-batches)\/$/;

rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
const profile = mkdtempSync(join(OUT, "profile-"));
const chrome = spawn(CHROME, ["--remote-debugging-port=9371", "--headless=new", `--user-data-dir=${profile}`, "--window-size=1440,1000", "--no-first-run", "--no-default-browser-check", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let targets = [];
for (let i = 0; i < 60 && !targets.some((t) => t.type === "page"); i++) { try { targets = await (await fetch("http://127.0.0.1:9371/json/list")).json(); } catch { await sleep(300); } }
const socket = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => socket.addEventListener("open", r));
let seq = 0;
const pending = new Map();
let open = new Map(), asked = [], last = 0;
socket.addEventListener("message", (e) => {
  const m = JSON.parse(e.data);
  if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); return; }
  if (m.method === "Network.requestWillBeSent") { open.set(m.params.requestId, m.params.request.url); last = Date.now(); if (m.params.request.url.includes(`:${API_PORT}/`) && m.params.request.method !== "OPTIONS") asked.push(new URL(m.params.request.url)); }
  if (m.method === "Network.loadingFinished" || m.method === "Network.loadingFailed") { open.delete(m.params.requestId); last = Date.now(); }
});
const send = (method, params = {}) => new Promise((r) => { const id = ++seq; pending.set(id, r); socket.send(JSON.stringify({ id, method, params })); });
const evaluate = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result?.result?.value;
for (const d of ["Page.enable", "Runtime.enable", "Network.enable"]) await send(d);
await send("Network.setCacheDisabled", { cacheDisabled: true });
async function settle(limit = 30000) {
  const until = Date.now() + limit;
  await sleep(250);
  while (Date.now() < until && (open.size > 0 || Date.now() - last < 500)) await sleep(50);
}
async function signIn(name, password) {
  await send("Page.navigate", { url: `${APP}/login` }); await settle();
  await send("Network.clearBrowserCookies");
  await evaluate("localStorage.clear(); sessionStorage.clear(); true");
  if (!name) return;
  await send("Page.navigate", { url: `${APP}/login` }); await settle();
  await evaluate(`(() => { const set = (id, v) => { const el = document.getElementById(id); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v); el.dispatchEvent(new Event('input', { bubbles: true })); };
    set('email', ${JSON.stringify(name)}); set('password', ${JSON.stringify(password)}); document.getElementById('loginBtn').click(); return true; })()`);
  await sleep(1500); await settle();
}
const rows = [], failures = [];
for (const [role, name, password, pages] of PAGES) {
  await signIn(name, password);
  for (const [route, limit] of pages) {
    const times = [];
    for (let n = 0; n < 5; n++) {
      open = new Map(); asked = [];
      const start = Date.now();
      last = start;
      await send("Page.navigate", { url: APP + route });
      await settle();
      times.push((last - start) / 1000);
    }
    const lists = [...new Set(asked.filter((u) => WHOLE_LISTS.test(u.pathname) && Number(u.searchParams.get('page_size') ?? 100) > 10).map((u) => u.pathname))];
    const worst = Math.max(...times), median = [...times].sort((a, b) => a - b)[2];
    rows.push({ role, route, requests: asked.length, median, worst, lists });
    if (limit && worst > limit) failures.push(`PER-9 ${role} ${route} took ${worst.toFixed(1)} s`);
    if (lists.length) failures.push(`PER-5 ${role} ${route} reads whole lists: ${lists.join(", ")}`);
    console.log(`${role} ${route}: ${asked.length} requests, median ${median.toFixed(2)} s, slowest ${worst.toFixed(2)} s${lists.length ? `, WHOLE LISTS ${lists.join(", ")}` : ""}`);
  }
  if (REACH[role]) {
    await send("Page.navigate", { url: `${APP}/dashboard` }); await settle();
    const links = (await evaluate(`[...document.querySelectorAll('nav[aria-label="Main"] a')].map((a) => a.getAttribute('href'))`)) ?? [];
    const clicks = Object.fromEntries(REACH[role].map((to) => [to, links.includes(to) ? 1 : null]));
    for (const [to, n] of Object.entries(clicks)) if (n === null) failures.push(`USE-8 ${role}: ${to} is not in the menu`);
    console.log(`  clicks from home: ${Object.entries(clicks).map(([to, n]) => `${to} ${n ?? "more"}`).join(", ")}`);
  }
}
writeFileSync(join(OUT, "load.json"), JSON.stringify({ rows, failures }, null, 1));
console.log(failures.length ? `\n${failures.length} failure(s):\n${failures.join("\n")}` : "\nno failure");
socket.close();
chrome.kill();
await sleep(800);
rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 500 });
process.exit(failures.length ? 1 : 0);
