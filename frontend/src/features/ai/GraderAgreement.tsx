import { useState } from "react";
import api from "@/lib/api";
import { Panel } from "@/components/common/Panel";
import { EntityLink } from "@/components/common/EntityLink";
import { useAuth } from "@/contexts/auth";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { getPermissions } from "@/lib/roleRoutes";
import { apiErrorMessage, useApiQuery } from "@/lib/useApiQuery";

interface Figures { compared: number; agreed: number; rate: number | null; low: number | null; high: number | null }
interface Agreement { overall: Figures; months: (Figures & { month: string })[]; left_out: number; note: string }
interface Disagreement { flag_id: number; embryo_id: number; detail: string; status: "Open" | "Answered" | "Closed"; created_at: string; answer: string | null; action_taken: string | null }
const pct = (v: number | null) => (v == null ? "—" : `${(v * 100).toFixed(0)}%`);
const said = (f: Figures) => (f.compared === 0 ? "nothing to compare yet" : `${f.agreed} of ${f.compared} (${pct(f.rate)}, 95% ${pct(f.low)} to ${pct(f.high)})`);

/** SRS FR6.18 (Phase 7g): how often the grader and the embryologist agree, over time, and the embryos flagged for review. */
export function GraderAgreement({ reloadKey }: { reloadKey: number }) {
  const { user } = useAuth();
  const labWrite = getPermissions(user?.role).canEnterLabData;
  const rate = useApiQuery<Agreement>(`grade:agreement:${reloadKey}`, (signal) => api.get<Agreement>("/grade/agreement", { signal }).then((r) => r.data));
  const flags = useApiQuery<Disagreement[]>(`grade:disagreements:${reloadKey}`, (signal) => api.get<Disagreement[]>("/grade/disagreements", { signal }).then((r) => r.data));
  return (
    <Panel title="The grader beside the embryologist" description="Both grades are kept; neither replaces the other. An embryo is flagged when the two differ, or may differ, by two grades (SRS FR6.18).">
      <div className="space-y-3 text-sm text-[#2E3645]" data-grader-agreement>
        {(rate.error ?? flags.error) && <p role="alert" className="text-[#9d3730]">{rate.error ?? flags.error}</p>}
        {rate.data && (
          <>
            <p>Agreement in all: <span className="font-semibold">{said(rate.data.overall)}</span>{rate.data.left_out ? `; ${rate.data.left_out} answers left out` : ""}.</p>
            {rate.data.months.length > 0 && (
              <ul className="list-disc pl-5 text-xs text-[#3F4758]">{rate.data.months.map((m) => <li key={m.month}>{m.month}: {said(m)}</li>)}</ul>
            )}
            <p className="text-xs text-[#3F4758]">{rate.data.note}</p>
          </>
        )}
        <p className="font-semibold">Flagged for review</p>
        {(flags.data ?? []).length === 0 && <p className="text-xs text-[#3F4758]">No embryo is flagged.</p>}
        <ul className="space-y-2">{(flags.data ?? []).map((f) => <Flag key={f.flag_id} flag={f} canAnswer={labWrite} onDone={flags.reload} />)}</ul>
      </div>
    </Panel>
  );
}

function Flag({ flag: f, canAnswer, onDone }: { flag: Disagreement; canAnswer: boolean; onDone: () => void }) {
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState<string | null>(null);
  const send = async () => {
    setError(null);
    try {
      await api.post(`/grade/disagreements/${f.flag_id}/answer`, { answer });
      onDone();
    } catch (e) {
      setError(apiErrorMessage(e));
    }
  };
  return (
    <li className="rounded-lg border border-[var(--border)] p-3 text-xs" data-flag-status={f.status}>
      <p><EntityLink to={paths.embryo(f.embryo_id)}>Embryo {f.embryo_id}</EntityLink> · {f.status} · {fmtDate(f.created_at)}</p>
      <p className="mt-1 text-[#3F4758]">{f.detail}</p>
      {/* An administrator's answer closes the flag at once (DEC-170): the answer and the action taken are then the same words. */}
      {f.answer && <p className="mt-1">{f.status === "Closed" && f.action_taken === f.answer ? "Answered and closed" : "Answer"}: {f.answer}</p>}
      {f.action_taken && f.action_taken !== f.answer && <p className="mt-1">Closed: {f.action_taken}</p>}
      {f.status === "Open" && canAnswer && (
        <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (answer.trim().length >= 3) void send(); }}>
          <input aria-label={`Answer for embryo ${f.embryo_id}`} placeholder="What the laboratory decided" value={answer} maxLength={4000} onChange={(e) => setAnswer(e.target.value)}
            className="h-8 flex-1 rounded-lg border border-[var(--border)] bg-white px-2" />
          <button type="submit" disabled={answer.trim().length < 3} className="h-8 rounded-lg border border-[var(--border)] bg-white px-2 font-medium disabled:opacity-60">Answer</button>
        </form>
      )}
      {error && <p role="alert" className="mt-1 text-[#9d3730]">{error}</p>}
    </li>
  );
}
