/**
 * The analysis pages' arithmetic and drawing kit (DEC-193). The server sends counts only (GET /analytics/explore); every
 * chart is drawn here as SVG markup from those counts. Every name inside markup goes through `esc()`; tooltips are
 * sanitised again when shown (`ChartTip`), so a name never becomes markup.
 *
 * Colour is a verdict: a group is coloured only when its whole 95% interval sits off the reference rate. Groups are
 * sorted by number of results, never by rate. Awaiting results are left out of every rate, never counted as not pregnant.
 */

import { SMALL_SAMPLE } from "@/lib/chartPalette";

export type C = { N: number; k: number; n: number; wait: number; re: number; lost: number; failed: number; k2: number; n2: number; wait2: number };
export type Group = C & { key: string };
export type Day = C & { date: string; ff: string };
export type Pair = C & { a: string; b: string };
export type Rate = { k: number; n: number; s: number; p: number | null; lo: number | null; hi: number | null };
export type LabMonth = { month: string; sessions: number; rec_mean: number | null; rec_sessions: number; mat: Rate; clv: Rate; bl: Rate };
export type Lab = {
  filters_applied: string[]; opu_sessions: number; ivf_batches: number; with_oocyte_count: number; oocytes: number;
  oocytes_median: number | null; oocytes_per_session: [number, number][]; mat: Rate; clv: Rate; bl: Rate;
  by_month: LabMonth[]; by_medium: (Rate & { key: string })[];
};
export type Explore = {
  window: { from: string; to: string; first: string | null; last: string | null };
  total: C; for_orders: number; days: Day[]; groups: Record<string, Group[]>; pairs: Record<string, Pair[]>;
  check_days: { first: [number, number][]; second: [number, number][] }; laboratory: Lab;
};

export type Verdict = "above" | "below" | "same";
export type G = C & { name: string; p: number; lo: number; hi: number; v?: Verdict };

export const NR = "Not recorded";
export const FIELDS: (keyof C)[] = ["N", "k", "n", "wait", "re", "lost", "failed", "k2", "n2", "wait2"];
export const zero = (): C => ({ N: 0, k: 0, n: 0, wait: 0, re: 0, lost: 0, failed: 0, k2: 0, n2: 0, wait2: 0 });
export function add(into: C, c: C): C {
  for (const f of FIELDS) into[f] += c[f];
  return into;
}
export const sum = (list: C[]): C => list.reduce((a, c) => add(a, c), zero());
/** Lost to follow-up and failed transfers: neither has a check, so both are left out of the rates. */
export const gone = (c: C) => c.lost + c.failed;

/* ---------- maths ---------- */
export function wilson(k: number, n: number): [number, number, number] {
  if (!n) return [NaN, NaN, NaN];
  const z = 1.96, p = k / n, d = 1 + z * z / n, c = (p + z * z / (2 * n)) / d, h = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d;
  return [p, Math.max(0, c - h), Math.min(1, c + h)];
}
export const pct = (x: number | null | undefined, dp = 0) => x != null && isFinite(x) ? (x * 100).toFixed(dp) + "%" : "—";
export const fmt = (n: number) => n.toLocaleString("en-GB");
export function verdict(k: number, n: number, prog: number): Verdict {
  if (n < 1) return "same";
  const [, lo, hi] = wilson(k, n);
  return lo > prog ? "above" : hi < prog ? "below" : "same";
}
export const VC: Record<Verdict, string> = { above: "var(--above)", below: "var(--below)", same: "var(--same)" };
export const VW: Record<Verdict, string> = { above: "above the selection", below: "below the selection", same: "no clear difference" };
export function rated(name: string, c: C, second = false): G {
  const [p, lo, hi] = second ? wilson(c.k2, c.n2) : wilson(c.k, c.n);
  return { ...c, name, p, lo, hi };
}
/** A dimension's groups with a result, by number of results (never by rate); the unrecorded group is left out. */
export function groupsOf(list: Group[] | undefined, opts: { second?: boolean; keep?: (g: Group) => boolean } = {}): G[] {
  return (list ?? []).filter((g) => g.key !== NR && (opts.keep ? opts.keep(g) : true))
    .map((g) => rated(g.key, g, opts.second))
    .filter((g) => (opts.second ? g.n2 : g.n) > 0)
    .sort((a, b) => (opts.second ? b.n2 - a.n2 : b.n - a.n));
}
export const unrecorded = (list: Group[] | undefined) => (list ?? []).find((g) => g.key === NR);

