import { useMemo, useState, useEffect, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useOpenOrderLines } from "@/lib/resources";
import { useUnsavedWork } from "@/lib/unsavedWork";
import api, { fetchAllPages } from "@/lib/api";
import { apiErrorDetail, invalidateQueries } from "@/lib/useApiQuery";
import SitePicker from "@/components/SitePicker";
import { goneOn } from "@/lib/animalStatus";
import type {
  Donor,
  Embryo,
  Sire,
  Recipient,
  Technician,
  Protocol,
  ETTransferDetail,
} from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { FindInList } from "@/components/common/FindInList";
import { estrusDateOf, heatDayOf } from "@/lib/heatDates";
import { useFind } from "@/lib/useFind";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { ArrowLeft, Save, Sparkles } from "lucide-react";
import { useEmbryoNames, embryoName } from "@/lib/embryoNames";

interface FormData {
  et_number: string;
  et_date: string;
  customer_id: string;
  farm_location: string;
  laboratory_id: number | null;
  recipient_id: string;
  bc_score: string;
  cl_side: string;
  cl_measure_mm: string;
  protocol_id: string;
  heat_observed: string;
  heat_day: string;
  estrus_date: string;
  embryo_id: string;
  technician_id: string;
  assistant_name: string;
  transfer_side: string;
  transfer_location: string;
  transfer_difficulty: string;
  notes: string;
  pc1_date: string;
  pc1_result: string;
  fetal_sexing: string;
}

const emptyForm: FormData = {
  et_number: "",
  et_date: "",
  customer_id: "",
  farm_location: "",
  laboratory_id: null,
  recipient_id: "",
  bc_score: "",
  cl_side: "",
  cl_measure_mm: "",
  protocol_id: "",
  heat_observed: "",
  heat_day: "",
  estrus_date: "",
  embryo_id: "",
  technician_id: "",
  assistant_name: "",
  transfer_side: "",
  transfer_location: "",
  transfer_difficulty: "",
  notes: "",
  pc1_date: "",
  pc1_result: "",
  fetal_sexing: "",
};

/** The embryos a transfer may use (Transferable, and Thawed after their thaw), and the frozen ones still to thaw. */
async function loadEmbryos(): Promise<[Embryo[], Embryo[]]> {
  const [transferable, thawed, frozen] = await Promise.all([
    fetchAllPages<Embryo>("/embryos/", { status: "Transferable" }),
    fetchAllPages<Embryo>("/embryos/", { status: "Thawed" }),
    fetchAllPages<Embryo>("/embryos/", { status: "Frozen" }),
  ]);
  return [[...transferable, ...thawed], frozen];
}

/** An open planned transfer (FR4.19): the embryo reserved for a recipient on a date. */
interface PlanRow { planned_id: number; recipient_id: number; embryo_id: number; planned_date: string }

