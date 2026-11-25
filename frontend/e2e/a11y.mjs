// SRS ACC-1, ACC-2 (DEC-153): WCAG 2.1 A and AA rules (axe-core) and the keyboard, on every screen of every role.
//
//   node e2e/a11y.mjs            (the QA copy, like the walkthrough; OVULITE_E2E_APP, OVULITE_E2E_API_PORT)
//   node e2e/a11y.mjs known      the check itself on pages whose faults are known: it must find each one
//
// For every screen: the axe rules tagged wcag2a, wcag2aa, wcag21a, wcag21aa; then Tab is pressed through the page, and each control
// must be reached and show where the focus is. Exit 0: no violation, nothing out of reach. Writes only e2e/out/a11y/.
// Not covered by a machine: whether a screen reader's words make sense. That needs a person with NVDA (docs/USABILITY_TEST.md).
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const OUT = join(import.meta.dirname, "out", "a11y");
const APP = process.env.OVULITE_E2E_APP ?? "http://localhost:5174";
const AXE = readFileSync(join(import.meta.dirname, "..", "node_modules", "axe-core", "axe.min.js"), "utf8");
const CHROME = process.env.CHROME_PATH ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "/usr/bin/google-chrome", "/usr/bin/chromium"].find((p) => existsSync(p));
const PASSWORD = "QaStrongPass2026!";
const ADMIN = ["/dashboard", "/activity", "/farms", "/clients", "/animals", "/animals/new", "/animals/donor-1", "/orders", "/orders/1", "/insemination", "/opu", "/opu/new", "/opu/1", "/lab", "/lab/batches",
  "/lab/batches/1", "/lab/oocytes", "/lab/manage", "/embryos", "/embryos/1", "/embryos/bank", "/recipients", "/recipients/1", "/treatments", "/treatments/protocols", "/transfers", "/transfers/manage",
  "/transfers/new", "/transfers/1", "/pregnancy", "/pregnancy/calendar", "/pregnancy/diagnosis", "/pregnancy/results", "/ai/pregnancy-prediction", "/matching", "/ai/model-performance", "/ai/embryo-grading",
  "/quality", "/quality/issues", "/assistant", "/analytics", "/analytics/charts", "/analytics/lab", "/analytics/research", "/reports", "/data/import", "/data/review-flags", "/settings", "/settings/users", "/messages", "/audit"];
const PLAN = [["signed out", null, null, ["/", "/results", "/login", "/signup", "/forgot-password"]], ["admin", "admin", process.env.OVULITE_E2E_ADMIN_PASSWORD ?? "ovulite2026", ADMIN],
  ["embryologist", "qa_lab", PASSWORD, ["/dashboard"]], ["veterinarian", "qa_vet", PASSWORD, ["/dashboard"]], ["researcher", "qa_research", PASSWORD, ["/dashboard", "/analytics"]], ["viewer", "qa_viewer", PASSWORD, ["/welcome"]]];
const KNOWN = [["no label", '<input id="a">', "label"], ["no alt", '<img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=">', "image-alt"], ["faint text", '<p style="color:#bbb;background:#fff">faint words</p>', "color-contrast"],
  ["no name", "<button></button>", "button-name"], ["no reach", '<a role="button" onclick="1">not reachable</a>', "keyboard"], ["nothing wrong", '<main><h1>Title</h1><label>Name <input></label><button>Save</button></main>', null]];

rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
const profile = mkdtempSync(join(OUT, "profile-"));
const chrome = spawn(CHROME, ["--remote-debugging-port=9361", "--headless=new", `--user-data-dir=${profile}`, "--window-size=1440,1000", "--no-first-run", "--no-default-browser-check", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let targets = [];
for (let i = 0; i < 60 && !targets.some((t) => t.type === "page"); i++) { try { targets = await (await fetch("http://127.0.0.1:9361/json/list")).json(); } catch { await sleep(300); } }
const socket = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => socket.addEventListener("open", r));
let seq = 0;
const pending = new Map();
socket.addEventListener("message", (e) => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
const send = (method, params = {}) => new Promise((r) => { const id = ++seq; pending.set(id, r); socket.send(JSON.stringify({ id, method, params })); });
const evaluate = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result?.result?.value;
for (const d of ["Page.enable", "Runtime.enable", "Network.enable"]) await send(d);

async function rules() {
  await evaluate(AXE + "; true");
  return (await evaluate(`axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'] }, resultTypes: ['violations'] }).then((r) => r.violations.map((v) =>
    ({ id: v.id, impact: v.impact, help: v.help, nodes: v.nodes.slice(0, 4).map((n) => ({ target: n.target.join(' '), html: n.html.slice(0, 160) })), count: v.nodes.length })))`)) ?? [{ id: "axe did not run", impact: "critical", help: "", nodes: [], count: 1 }];
}

// What can be operated: each visible control, and anything that acts like one.
const CONTROLS = `(() => { const sel = 'a[href],button:not([disabled]),input:not([disabled]):not([type=hidden]),select:not([disabled]),textarea:not([disabled]),summary,[role=button],[role=link],[role=tab],[role=menuitem],[onclick]';
  return [...document.querySelectorAll(sel)].filter((e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && !e.closest('[aria-hidden=true],[inert]') && !e.closest('details:not([open]) > :not(summary)'); })
    .map((e, i) => { e.dataset.k = i; return e.type === 'radio' ? null : i; }).filter((i) => i !== null).length; })()`;
async function keyboard() {
  await evaluate("document.activeElement?.blur(); window.scrollTo(0, 0); true");
  const controls = Number(await evaluate(CONTROLS)) || 0;
  const seen = new Set();
  const unseen = new Set();
  let still = 0;
  const limit = Math.min(controls * 4 + 40, 1000);  // a date field has four stops
  for (let n = 0; n < limit && still < 14; n++) {
    await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9 });
    await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9 });
    const at = await evaluate(`(() => { const e = document.activeElement; if (!e || e === document.body) return null; const s = getComputedStyle(e);
      const shown = (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0) || s.boxShadow !== 'none' || e.matches(':focus-visible') && s.outlineStyle === 'auto';
      return { k: e.dataset.k ?? null, shown, what: (e.innerText || e.getAttribute('aria-label') || e.id || e.tagName).trim().slice(0, 40) }; })()`);
    if (!at) { still++; continue; }
    if (at.k !== null) { still = seen.has(at.k) ? still + 1 : 0; seen.add(at.k); if (!at.shown) unseen.add(at.what); }
  }
  const missed = still < 14 ? [] : (await evaluate(`[...document.querySelectorAll('[data-k]')].filter((e) => !${JSON.stringify([...seen])}.includes(e.dataset.k) && e.type !== 'radio' && !e.closest('[tabindex="0"],[role=listbox],[role=tablist],[role=grid]')).map((e) => (e.innerText || e.getAttribute('aria-label') || e.tagName).trim().slice(0, 40)).slice(0, 8)`)) ?? [];
  return { controls, reached: seen.size, whole: controls <= 240, missed, unseen: [...unseen].slice(0, 6) };
}

const results = [];
if (process.argv[2] === "known") {
  let wrong = 0;
  for (const [name, html, expected] of KNOWN) {
    await send("Page.navigate", { url: "data:text/html," + encodeURIComponent(`<!doctype html><html lang="en"><title>t</title><body>${html}</body></html>`) });
    await sleep(600);
    const found = (await rules()).map((v) => v.id);
    const keys = await keyboard();
    const ok = expected === null ? found.length === 0 && keys.missed.length === 0 : expected === "keyboard" ? keys.missed.length > 0 : found.includes(expected);
    wrong += !ok;
    console.log(ok ? "OK  " : "BAD ", name, "| expected", expected, "| found", found.join(",") || "none", "| out of reach", keys.missed.length);
  }
  await finish(wrong);
}

async function signIn(name, password) {
  await send("Page.navigate", { url: `${APP}/login` }); await sleep(1200);
  await send("Network.clearBrowserCookies");
  await evaluate("localStorage.clear(); sessionStorage.clear(); true");
  if (!name) return;
  await send("Page.navigate", { url: `${APP}/login` }); await sleep(1800);
  await evaluate(`(() => { const set = (id, v) => { const el = document.getElementById(id); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v); el.dispatchEvent(new Event('input', { bubbles: true })); };
    set('email', ${JSON.stringify(name)}); set('password', ${JSON.stringify(password)}); document.getElementById('loginBtn').click(); return true; })()`);
  await sleep(3500);
}
for (const [role, name, password, routes] of PLAN) {
  await signIn(name, password);
  for (const route of routes) {
    await send("Page.navigate", { url: APP + route });
    await sleep(3200);
    const violations = await rules();
    const keys = await keyboard();
    results.push({ role, route, violations, keys });
    const bad = violations.map((v) => `${v.id} (${v.count})`).join(", ");
    console.log(bad || keys.missed.length || keys.unseen.length ? "FAIL" : "ok  ", role, route, bad, keys.missed.length ? `| out of reach: ${keys.missed.join("; ")}` : "", keys.unseen.length ? `| focus not shown: ${keys.unseen.join("; ")}` : "", `| ${keys.reached}/${keys.controls} by Tab`);
    writeFileSync(join(OUT, "a11y.json"), JSON.stringify(results, null, 1));
  }
}
const byRule = {};
for (const r of results) for (const v of r.violations) (byRule[v.id] ??= { help: v.help, impact: v.impact, screens: 0, nodes: 0 }, byRule[v.id].screens++, byRule[v.id].nodes += v.count);
console.log(`\n${results.length} screens; with a violation: ${results.filter((r) => r.violations.length).length}; with a control out of reach: ${results.filter((r) => r.keys.missed.length).length}; with a focus not shown: ${results.filter((r) => r.keys.unseen.length).length}`);
for (const [id, v] of Object.entries(byRule).sort((a, b) => b[1].screens - a[1].screens)) console.log(`  ${id} [${v.impact}] ${v.help}: ${v.screens} screens, ${v.nodes} places`);
await finish(results.filter((r) => r.violations.length || r.keys.missed.length || r.keys.unseen.length).length);

async function finish(bad) {
  socket.close();
  chrome.kill();
  await sleep(800);
  rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 500 });
  process.exit(bad ? 1 : 0);
}
