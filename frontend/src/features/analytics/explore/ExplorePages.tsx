import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ArrowDownRight, ArrowUpRight, ClipboardList, Dna, Egg, FlaskConical, GitCompare, HeartPulse, Hourglass, Layers, Microscope, ShieldCheck, Sprout, TrendingUp, Users } from "lucide-react";
import api from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { SMALL_SAMPLE } from "@/lib/chartPalette";
import { useApiQuery } from "@/lib/useApiQuery";
import type { DashboardFilterOptions, DashboardFilterValues } from "@/lib/types";
import FilterBar from "@/components/dashboard/FilterBar";
import { useDashboardFilters } from "@/components/dashboard/dashboardFilters";
import { PageHeader } from "@/components/common/PageHeader";
import { InfoTip } from "@/components/common/InfoTip";
import { ErrorState } from "@/components/common/states";
import Working from "@/components/common/Working";
import {
  type CardOut, type Explore, VC, find, fmt, forestCard, groupsOf, meter, mlong, multiples, pairCard, pct, plain, spark, unrecorded, wilson,
} from "./kit";
import {
  type Batch, type DonorLab, type Grain, type TechAnswer, type TxpAnswer, DIMS, TC, drawBatches, drawBio, drawDays, drawDonorsLab, drawDonut, drawEvery100,
  drawFarmVolume, drawFlow, drawForest, drawFunnelPlot, drawHeldByQuarter, drawJourney, drawLabMonths, drawLabStages, drawMedia, drawMonthCounts, drawShare,
  drawTechArrows, drawTechDiff, drawTechProtocol, drawTiming, drawTrend, farmQuarters, findings, techCards, trendGrain, tv,
} from "./draw";
import "./explore.css";

/* ---------- data ---------- */
function useExplore(filters: DashboardFilterValues) {
  const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== undefined && v !== null && v !== ""));
  const key = `analytics/explore:${JSON.stringify(params)}`;
  return useApiQuery<Explore>(key, (signal) => api.get<Explore>("/analytics/explore", { params, signal }).then((r) => r.data), { staleMs: 60_000 });
}
function useGet<T>(path: string) {
  return useApiQuery<T>(path, (signal) => api.get<T>(path, { signal }).then((r) => r.data), { staleMs: 120_000 });
}

/* ---------- the tooltip: one per page, markup cleaned to bold, line breaks and muted spans ---------- */
function clean(html: string): DocumentFragment {
  const doc = new DOMParser().parseFromString(`<div>${html}</div>`, "text/html");
  const out = document.createDocumentFragment();
  const walk = (from: Node, into: Node) => from.childNodes.forEach((n) => {
    if (n.nodeType === Node.TEXT_NODE) { into.appendChild(document.createTextNode(n.textContent ?? "")); return; }
    if (n.nodeType !== Node.ELEMENT_NODE) return;
    const tag = (n as Element).tagName;
    if (tag === "BR") { into.appendChild(document.createElement("br")); return; }
    const el = document.createElement(tag === "B" ? "b" : "span");
    if (tag === "SPAN" && (n as Element).classList.contains("m")) el.className = "m";
    into.appendChild(el);
    walk(n, el);
  });
  walk(doc.body.firstChild ?? doc.body, out);
  return out;
}
function ChartTip({ root }: { root: React.RefObject<HTMLDivElement | null> }) {
  const tip = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = root.current, t = tip.current;
    if (!el || !t) return;
    let last: Element | null = null;
    const move = (e: MouseEvent) => {
      const target = (e.target as Element | null)?.closest?.("[data-tip]") ?? null;
      if (!target) { t.style.opacity = "0"; last = null; return; }
      if (target !== last) { t.replaceChildren(clean(target.getAttribute("data-tip") ?? "")); last = target; }
      t.style.opacity = "1";
      const w = t.offsetWidth, h = t.offsetHeight;
      let x = e.clientX + 14, y = e.clientY + 14;
      if (x + w > window.innerWidth - 8) x = e.clientX - w - 14;
      if (y + h > window.innerHeight - 8) y = e.clientY - h - 14;
      t.style.left = `${x}px`;
      t.style.top = `${y}px`;
    };
    const leave = () => { t.style.opacity = "0"; last = null; };
    el.addEventListener("mousemove", move);
    el.addEventListener("mouseleave", leave);
    return () => { el.removeEventListener("mousemove", move); el.removeEventListener("mouseleave", leave); };
  }, [root]);
  return <div ref={tip} className="ovx-tip" role="status" aria-live="polite" />;
}

