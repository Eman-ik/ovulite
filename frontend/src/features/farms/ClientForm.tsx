import { useState, type FormEvent } from "react";
import api from "@/lib/api";
import { invalidateQueries, apiErrorMessage } from "@/lib/useApiQuery";
import { useUnsavedWork } from "@/lib/unsavedWork";
import type { Client } from "@/lib/types";

const control = "h-9 w-full rounded-xl border border-[var(--border)] bg-white px-3 text-sm";

/**
 * SRS FR2.51 (Phase 4c): an administrator adds a client or changes one: name, contact details and notes. A
 * client that may be another stays a separate record (BR2.51): this form never merges two. The code (CL-1, CL-2 ...) is
 * given by the server when the client is saved and is never typed (owner, 10 December; DEC-171).
 */
export function ClientForm({ client, onSaved, onCancel }: { client?: Client; onSaved: (c: Client) => void; onCancel: () => void }) {
  const [opened] = useState({
    name: client?.name ?? "", also_recorded_as: client?.also_recorded_as ?? "",
    contact_name: client?.contact_name ?? "", contact_phone: client?.contact_phone ?? "",
    contact_email: client?.contact_email ?? "", notes: client?.notes ?? "",
  });
  const [v, setV] = useState(opened);
  // SRS USE-12: asked about before leaving or cancelling, and kept as a draft until saved.
  const unsavedWork = useUnsavedWork({ form: client ? `client-edit-${client.client_id}` : "client-new", values: v,
    initial: opened, onRestore: setV });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV((s) => ({ ...s, [k]: e.target.value }));
  const text = (s: string) => (s.trim() ? s.trim() : null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    const body = {
      name: v.name.trim(), also_recorded_as: text(v.also_recorded_as), contact_name: text(v.contact_name),
      contact_phone: text(v.contact_phone), contact_email: text(v.contact_email), notes: text(v.notes),
    };
    try {
      const saved = client
        ? await api.put<Client>(`/clients/${client.client_id}`, body, { params: { version: client.version } })
        : await api.post<Client>("/clients/", body);
      invalidateQueries("list:clients");
      unsavedWork.saved();
      onSaved(saved.data);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-3 sm:grid-cols-2" aria-label={client ? "Edit client" : "New client"} data-client-form>
      {unsavedWork.banner && <div className="sm:col-span-2">{unsavedWork.banner}</div>}
      <label className="text-sm">Name *
        <input id="client_name" className={control} value={v.name} onChange={set("name")} required maxLength={200} />
      </label>
      <div className="text-sm">Code
        <p id="client_code" data-client-code className={`${control} flex items-center bg-black/[0.03]`}>
          {client?.code ?? "Given when saved (CL-1, CL-2 …)"}
        </p>
      </div>
      <label className="text-sm">Also recorded as
        <input className={control} value={v.also_recorded_as} onChange={set("also_recorded_as")} />
      </label>
      <label className="text-sm">Contact name
        <input id="client_contact_name" className={control} value={v.contact_name} onChange={set("contact_name")} maxLength={200} />
      </label>
      <label className="text-sm">Contact phone
        <input className={control} value={v.contact_phone} onChange={set("contact_phone")} maxLength={50} />
      </label>
      <label className="text-sm">Contact email
        <input type="email" className={control} value={v.contact_email} onChange={set("contact_email")} maxLength={200} />
      </label>
      <label className="text-sm sm:col-span-2">Notes
        <textarea className={`${control} h-16 py-2`} value={v.notes} onChange={set("notes")} />
      </label>
      {error && <p role="alert" className="text-sm text-[#9d3730] sm:col-span-2">{error}</p>}
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" disabled={saving || !v.name.trim()} className="h-9 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] disabled:opacity-60">
          {saving ? "Saving…" : client ? "Save the client" : "Add the client"}
        </button>
        <button type="button" className="h-9 rounded-xl border border-[var(--border)] bg-white px-4 text-sm" onClick={() => { if (unsavedWork.cancel()) onCancel(); }}>
          Cancel
        </button>
      </div>
    </form>
  );
}
