import { useState } from "react";
import { DetailList, Panel } from "@/components/common/Panel";
import api from "@/lib/api";
import { confirmAction } from "@/lib/confirmAction";
import { fmtDate } from "@/lib/format";
import type { Client } from "@/lib/types";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { apiErrorMessage } from "@/lib/useApiQuery";

const control = "mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const today = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const blank = () => ({ consent_on: today(), note: "" });

/**
 * SRS FR10.13 (Phase 7d, migration 051): the client's consent to research use. Only a client who consented, on a
 * recorded date, has transfers in the anonymised research export; withdrawing it takes them out of the next one.
 */
export function ResearchConsentPanel({ client, onSaved }: { client: Client; onSaved: () => void }) {
  const [form, setForm] = useState(blank);
  const unsaved = useUnsavedWork({ form: `research-consent-${client.client_id}`, values: form, initial: blank(), onRestore: setForm });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const save = async (given: boolean) => {
    if (!given && !confirmAction(`Withdraw ${client.name}'s research consent? Their transfers leave the next research export.`)) return;
    setBusy(true);
    setError("");
    try {
      await api.post(`/clients/${client.client_id}/research-consent`,
        given ? { given: true, consent_on: form.consent_on, note: form.note.trim() || null } : { given: false },
        { params: { version: client.version } });
      unsaved.saved();
      setForm(blank());
      onSaved();
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel title="Research consent" description="Recorded before any of this client's records go into an anonymised research export (SRS FR10.13).">
      <div data-research-consent>
        <DetailList items={[
          { label: "Consent", value: client.research_consent ? `Given on ${fmtDate(client.research_consent_on ?? null)}` : "Not given" },
          ...(client.research_consent_note ? [{ label: "Note", value: client.research_consent_note }] : []),
        ]} />
        {unsaved.banner}
        {client.research_consent ? (
          <button id="consentWithdrawBtn" type="button" disabled={busy} onClick={() => void save(false)}
            className="mt-3 h-9 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-semibold disabled:opacity-40">
            Withdraw the consent
          </button>
        ) : (
          <div className="mt-3 grid gap-2 sm:grid-cols-3">
            <label className="text-xs dash-muted">Consent given on *
              <input id="consent_on" type="date" value={form.consent_on} max={today()} className={control}
                onChange={(e) => setForm({ ...form, consent_on: e.target.value })} required />
            </label>
            <label className="text-xs dash-muted sm:col-span-2">Note (how it was given)
              <input id="consent_note" value={form.note} placeholder="For example, signed form kept at the office" className={control}
                onChange={(e) => setForm({ ...form, note: e.target.value })} />
            </label>
            <button id="consentSaveBtn" type="button" disabled={busy || !form.consent_on} onClick={() => void save(true)}
              className="h-9 rounded-xl bg-[var(--primary)] px-3 text-xs font-semibold text-[var(--primary-foreground)] disabled:opacity-40 sm:col-span-3 sm:w-max">
              {busy ? "Saving…" : "Record the consent"}
            </button>
          </div>
        )}
        {error && <p role="alert" className="mt-2 text-xs text-[#9d3730]">{error}</p>}
      </div>
    </Panel>
  );
}