/* ---------- a card: its title, the (i) with the finding and how to read it, its controls and its chart ---------- */
type Span = 12 | 8 | 7 | 6 | 5 | 4;
function Card({ out, span, controls, children, onMore, id }: { out: CardOut | null; span: Span; controls?: ReactNode; children?: ReactNode; onMore?: () => void; id?: string }) {
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (!("IntersectionObserver" in window) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) { el.classList.add("in"); return; }
    const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { rootMargin: "0px 0px -6% 0px" });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  if (!out) return null;
  const words = [plain(out.take), out.info].filter(Boolean).join("\n\n");
  return (
    <section ref={ref} id={id} className={`ovx-card c${span}`} aria-label={out.title}>
      <div className="ovx-head">
        <h2>{out.title}</h2>
        {words && <InfoTip label={`About: ${out.title}`}><span className="whitespace-pre-line">{words}</span></InfoTip>}
      </div>
      {controls}
      {out.html && <div dangerouslySetInnerHTML={{ __html: out.html }} />}
      {children}
      {out.more && onMore && (
        <button type="button" className="ovx-more" onClick={onMore}>{out.more.open ? `Show the busiest ${out.more.max}` : `Show all ${out.more.count} groups`}</button>
      )}
    </section>
  );
}
function Seg<T extends string>({ value, options, onChange, label, disabled }: { value: T; options: [T, string][]; onChange: (v: T) => void; label: string; disabled?: (v: T) => string | null }) {
  return (
    <div className="ovx-seg" role="group" aria-label={label}>
      {options.map(([v, l]) => {
        const why = disabled?.(v) ?? null;
        return <button key={v} type="button" aria-pressed={value === v} disabled={!!why} title={why ?? undefined} onClick={() => onChange(v)}>{l}</button>;
      })}
    </div>
  );
}

/* ---------- KPI cards ---------- */
type Kpi = { label: string; value: string; small?: string; sub: ReactNode; tip: string; icon: typeof Users; tone: "blue" | "green" | "red" | "yellow"; extra?: string };
const TONE = { blue: ["#e6eefb", "#2f6fd6"], green: ["#e3f5ec", "#1f9d6b"], red: ["#fbe6e6", "#c53b3b"], yellow: ["#fff4d6", "#a87400"] };
function Kpis({ items }: { items: Kpi[] }) {
  return (
    <div className={`ovx-kpis k${items.length}`}>
      {items.map((k) => {
        const [bg, ink] = TONE[k.tone];
        const Icon = k.icon;
        return (
          <div key={k.label} className="ovx-card ovx-kpi" title={k.tip}>
            <span className="ic" style={{ background: bg, color: ink }}><Icon className="h-5 w-5" aria-hidden /></span>
            <div className="lab">{k.label}</div>
            <div className="val tnum">{k.value}{k.small && <small>{k.small}</small>}</div>
            <div className="sub">{k.sub}</div>
            {k.extra && <div className="spk" dangerouslySetInnerHTML={{ __html: k.extra }} />}
          </div>
        );
      })}
    </div>
  );
}
const ci = (k: number, n: number) => { const [, lo, hi] = wilson(k, n); return n ? `${pct(lo)}–${pct(hi)}` : undefined; };
const few = (n: number) => n > 0 && n < SMALL_SAMPLE ? " · under 20 results: low evidence" : "";

/* ---------- the page frame: header, the dashboard's filter bar, the scope line ---------- */
function Frame({ title, info, children, lab = false }: { title: string; info: string; lab?: boolean; children: (x: Explore, filters: DashboardFilterValues) => ReactNode }) {
  const { user } = useAuth();
  const { filters, setFilters } = useDashboardFilters();
  const [options, setOptions] = useState<DashboardFilterOptions | null>(null);
  const root = useRef<HTMLDivElement>(null);
  useEffect(() => { api.get<DashboardFilterOptions>("/dashboard/filters").then((r) => setOptions(r.data)).catch(() => setOptions(null)); }, []);
  // Filtering by a staff member is the administrators' (FR7.27); the researcher filters by farm since DEC-193.
  const fields: (keyof DashboardFilterValues)[] = getPermissions(user?.role).canViewRecords
    ? ["date_from", "date_to", "farm_location", "breed", "donor_id", "sire_id", "technician_id", "protocol_id", "fresh_or_frozen"]
    : ["date_from", "date_to", "farm_location", "breed", "donor_id", "sire_id", "protocol_id", "fresh_or_frozen"];
  const q = useExplore(filters);
  const x = q.data;
  const w = x?.window;
  return (
    <div ref={root} className="ovx space-y-4" data-explore>
      <PageHeader eyebrow="Analytics" title={title} info={info} />
      <div className="ovx-filters"><FilterBar filters={filters} options={options} onChange={setFilters} visibleFields={fields} /></div>
      {q.error && !x ? <ErrorState message={q.error} onRetry={q.reload} /> : !x ? <Working label="Counting the transfers under these filters" /> : (
        <>
          <p className="ovx-scope">
            {lab ? <>
              <b>{fmt(x.laboratory.opu_sessions)}</b> OPU sessions and <b>{fmt(x.laboratory.ivf_batches)}</b> IVF batches{filters.date_from ? ` from ${filters.date_from} to ${filters.date_to}` : ", every session"}. Laboratory figures follow the dates, farm, donor and sire only.
            </> : x.total.N ? <>
              <b>{fmt(x.total.N)}</b> transfers from {w?.first ? mlong(w.first.slice(0, 7)) : "—"} to {w?.last ? mlong(w.last.slice(0, 7)) : "—"} · <b>{fmt(x.laboratory.opu_sessions)}</b> OPU sessions
            </> : "No transfers match these filters."}
          </p>
          {(lab || x.total.N > 0) && <div className="ovx-grid">{children(x, filters)}</div>}
        </>
      )}
      <ChartTip root={root} />
    </div>
  );
}

