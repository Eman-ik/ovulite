/**
 * The analysis pages' charts, each drawn from the server's counts (GET /analytics/explore) into markup with its title and
 * the words for its (i). Ported from the prototype the owner approved on 19 December 2026 (DEC-193).
 */
import {
  type C, type CardOut, type Explore, type G, type Group, type LabMonth, type Rate, type Verdict,
  F, MN, NR, T, VC, VKEY, VW, add, bucket, daysAgo, dlab, dotKey, esc, fmt, forestSVG, gone, groupsOf, key, lin, mlong,
  monthEnd, monthsBetween, pct, quarter, quartersBetween, rated, svg, swatch, verdict, wilson, yAxis, zero,
} from "./kit";
import { SMALL_SAMPLE } from "@/lib/chartPalette";

export type Grain = "auto" | "day" | "week" | "month";

/* ---------- the trend ---------- */
const WORD = { month: "month", week: "week", day: "day" } as const;
function bucketKey(d: string, g: "day" | "week" | "month") {
  if (g === "month") return d.slice(0, 7);
  if (g === "day") return d;
  const t = Date.parse(d + "T00:00:00Z"), wd = (new Date(t).getUTCDay() + 6) % 7;
  return new Date(t - wd * 864e5).toISOString().slice(0, 10);
}
function bucketsBetween(a: string, b: string, g: "day" | "week" | "month") {
  if (g === "month") return monthsBetween(a, b);
  const out: string[] = [], step = g === "week" ? 7 : 1;
  for (let t = Date.parse(a + "T00:00:00Z"); t <= Date.parse(b + "T00:00:00Z"); t += step * 864e5) out.push(new Date(t).toISOString().slice(0, 10));
  return out;
}
const bucketEnd = (k: string, g: "day" | "week" | "month") => g === "month" ? monthEnd(k) : new Date(Date.parse(k + "T00:00:00Z") + (g === "week" ? 6 : 0) * 864e5);
function blab(k: string, g: "day" | "week" | "month", first: boolean) {
  if (g === "month") return MN[+k.slice(5) - 1] + (k.slice(5) === "01" || first ? " " + k.slice(2, 4) : "");
  return `${+k.slice(8)} ${MN[+k.slice(5, 7) - 1]}${first || (k.slice(5, 7) === "01" && +k.slice(8) <= (g === "week" ? 7 : 1)) ? " " + k.slice(2, 4) : ""}`;
}
export function spanOf(x: Explore) {
  const ds = x.days.map((d) => d.date).sort();
  return ds.length ? (Date.parse(ds[ds.length - 1]) - Date.parse(ds[0])) / 864e5 : 0;
}
export function trendGrain(x: Explore, grain: Grain) {
  const span = spanOf(x), auto = span > 200 ? "month" : span > 45 ? "week" : "day" as const;
  let g: "day" | "week" | "month" = grain === "auto" ? auto : grain;
  if (g === "day" && span > 365) g = auto;
  return { g, span, auto };
}

export function drawTrend(x: Explore, grain: Grain): CardOut {
  const { g } = trendGrain(x, grain), prog = x.total.k / x.total.n;
  const by = bucket(x.days, (d) => bucketKey(d, g)), ks = [...by.keys()].sort();
  const bs = ks.length ? bucketsBetween(ks[0], ks[ks.length - 1], g) : [];
  const pts = bs.map((b) => { const c = by.get(b) ?? zero(); const [p, lo, hi] = wilson(c.k, c.n); return { b, ...c, p, lo, hi, incomplete: daysAgo(bucketEnd(b, g)) < 60 && c.wait > 0 }; });
  const W = 1400, H = 610, L = 64, R = 24, Tp = 26, ch = 330, cy0 = H - 20, chh = 120;
  const xs = lin(0, Math.max(1, bs.length - 1), L + 18, W - R - 18), y = lin(0, 1, Tp + ch, Tp);
  const ok = pts.filter((p) => p.n >= 5), seq = ok.filter((p) => !p.incomplete), inc = ok.filter((p) => p.incomplete), xi = (p: { b: string }) => xs(bs.indexOf(p.b));
  let band = "", line = "", area = "", dots = "";
  if (seq.length > 1) {
    band = `<path d="${seq.map((p, i) => (i ? "L" : "M") + xi(p) + "," + y(p.hi)).join("")}${seq.slice().reverse().map((p) => "L" + xi(p) + "," + y(p.lo)).join("")}Z" fill="#7e89ca" opacity=".16"/>`;
    const d = seq.map((p, i) => (i ? "L" : "M") + xi(p) + "," + y(p.p)).join("");
    area = `<path d="${d}L${xi(seq[seq.length - 1])},${y(0)}L${xi(seq[0])},${y(0)}Z" fill="url(#tgrad)"/>`;
    line = `<path d="${d}" fill="none" stroke="#4f5aa8" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>`;
  }
  if (inc.length && seq.length) { const a = seq[seq.length - 1]; line += `<path d="M${xi(a)},${y(a.p)}${inc.map((p) => "L" + xi(p) + "," + y(p.p)).join("")}" fill="none" stroke="#4f5aa8" stroke-width="2" stroke-dasharray="5 5"/>`; }
  ok.forEach((p) => { const cx = xi(p); dots += `<line x1="${cx}" x2="${cx}" y1="${y(p.lo)}" y2="${y(p.hi)}" stroke="#4f5aa8" stroke-opacity=".3" stroke-width="2"/>
    <circle cx="${cx}" cy="${y(p.p)}" r="${bs.length > 60 ? 3.5 : p.n < SMALL_SAMPLE ? 5 : 7}" fill="${p.incomplete || p.n < SMALL_SAMPLE ? "#fff" : "#4f5aa8"}" stroke="#4f5aa8" stroke-width="2.5"/>`; });
  const maxN = Math.max(1, ...pts.map((p) => p.N)), yc = lin(0, maxN, cy0, cy0 - chh), step = (W - L - R) / Math.max(1, bs.length), bw = Math.max(2, Math.min(34, step * .62));
  const bars = pts.map((p, i) => { const cx = xi(p), hRes = yc(0) - yc(p.n), hW = yc(0) - yc(p.wait + p.re + gone(p));
    return `<rect class="gbarv" style="animation-delay:${Math.min(i * 18, 900)}ms" x="${cx - bw / 2}" y="${yc(p.n)}" width="${bw}" height="${Math.max(0, hRes)}" rx="${Math.min(5, bw / 3)}" fill="#a4c6e8"/>${hW > 0.5 ? `<rect x="${cx - bw / 2}" y="${yc(p.n) - hW - 1}" width="${bw}" height="${hW}" rx="2" fill="#fdfcf8" stroke="#7d86a8" stroke-dasharray="2 2"/>` : ""}`; }).join("");
  const hits = pts.map((p) => { const cx = xi(p); return `<rect class="hit" x="${cx - step / 2}" y="${Tp}" width="${step}" height="${H - Tp}" data-tip="${T((g === "week" ? "Week of " : "") + (g === "month" ? mlong(p.b) : dlab(p.b)),
    [p.n ? `Pregnant at first check: <b>${pct(p.p, 1)}</b> <span class=m>(${pct(p.lo)}–${pct(p.hi)})</span>` : "No results yet", `${fmt(p.k)} of ${fmt(p.n)} with a result · ${fmt(p.N)} transfers`,
      p.wait ? `${fmt(p.wait)} awaiting${p.incomplete ? " · checks still due" : ""}` : "", p.n && p.n < SMALL_SAMPLE ? "Fewer than 20 results: low evidence" : ""])}"/>`; }).join("");
  const every = Math.ceil(bs.length / 16) || 1;
  const xt = bs.map((k, i) => i % every ? "" : `<text x="${xs(i)}" y="${Tp + ch + 24}" text-anchor="middle">${blab(k, g, i === 0)}</text>`).join("");
  const best = seq.filter((p) => p.n >= SMALL_SAMPLE);
  let take: string;
  if (best.length >= 2) {
    const hi = best.reduce((a, b) => b.p > a.p ? b : a), lo = best.reduce((a, b) => b.p < a.p ? b : a), clear = lo.hi < hi.lo;
    take = `${WORD[g][0].toUpperCase() + WORD[g].slice(1)}ly rates ran from ${pct(lo.p)} (${blab(lo.b, g, true)}) to ${pct(hi.p)} (${blab(hi.b, g, true)}); ${clear ? "that gap is wider than chance would give." : "their intervals overlap, so the gap may be chance."}${inc.length ? ` The last ${inc.length > 1 ? inc.length + " points are" : "point is"} hollow: checks are still due.` : ""}`;
  } else take = `Too few ${WORD[g]}s with 20 or more results to compare.`;
  return {
    title: `Pregnancy at the first check, ${WORD[g]} by ${WORD[g]}`,
    info: `Each point is a ${WORD[g]}'s rate with its 95% interval (the shaded band); a ${WORD[g]} with fewer than 5 results has no point. Hollow: fewer than 20 results, or checks still due (dashed). The bars count each ${WORD[g]}'s transfers: solid with a result, dashed still awaiting. The dashed line is the rate across the whole selection. Day is offered for a year or less.`,
    take,
    html: svg(W, H, `First-check pregnancy rate by ${WORD[g]}`, `<defs><linearGradient id="tgrad" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#7e89ca" stop-opacity=".32"/><stop offset="1" stop-color="#7e89ca" stop-opacity="0"/></linearGradient></defs>
   ${yAxis(y, [0, .2, .4, .6, .8, 1], L, W - R, (t) => Math.round(t * 100) + "%")}
   ${area}<line x1="${L}" x2="${W - R}" y1="${y(prog)}" y2="${y(prog)}" stroke="#2E3645" stroke-dasharray="6 5" stroke-width="1.5"/>
   <text x="${W - R}" y="${y(prog) - 9}" text-anchor="end" style="font:700 15px ${F};fill:var(--ink)">Selection ${pct(prog, 1)}</text>
   ${band}${line}${dots}<g class="ax">${xt}</g>
   <text x="${L - 10}" y="${cy0 - chh + 5}" text-anchor="end" class="small">${fmt(maxN)}</text><text x="${L - 10}" y="${cy0 + 5}" text-anchor="end" class="small">0</text>
   <text x="${L}" y="${cy0 - chh - 14}" class="small" style="font-weight:700">Transfers per ${WORD[g]}</text>
   <line x1="${L}" x2="${W - R}" y1="${cy0}" y2="${cy0}" stroke="#C9D3DD"/>${bars}${hits}`) +
      key([[dotKey("background:#4f5aa8"), "Rate"], [swatch("background:#7e89ca;opacity:.35"), "95% interval"], [dotKey("border:2px solid #4f5aa8;background:#fff"), "Under 20 results or checks due"],
        [swatch("background:#a4c6e8"), "With a result"], [swatch("background:#fdfcf8;border:1px dashed #7d86a8"), "Awaiting"]]),
  };
}

/* ---------- groups against the selection ---------- */
export const DIMS: [string, string][] = [["donor_breed", "Donor breed"], ["recipient_breed", "Recipient breed"], ["protocol", "Protocol"], ["fresh_or_frozen", "Fresh or frozen"],
  ["cow_or_heifer", "Cow or heifer"], ["heat", "Heat observed"], ["embryo_stage", "Embryo stage"], ["farm", "Farm"]];

export function drawForest(x: Explore, dim: string, open: boolean): CardOut {
  const prog = x.total.k / x.total.n;
  const all = groupsOf(x.groups[dim]).map((g) => ({ ...g, v: verdict(g.k, g.n, prog) }));
  const groups = open ? all : all.slice(0, 12);
  const ab = all.filter((d) => d.v === "above"), be = all.filter((d) => d.v === "below");
  const take = ab.length || be.length ? `${ab.length ? `<b>${ab.map((d) => esc(d.name)).join(", ")}</b> ${ab.length > 1 ? "sit" : "sits"} clearly above the selection's rate` : ""}${ab.length && be.length ? "; " : ""}${be.length ? `<b>${be.map((d) => esc(d.name)).join(", ")}</b> ${be.length > 1 ? "sit" : "sits"} clearly below` : ""}. Every other group's interval crosses the line: no clear difference.` : "No group's interval sits wholly off the selection's rate: no clear difference by this measure.";
  return {
    title: "Which groups differ from the rest?",
    info: "Each row: a group's first-check pregnancy rate with its 95% interval. A group is coloured only when its whole interval sits above (dark blue) or below (rose) the selection's rate; otherwise it is grey, however far its rate lies. Pale and dashed: fewer than 20 results. Sorted by number of results, never by rate.",
    take,
    html: (groups.length ? forestSVG(groups, prog, { W: 1400, L: 280, R: 200, cut: 34, aria: "Group rates against the selection's rate" }) : `<p class="empty">Nothing to compare under these filters.</p>`) + VKEY,
    more: all.length > 12 ? { open, count: all.length, max: 12 } : undefined,
  };
}

export type Finding = { dim: string; dl: string; name: string; p: number; lo: number; hi: number; n: number; k: number; v: Verdict; gap: number };
export function findings(x: Explore) {
  const prog = x.total.k / x.total.n;
  let tested = 0;
  const found: Finding[] = [];
  DIMS.forEach(([dim, dl]) => {
    const list = groupsOf(x.groups[dim]);
    if (list.length < 2) return;
    list.forEach((g) => {
      if (g.n < SMALL_SAMPLE) return;
      tested++;
      const v = g.lo > prog ? "above" : g.hi < prog ? "below" : null;
      if (v) found.push({ dim, dl, name: g.name, p: g.p, lo: g.lo, hi: g.hi, n: g.n, k: g.k, v, gap: Math.min(Math.abs(g.lo - prog), Math.abs(g.hi - prog)) });
    });
  });
  found.sort((a, b) => b.gap - a.gap);
  const chance = Math.round(tested * 0.05);
  const take = found.length
    ? `<b>${found.length}</b> of ${tested} groups with 20 or more results differ clearly from the selection's rate; chance alone would give about <b>${chance}</b>. A difference is worth a look, not proof of a cause: groups overlap (a breed may come mostly from one farm).`
    : tested ? `None of the ${tested} groups with 20 or more results differs clearly from the selection's rate.` : "No group has 20 or more results under these filters: too few to compare.";
  return {
    card: {
      title: "Worth a look",
      info: "Every group of every comparison below (donor and recipient breed, protocol, fresh or frozen, cow or heifer, heat, embryo stage, farm) is tested against the selection's rate. Only groups with 20 or more results whose whole 95% interval sits above or below it are listed, the clearest first. Click one to open its comparison.",
      take, html: "",
    } as CardOut,
    found: found.slice(0, 4), prog,
  };
}

