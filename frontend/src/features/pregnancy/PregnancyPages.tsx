import { useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ChevronLeft, ChevronRight, Stethoscope } from "lucide-react";
import { DataTable } from "@/components/common/DataTable";
import { EmbryoLink, EntityLink } from "@/components/common/EntityLink";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { PregnancySummary } from "@/components/common/PregnancySummary";
import { ErrorState, LoadingSkeleton } from "@/components/common/states";
import { PregnancyBadge, StatusBadge, type Tone } from "@/components/common/StatusBadge";
import { Timeline } from "@/components/common/Timeline";
import { useAuth } from "@/contexts/auth";
import { useWorkspace } from "@/contexts/WorkspaceContext";
import { paths } from "@/lib/entityPaths";
import { fmtDate, inDateRange, todayIso } from "@/lib/format";
import { readPregnancy, type PregnancyStatus } from "@/lib/pregnancy";
import { checkDue, PC_DUE_WINDOW, type DueState } from "@/lib/pregnancyDue";
import { getPermissions } from "@/lib/roleRoutes";
import { useAllTransfers, useRecord } from "@/lib/resources";
import type { ETTransferDetail, TransferOutcomeChain } from "@/lib/types";
import { cn } from "@/lib/utils";
import { buildCheckRows, checkColumns } from "./checks";
import { etLabel } from "@/lib/etNumber";

type Filter = "all" | "due" | "overdue" | "not_yet" | PregnancyStatus;

const FILTERS: Array<{ key: Filter; label: string }> = [
  { key: "all", label: "All" },
  { key: "due", label: "Due" },
  { key: "overdue", label: "Overdue" },
  { key: "not_yet", label: "Not yet due" },
  { key: "no_result", label: "No result yet" },
  { key: "review", label: "Needs review" },
  { key: "pregnant", label: "Pregnant" },
  { key: "not_pregnant", label: "Not pregnant" },
  { key: "lost", label: "Pregnancy lost" },
];

const DUE_TONE: Record<DueState, Tone> = { overdue: "danger", due: "warning", not_yet: "info", has_result: "neutral", undated: "neutral", lost_to_follow_up: "neutral" };

function matches(t: ETTransferDetail, f: Filter): boolean {
  if (f === "all") return true;
  if (f === "due" || f === "overdue" || f === "not_yet") return checkDue(t).state === f;
  return readPregnancy(t.pc1_result).status === f;
}

function useScopedTransfers() {
  const { farm, dateFrom, dateTo } = useWorkspace();
  const q = useAllTransfers();
  const rows = useMemo(
    () => (q.data ?? []).filter((t) => (!farm || t.farm_location === farm) && inDateRange(t.et_date, dateFrom, dateTo)),
    [q.data, farm, dateFrom, dateTo]
  );
  return { q, rows, loading: q.loading && !q.data };
}