/* ---------- Overview ---------- */
function TrendCard({ x, span = 12 }: { x: Explore; span?: Span }) {
  const [grain, setGrain] = useState<Grain>("auto");
  const { span: days, auto } = trendGrain(x, grain);
  return (
    <Card out={drawTrend(x, grain)} span={span} controls={
      <Seg label="Show by" value={grain} onChange={setGrain} options={[["auto", `Auto (${auto})`], ["day", "Day"], ["week", "Week"], ["month", "Month"]]}
        disabled={(v) => v === "day" && days > 365 ? "Day is offered for a year or less" : null} />} />
  );
}
function ForestCard({ x, dim, setDim }: { x: Explore; dim: string; setDim: (d: string) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <Card id="ovx-forest" out={drawForest(x, dim, open)} span={12} onMore={() => setOpen((o) => !o)} controls={
      <div className="ovx-tabs" role="group" aria-label="Compare by">{DIMS.map(([k, l]) => <button key={k} type="button" aria-pressed={dim === k} onClick={() => setDim(k)}>{l}</button>)}</div>} />
  );
}
function FindingsCard({ x, onOpen }: { x: Explore; onOpen: (dim: string) => void }) {
  const f = findings(x);
  return (
    <Card out={f.card} span={12}>
      {f.found.length > 0 && (
        <div className="ovx-finds">
          {f.found.map((d) => (
            <button key={d.dim + d.name} type="button" className="fd" onClick={() => onOpen(d.dim)}
              title={`${d.dl}: ${pct(d.p, 1)} (${pct(d.lo, 1)}–${pct(d.hi, 1)}) against ${pct(f.prog, 1)}; ${fmt(d.k)} of ${fmt(d.n)} with a result. Open the comparison below.`}>
              <span className="dim">{d.dl}</span><span className="nm">{d.name}</span>
              <span className="row"><span className="big" style={{ color: VC[d.v] }}><span className="arrow">{d.v === "above" ? "▲" : "▼"}</span> {pct(d.p)}</span><span className="vs">against {pct(f.prog)} for the selection</span></span>
              <span className="ev">{pct(d.lo)}–{pct(d.hi)} · {fmt(d.n)} results · clearly {d.v}</span>
            </button>
          ))}
        </div>
      )}
    </Card>
  );
}
function monthSeries(x: Explore) {
  const by = new Map<string, { N: number; k: number; n: number }>();
  x.days.forEach((d) => { const m = d.date.slice(0, 7), c = by.get(m) ?? { N: 0, k: 0, n: 0 }; c.N += d.N; c.k += d.k; c.n += d.n; by.set(m, c); });
  return [...by.keys()].sort().map((m) => by.get(m)!);
}
function overviewKpis(x: Explore): Kpi[] {
  const t = x.total, [p] = wilson(t.k, t.n), [p2, lo2, hi2] = wilson(t.k2, t.n2), ms = monthSeries(x), bl = x.laboratory.bl;
  const bms = x.laboratory.by_month.map((m) => m.bl.n >= 30 ? m.bl.p : null);
  return [
    { label: "Transfers", value: fmt(t.N), sub: `${fmt(x.for_orders)} for client orders`, tip: "Embryo transfers recorded in the period and filters chosen. The line is the count per month.", icon: HeartPulse, tone: "green", extra: spark(ms.map((m) => m.N), 220, 34, "#4f5aa8", { lo: 0 }) },
    { label: "Pregnant at first check", value: pct(p, 1), small: ci(t.k, t.n), sub: `${fmt(t.k)} of ${fmt(t.n)} with a result${few(t.n)}`, tip: "Pregnant ÷ transfers with a first-check result (Pregnant or Open). Recheck and awaiting are not results. Small figures: the 95% interval. The line: months with 10 or more results.", icon: TrendingUp, tone: "red", extra: spark(ms.map((m) => m.n >= 10 ? m.k / m.n : null), 220, 34, "#4f5aa8") },
    { label: "Held to second check", value: pct(p2, 1), small: ci(t.k2, t.n2), sub: `${fmt(t.k2)} of ${fmt(t.n2)} first-check pregnancies re-checked${few(t.n2)}`, tip: "Of the pregnancies found at the first check that have a second-check result, the share still pregnant. Second checks not yet recorded are left out.", icon: ShieldCheck, tone: "blue", extra: meter(p2, lo2, hi2) },
    { label: "Awaiting a result", value: fmt(t.wait), sub: `first check · ${fmt(t.wait2)} more await the second`, tip: "Transfers with no first-check result yet (and not lost to follow-up). They are left out of every rate: never counted as not pregnant.", icon: Hourglass, tone: "yellow" },
    { label: "Blastocyst rate (lab)", value: pct(bl.p, 1), small: bl.lo != null ? `${pct(bl.lo)}–${pct(bl.hi)}` : undefined, sub: bl.n ? `${fmt(bl.k)} blastocysts from ${fmt(bl.n)} oocytes` : "— (no data)", tip: "Blastocysts ÷ oocytes put to IVF, from OPU sessions recording both. The interval counts each session as one unit. Laboratory figures follow the dates, farm, donor and sire only.", icon: FlaskConical, tone: "red", extra: spark(bms, 220, 34, "#2f5f96") },
  ];
}
export function ExploreOverviewPage() {
  const [dim, setDim] = useState("donor_breed");
  return (
    <Frame title="Analytics" info="What the programme's records show under the filters: every rate with its 95% interval, every group coloured only when it clearly differs. Counted on the server; no record reaches this page.">
      {(x) => <>
        <Kpis items={overviewKpis(x)} />
        <FindingsCard x={x} onOpen={(d) => { setDim(d); document.getElementById("ovx-forest")?.scrollIntoView({ behavior: "smooth", block: "center" }); }} />
        <Card out={drawJourney(x)} span={12} />
        <TrendCard x={x} />
        <ForestCard x={x} dim={dim} setDim={setDim} />
        <Card out={drawFunnelPlot(x)} span={7} />
        <Card out={drawEvery100(x)} span={5} />
        <Card out={drawDays(x)} span={12} />
        <Card out={drawBio(x)} span={6} />
        <Card out={drawTiming(x)} span={6} />
        <Card out={drawLabMonths(x.laboratory.by_month, x.laboratory.filters_applied)} span={12} />
      </>}
    </Frame>
  );
}