/* ---------- donors: funnel plot ---------- */
export function drawFunnelPlot(x: Explore): CardOut {
  const p0 = x.total.k / x.total.n;
  const ds = (x.groups.donor ?? []).filter((g) => g.key !== NR && g.n >= 5).map((g) => ({ id: g.key, k: g.k, n: g.n, p: g.k / g.n }));
  const W = 560, H = 470, L = 46, R = 14, Tp = 14, B = 40, maxN = Math.max(20, ...ds.map((d) => d.n));
  const xs = lin(0, maxN * 1.05, L, W - R), y = lin(0, 1, H - B, Tp);
  const lim = (z: number, sign: number) => { let d = ""; for (let n = 5; n <= maxN * 1.05; n += 1) { const v = p0 + sign * z * Math.sqrt(p0 * (1 - p0) / n); d += (n === 5 ? "M" : "L") + xs(n).toFixed(1) + "," + y(Math.max(0, Math.min(1, v))).toFixed(1); } return d; };
  let out = yAxis(y, [0, .25, .5, .75, 1], L, W - R, (t) => t * 100 + "%");
  const st = maxN > 100 ? 25 : maxN > 50 ? 20 : 10, xt = Array.from({ length: Math.floor(maxN / st) + 1 }, (_, i) => i * st);
  out += `<g class="ax">${xt.map((t) => `<text x="${xs(t)}" y="${H - B + 18}" text-anchor="middle">${t}</text>`).join("")}<text x="${(L + W - R) / 2}" y="${H - 4}" text-anchor="middle">Results per donor</text></g>`;
  out += `<path d="${lim(3.09, 1)}" fill="none" stroke="#2E3645" stroke-width="1.2" stroke-dasharray="2 3"/><path d="${lim(3.09, -1)}" fill="none" stroke="#2E3645" stroke-width="1.2" stroke-dasharray="2 3"/>
   <path d="${lim(1.96, 1)}" fill="none" stroke="#2E3645" stroke-opacity=".55" stroke-width="1.2"/><path d="${lim(1.96, -1)}" fill="none" stroke="#2E3645" stroke-opacity=".55" stroke-width="1.2"/>
   <line x1="${L}" x2="${W - R}" y1="${y(p0)}" y2="${y(p0)}" stroke="#2E3645" stroke-width="1.4" stroke-dasharray="5 4"/>`;
  let out95 = 0, outer = 0;
  const pts = ds.map((d) => { const z = (d.p - p0) / Math.sqrt(p0 * (1 - p0) / d.n); const v: Verdict = z > 3.09 ? "above" : z < -3.09 ? "below" : "same"; if (Math.abs(z) > 1.96) out95++; if (v !== "same") outer++; return { ...d, v }; });
  pts.sort((a, b) => Number(b.v === "same") - Number(a.v === "same")).forEach((d) => {
    out += `<circle cx="${xs(d.n)}" cy="${y(d.p)}" r="${d.v === "same" ? 4 : 5.5}" fill="${VC[d.v]}" fill-opacity="${d.v === "same" ? .45 : 1}" stroke="#fff" stroke-width="1.5" data-tip="${T("Donor " + d.id, [`<b>${pct(d.p, 1)}</b> pregnant at first check`, `${fmt(d.k)} of ${fmt(d.n)} results`, d.v === "same" ? "Inside the 99.8% limits" : "Outside the 99.8% limits: " + VW[d.v]])}"/>`;
  });
  return {
    title: "Donors: real differences or chance?",
    info: "A funnel plot. Each dot is a donor: her rate against her number of results. The funnel is how far a donor's rate can stray from the selection's rate by chance alone (solid 95%, dotted 99.8%); small donors stray more. Only a donor outside the dotted funnel is coloured.",
    take: `${pts.length} donors with 5 or more results. <b>${out95}</b> fall outside the 95% limits, where chance alone would put about <b>${Math.round(pts.length * 0.05)}</b>; <b>${outer}</b> fall outside the 99.8% limits.`,
    html: svg(W, H, "Funnel plot of donor rates", out) + key([[dotKey("background:var(--above)"), "Above 99.8% limit"], [dotKey("background:var(--below)"), "Below"], [dotKey("background:var(--same);opacity:.5"), "Within chance"],
      [swatch("height:2px;width:16px;background:#2E3645;opacity:.55"), "95%"], [swatch("height:0;width:16px;border-top:2px dotted #2E3645"), "99.8%"]]),
  };
}

/* ---------- CL size and body condition ---------- */
const CL_BANDS = ["under 10", "10–13", "13–16", "16–19", "19 or more"], BCS_BANDS = ["≤ 3.0", "3.25", "3.5", "≥ 3.75"];
export function drawBio(x: Explore): CardOut {
  const prog = x.total.k / x.total.n;
  const pick = (dim: string, bands: string[]) => bands.map((b) => rated(b, (x.groups[dim] ?? []).find((g) => g.key === b) ?? zero()));
  const cl = pick("cl_size", CL_BANDS), bc = pick("body_condition", BCS_BANDS);
  const H = 280, W = 660;
  function panel(data: G[], x0: number, w: number, title: string, unit: string) {
    const Tp = 30, B = 46, y = lin(0, 1, H - B, Tp), bw = w / data.length;
    let o = `<text x="${x0}" y="14" style="font:700 13px ${F};fill:var(--ink)">${title}</text><g class="gl">${[0, .25, .5, .75, 1].map((t) => `<line x1="${x0}" x2="${x0 + w}" y1="${y(t)}" y2="${y(t)}"/>`).join("")}</g>
      <line x1="${x0}" x2="${x0 + w}" y1="${y(prog)}" y2="${y(prog)}" stroke="#2E3645" stroke-dasharray="5 4" stroke-width="1.2"/>`;
    data.forEach((d, i) => {
      const cx = x0 + bw * (i + .5);
      if (!d.n) return;
      const v = verdict(d.k, d.n, prog), c = VC[v], few = d.n < SMALL_SAMPLE;
      o += `<line x1="${cx}" x2="${cx}" y1="${y(d.lo)}" y2="${y(d.hi)}" stroke="${c}" stroke-width="3" stroke-linecap="round" opacity="${few ? .5 : .9}"/>
        <circle cx="${cx}" cy="${y(d.p)}" r="6.5" fill="${few ? "#fff" : c}" stroke="${c}" stroke-width="2.2"/>
        <text x="${cx + 11}" y="${y(d.p) + 4}" style="font:700 13px ${F};fill:var(--ink)">${pct(d.p)}</text>
        <text x="${cx}" y="${H - B + 18}" text-anchor="middle" style="font-size:13px;fill:var(--ink)">${esc(d.name)}</text>
        <text x="${cx}" y="${H - B + 34}" text-anchor="middle" class="small">n ${fmt(d.n)}</text>
        <rect class="hit" x="${cx - bw / 2}" y="${Tp}" width="${bw}" height="${H - Tp}" data-tip="${T(`${title}: ${d.name}${unit}`, [`<b>${pct(d.p, 1)}</b> <span class=m>(${pct(d.lo, 1)}–${pct(d.hi, 1)})</span>`, `${fmt(d.k)} of ${fmt(d.n)} with a result`, `Verdict: ${VW[v]}`])}"/>`;
    });
    return o;
  }
  const axis = `<g class="ax">${[0, .25, .5, .75, 1].map((t) => `<text x="38" y="${lin(0, 1, H - 46, 30)(t) + 4}" text-anchor="end">${t * 100}%</text>`).join("")}</g>`;
  const big = cl.filter((d) => d.n >= SMALL_SAMPLE);
  let take = "Too few results by CL size to compare.";
  if (big.length >= 2) {
    const mx = big.reduce((a, b) => b.p > a.p ? b : a), mn = big.reduce((a, b) => b.p < a.p ? b : a), clear = mn.hi < mx.lo;
    take = `By CL size the rate runs from <b>${pct(mn.p)}</b> (${esc(mn.name)} mm) to <b>${pct(mx.p)}</b> (${esc(mx.name)} mm)${clear ? ", a difference wider than chance" : ", within what chance could give"}. ${bc.filter((d) => d.n >= SMALL_SAMPLE && verdict(d.k, d.n, prog) !== "same").length ? "Some body-condition groups differ clearly (coloured)." : "No body-condition group differs clearly."}`;
  }
  return {
    title: "What the recipient brings: CL size and body condition",
    info: "First-check pregnancy rate by the recipient's corpus luteum size (mm, measured at transfer) and body condition score (quarter points). Coloured only when the whole interval sits off the selection's rate (dashed). Transfers with no measurement are left out of that panel.",
    take, html: svg(W, H, "Rate by CL size and BCS", axis + panel(cl, 48, 350, "CL size (mm)", " mm") + panel(bc, 425, 235, "Body condition (BCS)", "")),
  };
}

/* ---------- when the checks happen ---------- */
/** `wide`: drawn for a card of the whole page, so its text keeps the size of the other charts. */
export function drawTiming(x: Explore, wide = false): CardOut {
  const W = wide ? 1340 : 660, P = wide ? 620 : 300, X2 = wide ? 700 : 350;
  function hist(pairs: [number, number][], lo: number, hi: number, step: number, x0: number, w: number, title: string, win: [number, number] | null, winLab: string) {
    const H = 250, Tp = 30, B = 40, nb = Math.ceil((hi - lo) / step), cnt = Array<number>(nb).fill(0);
    let over = 0, total = 0;
    pairs.forEach(([v, c]) => { total += c; if (v < lo) return; const i = Math.floor((v - lo) / step); if (i >= nb) over += c; else cnt[i] += c; });
    const sorted = pairs.slice().sort((a, b) => a[0] - b[0]);
    let acc = 0, med = NaN;
    for (const [v, c] of sorted) { acc += c; if (acc > total / 2) { med = v; break; } }
    const mx = Math.max(1, ...cnt), xs = lin(lo, hi, x0, x0 + w), y = lin(0, mx, H - B, Tp);
    let o = `<text x="${x0}" y="14" style="font:700 13px ${F};fill:var(--ink)">${title}</text>`;
    if (win) o += `<rect x="${xs(Math.max(lo, win[0]))}" y="${Tp}" width="${xs(Math.min(hi, win[1])) - xs(Math.max(lo, win[0]))}" height="${H - B - Tp}" fill="#EAF1F1"/><text x="${xs(Math.min(hi, win[1])) - 6}" y="${H - B - 8}" text-anchor="end" class="small">${winLab}</text>`;
    cnt.forEach((c, i) => { const bx = xs(lo + i * step) + 1, bw = xs(lo + step) - xs(lo) - 2; o += `<rect x="${bx}" y="${y(c)}" width="${bw}" height="${H - B - y(c)}" rx="2" fill="#7e89ca" data-tip="${T(`${lo + i * step}–${lo + (i + 1) * step - 1} days`, [`${fmt(c)} transfers`])}"/>`; });
    if (isFinite(med)) o += `<line x1="${xs(med)}" x2="${xs(med)}" y1="${Tp - 4}" y2="${H - B}" stroke="#2E3645" stroke-width="1.5"/><text x="${xs(med) + 5}" y="${Tp + 2}" style="font:700 13px ${F};fill:var(--ink)">median ${med} days</text>`;
    o += `<line x1="${x0}" x2="${x0 + w}" y1="${H - B}" y2="${H - B}" stroke="#C9D3DD"/><g class="ax">${Array.from({ length: 5 }, (_, i) => lo + i * (hi - lo) / 4).map((t) => `<text x="${xs(t)}" y="${H - B + 16}" text-anchor="middle">${t}</text>`).join("")}<text x="${x0 + w / 2}" y="${H - 6}" text-anchor="middle">days after transfer${over ? ` · ${over} later` : ""}</text></g>`;
    return { o, med, total };
  }
  const a = hist(x.check_days.first, 10, 70, 2, 10, P, "Days to the first check", [25, 60], "due 25–60 days"), b = hist(x.check_days.second, 40, 140, 4, X2, P, "Days to the second check", null, "");
  const inWin = x.check_days.first.filter(([v]) => v >= 25 && v <= 60).reduce((s, [, c]) => s + c, 0);
  return {
    title: "When the checks happen",
    info: "How many days after the transfer each check was recorded. The shaded band is when a first check is due (25 to 60 days after the transfer). Checks not yet done are not shown.",
    take: a.total ? `The first check came at a median of <b>${a.med} days</b>; <b>${pct(inWin / a.total, 1)}</b> fell inside the 25 to 60 day window.${b.total ? ` The second came at a median of <b>${b.med} days</b>.` : ""}` : "No check is recorded with its date under these filters.",
    html: svg(W, 250, "Days from transfer to first and second check", a.o + b.o),
  };
}

