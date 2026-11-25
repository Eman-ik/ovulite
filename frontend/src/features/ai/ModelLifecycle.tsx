import { useState } from "react";
import api from "@/lib/api";
import { DataTable, type Column } from "@/components/common/DataTable";
import { Panel } from "@/components/common/Panel";
import { StatusBadge } from "@/components/common/StatusBadge";
import { useAuth } from "@/contexts/auth";
import { confirmAction } from "@/lib/confirmAction";
import { fmtDate, fmtDateTime } from "@/lib/format";
import { getPermissions } from "@/lib/roleRoutes";
import { apiErrorMessage, useApiQuery } from "@/lib/useApiQuery";

/**
 * SRS FR5.14, FR5.15, FR5.23, FR5.24 (Phase 7g): how the model does on the cases it was used for, the requests the system
 * made to retrain it, and the versions with their review. Nothing here retrains or swaps a model by itself.
 */
interface Calibration { difference: number; low: number; high: number; clear: boolean; groups: { n: number; mean_estimate: number; observed: number; low: number; high: number }[] }
interface Figures { outcomes: number; pregnant: number; required: number; days: string; reason: string | null; mean_estimate: number | null;
  observed_rate: number | null; brier_score: number | null; roc_auc: number | null; pr_auc: number | null; calibration: Calibration | null }
interface Window { model: string; outcomes: number; recent: Figures; baseline: Figures; note: string }
interface Monitoring { windows: Window[]; drift: string; input_shift: { tested: { input: string; distance: number; p_value: number; recent: number; baseline: number }[];
  shifted: { input: string }[]; level: number | null; note: string }; training_rate: TrainingRate | null }
export interface TrainingRate { training_rate: number | null; training_n: number | null; programme_rate: number | null; programme_n: number; since: string | null;
  differs: boolean | null; statement: string }

const pct = (v: number | null) => (v == null ? "—" : `${(v * 100).toFixed(1)}%`);
const num = (v: number | null) => (v == null ? "—" : v.toFixed(3));
const ROWS: [string, (f: Figures) => string][] = [
  ["Outcomes", (f) => `${f.outcomes}${f.reason ? ` (${f.required} needed)` : `, ${f.pregnant} pregnant`}`],
  ["Mean estimate", (f) => pct(f.mean_estimate)],
  ["Observed rate", (f) => pct(f.observed_rate)],
  ["Brier score", (f) => num(f.brier_score)],
  ["ROC-AUC", (f) => num(f.roc_auc)],
  ["PR-AUC", (f) => num(f.pr_auc)],
  ["Observed minus estimated", (f) => (f.calibration ? `${(f.calibration.difference * 100).toFixed(1)} points (${(f.calibration.low * 100).toFixed(1)} to ${(f.calibration.high * 100).toFixed(1)}), ${f.calibration.clear ? "a clear difference" : "no clear difference"}` : "—")],
];

/** The training rate beside the programme's (FR5.24): the sentence, and the warning when they clearly differ. */
export function TrainingRateNote({ rate }: { rate: TrainingRate | null | undefined }) {
  if (!rate) return null;
  return (
    <p role={rate.differs ? "note" : undefined} data-training-rate={rate.differs === null ? "unknown" : rate.differs ? "differs" : "same"}
      className={rate.differs ? "rounded-lg border border-[#7a5a12]/40 bg-[#fbf3e0] p-3 text-sm text-[#5c440d]" : "text-sm text-[#3F4758]"}>
      {rate.statement}
    </p>
  );
}

