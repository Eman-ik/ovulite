import { useMemo, useState } from "react";
import { Panel } from "@/components/common/Panel";
import { QcAlertState, type StaffMember } from "@/components/common/QcAlertState";
import { StatusBadge } from "@/components/common/StatusBadge";
import { howSure, qcFigure, qcTitle, usualRange, whereToLook } from "@/lib/qcWords";
import type { QCAlert } from "./QcAlertsTable";

const FIRST = 8;
type Shown = "answer" | "closed";

/** The findings one by one, in plain words, each with its answer beside it (owner, 25 November, DEC-149; SRS FR8.6). */
export function QcAlertCards({ alerts, canAct, staff, onChanged, stopped }: {
  alerts: QCAlert[]; canAct: boolean; staff: StaffMember[]; onChanged: () => void; stopped: boolean;
}) {
  const [shown, setShown] = useState<Shown>("answer");
  const [all, setAll] = useState(false);
  // One closed on this visit stays in sight with its answer; it moves to Closed the next time the page opens.
  const [closedNow, setClosedNow] = useState<string[]>([]);
  const toAnswer = alerts.filter((a) => a.status !== "Resolved");
  const list = useMemo(() => {
    const mine = alerts.filter((a) => (shown === "closed" ? a.status === "Resolved" : a.status !== "Resolved" || closedNow.includes(a.fingerprint ?? "")));
    return [...mine].sort((a, b) => (a.severity === b.severity ? 0 : a.severity === "critical" ? -1 : 1) || (b.period ?? "").localeCompare(a.period ?? ""));
  }, [alerts, shown, closedNow]);
  const view = all ? list : list.slice(0, FIRST);

  return (
    <Panel
      title="What needs an answer"
      description="Three steps: press I am looking at it, find out what happened, then Close it and write what you did. Your name, the date and your words are kept."
      actions={
        <div className="flex gap-1" role="group" aria-label="Which alerts">
          {([["answer", `To answer (${toAnswer.length})`], ["closed", `Closed (${alerts.length - toAnswer.length})`]] as [Shown, string][]).map(([key, label]) => (
            <button key={key} type="button" aria-pressed={shown === key} onClick={() => { setShown(key); setAll(false); }}
              className={`rounded-full px-3 py-1 text-xs font-semibold ${shown === key ? "bg-[#2E3645] text-[#EAF1F1]" : "bg-[#EEF3F6] text-[#3F4758]"}`}>
              {label}
            </button>
          ))}
        </div>
      }
    >
      <div className="divide-y divide-[var(--border)]" data-qc="answers">
        {view.map((a) => (
          <article key={a.fingerprint ?? `${a.entity_id}-${a.metric}-${a.period}`} className="grid gap-3 py-4 lg:grid-cols-[minmax(0,1fr)_16rem]">
            <div className="min-w-0 space-y-1.5">
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge tone={a.severity === "critical" ? "negative" : "warning"}>{a.severity === "critical" ? "Serious" : "Worth a look"}</StatusBadge>
                <h3 className="text-[15px] font-semibold text-[var(--foreground)]">{qcTitle(a)}</h3>
              </div>
              <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 text-sm">
                <dt className="text-[#3F4758]">What we see</dt>
                <dd>{qcFigure(a.metric_value, a.is_rate) ?? "—"}{usualRange(a) ? `; usually ${usualRange(a)}` : ""}{a.cases ? ` (${a.cases} cases)` : ""}</dd>
                <dt className="text-[#3F4758]">How sure</dt>
                <dd>{howSure(a)}</dd>
                <dt className="text-[#3F4758]">Where to look</dt>
                <dd>{whereToLook(a.metric)}</dd>
              </dl>
              {a.cautions.map((c) => <p key={c} className="text-xs text-[#5c440d]">{c}</p>)}
            </div>
            <QcAlertState alert={a} canAct={canAct} staff={staff} onChanged={() => { setClosedNow((x) => [...x, a.fingerprint ?? ""]); onChanged(); }} />
          </article>
        ))}
        {!list.length && (
          <p className="py-6 text-center text-sm text-[#3F4758]">
            {stopped ? "The run stopped, so no alert is raised. The reason is above." : shown === "closed" ? "No alert has been closed yet." : "Nothing needs an answer: no month lies outside its usual range."}
          </p>
        )}
      </div>
      {list.length > FIRST && (
        <button type="button" onClick={() => setAll(!all)} className="mt-3 text-sm font-semibold underline underline-offset-4">
          {all ? `Show the first ${FIRST}` : `Show all ${list.length}`}
        </button>
      )}
    </Panel>
  );
}
