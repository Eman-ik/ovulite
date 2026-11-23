import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, CheckCircle2, Lock } from "lucide-react";
import api from "@/lib/api";
import { Field } from "@/components/common/FormField";
import { inputCls, intIn } from "@/lib/forms";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { useAuth } from "@/contexts/auth";
import { animalPath, type AnimalKind } from "@/lib/entityPaths";
import { getPermissions } from "@/lib/roleRoutes";
import { useAllSites } from "@/lib/resources";
import { apiErrorMessage, invalidateQueries } from "@/lib/useApiQuery";
import { cn } from "@/lib/utils";
import ListSelect from "@/components/common/ListSelect";
import FarmSelect from "@/components/common/FarmSelect";
import { useUnsavedWork } from "@/lib/unsavedWork";

/**
 * Register a donor, sire or recipient. The record exists only once the API
 * answers 201; until then nothing on screen says it was saved. Identifiers
 * are sent exactly as typed apart from trimming the ends, so "007" stays
 * "007".
 */

type Form = Record<string, string>;

const KINDS: Array<{ kind: AnimalKind; label: string; hint: string; permission: "canEnterLabData" | "canEnterETData" }> = [
  { kind: "donor", label: "Donor", hint: "A cow whose oocytes are collected by OPU.", permission: "canEnterLabData" },
  { kind: "sire", label: "Sire", hint: "A bull whose semen fertilises oocytes in the lab.", permission: "canEnterLabData" },
  { kind: "recipient", label: "Recipient", hint: "A cow or heifer that receives an embryo.", permission: "canEnterETData" },
];

const SEMEN_TYPES = ["Conventional", "Sexed", "Unknown"];
const STATUSES: Array<[string, string]> = [
  ["Cycling", "Cycling"],
  ["Anestrus", "Anestrus"],
  ["Pregnant", "Pregnant"],
  ["Open", "Open (not pregnant)"],
  ["Culled", "Culled"],
];

function validate(kind: AnimalKind, f: Form): Record<string, string> {
  const e: Record<string, string> = {};
  if (kind === "sire") {
    if (!f.name?.trim()) e.name = "A sire needs a name.";
    // SRS FR2.32: a semen source is its stud or supplier, the bull's name and the straw batch.
    if (f.record_kind === "Semen source" && !f.semen_supplier?.trim()) e.semen_supplier = "A semen source names its stud or supplier.";
  } else if (!f.tag_id?.trim()) e.tag_id = "A tag is required.";
  if (f.birth_weight_epd?.trim() && !Number.isFinite(Number(f.birth_weight_epd))) e.birth_weight_epd = "Enter a number, e.g. 1.5 or -0.8.";
  if (kind === "recipient") {
    const p = intIn(f.parity ?? "", 0, 20);
    if (p) e.parity = p;
    const ai = intIn(f.previous_ai_count ?? "", 0, 50);
    if (ai) e.previous_ai_count = ai;
    const et = intIn(f.previous_et_count ?? "", 0, 50);
    if (et) e.previous_et_count = et;
    if (f.birth_date && f.birth_date > new Date().toISOString().slice(0, 10)) e.birth_date = "The birth date is in the future.";
  }
  return e;
}

function payload(kind: AnimalKind, f: Form): Record<string, unknown> {
  const s = (k: string) => (f[k]?.trim() ? f[k].trim() : null);
  const n = (k: string) => (f[k]?.trim() ? Number(f[k]) : null);
  // SRS FR2.1: a donor's farm; FR2.12: a sire's semen supplier, from its list.
  if (kind === "donor") return { tag_id: s("tag_id"), farm_location: s("farm_location"), breed: s("breed"), birth_weight_epd: n("birth_weight_epd"), notes: s("notes") };
  if (kind === "sire") return { name: s("name"), breed: s("breed"), semen_type: s("semen_type"), semen_supplier: s("semen_supplier"), birth_weight_epd: n("birth_weight_epd"), notes: s("notes"),
    record_kind: f.record_kind || "Animal", straw_batch: s("straw_batch") };
  return {
    tag_id: s("tag_id"),
    laboratory_id: n("laboratory_id"),
    farm_location: s("farm_location"),
    cow_or_heifer: s("cow_or_heifer"),
    breed: s("breed"),
    birth_date: s("birth_date"),
    parity: n("parity"),
    reproductive_status: s("reproductive_status"),
    reproductive_disorders: s("reproductive_disorders"),
    previous_ai_count: n("previous_ai_count"),
    previous_et_count: n("previous_et_count"),
    notes: s("notes"),
  };
}