/* ---------- Charts ---------- */
function ExpandableForest({ out, span }: { out: (open: boolean) => CardOut; span: Span }) {
  const [open, setOpen] = useState(false);
  return <Card out={out(open)} span={span} onMore={() => setOpen((o) => !o)} />;
}
const C6 = { W: 700, L: 215, R: 120, cut: 20 };
export function ExploreChartsPage() {
  return (
    <Frame title="Programme charts" info="The programme's results under the filters, group by group: each rate with its 95% interval, coloured only when it clearly differs from the selection.">
      {(x) => {
        const prog = x.total.k / x.total.n, ff = groupsOf(x.groups.fresh_or_frozen), ch = groupsOf(x.groups.cow_or_heifer);
        const byName = (a: string, b: string) => a.localeCompare(b, "en", { numeric: true });
        return <>
          <TrendCard x={x} />
          <Card out={drawDonut(x)} span={4} />
          <Card out={pairCard("Fresh or frozen", "Each embryo state's first-check rate, then the gap between them with its 95% interval. A gap whose interval includes 0 is not a clear difference.", find(ff, "Fresh"), find(ff, "Frozen"), prog)} span={4} />
          <Card out={pairCard("Cow or heifer", "Each recipient kind's first-check rate, then the gap between them with its 95% interval.", find(ch, "Cow"), find(ch, "Heifer"), prog)} span={4} />
          <ExpandableForest span={6} out={(open) => forestCard({ ...C6, open, title: "Protocols", info: "Each protocol's first-check rate with its 95% interval, sorted by number of results. Natural heat and Natural are one group here. Raw rates: the Research page adjusts them for the cases.", groups: groupsOf(x.groups.protocol), prog, unrec: unrecorded(x.groups.protocol), unrecWhat: "protocol" })} />
          <ExpandableForest span={6} out={(open) => forestCard({ ...C6, open, rows: 10, title: "Donor breed", info: "Each donor breed's first-check rate with its 95% interval.", groups: groupsOf(x.groups.donor_breed), prog })} />
          <ExpandableForest span={6} out={(open) => forestCard({ ...C6, open, rows: 10, title: "Sires", info: "The sires with the most results first. A sire with few transfers has a wide interval: that is uncertainty, not a finding.", groups: groupsOf(x.groups.sire), prog })} />
          <ExpandableForest span={6} out={(open) => forestCard({ ...C6, open, rows: 10, title: "Donors", info: "Donors by tag, the most results first. The Overview's funnel plot shows every donor at once.", groups: groupsOf(x.groups.donor), prog })} />
          <ExpandableForest span={6} out={(open) => forestCard({ ...C6, open, rows: 10, title: "Recipient breed", info: "Each recipient breed's first-check rate with its 95% interval.", groups: groupsOf(x.groups.recipient_breed), prog })} />
          <ExpandableForest span={6} out={(open) => forestCard({ ...C6, open, title: "Embryo grade", info: "Grades 1 to 3 (DEC-155). Grade 3 is the poorest.", groups: groupsOf(x.groups.embryo_grade).sort((a, b) => byName(a.name, b.name)), prog })} />
        </>;
      }}
    </Frame>
  );
}

