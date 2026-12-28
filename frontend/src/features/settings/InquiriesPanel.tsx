import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Link2, Trash2, UserPlus } from "lucide-react";
import api from "@/lib/api";
import { Modal } from "@/components/common/AdminUi";
import { confirmAction } from "@/lib/confirmAction";
import { paths } from "@/lib/entityPaths";
import axios from "axios";
import { apiErrorMessage, invalidateQueries } from "@/lib/useApiQuery";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { fmtDateTime } from "@/lib/format";
import { useAllClients } from "@/lib/resources";

interface Lead {
  inquiry_id: number;
  name: string;
  email: string;
  phone: string;
  message: string;
  farm: string | null;
  city: string | null;
  animals: string | null;
  animal_count: number | null;
  breed: string | null;
  service: string | null;
  pregnancies_wanted: number | null;
  status: LeadStatus;
  decline_reason: string | null;
  created_at: string;
  handled_at: string | null;
  handled_by: string | null;
  client_id: number | null;
  client_code: string | null;
  same_as: string[];
  may_be_client: boolean;
  client_matches?: number[];  // DEC-206: the clients it may be
}

/** A lead's state (DEC-183): New until someone calls it, Contacted, Client once made one (only by Make client), or
 *  Declined with its reason. */
type LeadStatus = "New" | "Contacted" | "Client" | "Declined";

interface Made { client_id: number; code: string; farm: string | null; farm_note: string | null; inquiry_id?: number }

const control = "h-9 w-full rounded-xl border border-[var(--border)] bg-white px-3 text-sm";
const ANIMALS: Record<string, string> = { Recipients: "Recipient cows", Donors: "Donor cows", Both: "Recipients and donors", None: "None yet" };

/** What the visitor told about their farm, in the notes of the client made from it. */
function leadNotes(q: Lead): string {
  const parts = [
    q.city && `City or area: ${q.city}`,
    q.animals && `Animals: ${ANIMALS[q.animals] ?? q.animals}${q.animal_count != null ? ` (about ${q.animal_count})` : ""}`,
    q.breed && `Breed wanted: ${q.breed}`,
    q.service && `Service: ${q.service}`,
    q.pregnancies_wanted != null && `Pregnancies wanted: ${q.pregnancies_wanted}`,
    `Their message: ${q.message}`,
  ].filter(Boolean);
  return `From the public page, ${fmtDateTime(q.created_at)}. ${parts.map((p) => String(p).replace(/[.\s]+$/, "")).join(". ")}.`;
}

/** The server's words when it found a client this lead may already be (409 possible_duplicate), else null. */
function duplicateMessage(err: unknown): string | null {
  if (!axios.isAxiosError(err) || err.response?.status !== 409) return null;
  const detail = (err.response.data as { detail?: { code?: string; message?: string } } | undefined)?.detail;
  return detail && typeof detail === "object" && detail.code === "possible_duplicate" ? detail.message ?? null : null;
}