const ENDPOINT: Record<AnimalKind, string> = { donor: "/donors/", sire: "/sires/", recipient: "/recipients/" };
const ID_KEY: Record<AnimalKind, string> = { donor: "donor_id", sire: "sire_id", recipient: "recipient_id" };

export default function RegisterAnimalPage() {
  const { user } = useAuth();
  const permissions = getPermissions(user?.role);
  const navigate = useNavigate();
  const allowed = KINDS.filter((k) => permissions[k.permission]);
  const [kind, setKind] = useState<AnimalKind | null>(allowed.length === 1 ? allowed[0].kind : null);
  const [form, setForm] = useState<Form>({});
  // SRS USE-12: asked about before leaving, and kept as a draft (with the role chosen) until saved.
  const unsavedWork = useUnsavedWork({ form: "animal-new", values: { kind, form },
    initial: { kind: allowed.length === 1 ? allowed[0].kind : null, form: {} as Form },
    onRestore: (v) => { setKind(v.kind); setForm(v.form); } });
  const [step, setStep] = useState<"edit" | "review">("edit");
  const [touched, setTouched] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const sites = useAllSites();

  const dirty = Object.values(form).some((v) => v.trim() !== "");
  const errors = kind ? validate(kind, form) : {};
  const hasErrors = Object.keys(errors).length > 0;

  if (allowed.length === 0) {
    return (
      <div className="dash-card mx-auto max-w-xl text-center">
        <Lock className="mx-auto mb-2 h-5 w-5 text-[#3F4758]" aria-hidden />
        <p className="text-sm font-semibold">Your role cannot register animals</p>
        <p className="mt-1 text-sm text-[#3F4758]">Donors and sires are registered by the lab team; recipients by the ET team.</p>
      </div>
    );
  }

  const set = (k: string) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const err = (k: string) => (touched ? errors[k] : undefined);
  const leave = () => {
    navigate("/animals"); // unsaved changes are asked about by the app's guard (useUnsavedWork)
  };

  const submit = async () => {
    if (!kind) return;
    setSaving(true);
    setSaveError(null);
    try {
      const { data } = await api.post<Record<string, unknown>>(ENDPOINT[kind], payload(kind, form));
      invalidateQueries(`list:${kind}s`);
      const id = data[ID_KEY[kind]] as number;
      unsavedWork.saved();
      navigate(animalPath(kind, id), { replace: true, state: { created: true } });
    } catch (e) {
      setSaveError(apiErrorMessage(e));
      setSaving(false);
    }
  };

  const reviewItems = kind
    ? Object.entries(payload(kind, form)).map(([k, v]) => {
        const site = k === "laboratory_id" && v != null ? sites.data?.find((s) => s.laboratory_id === v)?.name : undefined;
        return { label: k.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase()), value: v == null ? null : site ?? String(v) };
      })
    : [];

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <button type="button" onClick={leave} className="inline-flex items-center gap-1.5 text-sm text-[#3F4758] hover:text-[#2E3645]">
        <ArrowLeft className="h-4 w-4" aria-hidden /> Animal Registry
      </button>
      <PageHeader title="Register an animal" description="Fields marked * are required. Nothing is saved until you confirm on the review step and the server accepts it." />
      {unsavedWork.banner}

      <ol className="flex gap-2 text-xs font-medium text-[#3F4758]" aria-label="Steps">
        {["Role", "Details", "Review"].map((s, i) => {
          const current = (!kind && i === 0) || (kind && step === "edit" && i === 1) || (step === "review" && i === 2);
          return (
            <li key={s} aria-current={current ? "step" : undefined} className={cn("rounded-full border px-3 py-1", current ? "border-[#2E3645] bg-[#2E3645] text-[#EAF1F1]" : "border-[var(--border)] bg-white")}>
              {i + 1}. {s}
            </li>
          );
        })}
      </ol>

      <Panel title="Role">
        <div className="grid gap-3 sm:grid-cols-3">
          {KINDS.map((k) => {
            const can = permissions[k.permission];
            const on = kind === k.kind;
            return (
              <button
                key={k.kind}
                type="button"
                disabled={!can || step === "review"}
                onClick={() => {
                  if (kind !== k.kind && dirty && !window.confirm("Switching role clears the details entered so far. Continue?")) return;
                  setKind(k.kind);
                  if (kind !== k.kind) setForm({});
                  setTouched(false);
                }}
                aria-pressed={on}
                className={cn(
                  "rounded-2xl border p-4 text-left transition disabled:cursor-not-allowed disabled:opacity-50",
                  on ? "border-[#2E3645] bg-[#EEF3F6]" : "border-[var(--border)] bg-white hover:bg-[#F4F7F9]"
                )}
              >
                <p className="text-sm font-semibold text-[var(--foreground)]">{k.label}</p>
                <p className="mt-0.5 text-xs text-[#3F4758]">{can ? k.hint : `Your role cannot register ${k.label.toLowerCase()}s.`}</p>
              </button>
            );
          })}
        </div>
      </Panel>

      {kind && step === "edit" && (
        <Panel title="Details">
          <form
            noValidate
            onSubmit={(e) => {
              e.preventDefault();
              setTouched(true);
              if (!hasErrors) setStep("review");
            }}
            className="grid gap-4 sm:grid-cols-2"
          >
            {kind === "sire" ? (
              <Field label="Name" required error={err("name")} hint="Unique within your organisation.">
                <input id="sire_name" className={inputCls} value={form.name ?? ""} onChange={set("name")} aria-invalid={Boolean(err("name"))} autoFocus />
              </Field>
            ) : (
              <Field label="Tag" required error={err("tag_id")} hint="Typed exactly as on the animal; leading zeros, slashes and hyphens are kept.">
                <input id="animal_tag" className={cn(inputCls, "font-mono")} value={form.tag_id ?? ""} onChange={set("tag_id")} aria-invalid={Boolean(err("tag_id"))} autoFocus />
              </Field>
            )}
            <Field label="Breed">
              <input className={inputCls} value={form.breed ?? ""} onChange={set("breed")} />
            </Field>

            {kind === "sire" && (
              <Field label="Recorded as" hint="A semen source is the stud or supplier, the bull's name and the straw batch, without a full animal record (SRS FR2.32).">
                <select id="sire_record_kind" className={inputCls} value={form.record_kind ?? "Animal"} onChange={set("record_kind")}>
                  <option value="Animal">An animal (full record)</option>
                  <option value="Semen source">A semen source (stud, bull, straw batch)</option>
                </select>
              </Field>
            )}
            {kind === "sire" && form.record_kind === "Semen source" && (
              <Field label="Straw batch">
                <input id="sire_straw_batch" className={inputCls} value={form.straw_batch ?? ""} onChange={set("straw_batch")} />
              </Field>
            )}
            {kind === "sire" && (
              <Field label="Semen type">
                <select className={inputCls} value={form.semen_type ?? ""} onChange={set("semen_type")}>
                  <option value="">Not recorded</option>
                  {SEMEN_TYPES.map((t) => <option key={t}>{t}</option>)}
                </select>
              </Field>
            )}
            {kind === "sire" && (
              <Field label={form.record_kind === "Semen source" ? "Stud or supplier *" : "Semen supplier"} error={err("semen_supplier")} hint="From the list of semen suppliers (Settings, Lists); not typed.">
                <ListSelect listName="semen_supplier" id="semen_supplier" className={inputCls} value={form.semen_supplier ?? ""}
                  onChange={(v) => setForm((f) => ({ ...f, semen_supplier: v }))} />
              </Field>
            )}
            {kind === "donor" && (
              <Field label="Farm" hint="Where the donor is kept, from the farms register. The same tag may be at another farm (SRS FR2.1, FR2.33).">
                <FarmSelect id="donor_farm" className={inputCls} value={form.farm_location ?? ""}
                  onChange={(v) => setForm((f) => ({ ...f, farm_location: v }))} />
              </Field>
            )}
            {kind !== "recipient" && (
              <Field label="Birth weight EPD" error={err("birth_weight_epd")} hint="Expected progeny difference, in pounds.">
                <input className={inputCls} inputMode="decimal" value={form.birth_weight_epd ?? ""} onChange={set("birth_weight_epd")} aria-invalid={Boolean(err("birth_weight_epd"))} />
              </Field>
            )}

            {kind === "recipient" && (
              <>
                <Field label="Site" hint="A registered site. New records should use this.">
                  <select className={inputCls} value={form.laboratory_id ?? ""} onChange={set("laboratory_id")}>
                    <option value="">No site</option>
                    {(sites.data ?? []).filter((s) => s.active).map((s) => (
                      <option key={s.laboratory_id} value={s.laboratory_id}>{s.name}{s.site_type ? ` (${s.site_type})` : ""}</option>
                    ))}
                  </select>
                </Field>
                <Field label="Farm" hint="From the farms register (SRS FR2.33); an administrator adds a farm in Settings.">
                  <FarmSelect id="recipient_farm" className={inputCls} value={form.farm_location ?? ""}
                    onChange={(v) => setForm((f) => ({ ...f, farm_location: v }))} />
                </Field>
                <Field label="Cow or heifer">
                  <select className={inputCls} value={form.cow_or_heifer ?? ""} onChange={set("cow_or_heifer")}>
                    <option value="">Not recorded</option>
                    <option>Cow</option>
                    <option>Heifer</option>
                  </select>
                </Field>
                <Field label="Birth date" error={err("birth_date")}>
                  <input type="date" className={inputCls} value={form.birth_date ?? ""} onChange={set("birth_date")} aria-invalid={Boolean(err("birth_date"))} />
                </Field>
                <Field label="Parity" error={err("parity")} hint="Number of previous calvings, 0–20.">
                  <input className={inputCls} inputMode="numeric" value={form.parity ?? ""} onChange={set("parity")} aria-invalid={Boolean(err("parity"))} />
                </Field>
                <Field label="Reproductive status">
                  <select className={inputCls} value={form.reproductive_status ?? ""} onChange={set("reproductive_status")}>
                    <option value="">Not recorded</option>
                    {STATUSES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                  </select>
                </Field>
                <Field label="Previous AI count" error={err("previous_ai_count")} hint="Inseminations before this system, 0–50.">
                  <input className={inputCls} inputMode="numeric" value={form.previous_ai_count ?? ""} onChange={set("previous_ai_count")} aria-invalid={Boolean(err("previous_ai_count"))} />
                </Field>
                <Field label="Previous ET count" error={err("previous_et_count")} hint="Transfers before this system, 0–50.">
                  <input className={inputCls} inputMode="numeric" value={form.previous_et_count ?? ""} onChange={set("previous_et_count")} aria-invalid={Boolean(err("previous_et_count"))} />
                </Field>
                <div className="sm:col-span-2">
                  <Field label="Reproductive disorders">
                    <input className={inputCls} value={form.reproductive_disorders ?? ""} onChange={set("reproductive_disorders")} />
                  </Field>
                </div>
              </>
            )}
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
      )}

      {kind && step === "review" && (
        <Panel title="Review before saving" description="Check every value. Empty fields are saved as not recorded.">
          <DetailList items={reviewItems} />
          {saveError && (
            <p role="alert" className="mt-4 rounded-xl border border-[#e6c0bd] bg-[#fdf6f5] px-3 py-2 text-sm text-[#9d3730]">
              Not saved: {saveError}
            </p>
          )}
          <div className="mt-5 flex flex-wrap gap-2">
            <button type="button" onClick={submit} disabled={saving} className="inline-flex h-10 items-center gap-2 rounded-xl bg-[#2E3645] px-4 text-sm font-medium text-[#EAF1F1] hover:bg-[#3a4356] disabled:opacity-60">
              <CheckCircle2 className="h-4 w-4" aria-hidden /> {saving ? "Saving…" : `Save ${kind}`}
            </button>
            <button type="button" onClick={() => setStep("edit")} disabled={saving} className="h-10 rounded-xl border border-[var(--border)] bg-white px-4 text-sm font-medium">
              Back to edit
            </button>
          </div>
        </Panel>
      )}

      <p className="text-xs text-[#3F4758]">
        Registering a donor or sire needs the lab role; a recipient needs the ET role. The server enforces the same rule. <Link to="/animals" className="underline underline-offset-4">Back to the registry</Link>
      </p>
    </div>
  );
}