/* ---------- Transfers ---------- */
const C7 = { W: 680, L: 215, R: 172, cut: 20 };
export function ExploreTransfersPage() {
  return (
    <Frame title="Transfer analysis" info="The transfers under the filters: what was transferred, to whom, and how each kind did at the first check.">
      {(x) => {
        const t = x.total, prog = t.k / t.n, ff = groupsOf(x.groups.fresh_or_frozen), fresh = find(ff, "Fresh")?.N ?? 0;
        const pair = (dim: string, a: string, b: string) => { const g = groupsOf(x.groups[dim]); return [find(g, a), find(g, b)] as const; };
        const byName = (a: string, b: string) => a.localeCompare(b, "en", { numeric: true });
        const [cl, cr] = pair("cl_side", "Left", "Right"), [co, he] = pair("cow_or_heifer", "Cow", "Heifer"), [hn, hy] = pair("heat", "No heat seen", "Heat seen");
        return <>
          <Kpis items={[
            { label: "Transfers", value: fmt(t.N), sub: `${fmt(t.n)} with a first-check result`, tip: "Embryo transfers under the filters.", icon: HeartPulse, tone: "green" },
            { label: "Pregnant at first check", value: pct(prog, 1), small: ci(t.k, t.n), sub: `${fmt(t.k)} of ${fmt(t.n)} with a result${few(t.n)}`, tip: "Pregnant ÷ transfers with a result (Pregnant or Open).", icon: TrendingUp, tone: "red" },
            { label: "Fresh embryos", value: pct(fresh / (t.N || 1)), sub: `${fmt(fresh)} fresh · ${fmt(t.N - fresh)} frozen or not recorded`, tip: "Share of transfers with a fresh embryo.", icon: Sprout, tone: "blue" },
            { label: "For client orders", value: fmt(x.for_orders), sub: `${pct(x.for_orders / (t.N || 1))} of the transfers are linked to an order line`, tip: "Transfers linked to a client order's line.", icon: ClipboardList, tone: "yellow" },
          ]} />
          <Card out={drawJourney(x)} span={12} />
          <Card out={drawMonthCounts(x)} span={12} />
          <Card out={pairCard("Fresh or frozen", "Each state's first-check rate with its 95% interval, then the gap between them with its own interval.", find(ff, "Fresh"), find(ff, "Frozen"), prog)} span={6} />
          <ExpandableForest span={6} out={(open) => forestCard({ ...C7, open, title: "Protocol", info: "Raw first-check rate per protocol. The Research page adjusts them for the cases each protocol had.", groups: groupsOf(x.groups.protocol), prog, unrec: unrecorded(x.groups.protocol), unrecWhat: "protocol" })} />
          <ExpandableForest span={6} out={(open) => forestCard({ ...C7, open, title: "Embryo stage", info: "IETS stage at transfer.", groups: groupsOf(x.groups.embryo_stage).sort((a, b) => byName(a.name, b.name)), prog })} />
          <ExpandableForest span={6} out={(open) => forestCard({ ...C7, open, title: "Embryo grade", info: "Grades 1 to 3 (DEC-155). Grade 3 is the poorest.", groups: groupsOf(x.groups.embryo_grade).sort((a, b) => byName(a.name, b.name)), prog })} />
          <Card out={pairCard("CL side", "The side of the corpus luteum, as recorded at transfer.", cl, cr, prog)} span={6} />
          <Card out={pairCard("Cow or heifer", "The recipient's parity, as recorded.", co, he, prog)} span={6} />
          <Card out={pairCard("Heat observed", "A blank heat cell in the imported records means No (DEC-90).", hn, hy, prog)} span={6} />
          <ExpandableForest span={6} out={(open) => forestCard({ ...C7, open, rows: 10, title: "Sire", info: "The sires with the most results first; a sire with few transfers has a wide interval.", groups: groupsOf(x.groups.sire), prog })} />
        </>;
      }}
    </Frame>
  );
}

