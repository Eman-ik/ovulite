import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, CheckCircle2 } from "lucide-react";
import api from "@/lib/api";
import { Field } from "@/components/common/FormField";
import { inputCls, intIn } from "@/lib/forms";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { paths } from "@/lib/entityPaths";
import { fmtDate, todayIso } from "@/lib/format";
import { useAllDonors, useAllSites, useAllTechnicians, useOpenOrderLines } from "@/lib/resources";
import OrderLineSelect from "@/components/common/OrderLineSelect";
import type { OPUSession } from "@/lib/types";
import { apiErrorMessage, invalidateQueries } from "@/lib/useApiQuery";
import { cn } from "@/lib/utils";
import { useUnsavedWork } from "@/lib/unsavedWork";
import FarmSelect from "@/components/common/FarmSelect";
import { FindInList } from "@/components/common/FindInList";
import { ofOrderBreed } from "@/lib/orderBreed";
import { useFind } from "@/lib/useFind";

/**
 * Record one OPU session. Counts are session totals and are checked the way
 * the API checks them (recovered ≤ follicles, viable ≤ recovered) before the
 * review step, so a rejection is caught here rather than after submitting.
 * Nothing is reported as saved until the API answers 201.
 */

type Form = Record<string, string>;

function validate(f: Form): Record<string, string> {
  const e: Record<string, string> = {};
  if (!f.donor_id) e.donor_id = "Choose the donor.";
  if (!f.technician_id) e.technician_id = "Choose who did the OPU.";  // DEC-178: the session names its operator
  if (f.pooled_with && f.pooled_with === f.donor_id) e.pooled_with = "A session cannot be pooled with the same donor.";
  if (!f.opu_date) e.opu_date = "Enter the session date.";
  else if (f.opu_date > todayIso()) e.opu_date = "The date is in the future.";
  for (const k of ["total_follicles", "oocytes_recovered", "viable_oocytes"]) {
    const err = intIn(f[k], 0, 500);
    if (err) e[k] = err;
  }
  const fol = f.total_follicles ? Number(f.total_follicles) : null;
  const rec = f.oocytes_recovered ? Number(f.oocytes_recovered) : null;
  const via = f.viable_oocytes ? Number(f.viable_oocytes) : null;
  if (!e.oocytes_recovered && fol != null && rec != null && rec > fol) e.oocytes_recovered = "More oocytes than follicles aspirated.";
  if (!e.viable_oocytes && rec != null && via != null && via > rec) e.viable_oocytes = "More viable oocytes than were recovered.";
  return e;
}

