// Screen-by-screen walkthrough: sign in through the real form as each role, open every screen, and check what a user
// meets. Drives headless Chrome over the DevTools protocol (Node 22+, no extra packages). See e2e/README.md.
//
//   node e2e/walkthrough.mjs            (npm run e2e:walkthrough)
//
// Exit code 0: no unexpected failure and no known gap closed. Screenshots and the report go to e2e/out/.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { get } from "node:http";
import { join } from "node:path";

const OUT = join(import.meta.dirname, "out");
const SHOTS = join(OUT, "screens");
const APP = process.env.OVULITE_E2E_APP ?? "http://localhost:5174";
const API_PORT = process.env.OVULITE_E2E_API_PORT ?? "8000";
const CHROME = process.env.CHROME_PATH ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "/usr/bin/google-chrome", "/usr/bin/chromium"]
  .find((path) => existsSync(path));
const DEBUG_PORT = 9333;
const PASSWORD = "QaStrongPass2026!";
const SETTLE_MS = Number(process.env.OVULITE_E2E_SETTLE_MS ?? 2600);

// The accounts the backend's e2e checks create (backend/tests/e2e); run those first.
const ROLES = [["admin", "admin", process.env.OVULITE_E2E_ADMIN_PASSWORD ?? "ovulite2026"],
  ["embryologist", "qa_lab", PASSWORD], ["veterinarian", "qa_vet", PASSWORD],
  ["researcher", "qa_research", PASSWORD], ["viewer", "qa_viewer", PASSWORD]];

// Every screen; detail screens use records that exist in the development database.
const ROUTES = ["/dashboard", "/activity", "/farms", "/farms/site-1", "/clients", "/clients/DZF", "/animals", "/animals/new",
  "/animals/donor-1", "/animals/sire-1", "/orders", "/orders/1", "/insemination", "/insemination/1", "/opu", "/opu/new",
  "/opu/1", "/lab", "/lab/batches", "/lab/batches/1", "/lab/oocytes", "/lab/manage", "/embryos", "/embryos/1", "/embryos/bank",
  "/recipients", "/recipients/1", "/treatments", "/treatments/protocols", "/transfers", "/transfers/manage",
  "/transfers/new", "/transfers/by-et/1", "/transfers/1", "/transfers/1/edit", "/pregnancy", "/pregnancy/calendar",
  "/pregnancy/diagnosis", "/pregnancy/results", "/pregnancy/1", "/ai/pregnancy-prediction", "/matching", "/ai/model-performance", "/ai/embryo-grading",
  "/quality", "/quality/issues", "/assistant", "/analytics", "/analytics/charts", "/analytics/research", "/analytics/lab",
  "/analytics/et", "/analytics/pregnancy", "/analytics/farms", "/analytics/technicians", "/reports", "/data/import",
  "/data/review-flags", "/settings", "/settings/users", "/messages", "/audit"];
// SRS PORT-3: the field forms, at a phone's width as the veterinarian who uses them: the transfer (and its thaw), the
// pregnancy check, the recipient's assessment, the insemination and its check and calving (Phase 4f adds the last
// three).
const FIELD_SCREENS = ["/transfers/new", "/pregnancy/diagnosis", "/recipients", "/recipients/1", "/treatments",
  "/insemination", "/insemination/1", "/dashboard"];
const STAFF_SCREENS_WITH_DATA = ["/transfers", "/transfers/1", "/animals", "/recipients", "/embryos", "/opu", "/lab/batches",
  "/pregnancy", "/farms", "/clients", "/quality/issues", "/dashboard"];
const DENIED = /does not have access|do not have access|don't have access|access denied|not authori[sz]ed/i;
// DEC-82: the laboratory is not the veterinarian's. The OPU is: the vet records it (DEC-178), the lab only reads it.
const LAB_SCREENS = ROUTES.filter((route) => /^\/(lab|embryos|quality)(\/|$)/.test(route));
// FR7.11, FR1.17 (DEC-107 step 12): each staff role's home, titled by the server (app/services/role_home.py).
const HOMES = { admin: "The programme today", embryologist: "Today in the laboratory",
  veterinarian: "Today in the field", researcher: "The programme's results" };

// Known gaps: SRS requirements the code does not meet yet, with the PLAN step that fixes each. A known gap is
// reported, not failed; one that starts passing is flagged so the list is kept honest (like a strict xfail).
// None open since PLAN 2.3 closed FR7.22 (analytics trends failing for a month without results). An entry is
// { "<requirement and symptom>": { plan: "<PLAN step>", check: (facts) => <true once fixed> } }.
const KNOWN_GAPS = {};