/* ---------- Pregnancy ---------- */
const HELD: [string, string][] = [["fresh_or_frozen", "Fresh or frozen"], ["protocol", "Protocol"], ["donor_breed", "Donor breed"], ["cow_or_heifer", "Cow or heifer"], ["embryo_grade", "Embryo grade"]];
function HeldCard({ x }: { x: Explore }) {
  const [tab, setTab] = useState("fresh_or_frozen");
  const [open, setOpen] = useState(false);
  const prog2 = x.total.k2 / x.total.n2;
  const out = forestCard({ W: 700, L: 180, R: 172, cut: 24, open, second: true, title: "Held to the second check, by group",
    info: "For each group: of its first-check pregnancies with a second-check result, the share still pregnant, with its 95% interval. The dashed line is the whole selection's share. A pregnancy not yet re-checked is left out.",
    groups: groupsOf(x.groups[tab], { second: true }), prog: prog2, refLabel: "Selection", what: "Still pregnant at the second check", of: "re-checked", min: .5, ticks: [.5, .6, .7, .8, .9, 1], scope: "the selection's share", few: (d) => d.n2 < 20 });
  return <Card out={out} span={7} onMore={() => setOpen((o) => !o)} controls={
    <div className="ovx-tabs" role="group" aria-label="Held by">{HELD.map(([k, l]) => <button key={k} type="button" aria-pressed={tab === k} onClick={() => setTab(k)}>{l}</button>)}</div>} />;
}
export function ExplorePregnancyPage() {
  return (
    <Frame title="Pregnancy analysis" info="The first check, the second check, and what is held between them, under the filters.">
      {(x) => {
        const t = x.total, [p] = wilson(t.k, t.n), [p2] = wilson(t.k2, t.n2);
        return <>
          <Kpis items={[
            { label: "Pregnant at first check", value: pct(p, 1), small: ci(t.k, t.n), sub: `${fmt(t.k)} of ${fmt(t.n)} with a result${few(t.n)}`, tip: "Pregnant ÷ transfers with a first-check result.", icon: TrendingUp, tone: "red" },
            { label: "Held to the second check", value: pct(p2, 1), small: ci(t.k2, t.n2), sub: `${fmt(t.k2)} of ${fmt(t.n2)} re-checked pregnancies${few(t.n2)}`, tip: "Of the first-check pregnancies with a second-check result, the share still pregnant.", icon: ShieldCheck, tone: "blue" },
            { label: "Lost between the checks", value: fmt(t.n2 - t.k2), sub: `${pct((t.n2 - t.k2) / t.n2, 1)} of the re-checked pregnancies`, tip: "Pregnant at the first check, not pregnant at the second.", icon: ArrowDownRight, tone: "yellow" },
            { label: "Awaiting a result", value: fmt(t.wait), sub: `first check · ${fmt(t.wait2)} more await the second`, tip: "Left out of every rate; never counted as not pregnant.", icon: Hourglass, tone: "yellow" },
          ]} />
          <TrendCard x={x} />
          <Card out={drawFlow(x)} span={5} />
          <HeldCard x={x} />
          <Card out={drawHeldByQuarter(x)} span={5} />
          <Card out={drawBio(x)} span={7} />
          <Card out={drawTiming(x, true)} span={12} />
        </>;
      }}
    </Frame>
  );
}

/* ---------- Farms ---------- */
export function ExploreFarmsPage() {
  return (
    <Frame title="Farm comparison" info="Farms and clients by name: each one's first-check rate with its 95% interval, what each farm sends, and each farm quarter by quarter.">
      {(x) => {
        const prog = x.total.k / x.total.n, q = farmQuarters(x);
        return <>
          <ExpandableForest span={7} out={(open) => forestCard({ W: 700, L: 190, R: 172, cut: 26, open, rows: 14, title: "Pregnancy at the first check, by farm", info: "Each farm's first-check rate with its 95% interval, the farm as recorded on each transfer. Sorted by number of results, never by rate.", groups: groupsOf(x.groups.farm), prog, unrec: unrecorded(x.groups.farm), unrecWhat: "farm recorded" })} />
          <Card out={drawFarmVolume(x)} span={5} />
          <ExpandableForest span={12} out={(open) => forestCard({ W: 1400, L: 300, R: 200, cut: 40, rowH: 30, open, rows: 12, title: "Pregnancy at the first check, by client", info: "Each client's first-check rate with its 95% interval. Transfers with no client recorded are not a client: they are counted in the (i) and left out of the chart.", groups: groupsOf(x.groups.client), prog, unrec: unrecorded(x.groups.client), unrecWhat: "client recorded" })} />
          <Card out={multiples({ title: "Each farm, quarter by quarter", info: "The eight farms with the most results. Read each panel against its own dashed line, the whole selection's rate. A point is coloured only when its whole interval sits off that line. Quarters with fewer than 5 results are left out.",
            take: q.take, groups: q.farms, periods: q.periods, prog: q.prog, unit: "quarters", tick: (p) => p.slice(2).replace("-", " ") })} span={12} />
        </>;
      }}
    </Frame>
  );
}