/* ---------- the laboratory month by month ---------- */
export function drawLabMonths(months: LabMonth[], filtersApplied: string[]): CardOut {
  const ms = months.filter((m) => m.sessions >= 3);
  type P = { m: string; p: number; lo: number | null; hi: number | null; k: number; n: number; s: number };
  const rate = (r: Rate, m: string): P | null => r.p == null ? null : { m, p: r.p, lo: r.lo, hi: r.hi, k: r.k, n: r.n, s: r.s };
  const metrics: [string, (m: LabMonth) => P | null, boolean][] = [
    ["Oocytes recovered per OPU", (m) => m.rec_mean == null ? null : { m: m.month, p: m.rec_mean, lo: null, hi: null, k: 0, n: m.rec_sessions, s: m.rec_sessions }, false],
    ["Maturation (mature ÷ put to IVF)", (m) => rate(m.mat, m.month), true],
    ["Cleavage (cleaved ÷ put to IVF)", (m) => rate(m.clv, m.month), true],
    ["Blastocysts (÷ put to IVF)", (m) => rate(m.bl, m.month), true]];
  const W = 330, H = 170, L = 38, R = 8, Tp = 10, B = 26, idx = ms.map((m) => m.month);
  const cells = metrics.map(([title, fn, isRate]) => {
    const pts = ms.map(fn).filter((p): p is P => p !== null);
    if (!pts.length) return `<div><div class="mtitle">${title}</div><div class="msub">— (no data)</div></div>`;
    const vals = pts.flatMap((p) => isRate ? [p.lo ?? p.p, p.hi ?? p.p] : [p.p]);
    const lo = isRate ? Math.max(0, Math.floor(Math.min(...vals) * 10) / 10 - 0.05) : 0, hi = isRate ? Math.min(1, Math.ceil(Math.max(...vals) * 10) / 10 + 0.05) : Math.ceil(Math.max(...vals) / 5) * 5 + 2;
    const xs = lin(0, Math.max(1, idx.length - 1), L + 6, W - R - 6), y = lin(lo, hi, H - B, Tp), xi = (p: P) => xs(idx.indexOf(p.m));
    let o = yAxis(y, [lo, (lo + hi) / 2, hi], L, W - R, (t) => isRate ? Math.round(t * 100) + "%" : Math.round(t));
    const banded = pts.filter((p) => p.lo != null && p.hi != null);
    if (isRate && banded.length > 1) o += `<path d="${banded.map((p, i) => (i ? "L" : "M") + xi(p) + "," + y(p.hi ?? p.p)).join("")}${banded.slice().reverse().map((p) => "L" + xi(p) + "," + y(p.lo ?? p.p)).join("")}Z" fill="#5f8fc4" opacity=".16"/>`;
    o += `<path d="${pts.map((p, i) => (i ? "L" : "M") + xi(p) + "," + y(p.p)).join("")}" fill="none" stroke="#2f5f96" stroke-width="2" stroke-linejoin="round"/>`;
    pts.forEach((p) => { const recent = daysAgo(monthEnd(p.m)) < 7; o += `<circle cx="${xi(p)}" cy="${y(p.p)}" r="3.5" fill="${recent ? "#fff" : "#2f5f96"}" stroke="#2f5f96" stroke-width="1.8"/><rect class="hit" x="${xi(p) - 10}" y="${Tp}" width="20" height="${H - B - Tp}" data-tip="${T(mlong(p.m),
      [isRate ? `<b>${pct(p.p, 1)}</b>${p.lo != null ? ` <span class=m>(${pct(p.lo)}–${pct(p.hi)})</span>` : ""}` : `<b>${p.p.toFixed(1)}</b> oocytes per session`, isRate ? `${fmt(p.k)} of ${fmt(p.n)} oocytes · ${p.s} sessions` : `${p.n} sessions with the count`, recent ? "Recent: counts may still be added" : ""])}"/>`; });
    o += `<g class="ax">${idx.map((m, i) => (i % 2 === 0 && i < idx.length - 2) || i === idx.length - 1 ? `<text x="${xs(i)}" y="${H - 8}" text-anchor="middle">${MN[+m.slice(5) - 1]}</text>` : "").join("")}</g>`;
    const last = pts[pts.length - 1];
    return `<div><div class="mtitle">${title}</div><div class="msub">${isRate ? `${pct(last.p)} in ${MN[+last.m.slice(5) - 1]}` : `${last.p.toFixed(1)} in ${MN[+last.m.slice(5) - 1]}`}</div>${svg(W, H, `${title} by month`, o)}</div>`;
  }).join("");
  const only = filtersApplied.includes("donor_id") ? "the dates, farm, donor, sire and embryologist" : "the dates";
  return {
    title: "The laboratory, month by month",
    info: `Four measures from the OPU sessions, by the month of the OPU (months with 3 or more sessions). Rates carry a 95% band that counts each session as one unit. A hollow point is a month that ended under 7 days ago: counts may still be added. Laboratory figures follow ${only} only: the breed, protocol and fresh-or-frozen filters do not apply here. Each panel has its own scale, so read a panel's line against itself.`,
    take: ms.length ? "" : "No month has 3 or more OPU sessions under these filters.",
    html: `<div class="multi" style="grid-template-columns:repeat(4,minmax(0,1fr))">${cells}</div>`,
  };
}

/* ---------- the lively ones: the journey, every 100, transfer days ---------- */
type SkNode = { id: string; col: number; label: string; fill: string; stroke?: string; dash?: boolean; ribbon?: string; under?: string; sub?: (n: SkNode) => string; v?: number; x?: number; y?: number; h?: number; inL?: SkLink[]; outL?: SkLink[] };
type SkLink = { s: string; t: string; v: number; sy?: number; ty?: number; w?: number };
function fit(ys: number[], gap: number, lo: number, hi: number) {
  const o = ys.map((y) => Math.max(lo, y));
  for (let i = 1; i < o.length; i++) if (o[i] < o[i - 1] + gap) o[i] = o[i - 1] + gap;
  if (o.length && o[o.length - 1] > hi) { o[o.length - 1] = hi; for (let i = o.length - 2; i >= 0; i--) if (o[i] > o[i + 1] - gap) o[i] = o[i + 1] - gap; }
  return o;
}
function sankeySVG(nodes: SkNode[], linksIn: SkLink[], W: number, H: number, colX: number[], total: number, aria: string, nodeW = 14, gap = 38) {
  const by: Record<string, SkNode> = {};
  nodes.forEach((n) => { by[n.id] = n; n.inL = []; n.outL = []; });
  const links = linksIn.filter((l) => l.v > 0);
  links.forEach((l) => { by[l.s].outL!.push(l); by[l.t].inL!.push(l); });
  nodes.forEach((n) => { n.v = Math.max(n.inL!.reduce((a, l) => a + l.v, 0), n.outL!.reduce((a, l) => a + l.v, 0)); });
  const live = nodes.filter((n) => (n.v ?? 0) > 0);
  if (!live.length) return "";
  const ncol = Math.max(...live.map((n) => n.col)) + 1, Tp = 14, Bt = 14;
  let sc = Infinity;
  for (let c = 0; c < ncol; c++) { const ns = live.filter((n) => n.col === c), tot = ns.reduce((a, n) => a + (n.v ?? 0), 0); if (tot) sc = Math.min(sc, (H - Tp - Bt - (ns.length - 1) * gap) / tot); }
  for (let c = 0; c < ncol; c++) {
    const ns = live.filter((n) => n.col === c);
    if (!ns.length) continue;
    const hgt = ns.reduce((a, n) => a + Math.max(2, (n.v ?? 0) * sc), 0) + (ns.length - 1) * gap;
    const under = ns[0].under ? by[ns[0].under] : undefined;
    let y = under && under.y != null ? under.y : Tp + (H - Tp - Bt - hgt) / 2;
    ns.forEach((n) => { n.x = colX[c]; n.y = y; n.h = Math.max(2, (n.v ?? 0) * sc); y += n.h + gap; });
  }
  live.forEach((n) => {
    n.outL!.sort((a, b) => (by[a.t].y ?? 0) - (by[b.t].y ?? 0));
    let o = n.y ?? 0;
    n.outL!.forEach((l) => { l.sy = o; l.w = l.v * sc; o += l.w; });
    n.inL!.sort((a, b) => (by[a.s].y ?? 0) - (by[b.s].y ?? 0));
    let p = n.y ?? 0;
    n.inL!.forEach((l) => { l.ty = p; p += l.v * sc; });
  });
  const path = (l: SkLink) => { const s = by[l.s], t = by[l.t], x0 = (s.x ?? 0) + nodeW, x1 = t.x ?? 0, xm = (x0 + x1) / 2, w = Math.max(1, l.w ?? 0), sy = l.sy ?? 0, ty = l.ty ?? 0;
    return `M${x0},${sy}C${xm},${sy} ${xm},${ty} ${x1},${ty}L${x1},${ty + w}C${xm},${ty + w} ${xm},${sy + w} ${x0},${sy + w}Z`; };
  const lk = links.map((l) => { const s = by[l.s], t = by[l.t];
    return `<path class="lk" d="${path(l)}" fill="${t.ribbon || t.fill}" fill-opacity=".55" data-tip="${T(`${s.label} → ${t.label}`, [fmt(l.v), `${pct(l.v / (s.v || 1), 1)} of “${esc(s.label.toLowerCase())}”`, `${pct(l.v / total, 1)} of all`])}"/>`; }).join("");
  const nd = live.map((n) => `<rect x="${n.x}" y="${n.y}" width="${nodeW}" height="${n.h}" rx="3" fill="${n.fill}" ${n.stroke ? `stroke="${n.stroke}" stroke-width="1.5"` : ""} ${n.dash ? `stroke-dasharray="3 2"` : ""}/>
    <rect class="hit" x="${(n.x ?? 0) - 4}" y="${(n.y ?? 0) - 2}" width="${nodeW + 8}" height="${(n.h ?? 0) + 4}" data-tip="${T(n.label, [fmt(n.v ?? 0), `${pct((n.v ?? 0) / total, 1)} of all`])}"/>`).join("");
  let lb = "";
  for (let c = 0; c < ncol; c++) {
    const ns = live.filter((n) => n.col === c), ys = fit(ns.map((n) => (n.y ?? 0) + (n.h ?? 0) / 2 - 4), 38, Tp + 4, H - 22);
    ns.forEach((n, i) => { const x = (n.x ?? 0) + nodeW + 8;
      lb += `<text class="sklab" x="${x}" y="${ys[i]}" style="font:700 15.5px ${F}">${esc(n.label)}</text><text class="sklab tnum" x="${x}" y="${ys[i] + 18}" style="font:500 13.5px ${F};fill:var(--ink2)">${n.sub ? n.sub(n) : fmt(n.v ?? 0)}</text>`; });
  }
  return svg(W, H, aria, lk + nd + lb, "sk");
}
const FUN = {
  all: { fill: "#5f8fc4" }, Fresh: { fill: "#a4c6e8" }, Frozen: { fill: "#8fb3d9" }, other: { fill: "#c9d1dc" },
  preg: { fill: "#7e89ca" }, held: { fill: "#4f5aa8" }, open: { fill: "#ffd9ff", stroke: "#9a5c9c", ribbon: "#f2b8f0" },
  wait: { fill: "#fdfcf8", stroke: "#7d86a8", dash: true, ribbon: "#d9dce6" }, lost: { fill: "#b9c1cc" },
};
export function drawJourney(x: Explore): CardOut {
  const N = x.total.N, links: SkLink[] = [];
  const ffs = (x.groups.fresh_or_frozen ?? []).filter((g) => g.N > 0).sort((a, b) => (a.key === NR ? 1 : 0) - (b.key === NR ? 1 : 0) || b.N - a.N);
  ffs.forEach((g) => {
    const id = "ff:" + g.key;
    links.push({ s: "all", t: id, v: g.N }, { s: id, t: "preg", v: g.k }, { s: id, t: "open", v: g.n - g.k }, { s: id, t: "re", v: g.re }, { s: id, t: "wait", v: g.wait }, { s: id, t: "lost", v: gone(g) });
  });
  const t = x.total, P = t.k;
  links.push({ s: "preg", t: "held", v: t.k2 }, { s: "preg", t: "nothold", v: t.n2 - t.k2 }, { s: "preg", t: "wait2", v: t.wait2 });
  const share = (n: SkNode) => `${fmt(n.v ?? 0)} · ${pct((n.v ?? 0) / N, 1)} of all`, ofP = (n: SkNode) => `${fmt(n.v ?? 0)} · ${pct((n.v ?? 0) / P, 1)} of the pregnant`;
  const nodes: SkNode[] = [{ id: "all", col: 0, label: "Embryos transferred", ...FUN.all, sub: (n) => fmt(n.v ?? 0) },
    ...ffs.map((g) => ({ id: "ff:" + g.key, col: 1, label: g.key === NR ? "Fresh or frozen not recorded" : g.key, ...(g.key === "Fresh" ? FUN.Fresh : g.key === "Frozen" ? FUN.Frozen : FUN.other), sub: share })),
    { id: "preg", col: 2, label: "Pregnant at first check", ...FUN.preg, sub: share }, { id: "open", col: 2, label: "Open (not pregnant)", ...FUN.open, sub: share },
    { id: "re", col: 2, label: "Recheck", ...FUN.wait, sub: share }, { id: "wait", col: 2, label: "Awaiting the first check", ...FUN.wait, sub: share },
    { id: "lost", col: 2, label: "Lost to follow-up or failed", ...FUN.lost, sub: share },
    { id: "held", col: 3, under: "preg", label: "Still pregnant at second check", ...FUN.held, sub: ofP },
    { id: "nothold", col: 3, label: "Not pregnant at second check", ...FUN.open, sub: ofP },
    { id: "wait2", col: 3, label: "Second check not yet recorded", ...FUN.wait, sub: ofP }];
  const W8 = t.wait + t.re;
  return {
    title: "The journey of every transfer",
    info: "Each band is a number of transfers, from the transfer to the first and second pregnancy checks. A band's width is its count. Waiting bands are left out of every rate on these pages: they are not counted as not pregnant. Hover a band for its numbers.",
    take: `Of <b>${fmt(N)}</b> transfers, <b>${fmt(P)}</b> were pregnant at the first check: <b>${pct(P / t.n, 1)}</b> of those with a result` + (W8 ? `, ${fmt(W8)} still wait for theirs` : "") +
      `. Of the ${fmt(P)}, <b>${fmt(t.k2)}</b> were still pregnant at the second check and ${fmt(t.n2 - t.k2)} were not` + (t.wait2 ? `; ${fmt(t.wait2)} have no second check recorded yet.` : "."),
    html: sankeySVG(nodes, links, 1400, 480, [0, 350, 740, 1110], N || 1, "Transfers flowing from fresh or frozen to the first and the second check"),
  };
}