export function PregnancyWorklistPage() {
  const { q, rows, loading } = useScopedTransfers();
  const [params, setParams] = useSearchParams();
  const filter = (FILTERS.find((f) => f.key === params.get("status"))?.key ?? "all") as Filter;
  const counts = useMemo(() => Object.fromEntries(FILTERS.map((f) => [f.key, rows.filter((t) => matches(t, f.key)).length])), [rows]);
  const shown = useMemo(() => rows.filter((t) => matches(t, filter)), [rows, filter]);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Clinical"
        title="Pregnancy Monitoring"
        description={`Transfers by first-check status. A check is due ${PC_DUE_WINDOW.due}–${PC_DUE_WINDOW.overdue} days after transfer and overdue after ${PC_DUE_WINDOW.overdue} with no result, the same window the dashboard counts. "Open" in the source data means not pregnant and is shown as such.`}
        scope={{ farm: true, dates: true }}
      />
      <Panel>{loading ? <LoadingSkeleton rows={2} /> : <PregnancySummary results={rows.map((t) => t.pc1_result)} />}</Panel>
      <Panel>
        <DataTable
          caption="Pregnancy worklist"
          rows={loading ? undefined : shown}
          loading={loading}
          error={q.error}
          onRetry={q.reload}
          rowKey={(t) => t.transfer_id}
          rowHref={(t) => paths.pregnancy(t.transfer_id)}
          exportName={`ovulite-pregnancy-${filter}`}
          initialSort={{ key: "et_date", dir: "desc" }}
          emptyTitle="No transfers match"
          toolbar={
            <div className="flex flex-wrap gap-1" role="group" aria-label="Filter by status">
              {FILTERS.map((f) => (
                <button
                  key={f.key}
                  type="button"
                  aria-pressed={filter === f.key}
                  onClick={() =>
                    setParams((p) => {
                      const n = new URLSearchParams(p);
                      if (f.key === "all") n.delete("status");
                      else n.set("status", f.key);
                      return n;
                    }, { replace: true })
                  }
                  className={cn(
                    "h-9 rounded-xl border px-2.5 text-xs font-medium",
                    filter === f.key ? "border-[#2E3645] bg-[#2E3645] text-[#EAF1F1]" : "border-[var(--border)] bg-white hover:bg-black/[0.03]"
                  )}
                >
                  {f.label} {!loading && <span className="opacity-80">({(counts[f.key] ?? 0).toLocaleString("en-GB")})</span>}
                </button>
              ))}
            </div>
          }
          columns={[
            { key: "transfer", header: "ET", value: (t) => t.et_number, cell: (t) => <EntityLink to={paths.transfer(t.transfer_id)}>{etLabel(t)}</EntityLink> },
            { key: "et_date", header: "ET date", value: (t) => t.et_date, cell: (t) => fmtDate(t.et_date) },
            {
              key: "due",
              header: "Check status",
              value: (t) => checkDue(t).label,
              cell: (t) => {
                const d = checkDue(t);
                return d.state === "has_result" ? null : <StatusBadge tone={DUE_TONE[d.state]}>{d.label}</StatusBadge>;
              },
            },
            { key: "days", header: "Days since ET", align: "right", value: (t) => checkDue(t).days },
            { key: "recipient", header: "Recipient", value: (t) => t.recipient_tag, cell: (t) => <EntityLink mono to={t.recipient_id ? paths.recipient(t.recipient_id) : null}>{t.recipient_tag}</EntityLink> },
            { key: "farm", header: "Farm", value: (t) => t.farm_location },
            { key: "pc1", header: "PC1", value: (t) => readPregnancy(t.pc1_result).label, cell: (t) => <PregnancyBadge value={t.pc1_result} /> },
            { key: "pc1_date", header: "PC1 date", value: (t) => t.pc1_date ?? null, cell: (t) => (t.pc1_date ? fmtDate(t.pc1_date) : null) },
            { key: "pc2", header: "PC2", value: (t) => (t.pc2_result ? readPregnancy(t.pc2_result).label : null), cell: (t) => (t.pc2_result ? <PregnancyBadge value={t.pc2_result} /> : null) },
            { key: "tech", header: "ET technician", value: (t) => t.technician_name, hidden: true },
          ]}
        />
      </Panel>
    </div>
  );
}

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

function addDays(iso: string, days: number): string {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + days));
  return dt.toISOString().slice(0, 10);
}

/**
 * A month of pregnancy-check dates: checks recorded on a day, and transfers
 * with no result whose due window opens that day (ET date + 30). Due-from
 * dates are computed, not booked appointments, and are labelled that way.
 */
