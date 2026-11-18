// SRS USE-13: no dead controls (DEC-107 step 16). Reads every screen's source and fails on a control that cannot do
// anything: a button with no onClick, no type="submit", no form= and no asChild; an empty handler; a link to "#" or
// to nothing; placeholder text such as "coming soon". A planned module is hidden instead (src/app/navigation.ts).
//
//   node e2e/dead-controls.mjs          (npm run check:controls; CI runs it after the lint)
//
// The shared button primitive passes its handler through its props, so it is the one file left out.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const ROOT = join(import.meta.dirname, "..", "src");
const PRIMITIVES = new Set([join("components", "ui", "button.tsx")]);

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) walk(full, out);
    else if (name.endsWith(".tsx")) out.push(full);
  }
  return out;
}

const found = [];
for (const file of walk(ROOT)) {
  const shown = relative(ROOT, file);
  if (PRIMITIVES.has(shown)) continue;
  const text = readFileSync(file, "utf8");
  const lineOf = (i) => text.slice(0, i).split("\n").length;
  const tag = /<(button|Button)\b/g;
  let m;
  while ((m = tag.exec(text))) {
    let depth = 0;
    let i = m.index + m[0].length;
    for (; i < text.length; i++) {  // the opening tag ends at the first ">" outside braces
      if (text[i] === "{") depth++;
      else if (text[i] === "}") depth--;
      else if (text[i] === ">" && depth === 0) break;
    }
    const open = text.slice(m.index, i + 1);
    if (!/onClick=|type=["{]?["']?submit|\bform=|asChild/.test(open)) {
      found.push(`${shown}:${lineOf(m.index)} a button that does nothing: ${open.replace(/\s+/g, " ").slice(0, 100)}`);
    }
  }
  for (const [re, what] of [
    [/onClick=\{\s*\(\)\s*=>\s*\{\s*\}\s*\}/g, "an empty handler"],
    [/onClick=\{\s*\(\)\s*=>\s*(undefined|null)\s*\}/g, "an empty handler"],
    [/href=["']#["']/g, "a link to #"],
    [/\bto=["']#?["']/g, "a link to nothing"],
    [/coming soon|not implemented|under construction|lorem ipsum/gi, "placeholder text"],
  ]) {
    let p;
    while ((p = re.exec(text))) found.push(`${shown}:${lineOf(p.index)} ${what}: ${text.slice(p.index, p.index + 60).replace(/\s+/g, " ")}`);
  }
}
if (found.length) {
  console.error(`USE-13: ${found.length} control(s) that do nothing:\n${found.join("\n")}`);
  process.exit(1);
}
console.log("USE-13: no dead controls in the screens' source.");