/* ---------- dates ---------- */
export const MN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const dlab = (d: string) => `${+d.slice(8)} ${MN[+d.slice(5, 7) - 1]} ${d.slice(0, 4)}`;
export const mlong = (m: string) => `${MN[+m.slice(5, 7) - 1]} ${m.slice(0, 4)}`;
export function monthsBetween(a: string, b: string): string[] {
  const out: string[] = [];
  let [y, m] = a.split("-").map(Number);
  const [Y, M] = b.split("-").map(Number);
  while (y < Y || (y === Y && m <= M)) {
    out.push(`${y}-${String(m).padStart(2, "0")}`);
    m++;
    if (m > 12) { m = 1; y++; }
  }
  return out;
}
export const quarter = (d: string) => `${d.slice(0, 4)}-Q${Math.floor((+d.slice(5, 7) - 1) / 3) + 1}`;
export function quartersBetween(a: string, b: string): string[] {
  const out: string[] = [];
  let y = +a.slice(0, 4), q = +a.slice(6);
  const Y = +b.slice(0, 4), Q = +b.slice(6);
  while (y < Y || (y === Y && q <= Q)) {
    out.push(`${y}-Q${q}`);
    q++;
    if (q > 4) { q = 1; y++; }
  }
  return out;
}
export const monthEnd = (m: string) => { const [y, mo] = m.split("-").map(Number); return new Date(y, mo, 0); };
export const daysAgo = (dt: Date) => (Date.now() - dt.getTime()) / 864e5;

/** Counts by a key of the day (month, quarter, the date itself), every fresh-or-frozen row together. */
export function bucket(days: (C & { date: string })[], keyOf: (d: string) => string): Map<string, C> {
  const out = new Map<string, C>();
  for (const d of days) {
    const k = keyOf(d.date);
    let c = out.get(k);
    if (!c) { c = zero(); out.set(k, c); }
    add(c, d);
  }
  return out;
}

/* ---------- markup ---------- */
export const esc = (s: unknown) => String(s).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
/** A tooltip: the title (escaped) and lines of markup the caller built, escaped once more for the attribute. */
export const T = (title: string, lines: string[]) => esc(`<b>${esc(title)}</b><br>` + lines.filter(Boolean).join("<br>"));
/** Markup to plain text, for the (i). */
export const plain = (h: string) => h.replace(/<[^>]+>/g, "").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&amp;/g, "&").trim();
export const F = "var(--sys)";
export type Scale = ((v: number) => number) & { inv?: (p: number) => number };
export function lin(d0: number, d1: number, r0: number, r1: number): Scale {
  return (v: number) => r0 + (v - d0) / (d1 - d0 || 1) * (r1 - r0);
}
export function yAxis(y: Scale, ticks: number[], x0: number, x1: number, f: (t: number) => string | number) {
  return `<g class="gl">${ticks.map((t) => `<line x1="${x0}" x2="${x1}" y1="${y(t)}" y2="${y(t)}"/>`).join("")}</g><g class="ax">${ticks.map((t) => `<text x="${x0 - 8}" y="${y(t) + 4}" text-anchor="end">${f(t)}</text>`).join("")}</g>`;
}
export const svg = (W: number, H: number, aria: string, inner: string, cls = "") =>
  `<svg${cls ? ` class="${cls}"` : ""} viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="${esc(aria)}">${inner}</svg>`;
export const key = (items: [string, string][]) => `<div class="key">${items.map(([sw, l]) => `<span>${sw}${esc(l)}</span>`).join("")}</div>`;
export const swatch = (style: string) => `<span class="sw" style="${style}"></span>`;
export const dotKey = (style: string) => `<span class="dot" style="${style}"></span>`;
export const VKEY = key([[swatch("background:var(--above)"), "Clearly above"], [swatch("background:var(--below)"), "Clearly below"], [swatch("background:var(--same)"), "No clear difference"],
  [swatch("background:rgba(125,143,166,.28);border:1.5px dashed var(--same)"), "Under 20 results"], ['<span style="display:inline-block;width:18px;border-top:2px dashed #2E3645"></span>', "Whole selection"]]);