export function PregnancyCalendarPage() {
  const { q, rows, loading } = useScopedTransfers();
  const today = todayIso();
  const [cursor, setCursor] = useState(() => today.slice(0, 7));
  const [picked, setPicked] = useState<string | null>(null);

  const byDay = useMemo(() => {
    const m = new Map<string, { done: ETTransferDetail[]; dueFrom: ETTransferDetail[] }>();
    const at = (d: string) => {
      const e = m.get(d) ?? { done: [], dueFrom: [] };
      m.set(d, e);
      return e;
    };
    for (const t of rows) {
      if (t.pc1_date) at(t.pc1_date.slice(0, 10)).done.push(t);
      if (readPregnancy(t.pc1_result).status === "no_result" && t.et_date) at(addDays(t.et_date, PC_DUE_WINDOW.due)).dueFrom.push(t);
    }
    return m;
  }, [rows]);

  const [y, mo] = cursor.split("-").map(Number);
  const first = new Date(Date.UTC(y, mo - 1, 1));
  const lead = (first.getUTCDay() + 6) % 7;
  const daysInMonth = new Date(Date.UTC(y, mo, 0)).getUTCDate();
  const cells = Array.from({ length: Math.ceil((lead + daysInMonth) / 7) * 7 }, (_, i) => {
    const day = i - lead + 1;
    return day >= 1 && day <= daysInMonth ? `${cursor}-${String(day).padStart(2, "0")}` : null;
  });
  const shift = (n: number) => {
    const d = new Date(Date.UTC(y, mo - 1 + n, 1));
    setCursor(d.toISOString().slice(0, 7));
    setPicked(null);
  };
  const pickedRows = picked ? byDay.get(picked) : undefined;
  const monthHasEvents = [...byDay.keys()].some((d) => d.startsWith(cursor));
  const latestMonth = useMemo(() => {
    const months = [...byDay.keys()].filter((d) => d <= today).sort();
    return months.length ? months[months.length - 1].slice(0, 7) : null;
  }, [byDay, today]);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Pregnancy monitoring"
        title="Check calendar"
        description={`Recorded first checks, and the day each unchecked transfer's check window opens (transfer date + ${PC_DUE_WINDOW.due} days). Window dates are computed from the transfer date; they are not booked appointments.`}
        scope={{ farm: true, dates: true }}
      />
      <Panel
        title={`${MONTHS[mo - 1]} ${y}`}
        actions={
          <div className="flex items-center gap-1">
            <button type="button" onClick={() => shift(-1)} aria-label="Previous month" className="rounded-lg border border-[var(--border)] bg-white p-1.5"><ChevronLeft className="h-4 w-4" aria-hidden /></button>
            <button type="button" onClick={() => { setCursor(today.slice(0, 7)); setPicked(null); }} className="rounded-lg border border-[var(--border)] bg-white px-2.5 py-1 text-xs font-medium">Today</button>
            <button type="button" onClick={() => shift(1)} aria-label="Next month" className="rounded-lg border border-[var(--border)] bg-white p-1.5"><ChevronRight className="h-4 w-4" aria-hidden /></button>
          </div>
        }
      >
        {q.error ? (
          <ErrorState compact message={q.error} onRetry={q.reload} />
        ) : loading ? (
          <LoadingSkeleton rows={5} />
        ) : (
          <>
            {!monthHasEvents && latestMonth && latestMonth !== cursor && (
              <p className="mb-3 text-sm text-[#3F4758]">
                Nothing in this month.{" "}
                <button type="button" onClick={() => { setCursor(latestMonth); setPicked(null); }} className="font-medium text-[var(--foreground)] underline underline-offset-4">
                  Go to the latest month with checks ({MONTHS[Number(latestMonth.slice(5)) - 1]} {latestMonth.slice(0, 4)})
                </button>
              </p>
            )}
            <div className="mb-3 flex flex-wrap gap-4 text-xs text-[#3F4758]">
              <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm bg-[#4f5aa8]" aria-hidden /> First check recorded</span>
              <span className="inline-flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm border border-dashed border-[#7d86a8] bg-white" aria-hidden /> Check window opens (no result yet)</span>
            </div>
            <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-semibold uppercase tracking-[0.06em] text-[#3F4758]">
              {WEEKDAYS.map((d) => <div key={d} className="py-1">{d}</div>)}
            </div>
            <div className="grid grid-cols-7 gap-1">
              {cells.map((d, i) => {
                if (!d) return <div key={i} />;
                const e = byDay.get(d);
                const isToday = d === today;
                return (
                  <button
                    key={d}
                    type="button"
                    onClick={() => setPicked(d)}
                    aria-pressed={picked === d}
                    aria-label={`${fmtDate(d)}: ${e?.done.length ?? 0} checks recorded, ${e?.dueFrom.length ?? 0} windows opening`}
                    className={cn(
                      "flex min-h-[4.25rem] flex-col items-start rounded-xl border p-1.5 text-left text-xs transition hover:bg-[#F4F7F9]",
                      picked === d ? "border-[#2E3645]" : "border-[var(--border)] bg-white",
                      isToday && "ring-2 ring-[#35748a]"
                    )}
                  >
                    <span className="font-semibold text-[var(--foreground)]">{Number(d.slice(8))}</span>
                    {e?.done.length ? <span className="mt-auto rounded-md bg-[#4f5aa8] px-1.5 text-[10px] font-semibold text-white">{e.done.length} checked</span> : null}
                    {e?.dueFrom.length ? <span className="mt-0.5 rounded-md border border-dashed border-[#7d86a8] px-1.5 text-[10px] font-semibold text-[#4f5670]">{e.dueFrom.length} due from</span> : null}
                  </button>
                );
              })}
            </div>
          </>
        )}
      </Panel>
      {picked && (
        <Panel title={fmtDate(picked)}>
          <DataTable
            caption={`Pregnancy checks on ${picked}`}
            rows={[...(pickedRows?.done ?? []).map((t) => ({ t, kind: "Checked" })), ...(pickedRows?.dueFrom ?? []).map((t) => ({ t, kind: "Window opens" }))]}
            rowKey={(x) => `${x.kind}-${x.t.transfer_id}`}
            rowHref={(x) => paths.pregnancy(x.t.transfer_id)}
            searchable={false}
            emptyTitle="Nothing on this day"
            columns={[
              { key: "kind", header: "", value: (x) => x.kind },
              { key: "transfer", header: "ET", value: (x) => x.t.et_number, cell: (x) => <EntityLink to={paths.transfer(x.t.transfer_id)}>{etLabel(x.t)}</EntityLink> },
              { key: "et", header: "ET date", value: (x) => x.t.et_date, cell: (x) => fmtDate(x.t.et_date) },
              { key: "recipient", header: "Recipient", value: (x) => x.t.recipient_tag },
              { key: "farm", header: "Farm", value: (x) => x.t.farm_location },
              { key: "pc1", header: "PC1", value: (x) => readPregnancy(x.t.pc1_result).label, cell: (x) => <PregnancyBadge value={x.t.pc1_result} /> },
            ]}
          />
        </Panel>
      )}
    </div>
  );
}

/** One transfer's pregnancy history: every check in order, interpreted and as recorded. */
export function PregnancyDetailPage() {
  const { transferId } = useParams();
  const id = Number(transferId);
  const valid = Number.isInteger(id) && id > 0;
  const { user } = useAuth();
  const canWrite = getPermissions(user?.role).canEnterETData;
  const transfer = useRecord<ETTransferDetail>(valid ? `transfer:${id}` : null, valid ? `/transfers/${id}` : null);
  const chain = useRecord<TransferOutcomeChain>(valid ? `outcome-chain:${id}` : null, valid ? `/vet/transfers/${id}/outcome-chain` : null);
  const rows = useMemo(() => (transfer.data ? buildCheckRows(transfer.data, chain.data?.checks) : []), [transfer.data, chain.data]);

  if (!valid) return <ErrorState title="This is not a transfer address" />;
  if (transfer.error)
    return (
      <ErrorState
        title="This transfer's record could not be loaded"
        message={`${transfer.error} The case view may still show it.`}
        onRetry={transfer.reload}
      />
    );
  if (!transfer.data) return <div className="dash-card"><LoadingSkeleton rows={8} label="Loading" /></div>;
  const t = transfer.data;
  const due = checkDue(t);

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Pregnancy follow-up"
        title={<>{etLabel(t)} · <span className="font-mono">{t.recipient_tag ?? "recipient not recorded"}</span></>}
        description={`Transferred ${fmtDate(t.et_date)}${due.days != null ? `, ${due.days} days ago` : ""}${t.farm_location ? ` · ${t.farm_location}` : ""}`}
        actions={
          <>
            <PregnancyBadge value={t.pc1_result} />
            {due.state !== "has_result" && <StatusBadge tone={DUE_TONE[due.state]}>{due.label}</StatusBadge>}
            {canWrite && (
              <Link to={`/pregnancy/diagnosis?transfer=${t.transfer_id}`} className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-[#2E3645] px-3 text-xs font-medium text-[#EAF1F1]">
                <Stethoscope className="h-3.5 w-3.5" aria-hidden /> Record a check
              </Link>
            )}
          </>
        }
      />
      <div className="grid gap-5 xl:grid-cols-[2fr_3fr]">
        <Panel title="Timeline">
          <Timeline
            items={[
              { id: "et", date: t.et_date, title: "Embryo transferred", detail: [t.donor_tag && `Donor ${t.donor_tag}`, t.sire_name && `Sire ${t.sire_name}`, t.technician_name].filter(Boolean).join(" · ") || undefined, href: paths.transfer(t.transfer_id), tone: "neutral" },
              ...rows.map((r) => {
                const s = readPregnancy(r.result).status;
                const tone: Tone = s === "pregnant" ? "positive" : s === "not_pregnant" ? "negative" : s === "lost" ? "danger" : s === "review" ? "warning" : "pending";
                return { id: r.key, date: r.date, title: r.label, aside: <PregnancyBadge value={r.result} />, detail: [r.daysAfterEt != null ? `${r.daysAfterEt} days after transfer` : null, r.method, r.technician, r.notes].filter(Boolean).join(" · ") || undefined, tone };
              }),
              ...(chain.data?.calving ? [{ id: "calving", date: chain.data.calving.calving_date, title: `Calving: ${chain.data.calving.outcome}`, detail: chain.data.calving.calving_date ? undefined : `Date not recorded${chain.data.calving.recorded_as ? `: written "${chain.data.calving.recorded_as}"` : ""}`, tone: (chain.data.calving.outcome === "Live Birth" ? "positive" : "danger") as Tone }] : []),
            ]}
          />
        </Panel>
        <div className="space-y-5">
          <Panel title="Every check" description="Interpreted status beside the value as recorded. Later results never replace earlier ones.">
            <DataTable caption="Pregnancy checks" rows={rows} loading={chain.loading && !chain.data} columns={checkColumns(["transfer"])} rowKey={(r) => r.key} searchable={false} initialSort={{ key: "date", dir: "asc" }} />
          </Panel>
          <Panel title="Transfer">
            <DetailList
              items={[
                { label: "Recipient", value: <EntityLink mono to={t.recipient_id ? paths.recipient(t.recipient_id) : null}>{t.recipient_tag}</EntityLink> },
                { label: "Embryo", value: t.embryo_id ? <EmbryoLink id={t.embryo_id}>#{t.embryo_id}</EmbryoLink> : null },
                { label: "Fresh or frozen", value: t.fresh_or_frozen },
                { label: "Fetal sexing", value: t.fetal_sexing },
                { label: "Overall status (API)", value: chain.data?.current_status },
              ]}
            />
          </Panel>
        </div>
      </div>
    </div>
  );
}