export function drawEvery100(x: Explore): CardOut {
  const t = x.total, N = t.N || 1, k = { preg: t.k, open: t.n - t.k, wait: t.wait + t.re, lost: gone(t) };
  const cats: [keyof typeof k, string, { fill: string; stroke?: string; dash?: boolean }][] = [["preg", "Pregnant at first check", FUN.preg], ["open", "Open (not pregnant)", FUN.open], ["wait", "Still waiting (or recheck)", FUN.wait], ["lost", "Lost to follow-up or failed", FUN.lost]];
  const raw = cats.map(([id]) => k[id] / N * 100), cells = raw.map(Math.floor);
  let left = 100 - cells.reduce((a, b) => a + b, 0);
  raw.map((r, i) => [r - Math.floor(r), i] as const).sort((a, b) => b[0] - a[0]).forEach(([, i]) => { if (left > 0) { cells[i]++; left--; } });
  const sz = 30, g = 6;
  let out = "", idx = 0;
  cats.forEach(([id, label, c], ci) => { for (let j = 0; j < cells[ci]; j++, idx++) { const xx = (idx % 10) * (sz + g), y = Math.floor(idx / 10) * (sz + g);
    out += `<rect class="pop" style="animation-delay:${idx * 11}ms" x="${xx}" y="${y}" width="${sz}" height="${sz}" rx="8" fill="${c.fill}" ${c.stroke ? `stroke="${c.stroke}" stroke-width="1.5"` : ""} ${c.dash ? `stroke-dasharray="3 2"` : ""} data-tip="${T(label, [`${cells[ci]} in every 100 transfers`, `${fmt(k[id])} of ${fmt(t.N)}`])}"/>`; } });
  const side = 10 * (sz + g) - g;
  const legend = cats.map(([id, label, c], i) => k[id] > 0 ? `<div class="w100"><span class="sw" style="background:${c.fill};${c.stroke ? `border:1.5px ${c.dash ? "dashed" : "solid"} ${c.stroke}` : ""}"></span><span class="wl">${label}</span><b class="tnum">${cells[i]}</b><span class="wn tnum">${fmt(k[id])}</span></div>` : "").join("");
  return {
    title: "Of every 100 transfers",
    info: "Each square is one in every 100 transfers under the filters (rounded). This counts every transfer, the waiting ones too; the pregnancy rate leaves the waiting out.",
    take: `<b>${cells[0]}</b> pregnant at the first check, <b>${cells[1]}</b> open${cells[2] ? `, ${cells[2]} still waiting` : ""}${cells[3] ? `, ${cells[3]} lost to follow-up or failed` : ""}. Leaving the waiting out, the pregnancy rate is <b>${pct(t.k / t.n, 1)}</b>.`,
    html: `<div class="w100wrap"><svg viewBox="-2 -2 ${side + 4} ${side + 4}" role="img" aria-label="100 squares, one for each in every 100 transfers, by result" style="max-width:300px">${out}</svg><div class="w100leg"><div class="w100 hd"><span></span><span class="wl"></span><b>in 100</b><span class="wn">transfers</span></div>${legend}</div></div>`,
  };
}

export function drawDays(x: Explore): CardOut {
  const by = bucket(x.days, (d) => d), ds = [...by.keys()].sort();
  if (!ds.length) return { title: "Transfer days", info: "", take: "", html: "" };
  const U = (s: string) => { const [y, m, d] = s.split("-").map(Number); return Date.UTC(y, m - 1, d); };
  const start = U(ds[0]), end = U(ds[ds.length - 1]), wd0 = (new Date(start).getUTCDay() + 6) % 7, s0 = start - wd0 * 864e5;
  const weeks = Math.ceil(((end - s0) / 864e5 + 1) / 7), cell = 17, g = 4, L = 50, Tp = 30, W = Math.max(700, L + weeks * (cell + g) + 4), H = Tp + 7 * (cell + g) + 50;
  const bins: [number, number, string][] = [[1, 9, "#cfe0f1"], [10, 19, "#a4c6e8"], [20, 39, "#5f8fc4"], [40, Infinity, "#2f5f96"]];
  const col = (n: number) => n ? (bins.find((b) => n >= b[0] && n <= b[1]) ?? bins[0])[2] : "#EEF1F6";
  const WD = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], WDL = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  let cells = "", months = "", lastM = -1;
  const perWd = Array<number>(7).fill(0);
  for (let w = 0; w < weeks; w++) for (let d = 0; d < 7; d++) {
    const t = s0 + (w * 7 + d) * 864e5;
    if (t < start || t > end) continue;
    const dt = new Date(t), iso = dt.toISOString().slice(0, 10), c = by.get(iso) ?? zero(), n = c.N, xx = L + w * (cell + g), y = Tp + d * (cell + g);
    if ((dt.getUTCDate() <= 7 && d === 0) || (w === 0 && d === wd0)) { const m = dt.getUTCMonth(); if (m !== lastM) { lastM = m; months += `<text x="${xx}" y="${Tp - 8}" style="font:700 14px ${F};fill:var(--ink2)">${MN[m]}${m === 0 || w === 0 ? " " + String(dt.getUTCFullYear()).slice(2) : ""}</text>`; } }
    perWd[d] += n;
    cells += `<rect x="${xx}" y="${y}" width="${cell}" height="${cell}" rx="4" fill="${col(n)}" ${n ? `data-tip="${T(`${WD[d]} ${dt.getUTCDate()} ${MN[dt.getUTCMonth()]} ${dt.getUTCFullYear()}`, [`${fmt(n)} transfers`, c.n ? `${fmt(c.k)} of ${fmt(c.n)} with a result pregnant at the first check` : "no first-check result yet", c.wait ? `${fmt(c.wait)} awaiting` : ""])}"` : ""}/>`;
  }
  const wdl = [0, 2, 4].map((d) => `<text x="${L - 8}" y="${Tp + d * (cell + g) + 11}" text-anchor="end" style="font:600 13.5px ${F};fill:var(--ink2)">${WD[d]}</text>`).join("");
  const ly = Tp + 7 * (cell + g) + 18;
  let lx = L, leg = `<text x="${lx}" y="${ly + 11}" style="font:700 14px ${F};fill:var(--ink2)">Transfers in a day:</text>`;
  lx += 150;
  ([["none", "#EEF1F6"], ...bins.map((b) => [b[1] === Infinity ? `${b[0]} or more` : `${b[0]}–${b[1]}`, b[2]])] as [string, string][]).forEach(([l, c]) => {
    leg += `<rect x="${lx}" y="${ly}" width="${cell}" height="${cell}" rx="4" fill="${c}"/><text x="${lx + cell + 7}" y="${ly + 13}" style="font:600 13.5px ${F};fill:var(--ink2)">${l}</text>`;
    lx += cell + 20 + l.length * 8;
  });
  const busiest = ds.reduce((a, d) => (by.get(d)!.N > by.get(a)!.N ? d : a), ds[0]), bd = new Date(U(busiest)), top = perWd.indexOf(Math.max(...perWd));
  return {
    title: "Transfer days",
    info: "One square per day, Monday at the top; its colour is the number of transfers that day. Hover a day for its transfers and their first-check results.",
    take: `Transfers were done on <b>${fmt(ds.length)}</b> days. The busiest, ${bd.getUTCDate()} ${MN[bd.getUTCMonth()]} ${bd.getUTCFullYear()}, had <b>${fmt(by.get(busiest)!.N)}</b>; ${WDL[top]}s carried <b>${pct(perWd[top] / (x.total.N || 1))}</b> of all transfers.`,
    html: svg(W, H, "Calendar of transfer days, coloured by the number of transfers", months + wdl + cells + leg),
  };
}

/* ---------- counts per month ---------- */
export function drawMonthCounts(x: Explore): CardOut {
  const by = bucket(x.days, (d) => d.slice(0, 7)), ks = [...by.keys()].sort(), ms = ks.length ? monthsBetween(ks[0], ks[ks.length - 1]) : [];
  const cats: [string, (c: C) => number, string, string][] = [["Pregnant", (c) => c.k, "var(--preg)", "var(--preg-ink)"], ["Open", (c) => c.n - c.k, "var(--open)", "var(--open-ink)"],
    ["Recheck", (c) => c.re, "#E6E1F5", "#6B5FA8"], ["Lost to follow-up or failed", gone, "#E6E9EE", "#6B7385"], ["Awaiting", (c) => c.wait, "var(--wait)", "var(--wait-ink)"]];
  const pts = ms.map((m) => { const c = by.get(m) ?? zero(); return { m, N: c.N, c: cats.map((k) => k[1](c)) }; });
  const W = 1400, H = 300, L = 48, R = 16, Tp = 16, B = 30, max = Math.max(1, ...pts.map((p) => p.N)), nice = Math.ceil(max / 50) * 50;
  const y = lin(0, nice, H - B, Tp), step = (W - L - R) / Math.max(1, ms.length), bw = Math.min(46, step * .66);
  let out = yAxis(y, [0, nice / 4, nice / 2, nice * 3 / 4, nice], L, W - R, (t) => fmt(Math.round(t)));
  pts.forEach((p, i) => {
    const cx = L + step * (i + .5);
    let y0 = H - B;
    p.c.forEach((v, j) => { if (!v) return; const h = y(0) - y(v), [, , fill, ink] = cats[j];
      out += `<rect x="${cx - bw / 2}" y="${y0 - h}" width="${bw}" height="${Math.max(0, h - 1.5)}" rx="3" fill="${fill}" stroke="${ink}" stroke-width="${j >= 2 ? 1 : 0}" ${j === 4 ? 'stroke-dasharray="3 2"' : ""}/>`; y0 -= h; });
    out += `<text x="${cx}" y="${H - B + 18}" text-anchor="middle" class="small">${MN[+p.m.slice(5) - 1]}${p.m.slice(5) === "01" || i === 0 ? " " + p.m.slice(2, 4) : ""}</text>
      <rect class="hit" x="${cx - step / 2}" y="${Tp}" width="${step}" height="${H - Tp}" data-tip="${T(mlong(p.m), [`${fmt(p.N)} transfers`, ...cats.map((c, j) => p.c[j] ? `${c[0]}: ${fmt(p.c[j])}` : "")])}"/>`;
  });
  const busiest = pts.reduce((a, b) => b.N > a.N ? b : a, pts[0] ?? { m: "", N: 0, c: [] });
  return {
    title: "Transfers per month",
    info: "Each bar is a month's transfers, split by what is known of them. Awaiting is drawn hollow and dashed: no result yet, never counted as not pregnant.",
    take: busiest.m ? `<b>${fmt(x.total.N)}</b> transfers over ${ms.length} months; the busiest was ${mlong(busiest.m)} with <b>${fmt(busiest.N)}</b>. <b>${fmt(x.total.wait)}</b> still await their first check.` : "",
    html: svg(W, H, "Transfers per month by result", out) + key(cats.map((c) => [swatch(`background:${c[2]};border:1px ${c[0] === "Awaiting" ? "dashed" : "solid"} ${c[3]}`), c[0]])),
  };
}

