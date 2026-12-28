// User journeys: one person's work from start to finish, in a real browser, as each role (docs/CHECKING.md).
// Drives headless Chrome over the DevTools protocol (Node 22+, no extra packages), like walkthrough.mjs.
//
//   node e2e/journeys.mjs            (npm run e2e:journeys)
//
// Runs only against the QA copy of the database (it refuses another), and creates the QA accounts it needs.
// Records that are not the subject of a journey (a fresh recipient, the lab's embryo) are made through the API first.
// Exit code 0 when every step passes. The report and screenshots go to e2e/out/journeys/.
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const OUT = join(import.meta.dirname, "out", "journeys");
const APP = process.env.OVULITE_E2E_APP ?? "http://localhost:5174";
const API = `http://127.0.0.1:${process.env.OVULITE_E2E_API_PORT ?? "8000"}`;
// The address the app itself calls: its sign-in cookie belongs to this host (PLAN step 2.5).
const BROWSER_API = API.replace("127.0.0.1", "localhost");
const CHROME = process.env.CHROME_PATH ?? ["C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe", "/usr/bin/google-chrome", "/usr/bin/chromium"]
  .find((path) => existsSync(path));
const ADMIN_PASSWORD = process.env.OVULITE_E2E_ADMIN_PASSWORD ?? "ovulite2026";
const PASSWORD = "QaStrongPass2026!";
const MARKER = "qa_e2e_marker";
const DAY = 86400000;
const iso = (offsetDays = 0) => new Date(Date.now() + offsetDays * DAY).toISOString().slice(0, 10);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const uniqueEt = () => 8_000_000 + Math.floor(Math.random() * 900_000);

const results = [];
// Steps that could not run here, and why (reported at the end).
const notRun = [];
let journey = "";
const check = (name, ok, detail = "") => {
  results.push({ journey, name, ok: Boolean(ok), detail: String(detail ?? "") });
  console.log(`${ok ? "PASS" : "FAIL"} [${journey}] ${name}${detail && !ok ? ` (${detail})` : ""}`);
};

// ── API helpers (set-up and confirmation only) ────────────────────────────
async function login(username, password) {
  const response = await fetch(`${API}/auth/login`, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ username, password }) });
  return response.ok ? (await response.json()).access_token : null;
}
const adminToken = await login("admin", ADMIN_PASSWORD);
if (!adminToken) throw new Error(`Could not sign in as admin at ${API}. Is the backend running on the QA copy?`);
const admin = { Authorization: `Bearer ${adminToken}`, "Content-Type": "application/json" };
const api = async (method, path, body, headers = admin) => {
  let response = await fetch(`${API}${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  // The idle-session steps shorten a session to 7 minutes, less than the whole run takes: the administrator signs in again.
  if (response.status === 401 && headers === admin) {
    admin.Authorization = `Bearer ${await login("admin", ADMIN_PASSWORD)}`;
    response = await fetch(`${API}${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  }
  const text = await response.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  return { status: response.status, data };
};

// Safety: write only to the QA copy, which holds the marker account make_qa_db.py adds.
const users = await api("GET", `/admin/users?search=${MARKER}&page_size=100`);
if (!(users.data?.items ?? []).some((u) => u.username === MARKER)) {
  throw new Error(`The backend at ${API} does not use the QA copy (no ${MARKER} account). Run backend/tests/e2e/make_qa_db.py `
    + "and point the backend at ovulite_qa (scripts/start-qa-app.ps1 does both). Nothing was written.");
}
// The QA accounts, made the way an administrator and a prospect would.
for (const [username, role] of [["qa_lab", "embryologist"], ["qa_vet", "veterinarian"], ["qa_research", "researcher"]]) {
  if (!(await login(username, PASSWORD))) {
    await api("POST", "/admin/users", { username, password: PASSWORD, role, email: `${username}@ovulite-qa.org`, full_name: username });
  }
}
if (!(await login("qa_viewer", PASSWORD))) {
  const signedUp = await api("POST", "/auth/register", { username: "qa_viewer", password: PASSWORD,
    email: "qa_viewer@ovulite-qa.org", full_name: "QA Viewer",
    signup_reason: "QA: a prospective client's account for the journeys" }, { "Content-Type": "application/json" });
  if (signedUp.data?.user_id) await api("POST", `/admin/users/${signedUp.data.user_id}/approve`);
}

// ── Browser helpers ────────────────────────────────────────────────────────
if (!CHROME) throw new Error("No Chrome or Edge found; set CHROME_PATH");
rmSync(OUT, { recursive: true, force: true });
mkdirSync(OUT, { recursive: true });
// The profile stays inside the project (DEC-93); the dev server ignores e2e/out/ (vite.config.ts).
const profile = mkdtempSync(join(OUT, "profile-"));
// OVULITE_E2E_OFFLINE=1: the browser reaches no other site, as with the Wi-Fi off (DEC-159); every name but this machine's is not found.
const OFFLINE = process.env.OVULITE_E2E_OFFLINE === "1" ? ["--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE localhost , EXCLUDE 127.0.0.1", "--no-proxy-server"] : [];
const chrome = spawn(CHROME, ["--remote-debugging-port=9337", "--headless=new", `--user-data-dir=${profile}`,
  "--window-size=1366,1800", "--no-first-run", "--no-default-browser-check", ...OFFLINE, "about:blank"], { stdio: "ignore" });
if (OFFLINE.length) console.log("Offline: the browser reaches no site but this machine.");
let targets = [];
for (let i = 0; i < 60 && !targets.some((t) => t.type === "page"); i++) {
  try { targets = await (await fetch("http://127.0.0.1:9337/json/list")).json(); } catch { await sleep(300); }
}
const ws = new WebSocket(targets.find((t) => t.type === "page").webSocketDebuggerUrl);
await new Promise((resolve) => ws.addEventListener("open", resolve));
let seq = 0;
const pending = new Map();
const refused = [];
const listeners = [];
const dialogs = [];
const promptAnswers = [];
ws.addEventListener("message", (event) => {
  const message = JSON.parse(event.data);
  if (message.id && pending.has(message.id)) { pending.get(message.id)(message); pending.delete(message.id); }
  if (message.method === "Network.responseReceived") {
    const { url, status } = message.params.response;
    if (url.startsWith(API.replace("127.0.0.1", "localhost")) || url.startsWith(API)) {
      if (status >= 400) refused.push(`${status} ${new URL(url).pathname}`);
    }
  }
  // A dialog the page did not expect would stall the run: it is accepted and listed in the report (SRS USE-12's
  // question before leaving a form is answered by the page's own window.confirm in the step that checks it).
  if (message.method === "Page.javascriptDialogOpening") {
    dialogs.push(`${message.params.type}: ${message.params.message.slice(0, 80)}`);
    // A window.prompt is answered with the next of promptAnswers (an approval's note, FR1.18), or left empty.
    const answer = message.params.type === "prompt" ? { promptText: promptAnswers.shift() ?? "" } : {};
    ws.send(JSON.stringify({ id: ++seq, method: "Page.handleJavaScriptDialog", params: { accept: true, ...answer } }));
  }
  for (const listener of listeners) listener(message);
});
const send = (method, params = {}) => new Promise((resolve) => { const id = ++seq; pending.set(id, resolve); ws.send(JSON.stringify({ id, method, params })); });
const evaluate = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result?.result?.value;
const text = () => evaluate("document.body ? document.body.innerText : ''");
const path = () => evaluate("location.pathname");
const until = async (test, ms = 20000) => { for (let waited = 0; waited < ms; waited += 400) { if (await test()) return true; await sleep(400); } return false; };
const waitText = (pattern, ms) => until(async () => pattern.test(await text()), ms);
// SRS PER-6 (Phase 2 step 32): hold one request at the network, run the step that sends it, and read the page while
// the request waits (an operation that can take a second or more says it is running), then let it go on.
const progressWhileHeld = async (urlPattern, start) => {
  let held = null;
  const onPaused = (m) => {
    if (m.method !== "Fetch.requestPaused") return;
    if (m.params.request.method === "OPTIONS" || held) {
      ws.send(JSON.stringify({ id: ++seq, method: "Fetch.continueRequest", params: { requestId: m.params.requestId } }));
    } else held = m.params.requestId;
  };
  listeners.push(onPaused);
  await send("Fetch.enable", { patterns: [{ urlPattern, requestStage: "Request" }] });
  await start();
  await until(async () => held !== null, 15000);
  await sleep(300);
  const shown = await evaluate("document.querySelector('[data-progress]')?.innerText ?? ''");
  if (held) await send("Fetch.continueRequest", { requestId: held });
  await send("Fetch.disable");
  listeners.splice(listeners.indexOf(onPaused), 1);
  return shown;
};
const shot = async (name) => {
  const capture = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true });
  writeFileSync(join(OUT, `${name}.png`), Buffer.from(capture.result.data, "base64"));
};
const open = async (route, readyPattern) => {
  await send("Page.navigate", { url: `${APP}${route}` });
  if (readyPattern) await waitText(readyPattern); else await sleep(2500);
};
const setValue = (selector, value) => evaluate(`(() => { const el = ${selector};
  if (!el) return false;
  const proto = el.tagName === 'SELECT' ? HTMLSelectElement.prototype
    : el.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(proto, 'value').set.call(el, ${JSON.stringify(String(value))});
  el.dispatchEvent(new Event(el.tagName === 'SELECT' ? 'change' : 'input', { bubbles: true }));
  el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()`);
