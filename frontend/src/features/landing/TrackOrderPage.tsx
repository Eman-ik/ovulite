import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { SilkBackdrop } from "@/components/backdrop/SilkBackdrop";
import api from "@/lib/api";
import { apiErrorDetail } from "@/lib/useApiQuery";

/**
 * A client follows an order by its tracking ID, without signing in (DEC-191). POST /public/track answers the order's
 * stages per service, worked out from the records; it carries no name, animal, laboratory count or note.
 */

interface TrackedStage {
  key: string;
  label: string;
  state: "done" | "now" | "waiting" | "ended";
  completed_on: string | null;
  note: string | null;
  lines_done: number;
  lines: number;
  progress: string | null;  // the order's own count, "1 of 10" (DEC-204)
}

interface TrackedOrder {
  order_code: string | null;
  status: string;
  ended_on: string | null;
  order_date: string | null;
  tracks: { service: string; lines: number; stages: TrackedStage[] }[];
  pregnancies: { ordered: number | null; confirmed: number | null; pregnant_at_first_check: number | null; confirmed_at: string | null };
  last_updated: string | null;
}

const day = (iso: string | null) =>
  iso ? new Date(`${iso}T00:00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }) : "";

const STATE_WORD: Record<TrackedStage["state"], string> = {
  done: "Done",
  now: "In progress",
  waiting: "Coming up",
  ended: "Stopped",
};

const MARK: Record<TrackedStage["state"], string> = {
  done: "bg-[#2E3645] text-white",
  now: "bg-white text-[#2E3645] ring-2 ring-[#2E3645]",
  waiting: "bg-white/70 text-[#3F4758] ring-1 ring-[#94A9BE]",
  ended: "bg-white text-[#9d3730] ring-2 ring-[#9d3730]",
};

const MARK_TEXT: Record<TrackedStage["state"], string> = { done: "✓", now: "•", waiting: "", ended: "–" };

function codeFromHash(hash: string) {
  return decodeURIComponent(hash.replace(/^#/, "")).trim();
}

export default function TrackOrderPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const asked = codeFromHash(location.hash);
  const [code, setCode] = useState(asked);
  const [answer, setAnswer] = useState<{ code: string; order: TrackedOrder | null; error: string } | null>(null);

  useEffect(() => {
    if (!asked) return;
    let stale = false;
    api.post<TrackedOrder>("/public/track", { tracking_code: asked })
      .then(({ data }) => { if (!stale) setAnswer({ code: asked, order: data, error: "" }); })
      .catch((err: unknown) => {
        if (!stale) setAnswer({ code: asked, order: null, error: apiErrorDetail(err) ?? "The order could not be looked up. Try again in a minute." });
      });
    return () => { stale = true; };
  }, [asked]);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    const wanted = code.trim();
    if (wanted) navigate(`/track#${encodeURIComponent(wanted)}`);
  };

  const current = answer && answer.code === asked ? answer : null;
  const looking = Boolean(asked) && !current;

  return (
    <div className="relative isolate min-h-screen w-full overflow-hidden px-4 py-8">
      <SilkBackdrop />
      <div className="relative z-10 mx-auto w-full max-w-[860px] space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-3">
          <Link to="/" className="text-lg font-semibold tracking-tight text-[#000000]">Ovulite</Link>
          <nav className="flex items-center gap-2 text-sm">
            <Link to="/results" className="rounded-full px-4 py-2 font-medium text-[#000000] hover:bg-white/60">Our results</Link>
            <Link to="/login" className="rounded-full px-4 py-2 font-medium text-[#000000] hover:bg-white/60">Sign in</Link>
          </nav>
        </header>
        <div>
          <h1 className="text-[32px] font-medium tracking-tight text-[#2E3645]">Track your order</h1>
          <p className="mt-2 max-w-[700px] text-[15px] text-[#3F4758]">
            Enter the tracking ID we sent you. You will see where your order stands, updated as our team records each step.
          </p>
        </div>
        <form onSubmit={submit} className="dash-card flex flex-wrap items-end gap-3" data-track-form>
          <label className="flex min-w-[240px] flex-1 flex-col gap-1 text-sm font-medium text-[#2E3645]">
            <span>Tracking ID <span aria-hidden className="text-[#9d3730]">*</span></span>
            <input
              value={code}
              onChange={(e) => setCode(e.target.value)}
              required
              aria-required="true"
              maxLength={40}
              autoComplete="off"
              placeholder="TRK-XXXX-XXXX-XXXX"
              className="h-11 rounded-xl border border-[var(--border)] bg-white px-3 text-base uppercase tracking-wide"
              data-track-input
            />
          </label>
          <button type="submit" className="h-11 rounded-xl bg-[#2E3645] px-5 text-sm font-semibold text-white hover:bg-[#262D3A]" data-track-submit>
            Track
          </button>
        </form>
        {looking && <p className="text-sm text-[#3F4758]" data-track-looking>Looking up your order…</p>}
        {current?.error && <p role="alert" className="dash-card text-sm text-[#9d3730]" data-track-error>{current.error}</p>}
        {current?.order && <TrackedView order={current.order} />}
      </div>
    </div>
  );
}

