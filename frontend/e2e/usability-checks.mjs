// SRS USE-1, USE-2, USE-3, USE-6, USE-9, USE-10, USE-11 (Phase 5a): what a machine can check of the screens' source.
// Each rule names the requirement; a finding is a file and line to fix. `npm run check:usability` (CI) fails on any.
// These checks do not replace the usability test with people (Phase 5e): they keep its findings from coming back.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const SRC = join(import.meta.dirname, "..", "src");
const files = [];
(function walk(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else if (/\.tsx$/.test(name)) files.push(path);
  }
})(SRC);

const findings = [];
const add = (rule, file, line, text) => findings.push(`${rule} ${relative(SRC, file)}:${line}  ${text.trim().slice(0, 110)}`);
// Text a reader sees: JSX text and string literals, not comments.
const code = (line) => line.replace(/\/\/.*$/, "").replace(/^\s*\*.*$/, "").replace(/\{\/\*.*?\*\/\}/g, "");

for (const file of files) {
  const lines = readFileSync(file, "utf8").split(/\r?\n/);
  const text = lines.join("\n");
  lines.forEach((raw, i) => {
    const line = code(raw);
    const near = (back, ahead = 0) => lines.slice(Math.max(0, i - back), i + 1 + ahead).join("\n");
    // A line may be exempted with its reason: "// usability-ok: <why>" on it or the line before.
    if (/usability-ok:/.test(near(1))) return;

    // USE-11: removing, deactivating, voiding, discarding, approving or running QC asks first.
    if (/api\.delete\(|\/qc\/run(?!s)|\/approve`|\/reject`/.test(line) && !/^\s*\/\//.test(raw)
        && !/confirmAction\(|confirmOrStop\(|window\.confirm\(|window\.prompt\(/.test(near(8))) {
      add("USE-11", file, i + 1, raw);
    }
    // USE-9: an insight never overstates certainty.
    if (/\b(guarantee[sd]?|definitely|certainly will|proven to|100% (accurate|certain|sure)|highly accurate|always (right|correct)|will (get|be) pregnant)\b/i.test(line)) {
      add("USE-9", file, i + 1, raw);
    }
    // USE-1: the terms of SRS 1.3: "AI" is artificial intelligence (an insemination is written out); one spelling for
    // lost to follow-up and Recheck; "Open (not pregnant)", never another word for the result; a rate names its outcome.
    if (/["'>`][^"'<`]*\b(AI (cycle|cycles|rate|date|check|insemination|technician)|lost to followup|LTFU|re-check|non[- ]pregnant|negative result)\b/i.test(line)) {
      add("USE-1", file, i + 1, raw);
    }
    if (/["'>`]\s*Pregnancy [Rr]ate(?! \(PC1\))\b/.test(line)) add("USE-1", file, i + 1, raw);
    // USE-6: a status is never told by colour alone: a coloured dot carries a text label, a title or a screen-reader name.
    const cls = (line.match(/className="([^"]*)"/) || [])[1] || "";
    if (/\brounded-full\b/.test(cls) && /(^|\s)h-(1\.5|2|2\.5|3)(\s|$)/.test(cls) && /(^|\s)w-(1\.5|2|2\.5|3)(\s|$)/.test(cls)
        && /(^|\s)bg-/.test(cls)
        && /\/>|><\/span>/.test(line) && !/aria-label=|title=|sr-only|aria-hidden/.test(near(1, 2))) {
      add("USE-6", file, i + 1, raw);
    }
    // USE-2: a required field is marked as required where it is labelled.
    if (/<(input|select|textarea)\b[^>]*\srequired(\s|\/|>|=\{true\})/.test(line)
        && !/\*|\(required\)|required>|\brequired\b[^=]*<\/|<Field[^>]*\brequired\b|aria-required/.test(near(6, 1))) {
      add("USE-2", file, i + 1, raw);
    }
  });

  // USE-3: every write tells the person whether it worked: its file handles the failure and shows it.
  const writes = [...text.matchAll(/api\.(post|put|patch|delete)\b/g)].length;
  if (writes && !/catch\s*[({]|\.catch\(|\brun\(|onError|setError\(|setProblem\(/.test(text)) {
    add("USE-3", file, 1, `${writes} write(s) with no failure shown`);
  }
}

// USE-10: a notice about a limitation comes before the action it concerns (in the page's order).
const BEFORE = [
  ["features/ai/PregnancyPredictionPage.tsx", /not tell pregnancies apart|experimental|Experimental/, /Generate|Estimate pregnancy/],
  ["features/ai/EmbryoGradingPage.tsx", /About this grader|never a grade/, /type="file"/],
  ["features/assistant/ResearchAssistantPage.tsx", /data-notice="literature-limits"/, /onSubmit=\{ask\}/],
];
for (const [rel, notice, action] of BEFORE) {
  let text;
  try { text = readFileSync(join(SRC, rel), "utf8"); } catch { add("USE-10", join(SRC, rel), 1, "file not found"); continue; }
  const n = text.search(notice), a = text.search(action);
  if (n < 0 || a < 0 || n > a) add("USE-10", join(SRC, rel), 1, `the limitation notice must come before the action (${n}, ${a})`);
}

if (findings.length) {
  console.log(findings.join("\n"));
  console.log(`\n${findings.length} usability finding(s).`);
  process.exit(1);
}
console.log("USE-1, 2, 3, 6, 9, 10, 11: no finding in the screens' source.");