/* ---------- every transfer, by result (donut) ---------- */
export function drawDonut(x: Explore): CardOut {
  const f = x.total, prog = f.k / f.n, S = 260, cx = S / 2, cy = S / 2, R1 = 112, R0 = 74;
  const parts = ([["Pregnant", f.k, "#7e89ca", "#4f5aa8"], ["Open", f.n - f.k, "#ffd9ff", "#9a5c9c"], ["Recheck", f.re, "#efe9fb", "#6B5FA8"], ["Awaiting", f.wait, "#fdfcf8", "#7d86a8"], ["Lost to follow-up or failed", gone(f), "#d5dbe3", "#8a93a3"]] as [string, number, string, string][]).filter((p) => p[1] > 0);
  const arc = (a0: number, a1: number) => { const P = (r: number, a: number) => `${cx + r * Math.cos(a)},${cy + r * Math.sin(a)}`, big = a1 - a0 > Math.PI ? 1 : 0;
    return `M${P(R1, a0)}A${R1},${R1} 0 ${big} 1 ${P(R1, a1)}L${P(R0, a1)}A${R0},${R0} 0 ${big} 0 ${P(R0, a0)}Z`; };
  let a = -Math.PI / 2, segs = "";
  parts.forEach(([l, v, fill, ink], i) => { const da = v / (f.N || 1) * 2 * Math.PI, g = parts.length > 1 ? .012 : 0;
    segs += `<path class="pop" style="animation-delay:${i * 120}ms" d="${arc(a + g, a + Math.max(da - g, g * 2))}" fill="${fill}" stroke="${ink}" stroke-width="1.5" ${l === "Awaiting" ? 'stroke-dasharray="4 3"' : ""} data-tip="${T(l, [`${fmt(v)} of ${fmt(f.N)} transfers (${pct(v / f.N, 1)})`])}"/>`; a += da; });
  const leg = parts.map(([l, v, fill, ink]) => `<div class="w100"><span class="sw" style="background:${fill};border:1.5px ${l === "Awaiting" ? "dashed" : "solid"} ${ink}"></span><span class="wl">${l}</span><b class="tnum">${fmt(v)}</b></div>`).join("");
  return {
    title: "Every transfer, by result",
    info: "The ring is every transfer: pregnant, open, and those with no result yet (a recheck, awaiting, lost to follow-up). The middle is the pregnancy rate, which leaves those without a result out: never counted as not pregnant.",
    take: `${fmt(f.k)} of ${fmt(f.n)} transfers with a first-check result were pregnant (${pct(prog, 1)}). ${fmt(f.wait + f.re)} more have no result yet.`,
    html: `<div class="donut"><svg viewBox="0 0 ${S} ${S}" role="img" aria-label="Every transfer by result; ${pct(prog, 1)} pregnant of those with a result">${segs}
        <text x="${cx}" y="${cy + 6}" text-anchor="middle" class="tnum" style="font:800 36px ${F};fill:var(--ink)">${pct(prog, 1)}</text>
        <text x="${cx}" y="${cy + 30}" text-anchor="middle" style="font:500 13px ${F};fill:var(--ink2)">pregnant</text></svg><div class="w100leg">${leg}</div></div>`,
  };
}

/* ---------- first check to second (pregnancy page) ---------- */
function spread(ys: number[], gap: number) { const o = ys.slice(); for (let i = 1; i < o.length; i++) if (o[i] < o[i - 1] + gap) o[i] = o[i - 1] + gap; return o; }
export function drawFlow(x: Explore): CardOut {
  const f = x.total, N = f.N || 1;
  const c1 = ([["Pregnant", f.k, "var(--preg)", "var(--preg-ink)"], ["Open", f.n - f.k, "var(--open)", "var(--open-ink)"], ["Awaiting or recheck", f.wait + f.re, "var(--wait)", "var(--wait-ink)"], ["Lost to follow-up or failed", gone(f), "#E6E9EE", "#6B7385"]] as [string, number, string, string][]).filter((c) => c[1] > 0);
  const c2 = ([["Confirmed", f.k2, "var(--preg)", "var(--preg-ink)"], ["Lost", f.n2 - f.k2, "var(--open)", "var(--open-ink)"], ["Awaiting", f.wait2, "var(--wait)", "var(--wait-ink)"]] as [string, number, string, string][]).filter((c) => c[1] > 0);
  const W = 440, H = 372, top = 34, nw = 14, x0 = 4, x1 = 200, x2 = W - 112, g = 10, h = H - top - 40, sc = (h - g * (c1.length - 1)) / N;
  const band = (xa: number, ya: number, ha: number, xb: number, yb: number, hb: number, fill: string, ink: string, tip: string) => { const m = (xa + xb) / 2;
    return `<path d="M${xa},${ya}C${m},${ya} ${m},${yb} ${xb},${yb}L${xb},${yb + hb}C${m},${yb + hb} ${m},${ya + ha} ${xa},${ya + ha}Z" fill="${fill}" stroke="${ink}" stroke-opacity=".3" opacity=".6" data-tip="${tip}"/>`; };
  let out = `<rect x="${x0}" y="${top}" width="${nw}" height="${N * sc}" rx="3" fill="#4f5aa8"/>
    <text x="${x0}" y="${top - 12}" style="font:700 13px ${F};fill:var(--ink)">${fmt(f.N)} transfers</text>
    <text x="${x1}" y="${top - 12}" class="small" style="font-weight:650">First check</text><text x="${x2}" y="${top - 12}" class="small" style="font-weight:650">Second check</text>`;
  let yy = top, src = top;
  const n1: { y: number; h: number }[] = [], lab1: [string, number, number][] = [];
  c1.forEach(([l, v, fill, ink]) => { const hh = v * sc; n1.push({ y: yy, h: hh });
    out += band(x0 + nw, src, hh, x1, yy, hh, fill, ink, T(l + " at first check", [`${fmt(v)} of ${fmt(f.N)} transfers (${pct(v / N, 1)})`]));
    out += `<rect x="${x1}" y="${yy}" width="${nw}" height="${Math.max(2, hh)}" rx="3" fill="${fill}" stroke="${ink}" ${l.startsWith("Await") ? 'stroke-dasharray="3 2"' : ""}/>`;
    lab1.push([l, v, yy + Math.max(2, hh) / 2]); src += hh; yy += hh + g; });
  const y1 = spread(lab1.map((v) => v[2]), 30);
  lab1.forEach(([l, v], i) => { out += `<text x="${x1 - 8}" y="${y1[i] - 2}" text-anchor="end" style="font:650 12.5px ${F};fill:var(--ink)">${l}</text><text x="${x1 - 8}" y="${y1[i] + 13}" text-anchor="end" class="small tnum">${fmt(v)} · ${pct(v / N)}</text>`; });
  const P = n1[0] ?? { y: top, h: 0 }, tot2 = c2.reduce((a, c) => a + c[1], 0) || 1, lab2: [string, number, number][] = [];
  let s2 = P.y, y2 = P.y;
  c2.forEach(([l, v, fill, ink]) => { const hh = v * sc;
    out += band(x1 + nw, s2, hh, x2, y2, hh, fill, ink, T(l + " at second check", [`${fmt(v)} of ${fmt(f.k)} first-check pregnancies (${pct(v / tot2, 1)})`]));
    out += `<rect x="${x2}" y="${y2}" width="${nw}" height="${Math.max(2, hh)}" rx="3" fill="${fill}" stroke="${ink}" ${l.startsWith("Await") ? 'stroke-dasharray="3 2"' : ""}/>`;
    lab2.push([l, v, y2 + Math.max(2, hh) / 2]); s2 += hh; y2 += hh + g * 2; });
  const yb = spread(lab2.map((v) => v[2]), 30);
  lab2.forEach(([l, v], i) => { out += `<text x="${x2 + nw + 8}" y="${yb[i] - 2}" style="font:650 12.5px ${F};fill:var(--ink)">${l}</text><text x="${x2 + nw + 8}" y="${yb[i] + 13}" class="small tnum">${fmt(v)} · ${pct(v / tot2)}</text>`; });
  return {
    title: "Where each transfer ends up",
    info: "Every transfer under the filters, followed from the first check to the second. Band widths are counts. A pregnancy with no second check recorded is awaiting, never counted as lost.",
    take: `Of ${fmt(f.k)} pregnancies found at the first check, <b>${fmt(f.k2)}</b> were confirmed at the second and <b>${fmt(f.n2 - f.k2)}</b> were lost; ${fmt(f.wait2)} have no second check yet.`,
    html: svg(W, H, "Flow from transfer to first and second check", out),
  };
}

/* ---------- held to the second check, by quarter ---------- */
export function drawHeldByQuarter(x: Explore): CardOut {
  const prog2 = x.total.k2 / x.total.n2, by = bucket(x.days, quarter), qs = [...by.keys()].sort();
  const all = qs.map((q) => rated(q, by.get(q)!, true)).filter((g) => g.n2 > 0);
  const shown = all.filter((g) => g.n2 >= 5).map((g) => ({ ...g, v: verdict(g.k2, g.n2, prog2) })), few = all.filter((g) => g.n2 < 5);
  return {
    title: "Held to the second check, by quarter",
    info: "Each quarter of transfer: the share of its re-checked pregnancies still pregnant at the second check. Recent quarters have second checks still due, so they rest on fewer results (hollow under 20)." +
      (few.length ? `\n\n${few.map((d) => `${d.name}: ${d.n2} re-checked`).join(" · ")}: fewer than 5, left out until their second checks are in.` : ""),
    take: shown.length ? verdictText2(shown, "the selection's share") : "No quarter has 5 or more re-checked pregnancies under these filters.",
    html: (shown.length ? forestSVG(shown, prog2, { W: 520, L: 90, R: 170, min: .5, ticks: [.5, .75, 1], what: "Still pregnant at the second check", of: "re-checked", second: true }) : "") + VKEY,
  };
}
function verdictText2(groups: G[], scope: string) {
  const ab = groups.filter((d) => d.v === "above"), be = groups.filter((d) => d.v === "below");
  if (!ab.length && !be.length) return `No quarter's interval sits wholly off ${scope}: no clear difference.`;
  return `${[...ab, ...be].map((d) => `<b>${esc(d.name)}</b> ${d.v === "above" ? "above" : "below"}`).join("; ")} ${scope}; every other quarter's interval crosses the line.`;
}