export function verdictText(groups: G[], scope: string) {
  const ab = groups.filter((d) => d.v === "above"), be = groups.filter((d) => d.v === "below");
  const nm = (a: G[]) => a.length > 4 ? a.slice(0, 3).map((d) => `<b>${esc(d.name)}</b>`).join(", ") + ` and ${a.length - 3} more` : a.map((d) => `<b>${esc(d.name)}</b>`).join(", ");
  if (!ab.length && !be.length) return `No group's interval sits wholly off ${scope}: no clear difference by this measure.`;
  return `${ab.length ? `${nm(ab)} ${ab.length > 1 ? "sit" : "sits"} clearly above ${scope}` : ""}${ab.length && be.length ? "; " : ""}${be.length ? `${nm(be)} ${be.length > 1 ? "sit" : "sits"} clearly below${ab.length ? "" : " " + scope}` : ""}. Every other group's interval crosses the line: no clear difference.`;
}

/* ---------- charts ---------- */
export type ForestOpts = {
  W?: number; L?: number; R?: number; rowH?: number; min?: number; max?: number; ticks?: number[]; cut?: number;
  few?: (d: G) => boolean; what?: string; of?: string; refLabel?: string; valueHead?: string; aria?: string; second?: boolean;
};
/** Rate rows against a reference: a bar from 0 to the rate (a dot when the axis does not start at 0), the 95% interval
 * across it, coloured only when the whole interval sits off the reference. */
export function forestSVG(groups: G[], prog: number, o: ForestOpts = {}) {
  const W = o.W || 760, L = o.L || 190, R = o.R || 150, rowH = o.rowH || 46, top = 40, H = top + groups.length * rowH + 34;
  const lo = o.min ?? 0, hi = o.max ?? 1, bars = lo === 0, x = lin(lo, hi, L, W - R), ticks = o.ticks || [0, .25, .5, .75, 1];
  let out = `<g class="gl">${ticks.map((t) => `<line x1="${x(t)}" x2="${x(t)}" y1="${top - 6}" y2="${H - 30}"/>`).join("")}</g>
   <g class="ax">${ticks.map((t) => `<text x="${x(t)}" y="${H - 8}" text-anchor="middle">${Math.round(t * 100)}%</text>`).join("")}</g>`;
  groups.forEach((d, i) => {
    const v = d.v ?? "same", y = top + i * rowH + rowH / 2, c = VC[v], n = o.second ? d.n2 : d.n, k = o.second ? d.k2 : d.k;
    const few = o.few ? o.few(d) : n < SMALL_SAMPLE, cut = o.cut || 24, name = d.name.length > cut ? d.name.slice(0, cut - 1) + "…" : d.name;
    const px = x(Math.min(hi, Math.max(lo, d.p))), bh = Math.min(20, rowH * .46);
    out += `<text x="4" y="${y + 5}" class="rowlab">${esc(name)}</text>`;
    if (bars) out += `<rect x="${x(lo)}" y="${y - bh / 2}" width="${x(hi) - x(lo)}" height="${bh}" rx="${bh / 2}" fill="#EEF1F6"/>
      <rect class="gbar" style="animation-delay:${i * 70}ms" x="${x(lo)}" y="${y - bh / 2}" width="${Math.max(bh, px - x(lo))}" height="${bh}" rx="${bh / 2}" fill="${c}" ${few ? `fill-opacity=".28" stroke="${c}" stroke-width="1.5" stroke-dasharray="4 3"` : ""}/>`;
    const a = x(Math.max(lo, d.lo)), b = x(Math.min(hi, d.hi));
    out += `<line x1="${a}" x2="${b}" y1="${y}" y2="${y}" stroke="#1B2030" stroke-opacity=".55" stroke-width="2"/>
      <line x1="${a}" x2="${a}" y1="${y - 6}" y2="${y + 6}" stroke="#1B2030" stroke-opacity=".55" stroke-width="2"/>
      <line x1="${b}" x2="${b}" y1="${y - 6}" y2="${y + 6}" stroke="#1B2030" stroke-opacity=".55" stroke-width="2"/>
      ${bars ? "" : `<circle cx="${px}" cy="${y}" r="8" fill="${few ? "#fff" : c}" stroke="${c}" stroke-width="2.5"/>`}
      <text x="${W - R + 16}" y="${y + 6}" class="tnum" style="font:800 18px ${F};fill:var(--ink)">${pct(d.p)}<tspan style="font:500 13px ${F};fill:var(--ink2)">  ${fmt(n)}${few ? " · few" : ""}</tspan></text>
      <rect class="hit" x="0" y="${y - rowH / 2}" width="${W}" height="${rowH}" data-tip="${T(d.name, [`${o.what || "Pregnant at first check"}: <b>${pct(d.p, 1)}</b> <span class=m>(${pct(d.lo, 1)}–${pct(d.hi, 1)})</span>`,
        `${fmt(k)} of ${fmt(n)} ${o.of || "with a result"}${!o.second && d.wait ? ` · ${fmt(d.wait)} awaiting` : ""}`, `Verdict: ${VW[v]}`, few ? "Fewer than 20 results: low evidence" : ""])}"/>`;
  });
  out += `<line x1="${x(prog)}" x2="${x(prog)}" y1="${top - 16}" y2="${H - 30}" stroke="#2E3645" stroke-width="1.6" stroke-dasharray="6 4"/>
   <text x="${x(prog)}" y="${top - 22}" text-anchor="middle" style="font:700 14px ${F};fill:var(--ink)">${esc(o.refLabel || "Selection")} ${pct(prog, 1)}</text>
   <text x="${W - R + 16}" y="${top - 22}" style="font:600 12.5px ${F};fill:var(--ink2)">${esc(o.valueHead || "Rate · results")}</text>`;
  return svg(W, H, o.aria || "Group rates against the reference rate", out, "grow");
}