/** Now, as a datetime-local input wants it (the browser's own time zone). */
function nowForInput(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export default function TransferFormPage() {
  const nameOf = useEmbryoNames();  // DEC-188: an embryo is named by its code
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const isEdit = id && id !== "new";

  // DEC-174: the worklist's "Record the transfer" opens the form on an order's embryo (?embryo=), and a planned one on its
  // recipient too (?recipient=, DEC-202): a reserved embryo is offered only for her.
  const [search] = useSearchParams();
  const [start] = useState<FormData>(() => (isEdit ? emptyForm : { ...emptyForm, embryo_id: search.get("embryo") ?? "", recipient_id: search.get("recipient") ?? "" }));
  const [form, setForm] = useState<FormData>(start);
  // What the form held when it opened: empty for a new transfer, the record once loaded for an edit (SRS USE-12).
  const [loaded, setLoaded] = useState<FormData | null>(isEdit ? null : start);
  const unsavedWork = useUnsavedWork({ form: isEdit ? `transfer-edit-${id}` : "transfer-new", values: form,
    initial: loaded ?? start, onRestore: setForm, ready: loaded !== null });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [initialLoading, setInitialLoading] = useState(false);
  // The version this form read (SRS REL-8): the save is refused, saying who changed it, if someone saved since.
  const [readVersion, setReadVersion] = useState<number | null>(null);
  // Embryos the lab marked Transferable, plus, when editing, the transfer's own embryo (already Transferred).
  const [embryos, setEmbryos] = useState<Embryo[]>([]);
  // Frozen embryos are transferred only after their thaw is recorded (SRS FR3.20, BR3.20, migration 029).
  const [frozenEmbryos, setFrozenEmbryos] = useState<Embryo[]>([]);
  const [thaw, setThaw] = useState({ embryo_id: "", thawed_at: nowForInput(), survived: "yes" });
  const [thawNote, setThawNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [thawing, setThawing] = useState(false);
  const [currentEmbryo, setCurrentEmbryo] = useState<Embryo | null>(null);
  const [embryoLoadError, setEmbryoLoadError] = useState("");
  // Reminders the server attached to a saved transfer (for example a pregnancy with no recorded outcome, FR4.15).
  const [notices, setNotices] = useState<string[]>([]);
  const [savedId, setSavedId] = useState<number | null>(null);
  // An ET number, once recorded, cannot be removed (SRS FR2.3); only records saved without one may stay without one.
  const [hadEtNumber, setHadEtNumber] = useState(false);
  // Open planned transfers and the embryos they reserve (FR4.19); the chosen recipient's latest evaluation (FR4.18).
  const [plans, setPlans] = useState<PlanRow[]>([]);
  const [reserved, setReserved] = useState<Embryo[]>([]);
  const [evaluation, setEvaluation] = useState<{ date: string; eligibility: string | null } | null>(null);

  // Reference data
  const [donors, setDonors] = useState<Donor[]>([]);
  const [sires, setSires] = useState<Sire[]>([]);
  const [recipients, setRecipients] = useState<Recipient[]>([]);
  const [technicians, setTechnicians] = useState<Technician[]>([]);
  const [protocols, setProtocols] = useState<Protocol[]>([]);

  // Load reference data
  useEffect(() => {
    let cancelled = false;

    // Every page of each list: the API gives at most 100 rows a page, and the programme has several hundred
    // recipients and donors. Only the first page used to be read, so most animals could not be chosen here.
    Promise.all([
      fetchAllPages<Donor>("/donors/"),
      fetchAllPages<Sire>("/sires/"),
      fetchAllPages<Recipient>("/recipients/"),
      fetchAllPages<Technician>("/technicians/"),
      fetchAllPages<Protocol>("/protocols/"),
    ])
      .then(([donorRows, sireRows, recipientRows, technicianRows, protocolRows]) => {
        if (cancelled) return;
        setDonors(donorRows);
        setSires(sireRows);
        setRecipients(recipientRows);
        setTechnicians(technicianRows);
        setProtocols(protocolRows);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        const msg =
          err instanceof Error
            ? err.message
            : "Failed to load donors, sires, recipients, technicians, and protocols";
        setError(msg);
      });

    loadEmbryos()
      .then(([ready, frozen]) => { if (!cancelled) { setEmbryos(ready); setFrozenEmbryos(frozen); } })
      .catch((err: unknown) => { if (!cancelled) setEmbryoLoadError(apiErrorDetail(err) ?? "Embryos could not be loaded"); });

    // Planned transfers (FR4.19): a reserved embryo is offered only for its own recipient.
    Promise.all([
      api.get<PlanRow[]>("/vet/planned-transfers"),
      fetchAllPages<Embryo>("/embryos/", { status: "Assigned" }),
    ])
      .then(([planRows, assigned]) => { if (!cancelled) { setPlans(planRows.data); setReserved(assigned); } })
      .catch(() => { /* without the plans the server still refuses another recipient's reserved embryo */ });

    return () => {
      cancelled = true;
    };
  }, []);

  // Load existing record for edit
  useEffect(() => {
    if (!isEdit) return;

    let cancelled = false;

    const loadTransfer = async () => {
      setInitialLoading(true);
      setError("");
      try {
        const res = await api.get<ETTransferDetail>(`/transfers/${id}`);
        if (cancelled) return;
        const t = res.data;
        setHadEtNumber(t.et_number != null);
        setReadVersion(t.version ?? null);

        const values: FormData = {
          et_number: t.et_number?.toString() ?? "",
          et_date: t.et_date ?? "",
          customer_id: t.customer_id ?? "",
          farm_location: t.farm_location ?? "",
          laboratory_id: t.laboratory_id ?? null,
          recipient_id: t.recipient_id?.toString() ?? "",
          bc_score: t.bc_score?.toString() ?? "",
          cl_side: t.cl_side ?? "",
          cl_measure_mm: t.cl_measure_mm?.toString() ?? "",
          protocol_id: t.protocol_id?.toString() ?? "",
          heat_observed:
            t.heat_observed === null ? "" : t.heat_observed ? "true" : "false",
          heat_day: t.heat_day?.toString() ?? "",
          estrus_date: t.estrus_date ?? "",
          embryo_id: t.embryo_id?.toString() ?? "",
          technician_id: t.technician_id?.toString() ?? "",
          assistant_name: t.assistant_name ?? "",
          transfer_side: t.transfer_side ?? "",
          transfer_location: t.transfer_location ?? "",
          transfer_difficulty: t.transfer_difficulty ?? "",
          notes: t.notes ?? "",
          pc1_date: t.pc1_date ?? "",
          pc1_result: t.pc1_result ?? "",
          fetal_sexing: t.fetal_sexing ?? "",
        };
        setForm(values);
        setLoaded(values);

        if (t.embryo_id) {
          const embryoRes = await api.get<Embryo>(`/embryos/${t.embryo_id}`);
          if (cancelled) return;
          setCurrentEmbryo(embryoRes.data);
        }
      } catch (err: unknown) {
        if (cancelled) return;
        const msg =
          err instanceof Error ? err.message : "Failed to load transfer record";
        setError(msg);
      } finally {
        if (!cancelled) setInitialLoading(false);
      }
    };

    void loadTransfer();

    return () => {
      cancelled = true;
    };
  }, [id, isEdit]);

  const embryoOptions = useMemo(() => {
    // An embryo reserved for a planned transfer is offered only for that plan's recipient (FR4.19).
    const planOf = (embryoId: number) => plans.find((p) => p.embryo_id === embryoId);
    const list = [...embryos, ...reserved].filter((e) => {
      const plan = planOf(e.embryo_id);
      return !plan || String(plan.recipient_id) === form.recipient_id;
    });
    if (currentEmbryo && !list.some((e) => e.embryo_id === currentEmbryo.embryo_id)) list.unshift(currentEmbryo);
    return list;
  }, [embryos, reserved, plans, currentEmbryo, form.recipient_id]);
  const recipientPlan = plans.find((p) => String(p.recipient_id) === form.recipient_id) ?? null;

  /** Choosing the recipient: her planned embryo is chosen if none is yet, and her latest evaluation is read (FR4.18). */
  const chooseRecipient = (value: string) => {
    const plan = plans.find((p) => String(p.recipient_id) === value);
    setForm((f) => ({ ...f, recipient_id: value, embryo_id: plan && !f.embryo_id ? String(plan.embryo_id) : f.embryo_id }));
    setEvaluation(null);
    if (!value) return;
    api.get<{ evaluation_date: string; eligibility: string | null }[]>(`/vet/recipients/${value}/evaluations`)
      .then((r) => {
        const latest = [...r.data].sort((a, b) => (a.evaluation_date < b.evaluation_date ? 1 : -1))[0];
        setEvaluation(latest ? { date: latest.evaluation_date, eligibility: latest.eligibility } : null);
      })
      .catch(() => setEvaluation(null));
  };
  const chosenEmbryo = embryoOptions.find((e) => String(e.embryo_id) === form.embryo_id) ?? null;
  // DEC-174 (the owner's option A): an order's embryo goes to a recipient of the breed the order asks for; only those
  // are offered (the one chosen stays shown), and the server refuses another recorded breed.
  const openLines = useOpenOrderLines();
  const embryoOrder = chosenEmbryo?.order_line_id
    ? (openLines.data ?? []).find((l) => l.line_id === chosenEmbryo.order_line_id) ?? null : null;
  const wantedBreed = embryoOrder?.recipient_breed?.trim() || null;
  const sameBreed = (breed: string | null | undefined) => (breed ?? "").trim().toLowerCase() === (wantedBreed ?? "").toLowerCase();
  const offeredRecipients = wantedBreed
    ? recipients.filter((r) => sameBreed(r.breed) || String(r.recipient_id) === form.recipient_id) : recipients;
  const chosenRecipient = recipients.find((r) => String(r.recipient_id) === form.recipient_id) ?? null;
  const wrongBreed = wantedBreed && chosenRecipient?.breed && !sameBreed(chosenRecipient.breed) ? chosenRecipient.breed : null;
  // FR4.27: on natural heat the observed estrus date is required, and the server fills the heat day from it.
  const naturalHeat = protocols.find((p) => String(p.protocol_id) === form.protocol_id)?.protocol_type === "Natural heat";
  const missingInputs = [!form.bc_score.trim() && "BCS", !form.heat_day.trim() && !form.estrus_date && "heat day"].filter(
    (name): name is string => Boolean(name));
  const donorTag = (donorId: number | null) => donors.find((d) => d.donor_id === donorId)?.tag_id ?? null;
  const sireName = (sireId: number | null) => sires.find((s) => s.sire_id === sireId)?.name ?? null;
  // A frozen embryo once thawed is offered as thawed, not frozen (DEC-192).
  const keptAs = (e: Embryo) => (e.status === "Thawed" ? "Frozen, thawed" : e.fresh_or_frozen);
  const embryoLabel = (e: Embryo) =>
    [`Embryo ${embryoName(e)}`, donorTag(e.donor_id) && `donor ${donorTag(e.donor_id)}`,
     e.stage != null && `stage ${e.stage}`, e.grade != null && `grade ${e.grade}`, keptAs(e)]
      .filter(Boolean).join(" · ");
  // DEC-185: hundreds of recipients and frozen embryos; a finder shortens each list (the select is unchanged).
  const findRecipient = useFind(offeredRecipients, (r) => `${r.tag_id} ${r.farm_location ?? ""}`,
    (r) => String(r.recipient_id) === form.recipient_id);
  const findFrozen = useFind(frozenEmbryos, embryoLabel, (e) => String(e.embryo_id) === thaw.embryo_id);

  // SRS FR5.6 (Phase 4e): the estimate from what this new form holds, before it is saved. Only what was entered goes.
  const formEstimate = (() => {
    const num = (v: string) => (v.trim() === "" ? undefined : Number(v));
    const values: Record<string, unknown> = {
      et_date: form.et_date || undefined, embryo_id: num(form.embryo_id), protocol_id: num(form.protocol_id),
      technician_id: num(form.technician_id), cl_measure_mm: num(form.cl_measure_mm), bc_score: num(form.bc_score),
      heat_day: num(form.heat_day), cl_side: form.cl_side || undefined, customer_id: form.customer_id.trim() || undefined,
    };
    const entered = Object.fromEntries(Object.entries(values).filter(([, v]) => v !== undefined && !Number.isNaN(v)));
    return `/ai/pregnancy-prediction?form=${encodeURIComponent(JSON.stringify(entered))}`;
  })();

  const set = (field: keyof FormData) => (
    e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>
  ) => setForm((prev) => ({ ...prev, [field]: e.target.value }));

  // DEC-199: the heat day and the estrus date are one fact; whichever is entered sets the other, and a changed transfer
  // date recounts from the one entered (from the estrus date when the record holds both). One that cannot be worked out
  // yet is left empty, never guessed.
  const [heatFrom, setHeatFrom] = useState<"day" | "date" | null>(null);
  const setHeatDay = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;
    setHeatFrom("day");
    setForm((f) => ({ ...f, heat_day: value, estrus_date: estrusDateOf(value, f.et_date) }));
  };
  const setEstrusDate = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;
    setHeatFrom("date");
    setForm((f) => ({ ...f, estrus_date: value, heat_day: heatDayOf(value, f.et_date) }));
  };
  const setTransferDate = (e: React.ChangeEvent<HTMLInputElement>) => {
    const value = e.target.value;
    setForm((f) => ({
      ...f, et_date: value,
      ...(heatFrom === "day" ? { estrus_date: estrusDateOf(f.heat_day, value) }
        : f.estrus_date ? { heat_day: heatDayOf(f.estrus_date, value) } : {}),
    }));
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setSaving(true);

    try {
      // Validate required fields
      if (!form.et_date) {
        setError("ET Date is required");
        setSaving(false);
        return;
      }

      // SRS FR2.3, FR2.16: a recorded ET number cannot be removed; older records saved without one stay editable. A new
      // transfer's number is the next one, given by the server (DEC-178).
      if (isEdit && !form.et_number && hadEtNumber) {
        setError("The ET number cannot be removed");
        setSaving(false);
        return;
      }

      // SRS BR4.3: a transfer without a recipient is refused. Older records may lack one and stay editable.
      if (!isEdit && !form.recipient_id) {
        setError("Recipient is required for a new transfer");
        setSaving(false);
        return;
      }

      if (form.cl_measure_mm) {
        const cl = parseFloat(form.cl_measure_mm);
        if (isNaN(cl) || cl < 0 || cl > 50) {
          setError("CL measure must be between 0 and 50 mm");
          setSaving(false);
          return;
        }
      }

      // Build transfer payload
      const payload: Record<string, unknown> = {
        et_date: form.et_date,
      };
      if (isEdit && form.et_number) payload.et_number = parseInt(form.et_number);
      if (form.customer_id) payload.customer_id = form.customer_id;
      if (form.laboratory_id !== null) payload.laboratory_id = form.laboratory_id;
      if (form.recipient_id)
        payload.recipient_id = parseInt(form.recipient_id);
      if (form.bc_score) payload.bc_score = parseFloat(form.bc_score);
      if (form.cl_side) payload.cl_side = form.cl_side;
      if (form.cl_measure_mm)
        payload.cl_measure_mm = parseFloat(form.cl_measure_mm);
      if (form.protocol_id) payload.protocol_id = parseInt(form.protocol_id);
      // SRS FR2.16: Unknown is a value too. Sent as null, so an edit can set a recorded Yes or No back to Unknown;
      // leaving the field out kept the old answer.
      payload.heat_observed = form.heat_observed === "" ? null : form.heat_observed === "true";
      if (form.heat_day) payload.heat_day = parseInt(form.heat_day);
      if (form.estrus_date) payload.estrus_date = form.estrus_date;
      // The embryo is chosen, never written here: the lab owns embryo records (DEC-82).
      payload.embryo_id = form.embryo_id ? parseInt(form.embryo_id) : null;
      if (form.technician_id)
        payload.technician_id = parseInt(form.technician_id);
      if (form.assistant_name) payload.assistant_name = form.assistant_name;
      // SRS FR4.3 (Phase 4d): sent as null when cleared, so an edit can remove one.
      for (const key of ["transfer_side", "transfer_location", "transfer_difficulty", "notes"] as const) {
        if (form[key].trim() || isEdit) payload[key] = form[key].trim() || null;
      }
      if (form.pc1_date) payload.pc1_date = form.pc1_date;
      if (form.pc1_result) payload.pc1_result = form.pc1_result;
      // SRS FR4.25: fetal sex only on a Pregnant result; cleared when the result is not Pregnant.
      if (form.fetal_sexing || isEdit) payload.fetal_sexing = form.pc1_result === "Pregnant" && form.fetal_sexing ? form.fetal_sexing : null;

      const saved = isEdit
        ? await api.put<{ transfer_id: number; notices?: string[]; timing_flags?: string[]; field_warnings?: string[] }>(`/transfers/${id}`, payload,
            readVersion != null ? { params: { version: readVersion } } : undefined)
        : await api.post<{ transfer_id: number; notices?: string[]; timing_flags?: string[]; field_warnings?: string[] }>("/transfers/", payload);
      // Lists cached earlier in the session (the ET numbers screens show) include it from now on, as other forms do.
      invalidateQueries("list:transfers");
      unsavedWork.saved();

      // A reminder from the server, or implausible timing (FR3.14), never stops the save: it is shown before leaving,
      // so it is read rather than lost.
      const attention = [...(saved.data.notices ?? []), ...(saved.data.timing_flags ?? []), ...(saved.data.field_warnings ?? [])];
      if (attention.length) {
        setNotices(attention);
        setSavedId(saved.data.transfer_id);
        return;
      }
      navigate("/transfers/manage");
    } catch (err: unknown) {
      // The server's own reason (for example which transfer keeps a recipient unavailable), not a status code.
      setError(apiErrorDetail(err) ?? (err instanceof Error ? err.message : "Save failed"));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex items-center gap-4">
        <Button variant="ghost" size="sm" onClick={() => navigate("/transfers/manage")}>
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back
        </Button>
        <h2 className="text-2xl font-bold">
          {isEdit ? "Edit Transfer" : "New ET Transfer"}
        </h2>
      </div>

      {unsavedWork.banner}

      <form onSubmit={handleSubmit} className="space-y-6">
        {initialLoading && (
          <div className="rounded-md bg-muted p-3 text-sm text-muted-foreground">
            Loading transfer details...
          </div>
        )}

        {/* Transfer Info */}
        <Card>
          <CardHeader>
            <CardTitle>Transfer Information</CardTitle>
            <CardDescription>Basic ET transfer details</CardDescription>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {isEdit ? (
              <div className="space-y-2">
                <Label htmlFor="et_number">ET Number{hadEtNumber ? " *" : ""}</Label>
                <Input
                  id="et_number"
                  type="number"
                  value={form.et_number}
                  onChange={set("et_number")}
                />
              </div>
            ) : (
              <div className="space-y-2">
                <span className="text-sm font-medium">ET Number</span>
                <p className="flex h-9 items-center text-sm text-[#2E3645]" data-et-number="next">Given when saved: the next ET number</p>
              </div>
            )}
            <div className="space-y-2">
              <Label htmlFor="et_date">
                ET Date <span className="text-destructive">*</span>
              </Label>
              <Input
                id="et_date"
                type="date"
                required
                value={form.et_date}
                onChange={setTransferDate}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="laboratory_id">Site</Label>
              <SitePicker
                id="laboratory_id"
                value={form.laboratory_id}
                legacyText={form.farm_location || null}
                onChange={(laboratory_id) => setForm((f) => ({ ...f, laboratory_id }))}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="technician_id">Technician</Label>
              <Select
                id="technician_id"
                value={form.technician_id}
                onChange={set("technician_id")}
              >
                <option value="">Select...</option>
                {technicians.filter((t) => t.active || String(t.technician_id) === form.technician_id).map((t) => (
                  <option key={t.technician_id} value={t.technician_id}>
                    {t.name}
                  </option>
                ))}
              </Select>
            </div>
            {/* SRS FR4.3: the transfer's side, location in the tract, difficulty and notes; all optional. */}
            <div className="space-y-2">
              <Label htmlFor="transfer_side">Side transferred to</Label>
              <Select id="transfer_side" value={form.transfer_side} onChange={set("transfer_side")}>
                <option value="">Not recorded</option>
                <option value="Left">Left</option>
                <option value="Right">Right</option>
              </Select>
            </div>
            {/* The review's #21 (DEC-206): the fields seldom written are folded, open when one holds a value. */}
            <details className="sm:col-span-2 lg:col-span-3" open={isEdit || Boolean(form.customer_id || form.assistant_name || form.transfer_location || form.transfer_difficulty || form.notes)} data-transfer-more>
              <summary className="cursor-pointer text-sm font-medium">More details: customer, assistant, location, difficulty, notes</summary>
              <div className="mt-3 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                <div className="space-y-2">
                  <Label htmlFor="customer_id">Customer</Label>
                  <Input id="customer_id" value={form.customer_id} onChange={set("customer_id")} />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="assistant_name">Assistant</Label>
                  <Input id="assistant_name" value={form.assistant_name} onChange={set("assistant_name")} />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="transfer_location">Location</Label>
                  <Input id="transfer_location" maxLength={100} placeholder="For example, uterine horn, upper third"
                    value={form.transfer_location} onChange={set("transfer_location")} />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="transfer_difficulty">Difficulty</Label>
                  <Input id="transfer_difficulty" maxLength={100} placeholder="For example, easy; cervix hard to pass"
                    value={form.transfer_difficulty} onChange={set("transfer_difficulty")} />
                </div>
                <div className="space-y-2 sm:col-span-2 lg:col-span-3">
                  <Label htmlFor="transfer_notes">Notes</Label>
                  <textarea id="transfer_notes" rows={2} maxLength={5000} value={form.notes}
                    onChange={(e) => setForm((prev) => ({ ...prev, notes: e.target.value }))}
                    className="flex w-full rounded-md border border-input bg-background px-3 py-2 text-sm" />
                </div>
              </div>
            </details>
          </CardContent>
        </Card>

        {/* Recipient & CL */}
        <Card>
          <CardHeader>
            <CardTitle>Recipient & Corpus Luteum</CardTitle>
          </CardHeader>
          <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="space-y-2">
              <Label htmlFor="recipient_id">Recipient{isEdit ? "" : " *"}</Label>
              <FindInList id="recipient_find" query={findRecipient.query} onQuery={findRecipient.setQuery}
                shown={findRecipient.shown.length} total={findRecipient.total} what="recipient" />
              <Select
                id="recipient_id"
                value={form.recipient_id}
                onChange={(e) => chooseRecipient(e.target.value)}
              >
                <option value="">Select...</option>
                {findRecipient.shown.map((r) => {
                  const gone = goneOn(r, form.et_date);  // FR2.27: not offered on or after her status date
                  return (
                    <option key={r.recipient_id} value={r.recipient_id} disabled={gone !== null && String(r.recipient_id) !== form.recipient_id}>
                      {r.tag_id}
                      {r.farm_location ? ` (${r.farm_location})` : ""}
                      {gone ? ` (${gone})` : ""}
                    </option>
                  );
                })}
              </Select>
              {wantedBreed && (
                <p className="text-xs text-[#3F4758]" data-note="order-breed">
                  {embryoOrder?.label}: {wantedBreed} recipients only ({offeredRecipients.length} offered
                  {recipients.length - offeredRecipients.length ? `; ${recipients.length - offeredRecipients.length} of another or unrecorded breed left out` : ""}).
                </p>
              )}
              {wrongBreed && (
                <p className="text-xs font-medium text-[#9d3730]" role="alert" data-note="wrong-breed">
                  This recipient is {wrongBreed}; the order asks for {wantedBreed}. Saving is refused.
                </p>
              )}
              {recipientPlan && (
                <p className="text-xs text-[#3F4758]" data-note="planned">
                  Planned transfer on {recipientPlan.planned_date} with embryo {nameOf(recipientPlan.embryo_id)}, reserved for her (FR4.19).
                </p>
              )}
              {evaluation?.eligibility === "Not Recommended" && (
                <p className="text-xs font-medium text-[#7a5a12]" role="note" data-note="not-recommended">
                  Evaluated Not Recommended on {evaluation.date}. Saving asks for the reason the transfer goes ahead (FR4.18).
                </p>
              )}
            </div>
            <div className="space-y-2">
              <Label htmlFor="bc_score">BC Score</Label>
              <Input
                id="bc_score"
                type="number"
                step="0.25"
                min="1"
                max="5"
                value={form.bc_score}
                onChange={set("bc_score")}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="cl_side">CL Side</Label>
              <Select
                id="cl_side"
                value={form.cl_side}
                onChange={set("cl_side")}
              >
                <option value="">Select...</option>
                <option value="Left">Left</option>
                <option value="Right">Right</option>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="cl_measure_mm">CL Measure (mm)</Label>
              <Input
                id="cl_measure_mm"
                type="number"
                step="0.01"
                min="0"
                max="50"
                value={form.cl_measure_mm}
                onChange={set("cl_measure_mm")}
                placeholder="10-30 typical"
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="protocol_id">Protocol</Label>
              <Select
                id="protocol_id"
                value={form.protocol_id}
                onChange={set("protocol_id")}
              >
                <option value="">Select...</option>
                {protocols.filter((p) => p.active !== false || String(p.protocol_id) === form.protocol_id).map((p) => (
                  <option key={p.protocol_id} value={p.protocol_id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="heat_observed">Heat Observed</Label>
              <Select
                id="heat_observed"
                value={form.heat_observed}
                onChange={set("heat_observed")}
              >
                <option value="">Unknown</option>
                <option value="true">Yes</option>
                <option value="false">No</option>
              </Select>
            </div>
            <div className="space-y-2">
              <Label htmlFor="heat_day">Heat Day (days from estrus to transfer)</Label>
              <Input
                id="heat_day"
                type="number"
                value={form.heat_day}
                onChange={setHeatDay}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="estrus_date">Estrus (heat) date{naturalHeat ? " *" : ""}</Label>
              <Input
                id="estrus_date"
                type="date"
                value={form.estrus_date}
                onChange={setEstrusDate}
                required={naturalHeat}
              />
              <p className="text-xs text-[#3F4758]" data-note={naturalHeat ? "natural-heat" : "heat-linked"}>
                {naturalHeat ? "Natural heat: the observed estrus date is required. " : ""}Enter this or the heat day: the other is worked out from the ET date.
              </p>
            </div>
          </CardContent>
        </Card>

        {/* Embryo: chosen from the lab's records, never written here (DEC-82, FR4.2) */}
        <Card>
          <CardHeader>
            <CardTitle>Embryo</CardTitle>
            <CardDescription>
              Choose an embryo the laboratory has recorded as Transferable, or a frozen one once its thaw is recorded
              below. Its details come from the lab's record and are not edited here.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="space-y-2">
              <Label htmlFor="embryo_id">Embryo</Label>
              <Select id="embryo_id" value={form.embryo_id} onChange={set("embryo_id")}>
                <option value="">None recorded</option>
                {embryoOptions.map((e) => (
                  <option key={e.embryo_id} value={e.embryo_id}>
                    {embryoLabel(e)}
                  </option>
                ))}
              </Select>
              {embryoOptions.length === 0 && !embryoLoadError && (
                <p className="text-xs text-muted-foreground">
                  No embryo is recorded as Transferable. The laboratory records embryos and marks them ready.
                </p>
              )}
              {embryoLoadError && <p className="text-xs text-destructive">{embryoLoadError}</p>}
            </div>
            {/* Kept while it has a note to show: thawing the last frozen embryo must not hide its confirmation. */}
            {(frozenEmbryos.length > 0 || thawNote) && (
              <fieldset className="space-y-3 rounded-md border p-3">
                <legend className="px-1 text-sm font-medium">Thaw a frozen embryo</legend>
                <p className="text-xs text-muted-foreground">
                  A frozen embryo is transferred only after its thaw is recorded (FR3.20). One that survives can then be
                  chosen above; one that does not is recorded as discarded.
                </p>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <div className="space-y-1">
                    <Label htmlFor="thaw_embryo_id">Frozen embryo</Label>
                    <FindInList id="thaw_embryo_find" query={findFrozen.query} onQuery={findFrozen.setQuery}
                      shown={findFrozen.shown.length} total={findFrozen.total} what="frozen embryo" by="number or donor" />
                    <Select id="thaw_embryo_id" value={thaw.embryo_id}
                      onChange={(e) => setThaw((t) => ({ ...t, embryo_id: e.target.value }))}>
                      <option value="">Choose…</option>
                      {findFrozen.shown.map((e) => <option key={e.embryo_id} value={e.embryo_id}>{embryoLabel(e)}</option>)}
                    </Select>
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="thaw_at">Thawed at</Label>
                    <Input id="thaw_at" type="datetime-local" value={thaw.thawed_at}
                      onChange={(e) => setThaw((t) => ({ ...t, thawed_at: e.target.value }))} />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="thaw_survived">Survived the thaw</Label>
                    <Select id="thaw_survived" value={thaw.survived}
                      onChange={(e) => setThaw((t) => ({ ...t, survived: e.target.value }))}>
                      <option value="yes">Yes</option>
                      <option value="no">No: a failed thaw</option>
                    </Select>
                  </div>
                </div>
                <Button id="thawBtn" type="button" size="sm" variant="outline" disabled={!thaw.embryo_id || !thaw.thawed_at || thawing}
                  onClick={async () => {
                    setThawing(true);
                    setThawNote(null);
                    try {
                      const id = Number(thaw.embryo_id);
                      await api.post(`/embryos/${id}/thaw`, {
                        thawed_at: new Date(thaw.thawed_at).toISOString(), survived: thaw.survived === "yes",
                      });
                      const [ready, frozen] = await loadEmbryos();
                      setEmbryos(ready);
                      setFrozenEmbryos(frozen);
                      setThaw({ embryo_id: "", thawed_at: nowForInput(), survived: "yes" });
                      if (thaw.survived === "yes") {
                        setForm((f) => ({ ...f, embryo_id: String(id) }));
                        setThawNote({ ok: true, text: `Embryo ${nameOf(id)}'s thaw is recorded; it is chosen above.` });
                      } else {
                        setThawNote({ ok: true, text: `Recorded as a failed thaw: embryo ${nameOf(id)} is discarded.` });
                      }
                    } catch (err: unknown) {
                      setThawNote({ ok: false, text: apiErrorDetail(err) ?? "The thaw could not be recorded" });
                    } finally {
                      setThawing(false);
                    }
                  }}>
                  {thawing ? "Recording…" : "Record thaw"}
                </Button>
                {thawNote && (
                  <p className={`text-xs ${thawNote.ok ? "text-muted-foreground" : "text-destructive"}`}>{thawNote.text}</p>
                )}
              </fieldset>
            )}
            {chosenEmbryo && (
              <dl className="grid grid-cols-2 gap-x-6 gap-y-2 text-sm sm:grid-cols-3">
                <div><dt className="text-muted-foreground">Donor</dt><dd>{donorTag(chosenEmbryo.donor_id) ?? "Not recorded"}</dd></div>
                <div><dt className="text-muted-foreground">Sire</dt><dd>{sireName(chosenEmbryo.sire_id) ?? "Not recorded"}</dd></div>
                <div><dt className="text-muted-foreground">Stage</dt><dd>{chosenEmbryo.stage ?? "Not recorded"}</dd></div>
                <div><dt className="text-muted-foreground">Grade</dt><dd>{chosenEmbryo.grade ?? "Not recorded"}</dd></div>
                <div><dt className="text-muted-foreground">Fresh or frozen</dt><dd>{keptAs(chosenEmbryo) ?? "Not recorded"}</dd></div>
                <div><dt className="text-muted-foreground">Cane</dt><dd>{chosenEmbryo.cane_number ?? "Not recorded"}</dd></div>
              </dl>
            )}
          </CardContent>
        </Card>

        {/* Outcome. A new transfer's check is not done yet (#21, DEC-206): folded unless already recorded. */}
        <Card>
          <details open={isEdit || Boolean(form.pc1_date || form.pc1_result)} data-transfer-outcome>
          <summary className="cursor-pointer list-none">
          <CardHeader>
            <CardTitle>Pregnancy Check (Outcome)</CardTitle>
            <CardDescription>
              Only fill after pregnancy check is performed{isEdit ? "" : ": usually later, on Pregnancy checks › Enter results"}
            </CardDescription>
          </CardHeader>
          </summary>
          <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div className="space-y-2">
              <Label htmlFor="pc1_date">1st PC Date</Label>
              <Input
                id="pc1_date"
                type="date"
                value={form.pc1_date}
                onChange={set("pc1_date")}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="pc1_result">1st PC Result</Label>
              <Select
                id="pc1_result"
                value={form.pc1_result}
                onChange={set("pc1_result")}
              >
                <option value="">Not checked yet</option>
                <option value="Pregnant">Pregnant</option>
                <option value="Open">Open</option>
                <option value="Recheck">Recheck</option>
              </Select>
            </div>
            {form.pc1_result === "Pregnant" && (
              <div className="space-y-2">
                <Label htmlFor="fetal_sexing">Fetal sex</Label>
                <Select id="fetal_sexing" value={form.fetal_sexing} onChange={set("fetal_sexing")}>
                  <option value="">Not recorded</option>
                  <option value="Female">Female</option>
                  <option value="Male">Male</option>
                  <option value="Not determined">Not determined</option>
                </Select>
              </div>
            )}
          </CardContent>
          </details>
        </Card>

        {notices.length > 0 && (
          <div role="status" className="space-y-2 rounded-md border border-[#7a5a12]/30 bg-[#7a5a12]/10 p-3 text-sm text-[#2E3645]">
            <p className="font-medium">The transfer is saved. {notices.length === 1 ? "One thing needs" : `${notices.length} things need`} attention:</p>
            {notices.map((n) => <p key={n}>{n}</p>)}
            <div className="flex gap-3 pt-1">
              {savedId !== null && (
                <Button type="button" size="sm" onClick={() => navigate(`/transfers/${savedId}`)}>Open the transfer</Button>
              )}
              <Button type="button" size="sm" variant="outline" onClick={() => navigate("/transfers/manage")}>Back to records</Button>
            </div>
          </div>
        )}

        {/* The Must gaps, step 20a: BCS and heat day are optional (FR2.16) but often left blank (41% and 27% of the
            imported transfers), and the pregnancy estimate uses both. Said before saving; never a reason to refuse.
            BCS is scored in quarter points (513 imported transfers: 2.75 to 3.75); a 0.5 step made the browser refuse
            to save any of them. */}
        {missingInputs.length > 0 && savedId === null && (
          <div role="note" data-note="missing-inputs" className="rounded-md border border-[var(--border)] bg-white p-3 text-sm text-[#2E3645]">
            <p>
              <span className="font-medium">Not recorded: {missingInputs.join(" and ")}.</span> The transfer can be saved
              without {missingInputs.length === 1 ? "it" : "them"}, and a blank stays blank, never a zero. The pregnancy
              estimate uses BCS and heat day; heat day is one of its five key inputs, and an estimate missing more than
              two of those is refused.
            </p>
          </div>
        )}

        {/* Error + Submit */}
        {error && (
          <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
            {error}
          </div>
        )}
        <div className="flex justify-end gap-3">
          {isEdit && id ? (
            // SRS FR5.6: the estimate, pre-filled from this transfer's saved record and stored against it (FR5.5).
            <Link
              to={`/ai/pregnancy-prediction?transfer=${id}`}
              className="mr-auto inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-sm font-medium hover:bg-black/[0.03]"
            >
              <Sparkles className="h-4 w-4" aria-hidden /> Estimate pregnancy chance
            </Link>
          ) : (
            // SRS FR5.6: before saving, in a new tab, so this form keeps what was typed. The estimate is not linked.
            <Link
              id="estimateFromForm"
              to={formEstimate}
              target="_blank"
              rel="noopener noreferrer"
              className="mr-auto inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-sm font-medium hover:bg-black/[0.03]"
            >
              <Sparkles className="h-4 w-4" aria-hidden /> Estimate pregnancy chance (new tab)
            </Link>
          )}
          <Button
            type="button"
            variant="outline"
            onClick={() => navigate("/transfers/manage")}
          >
            Cancel
          </Button>

          <Button id="saveBtn" type="submit" disabled={saving || savedId !== null}>
            <Save className="mr-2 h-4 w-4" />
            {saving ? "Saving..." : isEdit ? "Update Transfer" : "Create Transfer"}
          </Button>
        </div>
      </form>
    </div>
  );
}