if (!CHROME) throw new Error("No Chrome or Edge found; set CHROME_PATH");
rmSync(OUT, { recursive: true, force: true });
mkdirSync(SHOTS, { recursive: true });
// The browser profile stays inside the project (DEC-93), in e2e/out/, which the dev server does not watch
// (vite.config.ts): when it did, Chrome's locked files stopped it.
const PROFILE = mkdtempSync(join(OUT, "profile-"));
const chrome = spawn(CHROME, [`--remote-debugging-port=${DEBUG_PORT}`, "--headless=new",
  `--user-data-dir=${PROFILE}`, "--window-size=1440,900", "--no-first-run",
  "--no-default-browser-check", "about:blank"], { stdio: "ignore" });
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

let targets = [];
for (let i = 0; i < 60 && !targets.some((t) => t.type === "page"); i++) {
  try { targets = await (await fetch(`http://127.0.0.1:${DEBUG_PORT}/json/list`)).json(); } catch { await sleep(300); }
}
const socket = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((resolve) => socket.addEventListener("open", resolve));
let sequence = 0;
const pending = new Map();
const listeners = [];
socket.addEventListener("message", (event) => {
  const message = JSON.parse(event.data);
  if (message.id && pending.has(message.id)) { pending.get(message.id)(message); pending.delete(message.id); }
  else if (message.method) listeners.forEach((listener) => listener(message));
});
const send = (method, params = {}) => new Promise((resolve) => {
  const id = ++sequence; pending.set(id, resolve); socket.send(JSON.stringify({ id, method, params }));
});
const evaluate = async (expression) =>
  (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result?.result?.value;
for (const domain of ["Page.enable", "Runtime.enable", "Network.enable"]) await send(domain);

let current = null;
listeners.push((m) => {
  if (!current) return;
  if (m.method === "Runtime.exceptionThrown") {
    current.exceptions.push((m.params.exceptionDetails.exception?.description ?? m.params.exceptionDetails.text ?? "").slice(0, 200));
  }
  if (m.method === "Network.responseReceived" && m.params.response.url.includes(`:${API_PORT}`)) {
    const { status, url } = m.params.response;
    const path = new URL(url).pathname;
    if (status >= 500 || status === 400) current.apiErrors.push(`${status} ${path}`);
    else if (status >= 401) current.apiRefusals.push(`${status} ${path}`);
  }
  if (m.method === "Network.loadingFailed" && !m.params.canceled) current.apiErrors.push(`failed ${m.params.errorText || m.params.blockedReason}`);
});

async function visit(role, route, tag = "") {
  current = { role, route, exceptions: [], apiErrors: [], apiRefusals: [] };
  await send("Page.navigate", { url: APP + route });
  await sleep(SETTLE_MS);
  const page = await evaluate(`(() => { const text = document.body.innerText;
    return { path: location.pathname, heading: document.querySelector('h1')?.innerText.trim().slice(0, 80) ?? null,
      denied: ${DENIED}.test(text), blank: text.trim().length < 40,
      overflowX: document.documentElement.scrollWidth > window.innerWidth + 2, text: text.slice(0, 40000),
      floating: [...document.querySelectorAll('button')].filter((b) => getComputedStyle(b).position === 'fixed').map((b) => b.className || b.innerText) }; })()`);
  const shot = await send("Page.captureScreenshot", { format: "png" });
  const file = `${role}${tag}${route.replace(/[/:]/g, "_") || "_root"}.png`;
  writeFileSync(join(SHOTS, file), Buffer.from(shot.result.data, "base64"));
  const row = { ...current, ...page, screenshot: file };
  current = null;
  return row;
}

async function signIn(username, password) {
  await send("Page.navigate", { url: `${APP}/login` });
  await sleep(1500);
  // The session is a cookie now (PLAN step 2.5), as well as storage.
  await send("Network.clearBrowserCookies");
  await evaluate("localStorage.clear(); sessionStorage.clear(); true");
  await send("Page.navigate", { url: `${APP}/login` });
  await sleep(1800);
  await evaluate(`(() => { const set = (id, value) => { const el = document.getElementById(id);
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, value);
      el.dispatchEvent(new Event('input', { bubbles: true })); };
    set('email', ${JSON.stringify(username)}); set('password', ${JSON.stringify(password)});
    document.getElementById('loginBtn').click(); return true; })()`);
  await sleep(3500);
  return evaluate("location.pathname");
}

const visits = [];
const failures = [];
const landings = {};
const homes = {};
const projector = [];  // every screen at 1280 x 720, as the administrator
const narrow = [];  // every screen at a tablet's 768 x 1024 and a phone's 390 x 844, as the administrator (PORT-3)
for (const [role, username, password] of ROLES) {
  const landing = await signIn(username, password);
  if (landing === "/login") { failures.push(`${role}: could not sign in as ${username} (run backend/tests/e2e first)`); continue; }
  landings[role] = landing;
  for (const route of ROUTES) visits.push(await visit(role, route));
  if (HOMES[role]) {
    await send("Page.navigate", { url: `${APP}/dashboard` });
    let home = { heading: null, links: [] };
    for (let waited = 0; waited < 15000; waited += 500) {
      await sleep(500);
      home = await evaluate(`({ heading: document.querySelector('h1')?.innerText.trim() ?? null,
        account: document.querySelector('button[aria-label="Account menu"]')?.querySelectorAll('span')[1]?.textContent.trim() ?? null,
        links: [...document.querySelectorAll('nav[aria-label="Main"] a')].map((a) => a.getAttribute('href')) })`);
      if (home.heading && home.heading !== "Your home") break;
    }
    homes[role] = home;
  }
  if (role === "admin") {
    // PORT-3, USE-13 (DEC-107 step 16): every screen at a projector's 1280 x 720 (a laptop's 1366 is wider), as the
    // administrator, who opens every screen. A screen that scrolls sideways there fails.
    await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1, mobile: false });
    for (const route of ROUTES) {
      const row = await visit(role, route, "_1280");
      projector.push(row);
      if (row.overflowX) failures.push(`PORT-3 ${route} scrolls sideways at 1280 px (projector)`);
    }
    // SRS PORT-3 (Phase 4f): fully usable on a tablet and usable on a phone: no screen scrolls sideways at either.
    for (const [width, height, label] of [[768, 1024, "tablet"], [390, 844, "phone"]]) {
      await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 2, mobile: true });
      for (const route of ROUTES) {
        const row = await visit(role, route, `_${label}`);
        narrow.push(row);
        if (row.overflowX) failures.push(`PORT-3 ${route} scrolls sideways at ${width} px (${label})`);
      }
    }
    await send("Emulation.clearDeviceMetricsOverride");
  }
  if (role === "veterinarian") {
    await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    for (const route of FIELD_SCREENS) {
      const row = await visit(role, route, "_phone");
      visits.push(row);
      if (row.overflowX) failures.push(`PORT-3 ${route} scrolls sideways at 390 px`);
    }
    await send("Emulation.clearDeviceMetricsOverride");
  }
  console.log(`${role}: signed in, landed on ${landing}`);
}
await send("Network.clearBrowserCookies");
await evaluate("localStorage.clear(); sessionStorage.clear(); true");
const signedOut = [];
for (const route of ["/", "/results", "/login", "/signup", "/dashboard", "/transfers", "/settings/users"]) signedOut.push(await visit("signed-out", route));
socket.close();
chrome.kill();
await sleep(1000);
rmSync(PROFILE, { recursive: true, force: true, maxRetries: 5, retryDelay: 500 });