export function MonitoringPanel() {
  const { user } = useAuth();
  const admin = getPermissions(user?.role).canManageUsers;
  const q = useApiQuery<Monitoring>("predict:monitoring", (signal) => api.get<Monitoring>("/predict/monitoring", { signal }).then((r) => r.data));
  const requests = useApiQuery<RetrainRequest[]>("predict:retrain", (signal) => api.get<RetrainRequest[]>("/predict/retrain-requests", { signal }).then((r) => r.data));
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const check = async () => {
    setError(null);
    try {
      const { data } = await api.post<{ message: string }>("/predict/retrain-requests/check");
      setMessage(data.message);
      requests.reload();
    } catch (e) {
      setError(apiErrorMessage(e));
    }
  };
  const d = q.data;
  return (
    <>
      <Panel title="Monitoring" description="The estimates marked used before their transfer, with the outcome as now recorded (SRS FR5.14, FR5.21).">
        {q.error && <p role="alert" className="text-sm text-[#9d3730]">{q.error}</p>}
        {d && (
          <div className="space-y-4" data-monitoring>
            <TrainingRateNote rate={d.training_rate} />
            {d.windows.length === 0 && <p className="text-sm text-[#3F4758]">No estimate that counts has an outcome yet, so there is nothing to measure.</p>}
            {d.windows.map((w) => (
              <div key={w.model} className="overflow-x-auto">
                <p className="text-sm font-semibold text-[#2E3645]">{w.model}</p>
                <table className="mt-1 w-full min-w-[34rem] text-sm">
                  <caption className="sr-only">Monitoring figures for {w.model}</caption>
                  <thead><tr className="text-left text-xs text-[#3F4758]"><th className="py-1 pr-3 font-medium">Figure</th><th className="py-1 pr-3 font-medium">{w.recent.days}</th><th className="py-1 font-medium">{w.baseline.days}</th></tr></thead>
                  <tbody>{ROWS.map(([label, value]) => (
                    <tr key={label} className="border-t border-[var(--border)]"><td className="py-1 pr-3">{label}</td><td className="py-1 pr-3">{value(w.recent)}</td><td className="py-1">{value(w.baseline)}</td></tr>
                  ))}</tbody>
                </table>
                {[w.recent, w.baseline].filter((f) => f.reason).map((f) => <p key={f.days} className="mt-1 text-xs text-[#5c440d]">{f.days}: {f.reason}</p>)}
                {[w.recent, w.baseline].filter((f) => f.calibration).map((f) => (
                  <details key={f.days} className="mt-1 text-xs text-[#3F4758]"><summary className="cursor-pointer">Calibration by group of estimates, {f.days}</summary>
                    <ul className="mt-1 list-disc pl-4">{f.calibration!.groups.map((g, i) => <li key={i}>{g.n} estimates around {pct(g.mean_estimate)}: {pct(g.observed)} pregnant (95% {pct(g.low)} to {pct(g.high)})</li>)}</ul></details>
                ))}
              </div>
            ))}
            <p className="text-xs text-[#3F4758]">{d.drift}</p>
            <p className="text-xs text-[#3F4758]">{d.input_shift.tested.length === 0 ? d.input_shift.note
              : `Inputs compared (Kolmogorov-Smirnov, p below ${d.input_shift.level}): ${d.input_shift.tested.map((t) => `${t.input} p ${t.p_value.toFixed(3)}`).join(", ")}. ${d.input_shift.shifted.length ? `Shifted: ${d.input_shift.shifted.map((s) => s.input).join(", ")}.` : "None shifted."}`}</p>
          </div>
        )}
      </Panel>
      <Panel title="Retrain requests" description="Made by the system when performance drifts, the inputs shift or the pregnancy rate clearly changed, with at least 20 new outcomes (SRS FR5.15). Nothing retrains by itself."
        actions={admin ? <button type="button" className="h-8 rounded-lg border border-[var(--border)] bg-white px-3 text-xs font-medium" onClick={() => void check()}>Check now</button> : undefined}>
        <div data-retrain-requests>
          {message && <p role="status" className="mb-2 text-sm text-[#2E3645]">{message}</p>}
          {(error ?? requests.error) && <p role="alert" className="mb-2 text-sm text-[#9d3730]">{error ?? requests.error}</p>}
          {(requests.data ?? []).length === 0 && <p className="text-sm text-[#3F4758]">No request has been made.</p>}
          <ul className="space-y-3">{(requests.data ?? []).map((r) => <Request key={r.request_id} request={r} admin={admin} onDone={requests.reload} />)}</ul>
        </div>
      </Panel>
    </>
  );
}

