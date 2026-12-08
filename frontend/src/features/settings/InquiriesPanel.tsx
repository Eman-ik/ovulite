import { useCallback, useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import api from "@/lib/api";
import { confirmAction } from "@/lib/confirmAction";
import { apiErrorMessage } from "@/lib/useApiQuery";
import { fmtDateTime } from "@/lib/format";

interface Inquiry {
  inquiry_id: number;
  name: string;
  email: string;
  phone: string;
  message: string;
  status: "Open" | "Handled";
  created_at: string;
  handled_at: string | null;
  handled_by: string | null;
}

/** Visitors' questions from the public results page (SRS FR1.25; migration 055, DEC-150): answered by WhatsApp or email.
 *  An administrator may delete one for good after the page asks (owner, 8 December; DEC-170). */
export function InquiriesPanel() {
  const [rows, setRows] = useState<Inquiry[] | null>(null);
  const [error, setError] = useState("");
  const load = useCallback(() => {
    api.get<Inquiry[]>("/consultations/inquiries")
      .then(({ data }) => { setRows(data); setError(""); })
      .catch((err: unknown) => setError(apiErrorMessage(err)));
  }, []);
  useEffect(() => { load(); }, [load]);

  const mark = async (id: number, status: "Open" | "Handled") => {
    try {
      await api.patch(`/consultations/inquiries/${id}`, { status });
      load();
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };
  const remove = async (q: Inquiry) => {
    if (!confirmAction(`Delete the message from ${q.name} for good? It cannot be brought back; the audit trail keeps only who deleted it and when.`)) return;
    try {
      await api.delete(`/consultations/inquiries/${q.inquiry_id}`);
      load();
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };

  return (
    <div className="dash-card space-y-3 p-4" aria-label="Questions from visitors">
      <h2 className="text-base font-semibold dash-heading">From the public page</h2>
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      {rows !== null && rows.length === 0 && <p className="text-sm dash-muted">No visitor has written yet.</p>}
      {rows?.map((q) => (
        <div key={q.inquiry_id} className="rounded-lg border border-[var(--border)] p-3 text-sm" data-inquiry={q.inquiry_id}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-medium dash-heading">{q.name}<span className="ml-2 text-xs dash-muted">{q.email} · {q.phone}</span></span>
            <span className="text-xs dash-muted">{q.status === "Open" ? "New" : `Handled${q.handled_by ? ` by ${q.handled_by}` : ""}`} · {fmtDateTime(q.created_at)}</span>
          </div>
          <p className="mt-1 whitespace-pre-wrap dash-muted-strong">{q.message}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <a href={`https://wa.me/${q.phone.replace(/\D/g, "")}`} target="_blank" rel="noreferrer" className="rounded-md bg-[#2E3645] px-3 py-1.5 text-xs font-semibold text-[#EAF1F1]">Answer on WhatsApp</a>
            <a href={`mailto:${q.email}?subject=${encodeURIComponent("Your question to Ovulite")}`} className="rounded-md bg-[#2E3645] px-3 py-1.5 text-xs font-semibold text-[#EAF1F1]">Answer by email</a>
            <button type="button" onClick={() => void mark(q.inquiry_id, q.status === "Open" ? "Handled" : "Open")} className="rounded-md px-3 py-1.5 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]">
              {q.status === "Open" ? "Mark handled" : "Reopen"}
            </button>
            <button type="button" onClick={() => void remove(q)} data-delete-inquiry={q.inquiry_id} className="inline-flex items-center gap-1 rounded-md border border-[#9d3730] px-3 py-1.5 text-xs font-semibold text-[#9d3730] transition hover:bg-[#9d3730] hover:text-white">
              <Trash2 className="h-3.5 w-3.5" aria-hidden /> Delete
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