for (const row of [...visits, ...projector, ...narrow]) {
  if (row.exceptions.length) failures.push(`${row.role} ${row.route}: JavaScript exception ${row.exceptions[0]}`);
  for (const error of row.apiErrors) failures.push(`${row.role} ${row.route}: ${error}`);
  if (row.blank) failures.push(`${row.role} ${row.route}: blank page`);
  // USE-13: a floating assistant was missed once because its position was set in the page's own stylesheet.
  if (row.floating.length) failures.push(`${row.role} ${row.route}: floating button ${row.floating[0]}`);
}
for (const row of signedOut.filter((r) => !["/", "/results", "/login", "/signup"].includes(r.route))) {
  if (row.path !== "/login") failures.push(`SEC-1 signed-out visit to ${row.route} was not sent to sign-in`);
}
for (const row of signedOut) {
  if (row.exceptions.length) failures.push(`signed-out ${row.route}: JavaScript exception ${row.exceptions[0]}`);
  if (row.blank) failures.push(`signed-out ${row.route}: blank page`);
}
if (/Google \(Demo\)/i.test(signedOut.find((r) => r.route === "/signup").text ?? "")) {
  failures.push("FR1.23 demonstration Google sign-in on the public sign-up page");
}
const signedOutText = (route) => signedOut.find((r) => r.route === route).text ?? "";
// FR7.33: no percentage on the public page but the first-check rate the server computed (below), and none of the claims it used to make up.
const invented = signedOutText("/").replace(/(\d+\.\d)% of the transfers we checked were pregnant at the first check/, "").match(/\d\s?%|4,400|Grade A|\bconf\b|Hayat|Testimonial|Request Demo|2-min Demo|Learn more|Recipient Matching|Continuous Learning|TabPFN|ResNet18/);
if (invented) failures.push(`FR7.33 landing page shows "${invented[0]}"`);
// FR7.30, FR7.33 (DEC-107 step 4): the public results page shows only rates the server computed, with their counts.
// A plain request with no kept-alive connection: a fetch() socket left open at process.exit() crashes Node on Windows
// ("UV_HANDLE_CLOSING" assertion), which turned a clean run into exit code 127.
const getJson = (url) => new Promise((resolve, reject) => get(url, { agent: false }, (res) => {
  let body = "";
  res.on("data", (chunk) => (body += chunk));
  res.on("end", () => { try { resolve(JSON.parse(body)); } catch (error) { reject(error); } });
}).on("error", reject));
const published = await getJson(`http://127.0.0.1:${API_PORT}/public/results`);
const computed = new Set([published.first_check, ...published.monthly.map((m) => m.first_check),
  ...published.fresh_or_frozen.map((g) => g.first_check)].filter((f) => f.rate_pct != null).map((f) => f.rate_pct.toFixed(1)));