export type CardOut = { title: string; info: string; take: string; html: string; more?: { open: boolean; count: number; max: number } };

export type ForestCardOpts = ForestOpts & {
  title: string; info?: string; groups: G[]; prog: number; rows?: number; open?: boolean; scope?: string;
  unrec?: C; unrecWhat?: string;
};
export function forestCard(o: ForestCardOpts): CardOut {
  const groups = o.groups.map((d) => ({ ...d, v: d.v ?? (o.second ? verdict(d.k2, d.n2, o.prog) : verdict(d.k, d.n, o.prog)) }));
  const max = o.rows || 12, shown = o.open ? groups : groups.slice(0, max);
  const u = o.unrec;
  const nr = u && u.N ? `\n\n${fmt(u.N)} transfers have no ${o.unrecWhat || "value recorded"}: left out of this chart${u.n ? ` (${fmt(u.k)} of their ${fmt(u.n)} results Pregnant)` : ""}. A missing entry is a gap in the records, not a group.` : "";
  return {
    title: o.title,
    info: (o.info || "") + " The bar is the rate, the black line across it the 95% interval; a group is coloured only when its whole interval sits off the dashed line." + nr,
    take: groups.length ? verdictText(groups, o.scope || "the selection's rate") : "Nothing to compare under these filters.",
    html: (groups.length ? forestSVG(shown, o.prog, o) : `<p class="empty">Nothing to compare under these filters.</p>`) + VKEY,
    more: groups.length > max ? { open: !!o.open, count: groups.length, max } : undefined,
  };
}

/** A ring per group: the arc is the rate, the thin outer arc its 95% interval, the notch the selection's rate. */
export function ringSVG(g: G, prog: number, label: string) {
  const S = 220, cx = S / 2, cy = S / 2, R = 78, Cc = 2 * Math.PI * R, R2 = R + 17, C2 = 2 * Math.PI * R2, v = g.v ?? "same", c = VC[v], few = g.n < SMALL_SAMPLE;
  const ang = (t: number) => -Math.PI / 2 + t * 2 * Math.PI, pt = (r: number, t: number) => [cx + r * Math.cos(ang(t)), cy + r * Math.sin(ang(t))];
  const [a1, b1] = pt(R - 13, prog), [a2, b2] = pt(R2 + 7, prog);
  return `<svg viewBox="0 0 ${S} ${S + 34}" role="img" aria-label="${esc(label)}: ${pct(g.p, 1)}" class="ring">
    <circle cx="${cx}" cy="${cy}" r="${R}" fill="none" stroke="#EEF1F6" stroke-width="18"/>
    <circle class="ringv" cx="${cx}" cy="${cy}" r="${R}" fill="none" stroke="${c}" stroke-width="18" stroke-linecap="round" ${few ? 'stroke-opacity=".35"' : ""}
      style="--d:${(g.p * Cc).toFixed(1)}px;--c:${Cc.toFixed(1)}px" stroke-dasharray="${(g.p * Cc).toFixed(1)} ${Cc.toFixed(1)}" transform="rotate(-90 ${cx} ${cy})"/>
    <circle cx="${cx}" cy="${cy}" r="${R2}" fill="none" stroke="#1B2030" stroke-opacity=".5" stroke-width="3" stroke-linecap="round"
      stroke-dasharray="${((g.hi - g.lo) * C2).toFixed(1)} ${C2.toFixed(1)}" stroke-dashoffset="${(-g.lo * C2).toFixed(1)}" transform="rotate(-90 ${cx} ${cy})"/>
    <line x1="${a1}" y1="${b1}" x2="${a2}" y2="${b2}" stroke="#2E3645" stroke-width="2" stroke-dasharray="3 2"/>
    <text x="${cx}" y="${cy + 4}" text-anchor="middle" class="tnum" style="font:800 34px ${F};fill:var(--ink)">${pct(g.p, 1)}</text>
    <text x="${cx}" y="${cy + 28}" text-anchor="middle" style="font:600 15px ${F};fill:var(--ink2)">${fmt(g.k)} of ${fmt(g.n)}</text>
    <text x="${cx}" y="${S + 24}" text-anchor="middle" style="font:700 19px ${F};fill:var(--ink)">${esc(label)}</text>
    <circle cx="${cx}" cy="${cy}" r="${R + 22}" fill="transparent" data-tip="${T(g.name, [`Pregnant at first check: <b>${pct(g.p, 1)}</b> <span class=m>(${pct(g.lo, 1)}–${pct(g.hi, 1)})</span>`, `${fmt(g.k)} of ${fmt(g.n)} with a result`, `Verdict: ${VW[v]}`, few ? "Fewer than 20 results: low evidence" : ""])}"/></svg>`;
}