/* ---------- Technicians ---------- */
function TechCards({ x, rows }: { x: Explore; rows: TechAnswer["rows"] }) {
  const [g, setG] = useState<"month" | "quarter">("month");
  const { card, cards } = techCards(x, rows, g);
  return (
    <Card out={card} span={12} controls={<Seg label="Show by" value={g} onChange={setG} options={[["month", "Monthly"], ["quarter", "Quarterly"]]} />}>
      <div className="ovx-tcards">
        {cards.length ? cards.map((c) => (
          <div key={c.name} className="tcard">
            <div className="tch"><b>{c.name}</b>
              {c.badge === "none" ? <span className="tbadge">not compared</span> : c.badge === "same" ? <span className="tbadge">no clear difference</span> : <span className="tbadge on" style={{ background: TC[c.badge] }}>worth reviewing</span>}
            </div>
            <div className="tcn"><span className="tbig tnum">{pct(c.rate, 1)}</span><span>{fmt(c.k)} of {fmt(c.n)} · {fmt(c.N)} transfers</span></div>
            <div dangerouslySetInnerHTML={{ __html: c.svg }} />
          </div>
        )) : <p>No technician has 20 results under these filters.</p>}
      </div>
    </Card>
  );
}
export function ExploreTechniciansPage() {
  const tech = useGet<TechAnswer>("/research/technicians");
  const txp = useGet<TxpAnswer>("/research/technician-protocol");
  return (
    <Frame title="Technicians" info="Each technician's results, against what their own cases predict and month by month. Never better or worse: a clear difference is worth reviewing, a reason to look and never a verdict on anyone.">
      {(x) => {
        const rows = (tech.data?.rows ?? []).slice().sort((a, b) => b.n - a.n), ab = rows.filter((r) => tv(r) === "above"), be = rows.filter((r) => tv(r) === "below");
        const t = x.total, tp = txp.data;
        return <>
          <Kpis items={[
            { label: "Technicians compared", value: tech.data ? String(rows.length) : "—", sub: tech.data ? `${tech.data.hidden_below_minimum} left out with under ${tech.data.minimum} results` : "loading", tip: "Technicians with enough first-check results for the server's comparison (whole programme).", icon: Users, tone: "blue" },
            { label: "Rate under the filters", value: pct(t.k / t.n, 1), sub: `${fmt(t.k)} of ${fmt(t.n)} with a result`, tip: "Pregnant at the first check ÷ transfers with a result, under the filters above.", icon: TrendingUp, tone: "red" },
            { label: "Higher than their cases predict", value: String(ab.length), sub: ab.map((r) => r.technician).join(", ") || "none", tip: "Whole programme. Worth reviewing: a reason to look, not a verdict.", icon: ArrowUpRight, tone: "blue" },
            { label: "Lower than their cases predict", value: String(be.length), sub: be.map((r) => r.technician).join(", ") || "none", tip: "Whole programme. Worth reviewing: a reason to look, not a verdict.", icon: ArrowDownRight, tone: "blue" },
            { label: "Protocol depends on who?", value: tp?.available && tp.p_value != null ? (tp.p_value < 0.05 ? "Yes" : "No clear sign") : "—", sub: tp?.available && tp.p_value != null ? `p = ${tp.p_value}` : tp?.reason ?? "", tip: "Tested where every technician and protocol pair has enough results (whole programme).", icon: GitCompare, tone: "yellow" },
          ]} />
          {tech.error ? <ErrorState message={tech.error} compact /> : rows.length ? <>
            <Card out={drawTechDiff(rows)} span={7} />
            <Card out={drawTechArrows(rows, tech.data!.programme_pct)} span={5} />
          </> : null}
          <TechCards x={x} rows={rows} />
          <Card out={drawTechProtocol(x, tp ?? null)} span={8} />
          <Card out={drawShare(x)} span={4} />
        </>;
      }}
    </Frame>
  );
}

