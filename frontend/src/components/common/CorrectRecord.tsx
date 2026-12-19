import { useState } from "react";
import api from "@/lib/api";
import FarmSelect from "@/components/common/FarmSelect";
import ListSelect from "@/components/common/ListSelect";
import type { ListName } from "@/lib/resources";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { apiErrorDetail, apiErrorMessage } from "@/lib/useApiQuery";

/** One field a correction may change. A choice's options are a value, or a value with its words. */
export interface CorrectField {
  key: string;
  label: string;
  kind?: "text" | "date" | "number" | "yesno" | "choice" | "farm" | "list";
  options?: readonly (string | readonly [string, string])[];
  list?: ListName;
  min?: string;
  max?: string;
  step?: string;
  required?: boolean;
}
export interface CorrectItem { id: number; label: string; version?: number | null; values: object }

const control = "mt-1 h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const button = "h-9 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03] disabled:opacity-40";
const asText = (v: unknown) => (v == null ? "" : typeof v === "boolean" ? (v ? "yes" : "no") : String(v));

function CorrectForm({ name, item, fields, method, url, voidable, onDone }: {
  name: string; item: CorrectItem; fields: readonly CorrectField[]; method: "patch" | "put"; url: string; voidable?: string; onDone: (voided: boolean) => void;
}) {
  const initial = Object.fromEntries(fields.map((f) => [f.key, asText((item.values as Record<string, unknown>)[f.key])]));
  const [form, setForm] = useState<Record<string, string>>(initial);
  const unsaved = useUnsavedWork({ form: `correct-${name}-${item.id}`, values: form, initial, onRestore: setForm });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const changed = fields.filter((f) => form[f.key] !== initial[f.key]);
  const complete = fields.every((f) => !f.required || form[f.key].trim());

  const value = (f: CorrectField) => {
    const typed = form[f.key].trim();
    if (!typed) return null;
    return f.kind === "number" ? Number(typed) : f.kind === "yesno" ? typed === "yes" : typed;
  };
  const run = async (action: () => Promise<unknown>, voided = false) => {
    setBusy(true);
    setError("");
    try {
      await action();
      unsaved.saved();
      onDone(voided);
    } catch (err) {
      setError(apiErrorDetail(err) ?? apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  const save = () => run(() => api[method](url, Object.fromEntries(changed.map((f) => [f.key, value(f)])),
    { params: item.version == null ? undefined : { version: item.version } }));
  // Voided, never deleted (SRS FR2.47): kept with the reason, and left out of every list and count.
  const voidIt = () => {
    const reason = window.prompt(`Void ${voidable} (${item.label}) as entered in error? It stays in the records for administrators and leaves every list and count. Give the reason:`);
    if (reason?.trim()) void run(() => api.delete(url, { params: { reason: reason.trim() } }), true);
  };

  return (
    <div className="mt-2">
      {unsaved.banner}
      {fields.length > 0 && (
        <div className="mt-2 grid gap-2 sm:grid-cols-3">
          {fields.map((f) => {
            const id = `fix-${name}-${f.key}`;
            const set = (v: string) => setForm((was) => ({ ...was, [f.key]: v }));
            return (
              <label key={f.key} className="text-[11px] dash-muted" htmlFor={id}>{f.label}{f.required ? " *" : ""}
                {f.kind === "choice" || f.kind === "yesno" ? (
                  <select id={id} value={form[f.key]} onChange={(e) => set(e.target.value)} className={control} required={f.required}>
                    {!f.required && <option value="">Not recorded</option>}
                    {(f.kind === "yesno" ? [["yes", "Yes"], ["no", "No"]] as const : f.options ?? []).map((o) => typeof o === "string"
                      ? <option key={o} value={o}>{o}</option> : <option key={o[0]} value={o[0]}>{o[1]}</option>)}
                  </select>
                ) : f.kind === "farm" ? <FarmSelect id={id} className={control} value={form[f.key]} onChange={set} />
                  : f.kind === "list" && f.list ? <ListSelect listName={f.list} id={id} className={control} value={form[f.key]} onChange={set} />
                  : <input id={id} type={f.kind === "date" ? "date" : f.kind === "number" ? "number" : "text"} min={f.min} max={f.max} step={f.step}
                      value={form[f.key]} onChange={(e) => set(e.target.value)} className={control} required={f.required} />}
              </label>
            );
          })}
        </div>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        {fields.length > 0 && (
          <button type="button" className={button} disabled={busy || !changed.length || !complete} onClick={() => void save()} data-correct-save>
            {busy ? "Saving…" : "Save the correction"}
          </button>
        )}
        {voidable && <button type="button" className={button} disabled={busy} onClick={voidIt} data-correct-void>Void…</button>}
      </div>
      {error && <p role="alert" className="mt-1 text-xs text-[#9d3730]">{error}</p>}
    </div>
  );
}

/**
 * Correcting a record already saved (SRS FR2.46), and voiding one entered in error (FR2.47), where the record is shown. Closed until
 * asked for. Only what was changed is sent; the server asks for the reason when a key field changes, and refuses a record somebody
 * else changed since it was read (REL-8).
 */
export function CorrectRecord({ name, title, items, fields, url, method = "patch", voidable, onDone }: {
  /** Names the form: its fields' ids and its draft. */
  name: string;
  title: string;
  items: CorrectItem[];
  fields: readonly CorrectField[];
  url: (id: number) => string;
  method?: "patch" | "put";
  /** What is voided, in words ("this check"); left out where the record cannot be voided. */
  voidable?: string;
  /** After a save (false) or a void (true): a page that shows the voided record itself leaves it, as it is read no more. */
  onDone: (voided: boolean) => void;
}) {
  const [chosen, setChosen] = useState("");
  const item = items.length === 1 ? items[0] : items.find((i) => String(i.id) === chosen);
  if (!items.length) return null;
  return (
    <details className="mt-3 rounded-xl border border-[var(--border)] bg-white" data-correct={name}>
      <summary className="cursor-pointer px-3 py-2 text-xs font-semibold text-[#3F4758]">{title}</summary>
      <div className="px-3 pb-3">
        {items.length > 1 && (
          <label className="text-[11px] dash-muted">Which one *
            <select id={`fix-${name}-which`} value={chosen} onChange={(e) => setChosen(e.target.value)} className={control} required>
              <option value="" disabled>Choose the record</option>
              {items.map((i) => <option key={i.id} value={i.id}>{i.label}</option>)}
            </select>
          </label>
        )}
        {item && <CorrectForm key={`${item.id}:${item.version ?? ""}`} name={name} item={item} fields={fields} method={method} url={url(item.id)} voidable={voidable} onDone={onDone} />}
      </div>
    </details>
  );
}