const shownRates = [...signedOutText("/results").matchAll(/(\d+(?:\.\d+)?)%/g)].map((m) => Number(m[1]).toFixed(1));
// The chart's rate axis prints 0%, 25%, 50%, 75% and 100% as ticks: those are scale, not figures.
const notComputed = shownRates.filter((r) => Number(r) % 25 !== 0 && !computed.has(r));
if (notComputed.length) failures.push(`FR7.33 results page shows rates the server did not compute: ${notComputed.join(", ")}`);
const landingRate = signedOutText("/").match(/(\d+\.\d)% of the transfers we checked/)?.[1];
if (landingRate !== published.first_check.rate_pct?.toFixed(1)) failures.push(`FR7.33 the landing page's rate is ${landingRate}, the server computed ${published.first_check.rate_pct?.toFixed(1)}`);
if (!shownRates.includes(published.first_check.rate_pct?.toFixed(1))) failures.push("FR7.30 results page does not show the first-check rate");
if (/Forgot password/i.test(signedOutText("/login"))) failures.push("USE-13 dead Forgot password control");
if (/Terms and Conditions/i.test(signedOutText("/signup"))) failures.push("USE-13 dead Terms and Conditions link");
const planned = (visits.find((v) => v.role === "admin" && v.route === "/dashboard")?.text ?? "").match(/Decision Support/);  // Artificial Insemination (DEC-107 item 2) and Client Orders (step 7) are built
if (planned) failures.push(`USE-13 planned module "${planned[0]}" is offered in the sidebar`);

// SEC-17, DEC-21: a viewer is an outside prospect. They land on /welcome, and every staff screen sends them back.
if (landings.viewer && landings.viewer !== "/welcome") failures.push(`SEC-17 the viewer landed on ${landings.viewer}, not /welcome`);
for (const row of visits.filter((v) => v.role === "viewer" && v.path !== "/welcome")) {
  failures.push(`SEC-17 the viewer stayed on ${row.route} (at ${row.path})`);
}
// DEC-146 (owner, 25 November): the researcher opens no record, no laboratory screen and no estimate.
const RECORD_SCREENS = ROUTES.filter((route) => /^\/(activity|farms|clients|animals|orders|insemination|opu|lab|embryos|recipients|treatments|transfers|pregnancy|quality)(\/|$)|^\/ai\/(pregnancy-prediction|embryo-grading)$|^\/matching$|^\/analytics\/farms$|^\/data\/|^\/messages$|^\/audit$|^\/settings\/users$/.test(route));
for (const route of RECORD_SCREENS) {
  const row = visits.find((v) => v.role === "researcher" && v.route === route);
  if (row && !row.denied) failures.push(`DEC-146 the researcher opened ${route}`);
}
for (const route of LAB_SCREENS) {
  const row = visits.find((v) => v.role === "veterinarian" && v.route === route);
  if (row && !row.denied) failures.push(`DEC-82 the veterinarian opened the lab screen ${route}`);
}
// DEC-161 (owner, 2 December): the farms' and clients' pages and the farm comparison, which names them, are the administrators'.
const FARM_CLIENT_SCREENS = ROUTES.filter((route) => /^\/(farms|clients)(\/|$)|^\/analytics\/farms$/.test(route));
for (const role of ["embryologist", "veterinarian", "researcher"]) for (const route of FARM_CLIENT_SCREENS) {
  const row = visits.find((v) => v.role === role && v.route === route);
  if (row && !row.denied) failures.push(`DEC-161 the ${role} opened ${route}`);
}