/* ---------- the laboratory page ---------- */
export function drawLabStages(lab: Explore["laboratory"]): CardOut {
  const W = 1400, H = 250, recs = lab.oocytes_per_session, med = lab.oocytes_median;
  const maxV = recs.length ? recs[recs.length - 1][0] : 1, maxR = Math.min(60, maxV), step = 2, nb = Math.ceil((maxR + 1) / step), cnt = Array<number>(nb).fill(0);
  let over = 0;
  recs.forEach(([v, c]) => { if (v > maxR) { over += c; return; } cnt[Math.floor(v / step)] += c; });
  const xs = lin(0, nb, 50, 640), mx = Math.max(1, ...cnt), y = lin(0, mx, H - 36, 24);
  let o = `<text x="50" y="12" style="font:700 13px ${F};fill:var(--ink)">Oocytes recovered per OPU session</text>` + yAxis(y, [0, Math.round(mx / 2), mx], 50, 640, (t) => t);
  cnt.forEach((c, i) => { if (!c) return; o += `<rect x="${xs(i) + 1}" y="${y(c)}" width="${xs(1) - xs(0) - 2}" height="${y(0) - y(c)}" rx="2" fill="var(--vol)" stroke="var(--vol-ink)" stroke-width=".6" data-tip="${T(`${i * step}–${i * step + step - 1} oocytes`, [`${fmt(c)} sessions`])}"/>`; });
  if (med != null) o += `<line x1="${xs(med / step)}" x2="${xs(med / step)}" y1="20" y2="${H - 36}" stroke="#2E3645" stroke-width="1.6"/><text x="${xs(med / step) + 6}" y="30" style="font:600 12.5px ${F};fill:var(--ink)">median ${med}</text>`;
  o += `<g class="ax">${[0, 10, 20, 30, 40, 50, 60].filter((t) => t <= maxR).map((t) => `<text x="${xs(t / step)}" y="${H - 18}" text-anchor="middle">${t}</text>`).join("")}</g><text x="345" y="${H - 2}" text-anchor="middle" class="small">oocytes${over ? ` · ${over} sessions above ${maxR} not drawn` : ""}</text>`;
  const st: [string, Rate][] = [["Matured", lab.mat], ["Cleaved", lab.clv], ["Blastocysts", lab.bl]], X = lin(0, 1, 860, 1185);
  const iv = (r: Rate) => r.lo != null ? `${pct(r.lo)}–${pct(r.hi)}` : "no interval";
  o += `<text x="740" y="12" style="font:700 13px ${F};fill:var(--ink)">Of every 100 oocytes put to IVF</text><g class="gl">${[0, .25, .5, .75, 1].map((t) => `<line x1="${X(t)}" x2="${X(t)}" y1="26" y2="${H - 40}"/>`).join("")}</g><g class="ax">${[0, .25, .5, .75, 1].map((t) => `<text x="${X(t)}" y="${H - 22}" text-anchor="middle">${t * 100}</text>`).join("")}</g>`;
  st.forEach(([l, r], i) => {
    const yy = 52 + i * 56;
    o += `<text x="740" y="${yy + 5}" class="rowlab" style="font-weight:600">${l}</text>`;
    if (r.p == null) { o += `<text x="${X(0)}" y="${yy + 5}" class="small">— (no data)</text>`; return; }
    o += `<rect x="${X(0)}" y="${yy - 12}" width="${X(r.p) - X(0)}" height="24" rx="4" fill="var(--proc)" opacity=".85"/>
      ${r.lo != null && r.hi != null ? `<line x1="${X(r.lo)}" x2="${X(r.hi)}" y1="${yy}" y2="${yy}" stroke="#1B2030" stroke-width="2"/><line x1="${X(r.lo)}" x2="${X(r.lo)}" y1="${yy - 6}" y2="${yy + 6}" stroke="#1B2030" stroke-width="2"/><line x1="${X(r.hi)}" x2="${X(r.hi)}" y1="${yy - 6}" y2="${yy + 6}" stroke="#1B2030" stroke-width="2"/>` : ""}
      <text x="${X(1) + 12}" y="${yy + 5}" class="tnum" style="font:700 14px ${F};fill:var(--ink)">${Math.round(r.p * 100)} <tspan class="small" font-weight="400">(${iv(r)}) · ${fmt(r.s)} sessions</tspan></text>
      <rect class="hit" x="740" y="${yy - 20}" width="640" height="40" data-tip="${T(l, [`${pct(r.p, 1)} of oocytes put to IVF <span class=m>(${iv(r)})</span>`, `${fmt(r.k)} of ${fmt(r.n)} · ${fmt(r.s)} sessions recording both`])}"/>`;
  });
  const r100 = (r: Rate) => r.p == null ? "—" : String(Math.round(r.p * 100));
  return {
    title: "From oocyte to blastocyst",
    info: "Left: how many oocytes each OPU session recovered. Right: of every 100 oocytes put to IVF, how many matured, cleaved and became blastocysts, each over the sessions that record both counts. The whiskers are 95% intervals that count each session as one unit, since the oocytes of a session are not independent.",
    take: med != null ? `A session recovers a median of <b>${med}</b> oocytes. Of every 100 put to IVF, about <b>${r100(lab.mat)}</b> mature, <b>${r100(lab.clv)}</b> cleave and <b>${r100(lab.bl)}</b> become blastocysts.` : "No OPU session records its oocytes under these filters.",
    html: svg(W, H, "Oocytes per session and laboratory stages", o),
  };
}

export function drawMedia(lab: Explore["laboratory"]): CardOut {
  const ref = lab.bl.p ?? NaN;
  const mk = (r: Rate & { key: string }): G => ({ ...zero(), name: r.key, k: r.k, n: r.n, N: r.n, p: r.p ?? NaN, lo: r.lo ?? NaN, hi: r.hi ?? NaN,
    v: r.lo != null && r.lo > ref ? "above" : r.hi != null && r.hi < ref ? "below" : "same" });
  const all = lab.by_medium.filter((m) => m.n > 0), groups = all.filter((m) => m.s >= 3 && m.lo != null).map(mk), left = all.filter((m) => m.s < 3 || m.lo == null);
  const sessions = new Map(all.map((m) => [m.key, m.s]));
  return {
    title: "Blastocysts by culture medium lot",
    info: "Blastocysts ÷ oocytes put to IVF for the sessions whose batches all used one lot, with intervals that count each session as one unit. Lots were used in different months, so a lot's difference may be its period's." +
      (left.length ? `\n\n${left.map((g) => `${g.key}: ${g.s} session${g.s === 1 ? "" : "s"}`).join(" · ")}: too few sessions for a rate.` : ""),
    take: groups.length ? verdictText(groups, "the rate of all sessions") : "No culture medium lot has 3 or more sessions with both counts under these filters.",
    html: (groups.length && isFinite(ref) ? forestSVG(groups, ref, { W: 640, L: 160, R: 190, cut: 20, refLabel: "All sessions", what: "Blastocysts per oocyte put to IVF", of: "oocytes put to IVF", min: 0, max: .6, ticks: [0, .2, .4, .6], valueHead: "Rate · oocytes", few: (d) => (sessions.get(d.name) ?? 0) < 10 }) : "") + VKEY,
  };
}
function verdictText(groups: G[], scope: string) {
  const ab = groups.filter((d) => d.v === "above"), be = groups.filter((d) => d.v === "below");
  if (!ab.length && !be.length) return `No lot's interval sits wholly off ${scope}: no clear difference.`;
  return `${[...ab, ...be].map((d) => `<b>${esc(d.name)}</b> clearly ${d.v}`).join("; ")} ${scope}. Every other interval crosses the line.`;
}

export type Batch = { ivf_batch_id: number; ivf_date: string; cleaved: number | null; blastocysts: number | null };
export function drawBatches(rows: Batch[], from: string, to: string): CardOut {
  const B = rows.filter((b) => b.ivf_date >= from && b.ivf_date <= to && (b.cleaved ?? 0) > 0 && b.blastocysts != null) as (Batch & { cleaved: number; blastocysts: number })[];
  if (!B.length) return { title: "IVF batches: real differences or chance?", info: "Each dot is one IVF batch: its blastocysts ÷ cleaved embryos against its size.", take: "No IVF batch with both counts in this period.", html: "" };
  const K = B.reduce((a, b) => a + b.blastocysts, 0), N = B.reduce((a, b) => a + b.cleaved, 0), p0 = K / N, W = 620, H = 380, Lm = 46, R = 14, Tp = 14, Bm = 40;
  const maxN = Math.max(...B.map((b) => b.cleaved)), xs = lin(0, maxN * 1.03, Lm, W - R), y = lin(0, 1, H - Bm, Tp);
  const lim = (z: number) => { let up = "", dn = ""; for (let n = 3; n <= maxN; n += 1) { const s = Math.sqrt(p0 * (1 - p0) / n); up += (up ? "L" : "M") + xs(n) + "," + y(Math.min(1, p0 + z * s)); dn += (dn ? "L" : "M") + xs(n) + "," + y(Math.max(0, p0 - z * s)); } return up + dn; };
  let out = 0, o = yAxis(y, [0, .25, .5, .75, 1], Lm, W - R, (t) => t * 100 + "%") + `<path d="${lim(1.96)}" fill="none" stroke="#2E3645" stroke-width="1"/><path d="${lim(3.09)}" fill="none" stroke="#2E3645" stroke-width="1" stroke-dasharray="3 3"/>
      <line x1="${Lm}" x2="${W - R}" y1="${y(p0)}" y2="${y(p0)}" stroke="#2E3645" stroke-dasharray="5 4"/>`;
  B.forEach((b) => { const p = b.blastocysts / b.cleaved, s = Math.sqrt(p0 * (1 - p0) / b.cleaved), o3 = Math.abs(p - p0) > 3.09 * s; if (o3) out++;
    o += `<circle cx="${xs(b.cleaved)}" cy="${y(p)}" r="3.4" fill="${o3 ? (p > p0 ? "var(--above)" : "var(--below)") : "#AFBBCB"}" fill-opacity="${o3 ? .9 : .55}" data-tip="${T(`IVF batch ${b.ivf_batch_id} · ${dlab(b.ivf_date)}`, [`${b.blastocysts} blastocysts of ${b.cleaved} cleaved (${pct(p)})`, o3 ? "Outside the 99.8% limits" : "Within chance"])}"/>`; });
  o += `<g class="ax">${[0, 10, 20, 30, 40, 50].filter((t) => t <= maxN).map((t) => `<text x="${xs(t)}" y="${H - 20}" text-anchor="middle">${t}</text>`).join("")}</g><text x="${(Lm + W) / 2}" y="${H - 4}" text-anchor="middle" class="small">cleaved embryos in the batch</text>`;
  return {
    title: "IVF batches: real differences or chance?",
    info: "Each dot is one IVF batch: its blastocysts ÷ cleaved embryos against its size. The curves are where 95% (solid) and 99.8% (dashed) of batches would fall if every batch had the same true rate. Many dots outside the dashed curves mean batches really differ. Follows the dates only.",
    take: `<b>${out}</b> of ${fmt(B.length)} batches fall outside the 99.8% limits, where chance alone would put about ${Math.max(1, Math.round(B.length * .002))}${out > Math.max(1, Math.round(B.length * .002)) ? ": batches differ more than chance, which is worth a look by medium, day and embryologist." : "."}`,
    html: svg(W, H, "Blastocyst rate per IVF batch against its size", o) + key([[dotKey("background:var(--above)"), "Above the 99.8% limit"], [dotKey("background:var(--below)"), "Below"], [dotKey("background:#AFBBCB"), "Within chance"]]),
  };
}

export type DonorLab = { donor_id: number; tag: string; sessions: number; pooled: number; with_count: number; oocytes: number };
export function drawDonorsLab(list: DonorLab[], findText: string): { card: CardOut; rows: (DonorLab & { per: number })[]; total: number; many: number } {
  const D = list.filter((d) => d.with_count > 0).map((d) => ({ ...d, per: d.oocytes / d.with_count }));
  const sumS = D.reduce((a, d) => a + d.with_count, 0), all = sumS ? D.reduce((a, d) => a + d.oocytes, 0) / sumS : NaN;
  const W = 860, H = 380, Lm = 46, R = 20, Tp = 14, Bm = 40, f = findText.trim().toLowerCase();
  const maxS = Math.max(1, ...D.map((d) => d.with_count)), maxP = Math.min(60, Math.max(1, ...D.map((d) => d.per)));
  const xs = lin(0, maxS * 1.04, Lm, W - R), y = lin(0, maxP, H - Bm, Tp);
  let o = yAxis(y, [0, 10, 20, 30, 40, 50].filter((t) => t <= maxP), Lm, W - R, (t) => t);
  if (isFinite(all)) o += `<line x1="${Lm}" x2="${W - R}" y1="${y(all)}" y2="${y(all)}" stroke="#2E3645" stroke-dasharray="5 4"/><text x="${W - R}" y="${y(all) + 16}" text-anchor="end" style="font:600 12.5px ${F};fill:var(--ink)">All donors ${all.toFixed(1)}</text>`;
  D.forEach((d) => { const hit = !!f && d.tag.toLowerCase().includes(f);
    o += `<circle cx="${xs(d.with_count + ((d.donor_id * 7919) % 100 / 100 - .5) * .7)}" cy="${y(Math.min(maxP, d.per))}" r="${hit ? 6 : 3.6}" fill="${hit ? "var(--above)" : "#7d8fa6"}" fill-opacity="${hit ? 1 : .45}" stroke="${hit ? "#fff" : "none"}" data-tip="${T("Donor " + d.tag, [`${d.per.toFixed(1)} oocytes per session`, `${d.with_count} sessions with a count${d.pooled ? ` · ${d.pooled} pooled` : ""}`, `${fmt(d.oocytes)} oocytes`])}"/>`; });
  D.slice().sort((a, b) => b.with_count - a.with_count).slice(0, 8).forEach((d) => { o += `<text x="${xs(d.with_count) + 6}" y="${y(Math.min(maxP, d.per)) - 6}" style="font:600 12px ${F};fill:var(--ink)">${esc(d.tag)}</text>`; });
  o += `<g class="ax">${[0, 5, 10, 15, 20, 25].filter((t) => t <= maxS).map((t) => `<text x="${xs(t)}" y="${H - 20}" text-anchor="middle">${t}</text>`).join("")}</g><text x="${(Lm + W) / 2}" y="${H - 4}" text-anchor="middle" class="small">OPU sessions with a count</text><text x="${Lm}" y="8" class="small">oocytes per session</text>`;
  const rows = (f ? D.filter((d) => d.tag.toLowerCase().includes(f)) : D.slice().sort((a, b) => b.with_count - a.with_count)).slice(0, 12);
  const many = D.filter((d) => d.with_count >= 5).length;
  return {
    card: {
      title: "Donors: oocytes per session",
      info: "One dot per donor: the oocytes she gave per OPU session that recorded a count, against how many such sessions she had. A donor with one or two sessions can sit anywhere by chance; read the donors on the right. A pooled session counts whole for each of its donors. Whole programme, as the server counts it.",
      take: D.length ? `${fmt(D.length)} donors; <b>${fmt(many)}</b> have 5 or more sessions with a count. Across all donors a session gives <b>${isFinite(all) ? all.toFixed(1) : "—"}</b> oocytes.` : "No donor has a session with an oocyte count.",
      html: svg(W, H, "Oocytes per session for each donor", o),
    },
    rows, total: D.length, many,
  };
}