const byId = (id) => `document.getElementById(${JSON.stringify(id)})`;
// Chooses an option once the select offers it (a list read from the server arrives after the page).
const chooseWhenOffered = async (id, value, ms = 15000) => {
  await until(async () => await evaluate(`!!document.querySelector(${JSON.stringify(`#${id} option[value="${value}"]`)})`), ms);
  return setValue(byId(id), value);
};
const clickButton = (pattern) => evaluate(`(() => { const b = [...document.querySelectorAll('button, a')].find(x => ${pattern}.test(x.textContent));
  if (!b) return false; b.click(); return true; })()`);
for (const domain of ["Page.enable", "Runtime.enable", "Network.enable"]) await send(domain);
// Downloads go to this run's own folder (e2e/out/journeys), never to the user's Downloads: an export holds the
// programme's records. e2e/out is ignored by git and not watched by the dev server.
const DOWNLOADS = join(OUT, "downloads");
mkdirSync(DOWNLOADS, { recursive: true });
await send("Page.setDownloadBehavior", { behavior: "allow", downloadPath: DOWNLOADS });

// Ends the browser's session the hard way: its cookie (the refresh token, PLAN step 2.5) and its storage.
async function forgetSession() {
  await send("Network.clearBrowserCookies");
  await evaluate("localStorage.clear(); sessionStorage.clear(); true");
}

async function signIn(username, password) {
  await send("Page.navigate", { url: `${APP}/login` });
  await until(async () => await evaluate("!!document.getElementById('email')"));
  await forgetSession();
  await send("Page.navigate", { url: `${APP}/login` });
  await until(async () => await evaluate("!!document.getElementById('email')"));
  await setValue(byId("email"), username);
  await setValue(byId("password"), password);
  await evaluate("document.getElementById('loginBtn').click(); true");
  await until(async () => (await path()) !== "/login");
  await sleep(1200);
  return path();
}

// ── Set-up for the veterinarian's journey ─────────────────────────────────
const labToken = await login("qa_lab", PASSWORD);
const lab = { Authorization: `Bearer ${labToken}`, "Content-Type": "application/json" };
const embryo = await api("POST", "/embryos/", {"origin": "Brought in",  stage: 7, grade: 1, fresh_or_frozen: "Fresh", status: "Transferable" }, lab);
const recipient = await api("POST", "/recipients/", { tag_id: `JOURNEY-${uniqueEt()}` });
let etNumber = uniqueEt();  // DEC-178: the server gives a new transfer its number; read back after the save
const transferDate = iso(-30);
// Another transfer, saved today and awaiting its first check: this month's figures are still incomplete (FR7.22).
const waiting = await api("POST", "/recipients/", { tag_id: `JOURNEY-WAIT-${uniqueEt()}` });
const awaiting = await api("POST", "/transfers/", { et_number: uniqueEt(), et_date: iso(0), recipient_id: waiting.data.recipient_id });
const modelInfo = await api("GET", "/predict/model-info");
const modelInstalled = modelInfo.status === 200;


// Each role's home and menu (SRS FR7.11, FR1.17; DEC-107 step 12): the sidebar's entries, and one figure's card.
// A menu entry's name, without the count some entries carry since 4 December ("Review flags" and its open count).
const menuLabels = () => evaluate(`[...document.querySelectorAll('nav[aria-label="Main"] a')].map((a) => a.textContent.trim().replace(/\\s*\\d+$/, ""))`);
const homeCard = (key) => evaluate(`document.querySelector('[data-home="${key}"]')?.closest('a')?.innerText ?? ''`);
// The viewers' messages waiting: the home figure the bell shows (the dashboard's tile went with "Pipeline and activity",
// CHANGES_WANTED #8, DEC-167).
const messagesFigure = async () => (await api("GET", "/dashboard/home")).data?.items?.find((i) => i.key === "messages_waiting")?.value ?? null;
const homeOf = async (username, password) => {
  const token = await login(username, password);
  return (await api("GET", "/dashboard/home", undefined, { Authorization: `Bearer ${token}` })).data;
};
const figure = (home, key) => home?.items?.find((i) => i.key === key);

// ── 1. The embryologist ───────────────────────────────────────────────────
journey = "Embryologist";
check("signs in and lands on the dashboard", (await signIn("qa_lab", PASSWORD)) === "/dashboard");
await open("/dashboard", /Today in the laboratory/);
const labMenu = await menuLabels();
check("the home is today in the laboratory, with the lab's own menu, client orders to read and nothing of the field's or the administrator's (FR7.11, FR1.17, FR2.58)",
  /Today in the laboratory/.test(await text()) && ["Embryos", "Grading", "Lab quality"].every((l) => labMenu.includes(l))
  && labMenu.includes("Client orders") && !labMenu.some((l) => /Synchronization|Frozen bank|Users|Audit/.test(l)), labMenu.join(" | "));
// Quality control (SRS FR7.27, Phase 7f): an embryologist reads it, without the comparison of people.
await open("/quality", /What needs an answer/);
await evaluate("document.querySelector('[data-qc=details]') && (document.querySelector('[data-qc=details]').open = true); true");
check("reads quality control without any comparison of people (FR7.27, FR8.4)",
  await waitText(/Operators are compared for administrators only/, 15000)
  && !(await evaluate("!!document.querySelector('[data-technicians]')")));
// The embryo grader, option A (SRS FR6.4, FR6.5, FR6.10; DEC-107 step 14): poor or usable, with its own recorded test.
const GRADE_IMAGE = join(import.meta.dirname, "..", "..", "docs", "Blastocystimages", "Blastocyst images", "blq3.jpg");
const graderInfo = (await api("GET", "/grade/model-info", undefined, lab)).data;
if (existsSync(GRADE_IMAGE) && graderInfo?.trained) {
  const gradedEmbryo = await api("POST", "/embryos/", {"origin": "Brought in",  stage: 7, grade: 2, fresh_or_frozen: "Fresh", status: "In Culture" }, lab);
  await open("/ai/embryo-grading", /About this grader/);
  const e = graderInfo.evaluation;
  const about = () => evaluate(`document.querySelector('[data-grader="about"]')?.innerText ?? ''`);
  await until(async () => (await about()) !== "", 10000);
  check("before grading, the page says what the grader was trained and tested on, from its own record (FR6.10, AIG-2)",
    (await about()).includes(`${e.tested_correct} right`) && /Bos indicus/.test(await about())
    && /still for the vet team to confirm/.test(await about()), (await about()).slice(0, 300));
  const { root } = (await send("DOM.getDocument")).result;
  const input = (await send("DOM.querySelector", { nodeId: root.nodeId, selector: "#grade-image" })).result;
  await send("DOM.setFileInputFiles", { nodeId: input.nodeId, files: [GRADE_IMAGE] });
  await chooseWhenOffered("embryo-id", gradedEmbryo.data?.embryo_id);
  await until(async () => await evaluate(`!${byId("gradeBtn")}.disabled`), 10000);
  const gradingProgress = await progressWhileHeld("*/grade/embryo", () => evaluate(`${byId("gradeBtn")}.click(); true`));
  check("while the image is graded the page says so (PER-6)", /Uploading the image|Measuring the image and grading it/.test(gradingProgress), gradingProgress);
  const shown = async () => evaluate(`document.querySelector('[data-grader="answer"]')?.dataset.answer ?? ''`);
  await until(async () => (await shown()) !== "" && await evaluate(`!!document.querySelector('[data-grader="comparison"]')`), 30000);
  const form = new FormData();
  form.append("image", new Blob([readFileSync(GRADE_IMAGE)], { type: "image/jpeg" }), "blq3.jpg");
  const direct = await (await fetch(`${API}/grade/embryo`, { method: "POST", headers: { Authorization: lab.Authorization }, body: form })).json();
  check("grades the image poor or usable as the server does, and keeps it beside the embryo's own grade (FR6.4, FR6.5)",
    (await shown()) === direct.answer
    && /Embryologist's grade\s*2/i.test(await evaluate(`document.querySelector('[data-grader="comparison"]')?.innerText ?? ''`))
    && (await api("GET", `/embryos/${gradedEmbryo.data?.embryo_id}`, undefined, lab)).data?.grade === 2,
    `screen ${await shown()}, server ${direct.answer}`);
  // SRS FR6.9 (Phase 2 step 28): the answer was kept once, with the model's version, the image, who and when; the
  // direct request above, with no embryo named, was kept too.
  const keptNote = await evaluate(`document.querySelector('[data-grader="kept"]')?.innerText ?? ''`);
  const keptRows = (await api("GET", `/grade/embryo/${gradedEmbryo.data?.embryo_id}/assessments`, undefined, lab)).data?.ai_assessments ?? [];
  check("every grading result is kept with its model version, its image, the user and the time (FR6.9)",
    keptRows.length === 1 && keptRows[0].image_id && keptRows[0].assessed_by_name === "qa_lab" && keptRows[0].assessed_at
      && keptRows[0].model_version === direct.model_version
      && new RegExp(`Kept as assessment #${keptRows[0].assessment_id} on embryo .*image #${keptRows[0].image_id}.*by qa_lab`).test(keptNote)
      && direct.assessment_id > 0 && direct.embryo_id === null && direct.image_id > 0 && direct.assessed_by === "qa_lab",
    `${keptNote.slice(0, 200)} | ${JSON.stringify(keptRows[0] ?? {}).slice(0, 160)}`);
  await shot("1b_embryologist_grading");
  // The models (Phase 7g, DEC-145): the upload confirmed, the regions behind the answer, the same file for another embryo.
  check("the page confirms the image was uploaded and kept (FR6.11)",
    /Uploaded and kept/.test(await evaluate(`document.querySelector('[data-upload]')?.innerText ?? ''`)));
  await clickButton("/Show the regions behind the answer/");
  check("shows the regions behind the answer, from the model that gave it (FR6.7)",
    await until(async () => /covered in turn|no region is marked/.test(await evaluate(`document.querySelector('[data-grader="heatmap"]')?.innerText ?? ''`)), 60000)
    && await evaluate(`!!document.querySelector('img[alt="Embryo with the regions behind the answer"]')`),
    await evaluate(`document.querySelector('[data-grader="heatmap"]')?.innerText ?? document.querySelector('[role="alert"]')?.innerText ?? ''`));
  await shot("1c_embryologist_heatmap");
  await clickButton("/Hide the regions behind the answer/");
  check("and hides them again (FR6.7)", await until(async () => await evaluate(`!document.querySelector('[data-grader="heatmap"]')`), 5000));
  const twinEmbryo = await api("POST", "/embryos/", { origin: "Brought in", stage: 7, grade: 2, fresh_or_frozen: "Fresh", status: "In Culture" }, lab);
  // The grader's list is read when the page opens; an embryo made since is found by its code (DEC-188).
  await setValue(byId("embryo-find"), twinEmbryo.data?.code);
  await chooseWhenOffered("embryo-id", twinEmbryo.data?.embryo_id);
  await setValue(`document.querySelector('select[aria-label="Embryo day"]')`, "7");
  await setValue(`document.querySelector('select[aria-label="Your grade"]')`, "2");
  await evaluate(`${byId("gradeBtn")}.click(); true`);
  const graderWarning = () => evaluate(`document.querySelector('[data-grader="warning"]')?.innerText ?? ''`);
  check("the same image file for another embryo is warned about, naming the first (FR6.17)",
    await until(async () => (await graderWarning()).includes(`embryo ${gradedEmbryo.data?.code}`), 30000), await graderWarning());
  const keptDetails = ((await api("GET", `/grade/embryo/${twinEmbryo.data?.embryo_id}/assessments`, undefined, lab)).data?.ai_assessments ?? []).length;
  check("the details entered with the image are sent and the answer is kept on that embryo (FR6.6)", keptDetails === 1, keptDetails);
  check("the page says how often the grader and the embryologist agree (FR6.18)",
    await until(async () => /Agreement in all: \d+ of \d+/.test(await evaluate(`document.querySelector('[data-grader-agreement]')?.innerText ?? ''`)), 15000),
    (await evaluate(`document.querySelector('[data-grader-agreement]')?.innerText ?? ''`)).slice(0, 160));
  // Outside what the grader can assess (SRS FR6.16): a degenerated embryo is not offered on the screen (DEC-170), and
  // the server refuses it with its sentence, never an answer.
  const deadEmbryo = await api("POST", "/embryos/", {"origin": "Brought in",  stage: 7, fresh_or_frozen: "Fresh", status: "Discarded", discarded_reason: "Degenerated" }, lab);
  await setValue(byId("embryo-find"), deadEmbryo.data?.code);
  const notOffered = await until(async () => /No embryo the grader can assess matches/.test(await text()), 15000)
    && !(await evaluate(`!!document.querySelector('#embryo-id option[value="${deadEmbryo.data?.embryo_id}"]')`));
  const deadForm = new FormData();
  deadForm.append("image", new Blob([readFileSync(GRADE_IMAGE)], { type: "image/jpeg" }), "blq3.jpg");
  deadForm.append("embryo_id", String(deadEmbryo.data?.embryo_id));
  const deadAnswer = await fetch(`${API}/grade/embryo`, { method: "POST", headers: { Authorization: lab.Authorization }, body: deadForm });
  const deadBody = await deadAnswer.json().catch(() => ({}));
  const deadAssessments = (await api("GET", `/grade/embryo/${deadEmbryo.data?.embryo_id}/assessments`, undefined, lab)).data;
  check("a degenerated embryo is outside what the model can assess: not offered, refused with its sentence, none kept (FR6.16)",
    notOffered && deadAnswer.status === 422 && /recorded as discarded \(Degenerated\)/.test(JSON.stringify(deadBody))
    && (deadAssessments?.ai_assessments ?? [null]).length === 0, `offered ${!notOffered}, ${deadAnswer.status} ${JSON.stringify(deadBody).slice(0, 200)}`);
  await setValue(byId("embryo-find"), "");
  // That refusal was asked for; every other request of the laboratory's screens must still pass.
  for (let i = refused.length - 1; i >= 0; i--) if (/^422 \/grade\/embryo$/.test(refused[i])) refused.splice(i, 1);
  await open(`/embryos/${gradedEmbryo.data?.embryo_id}`, /Describe this embryo/);
  await clickButton("/Describe this embryo/");
  const description = () => evaluate(`document.querySelector('[data-embryo-description]')?.innerText ?? ''`);
  check("describes the embryo from its records, the AI part labelled and what is missing said (FR6.20)",
    await until(async () => /The grader answered/.test(await description()), 15000)
    && /AI grade \(decision support\)/.test(await description()) && /Not recorded for this embryo/.test(await description()), (await description()).slice(0, 300));
} else {
  notRun.push(`Embryo grading: ${existsSync(GRADE_IMAGE) ? "no grader installed" : "the Rocha images are not unpacked"} here`);
}
check("records the embryo the veterinarian will choose (through the API, set-up)", embryo.status === 201, embryo.status);
await open("/lab", /Laboratory|IVF|OPU/);
check("opens the laboratory with no request refused", refused.length === 0, refused.join(", "));
await shot("1_embryologist_lab");
// Pooled OPU sessions (migration 021, DEC-94): two donors' oocytes collected together, listed with both tags.
await open("/opu", /OPU|Sessions/);
check("lists the workbook's pooled OPU sessions with both donors (FR3.12)", await waitText(/\+ [^\n]*\(pooled\)/, 15000));
let pooledSession = null;
for (let page = 1; !pooledSession && page <= 10; page++) {
  const listed = (await api("GET", `/opu-sessions/?page=${page}&page_size=100`)).data;
  pooledSession = listed?.items?.find((s) => s.pooled) ?? null;
  if (!listed || page >= listed.pages) break;
}
// The label is styled in capitals, and innerText reports it so.
await open(`/opu/${pooledSession?.opu_id}`, /Donors \(pooled\)/i);
const pooledPage = await text();
check("a pooled session's page names each of its donors (FR3.12)",
  /Donors \(pooled\)/i.test(pooledPage) && (pooledSession?.donors ?? []).every((d) => pooledPage.includes(d.tag_id)), pooledSession?.opu_id);
// One way to edit OPU and IVF records (DEC-187): the laboratory's page keeps its IVF batches only; an OPU session is
// recorded, corrected and voided on its own page by the veterinarians and administrators (DEC-178), checked below.
await open("/lab/manage", /IVF Batches/);
check("the laboratory's record page holds IVF batches only, and sends OPU sessions to their own page (DEC-187, DEC-178)",
  await evaluate(`!/New OPU Session|Edit OPU Session/.test(document.body.innerText) && !document.querySelector('[role="tab"]') && !!document.querySelector('main a[href="/opu"]')`));

// The frozen embryo bank (SRS FR3.16–FR3.21, DEC-107 step 9): straw positions added, a client's frozen embryo recorded,
// placed and moved, and its storage end brought forward so it is listed among those ending soon.
const bankTank = `QA${uniqueEt()}`;
const bankDay = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const bankLabel = (straw) => `Tank ${bankTank} · Canister A · Cane 1 · Straw ${straw}`;
await open("/embryos/bank", /Embryo Bank/);
await clickButton("/Add storage places/");
await until(async () => await evaluate(`!!${byId("place_tank")}`), 5000);
// DEC-179: a new tank, its first canister (A) and cane (1) are chosen as new; the server numbers the positions.
await setValue(byId("place_tank"), "__new__");
await until(async () => await evaluate(`!!${byId("place_new_tank")}`), 5000);
await setValue(byId("place_new_tank"), bankTank);
await until(async () => await evaluate(`!${byId("place_canister")}.disabled`), 5000);
await setValue(byId("place_canister"), "__new__");
await until(async () => await evaluate(`!${byId("place_cane")}.disabled`), 5000);
await setValue(byId("place_cane"), "__new__");
await until(async () => await evaluate(`!${byId("place_count")}.disabled`), 5000);
await setValue(byId("place_count"), "3");
await clickButton("/^Add the places$/");
check("adds three straw positions to the bank's list (FR3.16)",
  await waitText(new RegExp(`3 places added: ${bankTank} · canister A · cane 1, positions 1 to 3\\.`), 15000));
await clickButton("/Record a frozen embryo/");
await until(async () => await evaluate(`[...(${byId("frz_owner")}?.options ?? [])].length > 1`));
// SRS FR3.5 (Phase 4d): where it came from is chosen, never assumed; brought in, it has no IVF batch.
await setValue(byId("frz_origin"), "Brought in");
await until(async () => await evaluate(`!!${byId("frz_origin_note")}`), 5000);
await setValue(byId("frz_origin_note"), "A client's embryo from another laboratory");
await setValue(byId("frz_method"), "Vitrification");
await setValue(byId("frz_straw"), `S-${bankTank}`);
await setValue(byId("frz_owner"), await evaluate(`[...${byId("frz_owner")}.options].find((o) => o.value)?.value ?? ''`));
await clickButton("/^Record the frozen embryo$/");
const bankEmbryoId = (await until(async () => /embryo=\d+/.test(await evaluate("location.search")), 15000))
  ? Number((await evaluate("location.search")).match(/embryo=(\d+)/)[1]) : null;
const twoYears = `${Number(bankDay.slice(0, 4)) + 2}${bankDay.slice(4)}`;
const bankEmbryo = bankEmbryoId != null ? (await api("GET", `/embryos/${bankEmbryoId}`, undefined, lab)).data : null;
const bankCode = bankEmbryo?.code;  // the bank names an embryo by its code (DEC-188)
check("records a client's frozen embryo, kept 2 years from its freezing unless set otherwise (FR3.17, FR3.18)",
  bankEmbryoId != null && bankEmbryo?.storage_end_date === twoYears && /^EM-\d{4}-\d{4}$/.test(bankCode ?? ""), bankEmbryoId);
await until(async () => await evaluate(`[...(${byId("bank_place")}?.options ?? [])].some((o) => o.text === ${JSON.stringify(bankLabel(1))})`));
await setValue(byId("bank_place"), await evaluate(`[...${byId("bank_place")}.options].find((o) => o.text === ${JSON.stringify(bankLabel(1))})?.value ?? ''`));
await clickButton("/^Place it$/");
const mapCell = (straw) => evaluate(`document.querySelector('[data-place=${JSON.stringify(JSON.stringify(bankLabel(straw))).slice(1, -1)}]')?.textContent ?? ''`);
check("places it in a straw: the move is recorded and the map shows it there (FR3.16, FR3.19)",
  await until(async () => (await mapCell(1)).includes(bankCode) && /placed at Tank/.test(await text()), 15000), await mapCell(1));
await until(async () => await evaluate(`[...(${byId("bank_place")}?.options ?? [])].some((o) => o.text === ${JSON.stringify(bankLabel(2))})`));
await setValue(byId("bank_place"), await evaluate(`[...${byId("bank_place")}.options].find((o) => o.text === ${JSON.stringify(bankLabel(2))})?.value ?? ''`));
await clickButton("/^Record the move$/");
check("moves it to another straw, kept as from and to; the first straw is free again (FR3.19)",
  await until(async () => (await mapCell(2)).includes(bankCode) && /free/.test(await mapCell(1))
    && new RegExp(`from ${bankLabel(1)} to ${bankLabel(2)}`).test(await text()), 15000), await mapCell(2));
// Bringing the storage end forward changes a recorded date: the page asks why (a correction, FR2.46).
const soon = new Date(Date.parse(bankDay) + 10 * DAY).toISOString().slice(0, 10);
await evaluate(`window.prompt = () => "the client asked to collect it sooner"; true`);
await setValue(byId("bank_end"), soon);
await clickButton("/^Save owner and storage$/");
const endingList = () => evaluate(`document.querySelector('[aria-label="Storage ending"]')?.textContent ?? ''`);
check("brings its storage end forward (asked why) and it is listed among those ending within 60 days (FR3.21)",
  await until(async () => new RegExp(`${bankCode}[\\s\\S]*in 10 days`).test(await endingList()), 15000), await endingList());
await shot("1b_embryologist_bank");
// Fresh embryos by hand (SRS FR3.4, BR3.4; DEC-107 step 16): the lab enters each embryo's stage, grade and status on
// its IVF batch; the server gives every one the batch's OPU session, donor, sire and OPU date. The session and batch
// are made through the API (set-up); donor 1 and the first sire are imported records.
const freshSire = (await api("GET", "/sires/?page_size=1", undefined, lab)).data?.items?.[0];
const freshOpu = await api("POST", "/opu-sessions/", { donor_id: 1, opu_date: iso(-9) }, admin);  // DEC-178: the OPU is recorded by the vet or an administrator
// An IVF batch follows its IVM batch (the server refuses one without it).
const freshIvm = await api("POST", `/lab/opu-sessions/${freshOpu.data?.opu_id}/ivm-batches`, { ivm_date: iso(-9) }, lab);
const freshBatch = await api("POST", "/ivf-batches/", { opu_id: freshOpu.data?.opu_id, ivm_batch_id: freshIvm.data?.ivm_batch_id,
  sire_id: freshSire?.sire_id, ivf_date: iso(-8), semen_type: "Sexed", sorted_sex: "Female" }, lab);
check("sets up an OPU session, its IVM batch and an IVF batch (through the API)",
  freshOpu.status === 201 && freshIvm.status === 201 && freshBatch.status === 201, `${freshOpu.status} ${freshIvm.status} ${freshBatch.status}`);
await open(`/lab/batches/${freshBatch.data?.ivf_batch_id}`, /Record fresh embryos/);
check("the batch's page names its semen and the sex it was sorted to (FR3.3)", await waitText(/Sexed · sorted to female/, 10000));
const lineageLine = () => evaluate(`document.querySelector('[data-lineage]')?.textContent ?? ''`);
check("the batch's page shows the lineage its embryos will take, not a field to type it (FR3.4)",
  Boolean(freshBatch.data?.opu_donor_tag && freshBatch.data?.sire_name) && await until(async () =>
    (await lineageLine()).includes(`donor ${freshBatch.data.opu_donor_tag}`) && (await lineageLine()).includes(`sire ${freshBatch.data.sire_name}`), 10000),
  await lineageLine());
const rowField = (n, field) => `document.querySelectorAll('[data-field="${field}"]')[${n}]`;
// The Must gaps, step 20a: nothing is chosen for the embryologist, and a row without its stage and grade is not sent.
check("the fresh-embryo form starts with no stage and no grade, and is not sent without them (step 20a)",
  await evaluate(`${rowField(0, "stage")}.value === '' && ${rowField(0, "grade")}.value === ''
    && document.querySelector('form[aria-label="Record fresh embryos"]').checkValidity() === false`));
await setValue(rowField(0, "stage"), 7);
await setValue(rowField(0, "grade"), 1);
await setValue(rowField(0, "status"), "Transferable");
await clickButton("/^Add another embryo$/");
await until(async () => await evaluate(`document.querySelectorAll('[data-field="stage"]').length === 2`), 5000);
check("an added row starts empty too, not as a copy of the row above (step 20a)",
  await evaluate(`${rowField(1, "stage")}.value === '' && ${rowField(1, "grade")}.value === ''`));
await setValue(rowField(1, "stage"), 6);
await setValue(rowField(1, "grade"), "none");
check("quality is graded 1 to 3 on the form; a degenerated embryo is not graded (FR3.4, DEC-155)",
  (await evaluate(`[...${rowField(1, "grade")}.options].map((o) => o.value).join(",")`)) === ",none,1,2,3");
await setValue(rowField(1, "status"), "Discarded");
await until(async () => await evaluate(`!!${rowField(0, "reason")}`), 5000);
await setValue(rowField(0, "reason"), "degenerated on day 7");
const embryoTotal = async () => (await api("GET", "/embryos/?page_size=1", undefined, lab)).data?.total;
const embryosBefore = await embryoTotal();
const embryoPosts = [];
const watchEmbryoPosts = (m) => {
  // The POST's answers only (201), not the CORS preflights (200) the browser sends before them.
  if (m.method === "Network.responseReceived" && /\/lab\/ivf-batches\/\d+\/embryos$/.test(m.params.response.url)
      && m.params.response.status === 201) {
    const h = m.params.response.headers ?? {};
    embryoPosts.push(h["idempotent-replayed"] ?? h["Idempotent-Replayed"] ?? "");
  }
};
listeners.push(watchEmbryoPosts);
// SRS REL-9 (Phase 2 step 31): the form sent twice at once, as a double press does before the button greys out (the
// button's own disabled state would hide the second press, so the form is submitted twice directly): two requests go,
// and the two embryos are recorded once, not twice.
await evaluate(`(() => { const f = document.querySelector('form[aria-label="Record fresh embryos"]'); f.requestSubmit(); f.requestSubmit(); return true; })()`);
check("records the two embryos from the form (FR3.4)", await waitText(/2 embryos recorded: EM-\d{4}-\d{4}, EM-\d{4}-\d{4}/, 10000));
await sleep(1500);
listeners.splice(listeners.indexOf(watchEmbryoPosts), 1);
check("the form sent twice records the embryos once: two requests, the second answered as the first (REL-9)",
  (await embryoTotal()) === embryosBefore + 2 && embryoPosts.length === 2 && embryoPosts.filter((h) => h === "true").length === 1,
  `${embryosBefore} before, ${await embryoTotal()} after; answers ${JSON.stringify(embryoPosts)}`);
// The message names the embryos by their codes (DEC-188); the records are found by them.
const freshCodes = [...((await text()).match(/2 embryos recorded: (EM-\d{4}-\d{4}), (EM-\d{4}-\d{4})/) ?? [])].slice(1);
const freshIds = await Promise.all(freshCodes.map(async (code) =>
  ((await api("GET", `/embryos/?code=${code}&page_size=1`, undefined, lab)).data?.items ?? [])[0]?.embryo_id ?? null));
const freshRecords = await Promise.all(freshIds.map(async (id) => (await api("GET", `/embryos/${id}`, undefined, lab)).data));
check("each embryo carries the batch's OPU session, donor, sire and OPU date, fresh, as entered (FR3.4, BR3.4)",
  freshRecords.length === 2 && freshRecords.every((e) => e?.ivf_batch_id === freshBatch.data?.ivf_batch_id
    && e?.opu_id === freshOpu.data?.opu_id && e?.donor_id === 1 && e?.sire_id === freshSire?.sire_id
    && e?.opu_date === iso(-9) && e?.fresh_or_frozen === "Fresh")
    && freshRecords[0]?.status === "Transferable" && freshRecords[1]?.status === "Discarded"
    && freshRecords[1]?.discarded_reason === "degenerated on day 7",
  JSON.stringify(freshRecords.map((e) => [e?.embryo_id, e?.donor_id, e?.sire_id, e?.opu_date, e?.status])));
await shot("1b_embryologist_fresh_embryos");
// A look at an embryo (step 20a): the day, stage and grade start empty; a look without its day, or without anything
// seen, is not recorded. The inventory lists the newest embryos first.
await open("/lab", /Embryo|Laboratory/);
const lookRow = `[...document.querySelectorAll('tr')].find((tr) => tr.querySelector('td')?.textContent === '${freshCodes[0]}')`;
await until(async () => await evaluate(`!!(${lookRow})`), 15000);
await evaluate(`[...(${lookRow}).querySelectorAll('button')].pop().click(); true`);
const obsField = (name) => `document.querySelector('[data-obs="${name}"]')`;
await until(async () => await evaluate(`!!${obsField("day")}`), 10000);
check("a look at an embryo starts with no day, stage or grade chosen (step 20a)",
  await evaluate(`['day', 'stage', 'grade'].every((n) => document.querySelector('[data-obs="' + n + '"]').value === '')`));
const obsMessage = () => evaluate(`${obsField("error")}?.textContent ?? ''`);
await clickButton("/^Record look$/");
check("a look without its day is not recorded, and the form says why (step 20a)",
  await until(async () => /day of culture/.test(await obsMessage()), 5000), await obsMessage());
await setValue(obsField("day"), 7);
await setValue(obsField("stage"), 7);
await clickButton("/^Record look$/");
const looks = async () => (await api("GET", `/lab/embryos/${freshIds[0]}/timeline`, undefined, lab)).data?.observations ?? [];
check("a look with its day and stage is recorded, the grade left blank as entered (step 20a)",
  await until(async () => (await looks()).some((o) => o.day_number === 7 && o.stage === 7 && o.grade === null), 10000),
  JSON.stringify(await looks()));
// SRS FR3.14 (step 20b): that look is dated today, 8 days after the batch's IVF date, so day 7 does not fit. It is
// kept as entered, and the timeline says what does not fit.
const lookFlag = () => evaluate(`document.querySelector('[data-flag="timing"]')?.textContent ?? ''`);
check("the look's day does not fit the IVF date: kept, and flagged on the timeline (FR3.14)",
  await until(async () => /Day 7 look: Recorded as day 7, but .* is 8 days after the IVF batch's date/.test(await lookFlag()), 10000),
  await lookFlag());
// The worklist for the laboratory: the transfer checks, but no inseminations, which the embryologist does not read.
await open("/activity", /Pregnancy checks/);
// The date box shows the server's date once the worklist has arrived; read the page only then (its footer line went into
// the box's (i), DEC-168).
await until(async () => /\d/.test(await evaluate(`document.querySelector('[data-server-date]')?.textContent ?? ''`)), 15000);
const labWorklist = await text();
// The bank's storage-end change above was refused once on purpose (422: the reason is asked for); nothing else may be.
const labRefusals = refused.filter((r) => !/^(409|422) /.test(r));
// DEC-197: pregnancy checks are the veterinarian's; the embryologist's worklist lists neither them nor inseminations.
check("reads the worklist without the pregnancy checks or inseminations, which this role does not record (FR4.12, DEC-197)",
  /Client orders: next steps/.test(labWorklist) && !/Pregnancy checks due or overdue/.test(labWorklist)
    && !/Inseminations awaiting a check/.test(labWorklist) && labRefusals.length === 0,
  labRefusals.join(", "));
// DEC-168: a card's line is in the (i) beside its title, off the page: closed at first (yet the button's description,
// for a screen reader), opened by a press or tap, closed by another.
const todayTip = () => evaluate(`(() => { const b = document.querySelector('[aria-label="About Today"]');
  const t = b && document.getElementById(b.getAttribute('aria-describedby'));
  return t ? JSON.stringify({ hidden: t.hidden, text: t.textContent }) : 'none'; })()`);
const tipClosed = await todayTip();
await evaluate(`document.querySelector('[aria-label="About Today"]')?.click()`);
check("keeps the worklist card's line in its (i): not on the page, shown when the (i) is pressed (DEC-168)",
  /"hidden":true/.test(tipClosed) && /The worklist: the client orders to start/.test(tipClosed) && !/The worklist: the client orders to start/.test(labWorklist)
    && await until(async () => /"hidden":false/.test(await todayTip()), 5000),
  `${tipClosed} | ${await todayTip()}`);
await evaluate(`document.querySelector('[aria-label="About Today"]')?.click()`);

// ── 2. The veterinarian ───────────────────────────────────────────────────
journey = "Veterinarian";
refused.length = 0;
check("signs in and lands on the dashboard", (await signIn("qa_vet", PASSWORD)) === "/dashboard");
await open("/dashboard", /Today in the field/);
const vetMenu = await menuLabels();
const fieldHome = await homeOf("qa_vet", PASSWORD);
const overdueChecks = figure(fieldHome, "checks_overdue")?.value;
await until(async () => (await homeCard("checks_overdue")) !== "", 10000);
const overdueCard = await homeCard("checks_overdue");
check("the home is today in the field, with no laboratory in the menu (FR7.11, DEC-82)",
  vetMenu.includes("Recipients") && vetMenu.includes("Pregnancy checks") && !vetMenu.some((l) => /^(Synchronization|Enter results)$/.test(l))
  && !vetMenu.some((l) => /IVF|Frozen bank|Lab quality|Quality control|^Embryos$/.test(l)), vetMenu.join(" | "));
check("the home shows the overdue checks as the server counts them, and opens them (FR7.11, FR4.21)",
  Number(overdueCard.match(/checks overdue\s+(\d+)/i)?.[1]) === overdueChecks
  && await evaluate(`document.querySelector('[data-home="checks_overdue"]').closest('a').click(); true`)
  && await until(async () => (await path()) === "/activity", 8000), `${overdueChecks}: ${overdueCard}`);
// Unsaved work (SRS USE-12, the Must gaps step 19): leaving a form with changes asks first; what was typed is kept on
// this computer and offered back when the form opens again; signing out removes it.
const draftKeys = (suffix) => evaluate(`Object.keys(localStorage).filter((k) => k.startsWith('ovulite:draft:') && k.endsWith(${JSON.stringify(suffix)}))`);
await evaluate(`Object.keys(localStorage).filter((k) => k.startsWith('ovulite:draft:')).forEach((k) => localStorage.removeItem(k)); true`);
await open("/transfers/new", /New ET Transfer/);
const draftEt = `Journey draft ${uniqueEt()}`;  // DEC-178: the ET number is the server's, so the draft is a note
await setValue(byId("transfer_notes"), draftEt);
const draftHolds = async () => (await draftKeys(":transfer-new")).length === 1
  && await evaluate(`localStorage.getItem(${JSON.stringify((await draftKeys(":transfer-new"))[0] ?? "")})?.includes(${JSON.stringify(draftEt)}) ?? false`);
check("what is typed on a form is kept on this computer before it is saved (USE-12)", await until(draftHolds, 5000));
await evaluate(`window.__asked = ''; window.confirm = (message) => { window.__asked = message; return false; }; true`);
await evaluate(`document.querySelector('nav[aria-label="Main"] a[href="/dashboard"]')?.click(); true`);
await sleep(800);
check("leaving the form with changes not saved asks first, and staying keeps what was typed (USE-12)",
  (await path()) === "/transfers/new" && /changes that are not saved/.test(await evaluate("window.__asked"))
    && (await evaluate(`${byId("transfer_notes")}.value`)) === draftEt, `${await path()} | ${await evaluate("window.__asked")}`);
await send("Page.reload"); // as after a dropped connection or a closed tab
await waitText(/New ET Transfer/);
const draftOffered = () => evaluate(`!!document.querySelector('[data-draft="transfer-new"]')`);
const offeredAgain = await until(draftOffered, 10000);
await evaluate(`document.querySelector('[data-draft-action="restore"]')?.click(); true`);
check("opened again, the form offers the draft and restores it when asked, never by itself (USE-12)",
  offeredAgain && await until(async () => (await evaluate(`${byId("transfer_notes")}.value`)) === draftEt, 5000)
    && !(await draftOffered()));
await evaluate(`document.querySelector('button[aria-label="Account menu"]')?.click(); true`);
await until(async () => await evaluate(`[...document.querySelectorAll('button')].some((b) => /Log out/.test(b.textContent))`), 5000);
const beforeSignOut = refused.length;
await clickButton("/Log out/");
check("signing out is not held up by the form, and removes every draft (USE-12)",
  await until(async () => (await path()) === "/login", 10000)
    && (await evaluate(`Object.keys(localStorage).filter((k) => k.startsWith('ovulite:draft:')).length`)) === 0, await path());
await signIn("qa_vet", PASSWORD);
// A list still loading when the session ended answers 401: that is the sign-out, not a refusal.
for (let i = refused.length - 1; i >= beforeSignOut; i--) if (/^401 /.test(refused[i])) refused.splice(i, 1);
await open("/transfers/new", /New ET Transfer/);
await until(async () => (await evaluate(`[...${byId("embryo_id")}?.options ?? []].length`)) > 1);
await setValue(byId("et_date"), transferDate);
check("a new transfer's ET number is given by the system when saved (DEC-178)",
  await evaluate(`!!document.querySelector('[data-et-number="next"]') && !${byId("et_number")}`));
await until(async () => await evaluate(`[...${byId("recipient_id")}.options].some(o => o.value === '${recipient.data.recipient_id}')`));
await setValue(byId("recipient_id"), recipient.data.recipient_id);
check("finds the lab's Transferable embryo in the list (FR4.3)",
  await evaluate(`[...${byId("embryo_id")}.options].some(o => o.value === '${embryo.data.embryo_id}')`));
await setValue(byId("embryo_id"), embryo.data.embryo_id);
// The CL box takes 0.01 mm (SRS DR-1, migration 020) and stops a third decimal before anything is sent.
await setValue(byId("cl_measure_mm"), "10.255");
const thirdDecimal = await evaluate(`${byId("cl_measure_mm")}.validity.stepMismatch`);
await setValue(byId("cl_measure_mm"), "10.25");
const hundredths = await evaluate(`${byId("cl_measure_mm")}.validity.valid`);
check("the CL box takes 10.25 mm and refuses 10.255 (DR-1)", thirdDecimal === true && hundredths === true,
  `10.255 refused: ${thirdDecimal}, 10.25 accepted: ${hundredths}`);
// What a transfer records, and the key inputs of the estimate: CL size, heat day, protocol.
await setValue(byId("cl_measure_mm"), 18);
// The Must gaps, step 20a: BCS and heat day left blank are named before saving; neither stops the save.
const missingNote = () => evaluate(`document.querySelector('[data-note="missing-inputs"]')?.textContent ?? ''`);
check("before saving, the form names BCS and heat day as not recorded (step 20a)",
  /Not recorded: BCS and heat day\./.test(await missingNote()), await missingNote());
await setValue(byId("heat_day"), 7);
check("once heat day is entered, the note names BCS only (step 20a)",
  await until(async () => /Not recorded: BCS\./.test(await missingNote()), 3000), await missingNote());
await setValue(byId("protocol_id"), await evaluate(`[...${byId("protocol_id")}.options].find(o => o.value)?.value ?? ''`));
// SRS FR4.3 (Phase 4d): the side, location, difficulty and notes of the transfer itself.
await setValue(byId("transfer_side"), "Left");
await setValue(byId("transfer_location"), "Uterine horn, upper third");
await setValue(byId("transfer_difficulty"), "Easy");
await setValue(byId("transfer_notes"), "Journey: calm cow");
// SRS FR5.6 (Phase 4e): before saving, the form offers the estimate from what it holds (opened after the save).
const estimateHref = await evaluate(`${byId("estimateFromForm")}?.getAttribute("href") ?? ""`);
// SEC-14 (DEC-151): a value that cannot be is refused, and the form says which field and why.
await setValue(byId("heat_day"), 99);
await evaluate(`${byId("saveBtn")}.click(); true`);
check("a heat day of 99 is refused, and the form says which field and why (SEC-14)",
  await waitText(/Heat day: must be less than or equal to 30/, 10000) && (await path()) === "/transfers/new", (await text()).slice(0, 200));
refused.length = 0;  // the refusal above was the point
await setValue(byId("heat_day"), 7);
await evaluate(`${byId("saveBtn")}.click(); true`);
check("saves the transfer", await until(async () => (await path()) === "/transfers/manage", 10000), await path());
check("a saved form leaves no draft behind and asks nothing on leaving (USE-12)",
  (await draftKeys(":transfer-new")).length === 0);
const saved = (await api("GET", `/transfers/?search=${encodeURIComponent(recipient.data.tag_id)}`)).data?.items?.[0];
etNumber = saved?.et_number ?? etNumber;
check("keeps the side, location, difficulty and notes of the transfer (FR4.3)",
  saved?.transfer_side === "Left" && saved?.transfer_location === "Uterine horn, upper third"
    && saved?.transfer_difficulty === "Easy" && saved?.notes === "Journey: calm cow",
  JSON.stringify([saved?.transfer_side, saved?.transfer_location, saved?.transfer_difficulty, saved?.notes]));
const estimateSent = (() => { try { return JSON.parse(new URLSearchParams(estimateHref.split("?")[1] ?? "").get("form") ?? "{}"); } catch { return {}; } })();
await open(estimateHref || "/ai/pregnancy-prediction", /not saved yet|Pregnancy/);
check("the new transfer form offers the estimate before saving, filled from what it held and not linked (FR5.6)",
  Number(estimateSent.embryo_id) === embryo.data.embryo_id && Number(estimateSent.cl_measure_mm) === 18
    && await until(async () => await evaluate(`!!document.querySelector('[data-estimate="from-form"]')`), 10000),
  JSON.stringify(estimateSent));
check("the embryo is now Transferred (FR4.6)", (await api("GET", `/embryos/${embryo.data.embryo_id}`)).data?.status === "Transferred");
// BCS in quarter points (step 20a, DR-2): 508 imported transfers are 3.25. The form's 0.5 step refused to save them,
// and the estimate rounded them to 3.3, which no option matched: it showed no BCS and sent 3.3.
let quarter = null;
for (let page = 1; !quarter && page <= 10; page++) {
  const listed = (await api("GET", `/transfers/?page=${page}&page_size=100`)).data;
  quarter = listed?.items?.find((t) => Number(t.bc_score) === 3.25) ?? null;
  if (!listed || page >= listed.pages) break;
}
await open(`/transfers/${quarter?.transfer_id}/edit`, /Update Transfer/);
await until(async () => (await evaluate(`${byId("bc_score")}?.value ?? ''`)) === "3.25", 10000);
check("an imported transfer's BCS of 3.25 is shown as recorded, and the edit form accepts it (step 20a, DR-2)",
  await evaluate(`${byId("bc_score")}.value === '3.25' && ${byId("bc_score")}.validity.valid`), quarter?.transfer_id);
// SRS FR3.14 (step 20b): 30 imported transfers of "frozen" embryos are 9 days after their OPU, too soon to have been
// frozen. They are kept as recorded, flagged on their page and listed under the transfers' timing filter.
const flaggedEt = (await api("GET", "/transfers/?et_number=267")).data?.items?.[0];
await open(`/transfers/${flaggedEt?.transfer_id}`, /ET 267/);
const transferFlag = () => evaluate(`document.querySelector('[data-flag="transfer-timing"]')?.textContent ?? ''`);
check("an imported frozen embryo transferred 9 days after its OPU is flagged on its page, not changed (FR3.14)",
  await until(async () => /recorded as frozen, but the transfer is 9 days after its OPU/.test(await transferFlag()), 10000)
    && flaggedEt?.fresh_or_frozen === "Frozen", await transferFlag());
// SRS FR2.27 (step 21): a recipient sold yesterday. Her page records it with its date and reason and keeps the change;
// the server refuses a transfer to her today, and the transfer form does not offer her.
const soldCow = await api("POST", "/recipients/", { tag_id: `SOLD-${Date.now() % 1000000}` });
await open(`/recipients/${soldCow.data?.recipient_id}`, /Record status|Status/);
const statusField = (name) => `document.querySelector('[data-status-field="${name}"]')`;
await until(async () => await evaluate(`!!${statusField("status")}`), 10000);
check("the status form chooses nothing in advance (FR2.27)", await evaluate(`${statusField("status")}.value === ''`));
await setValue(statusField("status"), "Sold or moved");
await setValue(statusField("date"), iso(-1));
await setValue(statusField("reason"), "sold to a neighbouring farm");
await evaluate(`${byId("recordStatusBtn")}.click(); true`);
const shownStatus = () => evaluate(`document.querySelector('[data-animal-status]')?.getAttribute('data-animal-status') ?? ''`);
const statusChanges = () => evaluate(`document.querySelector('[data-status-history]')?.textContent ?? ''`);
check("records her as sold or moved, with the date and reason, and keeps the change (FR2.27)",
  await until(async () => (await shownStatus()) === "Sold or moved" && /sold to a neighbouring farm/.test(await statusChanges()), 10000),
  `${await shownStatus()} | ${await statusChanges()}`);
const soldTransfer = await api("POST", "/transfers/", { et_number: 990000 + (Date.now() % 9999), et_date: iso(0),
  recipient_id: soldCow.data?.recipient_id });
check("a transfer to her today is refused, naming her status (FR2.27)",
  soldTransfer.status === 409 && /sold or moved/.test(JSON.stringify(soldTransfer.data)), soldTransfer.status);
await open("/transfers/new", /New ET Transfer/);
const soldOption = `[...${byId("recipient_id")}.options].find((o) => o.value === '${soldCow.data?.recipient_id}')`;
await until(async () => await evaluate(`!!(${soldOption})`), 15000);
check("the transfer form does not offer her (FR2.27)", await evaluate(`(${soldOption})?.disabled === true`),
  await evaluate(`(${soldOption})?.textContent ?? 'not listed'`));
// SRS FR4.27 (step 22): a transfer on natural heat asks for the observed estrus date.
const naturalProtocol = ((await api("GET", "/protocols/?page_size=100")).data?.items ?? [])
  .find((p) => p.protocol_type === "Natural heat");
await setValue(byId("protocol_id"), naturalProtocol?.protocol_id ?? "");
check("on natural heat the transfer form asks for the observed estrus date (FR4.27)",
  await until(async () => await evaluate(`!!document.querySelector('[data-note="natural-heat"]') && ${byId("estrus_date")}.required`), 5000),
  naturalProtocol?.name ?? "no natural-heat protocol");
await setValue(byId("protocol_id"), "");
// SRS FR4.33 (step 22): a cow running an insemination protocol; its step is on the worklist and recorded on her cycle.
const protoTemplate = await api("POST", "/protocols/", { name: `AI-PROTOCOL-${Date.now() % 1000000}` });
const protoStep = await api("POST", `/vet/protocols/${protoTemplate.data?.protocol_id}/steps`, { day_offset: 0, step_name: "GnRH day 0" });
const protoCow = await api("POST", "/recipients/", { tag_id: `AI-COW-${Date.now() % 1000000}` });
const protoCycle = await api("POST", "/inseminations/", { recipient_id: protoCow.data?.recipient_id, decision: "Not recorded",
  protocol_id: protoTemplate.data?.protocol_id, protocol_start_date: iso(0) });
await open("/activity", /Insemination protocol steps/);
check("the cow's protocol step is on the worklist (FR4.33)",
  protoCycle.status === 201 && await until(async () => (await text()).includes(protoCow.data?.tag_id ?? "?") && /GnRH day 0/.test(await text()), 10000),
  protoCycle.status);
await open(`/insemination/${protoCycle.data?.cycle_id}`, /Protocol schedule/);
await until(async () => await evaluate(`!!${byId("step_id")}`), 10000);
await setValue(byId("step_id"), protoStep.data?.step_id);
await setValue(byId("step_date"), iso(0));
await evaluate(`${byId("stepSaveBtn")}.click(); true`);
const scheduleText = () => evaluate(`document.querySelector('[data-cycle-schedule]')?.textContent ?? ''`);
check("the step is recorded on her cycle and shows as done (FR4.33)",
  await until(async () => /done \d{4}-\d{2}-\d{2}/.test(await scheduleText()), 10000), await scheduleText());
await open("/transfers?issues=timing", /Embryo transfers|Transfers/);
// Each row of the narrowed list carries the Timing mark in its Data column, the flag itself in its tooltip.
const timingRows = () => evaluate(`(() => { const rows = document.querySelectorAll('tbody tr').length;
  return rows > 0 && rows === document.querySelectorAll('tbody [data-issue="timing"]').length; })()`);
check("the transfers list narrows to implausible timing, each row marked Timing (FR3.14)",
  await until(async () => /Showing 1–\d+ of \d+/.test(await text()) && await timingRows(), 15000),
  ((await text()).match(/Showing [^\n]*/) ?? [""])[0]);
if (modelInstalled) {
  await open(`/ai/pregnancy-prediction?transfer=${quarter?.transfer_id}`, /Estimate for ET/);
  const bcsSelect = `[...document.querySelectorAll('select')].find((s) => [...s.options].some((o) => o.text === 'Select BCS'))`;
  await until(async () => (await evaluate(`(${bcsSelect})?.value ?? ''`)) === "3.25", 10000);
  check("the estimate opened from it shows BCS 3.25, the value it would send, not 3.3 (step 20a)",
    await evaluate(`(${bcsSelect}).value === '3.25' && (${bcsSelect}).selectedOptions[0]?.text === '3.25'`),
    await evaluate(`(${bcsSelect})?.value`));
}

await open(`/transfers/${saved?.transfer_id}`, new RegExp(`ET ${etNumber}`));
check("the transfer's page names it by its ET number", new RegExp(`ET ${etNumber}`).test(await text()));
check("the page offers the pregnancy estimate (FR5.6)", /Estimate pregnancy chance/.test(await text()));
await shot("2_vet_transfer_page");
await clickButton("/Estimate pregnancy chance/");
if (modelInstalled) {
  check("the estimate opens filled from the transfer (FR5.6)", await waitText(new RegExp(`Estimate for ET ${etNumber}`), 15000));
  // SRS AIG-8 (DEC-107 step 15): before any estimate, the page says what the model's own test showed.
  const verdictText = () => evaluate(`document.querySelector('[data-ai="verdict"]')?.textContent ?? ''`);
  const recorded = (await api("GET", "/predict/performance")).data;
  await until(async () => (await verdictText()) !== "", 10000);
  check("before any estimate, the page states the model's own verdict from its record (AIG-8, AIG-2)",
    recorded?.statement && (await verdictText()) === recorded.statement, `${await verdictText()} | ${recorded?.statement}`);
  const estimateProgress = await progressWhileHeld("*/predict/pregnancy", () => clickButton("/Generate Prediction/"));
  check("while the estimate is worked out the page says so (PER-6)", /Estimating from the recipient/.test(estimateProgress), estimateProgress);
  check("the estimate is stored against the transfer (FR5.5)", await waitText(new RegExp(`Stored against ET ${etNumber}`), 20000));
  const result = await evaluate(`(() => { const h = [...document.querySelectorAll('h3')].find(x => /Prediction Result/.test(x.textContent));
    return h ? h.closest('.pp-glass-card').innerText : ''; })()`);
  check("no interval is invented (FR5.8)", /Uncertainty\s*Not quantified/.test(result) && !/\(95%\)/.test(result));
  check("the inputs not entered are listed (FR5.22)", /Inputs not entered/.test(result));
  check("the factors name this case's inputs with its values (FR5.9)",
    /(CL size: 18|Embryo stage: 7|Fresh or frozen: Fresh|Heat day: 7)/.test(result) && !/__/.test(result));
  check("the model's limits are stated beside the number, in its (i)", /Experimental estimate/.test(result) === (recorded?.experimental !== false)
    && (recorded?.experimental === false || /not evidence about this animal/.test(await evaluate("document.body.textContent"))));
  check("the estimate itself is marked experimental, and its band's thresholds are said to be proposed (AIG-8, OI-7)",
    recorded?.experimental === false
      || (await evaluate(`!!document.querySelector('[data-ai="experimental"]')`)
        && /proposed and not yet agreed/.test(await evaluate(`document.querySelector('[data-ai="band-note"]')?.innerText ?? ''`))),
    await evaluate(`document.querySelector('[data-ai="experimental"]')?.textContent ?? 'no banner'`));

  // FR5.24, FR5.11 (Phase 7g): the rate it was trained on beside the programme's; the result stays until it is cleared.
  check("the result shows the rate the model was trained on beside the programme's since (FR5.24)",
    /Trained on \d+ transfers/.test(await evaluate(`document.querySelector('[data-training-rate]')?.innerText ?? ''`)),
    await evaluate(`document.querySelector('[data-training-rate]')?.innerText ?? ''`));
  await evaluate(`[...document.querySelectorAll('nav a')].find((a) => /^Embryo transfers$/.test(a.textContent.trim()))?.click(); true`);
  await until(async () => !/pregnancy-prediction/.test(await path()), 10000);
  await evaluate("history.back(); true");
  check("the result is still there after opening another page and coming back (FR5.11)",
    await waitText(new RegExp(`Stored against ET ${etNumber}`), 20000), await path());

  // The estimate that counts (SRS FR5.21, migration 031) is chosen before the transfer: not for this one, 30 days ago.
  const recentRows = "[...([...document.querySelectorAll('section')].find((s) => /Recent Pregnancy Predictions/.test(s.querySelector('h2')?.textContent ?? ''))?.querySelectorAll('tbody tr') ?? [])]";
  const rowFor = (et) => `${recentRows}.find((tr) => tr.cells[0]?.textContent.includes('ET ${et}'))`;
  const clickInRow = (et, label) => evaluate(`[...(${rowFor(et)}?.querySelectorAll('button') ?? [])].find((b) => ${label}.test(b.textContent))?.click(); true`);
  await until(async () => await evaluate(`!!${rowFor(etNumber)}`), 15000);
  await clickInRow(etNumber, "/Count this one/");
  check("an estimate cannot become the one that counts after its transfer, and the screen says why (FR5.21)",
    await waitText(/chosen before the transfer/, 10000),
    await evaluate(`${recentRows}.slice(0, 3).map((tr) => tr.textContent.slice(0, 90)).join(' | ')`));
  // A transfer today (set up through the API): the veterinarian marks its estimate as the one that counts.
  const todayRecipient = await api("POST", "/recipients/", { tag_id: `JOURNEY-${uniqueEt()}` });
  const todayEt = uniqueEt();
  // The server judges 'before the transfer' by its own local date, which near midnight is not the UTC one iso() gives.
  const localToday = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  const todayTransfer = await api("POST", "/transfers/", { et_number: todayEt, et_date: localToday,
    recipient_id: todayRecipient.data?.recipient_id });
  const todayEstimate = await api("POST", "/predict/pregnancy", { cl_measure_mm: 18, embryo_stage: 7, embryo_grade: 1,
    heat_day: 7, fresh_or_frozen: "Fresh", transfer_id: todayTransfer.data?.transfer_id });
  await open(await path(), /Recent Pregnancy Predictions/);
  await until(async () => await evaluate(`!!${rowFor(todayEt)}`), 15000);
  await clickInRow(todayEt, "/Count this one/");
  check("marks the estimate for today's transfer as the one that counts (FR5.21)",
    todayEstimate.status === 200
    && await until(async () => /Counts for this transfer/.test(await evaluate(`${rowFor(todayEt)}?.textContent ?? ''`)), 10000),
    `${todayTransfer.status} ${todayEstimate.status}`);

  // Lost to follow-up (SRS FR4.20, migration 033): today's transfer has no check; its recipient was sold.
  await open(`/pregnancy/diagnosis?transfer=${todayTransfer.data?.transfer_id}`, /Could not be checked/);
  await setValue(byId("lost_reason"), "Sold");
  await setValue(byId("lost_note"), "Journey: sold before her check");
  await until(async () => await evaluate(`!${byId("lostBtn")}.disabled`), 5000);
  await evaluate(`${byId("lostBtn")}.click(); true`);
  check("records a recipient sold before her check as lost to follow-up, not Open (FR4.20)",
    await waitText(/Lost to follow-up since \d{4}-\d{2}-\d{2}: Sold/, 10000)
    && (await api("GET", `/transfers/${todayTransfer.data?.transfer_id}`)).data?.follow_up_lost_reason === "Sold");
  await shot("3_vet_estimate");
} else {
  check("without a model the screen says so (FR5.26)", await waitText(/no trained model is installed/, 15000));
}

await open(`/pregnancy/diagnosis?transfer=${saved?.transfer_id}`, /Record a diagnosis/);
await setValue(`[...document.querySelectorAll('input[type=date]')].find(i => i.closest('label')?.textContent.trim().startsWith('Date'))`, iso(-31));
await setValue(`[...document.querySelectorAll('select')].find(s => s.options[0]?.text === 'Choose the result')`, "Pregnant");
await clickButton("/^Record$/");
check("a check dated before the transfer is refused, with the reason (FR4.13)", await waitText(/cannot be dated before its transfer/, 8000));
await setValue(`[...document.querySelectorAll('input[type=date]')].find(i => i.closest('label')?.textContent.trim().startsWith('Date'))`, iso(0));
await setValue(`[...document.querySelectorAll('select')].find(s => s.options[0]?.text === 'Choose the result')`, "Pregnant");
await clickButton("/^Record$/");
const checks = await until(async () => ((await api("GET", `/vet/transfers/${saved?.transfer_id}/pregnancy-checks`)).data ?? []).length === 1, 10000);
check("records the check, dated today, as Pregnant", checks);
await shot("4_vet_check");
// Each check once (DEC-107 step 16): recording the first check also writes the transfer's PC1 field, and the follow-up
// table listed it twice, from the field and from the log (742 imported transfers showed PC1 twice).
await open(`/transfers/${saved?.transfer_id}`, new RegExp(`ET ${etNumber}`));
const checkRows = () => evaluate(`[...document.querySelectorAll('table')].find((t) => t.querySelector('caption')?.textContent === 'Pregnancy checks')?.querySelectorAll('tbody tr').length ?? -1`);
await until(async () => (await checkRows()) > 0, 10000);
const pc1Field = (await api("GET", `/transfers/${saved?.transfer_id}`)).data?.pc1_result;
check("the follow-up lists the check once, though the transfer's PC1 field holds it too",
  pc1Field === "Pregnant" && (await checkRows()) === 1, `PC1 field ${pc1Field}, rows ${await checkRows()}`);
// The worklist (SRS FR4.12, FR4.21; DEC-107 step 10): every check due, from the server, by Appendix F's windows.
await open("/activity", /Pregnancy checks/);
await until(async () => await evaluate(`!![...document.querySelectorAll('input')].find((i) => i.placeholder === 'Search')`), 10000);
await setValue(`[...document.querySelectorAll('input')].find((i) => i.placeholder === 'Search')`, String(etNumber));
const worklistRow = () => evaluate(`[...document.querySelectorAll('tr')].find((r) => r.textContent.includes(${JSON.stringify(`ET ${etNumber}`)}))?.textContent ?? ''`);
check("the worklist lists the transfer just found pregnant for its second check, with no invented deadline (FR4.12)",
  await until(async () => /Second check/.test(await worklistRow()) && /To schedule/.test(await worklistRow()), 15000), await worklistRow());
check("and the inseminations awaiting a check, kept apart from the transfers (FR4.12)",
  await waitText(/Inseminations awaiting a check/, 10000));

// Correction with a reason (SRS FR2.46, migration 027): moving the recorded ET date asks why; the case shows the answer.
const CORRECTION = "the date was copied from the next row";
await open(`/transfers/${saved?.transfer_id}/edit`, /Edit Transfer/);
await until(async () => (await evaluate(`${byId("et_date")}?.value`)) === transferDate);
await evaluate(`window.__asked = ''; window.prompt = (message) => { window.__asked = message; return ${JSON.stringify(CORRECTION)}; }; true`);
await setValue(byId("et_date"), iso(-29));
await evaluate(`${byId("saveBtn")}.click(); true`);
const moved = await until(async () => (await api("GET", `/transfers/${saved?.transfer_id}`)).data?.et_date === iso(-29), 10000);
check("moving a recorded ET date asks why, and saves it with the reason (FR2.46)",
  moved && /Give the reason for the correction/.test(await evaluate("window.__asked")), await evaluate("window.__asked"));
await open(`/transfers/${saved?.transfer_id}`, new RegExp(`ET ${etNumber}`));
// The case's history arrives after its title: wait for the corrections, not only the page.
const correctionsText = () => evaluate(`document.querySelector('[aria-label="Corrections"]')?.textContent ?? ''`);
await until(async () => (await correctionsText()).includes(CORRECTION), 10000);
const listed = await correctionsText();
check("the transfer's page lists the correction, old and new date, and why (FR2.46)",
  listed.includes(CORRECTION) && listed.includes(transferDate) && listed.includes(iso(-29)), listed);
if (modelInstalled) {
  // SRS AIG-8: the estimate stored against this transfer is shown with what the model's test showed.
  const caseVerdict = await evaluate(`document.querySelector('[data-ai="case-verdict"]')?.textContent ?? ''`);
  check("the transfer's page shows its stored estimate with the model's verdict (AIG-8)",
    /^Experimental: |better than chance/.test(caseVerdict), caseVerdict || "no verdict shown");
}
// The case history (SRS FR2.5, DEC-107 step 5): every recorded step in date order, an undated one last.
const historyItems = async (least) => {
  const read = () => evaluate(`[...document.querySelectorAll('[aria-label="Case history"] li')].map(li => li.textContent)`);
  await until(async () => ((await read()) ?? []).length >= least, 15000);
  return (await read()) ?? [];
};
const vetHistory = await historyItems(2);
const at = (items, pattern) => items.findIndex((t) => pattern.test(t));
check("the case history lists the transfer, then the check just recorded (FR2.5)",
  at(vetHistory, new RegExp(`Embryo transfer \\(ET ${etNumber}\\)`)) === 0 && at(vetHistory, /Pregnancy check: Pregnant/) === 1,
  vetHistory.join(" | "));
// Veterinarians do no lab work (DEC-82): the history shows the OPU, but not as a link into the laboratory.
const et405 = (await api("GET", "/transfers/?et_number=405")).data?.items?.[0];
await open(`/transfers/${et405?.transfer_id}`, /ET 405/);
const vetOpu = await historyItems(5);
check("a veterinarian sees the case's OPU in its history with no link into the lab (FR2.5, DEC-82)",
  at(vetOpu, /Ovum pickup \(OPU\)/) === 0
    && (await evaluate(`document.querySelectorAll('[aria-label="Case history"] a').length`)) === 0, vetOpu.join(" | "));

// Two people at once (SRS REL-8, AT-38, migration 028): while the form is open, the administrator saves the same transfer.
await open(`/transfers/${saved?.transfer_id}/edit`, /Edit Transfer/);
await until(async () => (await evaluate(`${byId("et_date")}?.value`)) === iso(-29));
const otherSave = await api("PUT", `/transfers/${saved?.transfer_id}`, { cl_measure_mm: 17 });
await setValue(byId("cl_measure_mm"), 19);
await evaluate(`${byId("saveBtn")}.click(); true`);
check("a save over someone else's newer save is refused, saying who changed it and when (REL-8)",
  otherSave.status === 200 && await waitText(/Changed by admin at \d{4}-\d{2}-\d{2}/, 10000), otherSave.status);
check("the other person's change stands",
  Number((await api("GET", `/transfers/${saved?.transfer_id}`)).data?.cl_measure_mm) === 17);

// The frozen embryo bank (SRS FR3.16 to FR3.20, migration 029): the lab keeps a frozen embryo in a straw (set-up, API);
// the veterinarian records its thaw on the transfer form, and only then can choose it.
const straw = await api("POST", "/storage-locations/", { tank: `JOURNEY-${uniqueEt()}`, canister: "C", cane: "1", position: "1" });
const frozenEmbryo = await api("POST", "/embryos/", {"origin": "Brought in",  stage: 7, grade: 1, fresh_or_frozen: "Frozen", status: "Frozen",
  freezing_date: iso(-20) }, lab);
const stored = await api("POST", `/embryos/${frozenEmbryo.data?.embryo_id}/moves`,
  { to_location_id: straw.data?.location_id, moved_on: iso(-20) }, lab);
await open("/transfers/new", /New ET Transfer/);
const frozenId = String(frozenEmbryo.data?.embryo_id);
await until(async () => await evaluate(`[...(${byId("thaw_embryo_id")}?.options ?? [])].some(o => o.value === '${frozenId}')`));
check("the transfer form offers the frozen embryo for its thaw, not for the transfer (BR3.20)",
  stored.status === 201 && !(await evaluate(`[...${byId("embryo_id")}.options].some(o => o.value === '${frozenId}')`)),
  `${straw.status} ${frozenEmbryo.status} ${stored.status}`);
await setValue(byId("thaw_embryo_id"), frozenId);
await evaluate(`${byId("thawBtn")}.click(); true`);
check("records the thaw, and the thawed embryo is chosen for the transfer (FR3.20)",
  await waitText(/thaw is recorded; it is chosen above/, 10000)
  && (await evaluate(`${byId("embryo_id")}.value`)) === frozenId,
  `chosen ${await evaluate(`${byId("embryo_id")}?.value`)}; ${(await text()).match(/(Embryo #\d+'s thaw[^.]*|The thaw could not[^.]*|Recorded as a failed[^.]*|[^.]*thaw[^.]*refus[^.]*)/i)?.[0] ?? "no thaw note"}`);
const bank = (await api("GET", `/embryos/${frozenId}/bank`)).data;
check("the embryo left its straw, which is free again; the thaw names where it came from (FR3.16)",
  bank?.status === "Thawed" && bank?.thaw?.from_location === straw.data?.label && bank?.location === "out of the bank (Thawed)",
  JSON.stringify(bank?.thaw ?? bank));

await open("/transfers/new", /New ET Transfer/);
await until(async () => await evaluate(`[...${byId("recipient_id")}.options].some(o => o.value === '${recipient.data.recipient_id}')`));
await setValue(byId("et_date"), iso(0));
await setValue(byId("et_number"), uniqueEt());
await setValue(byId("recipient_id"), recipient.data.recipient_id);
await evaluate(`${byId("saveBtn")}.click(); true`);
check("cannot give the pregnant recipient another embryo, and is told which transfer holds her (FR4.15)",
  await waitText(new RegExp(`recorded pregnant from ET ${etNumber}`), 8000));
await shot("5_vet_refused");

// Artificial insemination (SRS FR4.30–FR4.35, FR7.29; DEC-107 item 2): the vet records a cycle, then its check.
const aiCow = await api("POST", "/recipients/", { tag_id: `JOURNEY-AI-${uniqueEt()}` });
const aiDate = new Date(Date.now() - 35 * DAY - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
await open("/insemination", /Record a cycle/);  // the tab, not the menu entry, which shows first
await evaluate(`[...document.querySelectorAll('[role="tab"]')].find((t) => /Record a cycle/.test(t.textContent))?.click(); true`);
await until(async () => await evaluate(`[...(${byId("ins_recipient")}?.options ?? [])].some(o => o.value === '${aiCow.data?.recipient_id}')`), 15000);
await setValue(byId("ins_recipient"), aiCow.data?.recipient_id);
await setValue(byId("ins_date"), aiDate);
await setValue(byId("ins_semen"), "Sexed");
// SRS FR4.31 (Phase 4d): sexed semen offers Female or Male only.
await until(async () => await evaluate(`[...(${byId("ins_sorted_sex")}?.options ?? [])].some(o => o.value === "Female")`), 5000);
await setValue(byId("ins_sorted_sex"), "Female");
await setValue(byId("ins_straw"), "JOURNEY-STRAW");
await evaluate(`${byId("insSaveBtn")}.click(); true`);
const aiPanel = `document.querySelector('[aria-label="Insemination cycle"]')`;
const aiPanelText = () => evaluate(`${aiPanel}?.textContent ?? ''`);
check("records an insemination, which then waits for its check (FR4.30, FR4.34)",
  await until(async () => /Awaiting check/.test(await aiPanelText()) && (await aiPanelText()).includes(aiCow.data?.tag_id ?? "?"), 15000),
  await aiPanelText());
check("names the sex its sexed semen was sorted to (FR4.31)", /Sexed · sorted to female/.test(await aiPanelText()), await aiPanelText());
await setValue(byId("chk_result"), "Open");
await until(async () => await evaluate(`!${byId("chkSaveBtn")}.disabled`), 5000);
await evaluate(`${byId("chkSaveBtn")}.click(); true`);
check("records its check; the insemination rate stands apart, with its counts (FR4.32, FR7.29)",
  await until(async () => /Open/.test(await evaluate(`${aiPanel}?.querySelector('[aria-label="Checks"]')?.textContent ?? ''`)), 10000)
  && /have a result|% pregnant/.test(await evaluate(`document.querySelector('[aria-label="Insemination rate"]')?.textContent ?? ''`)),
  await aiPanelText());
await shot("5b_vet_insemination");
// SRS FR4.32 (Phase 4d): a cow pregnant from an insemination calves; the record frees her (FR4.35).
const calvCow = await api("POST", "/recipients/", { tag_id: `JOURNEY-CALV-${uniqueEt()}` });
const calvDay = (n) => new Date(Date.now() - n * DAY - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const calvCycle = await api("POST", "/inseminations/", { recipient_id: calvCow.data?.recipient_id, decision: "Inseminated",
  insemination_date: calvDay(285), semen_type: "Conventional", sorted_sex: "Not sorted" });
await api("POST", `/inseminations/${calvCycle.data?.cycle_id}/checks`, { check_date: calvDay(240), result: "Pregnant" });
await open(`/insemination/${calvCycle.data?.cycle_id}`, /Record the calving or loss/);
await setValue(byId("calv_outcome"), "Live Birth");
await until(async () => await evaluate(`!!${byId("calv_sex")}`), 5000);
await setValue(byId("calv_date"), calvDay(2));
await setValue(byId("calv_sex"), "Female");
await until(async () => await evaluate(`!${byId("calvSaveBtn")}.disabled`), 5000);
await evaluate(`${byId("calvSaveBtn")}.click(); true`);
const calvText = () => evaluate(`document.querySelector("[data-cycle-calving]")?.textContent ?? ""`);
check("records an insemination's calving with its days from the insemination, never estimated (FR4.32)",
  await until(async () => /Live birth/.test(await calvText()) && /283 days after the insemination/.test(await calvText()), 10000),
  await calvText());
const calvFreed = await api("POST", "/transfers/", { et_number: Number(uniqueEt()), et_date: calvDay(0), recipient_id: calvCow.data?.recipient_id });
check("the calving frees the cow for a transfer (FR4.35)", calvFreed.status === 201, `${calvFreed.status} ${JSON.stringify(calvFreed.data).slice(0, 160)}`);
await shot("5b2_vet_insemination_calving");
// SRS FR4.17, FR4.25, FR4.26 (Phase 7a, migration 049): a transfer's warnings, fetal sex on a Pregnant result, twins.
const twinCow = await api("POST", "/recipients/", { tag_id: `JOURNEY-TWIN-${uniqueEt()}` });
const twin = await api("POST", "/transfers/", { et_number: Number(uniqueEt()), et_date: calvDay(285),
  recipient_id: twinCow.data?.recipient_id, cl_side: "Right", transfer_side: "Left", pc1_date: calvDay(250),
  pc1_result: "Pregnant", fetal_sexing: "Female" });
await open(`/transfers/${twin.data?.transfer_id}`, /Record the calving or loss/);
const fieldText = () => evaluate(`document.querySelector('[data-flag="transfer-field"]')?.textContent ?? ""`);
check("warns that the embryo went to the side opposite the CL, and saves it (FR4.17)",
  twin.status === 201 && /CL is on the right side/.test(await fieldText()), `${twin.status} ${await fieldText()}`);
await setValue(byId("tcalv_outcome"), "Live Birth");
await setValue(byId("tcalv_date"), calvDay(2));
await until(async () => await evaluate(`!!${byId("tcalv_count")}`), 5000);
await setValue(byId("tcalv_count"), "2");
await until(async () => await evaluate(`!!${byId("tcalv_second_sex")}`), 5000);
await setValue(byId("tcalv_sex"), "Female");
await setValue(byId("tcalv_second_outcome"), "Stillbirth");
await setValue(byId("tcalv_second_sex"), "Male");
await setValue(byId("tcalv_assisted"), "yes");
await until(async () => await evaluate(`!${byId("tcalvSaveBtn")}.disabled`), 5000);
await evaluate(`${byId("tcalvSaveBtn")}.click(); true`);
const twinText = () => evaluate(`document.querySelector("[data-transfer-calving]")?.textContent ?? ""`);
check("records twins at calving, each calf as recorded, and a difficult birth (FR4.26)",
  await until(async () => /Twins/.test(await twinText()) && /Second calf: male, stillbirth/.test(await twinText())
    && /Difficult birth \(assisted\)/.test(await twinText()), 10000),
  await twinText());
await shot("5b3_vet_transfer_twins");
await open(`/transfers/${twin.data?.transfer_id}/edit`, /1st PC Result/);
check("offers fetal sex beside a Pregnant first check, as recorded (FR4.25)",
  await until(async () => (await evaluate(`${byId("fetal_sexing")}?.value ?? ""`)) === "Female", 10000),
  await evaluate(`${byId("fetal_sexing")}?.value ?? "no field"`));

// Field rules (SRS FR4.18, FR4.19, FR4.29; migration 035; DEC-107 step 11). The day as the server counts it (local).
const fieldDay = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const freshEmbryo = () => api("POST", "/embryos/", {"origin": "Brought in",  stage: 7, grade: 1, fresh_or_frozen: "Fresh", status: "Transferable" }, lab);
// A planned transfer (FR4.19): the veterinarian reserves the lab's embryo for a recipient on Activity & Tasks.
const planCow = await api("POST", "/recipients/", { tag_id: `JOURNEY-PLAN-${uniqueEt()}` });
const planEmbryo = await freshEmbryo();
const planEmbryoId = String(planEmbryo.data?.embryo_id);
await open("/activity", /Planned transfers/);
await clickButton("/^Plan a transfer$/");
await until(async () => await evaluate(`[...(${byId("plan_recipient")}?.options ?? [])].some(o => o.value === '${planCow.data?.recipient_id}')`), 15000);
await until(async () => await evaluate(`[...(${byId("plan_embryo")}?.options ?? [])].some(o => o.value === '${planEmbryoId}')`), 15000);
await setValue(byId("plan_recipient"), planCow.data?.recipient_id);
await setValue(byId("plan_embryo"), planEmbryoId);
await setValue(byId("plan_date"), fieldDay);
await clickButton("/^Reserve the embryo$/");
check("reserves the lab's embryo for a recipient's planned transfer; the embryo is held for her (FR4.19)",
  await waitText(new RegExp(`Embryo ${planEmbryo.data?.code} is reserved for ${planCow.data?.tag_id}`), 10000)
  && (await api("GET", `/embryos/${planEmbryoId}`)).data?.status === "Assigned",
  `${planCow.status} ${planEmbryo.status}; ${(await text()).match(/[^\n]*(reserved|planned|refused)[^\n]*/i)?.[0] ?? ""}`);
await shot("5c_vet_planned_transfer");
// Her transfer form names the plan and chooses the reserved embryo; saving carries the plan out.
await open("/transfers/new", /New ET Transfer/);
await until(async () => await evaluate(`[...${byId("recipient_id")}.options].some(o => o.value === '${planCow.data?.recipient_id}')`));
await setValue(byId("recipient_id"), planCow.data?.recipient_id);
check("the transfer form names her plan and chooses its embryo (FR4.19)",
  await until(async () => (await evaluate(`${byId("embryo_id")}.value`)) === planEmbryoId
    && await evaluate(`!!document.querySelector('[data-note="planned"]')`), 10000),
  `chosen ${await evaluate(`${byId("embryo_id")}?.value`)}`);
await setValue(byId("et_number"), uniqueEt());
await setValue(byId("et_date"), fieldDay);
await evaluate(`${byId("saveBtn")}.click(); true`);
const planSaved = await until(async () => (await path()) === "/transfers/manage", 10000);
const donePlan = ((await api("GET", "/vet/planned-transfers?status=Done")).data ?? []).find((p) => String(p.embryo_id) === planEmbryoId);
check("saving her transfer carries the plan out, with the transfer it became (FR4.19)",
  planSaved && Boolean(donePlan?.transfer_id) && (await api("GET", `/embryos/${planEmbryoId}`)).data?.status === "Transferred",
  JSON.stringify(donePlan ?? null));
// A cancelled plan keeps its reason and the embryo's fate: a fresh embryo returns to stock (§3.12.3).
const cancelCow = await api("POST", "/recipients/", { tag_id: `JOURNEY-PLAN-${uniqueEt()}` });
const cancelEmbryo = await freshEmbryo();
const cancelPlan = await api("POST", "/vet/planned-transfers",
  { recipient_id: cancelCow.data?.recipient_id, embryo_id: cancelEmbryo.data?.embryo_id, planned_date: fieldDay });
await open("/activity", /Planned transfers/);
const planRow = `[...document.querySelectorAll('[aria-label="Planned transfers"] tr')].find((r) => r.textContent.includes(${JSON.stringify(cancelCow.data?.tag_id ?? "?")}))`;
await until(async () => await evaluate(`!!${planRow}`), 15000);
await evaluate(`[...(${planRow}?.querySelectorAll('button') ?? [])].find((b) => /Cancel plan/.test(b.textContent))?.click(); true`);
await until(async () => await evaluate(`!!${byId("plan_cancel_reason")}`), 5000);
await setValue(byId("plan_cancel_reason"), "Recipient rejected on the day");
await setValue(byId("plan_cancel_fate"), "Returned to stock");
await clickButton("/^Cancel the plan$/");
const cancelled = ((await api("GET", "/vet/planned-transfers?status=Cancelled")).data ?? [])
  .find((p) => p.planned_id === cancelPlan.data?.planned_id);
check("cancels a plan with its reason; the fresh embryo returns to stock (FR4.19)",
  cancelPlan.status === 201 && await waitText(new RegExp(`The plan for ${cancelCow.data?.tag_id} was cancelled`), 10000)
  && (await api("GET", `/embryos/${cancelEmbryo.data?.embryo_id}`)).data?.status === "Transferable",
  `${cancelPlan.status} ${JSON.stringify(cancelled ?? null)}`);
// A treatment cycle ends with its outcome (FR4.29): this recipient had no CL, so no transfer.
const syncCow = await api("POST", "/recipients/", { tag_id: `JOURNEY-SYNC-${uniqueEt()}` });
const syncProtocol = ((await api("GET", "/protocols/?page_size=100")).data?.items ?? [])[0];
const enrolled = await api("POST", "/vet/enrollments",
  { recipient_id: syncCow.data?.recipient_id, protocol_id: syncProtocol?.protocol_id, start_date: iso(-9) });
const enrolmentId = enrolled.data?.enrollment_id;
await open("/treatments", /Synchronization|Enroll/);
const syncRow = `[...document.querySelectorAll('button')].find((b) => b.textContent.includes(${JSON.stringify(syncCow.data?.tag_id ?? "?")}))`;
await until(async () => await evaluate(`!!${syncRow}`), 15000);
await evaluate(`${syncRow}?.click(); true`);
await until(async () => await evaluate(`!!${byId(`end_outcome_${enrolmentId}`)}`), 5000);
await setValue(byId(`end_outcome_${enrolmentId}`), "Not transferred");
await setValue(byId(`end_reason_${enrolmentId}`), "No CL");
await until(async () => await evaluate(`!${byId(`end_btn_${enrolmentId}`)}.disabled`), 5000);
await evaluate(`${byId(`end_btn_${enrolmentId}`)}.click(); true`);
const endedCycle = async () => (await api("GET", `/vet/enrollments/${enrolmentId}`)).data;
check("ends a treatment cycle as not transferred, with the reason; it is not left open (FR4.29)",
  enrolled.status === 201 && await waitText(/ended on \d{4}-\d{2}-\d{2}: Not transferred \(No CL\)/, 10000)
  && (await endedCycle())?.outcome === "Not transferred" && (await endedCycle())?.outcome_reason === "No CL",
  `${enrolled.status} ${JSON.stringify(await endedCycle())}`);
await shot("5d_vet_cycle_ended");
// A recipient evaluated Not Recommended (FR4.18): the form warns; saving asks why, and the case keeps the answer.
const OVERRIDE = "owner asked to go ahead; CL rechecked on the day";
const weakCow = await api("POST", "/recipients/", { tag_id: `JOURNEY-NR-${uniqueEt()}` });
const weakEvaluation = await api("POST", `/vet/recipients/${weakCow.data?.recipient_id}/evaluations`,
  { evaluation_date: iso(-1), cl_present: false, eligibility: "Not Recommended" });
await open("/transfers/new", /New ET Transfer/);
await until(async () => await evaluate(`[...${byId("recipient_id")}.options].some(o => o.value === '${weakCow.data?.recipient_id}')`));
await setValue(byId("recipient_id"), weakCow.data?.recipient_id);
check("the transfer form warns that the recipient was evaluated Not Recommended (FR4.18)",
  weakEvaluation.status === 201 && await until(async () => await evaluate(`!!document.querySelector('[data-note="not-recommended"]')`), 10000),
  weakEvaluation.status);
await evaluate(`window.__asked = ''; window.prompt = (message) => { window.__asked = message; return ${JSON.stringify(OVERRIDE)}; }; true`);
await setValue(byId("et_date"), fieldDay);
await evaluate(`${byId("saveBtn")}.click(); true`);
const weakSaved = await until(async () => (await path()) === "/transfers/manage", 10000);
// The server gives the ET number (DEC-178): the transfer is found by its recipient's tag.
const weakTransfer = (await api("GET", `/transfers/?search=${encodeURIComponent(weakCow.data?.tag_id ?? "?")}`)).data?.items?.[0];
const weakEt = weakTransfer?.et_number;
check("saving asks why the transfer goes ahead, and keeps the reason with the transfer (FR4.18)",
  weakSaved && /Why does the transfer go ahead/.test(await evaluate("window.__asked"))
  && weakTransfer?.eligibility_override_reason === OVERRIDE, await evaluate("window.__asked"));
await open(`/transfers/${weakTransfer?.transfer_id}`, new RegExp(`ET ${weakEt}`));
check("the transfer's page shows the override and its reason (FR4.18)",
  await until(async () => (await evaluate(`document.querySelector('[data-note="override"]')?.textContent ?? ''`)).includes(OVERRIDE), 10000));

// Client orders (SRS FR2.56, FR2.58; DEC-107 step 7): staff read an order's progress; the terms are for administrators.
const importedOrder = ((await api("GET", "/orders/?page_size=100")).data?.items ?? [])
  .find((o) => o.source_reference && o.progress.linked > 0);
await open(`/orders/${importedOrder?.order_id}`, /not recorded for this order|Counts as delivered/);
const vetOrder = await text();
check("reads an imported order's progress: no delivered count without its definition, no terms, no edit (FR2.56, FR2.58)",
  /Not counted/.test(vetOrder) && /not recorded for this order/.test(vetOrder) && !/Terms as written/.test(vetOrder)
    && !/Edit order/.test(vetOrder), importedOrder?.code);
const expectedRefusals = refused.filter((r) => !/^(409|422) /.test(r));
check("no other request was refused", expectedRefusals.length === 0, expectedRefusals.join(", "));

// ── 3. The administrator ──────────────────────────────────────────────────
journey = "Administrator";
refused.length = 0;
check("signs in and lands on the dashboard", (await signIn("admin", ADMIN_PASSWORD)) === "/dashboard");
await open("/dashboard", /The programme today/);
const adminMenu = await menuLabels();
check("the home is the programme today, and the menu holds every team's work and the administration (FR7.11, FR1.17)",
  ["Users & approvals", "Audit trail", "Embryos", "Recipients", "Client orders", "Review flags"].every((l) => adminMenu.includes(l))
  && !adminMenu.some((l) => /^(Frozen bank|Synchronization|Enter results)$/.test(l)),
  adminMenu.join(" | "));
await waitText(/PC1 pregnancy rate/i, 20000);
// The administrator's dashboard (2d9eaec): "263 of 919 resolved" beside the rate, and how many have no result yet.
await until(async () => /[\d,]+ of [\d,]+ resolved|Not enough resolved outcomes/.test(await text()), 20000);
// Since DEF-08 (Chapter 5, 5 December) the rate and the counts follow the dashboard's window: with no dates chosen, the 90
// days to the latest transfer. On a fresh QA copy those are the live checks' own transfers, too few for a rate, and the
// page says so; the programme's dates are chosen first, as a user would choose them.
if (/Not enough resolved outcomes/.test(await text())) {
  for (const [label, value] of [["From", "2025-05-01"], ["To", new Date().toISOString().slice(0, 10)]]) {
    await evaluate(`(() => { const el = document.querySelector('input[aria-label="${label}"]');
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(el, '${value}');
      el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); return true; })()`);
    await sleep(300);
  }
  await until(async () => /[\d,]+ of [\d,]+ resolved/.test(await text()), 20000);
}
const dashboard = await text();
check("the pregnancy rate shows its sample, never a bare figure (FR7.7)",
  /[\d,]+ of [\d,]+ resolved/.test(dashboard) && /without a result are excluded/.test(dashboard));
check("the dashboard is the day's work and the counts: no chart gallery, and no model figure (DEC-146)",
  !(await evaluate("!!document.querySelector('[data-analysis-view]')")) && !/Model Discrimination|vs chance/i.test(dashboard));
check("the home counts the viewers' messages and the menu opens them (FR1.25, CI-9)",
  typeof (await messagesFigure()) === "number" && adminMenu.includes("Messages"), `${await messagesFigure()} waiting`);
// Migration 022: most calvings are never recorded, so the funnel's live births say how many outcomes are recorded.
// The administrator's funnel shows the lab first; live births are on its "Pregnancy outcomes" tab.
await evaluate(`[...document.querySelectorAll('[role="tab"]')].find((b) => b.textContent.trim() === 'Pregnancy outcomes')?.click(); true`);
check("the funnel says live births are recorded outcomes only, with no percentage (FR4.9)",
  await waitText(/Recorded outcomes only: \d+ of \d+ pregnancies/, 15000));
await open(`/transfers/${et405?.transfer_id}`, /ET 405/);
check("an undated loss reads 'date not recorded' with the register's words (FR4.9, DR-31)",
  await waitText(/date not recorded \(written "Abort 152 days"\)/i, 15000), et405?.transfer_id);
const adminHistory = await historyItems(5);
const lastStep = adminHistory.at(-1) ?? "";
check("the case history runs from the OPU, linked to its session, to the undated loss listed last (FR2.5, BR2.5)",
  at(adminHistory, /Ovum pickup \(OPU\)/) === 0 && /^Date not recorded/.test(lastStep) && /Pregnancy lost \(abortion\)/.test(lastStep)
    && (await evaluate(`!!document.querySelector('[aria-label="Case history"] a[href^="/opu/"]')`)) === true,
  adminHistory.join(" | "));
await shot("6_admin_dashboard");
// Analytics since DEC-193: drawn from one answer, `GET /analytics/explore`; each chart's numbers are in its tooltips (data-tip).
const cardTips = (title) => evaluate(`(() => { const c = [...document.querySelectorAll('.ovx-card')].find((s) => (s.getAttribute('aria-label') ?? '').startsWith(${JSON.stringify(title)}));
  return c ? [c.textContent, ...[...c.querySelectorAll('[data-tip]')].map((e) => e.getAttribute('data-tip'))].join(' ') : ''; })()`);
const kpiText = (label) => evaluate(`[...document.querySelectorAll('.ovx-kpi')].find((k) => k.querySelector('.lab')?.textContent === ${JSON.stringify(label)})?.textContent ?? ''`);
await open("/analytics/charts", /Programme charts/);
check("the trend says which of its points still wait for checks (FR7.22)",
  await until(async () => /awaiting · checks still due/.test(await cardTips("Pregnancy at the first check")), 20000), (await cardTips("Pregnancy at the first check")).slice(0, 160));
check("the results chart shows those awaiting a result apart from those not pregnant (FR7.22)",
  /Awaiting/i.test(await cardTips("Every transfer, by result")) && /Open|Not pregnant/.test(await cardTips("Every transfer, by result")),
  (await cardTips("Every transfer, by result")).slice(0, 200));
await shot("6b_admin_charts");
await open("/analytics", /The journey of every transfer/);
const explored = (await api("GET", "/analytics/explore")).data?.total ?? {};
const journey7 = await cardTips("The journey of every transfer");
const shares = [...journey7.matchAll(/([\d.]+)% of (?:all|the pregnant)/g)].map((m) => Number(m[1]));
check("no stage of the transfers' journey exceeds 100% of the one before (FR7.3)", shares.length > 0 && shares.every((v) => v <= 100)
  && explored.k <= explored.n && explored.n <= explored.N && explored.n2 <= explored.k, `${shares.join(", ")} | ${JSON.stringify(explored)}`.slice(0, 240));
check("a transfer awaiting its check is counted as awaiting, not as a result (FR7.22)",
  awaiting.status === 201 && explored.wait > 0 && (await kpiText("Awaiting a result")).includes(explored.wait.toLocaleString("en-US")), await kpiText("Awaiting a result"));
await shot("7_admin_analytics");
// Clients (migration 023): the register's clients by name, not the 3 values of the customer column.
await open("/clients", /Clients/);
check("lists the clients by name, linked from their transfers (FR2.51)",
  await waitText(/Ghani Dairies[\s\S]*DayZee Farms|DayZee Farms[\s\S]*Ghani Dairies/, 15000));
// Quality control (SRS FR8.2 to FR8.17, Phase 7f, DEC-144): with one operator month too few the run stops and says why; a
// twelfth, every CL measured twice the others', is found by two methods, and the run is kept with its settings.
const qcBefore = (await api("GET", "/qc/summary")).data;
await open("/quality", /What needs an answer/);
await evaluate("document.querySelector('[data-qc=details]') && (document.querySelector('[data-qc=details]').open = true); true");
check("with too few operator months the run stops, saying why (FR8.8)",
  qcBefore?.status === "stopped" ? await waitText(/Quality control stopped[\s\S]*12 are needed/, 15000) : qcBefore?.observations >= 12,
  `${qcBefore?.status} ${qcBefore?.observations}`);
check("the page says what the figures are measured against, with every threshold (FR8.2, FR8.15)",
  await waitText(/Baseline: every month on record\. Known seasons: none declared/, 10000) && /robust z/.test(await text()));
const qcOperator = (await api("POST", "/technicians/", { name: `QA operator ${Date.now() % 1000000}` })).data;
let qcMade = 0;
for (let day = 1; day <= 12; day += 1) {
  const cow = await api("POST", "/recipients/", { tag_id: `QA-QC-${Date.now() % 1000000}-${day}` });
  const made = await api("POST", "/transfers/", { et_number: Number(uniqueEt()), et_date: `2026-01-${String(day).padStart(2, "0")}`,
    recipient_id: cow.data?.recipient_id, technician_id: qcOperator?.technician_id, cl_measure_mm: 34, pc1_result: "Open", pc1_date: "2026-02-25" });
  qcMade += made.status === 201 ? 1 : 0;
}
await open("/quality", /What needs an answer/);
await evaluate("document.querySelector('[data-qc=details]') && (document.querySelector('[data-qc=details]').open = true); true");
await clickButton("/^\\s*Run quality control\\s*$/");
check("the administrator runs quality control, and the run is kept with its settings (FR8.2, FR8.7)",
  qcMade === 12 && await waitText(/Run QC-[0-9A-F]{10}: \d+ alerts?, \d+ not raised by an earlier run/, 30000), `${qcMade} transfers`);
const qcRow = `[...document.querySelectorAll('tr')].find((r) => r.textContent.includes(${JSON.stringify(qcOperator?.name ?? "?")}) && /Mean CL size/.test(r.textContent))`;
const qcRowText = () => evaluate(`${qcRow}?.textContent ?? ''`);
check("the month is Critical: value, expected range, the methods that agree, and no cause (FR8.3)",
  await until(async () => /Critical/.test(await qcRowText()), 20000)
  && /34\.00/.test(await qcRowText()) && /\d+\.\d\d to \d+\.\d\d/.test(await qcRowText()) && /of 3/.test(await qcRowText())
  && /does not say why/.test(await qcRowText()), (await qcRowText()).slice(0, 300));
check("the alert says the difference may be timing, not the person (FR8.17)",
  /Operators worked in different months \(association 0\.\d\d/.test(await qcRowText()) && /Worth reviewing/.test(await qcRowText()));
const runsText = () => evaluate("document.querySelector('[data-qc=\"runs\"]')?.textContent ?? ''");
check("the run is listed with who made it (FR8.7)", await until(async () => /QC-[0-9A-F]{10}[\s\S]*not raised by an earlier run/.test(await runsText()), 10000),
  (await runsText()).slice(0, 200));
await clickButton("/Audit report \\(PDF\\)/");
check("downloads the quality control audit report (FR8.12)",
  await until(async () => readdirSync(DOWNLOADS).some((name) => /^ovulite-qc-audit-[\d-]+\.pdf$/.test(name)), 20000));
await shot("7b_admin_qc_run");
// QC alerts (SRS FR8.6, migration 031): the administrator acknowledges an Open alert, assigns it, and resolves it.
await until(async () => await evaluate("document.querySelectorAll('[data-alert-status]').length > 0"), 20000);
const alertKey = await evaluate("document.querySelector('[data-alert-status=\"Open\"][data-fingerprint]')?.dataset.fingerprint ?? ''");
if (!alertKey) {
  notRun.push("QC alert lifecycle: this database's records raise no Open QC alert; rebuild ovulite_qa");
  console.log(`NOT RUN [${journey}] ${notRun.at(-1)}`);
} else {
  const cell = `[...document.querySelectorAll('[data-fingerprint]')].find((d) => d.dataset.fingerprint === ${JSON.stringify(alertKey)})`;
  const cellText = () => evaluate(`${cell}?.textContent ?? ''`);
  const clickIn = (label) => evaluate(`[...(${cell}?.querySelectorAll('button') ?? [])].find((b) => ${label}.test(b.textContent))?.click(); true`);
  const qaLab = ((await api("GET", "/admin/users?search=qa_lab")).data?.items ?? []).find((u) => u.username === "qa_lab");
  await clickIn("/^I am looking at it$/");
  await until(async () => await evaluate(`!!${cell}?.querySelector('select')`), 5000);
  await setValue(`${cell}.querySelector('select')`, qaLab?.user_id ?? "");
  await setValue(`${cell}.querySelector('input')`, "Journey: checking the batches");
  await clickIn("/^Save$/");
  check("the administrator takes a new quality alert and gives it to the lab (FR8.6)",
    await until(async () => /^Being looked at[\s\S]*assigned to qa_lab/.test(await cellText()), 10000), await cellText());
  await clickIn("/^Close it$/");
  await until(async () => await evaluate(`!!${cell}?.querySelector('input')`), 5000);
  await setValue(`${cell}.querySelector('input')`, "Journey: reviewed, no action needed");
  await clickIn("/^Close it$/");
  check("closes it, saying what was done; the alert shows who closed it and how (FR8.6)",
    await until(async () => /^Closed[\s\S]*Journey: reviewed, no action needed/.test(await cellText()), 10000), await cellText());
  await shot("7b_admin_qc_alert");
  check("the page answers in words: the four numbers, how sure and where to look (DEC-149)",
    /things? needs? an answer|Nothing needs an answer/.test(await evaluate(`document.querySelector('[data-qc="headline"]')?.innerText ?? ''`))
    && /How sure/.test(await evaluate(`document.querySelector('[data-qc="answers"]')?.innerText ?? ''`)) && /Where to look/.test(await evaluate(`document.querySelector('[data-qc="answers"]')?.innerText ?? ''`))
    && (await evaluate(`document.querySelectorAll('[data-measure]').length`)) === 4);
  await evaluate(`[...document.querySelectorAll('button[aria-label^="Alerts"]')][0]?.click(); true`);
  const bell = () => evaluate(`document.querySelector('[data-bell-list]')?.innerText ?? ''`);
  check("the administrator's bell holds no quality alert, review flag or pregnancy-check group: client orders only (DEC-197)",
    await until(async () => (await bell()).length > 0, 15000) && !/quality alert|Review flags|Pregnancy checks|I am looking at it/i.test(await bell()), (await bell()).slice(0, 160));
  await evaluate(`[...document.querySelectorAll('button[aria-label^="Alerts"]')][0]?.click(); true`);
  // FR8.14: the same records run again raise nothing again. A second press within 10 seconds is answered with the first
  // run's answer (REL-9), so this one waits until it is a new submission.
  await sleep(11_000);
  await clickButton("/^\\s*Run quality control\\s*$/");
  check("the same finding is not raised again by the next run (FR8.14)",
    await waitText(/Run QC-[0-9A-F]{10}: \d+ alerts?, 0 not raised by an earlier run/, 30000));
}
// One history for a person recorded twice (SRS FR8.16).
const qcTwice = (await api("POST", "/technicians/", { name: `QA renamed ${Date.now() % 1000000}` })).data;
await open("/settings", /One history/);
const historyBox = `document.querySelector('[data-one-history="technicians"]')`;
await until(async () => await evaluate(`${historyBox}?.textContent.includes(${JSON.stringify(qcTwice?.name)})`), 15000);
await setValue(`${historyBox}.querySelectorAll('select')[0]`, qcTwice?.technician_id);
await setValue(`${historyBox}.querySelectorAll('select')[1]`, qcOperator?.technician_id);
await setValue(`${historyBox}.querySelector('input')`, "Journey: the same person under a new name");
await evaluate(`[...${historyBox}.querySelectorAll('button')].find((b) => /Count together/.test(b.textContent))?.click(); true`);
check("counts a person recorded twice as one history, with the reason (FR8.16)",
  await until(async () => new RegExp(`${qcTwice?.name} is counted with ${qcOperator?.name}`).test(await evaluate(`${historyBox}?.textContent ?? ''`)), 10000),
  await evaluate(`${historyBox}?.textContent ?? ''`));
// Review flags (SRS FR2.48, migration 032; DEC-170): the administrator's answer closes the flag in one step, and
// a closed flag leaves the open list for the Closed tab.
await open("/data/review-flags", /Review Flags/);
await until(async () => await evaluate("!!document.querySelector('[data-flag-status=\"Open\"]')"), 15000);
const flagId = await evaluate("document.querySelector('[data-flag-status=\"Open\"]')?.dataset.flagId ?? ''");
const flagCard = `document.querySelector('[data-flag-id="${flagId}"]')`;
const clickInCard = (label) => evaluate(`[...(${flagCard}?.querySelectorAll('button') ?? [])].find((b) => ${label}.test(b.textContent))?.click(); true`);
const tab = (label) => evaluate(`[...document.querySelectorAll('[role="tab"]')].find((b) => ${label}.test(b.textContent))?.click(); true`);
const tabNames = await evaluate(`[...document.querySelectorAll('[role="tab"]')].map((b) => b.textContent.replace(/\\s*\\(.*\\)$/, '').trim())`);
check("the queue's tabs are Open, Answered and Closed, with no list of every flag (DEC-170)",
  tabNames.join("|") === "Open|Answered|Closed", tabNames.join("|"));
await clickInCard("/^Answer and close$/");
await setValue(`${flagCard}.querySelector('input')`, "Journey: the vet team confirms the register");
await clickInCard("/^Save$/");
check("the administrator's answer takes the flag out of the open list (DEC-170)",
  Boolean(flagId) && await until(async () => !(await evaluate(`!!${flagCard}`)), 10000), flagId);
await tab("/^Closed/");
check("the flag is closed by that answer and says who answered and closed it, and what they said (FR2.48, DEC-170)",
  await until(async () => /Answered and closed by [\s\S]*Journey: the vet team confirms the register/.test(await evaluate(`${flagCard}?.textContent ?? ''`)), 10000),
  await evaluate(`${flagCard}?.textContent ?? ''`));
await open("/settings/users", /qa_vet/);
check("sees the users, including the QA accounts", /qa_vet/.test(await text()));
// Reports: the file says how many rows it holds (FR10.7, PLAN 2.6); the screen reports that number.
const transferTotal = (await api("GET", "/transfers/?page_size=1")).data?.total;
await open("/reports", /Download CSV/);
await evaluate(`(() => { const card = [...document.querySelectorAll('h3')].find((h) => /^Transfers$/.test(h.textContent.trim()));
  card?.closest('div.dash-card')?.querySelector('button')?.click(); return true; })()`);
check("exports the transfers, and the screen gives the file's own row count (FR10.7)",
  await waitText(new RegExp(`Downloaded ovulite-transfers-[\\d-]+\\.csv[\\s\\S]*${Number(transferTotal).toLocaleString("en-US")} rows`), 20000),
  transferTotal);
const downloaded = await until(async () => readdirSync(DOWNLOADS).some((name) => /^ovulite-transfers-[\d-]+\.csv$/.test(name)), 10000);
const file = downloaded ? readdirSync(DOWNLOADS).find((name) => /^ovulite-transfers-[\d-]+\.csv$/.test(name)) : null;
const exported = file ? readFileSync(join(DOWNLOADS, file), "utf8") : "";
check("the file, saved in the run's own folder, says what it holds and how many rows (FR10.7)",
  /^# Ovulite export: transfers/.test(exported) && new RegExp(`^# Rows: ${transferTotal}$`, "m").test(exported), file ?? "no file");
check("no request was refused", refused.length === 0, refused.join(", "));
// Phase 7d (SRS FR10.8, FR10.9, FR10.12, FR10.13; migration 051, DEC-141): a template, the history of reports, the
// research export only with consent, and the audit trail's tamper check.
await evaluate(`document.querySelector('[data-template="outcomes-last-90-days"]')?.click(); true`);
const historyText = () => evaluate(`document.querySelector('[data-report-history]')?.innerText ?? ''`);  // not by its header: CSS shows it in capitals
check("runs a predefined report, and the history keeps it with its template and filters (FR10.8, FR10.9)",
  await until(async () => /outcomes-last-90-days/.test(await historyText()) && /transfer date from/.test(await historyText()), 20000),
  (await historyText()).slice(0, 200));
const consentClient = await api("POST", "/clients/", { name: `Journey Research ${uniqueEt()}` });
await open(`/clients/${consentClient.data?.client_id}`, /Research consent/);
await until(async () => await evaluate(`!!${byId("consentSaveBtn")}`), 15000);
await evaluate(`${byId("consentSaveBtn")}.click(); true`);
check("records a client's research consent with its date (FR10.13)",
  await until(async () => /Given on/.test(await evaluate(`document.querySelector('[data-research-consent]')?.innerText ?? ''`)), 15000),
  await evaluate(`document.querySelector('[data-research-consent]')?.innerText ?? ''`));
await open("/reports", /Research export/);
await evaluate(`document.querySelector('[data-research-export]')?.click(); true`);
check("downloads the anonymised research export (FR10.13)",
  await waitText(/Downloaded ovulite-research-[\d-]+\.csv/, 20000), (await text()).slice(0, 160));
await open("/audit", /Tamper check/);
await evaluate(`${byId("chainCheckBtn")}.click(); true`);
const chainText = () => evaluate(`document.querySelector('[data-chain-check]')?.innerText ?? ''`);
await open("/settings", /Visits to the public pages/);
check("the public pages' visits are counted by page, naming nobody (FR7.34)",
  await until(async () => /no name, address, browser or identifier/i.test(await evaluate(`document.querySelector('[data-page-visits]')?.innerText ?? ''`)), 15000)
    && ((await api("GET", "/admin/page-visits?period=day")).data?.totals?.login ?? 0) > 0,
  JSON.stringify((await api("GET", "/admin/page-visits?period=day")).data?.totals ?? {}));
await open("/audit", /Tamper check/);
await evaluate(`${byId("chainCheckBtn")}.click(); true`);
check("the audit trail's hash chain is checked, entry by entry, and is intact (FR10.12)",
  await until(async () => /Intact: all [\d,]+ entries/.test(await chainText()), 30000), await chainText());

// Client orders (SRS FR2.53–FR2.56, §3.12.9; DEC-107 step 7, DEC-108), after the check above: completing the order is
// refused on purpose. An order recorded on screen, a line added, the veterinarian's transfer linked by its ET number.
await open("/orders", /Client Orders/);
await clickButton("/New order/");
// The client is one of the register's, never "+ New client" (DEC-170), so the list is read before one is chosen.
const isClient = "(o) => o.value && o.value !== 'new'";
await until(async () => await evaluate(`[...(${byId("order_client")}?.options ?? [])].some(${isClient})`));
await setValue(byId("order_client"), await evaluate(`[...${byId("order_client")}.options].find(${isClient})?.value ?? ''`));
check("the order's code is the server's: the form shows none to type (DEC-172)",
  await evaluate(`!${byId("order_code")} && /Given when saved/.test(document.querySelector('[data-order-code]')?.textContent ?? '')`));
await setValue(byId("order_ordered"), 1);
await setValue(byId("order_purpose"), "Embryo transfer");
// Storage is in months (owner, 10 December, DEC-172): 0 (not frozen) or 6 to 36; 6 unless changed.
check("a new order's embryos are stored 6 months unless changed (DEC-172)", (await evaluate(`${byId("order_storage_months")}.value`)) === "6");
await setValue(byId("order_storage_months"), 5);
check("the form refuses 5 months of storage before saving (0 or 6 to 36, DEC-172)", await waitText(/0 months \(not frozen\) or 6 to 36 months/, 5000));
await setValue(byId("order_storage_months"), 12);
// A breed the client brings is added from the order (+ New breed), and the order asks for it.
const journeyBreed = `Journey breed ${uniqueEt()}`;
await setValue(byId("order_recipient_breed"), "__new__");
await until(async () => await evaluate(`!!${byId("order_recipient_breed_new")}`), 5000);
await setValue(byId("order_recipient_breed_new"), journeyBreed);
await setValue(byId("order_basis"), "Days after");
await until(async () => await evaluate(`!!${byId("order_min_days")}`), 5000);
await setValue(byId("order_min_days"), 83);
await clickButton("/^Record the order$/");
const orderYear = new Date().getFullYear();
check("records an order on screen, numbered CO-year-number, with what counts as delivered, its breed and storage (FR2.53, DEC-108, DEC-172)",
  await waitText(new RegExp(`CO-${orderYear}-\\d{2,}[\\s\\S]*Counts as confirmed:[\\s\\S]*at least 83 days after[\\s\\S]*${journeyBreed}[\\s\\S]*12 months`), 15000), await path());
const orderCode = (await text()).match(new RegExp(`CO-${orderYear}-\\d{2,}`))?.[0] ?? "";
check("the breed is on the breed list, added for this order (DEC-172)",
  ((await api("GET", "/lists/breed")).data ?? []).some((b) => b.name === journeyBreed && b.added_for_order_id != null));
// The order is made with its line (the "supplied by" part makes the lines, DEC-172); Line 1 serves the transfer.
await waitText(/Line 1/, 10000);
await clickButton("/^Line 1$/");
await waitText(/Records serving this line/, 10000);
await setValue(byId("link_et"), etNumber);
await clickButton("/^Link$/");
const served = () => evaluate(`document.querySelector('[aria-label="Records serving this line"]')?.textContent ?? ''`);
check("links the veterinarian's transfer by ET number; pregnant before day 83, it awaits the check that delivers it (FR2.55, FR2.56)",
  await until(async () => new RegExp(`ET ${etNumber}[\\s\\S]*Awaiting a check[\\s\\S]*still to come`).test(await served()), 15000),
  await served());
await clickButton("/^Mark completed$/");
check("refuses to complete the order with nothing delivered, and says so (§3.12.9)",
  await waitText(/cannot be completed: 0 delivered of 1/, 10000));
await shot("6b_admin_order");
// The client report (SRS FR10.14, DEC-107 step 8): the order's report as CSV and as PDF, saved in the run's own folder.
const reportFile = (extension) => readdirSync(DOWNLOADS).find((name) =>
  name.startsWith(`ovulite-client-report-${orderCode.toLowerCase()}-`) && name.endsWith(`.${extension}`));
const reportProgress = await progressWhileHeld("*/reports/order/*", () => clickButton("/Client report \\(CSV\\)/"));
check("while the client report is built the page says so (PER-6)", /Building the client report/.test(reportProgress), reportProgress);
const reportCsv = (await until(async () => Boolean(reportFile("csv")), 15000)) ? readFileSync(join(DOWNLOADS, reportFile("csv")), "utf8") : "";
check("downloads the order's client report as CSV: as of when, its progress, the linked transfer (FR10.14)",
  new RegExp(`^# Ovulite client report: Order ${orderCode} of `).test(reportCsv) && /^# As of /m.test(reportCsv)
    && new RegExp(`^# Progress: ${orderCode} \\(In progress\\): ordered 1; delivered 0;`, "m").test(reportCsv)
    && new RegExp(`^Embryo transfer,ET ${etNumber},`, "m").test(reportCsv), reportFile("csv") ?? "no file");
// On this laptop Internet Download Manager's Chrome extension took a PDF answer away from the page; the button asks for
// the report as JSON and saves it itself (DEC-107 step 8), so this passes with a download manager installed too.
await clickButton("/Client report \\(PDF\\)/");
const reportPdf = (await until(async () => Boolean(reportFile("pdf")), 15000)) ? readFileSync(join(DOWNLOADS, reportFile("pdf"))) : null;
check("and as a PDF (FR10.14)", reportPdf != null && reportPdf.subarray(0, 4).toString() === "%PDF", reportFile("pdf") ?? "no file");
// SRS FR10.15 (Phase 1 step 23): both reports are kept on the client's page as produced; sending one is recorded.
const reportOrder = ((await api("GET", "/orders/?page_size=100")).data?.items ?? []).find((o) => o.code === orderCode);
await open(`/clients/${reportOrder?.client_id}`, /Client history and reports/);
const keptRows = () => evaluate(`document.querySelectorAll('[data-report-copy]').length`);
check("the client's page keeps both reports, as produced, with who and when (FR10.15)",
  await until(async () => (await keptRows()) >= 2 && new RegExp(`Order ${orderCode} of`).test(await text()), 15000),
  `${await keptRows()} kept`);
const lastReport = await evaluate(`Math.max(...[...document.querySelectorAll('[data-report-copy]')].map((b) => Number(b.dataset.reportCopy)))`);
await setValue(`document.querySelector('[data-sent-to="${lastReport}"]')`, "farm office");
await evaluate(`document.querySelector('[aria-label="Record report ${lastReport} as sent"] button[type=submit]').click(); true`);
check("records that the report was sent, to whom (FR10.15)", await waitText(/to farm office \(by /, 10000));
await evaluate(`document.querySelector('[data-report-copy="${lastReport}"]').click(); true`);
check("downloads that report again exactly as produced (FR10.15)", await waitText(new RegExp(`Downloaded report ${lastReport} as produced`), 10000));
// Settings keeps the account, the organisation, view as a role, lists, technicians, one history, visits and what is live; the
// Models, Units, Preferences, Configuration, What is working now and Voided records panels were removed (owner, 4 December
// 2026, DEC-165). Their endpoints stay (MAINT-8, REL-12, FR2.47 are read through the API).
await open("/settings", /What is live/);
check("Settings shows none of the six panels the owner removed, and no background switch (DEC-165)",
  await until(async () => /View as a role|What is live/.test(await text())
    && !/Units and data dictionary|What is working now|Voided records|Switch to (deeper|lighter)|Failed sign-ins before lockout/.test(await text()), 15000));

// Synthetic data says so (SRS FR7.26, migration 037): a batch declared synthetic stays in the import's staging, and the
// page says, on the batch, that its rows are invented and reach no record, dashboard or model.
const syntheticFields = ["et_number", "et_date", "recipient_tag", "farm_location", "embryo_stage", "embryo_grade"];
const syntheticCsv = `${syntheticFields.join(",")}\n${uniqueEt()},${iso(-40)},SYNTH-${uniqueEt()},Invented Farm,6,1\n`;
const syntheticBatch = await api("POST", "/intake/preview", { filename: `journey-synthetic-${uniqueEt()}.csv`, csv_text: syntheticCsv,
  mapping: Object.fromEntries(syntheticFields.map((f) => [f, f])), source_type: "synthetic_demo",
  source_reference: "Journey fixture: invented rows" });
await open("/data/import", /Import history/);
const syntheticEntry = `[...document.querySelectorAll('li')].find((li) => li.textContent.includes(${JSON.stringify(syntheticBatch.data?.batch_id ? "journey-synthetic-" : "none")}))`;
await until(async () => await evaluate(`!!${syntheticEntry}`), 15000);
const labelled = await evaluate(`/Synthetic/.test(${syntheticEntry}?.textContent ?? '')`);
await evaluate(`${syntheticEntry}?.querySelector('button')?.click(); true`);
const syntheticNote = () => evaluate(`document.querySelector('[data-synthetic]')?.innerText ?? ''`);
check("a synthetic import says so on its batch and in the history, and its rows stay in staging (FR7.26)",
  syntheticBatch.status === 201 && labelled && await until(async () => /rows are invented/.test(await syntheticNote()), 10000)
    && (await api("GET", `/transfers/?et_number=${syntheticCsv.split("\n")[1].split(",")[0]}`)).data?.total === 0,
  `${syntheticBatch.status} ${JSON.stringify(syntheticBatch.data).slice(0, 160)}`);

// Phase 1 steps 25 and 26 (SRS FR2.34, FR2.30, FR2.44): a slashed date read under the declared format, a tag that
// differs from a recorded one only in spacing and case flagged, and the records the import would create named; the
// import waits until the tag is confirmed as another animal.
const importTag = `JR-${uniqueEt()}`;
await api("POST", "/recipients/", { tag_id: importTag });
const checksCsv = `${syntheticFields.join(",")}\n${uniqueEt()},05/01/2026,${importTag.toLowerCase().replace("-", " ")},Journey Farm,6,1\n`;
const checksBatch = await api("POST", "/intake/preview", { filename: `journey-checks-${uniqueEt()}.csv`, csv_text: checksCsv,
  mapping: Object.fromEntries(syntheticFields.map((f) => [f, f])), source_type: "real_internal",
  source_reference: "Journey fixture: import checks", date_format: "day/month" });
await open("/data/import", /Import history/);
const checksEntry = `[...document.querySelectorAll('li')].find((li) => li.textContent.includes('journey-checks-'))`;
await until(async () => await evaluate(`!!${checksEntry}`), 15000);
await evaluate(`${checksEntry}?.querySelector('button')?.click(); true`);
const importPart = (selector) => evaluate(`document.querySelector('${selector}')?.innerText ?? ''`);
check("the import reads the declared date format, flags the near-duplicate tag, names what it would create, and waits for the tag to be confirmed (FR2.34, FR2.30, FR2.44)",
  checksBatch.status === 201 && checksBatch.data?.report?.accepted === 1
    && await until(async () => /1 new recipients/.test(await importPart("[data-import-creates]"))
      && /may be/.test(await importPart("[data-near-duplicates]")), 10000)
    && await evaluate(`[...document.querySelectorAll('button')].find((b) => /^Import 1 accepted rows/.test(b.textContent))?.disabled === true`),
  `${checksBatch.status} ${JSON.stringify(checksBatch.data?.report?.rows ?? checksBatch.data).slice(0, 200)}`);

// Phase 2 step 27 (SRS FR2.35): a file imported before is stopped with a warning naming the earlier import; the
// person confirms on the page, and the new batch says it repeats that one, its recorded rows not imported twice.
const repeatCsv = `${syntheticFields.join(",")}\n${uniqueEt()},${iso(-30)},RPT-${uniqueEt()},Journey Farm,6,1\n`;
const repeatBody = { filename: "journey-repeat.csv", csv_text: repeatCsv, mapping: Object.fromEntries(syntheticFields.map((f) => [f, f])),
  source_type: "real_internal", source_reference: "Journey fixture: a repeated file" };
const repeatFirst = await api("POST", "/intake/preview", repeatBody);
const repeatCommitted = await api("POST", `/intake/batches/${repeatFirst.data?.batch_id}/commit`);
const repeatStopped = await api("POST", "/intake/preview", repeatBody);
const repeatFile = join(OUT, "journey-repeat.csv");
writeFileSync(repeatFile, repeatCsv);
await open("/data/import", /Import history/);
{
  const { root } = (await send("DOM.getDocument")).result;
  const input = (await send("DOM.querySelector", { nodeId: root.nodeId, selector: "#import_file" })).result;
  await send("DOM.setFileInputFiles", { nodeId: input.nodeId, files: [repeatFile] });
}
await until(async () => await evaluate(`!!document.querySelector('input[minlength="5"]')`), 15000);
await setValue(`document.querySelector('input[minlength="5"]')`, "Journey fixture: a repeated file");
const dialogsBefore = dialogs.length;
const importProgress = await progressWhileHeld("*/intake/preview*",
  () => until(async () => await clickButton("/^Validate and save preview$/"), 10000));
check("while the file is checked the page says so (PER-6)", /Checking every row against the records/.test(importProgress), importProgress);
const repeatNote = () => evaluate(`document.querySelector('[data-repeat-of]')?.innerText ?? ''`);
check("a file imported before is stopped with the earlier import named, and imported again only once confirmed (FR2.35)",
  repeatCommitted.data?.inserted === 1 && repeatStopped.status === 409 && repeatStopped.data?.detail?.code === "repeat_file"
    && await until(async () => /imported before/.test(await repeatNote()) && /confirmed/.test(await repeatNote()), 15000)
    && dialogs.slice(dialogsBefore).some((d) => /imported before/.test(d))
    && /Accepted: 0 · Rejected/.test(await text()),
  `${repeatStopped.status} ${JSON.stringify(repeatStopped.data).slice(0, 160)} | ${dialogs.slice(dialogsBefore).join(" | ")}`);

// Phase 7b (SRS FR2.42, FR2.41, FR2.37; DEC-139): a file that is not UTF-8 is asked about, a CL column's unit is
// declared and converted, and "import nothing unless every row is valid" holds the import while a row is refused.
const latinCsv = `${syntheticFields.join(",")},CL\n${uniqueEt()},${iso(-30)},LAT-${uniqueEt()},Café Farm,6,1,1.5\n`
  + `${uniqueEt()},${iso(-30)},LAT-${uniqueEt()},Café Farm,9,1,1.5\n`;
const latinFile = join(OUT, "journey-latin.csv");
writeFileSync(latinFile, Buffer.from(latinCsv, "latin1"));
await open("/data/import", /Import history/);
{
  const { root } = (await send("DOM.getDocument")).result;
  const input = (await send("DOM.querySelector", { nodeId: root.nodeId, selector: "#import_file" })).result;
  await send("DOM.setFileInputFiles", { nodeId: input.nodeId, files: [latinFile] });
}
const asked = await until(async () => /Café/.test(await evaluate(`document.querySelector('[data-encoding-question]')?.innerText ?? ''`)), 15000);
await evaluate(`document.querySelector('[data-encoding="windows-1252"]')?.click(); true`);
check("a file that is not UTF-8 is asked about, its text shown under the likely encoding, and read once chosen (FR2.42)",
  asked && await until(async () => /windows-1252/.test(await evaluate(`document.querySelector('[data-file-read]')?.innerText ?? ''`)), 15000),
  await evaluate(`document.querySelector('[data-file-read]')?.innerText ?? 'not read'`));
await setValue(`[...document.querySelectorAll('label')].find((l) => /^Cl Measure Mm/.test(l.textContent))?.querySelector('select')`, "CL");
await until(async () => await evaluate(`!!${byId("unit_cl_measure_mm")}`), 5000);
await setValue(`document.querySelector('input[minlength="5"]')`, "Journey fixture: units and encoding");
const heldForUnit = await evaluate(`[...document.querySelectorAll('button')].find((b) => /^Validate and save preview$/.test(b.textContent))?.disabled === true`);
await setValue(byId("unit_cl_measure_mm"), "cm");
await until(async () => await clickButton("/^Validate and save preview$/"), 10000);
const unitsText = () => evaluate(`document.querySelector('[data-import-units]')?.innerText ?? ''`);
check("a CL column whose unit is not declared holds the preview; declared cm, it is converted to mm (FR2.41)",
  heldForUnit && await until(async () => /multiplied by 10 to mm/.test(await unitsText()), 15000), `${heldForUnit} ${await unitsText()}`);
await evaluate(`${byId("all_or_nothing")}?.click(); true`);
check("asked to import nothing unless every row is valid, the import waits while a row is refused (FR2.37)",
  await until(async () => /^Nothing can be imported: 1 row is not valid/.test(await evaluate(
    `[...document.querySelectorAll('button')].find((b) => /Nothing can be imported/.test(b.textContent))?.textContent ?? ''`)), 5000)
    && await evaluate(`[...document.querySelectorAll('button')].find((b) => /Nothing can be imported/.test(b.textContent))?.disabled === true`),
  await text());
await shot("4c_admin_import_units");

// Phase 7c (SRS FR2.28, FR3.15, FR3.22; migration 050, DEC-140): one animal in two roles; an embryo released to a
// client; the bank's summary and a stock count beside the records.
const twoRoles = await api("POST", "/recipients/", { tag_id: `ROLES-${uniqueEt()}`, farm_location: "Journey Farm" });
await open(`/recipients/${twoRoles.data?.recipient_id}`, /One animal, both roles/);
await until(async () => await evaluate(`!!${byId("linkRoleBtn")}`), 15000);
await evaluate(`${byId("linkRoleBtn")}.click(); true`);
const identityText = () => evaluate(`document.querySelector('[data-animal-identity]')?.innerText ?? ''`);
check("a recipient is recorded as a donor too, one animal with one history (FR2.28)",
  await until(async () => /Also recorded as a donor/.test(await identityText()), 15000), await identityText());
const toRelease = await api("POST", "/embryos/", { stage: 7, grade: 1, fresh_or_frozen: "Frozen", status: "Frozen",
  origin: "Brought in", freezing_date: iso(-30) });
await open(`/embryos/${toRelease.data?.embryo_id}`, /Release to a client or record it sold/);
await setValue(byId("release_to"), "Journey Client");
await until(async () => await evaluate(`!${byId("releaseBtn")}.disabled`), 5000);
await evaluate(`${byId("releaseBtn")}.click(); true`);
const releasedText = () => evaluate(`document.querySelector('[data-embryo-released]')?.innerText ?? ''`);
check("an embryo released to a client leaves the inventory, final and not discarded (FR3.15)",
  await until(async () => /Released to Journey Client/.test(await releasedText()), 15000)
    && (await api("GET", `/embryos/${toRelease.data?.embryo_id}`)).data?.status === "Released", await releasedText());
const countTank = `JT${uniqueEt()}`;
await api("POST", "/storage-locations/", { tank: countTank, canister: "C", cane: "1", position: "1" });  // DEC-179: a letter, whole numbers
await open("/embryos/bank", /Stock counts/);
await until(async () => await evaluate(`!!document.querySelector('[data-bank-summary]')`), 15000);
await setValue(byId("count_tank"), countTank);
await setValue(byId("count_straws"), "1");
await until(async () => await evaluate(`!${byId("countSaveBtn")}.disabled`), 5000);
await evaluate(`${byId("countSaveBtn")}.click(); true`);
check("the bank is summarised, and a stock count is kept beside the records with its difference (FR3.22)",
  await until(async () => new RegExp(`Tank ${countTank}[\\s\\S]*1 more than the records`).test(await text()), 15000),
  (await text()).slice(0, 200));
await shot("4d_admin_bank_and_animals");

// ── 4. The researcher ─────────────────────────────────────────────────────
journey = "Researcher";
refused.length = 0;
check("signs in and lands on the dashboard", (await signIn("qa_research", PASSWORD)) === "/dashboard");
await open("/dashboard", /The programme's results/);
const researchMenu = await menuLabels();
const firstCheck = figure(await homeOf("qa_research", PASSWORD), "pregnancy_first_check");
await until(async () => (await homeCard("pregnancy_first_check")) !== "", 10000);
const rateCard = await homeCard("pregnancy_first_check");
check("the home gives the first-check rate with its counts and 95% interval, as the server computed it (FR7.11, FR7.7)",
  rateCard.includes(`${(100 * firstCheck?.numerator / firstCheck?.denominator).toFixed(1)}%`)
  && rateCard.includes(`${firstCheck?.numerator} of ${firstCheck?.denominator}; 95% interval`), rateCard);
check("the menu holds analyses only: no record, no estimate, no client and no writing screen (FR1.17, DEC-146)",
  ["Comparisons", "Files without names"].every((l) => researchMenu.includes(l))
  && !researchMenu.some((l) => /Imports|Review flags|Users|Synchronization|transfers|Animals|Embryos|IVF|Insemination|estimate|Client|Farms|Data issues/i.test(l)), researchMenu.join(" | "));
check("the researcher's dashboard is the programme's charts, with no farm filter (FR7.11, DEC-146)",
  await until(async () => await evaluate("!!document.querySelector('[data-analysis-view]')"), 10000)
  && !(await evaluate(`[...document.querySelectorAll('header select, header label')].some((e) => /All farms/.test(e.textContent))`)));
const deniedTo = [];
for (const route of ["/transfers", "/animals", "/recipients", "/embryos", "/orders", "/clients", "/pregnancy", "/insemination", "/ai/pregnancy-prediction", "/quality/issues", "/messages", "/pregnancy/results"]) {
  await open(route, /does not have access|do not have access|don't have access/i);
  if (!/(does not|do not|don't) have access/i.test(await text())) deniedTo.push(route);
}
check("a record, an estimate or a client opened by its address is refused (FR1.4, FR1.17, DEC-146)", deniedTo.length === 0, deniedTo.join(", "));
const researchToken = (await (await fetch(`${API}/auth/login`, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
  body: new URLSearchParams({ username: "qa_research", password: PASSWORD }) })).json()).access_token;
const closed = [];
for (const path of ["/transfers/", "/recipients/", "/embryos/", "/clients/", "/orders/", "/predict/history", "/technicians/", "/qc/anomalies"]) {
  const status = (await fetch(`${API}${path}`, { headers: { Authorization: `Bearer ${researchToken}` } })).status;
  if (status !== 403) closed.push(`${path} ${status}`);
}
check("the server refuses the researcher the same records (FR1.4, SEC-17)", closed.length === 0, closed.join(", "));
refused.length = 0;
// The literature assistant (SRS FR9.10, FR9.13, FR9.14; DEC-107 step 13). The QA app runs without the local model, so
// it shows passages; the demo stack's model was checked live (docs/STATUS.md).
const askLiterature = async (question, watchProgress = false) => {
  await open("/assistant", /Search the papers/);
  // The button waits for the collection's list to load; a click before then does nothing.
  await until(async () => await evaluate(`[...document.querySelectorAll('button')].some((b) => /Find evidence/.test(b.textContent) && !b.disabled)`), 20000);
  await setValue("document.querySelector('textarea')", question);
  const progress = watchProgress ? await progressWhileHeld("*/literature/query", () => clickButton("/Find evidence/"))
    : (await clickButton("/Find evidence/"), "");
  await until(async () => await evaluate(`!!document.querySelector('[aria-label="Answer"]')`), 30000);
  return { progress, ...await evaluate(`(() => { const a = document.querySelector('[aria-label="Answer"]');
    return { mode: a?.dataset.mode ?? null, text: a?.innerText ?? '', notice: !!a?.querySelector('[data-note="treatment"]'),
      link: [...(a?.querySelectorAll('a') ?? [])].some((l) => /Open the pregnancy estimate/.test(l.textContent)) }; })()`) };
};
const caseQuestion = await askLiterature("Will cow 57 get pregnant?");
check("the literature assistant declines a question about one animal and points to the pregnancy estimate (FR9.13)",
  caseQuestion.mode === "declined_case_question" && caseQuestion.link && /never looks at the programme's records/.test(caseQuestion.text),
  JSON.stringify(caseQuestion).slice(0, 300));
const doseQuestion = await askLiterature("What dose of GnRH is used in synchronization protocols before embryo transfer?", true);
check("while the papers are searched the page says so (PER-6)", /Searching the papers for passages/.test(doseQuestion.progress), doseQuestion.progress);
check("a dose question is answered from the 60 papers' passages, with the notice that it is not a prescription (FR9.10, FR9.14)",
  doseQuestion.mode === "extractive_retrieval" && doseQuestion.notice && /Searched 60 documents/.test(doseQuestion.text)
  && /\[1\]/.test(doseQuestion.text), JSON.stringify(doseQuestion).slice(0, 300));
// When the papers point different ways both sides are shown; a retracted paper answers nothing (FR9.15, FR9.16; Phase 7g).
const paperText = (says) => `The trial recorded sorghum silage feeding in recipients over two seasons and described the housing, the feeding and the heat detection. ${says} ${uniqueEt()}`;
const paperFor = await api("POST", "/literature/documents", { title: `Journey paper A ${uniqueEt()}`, authors: "A. Author", year: 2018, source_url: "https://example.org/a",
  source_kind: "peer_reviewed", rights: "Journey only", content: paperText("Sorghum silage feeding increased the pregnancy rate of recipients.") });
const paperAgainst = await api("POST", "/literature/documents", { title: `Journey paper B ${uniqueEt()}`, authors: "B. Author", year: 2023, source_url: "https://example.org/b",
  source_kind: "peer_reviewed", rights: "Journey only", content: paperText("Sorghum silage feeding did not affect the pregnancy rate of recipients.") });
const bothSides = await askLiterature("Does sorghum silage feeding change the pregnancy rate of recipients?");
const sidesText = () => evaluate(`document.querySelector('[data-literature-sides]')?.innerText ?? ''`);
check("papers that differ are shown on both sides, each with its year (FR9.15, FR9.16)",
  paperFor.status === 201 && paperAgainst.status === 201 && /may point different ways/.test(await sidesText())
  && /increased the pregnancy rate/.test(await sidesText()) && /did not affect/.test(await sidesText()) && /2018/.test(await sidesText()) && /2023/.test(await sidesText()),
  `${bothSides.mode} | ${(await sidesText()).slice(0, 200)}`);
await api("PUT", `/literature/documents/${paperFor.data?.document_id}/retraction`, { retracted_on: "2026-01-05", note: "Journey: the journal's retraction notice" });
const afterRetraction = await askLiterature("Does sorghum silage feeding change the pregnancy rate of recipients?");
check("a retracted paper is marked on the list and answers nothing (FR9.16)",
  (await sidesText()) === "" && !new RegExp("Journey paper A").test(afterRetraction.text)
  && /Retracted 2026-01-05/.test(await evaluate(`document.querySelector('[data-retracted]')?.innerText ?? ''`)), afterRetraction.text.slice(0, 160));
// The date of the last retraction check is no longer shown on the page (owner, 4 December 2026); FR9.16 needs the marks only.
check("the papers' heading carries no target figure, and no retraction-check line (owner, 4 December 2026)",
  !/minimum target/.test(await text()) && !(await evaluate(`Boolean(document.querySelector('[data-retraction-check]'))`)));
// The model's versions, its monitoring and the retrain requests (FR5.14, FR5.15, FR5.23; Phase 7g).
await open("/ai/model-performance", /Model versions/);
const registryText = () => evaluate(`document.querySelector('[data-model-registry]')?.innerText ?? ''`);
check("the model versions are listed with their evaluation and the one that serves (FR5.23)",
  !modelInstalled || await until(async () => /serving/i.test(await registryText()) && /v\d{8}_\d{6}/.test(await registryText()), 15000), (await registryText()).slice(0, 200));
check("monitoring shows its outcomes, or that there are none yet, and never a figure from too few (FR5.14)",
  await until(async () => /No estimate that counts has an outcome yet|Not yet enough outcomes|Brier score/.test(
    await evaluate(`document.querySelector('[data-monitoring]')?.innerText ?? ''`)), 15000),
  (await evaluate(`document.querySelector('[data-monitoring]')?.innerText ?? ''`)).slice(0, 200));
check("the retrain requests are listed, and a researcher is offered no action on them (FR5.15)",
  /No request has been made|new outcomes/.test(await evaluate(`document.querySelector('[data-retrain-requests]')?.innerText ?? ''`))
  && !(await evaluate(`[...document.querySelectorAll('[data-retrain-requests] button, [data-model-registry] td button')].length`)),
  await evaluate(`JSON.stringify([document.querySelector('[data-retrain-requests]')?.innerText, [...document.querySelectorAll('[data-retrain-requests] button, [data-model-registry] td button')].map((b) => b.textContent)])`));
await shot("5b_researcher_models");
await open("/analytics", /The journey of every transfer/);
check("reads the analytics", /The journey of every transfer/.test(await text()));
// Phase 7e (SRS FR7.13, FR7.14, FR7.25, FR7.27; DEC-143): comparisons that say what they cannot support.
const partText = (name) => evaluate(`document.querySelector('[data-${name}]')?.innerText ?? ''`);
await open("/analytics/technicians", /Technicians/);
const TECH_CARD = "Each technician against what their own cases predict";
const techNames = ((await api("GET", "/research/technicians")).data?.rows ?? []).map((r) => r.technician);
check("the researcher reads technicians by name on screen (DEC-193)",
  await until(async () => { const t = await cardTips(TECH_CARD); return techNames.length > 0 && techNames.every((n) => t.includes(n)) && !/ST-[0-9a-f]{10}/.test(t); }, 20000),
  (await cardTips(TECH_CARD)).slice(0, 200));
const techPage = (await evaluate(`document.querySelector('[data-explore]')?.textContent ?? ''`));
check("technicians stand beside what their own cases predict, never ranked, and the few-results ones are left out (FR7.27)",
  /left out with under 20 results/.test(techPage) && /(no clear difference|worth reviewing)/i.test(techPage) && !/\b(best|worst) technician/i.test(techPage), techPage.slice(0, 200));
check("technician and protocol together give an answer, or the reason there is none (FR7.15)",
  await until(async () => /p = [\d.]+|cannot be estimated|too few|at least/i.test(await kpiText("Protocol depends on who?")), 15000), await kpiText("Protocol depends on who?"));
await open("/analytics/research", /Protocols, step by step/);
check("the protocol ladder names the confounding and gives no number where the records cannot support one (FR7.14)",
  await until(async () => /Cramer's V/.test(await partText("protocol-ladder")) && /Cannot be estimated/.test(await partText("protocol-ladder")), 20000),
  (await partText("protocol-ladder")).slice(0, 200));
await open("/analytics/pregnancy", /CL size and body condition/);
check("CL size and body condition are shown with their counts, and the two checks apart (FR7.13)",
  await until(async () => /with a result/.test(await cardTips("What the recipient brings")) && /second check/i.test(await cardTips("Where each transfer ends up")), 20000),
  (await cardTips("What the recipient brings")).slice(0, 200));
await open("/analytics/research", /How much is missing/i);
check("what is missing is counted over time, by farm and by technician, by name for a researcher too (FR7.25, DEC-193)",
  await until(async () => /DayZee Farms/.test(await partText("completeness")) && /2025-\d\d/.test(await partText("completeness"))
    && !/FA-[0-9a-f]{10}/.test(await partText("completeness")), 20000),
  (await partText("completeness")).slice(0, 160));
await open("/analytics/lab", /Donors: oocytes per session/);
check("donor production counts a pooled session for each donor and says so (FR3.9, DEC-94)",
  await waitText(/\d+ \(\d+ pooled\)/, 15000));
// CL to 0.01 mm (SRS DR-1, migration 020): the workbook recorded 10.25 mm for ET 150, which the database stored as 10.3.
check("no request was refused", refused.length === 0, refused.join(", "));

// ── 5. The viewer ─────────────────────────────────────────────────────────
journey = "Viewer";
refused.length = 0;
// The public results (SRS FR7.30, DEC-107 step 4): anyone opens /results and sees the computed totals with their counts.
const tileText = (id) => evaluate(`document.querySelector('[data-figure="${id}"]')?.textContent ?? ''`);
const published = (await api("GET", "/public/results")).data;
await open("/results", /First-check pregnancy rate/);
check("anyone sees the programme's first-check rate with the counts behind it, on the results page (FR7.30)",
  (await tileText("first-check")).includes(`${published?.first_check?.rate_pct?.toFixed(1)}%`)
  && (await tileText("first-check")).includes(`of ${published?.first_check?.with_result?.toLocaleString("en-US")} checked`),
  await tileText("first-check"));
check("signs in and lands on the welcome page, not the staff screens (SEC-17)", (await signIn("qa_viewer", PASSWORD)) === "/welcome");
await open("/transfers", null);
check("is sent back from the transfer records", (await path()) === "/welcome", await path());
// The viewer's results (SRS FR7.31, DEC-107 step 4): the retained rate too, and a breed filter.
const viewerData = (await api("GET", "/viewer/results")).data;
await open("/welcome", /Retained rate: still pregnant at the second check/);
check("sees the programme's results, the retained rate included, with their counts (FR7.31)",
  (await tileText("first-check")).includes(`${viewerData?.first_check?.rate_pct?.toFixed(1)}%`)
  && /cows pregnant at the first check|fewer than/.test(await tileText("retained")), await tileText("retained"));
const firstBreed = viewerData?.breeds?.[0] ?? "";
const breedData = (await api("GET", `/viewer/results?breed=${encodeURIComponent(firstBreed)}`)).data;
await setValue(byId("vr_breed"), firstBreed);
check("narrows them to one breed; a group too small to show says so instead of a number (FR7.31, FR7.32)",
  // Wait for the filtered figures themselves: the unfiltered page can contain the same digits.
  Boolean(firstBreed) && await until(async () => (breedData?.first_check?.hidden
    ? /Not shown/.test(await tileText("first-check"))
    : (await tileText("first-check")).includes(`${breedData?.first_check?.rate_pct?.toFixed(1)}%`))
    && (await tileText("transfers")).startsWith(`Transfers performed${breedData?.transfers_total?.toLocaleString("en-US")}`), 10000),
  `${firstBreed}: ${await tileText("first-check")}`);
await shot("8_viewer");
// ET 150's CL size, read by an administrator (DR-1). Consultation requests have no screen since DEC-171: only leads.
await signIn("admin", ADMIN_PASSWORD);
const at150 = (await api("GET", "/transfers/?et_number=150")).data?.items?.[0];
await open(`/transfers/${at150?.transfer_id}`, /ET 150/);
check("ET 150's CL size is read to 0.01 mm, as recorded (DR-1)", await waitText(/CL[\s\S]{0,40}10\.25 mm/, 15000), at150?.transfer_id);
// The count the administrator's home shows before the visitor's lead below (earlier runs leave leads of their own behind).
const waitingBefore = await messagesFigure();

// ── 4b. A visitor with no account (owner, 25 November; SRS FR1.25; DEC-150) ──
journey = "A visitor with no account";
refused.length = 0;
await forgetSession();
await open("/", /Ovulite/);
const landingSuccess = await until(async () => /% of the transfers we checked were pregnant at the first check/.test(await evaluate(`document.querySelector('[data-success]')?.innerText ?? ''`)), 15000);
await open("/results#ask", /The programme's results/);
const publicRate = (await (await fetch(`${API}/public/results`)).json()).first_check;
check("reads the programme's success with no sign-in, the rate the server computed (FR7.30, FR7.33)", landingSuccess
  && await until(async () => (await evaluate(`document.querySelector('[data-success]')?.innerText ?? ''`)).startsWith(`${publicRate.rate_pct.toFixed(1)}%`), 15000),
  await evaluate(`document.querySelector('[data-success]')?.innerText ?? ''`));
const ASKED = `QA journey: how many heifers can you take? ${uniqueEt()}`;
await setValue(byId("ask_name"), "QA Visitor");
await setValue(byId("ask_email"), "qa_visitor@ovulite-qa.org");
await setValue(byId("ask_phone"), "12345");
await setValue(byId("ask_message"), ASKED);
const LEAD_FARM = `QA Lead Farm ${uniqueEt()}`;
await setValue(byId("ask_farm"), LEAD_FARM);
await setValue(byId("ask_city"), "Okara");
await setValue(byId("ask_animals"), "Recipients");
await setValue(byId("ask_animal_count"), "40");
// The breeds are chips from the breed list (DEC-178): Sahiwal if the list has it, else its first breed.
await until(async () => await evaluate(`!!document.querySelector('#ask_breed input[data-breed]:not([data-breed="Not sure"])')`), 10000);
const LEAD_BREED = await evaluate(`(() => { const all = [...document.querySelectorAll('#ask_breed input[data-breed]')].map((i) => i.dataset.breed).filter((b) => b !== 'Not sure');
  return all.includes('Sahiwal') ? 'Sahiwal' : (all[0] ?? 'Not sure'); })()`);
await evaluate(`document.querySelector('#ask_breed input[data-breed=${JSON.stringify(LEAD_BREED)}]')?.click(); true`);
await setValue(byId("ask_service"), "Embryo transfer");
await setValue(byId("ask_pregnancies"), "7");
await evaluate(`document.querySelector('[data-ask-form] button[type=submit]').click(); true`);
check("a number that cannot be reached is refused, and the page says which to give", await waitText(/Give a phone number we can reach/, 10000), (await text()).slice(-300));
refused.length = 0;  // the refusal above was the point
await setValue(byId("ask_phone"), "0300-1234567");
await evaluate(`(() => { const f = document.querySelector('[data-ask-form]'); f.requestSubmit(); f.requestSubmit(); return true; })()`);
check("sends the lead with a name, an email, a number and the farm (FR1.25, DEC-171)", await until(async () => await evaluate("!!document.querySelector('[data-ask-sent]')"), 10000), (await text()).slice(-300));
await shot("8a_visitor_asks");
await signIn("admin", ADMIN_PASSWORD);
await open("/dashboard", /The programme today/);
check("the lead reaches the administrator's home (FR1.25, CI-9)",
  typeof waitingBefore === "number" && await until(async () => (await messagesFigure()) === waitingBefore + 1, 15000),
  `before ${waitingBefore}; now: ${await messagesFigure()}`);
await evaluate(`[...document.querySelectorAll('button[aria-label^="Alerts"]')][0]?.click(); true`);
check("and the bell names it, with a link that opens Messages (CI-9)",
  await until(async () => /messages? from visitors/i.test(await text()), 10000)
  && await evaluate(`[...document.querySelectorAll('header a')].some((a) => a.getAttribute('href') === '/messages')`),
  await evaluate(`document.querySelector('[data-bell-list]')?.innerText.slice(0, 300) ?? 'no bell list'`));
await open("/messages", /Leads from the public page/);
const askedCards = `[...document.querySelectorAll('[data-inquiry]')].filter((d) => d.textContent.includes(${JSON.stringify(ASKED)}))`;
await until(async () => (await evaluate(`${askedCards}.length`)) > 0, 10000);
const askedCard = await evaluate(`(() => { const c = ${askedCards}; const d = c[0]; return { count: c.length, text: d?.textContent ?? '', links: [...(d?.querySelectorAll('a') ?? [])].map((a) => a.getAttribute('href')) }; })()`);
check("it reaches the administrator once, with WhatsApp and email to answer (FR1.25, REL-9)", askedCard.count === 1 && /QA Visitor/.test(askedCard.text)
  && askedCard.links.includes("https://wa.me/923001234567") && askedCard.links.some((h) => h.startsWith("mailto:qa_visitor@ovulite-qa.org")), JSON.stringify(askedCard));
await shot("8a_admin_messages");
check("the table shows the farm, the animals, the breed, the service and the pregnancies (DEC-171)",
  [LEAD_FARM, "Okara", "Recipient cows", "about 40", LEAD_BREED, "Embryo transfer"].every((w) => askedCard.text.includes(w)), askedCard.text.slice(0, 300));
// The administrator makes a client from the lead: the form is filled from it; the server gives the code CL-n.
await evaluate(`${askedCards}[0].querySelector('[data-make-client]').click(); true`);
await until(async () => await evaluate("!!document.querySelector('[data-lead-client-form]')"), 10000);
const leadForm = await evaluate(`({ name: ${byId("lead_client_name")}.value, farm: ${byId("lead_client_farm")}.value })`);
check("the client form opens filled from the lead", leadForm.name === LEAD_FARM && leadForm.farm === LEAD_FARM, JSON.stringify(leadForm));
await evaluate(`document.querySelector('[data-lead-client-form] button[type=submit]').click(); true`);
const madeCode = await until(async () => await evaluate(`document.querySelector('[data-lead-made]')?.dataset.leadMade ?? ''`), 10000)
  ? await evaluate(`document.querySelector('[data-lead-made]').dataset.leadMade`) : "";
const madeClient = (await api("GET", `/clients/?search=${encodeURIComponent(madeCode)}`)).data?.items?.[0];
check("and saves the client with the next code CL-n, the farm registered with it, the lead marked as the client (DEC-171)",
  /^CL-\d+$/.test(madeCode) && madeClient?.name === LEAD_FARM && madeClient?.farms?.includes(LEAD_FARM)
  && await until(async () => (await evaluate(`${askedCards}[0]?.textContent ?? ''`)).includes(`Client ${madeCode}`), 10000),
  `${madeCode} ${JSON.stringify(madeClient?.farms)}`);
await shot("8a_lead_made_client");
// The client's new farm is in the Farms table, registered, before any record names it (owner, 10 December).
await open("/farms", /Farms/);
check("the new client's farm is listed under Farms, registered, with no records yet",
  await until(async () => await evaluate(`[...document.querySelectorAll('table')].find((t) => t.caption?.textContent.trim() === "Farms")?.innerText.includes(${JSON.stringify(LEAD_FARM)}) ?? false`), 20000));
check("no request was refused", refused.length === 0, refused.join(", "));

// ── 4c. Matching an embryo to a recipient (SRS Module 11, UC-12; DEC-152) ──
journey = "Matching";
refused.length = 0;
await api("POST", "/embryos/", { origin: "Brought in", stage: 7, grade: 1, status: "Transferable", fresh_or_frozen: "Fresh", notes: "Journey: matching" });
await signIn("qa_vet", PASSWORD);
await open("/matching", /Matching/);
const matchStatus = (await api("GET", "/matching/status")).data;
const matchBanner = await until(async () => await evaluate(`document.querySelector('[data-matching]')?.dataset.matching ?? ''`), 15000) ? await evaluate(`document.querySelector('[data-matching]').dataset.matching`) : "";
check("while the model does no better than chance, the page says ranking is not offered and why (FR11.12)",
  matchBanner === (matchStatus?.available ? "available" : "unavailable") && (matchStatus?.available || /did not clearly beat chance|No pregnancy model is installed/.test(await text())), matchBanner);
check("and offers no ranking button then", Boolean(matchStatus?.available) === await evaluate(`[...document.querySelectorAll('[data-matching-form] button')].some((b) => /Rank them/.test(b.textContent))`));
await until(async () => (await evaluate(`${byId("match_embryo")}.options.length`)) > 1, 15000);
const matchEmbryo = await evaluate(`[...${byId("match_embryo")}.options].find((o) => o.value)?.value ?? ''`);
await setValue(byId("match_embryo"), matchEmbryo);
await evaluate(`document.querySelector('[data-matching-form] button[type=submit]').click(); true`);
const listedByPage = await until(async () => Number(await evaluate(`document.querySelector('[data-eligible]')?.dataset.eligible ?? -1`)) >= 0, 40000);
const matchAnswer = (await api("GET", `/matching/candidates?embryo_id=${matchEmbryo}&on_date=${await evaluate(`${byId("match_day")}.value`)}`)).data;
check("lists the eligible recipients with what is recorded, and everyone left out with the reason (FR11.8, FR4.15)",
  listedByPage && Number(await evaluate(`document.querySelector('[data-eligible]').dataset.eligible`)) === matchAnswer?.eligible?.length
    && Number(await evaluate(`document.querySelector('[data-left-out]')?.dataset.leftOut ?? 0`)) === matchAnswer?.left_out?.length && matchAnswer.left_out.every((r) => r.reason),
  `${matchAnswer?.eligible?.length} eligible, ${matchAnswer?.left_out?.length} left out`);
await shot("8c_matching");
check("no request was refused", refused.length === 0, refused.join(", "));

// ── 4c-2. Recording, correcting, voiding and retiring on screen (SRS FR4.1, FR2.12, FR2.13, FR2.46, FR2.47, FR4.10; DEC-154) ──
journey = "Corrections on screen";
refused.length = 0;
const fixBox = (name) => `document.querySelector('[data-correct="${name}"]')`;
const openFix = async (name) => { await until(async () => await evaluate(`!!${fixBox(name)}`), 15000); await evaluate(`${fixBox(name)}.open = true; true`); await sleep(300); };
const saveFix = async (name) => { await evaluate(`${fixBox(name)}.querySelector('[data-correct-save]').click(); true`); await sleep(1500); };
const fixCow = (await api("POST", "/recipients/", { tag_id: `FIX-${uniqueEt()}` })).data.recipient_id;
const fixTransfer = (await api("POST", "/transfers/", { et_number: uniqueEt(), et_date: iso(-40), recipient_id: fixCow })).data.transfer_id;
await api("POST", `/vet/transfers/${fixTransfer}/pregnancy-checks`, { check_date: iso(-8), result: "Recheck", method: "Ultrasound" });
await signIn("qa_vet", PASSWORD);
await open(`/recipients/${fixCow}?tab=evaluations`, /Record an evaluation/i);
check("nothing is chosen in advance, and an evaluation cannot be saved without its date and decision (FR4.1, USE-2)",
  await evaluate(`${byId("evSaveBtn")}.disabled && ${byId("ev_date")}.value === '' && ${byId("ev_eligibility")}.value === ''`));
for (const [field, value] of [["ev_date", iso(-41)], ["ev_eligibility", "Acceptable"], ["ev_cl", "present"]]) await setValue(byId(field), value);
await until(async () => await evaluate(`!!${byId("ev_cl_mm")}`));
for (const [field, value] of [["ev_cl_side", "Left"], ["ev_cl_mm", "16.25"], ["ev_cl_quality", "Good"], ["ev_p4", "3.6"], ["ev_bcs", "3.25"]]) await setValue(byId(field), value);
await evaluate(`${byId("evSaveBtn")}.click(); true`);
const evaluated = async () => (await api("GET", `/vet/recipients/${fixCow}/evaluations`)).data?.[0];
await until(async () => Boolean(await evaluated()), 10000);
let seen = await evaluated();
check("the veterinarian records a recipient's evaluation, its progesterone and a quarter-point body condition kept as written (FR4.1)",
  Number(seen?.body_condition_score) === 3.25 && Number(seen?.progesterone_ng_ml) === 3.6 && Number(seen?.cl_diameter_mm) === 16.25 && seen?.eligibility === "Acceptable", JSON.stringify(seen)?.slice(0, 200));
check("and the list shows it with no reload", await waitText(/16\.25 mm/, 10000));
await shot("8c2_evaluation");
await openFix("evaluation");
await setValue(byId("fix-evaluation-progesterone_ng_ml"), "4.2");
await saveFix("evaluation");
check("corrects it where it is shown (FR2.46)", await until(async () => Number((await evaluated())?.progesterone_ng_ml) === 4.2, 10000));
await open(`/recipients/${fixCow}`, /Identity/);
await openFix("recipient");
await setValue(byId("fix-recipient-parity"), "3");
await setValue(byId("fix-recipient-breed"), "Sahiwal");
await saveFix("recipient");
check("completes the recipient's own details (FR2.2)", await until(async () => { const r = (await api("GET", `/recipients/${fixCow}`)).data; return r?.parity === 3 && r?.breed === "Sahiwal"; }, 10000));
await open(`/transfers/${fixTransfer}`, /Pregnancy follow-up/);
await openFix("check");
promptAnswers.push("Read again: the first reading was wrong");
await setValue(byId("fix-check-result"), "Open");
await saveFix("check");
const checksOf = async () => (await api("GET", `/vet/transfers/${fixTransfer}/outcome-chain`)).data?.checks ?? [];
check("corrects a pregnancy check, giving the reason the server asks for (FR2.46)", await until(async () => (await checksOf())[0]?.result === "Open", 10000), promptAnswers.join("|"));
promptAnswers.length = 0;
await open(`/transfers/${fixTransfer}`, /Pregnancy follow-up/);
await openFix("check");
promptAnswers.push("Entered for the wrong cow");
await evaluate(`${fixBox("check")}.querySelector('[data-correct-void]').click(); true`);
check("and voids one entered in error, with the reason (FR2.47)", await until(async () => (await checksOf()).length === 0, 10000));
await openFix("transfer");
promptAnswers.push("A transfer that was not done");
await evaluate(`${fixBox("transfer")}.querySelector('[data-correct-void]').click(); true`);
const voidedNow = async () => ((await api("GET", "/admin/voided?page_size=100")).data?.items ?? []).map((v) => JSON.stringify(v)).join(" ");
check("voids a transfer entered in error; it leaves the list and stays for administrators (FR2.47)",
  await until(async () => (await path()) === "/transfers", 10000) && /A transfer that was not done/.test(await voidedNow()) && /Entered for the wrong cow/.test(await voidedNow()));
// Void instead of delete (migration 026, DEC-98): an OPU session entered in error is voided where it is shown, with a
// reason, by the veterinarian who records OPU (DEC-178, DEC-187); it is kept for administrators only.
const mistaken = await api("POST", "/opu-sessions/", { donor_id: 1, opu_date: iso(-2) }, admin);
await open(`/opu/${mistaken.data?.opu_id}`, /Collection/);
await openFix("OPU session");
promptAnswers.push("entered twice (journey)");
await evaluate(`${fixBox("OPU session")}.querySelector('[data-correct-void]').click(); true`);
check("voids an OPU session entered in error on its page, with the reason; the laboratory reads it no more and administrators keep it (FR2.47)",
  mistaken.status === 201 && await until(async () => /entered twice \(journey\)/.test(await voidedNow()), 10000)
  && (await api("GET", `/opu-sessions/${mistaken.data?.opu_id}`, undefined, lab)).status === 404
  && (await api("GET", "/admin/voided", undefined, lab)).status === 403,
  `${mistaken.status}, now at ${await path()}, read by the laboratory ${(await api("GET", `/opu-sessions/${mistaken.data?.opu_id}`, undefined, lab)).status}, prompts left ${promptAnswers.length}`);
const protocolName = `Journey protocol ${uniqueEt()}`;
await open("/treatments/protocols", /New protocol/);
await setValue(byId("protocol_name"), protocolName);
await setValue(byId("protocol_type"), "Natural heat");
await evaluate(`document.querySelector('[data-new-protocol] button[type=submit]').click(); true`);
const protocolNow = async () => { for (let page = 1; page < 4; page++) { const r = (await api("GET", `/protocols/?page=${page}&page_size=100`)).data; const p = r?.items?.find((x) => x.name === protocolName); if (p) return p; } return undefined; };
check("the veterinarian adds a protocol (FR4.10)", await until(async () => (await protocolNow())?.protocol_type === "Natural heat", 10000));
await openFix("protocol");
await setValue(byId("fix-protocol-active"), "no");
await saveFix("protocol");
check("and retires it: it stays on record (FR2.13)", await until(async () => (await protocolNow())?.active === false, 10000));
await open("/transfers/new", /Protocol/);
await sleep(1500);
check("a retired protocol is offered on no form", !(await evaluate(`[...document.querySelectorAll('option')].some((o) => o.textContent.trim() === ${JSON.stringify(protocolName)})`))
  && await evaluate(`[...document.querySelectorAll('option')].length > 5`));
check("no request was refused, but the correction that asked for its reason", refused.every((r) => /^422 \/vet\/pregnancy-checks\//.test(r)) && refused.length <= 1, refused.join(", "));
refused.length = 0;
await signIn("admin", ADMIN_PASSWORD);
const technicianName = `Journey Technician ${uniqueEt()}`;
await open("/settings", /Technicians/);
await until(async () => await evaluate(`!!${byId("technician_name")}`));
await setValue(byId("technician_name"), technicianName);
await evaluate(`${byId("technician_name")}.form.requestSubmit(); true`);
check("the administrator adds a technician (FR2.12)", await waitText(new RegExp(technicianName), 10000));
await openFix("technician");
const technicianId = await evaluate(`[...${byId("fix-technician-which")}.options].find((o) => o.textContent.startsWith(${JSON.stringify(technicianName)}))?.value ?? ''`);
await setValue(byId("fix-technician-which"), technicianId);
await sleep(300);
await setValue(byId("fix-technician-active"), "no");
await saveFix("technician");
check("and retires them (FR2.13)", await until(async () => (await api("GET", `/technicians/${technicianId}`)).data?.active === false, 10000));
await signIn("qa_lab", PASSWORD);
const fixEmbryo = (await api("POST", "/embryos/", { origin: "Brought in", stage: 7, grade: 1, status: "Transferable", fresh_or_frozen: "Fresh", notes: "Journey: void" })).data.embryo_id;  // as the administrator: the lab's own token has been idle
await open(`/embryos/${fixEmbryo}`, /Development observations/);
await openFix("embryo");
promptAnswers.push("Recorded twice in the journey");
await evaluate(`${fixBox("embryo")}.querySelector('[data-correct-void]').click(); true`);
check("the embryologist voids an embryo recorded twice (FR2.47)", await until(async () => (await path()) === "/embryos", 10000) && (await api("GET", `/embryos/${fixEmbryo}`)).status === 404, `embryo ${fixEmbryo}`);
promptAnswers.length = 0;
check("no request was refused", refused.length === 0, refused.join(", "));

// ── 4d. Viewing as a role (SRS FR1.26; DEC-153) ──
journey = "Viewing as a role";
refused.length = 0;
await signIn("admin", ADMIN_PASSWORD);
await open("/settings", /View as a role/);
await evaluate(`[...document.querySelectorAll('[data-view-as] button')].find((b) => /Veterinarian/i.test(b.textContent))?.click(); true`);
check("an administrator opens the application as a veterinarian, and every screen says so (FR1.26)",
  await until(async () => (await evaluate(`document.querySelector('[data-viewing-as]')?.dataset.viewingAs ?? ''`)) === "veterinarian", 20000)
  && await until(async () => /Today in the field/.test(await text()), 20000), (await text()).slice(0, 160));
await open("/lab/batches", /./);  // the laboratory's; the OPU is the vet's since DEC-178
check("what the role may not open is refused as it is to the role", await until(async () => /does not have access|do not have access|don't have access/i.test(await text()), 10000), (await text()).slice(0, 200));
await open("/recipients", /Recipients/);
check("and nothing can be changed", await evaluate(`document.querySelector('[data-viewing-as]') !== null`)
  && (await evaluate(`fetch(${JSON.stringify(API)} + "/recipients/", { method: "POST", headers: { "Content-Type": "application/json", "X-Ovulite-View-As": "veterinarian" }, body: "{}" }).then((r) => r.status)`)) >= 401);
refused.length = 0;
await evaluate(`[...document.querySelectorAll('[data-viewing-as] button')][0]?.click(); true`);
check("stopping brings the administrator back", await until(async () => (await path()) === "/settings" && /View as a role/.test(await text()), 20000));
check("no request was refused", refused.length === 0, refused.join(", "));

// ── 5a0. Entering results (owner, 25 November, DEC-146) ──
journey = "Entering results";
refused.length = 0;
await signIn("qa_vet", PASSWORD);
await open("/pregnancy/results", /Enter results/);
await until(async () => /\d of [\d,]+ transfers/.test(await evaluate("document.querySelector('[data-results-count]')?.innerText ?? ''")), 20000);
const dueRows = await evaluate("[...document.querySelectorAll('[data-result-row]')].map((r) => !!r.querySelector('[data-result-due]'))");
check("the page opens on the checks due now, each saying which (DEC-203)",
  (await evaluate("document.querySelector('[data-results-shown]').value")) === "due" && dueRows.every(Boolean), JSON.stringify(dueRows.length));
await setValue("document.querySelector('[data-results-shown]')", "open");
await until(async () => await evaluate("!!document.querySelector('[data-result-row]')"), 20000);
const resultRow = () => evaluate(`(() => { const r = document.querySelector('[data-result-row]'); return r ? { et: r.dataset.resultRow, pc1: r.querySelector('[data-pc1]').innerText, pc2: r.querySelector('[data-pc2]').innerText } : null; })()`);
const firstRow = await resultRow();
check("each transfer is listed with its checks as recorded, and nothing is chosen in advance (FR4.13)",
  /Open \(not pregnant\)/.test(firstRow?.pc1 ?? "") && (await evaluate(`[...document.querySelectorAll('[data-result-row] select')].every((s) => s.value === '')`)), JSON.stringify(firstRow));
await evaluate(`(() => { const s = document.querySelector('[data-result-row] select'); const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value').set; set.call(s, 'Recheck'); s.dispatchEvent(new Event('change', { bubbles: true })); return true; })()`);
await setValue("document.querySelector('[data-results-form] input[maxlength=\"500\"]')", "Journey: checked again");
await evaluate(`document.querySelector('[data-results-form] input[maxlength="500"]').focus(); true`);
await send("Input.dispatchKeyEvent", { type: "keyDown", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13, text: "\r" });
await send("Input.dispatchKeyEvent", { type: "keyUp", key: "Enter", code: "Enter", windowsVirtualKeyCode: 13 });
check("Enter saves, with no mouse, and says the old value is kept (FR2.46)",
  await until(async () => /1 transfer saved/.test(await evaluate(`document.querySelector('[data-results-saved]')?.innerText ?? ''`)), 15000), (await text()).slice(0, 200));
const changedCase = (await api("GET", `/transfers/?et_number=${firstRow?.et}`)).data?.items?.[0];
const keptOf = (await api("GET", `/corrections/?transfer_id=${changedCase?.transfer_id}`)).data;
check("the case holds the new result and the correction keeps the old one with the reason (FR2.46)",
  changedCase?.pc1_result === "Recheck" && JSON.stringify(keptOf).includes("Journey: checked again") && JSON.stringify(keptOf).includes('"Open"'), JSON.stringify(keptOf).slice(0, 200));
await shot("8b_enter_results");
await sleep(11000);  // the client replays a same write within 10 s (REL-9)
await api("POST", "/vet/results", { reason: "Journey: put back", changes: [{ transfer_id: changedCase?.transfer_id, pc1_result: "Open" }] });
check("no request was refused", refused.length === 0, refused.join(", "));

// ── 5a. Accounts and data entry (Phase 4a: SRS FR1.11, FR1.18, FR2.1, FR2.7, FR2.8, FR2.12) ──
journey = "Accounts and data entry";
const p4 = uniqueEt();
// FR1.11: an address already used, in other capitals, is refused at sign-up, and the page says why.
await forgetSession();
await open("/signup", /Why are you signing up/);
await setValue("document.querySelector('input[autocomplete=name]')", `QA Same Address ${p4}`);
await setValue("document.querySelector('input[type=email]')", "QA_LAB@OVULITE-QA.ORG");
await setValue(byId("signup_reason"), "QA: the same address in capitals");
await setValue("document.querySelector('input[placeholder^=\"Password\"]')", PASSWORD);
await setValue("document.querySelector('input[placeholder=\"Confirm password\"]')", PASSWORD);
await evaluate("(() => { document.querySelector('form button[type=submit]').click(); return true; })()");
const sameAddress = await waitText(/already exists, in whatever letter case/, 10000);
const sameAddressAccounts = await api("GET", `/admin/users?search=${encodeURIComponent(`QA Same Address ${p4}`)}&page_size=100`);
check("a sign-up with an address already used, in other capitals, is refused and says why (FR1.11)",
  sameAddress && (sameAddressAccounts.data?.items ?? []).length === 0, (await text()).slice(0, 200));

// FR1.18: an administrator approves a sign-up with a note; the note stays on the account.
const pendingName = `qa_p4a_${p4}`;
await api("POST", "/auth/register", { username: pendingName, password: PASSWORD, email: `${pendingName}@ovulite-qa.org`,
  full_name: "QA Pending", signup_reason: "QA: an approval with a note" }, { "Content-Type": "application/json" });
await signIn("admin", ADMIN_PASSWORD);
await open("/settings/users", /Invite a member of staff/);
await setValue("document.querySelector('input[placeholder=\"Search username, name or email\"]')", pendingName);
const pendingRow = `[...document.querySelectorAll('tr')].find(r => r.textContent.includes(${JSON.stringify(pendingName)}))`;
await until(async () => await evaluate(`!!(${pendingRow}) && /Approve/.test(${pendingRow}.textContent)`));
promptAnswers.push("Known QA client, farm visited");
await evaluate(`(() => { const b = [...${pendingRow}.querySelectorAll('button')].find(x => x.textContent.trim() === 'Approve');
  if (!b) return false; b.click(); return true; })()`);
const noteShown = await until(async () => /Note: Known QA client, farm visited/.test(
  await evaluate("[...document.querySelectorAll('[data-approval-note]')].map(e => e.innerText).join(' | ')")), 10000);
const approvedRow = ((await api("GET", `/admin/users?search=${pendingName}&page_size=100`)).data?.items ?? [])
  .find((u) => u.username === pendingName);
check("an administrator approves a sign-up with a note, and the account shows it (FR1.18)",
  noteShown && approvedRow?.approval_status === "approved" && approvedRow?.approval_note === "Known QA client, farm visited",
  JSON.stringify(approvedRow ?? {}).slice(0, 200));

// FR2.12: the embryologist keeps the semen suppliers' list; the sire form offers what is on it, never typed.
await signIn("qa_lab", PASSWORD);
const labP4 = { Authorization: `Bearer ${await login("qa_lab", PASSWORD)}`, "Content-Type": "application/json" };
await open("/settings", /What the laboratory's forms choose from/);
const supplier = `QA Supplier ${p4}`;
const supplierList = "document.querySelector('[data-controlled-list=semen_supplier]')";
await setValue(`${supplierList}.querySelector('input')`, supplier);
await evaluate(`(() => { ${supplierList}.querySelector('button[type=submit]').click(); return true; })()`);
const supplierListed = await until(async () => (await evaluate(`${supplierList}?.innerText ?? ''`)).includes(supplier), 10000);
check("the embryologist adds a semen supplier to its list in Settings (FR2.12)", supplierListed);
// The register form's role buttons (aria-pressed), not the sidebar's links of the same names.
const pickKind = (label) => evaluate(`(() => { const b = [...document.querySelectorAll('button[aria-pressed]')].find(x => x.textContent.startsWith(${JSON.stringify(label)}));
  if (!b) return false; b.click(); return true; })()`);
const sireForm = async () => {
  await open("/animals/new", /Register an animal/);
  await pickKind("Sire");
  await until(async () => await evaluate("!!document.getElementById('semen_supplier') && document.getElementById('semen_supplier').options.length > 1"), 10000);
  return evaluate("[...document.getElementById('semen_supplier').options].map(o => o.value)");
};
const offered = await sireForm();
const sireName = `QA Listed Bull ${p4}`;
await setValue(byId("sire_name"), sireName);
await setValue(byId("semen_supplier"), supplier);
await clickButton("/^Review$/");
await waitText(/Review before saving/);
await clickButton("/Save sire/");
await until(async () => /^\/animals\/sire-\d+$/.test(await path()), 15000);
const sireId = /sire-(\d+)$/.exec(await path())?.[1];
const savedSire = sireId ? await api("GET", `/sires/${sireId}`) : { data: null };
check("the sire form offers it and saves the sire with it (FR2.12)",
  offered.includes(supplier) && savedSire.data?.semen_supplier === supplier, `${offered.join(", ").slice(0, 160)} | ${savedSire.data?.semen_supplier}`);
await open("/settings", /What the laboratory's forms choose from/);
await until(async () => (await evaluate(`${supplierList}?.innerText ?? ''`)).includes(supplier));
await evaluate(`(() => { const li = [...${supplierList}.querySelectorAll('li')].find(l => l.textContent.includes(${JSON.stringify(supplier)}));
  const b = li && [...li.querySelectorAll('button')].find(x => /Retire/.test(x.textContent)); if (!b) return false; b.click(); return true; })()`);
const retiredShown = await until(async () => await evaluate(`[...${supplierList}.querySelectorAll('li')].some(l => l.textContent.includes(${JSON.stringify(supplier)}) && /Bring back/.test(l.textContent))`), 10000);
const offeredAfter = await sireForm();
const keptSire = sireId ? await api("GET", `/sires/${sireId}`) : { data: null };
const offList = await api("POST", "/sires/", { name: `QA Unlisted Bull ${p4}`, semen_supplier: "Not on any list" }, labP4);
check("retired, it is no longer offered; the sire saved with it keeps it; a value off the list is refused (FR2.12)",
  retiredShown && !offeredAfter.includes(supplier) && keptSire.data?.semen_supplier === supplier && offList.status === 422,
  `${offeredAfter.join(", ").slice(0, 120)} | ${keptSire.data?.semen_supplier} | ${offList.status}`);

// FR2.1: one donor per tag and farm: the same tag at another farm is another donor; at the same farm it is refused.
const donorTag = `QA-DON-${p4}`;
// Since Phase 4b (FR2.33) a farm is chosen from the farms register, never typed: the two farms are registered.
for (const name of ["QA Farm North", "QA Farm South"]) await api("POST", "/laboratories/", { name, site_type: "Farm" });
const registerDonor = async (farm) => {
  await open("/animals/new", /Register an animal/);
  await pickKind("Donor");
  await until(async () => await evaluate("!!document.getElementById('animal_tag')"));
  await setValue(byId("animal_tag"), donorTag);
  // The register loads with the page: wait until it offers the farm, or the choice falls back to "No farm" unseen.
  await until(async () => await evaluate(`[...(${byId("donor_farm")}?.options ?? [])].some((o) => o.value === ${JSON.stringify(farm)})`), 15000);
  await setValue(byId("donor_farm"), farm);
  await until(async () => (await evaluate(`${byId("donor_farm")}?.value`)) === farm, 5000);
  await clickButton("/^Review$/");
  await waitText(/Review before saving/);
  await clickButton("/Save donor/");
  await until(async () => /^\/animals\/donor-\d+$/.test(await path()) || /Not saved:/.test(await text()), 15000);
  return { path: await path(), text: await text() };
};
const north = await registerDonor("QA Farm North");
const south = await registerDonor("QA Farm South");
const northAgain = await registerDonor("QA Farm North");
const donorsWithTag = ((await api("GET", `/donors/?search=${encodeURIComponent(donorTag)}&page_size=100`, undefined, labP4)).data?.items ?? [])
  .filter((d) => d.tag_id === donorTag);
check("the same donor tag at two farms is two donors (FR2.1)",
  /donor-\d+$/.test(north.path) && /donor-\d+$/.test(south.path) && north.path !== south.path, `${north.path} | ${south.path}`);
check("the same tag at the same farm again is refused, and the form says why (FR2.1)",
  /Not saved: Donor with tag 'QA-DON-\d+' at QA Farm North already exists/.test(northAgain.text) && donorsWithTag.length === 2,
  `${northAgain.text.match(/Not saved:[^\n]*/)?.[0]} | ${donorsWithTag.map((d) => d.farm_location).join(", ")}`);

// FR2.7 and FR2.8: a case found by the recipient's earlier tag, and narrowed by client, farm and dates.
const oldTag = `QA-OLDTAG-${p4}`;
const newTag = `QA-NEWTAG-${p4}`;
const farmP4 = `QA Search Farm ${p4}`;
const cowP4 = await api("POST", "/recipients/", { tag_id: oldTag });
const clientP4 = await api("POST", "/clients/", { name: `QA Search Client ${p4}` });
await api("POST", "/laboratories/", { name: farmP4, site_type: "Farm" });
const etP4 = uniqueEt();
const protocolP4 = ((await api("GET", "/protocols/?page_size=100")).data?.items ?? [])
  .find((p) => p.protocol_type !== "Natural heat" && p.active !== false);
const caseP4 = await api("POST", "/transfers/", { et_number: etP4, et_date: iso(-45), recipient_id: cowP4.data?.recipient_id,
  farm_location: farmP4, client_id: clientP4.data?.client_id, protocol_id: protocolP4?.protocol_id });
const renamedCow = await api("PUT", `/recipients/${cowP4.data?.recipient_id}`, { tag_id: newTag });
await signIn("qa_vet", PASSWORD);
await open("/transfers", /Embryo Transfers/);
const rowsShown = () => evaluate("[...document.querySelectorAll('tbody tr')].map(r => r.innerText.replace(/\\s+/g, ' '))");
const findCase = async (term) => {
  await setValue("document.querySelector('[data-case-search]')", term);
  await until(async () => (await evaluate("document.querySelector('[data-case-found]')?.innerText ?? ''")).includes(term), 15000);
  // The server answers the search at once; the list itself (every transfer, page by page) can take longer to load.
  await until(async () => (await rowsShown()).some((r) => r.includes(String(etP4))), 20000);
  await sleep(300);
  return { found: await evaluate("document.querySelector('[data-case-found]')?.innerText ?? ''"), rows: await rowsShown() };
};
const byOldTag = await findCase(oldTag.toLowerCase());
check("a case is found by the recipient's earlier tag on the case list (FR2.7)",
  caseP4.status === 201 && renamedCow.status === 200 && /^1 case matches/.test(byOldTag.found)
  && byOldTag.rows.length === 1 && byOldTag.rows[0].includes(String(etP4)) && byOldTag.rows[0].includes(newTag),
  `${caseP4.status} ${renamedCow.status} | ${byOldTag.found} | ${byOldTag.rows.join(" / ").slice(0, 200)}`);
const byClient = await findCase(`QA Search Client ${p4}`);
check("and by the client's name (FR2.7)", /^1 case matches/.test(byClient.found) && byClient.rows.length === 1, byClient.found);
await setValue("document.querySelector('[data-case-search]')", "");
await until(async () => !(await evaluate("location.search")).includes("find="), 5000);
await until(async () => await evaluate("!!document.querySelector('[data-filter=client]')"), 10000);
await setValue("document.querySelector('[data-filter=client]')", String(clientP4.data?.client_id));
await sleep(800);
const byClientFilter = await rowsShown();
check("the client filter leaves that client's cases only (FR2.8)",
  byClientFilter.length === 1 && byClientFilter[0].includes(String(etP4)), byClientFilter.join(" / ").slice(0, 200));
// With the protocol and the result too: each filter narrows what the others left.
await setValue("document.querySelector('[data-filter=protocol]')", protocolP4?.name ?? "");
await sleep(800);
const withProtocol = await rowsShown();
await setValue("document.querySelector('[data-filter=outcome]')", "pregnant");
await sleep(800);
const withPregnant = await rowsShown();
await setValue("document.querySelector('[data-filter=outcome]')", "no_result");
await sleep(800);
const withNoResult = await rowsShown();
check("client, protocol and result combine: the case stays under its protocol and No result yet, not under Pregnant (FR2.8)",
  Boolean(protocolP4) && withProtocol.length === 1 && withProtocol[0].includes(String(etP4))
  && !withPregnant.some((r) => r.includes(String(etP4))) && withNoResult.length === 1 && withNoResult[0].includes(String(etP4)),
  `${protocolP4?.name} | ${withProtocol.length} | ${withPregnant.join(" / ").slice(0, 80)} | ${withNoResult.length}`);
// The ET team's list asks the server with farm and dates together.
await signIn("qa_vet", PASSWORD);
await open("/transfers/manage", /Search transfers|ET number, recipient tag/);
await until(async () => await evaluate(`[...document.querySelectorAll('[data-filter=farm] option')].some(o => o.value === ${JSON.stringify(farmP4)})`), 15000);
const manageRows = () => evaluate("[...document.querySelectorAll('tbody tr')].map(r => r.innerText.replace(/\\s+/g, ' '))");
await setValue("document.querySelector('[data-filter=farm]')", farmP4);
await until(async () => (await manageRows()).some((r) => r.includes(String(etP4))), 10000);
const farmOnly = await manageRows();
await setValue("document.querySelector('[data-filter=from]')", iso(-30));
await until(async () => !(await manageRows()).some((r) => r.includes(String(etP4))), 10000);
const afterFrom = await manageRows();
await setValue("document.querySelector('[data-filter=from]')", iso(-60));
await setValue("document.querySelector('[data-filter=to]')", iso(-40));
await until(async () => (await manageRows()).some((r) => r.includes(String(etP4))), 10000);
const inRange = await manageRows();
check("farm and dates combine on the ET team's list: the case is in its farm, out after its date, in its range (FR2.8)",
  farmOnly.length === 1 && farmOnly[0].includes(String(etP4)) && !afterFrom.some((r) => r.includes(String(etP4)))
  && inRange.length === 1 && inRange[0].includes(String(etP4)),
  `${farmOnly.length} | ${afterFrom.join(" / ").slice(0, 80)} | ${inRange.length}`);
await shot("phase4a-transfers-filtered");
// FR2.16: heat observed is Unknown, Yes or No; a transfer saved without it is Unknown, and an edit sets a recorded
// answer back to Unknown (the form left the field out, which kept the old answer).
const heatOf = async () => (await api("GET", `/transfers/${caseP4.data?.transfer_id}`)).data?.heat_observed;
const heatField = () => evaluate(`${byId("heat_observed")}?.value ?? 'missing'`);
const saveHeat = async (value, expected) => {
  await open(`/transfers/${caseP4.data?.transfer_id}/edit`, /Update Transfer/);
  await until(async () => (await evaluate(`${byId("et_date")}?.value`)) === iso(-45), 10000);
  const before = await heatField();
  await setValue(byId("heat_observed"), value);
  await evaluate(`${byId("saveBtn")}.click(); true`);
  await until(async () => (await heatOf()) === expected, 10000);
  return { before, after: await heatOf() };
};
const heatYes = await saveHeat("true", true);
const heatBack = await saveHeat("", null);
check("heat observed starts Unknown, is saved as Yes, and an edit sets it back to Unknown (FR2.16)",
  heatYes.before === "" && heatYes.after === true && heatBack.before === "true" && heatBack.after === null,
  JSON.stringify({ heatYes, heatBack }));

// ── 5b. The import and the records' safeguards (Phase 4b: SRS FR2.26, FR2.33, FR2.47 to FR2.50) ──
journey = "Import and safeguards";
const p4b = uniqueEt();
// FR2.26: the embryologist imports only once an administrator makes them a data manager.
await signIn("qa_lab", PASSWORD);
await open("/data/import", /data import|Data Import|Inspect/);
const labMenu4b = await evaluate("[...document.querySelectorAll('nav a')].map(a => a.textContent.trim())");
check("an embryologist who is not a data manager cannot open the import screen, and has no Imports in the menu (FR2.26)",
  /data import \(administrators and data managers\)/i.test(await text()) && !labMenu4b.includes("Imports"),
  `${(await text()).slice(0, 160)} | ${labMenu4b.join(", ").slice(0, 160)}`);
await signIn("admin", ADMIN_PASSWORD);
await open("/settings/users", /Invite a member of staff/);
await setValue("document.querySelector('input[placeholder=\"Search username, name or email\"]')", "qa_lab");
const labRow4b = `[...document.querySelectorAll('tr')].find(r => r.textContent.includes('qa_lab@'))`;
await until(async () => await evaluate(`!!(${labRow4b})`));
await evaluate(`(() => { const b = [...${labRow4b}.querySelectorAll('button')].find(x => x.getAttribute('aria-label') === 'Edit'
  || x.title === 'Edit' || /Edit/.test(x.textContent)); if (!b) return false; b.click(); return true; })()`);
await until(async () => await evaluate("!!document.querySelector('[data-data-manager] input')"), 10000);
await evaluate("(() => { const box = document.querySelector('[data-data-manager] input'); if (!box.checked) box.click(); return true; })()");
await clickButton("/^Save changes$/");
const madeManager = await until(async () => (await evaluate(`${labRow4b}?.innerText ?? ''`)).includes("Data manager"), 10000);
await signIn("qa_lab", PASSWORD);
await open("/data/import", /Inspect|Validate|mapping|Import/i);
const managerMenu = await evaluate("[...document.querySelectorAll('nav a')].map(a => a.textContent.trim())");
// The menu lists Imports for veterinarians who are data managers only (5db832e); the owner kept it so on 5 December
// (Chapter 5, DEF-06): the embryologist made a data manager reaches the screen, which is what FR2.26 asks.
check("made a data manager in Settings, the embryologist opens the import screen (FR2.26); the menu keeps Imports off, as the owner decided",
  madeManager && !/data import \(administrators/i.test(await text()) && !managerMenu.includes("Imports"),
  `${madeManager} | ${managerMenu.join(", ").slice(0, 160)}`);
const labUser4b = ((await api("GET", "/admin/users?search=qa_lab&page_size=100")).data?.items ?? []).find((u) => u.username === "qa_lab");
await api("PUT", `/admin/users/${labUser4b?.user_id}`, { data_manager: false });  // as the other journeys expect

// FR2.33: a recipient's farm is chosen from the farms register; a site that is also a farm is in it.
await signIn("admin", ADMIN_PASSWORD);
const alsoFarm = await api("POST", "/laboratories/", { name: `QA Lab and Farm ${p4b}`, site_type: "Laboratory", is_farm: true });
await signIn("qa_vet", PASSWORD);
await open("/animals/new", /Register an animal/);
await pickKind("Recipient");
await until(async () => await evaluate("!!document.getElementById('recipient_farm') && document.getElementById('recipient_farm').options.length > 2"), 10000);
const farmOptions4b = await evaluate("[...document.getElementById('recipient_farm').options].map(o => o.value)");
const typedFarm = await evaluate("!!document.querySelector('input[list=\"farm-names\"]')");
await setValue(byId("animal_tag"), `QA-FARM-COW-${p4b}`);
await setValue(byId("recipient_farm"), `QA Lab and Farm ${p4b}`);
await clickButton("/^Review$/");
await waitText(/Review before saving/);
await clickButton("/Save recipient/");
await until(async () => /^\/recipients\/\d+$/.test(await path()), 15000);
const farmCow = (await api("GET", `/recipients/${(await path()).split("/").pop()}`)).data;
check("the recipient form offers the farms register, nothing typed, and the cow is saved on the farm chosen (FR2.33)",
  alsoFarm.status === 201 && alsoFarm.data?.is_farm === true && !typedFarm && farmOptions4b.includes(`QA Lab and Farm ${p4b}`)
  && farmOptions4b.includes("DayZee Farms") && farmCow?.farm_id === alsoFarm.data?.laboratory_id,
  `${alsoFarm.status} | typed ${typedFarm} | ${farmOptions4b.length} farms | ${farmCow?.farm_id}`);

// FR2.50: an imported transfer's page shows what the client's report wrote, as written and not counted.
const reportedLine = ((await api("GET", "/reported-figures/?source=client_report&limit=1000")).data ?? [])
  .find((f) => f.transfer_id && f.matches_record === false);
await open(`/transfers/${reportedLine?.transfer_id}`, /Reported to the client|ET \d+/);
const reportedShown = await until(async () => /Differs from the register/.test(
  await evaluate("document.querySelector('[data-reported-figures]')?.innerText ?? ''")), 10000);
check("a transfer's page shows the client's report as written, and where it differs from the register (FR2.50)",
  Boolean(reportedLine) && reportedShown, JSON.stringify(reportedLine ?? {}).slice(0, 160));

// FR2.48: the review queue holds the import's questions on sires, recipients and lab sheets, linked to the record.
await signIn("admin", ADMIN_PASSWORD);
await open("/data/review-flags", /Review/);
await until(async () => await evaluate("document.querySelectorAll('[data-flag-record]').length > 0"), 15000);
const flagRecords = await evaluate("[...document.querySelectorAll('[data-flag-record]')].map(e => e.getAttribute('data-flag-record') + '|' + (e.getAttribute('href') ?? ''))");
check("the review queue lists questions on sires and recipients, each linking to its record (FR2.48)",
  flagRecords.some((f) => /^sire\|\/animals\/sire-\d+$/.test(f)) && flagRecords.some((f) => /^recipient\|\/recipients\/\d+$/.test(f))
  && flagRecords.some((f) => f.startsWith("lab_sheet|")), flagRecords.slice(0, 6).join(" ; "));
// The questions by category (owner, 3 December 2026): choosing one shows only its questions, as many as its count says.
const categoryOptions = await evaluate("[...document.querySelectorAll('#review-flag-category option')].filter((o) => o.value).map((o) => [o.value, o.textContent])");
const [categoryKind, categoryLabel] = categoryOptions?.[0] ?? ["", ""];
await setValue(byId("review-flag-category"), categoryKind);
const categoryShown = async () => evaluate(`[...document.querySelectorAll('[aria-label="Review flags"] [data-flag-id]')].map((c) => c.textContent)`);
const categoryName = categoryLabel.replace(/ \(\d+\)$/, "");
check("the review queue chooses its questions by category, each with its count (owner, 3 December 2026)",
  Boolean(categoryKind) && await until(async () => { const shown = await categoryShown();
    return shown.length === Number(/\((\d+)\)$/.exec(categoryLabel)?.[1]) && shown.every((c) => c.includes(categoryName)); }, 10000),
  `${categoryLabel}: ${(await categoryShown()).length} shown`);
await setValue(byId("review-flag-category"), "");

// FR2.47: voided records stay readable by administrators through the API; the Settings panel was removed (DEC-165).
const voidedTotal = (await api("GET", "/admin/voided")).data?.total ?? -1;
check("the voided records stay readable by the administrator (FR2.47)", voidedTotal >= 0, `${voidedTotal} voided`);

// FR2.49, REL-10: the IVF batches that break a rule are listed, marked needs review with the rule.
await signIn("qa_lab", PASSWORD);
await open("/lab/batches", /IVF/);
// The table's own search box (in the page, not the topbar's), once its rows have loaded.
await until(async () => await evaluate("!!document.querySelector('main input[placeholder]') && document.querySelectorAll('main tbody tr').length > 0"), 20000);
await setValue("document.querySelector('main input[placeholder]')", "Needs review");
await until(async () => await evaluate("document.querySelectorAll('[data-needs-review]').length > 0"), 10000);
const reviewMarks = await evaluate("[...document.querySelectorAll('[data-needs-review]')].map(e => e.textContent)");
const apiIssues = ((await api("GET", "/ivf-batches/?page_size=100")).data?.items ?? []).filter((b) => b.data_issues?.length).length;
check("the IVF batches that break a rule are listed, marked Needs review with the rule (FR2.49, REL-10)",
  reviewMarks.length >= 1 && reviewMarks.every((m) => /Needs review: .*cannot exceed/.test(m)),
  `${reviewMarks.length} marked on screen, ${apiIssues} on the first API page | ${reviewMarks[0] ?? ""}`);
await shot("phase4b-needs-review");

// ── 5b. Every screen in use (owner, 3 December 2026) ─────────────────────
// The fifteen screens the walkthrough opened as every role and no journey step acted on: each is now used as its
// role uses it, and what it shows is checked against the server or against another screen that counts the same.
journey = "Every screen in use";
refused.length = 0;
const scTable = (caption) => `[...document.querySelectorAll('table')].find((t) => t.caption?.textContent === ${JSON.stringify(caption)})`;
// A table's whole count, as its footer says ("Showing 1–25 of N"), or its rows when it has no footer.
const scTotal = (caption) => evaluate(`(() => { const t = ${scTable(caption)}; if (!t) return null;
  for (let el = t.parentElement; el && !el.matches('main'); el = el.parentElement) {
    const m = /Showing [\\d,]+–[\\d,]+ of ([\\d,]+)/.exec(el.textContent); if (m) return Number(m[1].replace(/,/g, ''));
  }
  return t.tBodies[0]?.rows.length ?? 0; })()`);
// The cells of one column on the page shown, by the column's header (textContent: headers are styled in capitals).
const scColumn = (caption, header) => evaluate(`(() => { const t = ${scTable(caption)}; if (!t?.tHead) return [];
  const i = [...t.tHead.rows[0].cells].findIndex((c) => c.textContent.trim().startsWith(${JSON.stringify(header)}));
  return i < 0 ? [] : [...t.tBodies[0].rows].map((r) => r.cells[i]?.textContent.trim() ?? ''); })()`);
// One filter button of a group ("Sires (43)"): clicked, and the count it states returned.
const scFilter = (group, label) => evaluate(`(() => {
  const b = [...document.querySelectorAll('[role="group"][aria-label=${JSON.stringify(group)}] button')].find((x) => x.textContent.trim().startsWith(${JSON.stringify(label)}));
  if (!b) return null; b.click(); const m = /\\(([\\d,]+)\\)/.exec(b.textContent); return m ? Number(m[1].replace(/,/g, '')) : null; })()`);
const scFilterReady = (group) => until(async () => await evaluate(`[...document.querySelectorAll('[role="group"][aria-label=${JSON.stringify(group)}] button')].some((b) => /\\(\\d/.test(b.textContent))`), 30000);
// A figure card's number, by its label, read inside that card only (null while it loads).
const scMetric = (label) => evaluate(`(() => { const p = [...document.querySelectorAll('main p')].find((x) => x.textContent.trim() === ${JSON.stringify(label)});
  const card = p?.parentElement?.parentElement; if (!card) return null;
  const v = [...card.querySelectorAll('p')].find((x) => x !== p && /^[\\d,]+$/.test(x.textContent.trim()));
  return v ? Number(v.textContent.trim().replace(/,/g, '')) : null; })()`);
const scTab = (label) => evaluate(`(() => { const b = [...document.querySelectorAll('[role="tab"]')].find((x) => x.textContent.trim().startsWith(${JSON.stringify(label)}));
  if (!b) return false; b.click(); return true; })()`);
const scField = (label) => `[...document.querySelectorAll('main label')].find((l) => l.textContent.trim().startsWith(${JSON.stringify(label)}))?.querySelector('input, select, textarea')`;
const scTotalOf = async (path) => (await api("GET", path)).data?.total;
// A field's select itself: a long list carries a finder (an input) beside it (DEC-185).
const scSelect = (label) => `[...document.querySelectorAll('main label')].find((l) => l.textContent.trim().startsWith(${JSON.stringify(label)}))?.querySelector('select')`;

// The veterinarian records the session (DEC-178), its operator named (DEC-182); the embryologist grades its oocytes and
// reads the embryo list and the animals.
await signIn("qa_vet", PASSWORD);
await open("/opu/new", /New OPU session/);
await until(async () => await evaluate(`(${scSelect("Donor")})?.options.length > 1`));
const scDonorId = await evaluate(`(${scSelect("Donor")}).options[1].value`);
const scOpuDate = iso(-1);
await setValue(scSelect("Donor"), scDonorId);
await setValue(scField("Date"), scOpuDate);
await setValue(scField("Follicles aspirated"), 15);
await setValue(scField("Oocytes recovered"), 12);
await setValue(scField("Viable oocytes"), 10);
await until(async () => await evaluate(`(${scSelect("Operator")})?.options.length > 1`));
await setValue(scSelect("Operator"), await evaluate(`(${scSelect("Operator")}).options[1].value`));
await clickButton("/^Review$/");
await waitText(/Save session/, 10000);
await clickButton("/Save session/");
const scOpuOpened = await until(async () => /^\/opu\/\d+$/.test(await path()), 20000);
const scOpuId = Number((await path()).split("/").pop());
const scOpu = (await api("GET", `/opu-sessions/${scOpuId}`)).data;
check("records an OPU session through the form: it is saved as entered and its page opens",
  scOpuOpened && String(scOpu?.donor_id) === String(scDonorId) && scOpu?.opu_date === scOpuDate && scOpu?.oocytes_recovered === 12
  && scOpu?.total_follicles === 15 && scOpu?.viable_oocytes === 10, `${await path()} ${JSON.stringify(scOpu ?? {}).slice(0, 200)}`);

await signIn("qa_lab", PASSWORD);
await open("/lab/oocytes", /Oocyte|OPU session/);
const scSession = `[...document.querySelectorAll('main label')].find((l) => /OPU session/.test(l.textContent))?.querySelector('select')`;
await until(async () => await evaluate(`!!(${scSession})?.querySelector('option[value="${scOpuId}"]')`));
await setValue(scSession, scOpuId);
check("the oocyte screen opens the new session with its oocytes recovered", await waitText(/recovered 12/, 15000), scOpuId);
const scGrade = (label) => `[...document.querySelectorAll('main label')].find((l) => l.textContent.trim().startsWith(${JSON.stringify(label)}) && l.querySelector('input[type="number"]'))?.querySelector('input')`;
const scSaveGrades = () => evaluate(`(() => { const b = [...document.querySelectorAll('main button')].find((x) => x.textContent.trim() === 'Save' && x.closest('div.rounded-2xl'));
  if (!b) return false; b.click(); return true; })()`);
await setValue(scGrade("Grade A"), 20);
await scSaveGrades();
check("grading more oocytes than were recovered is refused, saying both numbers", await waitText(/Graded oocytes \(20\) exceed oocytes recovered \(12\)/, 10000));
for (let i = refused.length - 1; i >= 0; i--) if (/^4\d\d \/lab\/opu-sessions\/\d+\/oocyte-grades$/.test(refused[i])) refused.splice(i, 1);  // the refusal was the point
await setValue(scGrade("Grade A"), 5);
await setValue(scGrade("Grade B"), 4);
await setValue(scGrade("Grade C"), 2);
await setValue(scGrade("Degenerate"), 1);
await scSaveGrades();
await until(async () => (await api("GET", `/lab/opu-sessions/${scOpuId}/processing`)).data?.grade_a_oocytes === 5, 10000);
const scGraded = (await api("GET", `/lab/opu-sessions/${scOpuId}/processing`)).data;
check("the session's oocytes are graded on screen and kept as entered (5, 4, 2 and 1 degenerate)",
  scGraded?.grade_a_oocytes === 5 && scGraded?.grade_b_oocytes === 4 && scGraded?.grade_c_oocytes === 2 && scGraded?.degenerated_oocytes === 1
  && await waitText(/0 ungraded/, 10000), JSON.stringify(scGraded ?? {}).slice(0, 200));

await open("/embryos", /Embryos/);
await scFilterReady("Filter by source");
// The first source that has embryos: a fresh copy of the records may hold no laboratory record.
let scSource = null;
for (const label of ["Lab record", "Recorded at transfer", "No batch or transfer"]) {
  const n = await scFilter("Filter by source", label);
  await sleep(600);
  if (n > 0) { scSource = { label, n }; break; }
}
const scSources = await scColumn("Embryos", "Source");
check("the embryo list shows one source alone when asked, as many as its button says",
  Boolean(scSource) && (await scTotal("Embryos")) === scSource.n && scSources.length > 0 && scSources.every((s) => s === scSource.label),
  `${scSource?.label}: ${scSource?.n} on the button, ${await scTotal("Embryos")} listed, sources ${[...new Set(scSources)].join(", ")}`);

await open("/animals", /Animal Registry/);
await scFilterReady("Filter by role");
const scSires = await scFilter("Filter by role", "Sires");
await sleep(600);
const scRoles = await scColumn("Animal registry", "Role");
const scSiresServer = await scTotalOf("/sires/?page_size=1");
check("the animal registry lists the sires alone, as many as the server holds",
  scSires === scSiresServer && (await scTotal("Animal registry")) === scSires && scRoles.length > 0 && scRoles.every((r) => r === "Sire"),
  `button ${scSires}, listed ${await scTotal("Animal registry")}, server ${scSiresServer}`);
// The sire with the most transfers in the registry, whose own page must count the same.
await evaluate(`(() => { const t = ${scTable("Animal registry")}; const i = [...t.tHead.rows[0].cells].findIndex((c) => c.textContent.trim().startsWith('Transfers'));
  t.tHead.rows[0].cells[i].querySelector('button')?.click(); return true; })()`);
await sleep(300);
await evaluate(`(() => { const t = ${scTable("Animal registry")}; const i = [...t.tHead.rows[0].cells].findIndex((c) => c.textContent.trim().startsWith('Transfers'));
  if (t.tHead.rows[0].cells[i].getAttribute('aria-sort') !== 'descending') t.tHead.rows[0].cells[i].querySelector('button')?.click(); return true; })()`);
await sleep(300);
const scTopSire = await evaluate(`(() => { const t = ${scTable("Animal registry")}; const i = [...t.tHead.rows[0].cells].findIndex((c) => c.textContent.trim().startsWith('Transfers'));
  const row = t.tBodies[0].rows[0]; return { href: row.querySelector('a[href^="/animals/sire-"]')?.getAttribute('href') ?? '', transfers: Number(row.cells[i].textContent.replace(/,/g, '')) }; })()`);
const scSireId = Number(/sire-(\d+)/.exec(scTopSire?.href ?? "")?.[1]);
await open(`/animals/sire-${scSireId}`, /Sire/);
await until(async () => (await scMetric("Transfers")) !== null, 20000);
const scSireTransfers = await scMetric("Transfers");
await scTab("Transfers");
await sleep(600);
check("a sire's page counts the transfers the registry gives him, and lists each of them",
  scTopSire?.transfers > 0 && scSireTransfers === scTopSire.transfers && (await scTotal(await evaluate(`document.querySelector('[role="tabpanel"] table caption')?.textContent ?? ''`))) === scSireTransfers,
  `registry ${scTopSire?.transfers}, his page ${scSireTransfers} (${scTopSire?.href})`);

await open(`/animals/donor-${scDonorId}`, /Donor/);
await until(async () => (await scMetric("OPU sessions")) !== null, 20000);
const scDonorSessions = await scMetric("OPU sessions");
const scDonorServer = await scTotalOf(`/opu-sessions/?donor_id=${scDonorId}&page_size=1`);
await scTab("OPU history");
await sleep(600);
check("a donor's page counts her OPU sessions as the server does, the one just recorded among them",
  scDonorSessions >= 1 && scDonorSessions === scDonorServer && (await scTotal("OPU sessions for this donor")) === scDonorSessions
  && await evaluate(`!!${scTable("OPU sessions for this donor")}?.querySelector('a[href="/opu/${scOpuId}"]')`),
  `page ${scDonorSessions}, server ${scDonorServer}, listed ${await scTotal("OPU sessions for this donor")}`);

// The veterinarian: the pregnancy worklist, its calendar, one transfer's follow-up and a transfer found by its ET number.
await signIn("qa_vet", PASSWORD);
await open("/pregnancy", /Pregnancy Monitoring/);
await scFilterReady("Filter by status");
const scPregnant = await scFilter("Filter by status", "Pregnant");
await sleep(600);
const scPc1 = await scColumn("Pregnancy worklist", "PC1");
check("the pregnancy worklist shows the pregnant transfers alone, as many as the button says, and keeps the choice in the address",
  scPregnant > 0 && (await scTotal("Pregnancy worklist")) === scPregnant && scPc1.length > 0 && scPc1.every((r) => /^Pregnant/.test(r))
  && /status=pregnant/.test(await evaluate("location.search")), `button ${scPregnant}, listed ${await scTotal("Pregnancy worklist")}, ${[...new Set(scPc1)].join(", ")}`);

await open("/pregnancy/calendar", /Check calendar/);
await until(async () => await evaluate(`document.querySelectorAll('button[aria-label*="checks recorded"]').length > 0`), 30000);
// A day with something on it: this month's, or else the months before, one at a time.
const scBusyDay = () => evaluate(`(() => { const count = (x) => { const m = /: (\\d+) checks recorded, (\\d+) windows opening/.exec(x.getAttribute('aria-label') ?? '');
    return m ? Number(m[1]) + Number(m[2]) : 0; };
  const b = [...document.querySelectorAll('button[aria-label*="checks recorded"]')].find((x) => count(x) > 0);
  if (!b) return null; b.click(); return { label: b.getAttribute('aria-label'), n: count(b) }; })()`);
let scDay = await scBusyDay();
for (let back = 0; !scDay && back < 36; back++) {
  await evaluate(`document.querySelector('button[aria-label="Previous month"]').click(); true`);
  await sleep(250);
  scDay = await scBusyDay();
}
await sleep(600);
const scDayCaption = await evaluate(`[...document.querySelectorAll('table caption')].map((c) => c.textContent).find((c) => c.startsWith('Pregnancy checks on ')) ?? ''`);
check("the check calendar lists a day's checks when the day is chosen, as many as the day shows",
  Boolean(scDay) && scDay.n > 0 && (await scTotal(scDayCaption)) === scDay.n, `${scDay?.label} | ${scDayCaption}: ${await scTotal(scDayCaption)}`);
const scMonth = () => evaluate(`[...document.querySelectorAll('main h2, main h3')].map((h) => h.textContent.trim()).find((t) => /^(January|February|March|April|May|June|July|August|September|October|November|December) \\d{4}$/.test(t)) ?? ''`);
const scMonthBefore = await scMonth();
await evaluate(`document.querySelector('button[aria-label="Next month"]').click(); true`);
await sleep(400);
const scMonthAfter = await scMonth();
const scNext = new Date(`${scMonthBefore} 1 UTC`);
scNext.setUTCMonth(scNext.getUTCMonth() + 1);
check("Next month moves the calendar one month on", Boolean(scMonthBefore) && scMonthAfter === scNext.toLocaleString("en-GB", { month: "long", year: "numeric", timeZone: "UTC" }),
  `${scMonthBefore} → ${scMonthAfter}`);

// A transfer pregnant at the first check and not pregnant at the second (ET 81 in the records).
const scLost = (await api("GET", "/transfers/?et_number=81")).data?.items?.[0];
await open(`/pregnancy/${scLost?.transfer_id}`, /Pregnancy follow-up/);
await until(async () => (await scTotal("Pregnancy checks")) >= 2, 20000);
const scChain = (await api("GET", `/vet/transfers/${scLost?.transfer_id}/outcome-chain`)).data;
const scChecks = await scColumn("Pregnancy checks", "Result");
const scOverall = await evaluate(`[...document.querySelectorAll('dt')].find((d) => d.textContent.trim() === 'Overall status (API)')?.nextElementSibling?.textContent.trim() ?? ''`);
check("a transfer's follow-up lists both checks, pregnant then not pregnant, and the server's overall status",
  scLost?.pc1_result === "Pregnant" && (await scTotal("Pregnancy checks")) === 2 && scChecks.some((r) => /^Pregnant/.test(r)) && scChecks.some((r) => /^Not pregnant/.test(r))
  && Boolean(scChain?.current_status) && scOverall === scChain.current_status,
  `${await scTotal("Pregnancy checks")} checks; ${scChecks.join(" | ")}; shown ${scOverall}, server ${scChain?.current_status}`);
check("and offers to record a check on this transfer", await evaluate(`!!document.querySelector('a[href="/pregnancy/diagnosis?transfer=${scLost?.transfer_id}"]')`));

const scFound = (await api("GET", `/transfers/${awaiting.data?.transfer_id}`)).data;
await open(`/transfers/by-et/${scFound?.et_number}`);
check("a transfer is found by its ET number, a different number from its record's key, and its page opens",
  scFound?.et_number !== scFound?.transfer_id && await until(async () => (await path()) === `/transfers/${scFound?.transfer_id}`, 15000), `${scFound?.et_number} → ${await path()}`);
await open("/transfers/by-et/987654321");
check("an ET number no transfer has is said so, and nothing is opened", await waitText(/No transfer has ET number 987654321/, 15000));

// The administrator: farms, a registered site, the farm comparison, transfer analysis and the issue queue.
await signIn("admin", ADMIN_PASSWORD);
await open("/farms", /Farms/);
await until(async () => (await scTotal("Farms")) > 0, 30000);
const scFarmCols = await evaluate(`(() => { const t = ${scTable("Farms")}; const h = [...t.tHead.rows[0].cells].map((c) => c.textContent.trim());
  const row = t.tBodies[0].rows[0]; return { name: row.cells[h.findIndex((x) => x.startsWith('Farm'))].textContent.trim(), transfers: Number(row.cells[h.findIndex((x) => x.startsWith('Transfers'))].textContent.replace(/,/g, '')) }; })()`);
const scFarmServer = await scTotalOf(`/transfers/?farm=${encodeURIComponent(scFarmCols?.name ?? "")}&page_size=1`);
check("the farm list counts each farm's transfers as the server does (the busiest farm)", scFarmCols?.transfers > 0 && scFarmCols.transfers === scFarmServer,
  `${scFarmCols?.name}: list ${scFarmCols?.transfers}, server ${scFarmServer}`);
const scSite = await evaluate(`(() => { const t = ${scTable("Registered sites")}; if (!t) return null; const h = [...t.tHead.rows[0].cells].map((c) => c.textContent.trim());
  const i = h.findIndex((x) => x.startsWith('Transfers')); const row = [...t.tBodies[0].rows].find((r) => Number(r.cells[i].textContent.replace(/,/g, '')) > 0);
  return row ? { href: row.querySelector('a[href^="/farms/site-"]')?.getAttribute('href') ?? '', transfers: Number(row.cells[i].textContent.replace(/,/g, '')) } : null; })()`);
const scSiteId = Number(/site-(\d+)/.exec(scSite?.href ?? "")?.[1]);
await open(`/farms/site-${scSiteId}`, /Registered site/);
await until(async () => (await scMetric("Transfers")) !== null, 20000);
check("a registered site's page counts the transfers the farm list gives it", scSite?.transfers > 0 && (await scMetric("Transfers")) === scSite.transfers,
  `${scSite?.href}: list ${scSite?.transfers}, its page ${await scMetric("Transfers")}`);

const scExplore = (await api("GET", "/analytics/explore")).data;
await open("/analytics/farms", /Farm comparison/);
const scFarmTip = new RegExp(`(^|[ >])${(scFarmCols?.name ?? "-").replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`);
await until(async () => scFarmTip.test(await cardTips("Pregnancy at the first check, by farm")), 30000);
const scCompared = scExplore?.groups?.farm?.find((g) => g.key === scFarmCols?.name)?.N;
check("the farm comparison counts the busiest farm's transfers as the farm list and the server do",
  scCompared === scFarmServer && (await cardTips("How many transfers each farm sends")).includes(scFarmServer?.toLocaleString("en-US")), `comparison ${scCompared}, server ${scFarmServer}`);

await open("/analytics/et", /Transfer analysis/);
await until(async () => (await cardTips("Fresh or frozen")).length > 0, 30000);
const scGroups = (await api("GET", "/analytics/groups")).data?.by_fresh_or_frozen ?? [];
const scPair = await cardTips("Fresh or frozen"), scOfAll = scExplore?.groups?.fresh_or_frozen ?? [];
check("transfer analysis gives fresh and frozen embryos the transfers and pregnancies the server counts",
  scGroups.length > 0 && scGroups.filter((g) => /^(Fresh|Frozen)$/.test(g.key ?? "")).every((g) => {
    const mine = scOfAll.find((e) => e.key === g.key);
    return mine?.N === Object.values(g.results).reduce((a, b) => a + b, 0) && mine.k === (g.results.Pregnant ?? 0) && scPair.includes(`${mine.k.toLocaleString("en-US")} of ${mine.n.toLocaleString("en-US")}`);
  }), `${scPair.slice(0, 200)} | ${JSON.stringify(scOfAll)}`.slice(0, 400));

await open("/quality/issues", /Issue queue/);
// The buttons show their counts at once, 0 while the records load: wait for the issues themselves.
await until(async () => (await scTotal("Data issues")) > 0, 60000);
let scSeverity = null;
for (const level of ["High", "Medium", "Low"]) {
  const n = await scFilter("Filter by severity", level);
  await sleep(500);
  if (n > 0) { scSeverity = { level, n }; break; }
}
const scLevels = await scColumn("Data issues", "Severity");
check("the issue queue shows one severity alone, as many as its button says",
  Boolean(scSeverity) && (await scTotal("Data issues")) === scSeverity.n && scLevels.length > 0 && scLevels.every((s) => s === scSeverity.level),
  `${scSeverity?.level} ${scSeverity?.n}, listed ${await scTotal("Data issues")}`);
check("no request was refused on these screens", refused.length === 0, refused.join(", "));
await shot("every_screen_in_use");

// ── 6. Without a model (the server's answer replayed in the browser) ─────
journey = "No model installed";
await signIn("qa_vet", PASSWORD);
await send("Fetch.enable", { patterns: [{ urlPattern: "*predict/model-info*", requestStage: "Request" }] });
listeners.push((message) => {
  if (message.method !== "Fetch.requestPaused") return;
  // With credentials, "*" allows no header: the app's headers are named.
  const cors = [{ name: "Access-Control-Allow-Origin", value: new URL(APP).origin }, { name: "Access-Control-Allow-Credentials", value: "true" },
    { name: "Access-Control-Allow-Headers", value: "Authorization, Content-Type, X-Ovulite-Request" },
    { name: "Content-Type", value: "application/json" }];
  const body = Buffer.from(JSON.stringify({ detail: "Prediction is not available: no trained model is installed" })).toString("base64");
  send("Fetch.fulfillRequest", message.params.request.method === "OPTIONS"
    ? { requestId: message.params.requestId, responseCode: 204, responseHeaders: cors }
    : { requestId: message.params.requestId, responseCode: 503, responseHeaders: cors, body });
});
await open("/ai/pregnancy-prediction", /no trained model is installed/);
check("the estimate screen says no trained model is installed (FR5.26)", /Prediction is not available: no trained model is installed/.test(await text()));
check("and offers no estimate", await evaluate("[...document.querySelectorAll('button')].find(b => /Generate Prediction/.test(b.textContent))?.disabled === true"));
await send("Fetch.disable");

// ── 7. An invited member of staff (FR1.19, PLAN step 2.5) ────────────────
journey = "Invitation";
await signIn("admin", ADMIN_PASSWORD);
await open("/settings/users", /Invite a member of staff/);
const inviteEmail = `invited.${Date.now()}@ovulite-qa.org`;
await setValue(byId("inviteEmail"), inviteEmail);
await setValue(byId("inviteRole"), "veterinarian");
await evaluate(`${byId("inviteBtn")}.click(); true`);
await until(async () => Boolean(await evaluate(`${byId("inviteLink")}?.value ?? ''`)));
const inviteLink = await evaluate(`${byId("inviteLink")}?.value ?? ''`);
check("the administrator gets a link to send, shown once", /\/invite\/[\w-]{20,}$/.test(inviteLink), inviteLink);
check("the invitation is listed as waiting", /waiting/i.test(await evaluate(`${byId("invitationsTable")}?.innerText ?? ''`)));
await shot("9_invitation_created");
await forgetSession();
await send("Page.navigate", { url: inviteLink });
check("the link, opened signed out, names the role and the email",
  await waitText(new RegExp(`Veterinarian[\\s\\S]*${inviteEmail.replace(/\./g, "\\.")}`)));
const invitedUser = `invited_${Date.now() % 100000000}`;
await setValue(byId("inviteUsername"), invitedUser);
await setValue(byId("inviteFullName"), "Invited Vet");
await setValue(byId("invitePassword"), "short");
await setValue(byId("inviteConfirm"), "short");
await evaluate(`${byId("acceptInviteBtn")}.click(); true`);
check("a short password is refused (FR1.9)", await waitText(/Password must be at least 10 characters/));
await setValue(byId("invitePassword"), PASSWORD);
await setValue(byId("inviteConfirm"), PASSWORD);
await evaluate(`${byId("acceptInviteBtn")}.click(); true`);
check("the account is created", await waitText(/is ready, as Veterinarian/));
await shot("10_invitation_accepted");
check("the new veterinarian signs in at once", (await signIn(invitedUser, PASSWORD)) === "/dashboard");
await forgetSession();
await send("Page.navigate", { url: inviteLink });
check("the link does not work a second time", await waitText(/already used/));

// ── 8. Signed out after inactivity (FR1.7, PLAN step 2.5) ───────────────
// Needs the app started with a short idle period: .\scripts\start-qa-app.ps1 -IdleTimeoutMinutes 2
const idleMinutes = (await (await fetch(`${API}/auth/login`, { method: "POST",
  headers: { "Content-Type": "application/x-www-form-urlencoded" },
  body: new URLSearchParams({ username: "qa_research", password: PASSWORD }) })).json()).idle_timeout_minutes;
if (idleMinutes > 3) {
  notRun.push(`Idle sign-out: the app runs with a ${idleMinutes}-minute idle period; start it with -IdleTimeoutMinutes 2 to check it`);
  console.log(`NOT RUN [Idle sign-out] ${notRun.at(-1)}`);
} else {
  journey = "Idle sign-out";
  await signIn("qa_research", PASSWORD);
  const wait = (idleMinutes * 60 + 30) * 1000;
  check("a warning comes before the sign-out", await until(async () => Boolean(await evaluate(`!!${byId("staySignedIn")}`)), wait));
  check("and counts down", /You will be signed out in \d+:\d\d/.test(await text()));
  await shot("11_idle_warning");
  await evaluate(`${byId("staySignedIn")}.click(); true`);
  await sleep(2000);
  check("Stay signed in keeps the session", !(await evaluate(`!!${byId("staySignedIn")}`)) && (await path()) !== "/login", await path());
  check("doing nothing for the whole period ends it", await until(async () => (await path()) === "/login", wait + 30000));
  check("the sign-in page says why", /signed out because there was no activity/.test(await text()));
  await shot("12_idle_signed_out");
  const renewal = await evaluate(`fetch(${JSON.stringify(`${BROWSER_API}/auth/refresh`)}, { method: "POST", credentials: "include",
    headers: { "X-Ovulite-Request": "1" } }).then((r) => r.status)`);
  check("and the server refuses to renew the session", renewal === 401, renewal);
}

// ── 9. Too many failed sign-ins (FR1.22, PLAN step 2.5) ─────────────────
// Last, because it leaves sign-in from this computer paused for up to a minute.
journey = "Sign-in throttling";
await send("Page.navigate", { url: `${APP}/login` });
await until(async () => await evaluate("!!document.getElementById('email')"));
await forgetSession();
const guessed = `nobody_${Date.now()}`;
let throttledAt = 0;
for (let attempt = 1; attempt <= 12 && !throttledAt; attempt++) {
  await setValue(byId("email"), guessed);
  await setValue(byId("password"), `wrong-password-${attempt}`);
  await evaluate("document.getElementById('loginBtn').click(); true");
  await until(async () => /Wrong username or password|Too many attempts/.test(await text()), 8000);
  if (/Too many attempts/.test(await text())) throttledAt = attempt;
  await sleep(300);
}
check("the eleventh wrong attempt in a minute is refused", throttledAt === 11, throttledAt);
check("the screen says how long to wait", /Too many attempts\. Try again in \d+ seconds\./.test(await text()));
await shot("13_throttled");

// ── Report ────────────────────────────────────────────────────────────────
ws.close();
chrome.kill();
await sleep(800);
rmSync(profile, { recursive: true, force: true, maxRetries: 5, retryDelay: 400 });
const failed = results.filter((r) => !r.ok);
const lines = [`# User journeys — ${new Date().toISOString().slice(0, 16).replace("T", " ")}`, "",
  `${results.length - failed.length} of ${results.length} steps passed. App ${APP}, API ${API}. Screenshots: e2e/out/journeys/.`, "",
  ...notRun.map((reason) => `Not run: ${reason}.`), ...(notRun.length ? [""] : []),
  "| Journey | Step | Result |", "|---|---|---|",
  ...results.map((r) => `| ${r.journey} | ${r.name} | ${r.ok ? "pass" : `**FAIL** ${r.detail}`} |`), ""];
writeFileSync(join(OUT, "report.md"), lines.join("\n"));
console.log(`\n${results.length - failed.length} of ${results.length} steps passed. Report: e2e/out/journeys/report.md`);
for (const reason of notRun) console.log(`Not run: ${reason}`);
if (dialogs.length) console.log(`Browser dialogs accepted: ${dialogs.join(" | ")}`);
process.exit(failed.length ? 1 : 0);