/** Declining a lead names why (DEC-183); it can be reopened later. */
function DeclineLead({ lead, onDone, onCancel }: { lead: Lead; onDone: () => void; onCancel: () => void }) {
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      await api.patch(`/consultations/inquiries/${lead.inquiry_id}`, { status: "Declined", decline_reason: reason.trim(), from_status: lead.status });
      onDone();
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }
  return (
    <form onSubmit={submit} className="grid gap-3" aria-label={`Decline the lead from ${lead.name}`} data-decline-form>
      <label className="text-sm">Why is it declined? *
        <textarea id="decline_reason" autoFocus className={`${control} h-20 py-2`} value={reason} onChange={(e) => setReason(e.target.value)}
          required minLength={3} maxLength={500} placeholder="For example: outside our area, no animals, not interested" />
      </label>
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      <div className="flex gap-2">
        <button type="submit" disabled={saving || reason.trim().length < 3} className="h-9 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] disabled:opacity-60">
          {saving ? "Saving…" : "Decline the lead"}
        </button>
        <button type="button" className="h-9 rounded-xl border border-[var(--border)] bg-white px-4 text-sm" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

/** The client form, filled from the lead. The server gives the code (CL-n) and registers the farm with the client. */
function MakeClient({ lead, onMade, onCancel }: { lead: Lead; onMade: (m: Made) => void; onCancel: () => void }) {
  const [opened] = useState({
    name: lead.farm ?? lead.name, farm: lead.farm ?? "", contact_name: lead.name, contact_phone: lead.phone,
    contact_email: lead.email, notes: leadNotes(lead),
  });
  const [v, setV] = useState(opened);
  const unsavedWork = useUnsavedWork({ form: `lead-client-${lead.inquiry_id}`, values: v, initial: opened, onRestore: setV });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV((s) => ({ ...s, [k]: e.target.value }));
  const text = (s: string) => (s.trim() ? s.trim() : null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    // A lead that may already be a client (same phone, email or farm) asks first: never a second client unnoticed (DEC-183).
    if (lead.may_be_client && !confirmAction(`This lead may already be a client: ${lead.same_as.filter((x) => x.startsWith("Client ")).join("; ")}. Make a new client anyway?`)) return;
    setSaving(true);
    setError("");
    const body = {
      name: v.name.trim(), farm: text(v.farm), contact_name: text(v.contact_name), contact_phone: text(v.contact_phone),
      contact_email: text(v.contact_email), notes: text(v.notes),
    };
    try {
      let data: Made;
      try {
        ({ data } = await api.post<Made>(`/consultations/inquiries/${lead.inquiry_id}/client`, body, { params: lead.may_be_client ? { confirm_duplicate: true } : undefined }));
      } catch (err) {
        // A match found since the list was read: the server names it; ask, then send again.
        const said = duplicateMessage(err);
        if (!said) throw err;
        if (!confirmAction(said)) { setError(said); return; }
        ({ data } = await api.post<Made>(`/consultations/inquiries/${lead.inquiry_id}/client`, body, { params: { confirm_duplicate: true } }));
      }
      invalidateQueries("list:clients");
      unsavedWork.saved();
      onMade(data);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-3" aria-label={`Make ${lead.name} a client`} data-lead-client-form>
      {unsavedWork.banner && <div className="sm:col-span-2">{unsavedWork.banner}</div>}
      <label className="text-sm">Client name *
        <input id="lead_client_name" autoFocus className={control} value={v.name} onChange={set("name")} required maxLength={200} />
      </label>
      <div className="text-sm">Code
        <p className={`${control} flex items-center bg-black/[0.03]`}>Given when saved (CL-1, CL-2 …)</p>
      </div>
      <label className="text-sm">Farm (registered with the client)
        <input id="lead_client_farm" className={control} value={v.farm} onChange={set("farm")} maxLength={120} />
      </label>
      <label className="text-sm">Contact name
        <input className={control} value={v.contact_name} onChange={set("contact_name")} maxLength={200} />
      </label>
      <label className="text-sm">Contact phone
        <input className={control} value={v.contact_phone} onChange={set("contact_phone")} maxLength={50} />
      </label>
      <label className="text-sm">Contact email
        <input type="email" className={control} value={v.contact_email} onChange={set("contact_email")} maxLength={200} />
      </label>
      <label className="text-sm sm:col-span-2">Notes
        <textarea className={`${control} h-24 py-2`} value={v.notes} onChange={set("notes")} />
      </label>
      {error && <p role="alert" className="text-sm text-[#9d3730] sm:col-span-2">{error}</p>}
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" disabled={saving || !v.name.trim()} className="h-9 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] disabled:opacity-60">
          {saving ? "Saving…" : "Save the client"}
        </button>
        <button type="button" className="h-9 rounded-xl border border-[var(--border)] bg-white px-4 text-sm" onClick={() => { if (unsavedWork.cancel()) onCancel(); }}>
          Cancel
        </button>
      </div>
    </form>
  );
}

/** A lead from a client already registered (DEC-206): linked to that client, no second client made. The clients the
 *  lead may be (same phone, email or farm) come first. */
function LinkClient({ lead, onLinked, onCancel }: { lead: Lead; onLinked: (m: Made) => void; onCancel: () => void }) {
  const clients = useAllClients();
  const matches = new Set(lead.client_matches ?? []);
  const sorted = [...(clients.data ?? [])].sort((a, b) => Number(matches.has(b.client_id)) - Number(matches.has(a.client_id)) || a.name.localeCompare(b.name));
  const [chosen, setChosen] = useState<string>(lead.client_matches?.length === 1 ? String(lead.client_matches[0]) : "");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    try {
      const { data } = await api.post<Made>(`/consultations/inquiries/${lead.inquiry_id}/link-client`, { client_id: Number(chosen) });
      onLinked(data);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }
  return (
    <form onSubmit={submit} className="grid gap-3" aria-label={`Link the lead from ${lead.name} to a client`} data-link-client-form>
      <label className="text-sm">Client *
        <select id="lead_link_client" autoFocus className={control} value={chosen} onChange={(e) => setChosen(e.target.value)} required disabled={clients.loading && !clients.data}>
          <option value="">{clients.loading && !clients.data ? "Loading the clients…" : "Choose the client"}</option>
          {sorted.map((c) => <option key={c.client_id} value={c.client_id}>{c.code ? `${c.code} · ` : ""}{c.name}{matches.has(c.client_id) ? " (same phone, email or farm)" : ""}</option>)}
        </select>
      </label>
      {clients.error && <p role="alert" className="text-sm text-[#9d3730]">{clients.error}</p>}
      {!clients.loading && !clients.error && (clients.data ?? []).length === 0 && <p className="text-sm dash-muted">No client is registered yet: use Make client.</p>}
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      <div className="flex gap-2">
        <button type="submit" disabled={saving || !chosen} className="h-9 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] disabled:opacity-60">
          {saving ? "Saving…" : "Link to this client"}
        </button>
        <button type="button" className="h-9 rounded-xl border border-[var(--border)] bg-white px-4 text-sm" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

/** Leads: visitors' messages from the public page (SRS FR1.25; migration 055, DEC-150; owner, 10 December, DEC-171). One row
 *  per lead; the administrator calls them (WhatsApp or email), marks them contacted, then makes them a client (CL-n) or
 *  declines them with a reason (DEC-183). A lead that may already be a client says so. A delete asks first and cannot be
 *  undone (DEC-170). */
export function InquiriesPanel() {
  const [rows, setRows] = useState<Lead[] | null>(null);
  const [error, setError] = useState("");
  const [making, setMaking] = useState<number | null>(null);
  const [made, setMade] = useState<Made | null>(null);
  const [declining, setDeclining] = useState<number | null>(null);
  const [linking, setLinking] = useState<number | null>(null);
  const load = useCallback(() => {
    api.get<Lead[]>("/consultations/inquiries")
      .then(({ data }) => { setRows(data); setError(""); })
      .catch((err: unknown) => setError(apiErrorMessage(err)));
  }, []);
  useEffect(() => { load(); }, [load]);

  // Each change names the state the screen showed (from_status): refused if someone changed the lead since (DEC-183).
  const mark = async (q: Lead, status: "New" | "Contacted") => {
    try {
      await api.patch(`/consultations/inquiries/${q.inquiry_id}`, { status, from_status: q.status });
      load();
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };
  const remove = async (q: Lead) => {
    if (!confirmAction(`Delete the lead from ${q.name} for good? It cannot be brought back; the audit trail keeps only who deleted it and when.`)) return;
    try {
      await api.delete(`/consultations/inquiries/${q.inquiry_id}`);
      load();
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };
  const cell = "px-3 py-2 align-top";

  return (
    <div className="dash-card space-y-3 p-4" aria-label="Leads">
      <h2 className="text-base font-semibold dash-heading">Leads from the public page</h2>
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      {made && (
        <p role="status" data-lead-made={made.code} className="rounded-lg bg-black/[0.04] p-3 text-sm dash-heading">
          Client <Link className="font-semibold underline" to={paths.client(made.client_id)}>{made.code}</Link> saved
          {made.farm ? `, with the farm ${made.farm}` : ""}. {made.farm_note ?? ""}{" "}
          {made.inquiry_id != null && <Link className="font-semibold underline" to={`/orders?lead=${made.inquiry_id}`} data-lead-order={made.inquiry_id}>Make its order</Link>}
        </p>
      )}
      {rows !== null && rows.length === 0 && <p className="text-sm dash-muted">No visitor has written yet.</p>}
      {rows !== null && rows.length > 0 && (
        <div className="custom-scrollbar md:overflow-x-auto">
          <table className="ov-card-table w-full text-sm md:min-w-[880px]" data-leads>
            <thead>
              <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wide dash-muted">
                <th className="px-3 py-2 font-medium">Received</th>
                <th className="px-3 py-2 font-medium">Name and contact</th>
                <th className="px-3 py-2 font-medium">Farm</th>
                <th className="px-3 py-2 font-medium">Animals</th>
                <th className="px-3 py-2 font-medium">Breed</th>
                <th className="px-3 py-2 font-medium">Service</th>
                <th className="px-3 py-2 font-medium">Pregnancies</th>
                <th className="px-3 py-2 font-medium">Message</th>
                <th className="px-3 py-2 font-medium">Status</th>
                <th className="px-3 py-2 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((q) => (
                  <tr key={q.inquiry_id} className="border-b border-[var(--border)] last:border-0" data-inquiry={q.inquiry_id}>
                    <td data-label="Received" className={`${cell} whitespace-nowrap text-xs dash-muted`}>{fmtDateTime(q.created_at)}</td>
                    <td data-label="Name and contact" className={`${cell} ov-card-wide`}>
                      <span className="font-medium dash-heading">{q.name}</span>
                      <span className="block text-xs dash-muted">{q.phone}</span>
                      <span className="block text-xs dash-muted">{q.email}</span>
                      {q.same_as.length > 0 && (
                        <span className="mt-1 block text-xs font-medium text-[#7a5a12]" data-lead-same-as={q.inquiry_id}>
                          May be the same as: {q.same_as.join("; ")}
                        </span>
                      )}
                    </td>
                    <td data-label="Farm" className={cell}>{q.farm ?? "—"}{q.city && <span className="block text-xs dash-muted">{q.city}</span>}</td>
                    <td data-label="Animals" className={cell}>{q.animals ? ANIMALS[q.animals] ?? q.animals : "—"}{q.animal_count != null && <span className="block text-xs dash-muted">about {q.animal_count}</span>}</td>
                    <td data-label="Breed" className={cell}>{q.breed ?? "—"}</td>
                    <td data-label="Service" className={cell}>{q.service ?? "—"}</td>
                    <td data-label="Pregnancies" className={cell}>{q.pregnancies_wanted ?? "—"}</td>
                    <td data-label="Message" className={`${cell} ov-card-wide dash-muted-strong md:max-w-[200px]`} title={q.message}><span className="line-clamp-4 whitespace-pre-wrap">{q.message}</span></td>
                    <td data-label="Status" className={`${cell} text-xs`}>
                      {q.client_id
                        ? <>Client <Link className="font-semibold underline" to={paths.client(q.client_id)}>{q.client_code}</Link></>
                        : q.status === "New" ? "New"
                          : q.status === "Declined"
                            ? <span data-lead-declined={q.inquiry_id}>Declined{q.handled_by ? ` by ${q.handled_by}` : ""}{q.decline_reason && <span className="block dash-muted">{q.decline_reason}</span>}</span>
                            : `Contacted${q.handled_by ? ` by ${q.handled_by}` : ""}`}
                    </td>
                    <td data-label="Actions" className={`${cell} ov-card-wide md:w-[124px]`}>
                      <div className="flex items-stretch gap-1.5 text-center max-md:flex-wrap md:flex-col">
                        {!q.client_id && q.status !== "Declined" && (
                          <button type="button" data-make-client={q.inquiry_id} onClick={() => { setMade(null); setMaking(making === q.inquiry_id ? null : q.inquiry_id); }}
                            className="inline-flex items-center justify-center gap-1 rounded-md bg-[#2E3645] px-2.5 py-1.5 text-xs font-semibold text-[#EAF1F1]">
                            <UserPlus className="h-3.5 w-3.5" aria-hidden /> {making === q.inquiry_id ? "Close" : "Make client"}
                          </button>
                        )}
                        {!q.client_id && q.status !== "Declined" && (
                          <button type="button" data-link-client={q.inquiry_id} onClick={() => { setMade(null); setMaking(null); setLinking(q.inquiry_id); }}
                            className="inline-flex items-center justify-center gap-1 rounded-md border border-[#2E3645] px-2.5 py-1.5 text-xs font-semibold text-[#2E3645]">
                            <Link2 className="h-3.5 w-3.5" aria-hidden /> Link to client
                          </button>
                        )}
                        {q.client_id && (
                          <Link to={`/orders?lead=${q.inquiry_id}`} data-new-order-from={q.inquiry_id}
                            className="inline-flex items-center justify-center rounded-md bg-[#2E3645] px-2.5 py-1.5 text-xs font-semibold text-[#EAF1F1]">
                            New order
                          </Link>
                        )}
                        <a href={`https://wa.me/${q.phone.replace(/\D/g, "")}`} target="_blank" rel="noreferrer" className="rounded-md border border-[#2E3645] px-2.5 py-1.5 text-xs font-semibold text-[#2E3645]">WhatsApp</a>
                        <a href={`mailto:${q.email}?subject=${encodeURIComponent("Your message to Ovulite")}`} className="rounded-md border border-[#2E3645] px-2.5 py-1.5 text-xs font-semibold text-[#2E3645]">Email</a>
                        {!q.client_id && q.status === "New" && (
                          <button type="button" data-mark-contacted={q.inquiry_id} onClick={() => void mark(q, "Contacted")} className="rounded-md px-2.5 py-1.5 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]">
                            Mark contacted
                          </button>
                        )}
                        {!q.client_id && q.status !== "Declined" && (
                          <button type="button" data-decline-lead={q.inquiry_id} onClick={() => { setMaking(null); setDeclining(q.inquiry_id); }} className="rounded-md px-2.5 py-1.5 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]">
                            Decline
                          </button>
                        )}
                        {!q.client_id && q.status === "Declined" && (
                          <button type="button" data-reopen-lead={q.inquiry_id} onClick={() => void mark(q, "Contacted")} className="rounded-md px-2.5 py-1.5 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]">
                            Reopen
                          </button>
                        )}
                        <button type="button" onClick={() => void remove(q)} data-delete-inquiry={q.inquiry_id} className="inline-flex items-center justify-center gap-1 rounded-md border border-[#9d3730] px-2.5 py-1.5 text-xs font-semibold text-[#9d3730] transition hover:bg-[#9d3730] hover:text-white">
                          <Trash2 className="h-3.5 w-3.5" aria-hidden /> Delete
                        </button>
                      </div>
                    </td>
                  </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {(() => {
        const lead = rows?.find((q) => q.inquiry_id === making);
        // A dialog in the middle of the screen: below the table the form opened out of sight (owner, 10 December).
        return lead ? (
          <Modal title={`Make ${lead.farm ?? lead.name} a client`} onClose={() => setMaking(null)}>
            <MakeClient key={lead.inquiry_id} lead={lead} onCancel={() => setMaking(null)} onMade={(m) => { setMaking(null); setMade({ ...m, inquiry_id: lead.inquiry_id }); load(); }} />
          </Modal>
        ) : null;
      })()}
      {(() => {
        const lead = rows?.find((q) => q.inquiry_id === linking);
        return lead ? (
          <Modal title={`Link the lead from ${lead.farm ?? lead.name} to a client`} onClose={() => setLinking(null)}>
            <LinkClient key={lead.inquiry_id} lead={lead} onCancel={() => setLinking(null)} onLinked={(m) => { setLinking(null); setMade({ ...m, inquiry_id: lead.inquiry_id }); load(); }} />
          </Modal>
        ) : null;
      })()}
      {(() => {
        const lead = rows?.find((q) => q.inquiry_id === declining);
        return lead ? (
          <Modal title={`Decline the lead from ${lead.farm ?? lead.name}`} onClose={() => setDeclining(null)}>
            <DeclineLead key={lead.inquiry_id} lead={lead} onCancel={() => setDeclining(null)} onDone={() => { setDeclining(null); load(); }} />
          </Modal>
        ) : null;
      })()}
    </div>
  );
}