interface RetrainRequest { request_id: number; model: string; created_at: string; new_outcomes: number; evidence: { kind: string; measure: string; detail: string }[];
  status: "Open" | "Acknowledged"; acknowledged_by: string | null; acknowledged_at: string | null; acknowledgement: string | null }

function Request({ request: r, admin, onDone }: { request: RetrainRequest; admin: boolean; onDone: () => void }) {
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const acknowledge = async () => {
    setError(null);
    try {
      await api.post(`/predict/retrain-requests/${r.request_id}/acknowledge`, { note });
      onDone();
    } catch (e) {
      setError(apiErrorMessage(e));
    }
  };
  return (
    <li className="rounded-lg border border-[var(--border)] p-3 text-sm" data-request-status={r.status}>
      <p className="font-medium text-[#2E3645]">{r.model}, {fmtDateTime(r.created_at)}: {r.new_outcomes} new outcomes. <span className="font-normal">{r.status}</span></p>
      <ul className="mt-1 list-disc pl-5 text-xs text-[#3F4758]">{r.evidence.map((e, i) => <li key={i}>{e.measure}: {e.detail}</li>)}</ul>
      {r.status === "Acknowledged" && <p className="mt-1 text-xs text-[#3F4758]">Acknowledged by {r.acknowledged_by}, {fmtDateTime(r.acknowledged_at)}: {r.acknowledgement}</p>}
      {r.status === "Open" && admin && (
        <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (note.trim().length >= 5) void acknowledge(); }}>
          <input aria-label="What is decided" placeholder="What is decided about it" value={note} onChange={(e) => setNote(e.target.value)} maxLength={2000}
            className="h-9 flex-1 rounded-xl border border-[var(--border)] bg-white px-3 text-sm" />
          <button type="submit" disabled={note.trim().length < 5} className="h-9 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium disabled:opacity-60">Acknowledge</button>
        </form>
      )}
      {error && <p role="alert" className="mt-1 text-xs text-[#9d3730]">{error}</p>}
    </li>
  );
}

interface Version { model_version_id: number; kind: "pregnancy" | "embryo_grader"; version: string; sha256: string | null; status: "candidate" | "approved" | "serving" | "retired";
  trained_at: string | null; evaluation: { statement?: string }; registered_at: string; review: string | null; owner_approval: string | null; reviewed_by: string | null;
  reviewed_at: string | null; serving_since: string | null; served_by: string | null; serve_reason: string | null; retired_at: string | null }
interface Registry { versions: Version[]; pinned: string | null }
const KIND = { pregnancy: "Pregnancy estimate", embryo_grader: "Embryo grader" };
const TONE = { serving: "info", approved: "positive", candidate: "neutral", retired: "neutral" } as const;