export default function NewOpuPage() {
  const navigate = useNavigate();
  const donors = useAllDonors();
  const techs = useAllTechnicians();
  const sites = useAllSites();
  const orderLines = useOpenOrderLines();
  // Opened from an order's notification or its page (DEC-178): the line and the planned day come with it, and the line's
  // donor is filled in once the order's lines are read; nothing already known is asked again.
  const [params] = useSearchParams();
  const fromOrder = params.get("line");
  const day = params.get("day");
  const opened: Form = { opu_date: day && day <= todayIso() ? day : todayIso(), ...(fromOrder ? { order_line_id: fromOrder } : {}) };
  const [form, setForm] = useState<Form>(opened);
  const lineDonor = fromOrder ? (orderLines.data ?? []).find((l) => String(l.line_id) === fromOrder)?.donor_id : null;
  // SRS USE-12: asked about before leaving, and kept as a draft until saved.
  const unsavedWork = useUnsavedWork({ form: fromOrder ? `opu-new-line-${fromOrder}` : "opu-new", values: form, initial: opened, onRestore: setForm });
  const [touched, setTouched] = useState(false);
  const [step, setStep] = useState<"edit" | "review">("edit");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  // The order line's donor stands until another is chosen.
  const eff: Form = { ...form, donor_id: form.donor_id || (lineDonor ? String(lineDonor) : "") };
  const errors = validate(eff);
  const tagOf = (id?: string) => donors.data?.find((d) => String(d.donor_id) === id)?.tag_id;
  const donorTag = form.pooled_with && tagOf(form.pooled_with)
    ? `${tagOf(eff.donor_id)} + ${tagOf(form.pooled_with)} (pooled)` : tagOf(eff.donor_id);

  const set = (k: string) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));
  // The review's #22 (DEC-206): the donor's farm fills an empty farm name; one already chosen stays.
  const farmOf = (f: Form, donorId: string): Form => {
    const farm = donors.data?.find((d) => String(d.donor_id) === donorId)?.farm_location;
    return !f.farm_location && farm ? { farm_location: farm } : {};
  };
  const err = (k: string) => (touched ? errors[k] : undefined);
  // DEC-185: hundreds of donors; a finder shortens each list (the selects are unchanged).
  const sortedDonors = (donors.data ?? []).slice().sort((a, b) => a.tag_id.localeCompare(b.tag_id, "en", { numeric: true }));
  // DEC-198: the order's donor breed, when it asks for one, is the only breed offered.
  const orderBreed = (orderLines.data ?? []).find((l) => String(l.line_id) === form.order_line_id)?.donor_breed;
  const forOrder = ofOrderBreed(sortedDonors, orderBreed, "donor", (d) => [eff.donor_id, form.pooled_with].includes(String(d.donor_id)));
  const donorWords = (d: { tag_id: string; breed?: string | null }) => `${d.tag_id} ${d.breed ?? ""}`;
  const findDonor = useFind(forOrder.offered, donorWords, (d) => String(d.donor_id) === eff.donor_id);
  const findPooled = useFind(forOrder.offered, donorWords, (d) => String(d.donor_id) === form.pooled_with);
  const n = (k: string) => (eff[k]?.trim() ? Number(eff[k]) : null);
  const s = (k: string) => (eff[k]?.trim() ? eff[k].trim() : null);
  // A pooled session (two donors' oocytes collected together) sends both donors; its totals are the session's (DEC-94).
  const donorFields = form.pooled_with?.trim()
    ? { donor_ids: [n("donor_id"), n("pooled_with")] } : { donor_id: n("donor_id") };
  // DEC-206: a pooled donor collected for another client's order serves that order's line; the session's line is the first donor's.
  const pooledLine = form.pooled_with?.trim() && form.pooled_line && form.pooled_line !== form.order_line_id ? Number(form.pooled_line) : null;
  const body = {
    ...donorFields,
    ...(pooledLine ? { donor_order_lines: [{ donor_id: n("pooled_with"), order_line_id: pooledLine }] } : {}),
    opu_date: s("opu_date"),
    technician_id: n("technician_id"),
    laboratory_id: n("laboratory_id"),
    farm_location: s("farm_location"),
    total_follicles: n("total_follicles"),
    oocytes_recovered: n("oocytes_recovered"),
    viable_oocytes: n("viable_oocytes"),
    notes: s("notes"),
    order_line_id: n("order_line_id"),  // DEC-172: the client order line it serves, if any
  };
  const leave = () => {
    navigate("/opu"); // unsaved changes are asked about by the app's guard (useUnsavedWork)
  };

  const submit = async () => {
    setSaving(true);
    setSaveError(null);
    try {
      const { data } = await api.post<OPUSession>("/opu-sessions/", body);
      invalidateQueries("list:opu");
      invalidateQueries("count:opu");
      unsavedWork.saved();
      navigate(paths.opu(data.opu_id), { replace: true });
    } catch (e) {
      setSaveError(apiErrorMessage(e));
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <button type="button" onClick={leave} className="inline-flex items-center gap-1.5 text-sm text-[#3F4758] hover:text-[#2E3645]">
        <ArrowLeft className="h-4 w-4" aria-hidden /> OPU sessions
      </button>
      <PageHeader title="New OPU session" description="Fields marked * are required. Nothing is saved until you confirm on the review step and the server accepts it." />
      {unsavedWork.banner}

      {step === "edit" ? (
        <Panel title="Session">
          <form
            noValidate
            className="grid gap-4 sm:grid-cols-2"
            onSubmit={(e) => {
              e.preventDefault();
              setTouched(true);
              if (!Object.keys(errors).length) setStep("review");
            }}
          >
            <Field label="Donor" required error={err("donor_id")}>
              <FindInList id="opu_donor_find" query={findDonor.query} onQuery={findDonor.setQuery}
                shown={findDonor.shown.length} total={findDonor.total} what="donor" />
              <select id="opu_donor" className={cn(inputCls, "font-mono")} value={eff.donor_id ?? ""} aria-invalid={Boolean(err("donor_id"))}
                onChange={(e) => { const v = e.target.value; setForm((f) => ({ ...f, donor_id: v, ...farmOf(f, v) })); }}>
                <option value="">{donors.loading ? "Loading donors…" : "Choose a donor"}</option>
                {findDonor.shown.map((d) => (
                  <option key={d.donor_id} value={d.donor_id}>{d.tag_id}{d.breed ? ` · ${d.breed}` : ""}</option>
                ))}
              </select>
              {forOrder.note && <p className="mt-1 text-xs text-[#3F4758]" data-note="order-breed">{forOrder.note}</p>}
            </Field>
            <Field label="Pooled with (if the oocytes were collected together)" error={err("pooled_with")}>
              <FindInList id="opu_pooled_find" query={findPooled.query} onQuery={findPooled.setQuery}
                shown={findPooled.shown.length} total={findPooled.total} what="donor" />
              <select id="opu_pooled_with" className={cn(inputCls, "font-mono")} value={form.pooled_with ?? ""} onChange={set("pooled_with")} aria-invalid={Boolean(err("pooled_with"))}>
                <option value="">No: one donor</option>
                {findPooled.shown.map((d) => (
                  <option key={d.donor_id} value={d.donor_id}>{d.tag_id}{d.breed ? ` · ${d.breed}` : ""}</option>
                ))}
              </select>
            </Field>
            <Field label="Date" required error={err("opu_date")}>
              <input type="date" className={inputCls} value={form.opu_date ?? ""} max={todayIso()} onChange={set("opu_date")} aria-invalid={Boolean(err("opu_date"))} />
            </Field>
            <Field label="Operator" required error={err("technician_id")}>
              <select className={inputCls} value={form.technician_id ?? ""} onChange={set("technician_id")} required aria-invalid={Boolean(err("technician_id"))}>
                <option value="">Choose who did it</option>
                {(techs.data ?? []).filter((t) => t.active).map((t) => <option key={t.technician_id} value={t.technician_id}>{t.name}</option>)}
              </select>
            </Field>
            <Field label="Destination lab / site" hint="Where the oocytes go for IVM and IVF.">
              <select className={inputCls} value={form.laboratory_id ?? ""} onChange={set("laboratory_id")}>
                <option value="">No site</option>
                {(sites.data ?? []).filter((x) => x.active).map((x) => <option key={x.laboratory_id} value={x.laboratory_id}>{x.name}{x.site_type ? ` (${x.site_type})` : ""}</option>)}
              </select>
            </Field>
            <Field label="Farm name" hint="As written on existing records.">
              {/* SRS FR2.33: from the farms register, never typed. */}
              <FarmSelect id="opu_farm" className={inputCls} value={form.farm_location ?? ""}
                onChange={(v) => setForm((f) => ({ ...f, farm_location: v }))} />
            </Field>
            <Field label="Client order" hint="The order line this session serves. Its IVF batch and embryos follow it; an empty donor is filled from the line.">
              <OrderLineSelect id="opu_order_line" className={inputCls} value={form.order_line_id ?? ""}
                onChange={(v) => setForm((f) => ({ ...f, order_line_id: v }))}
                onPick={(line) => line?.donor_id && setForm((f) => (f.donor_id ? f : { ...f, donor_id: String(line.donor_id), ...farmOf(f, String(line.donor_id)) }))} />
            </Field>
            {form.pooled_with?.trim() && (
              <Field label="Pooled donor's order" hint="Collected for another client's order? Choose its line: the session then serves both orders. Empty: the same order as the first donor.">
                <OrderLineSelect id="opu_pooled_line" className={inputCls} value={form.pooled_line ?? ""}
                  onChange={(v) => setForm((f) => ({ ...f, pooled_line: v }))} />
              </Field>
            )}
            <Field label="Follicles aspirated" unit="count" error={err("total_follicles")}>
              <input className={inputCls} inputMode="numeric" value={form.total_follicles ?? ""} onChange={set("total_follicles")} aria-invalid={Boolean(err("total_follicles"))} />
            </Field>
            <Field label="Oocytes recovered" unit="count" error={err("oocytes_recovered")}>
              <input className={inputCls} inputMode="numeric" value={form.oocytes_recovered ?? ""} onChange={set("oocytes_recovered")} aria-invalid={Boolean(err("oocytes_recovered"))} />
            </Field>
            <Field label="Viable oocytes" unit="count" error={err("viable_oocytes")} hint="Grade the oocytes later from the session's Oocytes & IVM tab.">
              <input className={inputCls} inputMode="numeric" value={form.viable_oocytes ?? ""} onChange={set("viable_oocytes")} aria-invalid={Boolean(err("viable_oocytes"))} />
            </Field>
            <div className="sm:col-span-2">
              <Field label="Notes">
                <textarea className={cn(inputCls, "h-24 py-2")} value={form.notes ?? ""} onChange={set("notes")} />
              </Field>
            </div>
            <div className="flex gap-2 sm:col-span-2">
              <button type="submit" className="h-10 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] hover:bg-[#3a4356]">Review</button>
              <button type="button" onClick={leave} className="h-10 rounded-xl border border-[var(--border)] bg-white px-4 text-sm font-medium">Cancel</button>
            </div>
          </form>
        </Panel>
      ) : (
        <Panel title="Review before saving" description="Empty fields are saved as not recorded.">
          <DetailList
            items={[
              { label: "Donor", value: donorTag ? <span className="font-mono">{donorTag}</span> : null },
              { label: "Date", value: body.opu_date ? fmtDate(body.opu_date) : null },
              { label: "Operator", value: techs.data?.find((t) => t.technician_id === body.technician_id)?.name },
              { label: "Site", value: sites.data?.find((x) => x.laboratory_id === body.laboratory_id)?.name },
              { label: "Farm name", value: body.farm_location },
              { label: "Client order", value: orderLines.data?.find((l) => l.line_id === body.order_line_id)?.label },
              ...(pooledLine ? [{ label: "Pooled donor's order", value: orderLines.data?.find((l) => l.line_id === pooledLine)?.label }] : []),
              { label: "Follicles aspirated", value: body.total_follicles },
              { label: "Oocytes recovered", value: body.oocytes_recovered },
              { label: "Viable oocytes", value: body.viable_oocytes },
              { label: "Notes", value: body.notes },
            ]}
          />
          {saveError && <p role="alert" className="mt-4 rounded-xl border border-[#e6c0bd] bg-[#fdf6f5] px-3 py-2 text-sm text-[#9d3730]">Not saved: {saveError}</p>}
          <div className="mt-5 flex flex-wrap gap-2">
            <button type="button" onClick={submit} disabled={saving} className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] hover:bg-[#3a4356] disabled:opacity-60">
              <CheckCircle2 className="h-4 w-4" aria-hidden /> {saving ? "Saving…" : "Save session"}
            </button>
            <button type="button" onClick={() => setStep("edit")} disabled={saving} className="h-10 rounded-xl border border-[var(--border)] bg-white px-4 text-sm font-medium">Back to edit</button>
          </div>
        </Panel>
      )}
    </div>
  );
}