function TrackedView({ order }: { order: TrackedOrder }) {
  const p = order.pregnancies;
  const ended = order.status === "Cancelled" || order.status === "Closed";
  return (
    <div className="space-y-4" data-track-result>
      <section className="dash-card space-y-2">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg font-semibold text-[#2E3645]">Order {order.order_code ?? ""}</h2>
          <span className={`rounded-full px-3 py-1 text-sm font-semibold ${ended ? "bg-[#f6e7e5] text-[#9d3730]" : "bg-[#EAF1F1] text-[#2E3645]"}`} data-track-status>
            {order.status}{order.ended_on ? ` on ${day(order.ended_on)}` : ""}
          </span>
        </div>
        {order.order_date && <p className="text-sm text-[#3F4758]">Placed on {day(order.order_date)}</p>}
        {p.ordered != null && (
          <p className="text-[15px] text-[#2E3645]" data-track-pregnancies>
            <strong className="font-semibold">{p.confirmed ?? 0} of {p.ordered}</strong> pregnancies confirmed
            {p.confirmed_at ? ` (${p.confirmed_at})` : ""}
            {p.pregnant_at_first_check != null && p.pregnant_at_first_check > (p.confirmed ?? 0)
              ? `; ${p.pregnant_at_first_check} pregnant at the first check, waiting for confirmation` : ""}.
          </p>
        )}
        {order.last_updated && <p className="text-xs text-[#3F4758]" data-track-updated>Last updated {day(order.last_updated)}</p>}
      </section>
      {order.tracks.map((track) => (
        <section key={track.service} className="dash-card" data-track-service={track.service}>
          <h3 className="text-[15px] font-semibold text-[#2E3645]">
            {track.service}{track.lines > 1 ? ` (${track.lines} parts)` : ""}
          </h3>
          <ol className="mt-4 space-y-0">
            {track.stages.map((stage, i) => (
              <li key={stage.key} className="relative flex gap-3 pb-5 last:pb-0" data-track-stage={stage.key} data-track-state={stage.state}>
                {i < track.stages.length - 1 && <span aria-hidden className="absolute left-[13px] top-7 h-[calc(100%-1.5rem)] w-px bg-[#94A9BE]" />}
                <span aria-hidden className={`relative z-10 flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-sm font-bold ${MARK[stage.state]}`}>
                  {MARK_TEXT[stage.state]}
                </span>
                <div className="min-w-0 pt-0.5">
                  <div className="text-sm font-medium text-[#2E3645]">{stage.label}</div>
                  <div className="text-xs text-[#3F4758]">
                    {STATE_WORD[stage.state]}
                    {stage.completed_on ? `: ${day(stage.completed_on)}` : ""}
                    {stage.progress ? ` · ${stage.progress}` : stage.lines > 1 && stage.state !== "waiting" ? ` · ${stage.lines_done} of ${stage.lines} done` : ""}
                  </div>
                  {stage.note && <div className="text-xs text-[#3F4758]">{stage.note}</div>}
                </div>
              </li>
            ))}
          </ol>
        </section>
      ))}
    </div>
  );
}