/* ---------- Laboratory ---------- */
function DonorsCard({ donors }: { donors: DonorLab[] }) {
  const [text, setText] = useState("");
  const d = useMemo(() => drawDonorsLab(donors, text), [donors, text]);
  return (
    <Card out={{ ...d.card, html: "" }} span={12}>
      <div className="ovx-donors">
        <div dangerouslySetInnerHTML={{ __html: d.card.html }} />
        <div>
          <label className="sr-only" htmlFor="ovx-dfind">Find a donor by tag</label>
          <input id="ovx-dfind" className="ovx-find" placeholder="Find a donor by tag" value={text} onChange={(e) => setText(e.target.value)} />
          <table className="ovx-mini">
            <thead><tr><th>Donor</th><th className="r">Sessions</th><th className="r">Oocytes</th><th className="r">Per session</th></tr></thead>
            <tbody>{d.rows.map((r) => <tr key={r.donor_id}><td>{r.tag}</td><td className="r">{r.with_count}{r.pooled ? <span className="small"> ({r.pooled} pooled)</span> : null}</td><td className="r">{fmt(r.oocytes)}</td><td className="r"><b>{r.per.toFixed(1)}</b></td></tr>)}</tbody>
          </table>
          <div className="ovx-note">{text ? `${d.rows.length} found` : "The 12 donors with the most sessions"} · {fmt(d.total)} in all</div>
        </div>
      </div>
    </Card>
  );
}
export function ExploreLabPage() {
  const labAll = useGet<{ donors: DonorLab[] }>("/analytics/laboratory");
  const trends = useGet<{ batches?: { rows: Batch[] } }>("/research/trends");
  return (
    <Frame lab title="Laboratory analysis" info="OPU sessions and IVF batches: oocytes, maturation, cleavage and blastocysts. Oocytes of one session are not independent, so a laboratory rate's interval counts each OPU session as one unit.">
      {(x, filters) => {
        const L = x.laboratory, iv = (r: typeof L.bl) => r.lo != null ? ` · 95%: ${pct(r.lo)}–${pct(r.hi)}` : "";
        const from = filters.date_from ?? "2000-01-01", to = filters.date_to ?? "2999-12-31";
        return <>
          <Kpis items={[
            { label: "OPU sessions", value: fmt(L.opu_sessions), sub: `${fmt(L.with_oocyte_count)} record their oocytes`, tip: "OPU sessions under the filters.", icon: Dna, tone: "blue" },
            { label: "IVF batches", value: fmt(L.ivf_batches), sub: "made from these sessions", tip: "IVF batches of these OPU sessions.", icon: FlaskConical, tone: "green" },
            { label: "Oocytes per session", value: L.with_oocyte_count ? (L.oocytes / L.with_oocyte_count).toFixed(1) : "—", sub: L.oocytes_median != null ? `median ${L.oocytes_median} · ${fmt(L.oocytes)} oocytes` : "— (no data)", tip: "Oocytes recovered ÷ sessions that record a count.", icon: Egg, tone: "blue" },
            { label: "Matured", value: pct(L.mat.p, 1), sub: L.mat.n ? `${fmt(L.mat.k)} of ${fmt(L.mat.n)} put to IVF${iv(L.mat)}` : "— (no data)", tip: "Mature ÷ oocytes put to IVF, over sessions recording both. Interval: each session counted as one unit.", icon: Microscope, tone: "green" },
            { label: "Cleaved", value: pct(L.clv.p, 1), sub: L.clv.n ? `${fmt(L.clv.k)} of ${fmt(L.clv.n)} put to IVF${iv(L.clv)}` : "— (no data)", tip: "Cleaved ÷ oocytes put to IVF, over sessions recording both.", icon: Layers, tone: "yellow" },
            { label: "Blastocysts", value: pct(L.bl.p, 1), sub: L.bl.n ? `${fmt(L.bl.k)} of ${fmt(L.bl.n)} put to IVF${iv(L.bl)}` : "— (no data)", tip: "Blastocysts ÷ oocytes put to IVF, over sessions recording both.", icon: FlaskConical, tone: "red" },
          ]} />
          <Card out={drawLabStages(L)} span={12} />
          <Card out={drawLabMonths(L.by_month, L.filters_applied)} span={12} />
          <Card out={drawMedia(L)} span={6} />
          {trends.data?.batches ? <Card out={drawBatches(trends.data.batches.rows, from, to)} span={6} /> : <section className="ovx-card c6">{trends.error ? <ErrorState message={trends.error} compact /> : <Working label="Reading the IVF batches" />}</section>}
          {labAll.data ? <DonorsCard donors={labAll.data.donors} /> : null}
        </>;
      }}
    </Frame>
  );
}