const page = (role, route) => visits.find((v) => v.role === role && v.route === route) ?? {};
// FR7.11, FR1.17 (DEC-107 step 12): each staff role has its own home and its own menu, and every entry in the menu
// opens for that role, where it points, with nothing refused (refusals are failed below for every visit).
for (const [role, title] of Object.entries(HOMES)) {
  const home = homes[role];
  if (!home) continue;  // the sign-in failure is reported above
  // Since 4 December the administrator's home is headed with the signed-in user's own name (AdminDashboard.tsx); the
  // server's title stays its heading when the account has no name (Chapter 5, Phase 8).
  const ownName = role === "admin" && home.account ? `${home.account}.` : null;
  if (home.heading !== title && home.heading !== ownName) failures.push(`FR7.11 ${role}'s home is headed "${home.heading}", not "${title}"`);
  if (!home.links.length) failures.push(`FR1.17 ${role} has no menu`);
  for (const link of home.links) {
    const row = page(role, link);
    if (!row.route) failures.push(`FR1.17 ${role}'s menu links to ${link}, which the walkthrough does not visit`);
    else if (row.denied) failures.push(`FR1.17 ${role}'s menu offers ${link}, which refuses them`);
    else if (row.path !== link) failures.push(`FR1.17 ${role}'s menu offers ${link}, which sends them to ${row.path}`);
  }
}
const menuOf = (role) => JSON.stringify(homes[role]?.links ?? []);
// The model's test is on Model performance only (owner, 25 November): no dashboard shows it.
for (const role of Object.keys(HOMES)) if (/Model Discrimination|vs chance/i.test(page(role, "/dashboard").text ?? "")) failures.push(`DEC-146 ${role}'s dashboard shows the model's test`);
const roles = Object.keys(HOMES).filter((role) => homes[role]);
for (const [i, a] of roles.entries()) for (const b of roles.slice(i + 1)) {
  if (menuOf(a) === menuOf(b)) failures.push(`FR7.11 ${a} and ${b} have the same menu`);
}
const vetLab = (homes.veterinarian?.links ?? []).filter((link) => /^\/(lab|embryos|quality)(\/|$)/.test(link));
if (vetLab.length) failures.push(`DEC-82 the veterinarian's menu offers lab screens: ${vetLab.join(", ")}`);
const facts = {
  viewerStaffWithData: STAFF_SCREENS_WITH_DATA.filter((route) => {
    const row = page("viewer", route);
    return row.path === route && !row.denied && !row.blank;
  }),
  apiErrors: visits.flatMap((v) => v.apiErrors),
};
const refusals = visits.flatMap((v) => v.apiRefusals.map((r) => `${v.role} ${v.route}: ${r}`));
// A screen open to a role asks only for what that role may read (PLAN 2.1); a refusal would show it an error panel.
for (const refusal of refusals) failures.push(`request refused: ${refusal}`);
const gaps = Object.entries(KNOWN_GAPS).map(([name, gap]) => ({ name, plan: gap.plan, closed: gap.check(facts) }));
const closed = gaps.filter((g) => g.closed);

const lines = [
  `# Screen walkthrough — ${new Date().toISOString().slice(0, 16).replace("T", " ")}`, "",
  `${visits.length} screen visits as ${ROLES.length} roles, plus ${projector.length} at a projector's 1280 x 720, ${narrow.length} at a tablet's 768 and a phone's 390 px wide, and ${signedOut.length} signed out. Screenshots: e2e/out/screens/.`, "",
  `## Unexpected failures (${failures.length})`, "", ...(failures.length ? failures.map((f) => `- ${f}`) : ["- none"]), "",
  "## Known gaps", "", "| Gap | PLAN step | State |", "|---|---|---|",
  ...gaps.map((g) => `| ${g.name} | ${g.plan} | ${g.closed ? "**closed: remove it from KNOWN_GAPS and update STATUS**" : "still open"} |`),
  "", `Viewer screens showing staff data: ${facts.viewerStaffWithData.join(", ") || "none"}`, "",
  "## Requests the server refused", "",
  "A screen that asks for what the role may not read shows an error where it should show nothing.", "",
  ...(refusals.length ? refusals.map((r) => `- ${r}`) : ["- none"]), "",
];
writeFileSync(join(OUT, "report.md"), lines.join("\n"));
writeFileSync(join(OUT, "report.json"), JSON.stringify({ visits, signedOut, failures, gaps, facts, homes }, null, 1));
console.log(lines.join("\n"));
process.exit(failures.length || closed.length ? 1 : 0);
