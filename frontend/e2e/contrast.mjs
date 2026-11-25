// SRS ACC-3: text contrast measured on the rendered page, gradients and images included (DEC-107 step 16).
// This half drives the browser: for each screen it saves a full-page screenshot and every visible text element's box,
// colour, opacity and size. e2e/contrast_check.py then reads the pixels behind each piece of text and computes the
// WCAG ratio. Proved first on e2e/contrast_known.html, whose ratios are known (CLAUDE.md: check a measurement
// script against a known case before trusting it).
//
//   node e2e/contrast.mjs known                 the known-answer page only
//   node e2e/contrast.mjs                       every screen as the administrator, each role's home, signed out
//   node e2e/contrast.mjs public                the signed-out pages only
//   python e2e/contrast_check.py e2e/out/contrast
//
// Runs against the QA copy like the walkthrough (it signs in as admin and qa_viewer); writes only e2e/out/contrast/.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const OUT = join(import.meta.dirname, "out", "contrast");
const APP = process.env.OVULITE_E2E_APP ?? "http://localhost:5174";
const CHROME = process.env.CHROME_PATH ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "/usr/bin/google-chrome", "/usr/bin/chromium"]
  .find((p) => existsSync(p));
const ADMIN_PASSWORD = process.env.OVULITE_E2E_ADMIN_PASSWORD ?? "ovulite2026";
const PASSWORD = "QaStrongPass2026!";
const SETTLE_MS = 2600;
const ROUTES = ["/dashboard", "/activity", "/farms", "/clients", "/animals", "/animals/new", "/orders", "/orders/1",
  "/insemination", "/opu", "/opu/new", "/lab", "/lab/batches", "/lab/batches/1", "/lab/oocytes", "/lab/manage", "/embryos",
  "/embryos/1", "/embryos/bank", "/recipients", "/recipients/1", "/treatments", "/treatments/protocols", "/transfers",
  "/transfers/manage", "/transfers/new", "/transfers/1", "/pregnancy", "/pregnancy/calendar", "/pregnancy/diagnosis",
  "/ai/pregnancy-prediction", "/matching", "/ai/model-performance", "/ai/embryo-grading", "/quality", "/quality/issues", "/assistant",
  "/analytics", "/analytics/lab", "/analytics/et", "/analytics/pregnancy", "/analytics/farms", "/analytics/technicians",
  "/analytics/research", "/reports", "/data/import", "/data/review-flags", "/settings", "/settings/users", "/audit"];
const PUBLIC = ["/", "/results", "/login", "/signup"];
const known = process.argv[2] === "known";
const publicOnly = process.argv[2] === "public";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
const profile = mkdtempSync(join(OUT, "profile-"));
const chrome = spawn(CHROME, ["--remote-debugging-port=9341", "--headless=new", `--user-data-dir=${profile}`,
  "--window-size=1440,900", "--force-device-scale-factor=1", "--no-first-run", "--no-default-browser-check", "about:blank"],
{ stdio: "ignore" });
let targets = [];
for (let i = 0; i < 60 && !targets.some((t) => t.type === "page"); i++) {
  try { targets = await (await fetch("http://127.0.0.1:9341/json/list")).json(); } catch { await sleep(300); }
}
const ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener("open", r));
let seq = 0;
const pending = new Map();
ws.addEventListener("message", (e) => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } });
const send = (method, params = {}) => new Promise((r) => { const id = ++seq; pending.set(id, r); ws.send(JSON.stringify({ id, method, params })); });
const evaluate = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result?.result?.value;
for (const d of ["Page.enable", "Runtime.enable"]) await send(d);
// Animations would move text between the box being read and the picture being taken.
await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });

// Every element that holds text of its own: its box on the page, its colour, its opacity and its size.
const COLLECT = `(() => {
  const out = [];
  const opacityOf = (el) => { let o = 1; for (let n = el; n && n.nodeType === 1; n = n.parentElement) o *= Number(getComputedStyle(n).opacity); return o; };
  for (const el of document.querySelectorAll('body *')) {
    if (el.closest('svg, script, style, noscript, [aria-hidden="true"]')) continue;
    // WCAG exempts inactive controls: a disabled button's text is not measured.
    if (el.closest('button:disabled, input:disabled, select:disabled, option:disabled, fieldset:disabled, [aria-disabled="true"]')) continue;
    const own = [...el.childNodes].filter((n) => n.nodeType === 3 && n.textContent.trim()).map((n) => n.textContent.trim()).join(' ');
    if (!own) continue;
    const s = getComputedStyle(el);
    if (s.visibility !== 'visible' || s.display === 'none' || s.backgroundClip === 'text' || s.webkitBackgroundClip === 'text') continue;
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 6) continue;
    const opacity = opacityOf(el);
    if (opacity < 0.05) continue;
    out.push({ text: own.slice(0, 60), x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height, color: s.color,
      size: parseFloat(s.fontSize), weight: Number(s.fontWeight) || 400, opacity });
  }
  // Phase 4f (ACC-3): text drawn in SVG (a chart's ticks, labels and legends), its colour the fill.
  for (const el of document.querySelectorAll('svg text, svg tspan')) {
    if (el.querySelector('tspan')) continue;  // its tspans are read instead
    const own = el.textContent.trim();
    if (!own) continue;
    const s = getComputedStyle(el);
    if (s.visibility !== 'visible' || s.display === 'none' || !/^rgb/.test(s.fill)) continue;
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 6) continue;
    const opacity = opacityOf(el) * Number(s.fillOpacity || 1);
    if (opacity < 0.05) continue;
    out.push({ text: own.slice(0, 60), x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height, color: s.fill,
      size: parseFloat(s.fontSize), weight: Number(s.fontWeight) || 400, opacity, kind: 'svg' });
  }
  // Placeholders in empty fields, their colour the ::placeholder rule's.
  for (const el of document.querySelectorAll('input[placeholder], textarea[placeholder]')) {
    if (el.value || el.disabled || !el.placeholder.trim() || el.closest('[aria-hidden="true"]')) continue;
    const s = getComputedStyle(el);
    if (s.visibility !== 'visible' || s.display === 'none') continue;
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 6) continue;
    const ph = getComputedStyle(el, '::placeholder');
    out.push({ text: el.placeholder.trim().slice(0, 60), x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height,
      color: ph.color, size: parseFloat(s.fontSize), weight: Number(s.fontWeight) || 400,
      opacity: opacityOf(el) * Number(ph.opacity || 1), kind: 'placeholder' });
  }
  return { boxes: out, width: document.documentElement.scrollWidth, height: document.documentElement.scrollHeight };
})()`;

let n = 0;
async function capture(tag, url) {
  await send("Page.navigate", { url });
  await sleep(SETTLE_MS);
  await evaluate("window.scrollTo(0, 0); document.getAnimations().forEach((a) => a.finish?.()); true");
  // The window as tall as the page, so fixed parts (the dark sidebar) are drawn the whole way down, as on a screen
  // they are wherever the reader scrolls; a full-page capture of a short window paints them only at the top.
  const tall = Math.min(Number(await evaluate("document.documentElement.scrollHeight")) || 900, 12000);
  await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: Math.max(tall, 900), deviceScaleFactor: 1, mobile: false });
  // Text fading in as it comes into view (the landing page) is read only once every opacity has stopped changing:
  // a box read halfway through its fade is not what a reader sees.
  let page = null;
  for (let tries = 0; tries < 12; tries++) {
    await sleep(tries ? 500 : 900);
    await evaluate("document.getAnimations().forEach((a) => a.finish?.()); true");
    const now = await evaluate(COLLECT);
    const same = page && now.boxes.length === page.boxes.length
      && now.boxes.every((b, i) => b.opacity === page.boxes[i].opacity && b.y === page.boxes[i].y && b.color === page.boxes[i].color);
    page = now;
    if (same) break;
  }
  const shot = await send("Page.captureScreenshot", { format: "png" });
  await send("Emulation.clearDeviceMetricsOverride");
  const name = `${String(++n).padStart(3, "0")}_${tag}`;
  writeFileSync(join(OUT, `${name}.png`), Buffer.from(shot.result.data, "base64"));
  writeFileSync(join(OUT, `${name}.json`), JSON.stringify({ url, ...page }));
}

async function signIn(username, password) {
  await send("Page.navigate", { url: `${APP}/login` });
  await sleep(1500);
  await send("Network.clearBrowserCookies");
  await evaluate("localStorage.clear(); sessionStorage.clear(); true");
  await send("Page.navigate", { url: `${APP}/login` });
  await sleep(1800);
  await evaluate(`(() => { const set = (id, v) => { const el = document.getElementById(id);
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, v); el.dispatchEvent(new Event('input', { bubbles: true })); };
    set('email', ${JSON.stringify(username)}); set('password', ${JSON.stringify(password)});
    document.getElementById('loginBtn').click(); return true; })()`);
  await sleep(3500);
}

if (known) {
  await capture("known", pathToFileURL(join(import.meta.dirname, "contrast_known.html")).href);
} else {
  for (const route of PUBLIC) await capture(`public${route.replace(/\//g, "_") || "_root"}`, `${APP}${route}`);
}
if (!known && !publicOnly) {
  await signIn("qa_viewer", PASSWORD);
  await capture("viewer_welcome", `${APP}/welcome`);
  // Each staff role's own home (DEC-107 step 12) is built from different parts.
  for (const role of ["lab", "vet", "research"]) {
    await signIn(`qa_${role}`, PASSWORD);
    await capture(`${role}_home`, `${APP}/dashboard`);
  }
  await signIn("admin", ADMIN_PASSWORD);
  for (const route of ROUTES) await capture(`admin${route.replace(/\//g, "_")}`, `${APP}${route}`);
}
ws.close();
chrome.kill();
await sleep(1000);
rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 500 });
console.log(`${n} page(s) captured in ${OUT}`);