/** Two groups as rings, and the gap between them with its own interval. */
export function pairCard(title: string, info: string, a: G | undefined, b: G | undefined, prog: number): CardOut | null {
  if (!a || !b) return null;
  const d = b.p - a.p, se = Math.sqrt(a.p * (1 - a.p) / a.n + b.p * (1 - b.p) / b.n), dlo = d - 1.96 * se, dhi = d + 1.96 * se, clear = dlo > 0 || dhi < 0;
  const groups = [a, b].map((g) => ({ ...g, v: verdict(g.k, g.n, prog) }));
  const pts = (x: number) => (x > 0 ? "+" : "") + (x * 100).toFixed(1);
  const vc = clear ? (d > 0 ? "var(--above)" : "var(--below)") : "var(--same)";
  return {
    title,
    info: info + " Each ring's arc is the rate; the thin outer arc is its 95% interval; the dashed notch is the selection's rate. A ring is coloured only when its whole interval sits off that rate.",
    take: `${esc(b.name)} ${pct(b.p, 1)} (${fmt(b.n)}) against ${esc(a.name)} ${pct(a.p, 1)} (${fmt(a.n)}): a gap of ${pts(d)} points, 95% interval ${pts(dlo)} to ${pts(dhi)}. ${clear ? "That gap is wider than chance would give." : "The interval includes 0, so the gap is not a clear difference."}`,
    html: `<div class="rings">${groups.map((g) => ringSVG(g, prog, g.name)).join("")}</div>
    <div class="gap" style="--gc:${vc}"><span class="gdot"></span><b class="tnum">${pts(d)} pts</b><span class="tnum">${pts(dlo)} to ${pts(dhi)}</span><span>${clear ? (d > 0 ? `${esc(b.name)} clearly higher` : `${esc(b.name)} clearly lower`) : "no clear difference"}</span></div>`,
  };
}
export const find = (list: G[], name: string) => list.find((g) => g.name === name);