/* ---------- technicians ---------- */
export type TechRow = { technician: string; n: number; pregnant: number; raw_pct: number; raw_low_pct: number; raw_high_pct: number; expected_pct: number;
  difference_points: number; difference_low: number; difference_high: number; worth_reviewing: string };
export type TechAnswer = { minimum: number; programme_pct: number; rows: TechRow[]; hidden_below_minimum: number };
export type TxpAnswer = { available: boolean; p_value?: number; minimum?: number; conclusion?: string; reason?: string };
export const TC: Record<Verdict, string> = { above: "#4f5aa8", below: "#b8507a", same: "#7d8fa6" };
export const tv = (r: TechRow): Verdict => r.difference_low > 0 ? "above" : r.difference_high < 0 ? "below" : "same";

export function drawTechDiff(rows: TechRow[]): CardOut {
  const W = 820, top = 50, rowH = 62, L = 130, R = 250, H = top + rows.length * rowH + 40;
  const lim = Math.ceil((Math.max(15, ...rows.map((r) => Math.max(-r.difference_low, r.difference_high))) + 1) / 5) * 5;
  const xs = lin(-lim, lim, L, W - R), ticks: number[] = [];
  for (let t = -lim; t <= lim; t += 5) ticks.push(t);
  let o = `<rect x="${xs(0)}" y="${top - 10}" width="${xs(lim) - xs(0)}" height="${H - top - 26}" fill="#4f5aa8" opacity=".05" rx="8"/><rect x="${xs(-lim)}" y="${top - 10}" width="${xs(0) - xs(-lim)}" height="${H - top - 26}" fill="#b8507a" opacity=".05" rx="8"/>
      <g class="gl">${ticks.map((t) => `<line x1="${xs(t)}" x2="${xs(t)}" y1="${top - 10}" y2="${H - 36}"/>`).join("")}</g>
      <g class="ax">${ticks.map((t) => `<text x="${xs(t)}" y="${H - 12}" text-anchor="middle">${t > 0 ? "+" : ""}${t}</text>`).join("")}</g>
      <text x="${xs(-lim) + 6}" y="${top - 22}" style="font:600 14px ${F};fill:#b8507a">◀ lower than predicted</text><text x="${xs(lim) - 6}" y="${top - 22}" text-anchor="end" style="font:600 14px ${F};fill:#4f5aa8">higher ▶</text>`;
  rows.forEach((r, i) => { const y = top + i * rowH + rowH / 2, v = tv(r), c = TC[v], x0 = xs(0), x1 = xs(r.difference_points), bh = 24;
    o += `<text x="4" y="${y + 6}" style="font:700 17px ${F};fill:var(--ink)">${esc(r.technician)}</text>
        <rect class="${r.difference_points >= 0 ? "gbar" : "gbarl"}" style="animation-delay:${i * 90}ms" x="${Math.min(x0, x1)}" y="${y - bh / 2}" width="${Math.max(3, Math.abs(x1 - x0))}" height="${bh}" rx="8" fill="${c}" ${v === "same" ? 'fill-opacity=".55"' : ""}/>
        <line x1="${xs(r.difference_low)}" x2="${xs(r.difference_high)}" y1="${y}" y2="${y}" stroke="#1B2030" stroke-opacity=".6" stroke-width="2"/>
        <line x1="${xs(r.difference_low)}" x2="${xs(r.difference_low)}" y1="${y - 8}" y2="${y + 8}" stroke="#1B2030" stroke-opacity=".6" stroke-width="2"/><line x1="${xs(r.difference_high)}" x2="${xs(r.difference_high)}" y1="${y - 8}" y2="${y + 8}" stroke="#1B2030" stroke-opacity=".6" stroke-width="2"/>
        <text x="${W - R + 18}" y="${y}" class="tnum" style="font:800 20px ${F};fill:var(--ink)">${r.difference_points > 0 ? "+" : ""}${r.difference_points}<tspan style="font:500 13.5px ${F};fill:var(--ink2)"> pts · ${fmt(r.n)}</tspan></text>
        <text x="${W - R + 18}" y="${y + 19}" style="font:700 13.5px ${F};fill:${v === "same" ? "var(--ink2)" : c}">${v === "same" ? "No clear difference" : "Worth reviewing"}</text>
        <rect class="hit" x="0" y="${y - rowH / 2}" width="${W}" height="${rowH}" data-tip="${T(r.technician, [`Recorded <b>${r.raw_pct}%</b> of ${fmt(r.n)} results`, `Their cases predict ${r.expected_pct}%`, `Difference ${r.difference_points > 0 ? "+" : ""}${r.difference_points} points (${r.difference_low} to ${r.difference_high})`, v === "same" ? "No clear difference" : "Worth reviewing"])}"/>`; });
  o += `<line x1="${xs(0)}" x2="${xs(0)}" y1="${top - 14}" y2="${H - 36}" stroke="#2E3645" stroke-width="2"/>`;
  const off = rows.filter((r) => tv(r) !== "same");
  return {
    title: "Each technician against what their own cases predict",
    info: "The bar is the recorded first-check rate minus the rate a model predicts for the same cases (protocol, fresh or frozen, CL size, body condition, heat day, cow or heifer), fitted on the other technicians' cases. A technician given harder cases is not marked down for them. The black line is the 95% interval; a bar is coloured only when it does not cross 0. Whole programme, worked out on the server: the filters do not change it.",
    take: off.length ? `${off.map((r) => `${esc(r.technician)} (${r.difference_points > 0 ? "+" : ""}${r.difference_points} points)`).join(" and ")} ${off.length > 1 ? "differ" : "differs"} from what their own cases predict by more than chance: worth reviewing, a reason to look and never a verdict on anyone. Every other interval crosses 0.` : "Every interval crosses 0: no technician differs clearly from what their own cases predict.",
    html: svg(W, H, "Each technician's difference from what their cases predict", o, "grow") + key([[swatch(`background:${TC.above}`), "Higher than predicted"], [swatch(`background:${TC.below}`), "Lower than predicted"], [swatch(`background:${TC.same};opacity:.55`), "No clear difference"], ['<span style="display:inline-block;width:18px;border-top:2px solid #1B2030;opacity:.6"></span>', "95% interval"]]),
  };
}

export function drawTechArrows(rows: TechRow[], programmePct: number): CardOut {
  const W = 600, top = 50, rowH = 62, L = 110, R = 30, H = top + rows.length * rowH + 40;
  const lo = Math.floor(Math.min(...rows.map((r) => Math.min(r.expected_pct, r.raw_pct))) / 10) * 10, hi = Math.ceil(Math.max(...rows.map((r) => Math.max(r.expected_pct, r.raw_pct))) / 10) * 10;
  const xs = lin(lo, hi, L, W - R), ticks: number[] = [];
  for (let t = lo; t <= hi; t += 10) ticks.push(t);
  let o = `<defs><marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0L10,5L0,10Z" fill="context-stroke"/></marker></defs>
      <g class="gl">${ticks.map((t) => `<line x1="${xs(t)}" x2="${xs(t)}" y1="${top - 10}" y2="${H - 36}"/>`).join("")}</g>
      <g class="ax">${ticks.map((t) => `<text x="${xs(t)}" y="${H - 12}" text-anchor="middle">${t}%</text>`).join("")}</g>`;
  rows.forEach((r, i) => { const y = top + i * rowH + rowH / 2, c = TC[tv(r)], a = xs(r.expected_pct), b = xs(r.raw_pct), d = b - a;
    o += `<text x="4" y="${y + 6}" style="font:700 17px ${F};fill:var(--ink)">${esc(r.technician)}</text>
        <circle cx="${a}" cy="${y}" r="8" fill="#fff" stroke="#2E3645" stroke-width="2.5"/>
        ${Math.abs(d) > 40 ? `<line x1="${a + Math.sign(d) * 10}" x2="${b - Math.sign(d) * 12}" y1="${y}" y2="${y}" stroke="${c}" stroke-width="4" marker-end="url(#arr)"/>` : ""}
        <circle cx="${b}" cy="${y}" r="10" fill="${c}" stroke="#fff" stroke-width="2.5"/>
        <text x="${b}" y="${y - 16}" text-anchor="middle" class="tnum" style="font:800 14px ${F};fill:var(--ink)">${r.raw_pct}%</text>
        <rect class="hit" x="0" y="${y - rowH / 2}" width="${W}" height="${rowH}" data-tip="${T(r.technician, [`Their cases predict ${r.expected_pct}%`, `Recorded <b>${r.raw_pct}%</b> (${r.raw_low_pct} to ${r.raw_high_pct}%)`, `${fmt(r.pregnant)} of ${fmt(r.n)} pregnant`])}"/>`; });
  o += `<line x1="${xs(programmePct)}" x2="${xs(programmePct)}" y1="${top - 18}" y2="${H - 36}" stroke="#2E3645" stroke-dasharray="6 4" stroke-width="1.5"/>
      <text x="${xs(programmePct)}" y="${top - 24}" text-anchor="middle" style="font:700 14px ${F};fill:var(--ink)">Programme ${programmePct}%</text>`;
  const ps = rows.map((r) => r.expected_pct);
  return {
    title: "From what their cases predict to what was recorded",
    info: "Hollow circle: the rate predicted for the technician's own cases. Filled circle: the rate recorded, coloured as on the left. The arrow runs from one to the other. Whole programme.",
    take: `Their cases alone predict rates from ${Math.min(...ps)}% to ${Math.max(...ps)}%: a ${(Math.max(...ps) - Math.min(...ps)).toFixed(1)}-point spread before anyone's work comes in. That is why raw rates are not compared.`,
    html: svg(W, H, "Predicted and recorded rate per technician", o) + key([[dotKey("border:2px solid #2E3645;background:#fff"), "Their cases predict"], [dotKey(`background:${TC.same}`), "Recorded"], ['<span style="display:inline-block;width:18px;border-top:2px dashed #2E3645"></span>', "Programme"]]),
  };
}