/** The registry (SRS FR5.23): every installed version, its evaluation, its review, and which one serves. */
export function ModelRegistryPanel() {
  const { user } = useAuth();
  const admin = getPermissions(user?.role).canManageUsers;
  const q = useApiQuery<Registry>("predict:models", (signal) => api.get<Registry>("/predict/models", { signal }).then((r) => r.data));
  const columns: Column<Version>[] = [
    { key: "kind", header: "Model", value: (v) => KIND[v.kind] },
    { key: "version", header: "Version", value: (v) => v.version, cell: (v) => <span className="font-mono text-xs">{v.version}</span> },
    { key: "status", header: "Status", value: (v) => v.status, cell: (v) => <StatusBadge tone={TONE[v.status]}>{v.status}</StatusBadge> },
    { key: "evaluation", header: "Its recorded test", value: (v) => v.evaluation.statement ?? "", className: "whitespace-normal min-w-[16rem]", cell: (v) => <span className="text-xs">{v.evaluation.statement ?? "not recorded"}</span> },
    { key: "review", header: "Review", value: (v) => v.review ?? "", className: "whitespace-normal min-w-[12rem]",
      cell: (v) => <span className="text-xs">{v.review ? `${v.review}${v.reviewed_by ? ` (${v.reviewed_by}, ${fmtDate(v.reviewed_at)})` : ""}${v.owner_approval ? ` Owner: ${v.owner_approval}` : ""}` : "Not reviewed"}</span> },
    { key: "serving", header: "Serving since", value: (v) => v.serving_since ?? "", cell: (v) => (v.status === "serving" ? fmtDate(v.serving_since) : v.status === "retired" ? `Retired ${fmtDate(v.retired_at)}` : "—") },
    ...(admin ? [{ key: "act", header: "", inert: true, className: "whitespace-normal min-w-[14rem]", cell: (v: Version) => <Actions version={v} onDone={q.reload} /> } satisfies Column<Version>] : []),
  ];
  return (
    <Panel title="Model versions" description="A new version is a candidate and is never served because it is the newest. It is served only after its evaluation is reviewed and the owner approves; the one before can be restored (SRS FR5.23, BR5.15).">
      <div data-model-registry>
        {q.data?.pinned && <p role="note" className="mb-2 text-sm text-[#5c440d]">{q.data.pinned}.</p>}
        <DataTable caption="Model versions" rows={q.data?.versions} columns={columns} rowKey={(v) => v.model_version_id} loading={q.loading} error={q.error} onRetry={q.reload}
          searchable={false} pageSize={10} emptyTitle="No model is installed on this server" />
      </div>
    </Panel>
  );
}

function Actions({ version: v, onDone }: { version: Version; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [review, setReview] = useState("");
  const [owner, setOwner] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const send = async (path: string, body: Record<string, string>) => {
    setError(null);
    try {
      await api.post(`/predict/models/${v.model_version_id}/${path}`, body);
      setOpen(false);
      onDone();
    } catch (e) {
      setError(apiErrorMessage(e));
    }
  };
  const field = "h-8 w-full rounded-lg border border-[var(--border)] bg-white px-2 text-xs";
  const button = "h-8 rounded-lg border border-[var(--border)] bg-white px-2 text-xs font-medium disabled:opacity-60";
  if (v.status === "serving") return <span className="text-xs text-[#3F4758]">In use</span>;
  if (!open) return <button type="button" className={button} onClick={() => setOpen(true)}>{v.status === "candidate" ? "Review" : v.status === "retired" ? "Restore" : "Serve"}</button>;
  return (
    <div className="space-y-1">
      {v.status === "candidate" ? (
        <>
          <input aria-label="Review of its evaluation" placeholder="Review of its evaluation" value={review} onChange={(e) => setReview(e.target.value)} className={field} />
          <input aria-label="Owner's approval" placeholder="Owner's approval: who, when" value={owner} onChange={(e) => setOwner(e.target.value)} className={field} />
          <button type="button" className={button} disabled={review.trim().length < 20 || owner.trim().length < 5}
            onClick={() => { if (confirmAction(`Approve ${v.version}? It is not served until you serve it.`)) void send("approve", { review, owner_approval: owner }); }}>Approve</button>
        </>
      ) : (
        <>
          <input aria-label="Why it is served now" placeholder="Why it is served now" value={reason} onChange={(e) => setReason(e.target.value)} className={field} />
          <button type="button" className={button} disabled={reason.trim().length < 5}
            onClick={() => { if (confirmAction(`Serve ${v.version} from now on? The version in use is retired and can be restored.`)) void send("serve", { reason }); }}>{v.status === "retired" ? "Restore" : "Serve"}</button>
        </>
      )}
      <button type="button" className="ml-1 text-xs text-[#3F4758] underline" onClick={() => setOpen(false)}>Cancel</button>
      {error && <p role="alert" className="text-xs text-[#9d3730]">{error}</p>}
    </div>
  );
}