/** Rate per period for each group, against the reference rate. */
export function multiples(o: { title: string; info: string; take: string; groups: { name: string; n: number; by: Map<string, C> }[]; periods: string[]; prog: number;
  unit: string; tick: (p: string) => string; minN?: number; cols?: number; refLabel?: string }): CardOut {
  const per = o.periods, W = 330, H = 170, L = 38, R = 10, Tp = 12, B = 26, x = lin(0, Math.max(1, per.length - 1), L + 8, W - R - 8), y = lin(0, 1, H - B, Tp);
  const panels = o.groups.map((g) => {
    const pts = per.map((p, i) => {
      const f = g.by.get(p);
      if (!f || f.n < (o.minN || 5)) return null;
      const [r, lo, hi] = wilson(f.k, f.n);
      return { i, p, r, lo, hi, n: f.n, k: f.k, v: verdict(f.k, f.n, o.prog) };
    }).filter((p): p is NonNullable<typeof p> => p !== null);
    let s = `<g class="gl">${[0, .5, 1].map((t) => `<line x1="${L}" x2="${W - R}" y1="${y(t)}" y2="${y(t)}"/>`).join("")}</g><g class="ax">${[0, .5, 1].map((t) => `<text x="${L - 6}" y="${y(t) + 4}" text-anchor="end">${t * 100}%</text>`).join("")}${per.map((p, i) => (i % Math.ceil(per.length / 4) === 0 || i === per.length - 1) ? `<text x="${x(i)}" y="${H - 6}" text-anchor="middle">${o.tick(p)}</text>` : "").join("")}</g>
      <line x1="${L}" x2="${W - R}" y1="${y(o.prog)}" y2="${y(o.prog)}" stroke="#2E3645" stroke-dasharray="4 4"/>`;
    if (pts.length > 1) s += `<path d="${pts.map((p, j) => (j ? "L" : "M") + x(p.i) + "," + y(p.hi)).join("")}${pts.slice().reverse().map((p) => "L" + x(p.i) + "," + y(p.lo)).join("")}Z" fill="#7e89ca" opacity=".16"/>
      <path d="${pts.map((p, j) => (j ? "L" : "M") + x(p.i) + "," + y(p.r)).join("")}" fill="none" stroke="#4f5aa8" stroke-width="2"/>`;
    pts.forEach((p) => { s += `<circle cx="${x(p.i)}" cy="${y(p.r)}" r="${p.n < SMALL_SAMPLE ? 3.5 : 4.5}" fill="${p.n < SMALL_SAMPLE ? "#fff" : VC[p.v]}" stroke="${VC[p.v]}" stroke-width="2"/><circle class="hit" cx="${x(p.i)}" cy="${y(p.r)}" r="11" data-tip="${T(g.name + " · " + p.p, [`${pct(p.r, 1)} <span class=m>(${pct(p.lo)}–${pct(p.hi)})</span>`, `${fmt(p.k)} of ${fmt(p.n)} with a result`, VW[p.v]])}"/>`; });
    const last = pts.at(-1);
    return `<div><div class="mtitle">${esc(g.name)}</div><div class="msub">${fmt(g.n)} results · ${pts.length} ${o.unit}${last ? ` · latest ${last.p}: ${pct(last.r)} of ${last.n}` : ""}</div>
      ${svg(W, H, `${g.name} by period`, s)}</div>`;
  });
  return {
    title: o.title, info: o.info, take: o.take,
    html: `<div class="multi" style="grid-template-columns:repeat(${o.cols || 4},minmax(0,1fr))">${panels.join("")}</div>` +
      key([[dotKey("background:var(--above)"), "Clearly above"], [dotKey("background:var(--below)"), "Clearly below"], [dotKey("background:var(--same)"), "No clear difference"],
        [dotKey("border:2px solid var(--same);background:#fff"), "Under 20 results"], [swatch("background:#7e89ca;opacity:.35"), "95% interval"], ['<span style="display:inline-block;width:16px;border-top:2px dashed #2E3645"></span>', o.refLabel || "Selection's rate"]]),
  };
}

/** A small line for a KPI card. */
export function spark(vals: (number | null)[], w: number, h: number, color: string, opts: { lo?: number; hi?: number } = {}) {
  const pts = vals.map((v, i) => [i, v] as const).filter((p): p is readonly [number, number] => p[1] != null && isFinite(p[1]));
  if (pts.length < 2) return "";
  const lo = opts.lo ?? Math.min(...pts.map((p) => p[1])), hi = opts.hi ?? Math.max(...pts.map((p) => p[1]));
  const x = lin(0, vals.length - 1, 2, w - 2), y = lin(lo, hi, h - 3, 3);
  const d = pts.map((p, i) => (i ? "L" : "M") + x(p[0]).toFixed(1) + "," + y(p[1]).toFixed(1)).join("");
  const last = pts[pts.length - 1];
  return `<svg class="spark" width="100%" height="${h}" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true"><path d="${d}L${x(last[0])},${h}L${x(pts[0][0])},${h}Z" fill="${color}" opacity=".12"/><path d="${d}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round"/><circle cx="${x(last[0])}" cy="${y(last[1])}" r="3" fill="${color}"/></svg>`;
}
export function meter(p: number, lo: number, hi: number) {
  const w = 220;
  if (!isFinite(p)) return "";
  return `<svg width="100%" height="34" viewBox="0 0 ${w} 34" preserveAspectRatio="none" aria-hidden="true"><rect x="0" y="14" width="${w}" height="8" rx="4" fill="#EEF1F6"/><rect x="${lo * w}" y="14" width="${(hi - lo) * w}" height="8" rx="4" fill="#a7b0e0"/><circle cx="${p * w}" cy="18" r="6" fill="#4f5aa8" stroke="#fff" stroke-width="2"/></svg>`;
}