export type TechCard = { name: string; rate: number; k: number; n: number; N: number; badge: "none" | "same" | Verdict; svg: string };
export function techCards(x: Explore, rows: TechRow[], g: "month" | "quarter"): { card: CardOut; cards: TechCard[] } {
  const prog = x.total.k / x.total.n, keyOf = g === "month" ? (d: string) => d.slice(0, 7) : quarter;
  const by = new Map<string, Map<string, C>>(), tot = new Map<string, C>();
  (x.pairs.technician_day ?? []).forEach((p) => {
    let m = by.get(p.a);
    if (!m) { m = new Map(); by.set(p.a, m); }
    const k = keyOf(p.b);
    let c = m.get(k);
    if (!c) { c = zero(); m.set(k, c); }
    add(c, p);
    let t = tot.get(p.a);
    if (!t) { t = zero(); tot.set(p.a, t); }
    add(t, p);
  });
  const allK = [...by.values()].flatMap((m) => [...m.keys()]).sort();
  const P = !allK.length ? [] : g === "month" ? monthsBetween(allK[0], allK[allK.length - 1]) : quartersBetween(allK[0], allK[allK.length - 1]);
  const names = [...tot.keys()].sort((a, b) => tot.get(b)!.N - tot.get(a)!.N), shown = names.filter((n) => tot.get(n)!.n >= SMALL_SAMPLE), few = names.filter((n) => tot.get(n)!.n < SMALL_SAMPLE);
  const plab = (k: string) => g === "month" ? MN[+k.slice(5) - 1] + " " + k.slice(2, 4) : k.slice(5) + " " + k.slice(2, 4);
  const W = 460, H = 300, L = 44, R = 12, Tp = 16, ch = 160, cy0 = H - 8, chh = 62;
  const xs = lin(0, Math.max(1, P.length - 1), L + 10, W - R - 10), y = lin(0, 1, Tp + ch, Tp), step = (W - L - R) / Math.max(1, P.length), bw = Math.max(3, Math.min(26, step * .6)), every = Math.ceil(P.length / 6) || 1;
  const byName = new Map(rows.map((r) => [r.technician, r]));
  const cards = shown.map((n, ci): TechCard => {
    const m = by.get(n)!, t = tot.get(n)!;
    const pts = P.map((b, i) => { const c = m.get(b) ?? zero(); const [p, lo, hi] = wilson(c.k, c.n); return { b, i, ...c, p, lo, hi }; }), ok = pts.filter((p) => p.n >= 5);
    const maxN = Math.max(1, ...pts.map((p) => p.N)), yc = lin(0, maxN, cy0, cy0 - chh);
    let o = `<defs><linearGradient id="tg${ci}" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#7e89ca" stop-opacity=".35"/><stop offset="1" stop-color="#7e89ca" stop-opacity="0"/></linearGradient></defs>
        <g class="gl">${[0, .25, .5, .75, 1].map((v) => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/>`).join("")}</g>
        <g class="ax">${[0, .5, 1].map((v) => `<text x="${L - 8}" y="${y(v) + 5}" text-anchor="end">${v * 100}%</text>`).join("")}</g>`;
    if (ok.length > 1) { const d = ok.map((p, j) => (j ? "L" : "M") + xs(p.i) + "," + y(p.p)).join("");
      o += `<path d="${ok.map((p, j) => (j ? "L" : "M") + xs(p.i) + "," + y(p.hi)).join("")}${ok.slice().reverse().map((p) => "L" + xs(p.i) + "," + y(p.lo)).join("")}Z" fill="#7e89ca" opacity=".16"/>
          <path d="${d}L${xs(ok[ok.length - 1].i)},${y(0)}L${xs(ok[0].i)},${y(0)}Z" fill="url(#tg${ci})"/><path d="${d}" fill="none" stroke="#4f5aa8" stroke-width="3" stroke-linejoin="round"/>`; }
    o += `<line x1="${L}" x2="${W - R}" y1="${y(prog)}" y2="${y(prog)}" stroke="#2E3645" stroke-dasharray="5 4" stroke-width="1.3"/>`;
    ok.forEach((p) => { o += `<circle cx="${xs(p.i)}" cy="${y(p.p)}" r="${P.length > 14 ? 4 : 6}" fill="${p.n < SMALL_SAMPLE ? "#fff" : "#4f5aa8"}" stroke="#4f5aa8" stroke-width="2.2"/>`; });
    o += `<g class="ax">${P.map((k, i) => i % every && i !== P.length - 1 ? "" : `<text x="${xs(i)}" y="${Tp + ch + 22}" text-anchor="${i === P.length - 1 ? "end" : i === 0 ? "start" : "middle"}">${plab(k)}</text>`).join("")}</g>
        <line x1="${L}" x2="${W - R}" y1="${cy0}" y2="${cy0}" stroke="#C9D3DD"/>`;
    pts.forEach((p) => { if (!p.N) return; o += `<rect class="gbarv" style="animation-delay:${p.i * 25}ms" x="${xs(p.i) - bw / 2}" y="${yc(p.N)}" width="${bw}" height="${cy0 - yc(p.N)}" rx="${Math.min(4, bw / 3)}" fill="#a4c6e8"/>`; });
    o += pts.map((p) => `<rect class="hit" x="${xs(p.i) - step / 2}" y="${Tp}" width="${step}" height="${H - Tp}" data-tip="${T(`${n} · ${plab(p.b)}`, [p.n ? `Pregnant at first check: <b>${pct(p.p, 1)}</b> <span class=m>(${pct(p.lo)}–${pct(p.hi)})</span>` : "No results", `${fmt(p.k)} of ${fmt(p.n)} with a result · ${fmt(p.N)} transfers`, p.n && p.n < SMALL_SAMPLE ? "Fewer than 20 results: low evidence" : ""])}"/>`).join("");
    const adj = byName.get(n);
    return { name: n, rate: t.k / t.n, k: t.k, n: t.n, N: t.N, badge: !adj ? "none" : tv(adj) === "same" ? "same" : tv(adj), svg: svg(W, H, `${n}, ${g} by ${g}`, o) };
  });
  return {
    card: {
      title: `Each technician, ${g} by ${g}`,
      info: `Each card: the technician's first-check rate per ${g} (line, with its 95% band; no point under 5 results, hollow under 20) and their transfers per ${g} (bars). The dashed line is the rate under the filters. Raw rates, not adjusted for case mix: the badge is the server's adjusted comparison.${few.length ? ` Under 20 results under these filters, no card: ${few.join(", ")}.` : ""}`,
      take: "",
      html: key([[dotKey("background:#4f5aa8"), "Rate"], [swatch("background:#7e89ca;opacity:.35"), "95% band"], [dotKey("border:2px solid #4f5aa8;background:#fff"), "Under 20 results"], [swatch("background:#a4c6e8"), "Transfers"], ['<span style="display:inline-block;width:18px;border-top:2px dashed #2E3645"></span>', "Under the filters"]]),
    },
    cards,
  };
}

export function drawTechProtocol(x: Explore, txp: TxpAnswer | null): CardOut {
  const MIN = 10, cell = new Map<string, Map<string, C>>(), protoN = new Map<string, number>();
  (x.pairs.technician_protocol ?? []).forEach((p) => {
    let m = cell.get(p.a);
    if (!m) { m = new Map(); cell.set(p.a, m); }
    m.set(p.b, p);
    protoN.set(p.b, (protoN.get(p.b) ?? 0) + p.N);
  });
  const ps = [...protoN.keys()].sort((a, b) => protoN.get(b)! - protoN.get(a)!).slice(0, 5);
  const ns = [...cell.keys()].sort((a, b) => [...cell.get(b)!.values()].reduce((s, c) => s + c.N, 0) - [...cell.get(a)!.values()].reduce((s, c) => s + c.N, 0));
  const pr = new Map(ps.map((p) => { const g = (x.groups.protocol ?? []).find((q) => q.key === p); return [p, g && g.n ? g.k / g.n : NaN]; }));
  const head = `<div class="hm" style="grid-template-columns:130px repeat(${ps.length},minmax(0,1fr))"><div></div>${ps.map((p) => `<div class="hmh" title="${esc(p)}">${esc(p.length > 18 ? p.slice(0, 17) + "…" : p)}<small>${pct(pr.get(p))} overall</small></div>`).join("")}`;
  const body = ns.map((n) => `<div class="hmn">${esc(n)}</div>` + ps.map((p) => {
    const c = cell.get(n)?.get(p) ?? zero();
    if (c.n < MIN) return `<div class="hmc empty" data-tip="${T(`${n} · ${p}`, [`${fmt(c.n)} results: fewer than ${MIN}, not shown`])}">${c.n ? `<small>${c.n}</small>` : "—"}</div>`;
    const [q, lo, hi] = wilson(c.k, c.n), ref = pr.get(p) ?? NaN, v = lo > ref ? "above" : hi < ref ? "below" : "same";
    return `<div class="hmc ${v}" data-tip="${T(`${n} · ${p}`, [`<b>${pct(q, 1)}</b> (${pct(lo)}–${pct(hi)})`, `${fmt(c.k)} of ${fmt(c.n)} results`, `${esc(p)} overall: ${pct(ref, 1)}`, v === "same" ? "No clear difference" : "Worth reviewing"])}"><b class="tnum">${pct(q)}</b><small>${fmt(c.n)}</small></div>`;
  }).join("")).join("");
  const test = txp && txp.available && txp.p_value != null ? ` The test of the whole pattern is the server's, over the whole programme: ${txp.conclusion} (p = ${txp.p_value}).` : txp?.reason ? ` The server's test of the whole pattern: ${txp.reason}` : "";
  return {
    title: "Does a protocol's result depend on who did the transfer?",
    info: `One tile per technician and protocol under the filters: the first-check rate and its number of results. A tile is tinted only when its whole 95% interval sits above or below that protocol's rate across everyone (column heading); grey otherwise. Under ${MIN} results: not shown. Raw rates.${test}`,
    take: "",
    html: ps.length && ns.length ? head + body + `</div>` + key([[swatch(`background:${TC.above}`), "Above the protocol's rate"], [swatch(`background:${TC.below}`), "Below"], [swatch("background:#e3e8ef"), "No clear difference"], [swatch("background:#fff;border:1px dashed #b9c1cc"), `Under ${MIN} results`]]) : `<p class="empty">No technician and protocol pair under these filters.</p>`,
  };
}

export function drawShare(x: Explore): CardOut {
  const list = (x.groups.technician ?? []).filter((g) => g.N > 0).sort((a, b) => b.N - a.N), N = x.total.N || 1, max = list[0]?.N || 1;
  return {
    title: "Who did the transfers",
    info: "Transfers under the filters, by the technician recorded on each. A count of work, not a result. Technicians with fewer than 20 results are one group (FR7.27).",
    take: list.length ? `${esc(list[0].key)} did ${pct(list[0].N / N)} of the transfers under the filters.` : "",
    html: `<div class="shr">${list.map((g, i) => `<div class="shrow" data-tip="${T(g.key, [`${fmt(g.N)} transfers`, `${pct(g.N / N, 1)} of all`])}"><span class="shn">${esc(g.key)}</span><span class="shb"><span class="gbar" style="animation-delay:${i * 80}ms;width:${Math.max(2, g.N / max * 100)}%;${g.key === NR || g.key.startsWith("Technicians with") ? "background:#d5dbe3" : ""}"></span></span><b class="tnum">${fmt(g.N)}</b><span class="shp tnum">${pct(g.N / N)}</span></div>`).join("")}</div>`,
  };
}

/* ---------- farms ---------- */
export function drawFarmVolume(x: Explore): CardOut {
  const list = (x.groups.farm ?? []).slice().sort((a, b) => b.N - a.N).slice(0, 12);
  if (!list.length) return { title: "How many transfers each farm sends", info: "", take: "", html: "" };
  const W = 540, L = 175, R = 50, rowH = 26, top = 8, H = top + list.length * rowH + 30, xs = lin(0, list[0].N, L, W - R);
  let o = "";
  list.forEach((d, i) => { const y = top + i * rowH;
    let x0 = L;
    ([[d.k, "var(--preg)", "var(--preg-ink)", "Pregnant"], [d.n - d.k, "var(--open)", "var(--open-ink)", "Open"], [d.wait + d.re + gone(d), "var(--wait)", "var(--wait-ink)", "No result yet"]] as [number, string, string, string][]).forEach(([v, fill, ink, l]) => {
      if (!v) return; const w = xs(v) - xs(0);
      o += `<rect x="${x0}" y="${y + 4}" width="${Math.max(1, w - 1.5)}" height="${rowH - 10}" rx="3" fill="${fill}" stroke="${ink}" stroke-width=".8" ${l === "No result yet" ? 'stroke-dasharray="3 2"' : ""}/>`; x0 += w; });
    o += `<text x="${L - 8}" y="${y + rowH / 2 + 4}" text-anchor="end" class="rowlab">${esc(d.key.length > 18 ? d.key.slice(0, 17) + "…" : d.key)}</text><text x="${x0 + 6}" y="${y + rowH / 2 + 4}" class="small tnum">${fmt(d.N)}</text>
        <rect class="hit" x="0" y="${y}" width="${W}" height="${rowH}" data-tip="${T(d.key, [`${fmt(d.N)} transfers`, `Pregnant ${fmt(d.k)} · Open ${fmt(d.n - d.k)}`, `No result yet ${fmt(d.wait + d.re + gone(d))}`])}"/>`; });
  const top1 = list[0];
  return {
    title: "How many transfers each farm sends",
    info: "Counts, not rates: each farm's transfers split by what is known of them.",
    take: `<b>${esc(top1.key)}</b> sends the most: <b>${fmt(top1.N)}</b> of ${fmt(x.total.N)} transfers (${pct(top1.N / (x.total.N || 1))}). A small farm's rate on the left rests on few results.`,
    html: svg(W, H, "Transfers per farm", o) + key([[swatch("background:var(--preg)"), "Pregnant"], [swatch("background:var(--open);border:1px solid var(--open-ink)"), "Open"], [swatch("background:var(--wait);border:1px dashed var(--wait-ink)"), "No result yet"]]),
  };
}

export function farmQuarters(x: Explore) {
  const prog = x.total.k / x.total.n;
  const farms = groupsOf(x.groups.farm).slice(0, 8).map((g) => ({ name: g.name, n: g.n, by: new Map<string, C>() }));
  const per = new Set<string>();
  (x.pairs.farm_day ?? []).forEach((p) => {
    const q = quarter(p.b);
    per.add(q);
    const f = farms.find((g) => g.name === p.a);
    if (!f) return;
    let c = f.by.get(q);
    if (!c) { c = zero(); f.by.set(q, c); }
    add(c, p);
  });
  const periods = [...per].sort();
  let n = 0, ab = 0, be = 0;
  farms.forEach((g) => periods.forEach((p) => { const c = g.by.get(p); if (!c || c.n < 5) return; n++; const v = verdict(c.k, c.n, prog); if (v === "above") ab++; if (v === "below") be++; }));
  return { farms, periods, prog, take: `Of <b>${n}</b> farm-quarters with 5 or more results, <b>${ab}</b> sit clearly above the selection's rate and <b>${be}</b> clearly below; chance alone would put about ${Math.round(n * .05)} off the line.` };
}

export type { Group };
