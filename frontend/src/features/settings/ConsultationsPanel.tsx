import { useCallback, useEffect, useState } from "react";
import api from "@/lib/api";
import { apiErrorMessage } from "@/lib/useApiQuery";
import { fmtDateTime } from "@/lib/format";

interface ConsultationRow {
  request_id: number;
  message: string;
  status: "Open" | "Handled";
  created_at: string;
  handled_at: string | null;
  requester: string | null;
  requester_name: string | null;
  requester_email: string | null;
  requester_phone: string | null;
  requester_business: string | null;
}

/** Prospective clients' consultation requests (SRS FR1.25, migration 030): open ones first; handling changes nothing else. */
export function ConsultationsPanel({ hideEmpty = false }: { hideEmpty?: boolean }) {
  const [rows, setRows] = useState<ConsultationRow[] | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api.get<ConsultationRow[]>("/consultations/")
      .then(({ data }) => { setRows(data); setError(""); })
      .catch((err: unknown) => setError(apiErrorMessage(err)));
  }, []);
  useEffect(() => { load(); }, [load]);

  const mark = async (id: number, status: "Open" | "Handled") => {
    try {
      await api.patch(`/consultations/${id}`, { status });
      load();
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };

  if (hideEmpty && !error && rows !== null && rows.length === 0) return null;
  return (
    <div className="dash-card space-y-3 p-4" aria-label="Consultation requests">
      {hideEmpty && <h2 className="text-base font-semibold dash-heading">From accounts made before</h2>}
      {error && <p className="text-sm text-[#9d3730]">{error}</p>}
      {rows !== null && rows.length === 0 && <p className="text-sm dash-muted">No consultation requests yet.</p>}
      {rows?.map((c) => (
        <div key={c.request_id} className="rounded-lg border border-[var(--border)] p-3 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-medium dash-heading">
              {c.requester_name || c.requester || "—"}
              <span className="ml-2 text-xs dash-muted">
                {[c.requester_business, c.requester_email, c.requester_phone].filter(Boolean).join(" · ")}
              </span>
            </span>
            <span className="text-xs dash-muted">
              {c.status} · {fmtDateTime(c.created_at)}
              <button type="button" onClick={() => void mark(c.request_id, c.status === "Open" ? "Handled" : "Open")}
                className="ml-3 rounded-lg px-2.5 py-1 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]">
                {c.status === "Open" ? "Mark handled" : "Reopen"}
              </button>
            </span>
          </div>
          <p className="mt-1 dash-muted-strong">{c.message}</p>
        </div>
      ))}
    </div>
  );
}
