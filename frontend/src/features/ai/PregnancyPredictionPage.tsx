import { useEffect, useState, type ReactNode } from "react";
import { useSearchParams } from "react-router-dom";
import { motion, AnimatePresence } from "framer-motion";
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  Baby,
  Building2,
  CalendarDays,
  CheckCircle2,
  Circle,
  ClipboardCheck,
  Dna,
  Droplets,
  FlaskConical,
  Info,
  Leaf,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  TrendingUp,
  UserRound,
} from "lucide-react";

import { useAuth } from "@/contexts/auth";
import api, { fetchAllPages } from "@/lib/api";
import { keepResult, keptResult } from "@/lib/keptResult";
import { TrainingRateNote, type TrainingRate } from "./ModelLifecycle";
import { apiErrorDetail, apiErrorMessage, useApiQuery } from "@/lib/useApiQuery";
import { getPermissions } from "@/lib/roleRoutes";
import type { ModelPerformanceResponse, Protocol, Technician } from "@/lib/types";
import { etLabelFor, useEtNumbers } from "@/lib/etNumber";
import Working from "@/components/common/Working";
import { fmtDate } from "@/lib/format";

/** One input's contribution, for an input this case has, with this case's value (SRS FR5.9). */
interface ShapContribution {
  feature: string;
  value: number;
  case_value?: string | null;
}

/** The words for each model input, as the API uses them (app/services/prediction_inputs.py). */
const INPUT_LABELS: Record<string, string> = {
  cl_measure_mm: "CL size",
  embryo_stage: "Embryo stage",
  fresh_or_frozen: "Fresh or frozen",
  protocol_name: "Protocol",
  heat_day: "Heat day",
  embryo_grade: "Embryo grade",
  cl_side: "CL side",
  bc_score: "Body condition score",
  technician_name: "Technician",
  donor_breed: "Donor breed",
  semen_type: "Semen type",
  donor_bw_epd: "Donor birth-weight EPD",
  sire_bw_epd: "Sire birth-weight EPD",
  days_opu_to_et: "Days from OPU to transfer",
  customer_id: "Client",
};

/** The estimate's inputs as a transfer records them (SRS FR5.6). */
interface TransferInputs {
  /** Null for a transfer being entered and not saved (FR5.6, Phase 4e). */
  transfer_id: number | null;
  transfer_label: string;
  inputs: Record<string, string | number | null>;
  missing_key_inputs: string[];
  refusal: string | null;
}

interface PredictionResult {
  probability: number;
  probability_percent?: number;
  /** SRS FR5.8: only an interval computed for this case by a valid method; null today. */
  confidence_lower: number | null;
  confidence_upper: number | null;
  risk_band: string;
  uncertainty_level?: string;
  uncertainty_note?: string;
  /** SRS FR5.22: inputs not entered, key inputs first. */
  missing_inputs?: string[];
  transfer_id?: number | null;
  transfer_label?: string | null;
  is_ood?: boolean;
  ood_reasons?: string[];
  similar_cases?: Array<{ transfer_reference: string; et_date: string; outcome: number; distance: number }>;
  plain_language_summary?: string;
  feature_schema_version?: string;
  request_id?: string;
  created_at?: string;
  model_name: string;
  model_version: string;
  shap_explanation: {
    base_value: number;
    contributions: ShapContribution[];
    method?: string;
    method_label?: string;
    is_exact?: boolean;
    explanation?: string;
  };
  prediction_id: number | null;
  /** SRS AIG-8: the model's own recorded test, with every estimate (backend app/services/model_verdict.py). */
  experimental?: boolean;
  evaluation_note?: string;
  band_note?: string;
  /** SRS FR5.24: the rate the model was trained on beside the programme's since. */
  training_rate?: TrainingRate | null;
}

interface ModelInfo {
  model_name: string;
  model_version: string;
  n_features: number;
  best_model_key: string;
  training_split: Record<string, unknown>;
  top_features: [string, number][];
}

type FormState = {
  caseId: string;
  transferDate: string;
  status: string;
  recipientId: string;
  species: string;
  breed: string;
  age: string;
  bcs: string;
  history: string;
  syncProtocol: string;
  daysPostEstrus: string;
  clSide: string;
  clPresent: string;
  clSize: string;
  clQuality: string;
  uterineTone: string;
  embryoId: string;
  embryoType: string;
  embryoStage: string;
  embryoGrade: string;
  embryoDay: string;
  donorId: string;
  donorBreed: string;
  donorBwEpd: string;
  sireId: string;
  sireBwEpd: string;
  semenType: string;
  technicianName: string;
  transferSide: string;
  transferDifficulty: string;
  environment: string;
  customerId: string;
};

const today = new Date().toISOString().slice(0, 10);

// Nothing is pre-chosen: a value the user did not enter would be sent to the model as if they had (SRS FR5.22).
const initialForm: FormState = {
  caseId: "",
  transferDate: today,
  status: "Draft",
  recipientId: "",
  species: "Cattle",
  breed: "",
  age: "",
  bcs: "",
  history: "",
  syncProtocol: "",
  daysPostEstrus: "",
  clSide: "",
  clPresent: "",
  clSize: "",
  clQuality: "",
  uterineTone: "",
  embryoId: "",
  embryoType: "",
  embryoStage: "",
  embryoGrade: "",
  embryoDay: "",
  donorId: "",
  donorBreed: "",
  donorBwEpd: "",
  sireId: "",
  sireBwEpd: "",
  semenType: "",
  technicianName: "",
  transferSide: "",
  transferDifficulty: "",
  environment: "",
  customerId: "",
};

type HistoryItem = {
  prediction_id: number;
  transfer_id: number | null;
  model_name: string;
  probability: number;
  risk_band: string | null;
  predicted_at: string;
  actual_outcome: string | null;
  /** SRS §3.12.12 (migration 031): only Used and Resolved estimates count in monitoring. */
  state?: "Exploratory" | "Used" | "Retrospective" | "Resolved";
  counts_in_monitoring?: boolean;
};

const STATE_TEXT: Record<string, string> = {
  Exploratory: "Exploratory: does not count",
  Used: "Counts for this transfer",
  Retrospective: "Retrospective: made after the outcome was recorded; never counts",
  Resolved: "Counted, outcome recorded",
};

function SectionShell({
  icon: Icon,
  title,
  helper,
  children,
  index,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  helper: string;
  children: ReactNode;
  index: number;
}) {
  return (
    <motion.section
      initial={{ opacity: 0, y: 16 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, amount: 0.15 }}
      transition={{ duration: 0.45, delay: index * 0.04, ease: [0.22, 1, 0.36, 1] }}
      className="pp-glass-card rounded-2xl p-6 md:p-7"
    >
      <div className="mb-5 flex items-start gap-3">
        <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-[var(--pp-foam)] text-[var(--pp-primary)] shadow-inner">
          <Icon className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <h3 className="font-display text-2xl leading-tight text-[var(--pp-foreground)]">{title}</h3>
          <p className="mt-1 text-sm text-[var(--pp-muted)]">{helper}</p>
        </div>
      </div>
      <div className="mb-5 h-px bg-[var(--pp-border)]" />
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">{children}</div>
    </motion.section>
  );
}

function Field({
  label,
  helper,
  children,
  full,
}: {
  label: string;
  helper?: string;
  children: ReactNode;
  full?: boolean;
}) {
  return (
    <div className={full ? "md:col-span-2" : undefined}>
      <label className="block">
        <span className="mb-1.5 block text-sm font-medium text-[var(--pp-foreground)]">{label}</span>
        {children}
      </label>
      {helper && <p className="mt-1.5 text-xs text-[var(--pp-muted)]">{helper}</p>}
    </div>
  );
}

function TextInput({
  value,
  onChange,
  placeholder,
  type = "text",
  min,
  max,
  step,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  type?: string;
  min?: string;
  max?: string;
  step?: string;
}) {
  return (
    <input
      type={type}
      min={min}
      max={max}
      step={step}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      placeholder={placeholder}
      className="pp-input"
    />
  );
}

/** BCS 1 to 5 in quarter points, as the records score it (SRS DR-2; 508 imported transfers are 3.25). */
const BCS_OPTIONS = Array.from({ length: 17 }, (_, n) => (1 + n * 0.25).toFixed(2));

function SelectField({
  value,
  onValueChange,
  placeholder,
  options,
}: {
  value: string;
  onValueChange: (value: string) => void;
  placeholder: string;
  options: string[];
}) {
  return (
    <select value={value} onChange={(event) => onValueChange(event.target.value)} className="pp-input">
      <option value="">{placeholder}</option>
      {options.map((option) => (
        <option key={option} value={option}>
          {option}
        </option>
      ))}
    </select>
  );
}

function KpiCard({
  icon: Icon,
  label,
  value,
  caption,
  delay,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  value: string;
  caption: string;
  delay: number;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 18 }}
      animate={{ opacity: 1, y: [0, -5, 0] }}
      transition={{
        opacity: { duration: 0.45, delay },
        y: { duration: 4, repeat: Infinity, ease: "easeInOut", delay },
      }}
      whileHover={{ scale: 1.02 }}
      className="pp-glass-card group relative overflow-hidden rounded-2xl p-5"
    >
      <div className="pointer-events-none absolute -right-8 -top-8 h-32 w-32 rounded-full bg-[var(--pp-leaf)]/25 blur-2xl" />
      <div className="flex items-center justify-between">
        <div className="grid h-11 w-11 place-items-center rounded-xl bg-[var(--pp-foam)] text-[var(--pp-primary)]">
          <Icon className="h-5 w-5" />
        </div>
        <TrendingUp className="h-4 w-4 text-[var(--pp-sage)]" />
      </div>
      <div className="mt-4">
        <div className="text-sm text-[var(--pp-muted)]">{label}</div>
        <div className="mt-1 font-display text-4xl leading-none text-[var(--pp-foreground)]">{value}</div>
        <div className="mt-2 text-xs text-[var(--pp-muted)]">{caption}</div>
      </div>
    </motion.div>
  );
}

export default function PredictionPage() {
  const { token, user } = useAuth();
  // Two separate privileges, deliberately not one flag:
  //   canRunPredictions — ask the model about a candidate transfer. Open to
  //     the lab, because choosing whether to freeze or transfer an embryo is
  //     a real use for it and it commits nothing clinically.
  //   canEnterETData    — record whether the recipient actually became
  //     pregnant. An ET-side observation; the lab never makes it.
  const permissions = getPermissions(user?.role);
  const canRun = permissions.canRunPredictions;
  const canRecordOutcome = permissions.canEnterETData;
  // The signed-in user's organisation, read from the API rather than written into the page.
  const organization = useApiQuery<{ name: string }>("organizations/me", (signal) =>
    api.get<{ name: string }>("/organizations/me", { signal }).then((r) => r.data)
  );
  const organizationName = organization.data?.name ?? (organization.error ? "Not available" : "Loading…");
  const [form, setForm] = useState<FormState>(initialForm);
  const [protocols, setProtocols] = useState<Protocol[]>([]);
  const [technicians, setTechnicians] = useState<Technician[]>([]);
  const [modelInfo, setModelInfo] = useState<ModelInfo | null>(null);
  // SRS FR5.26: the server's reason when no model can serve ("no trained model is installed"), shown as it is.
  const [modelUnavailable, setModelUnavailable] = useState("");
  // SRS FR5.5, FR5.6: an estimate opened from a transfer is pre-filled from it and stored against it.
  const [searchParams] = useSearchParams();
  const transferParam = searchParams.get("transfer");
  // SRS FR5.6 (Phase 4e): a new transfer's form, not saved yet, sends what it holds.
  const formParam = searchParams.get("form");
  const [linkedTransfer, setLinkedTransfer] = useState<{ id: number; label: string; refusal: string | null } | null>(null);
  const [fromForm, setFromForm] = useState<{ refusal: string | null } | null>(null);
  // SRS FR5.11: the result stays until it is cleared or another is started, also after opening another page. One kept for
  // another transfer is not shown beside this one.
  const keptKey = `prediction:${user?.user_id ?? 0}`;
  const [prediction, setPrediction] = useState<PredictionResult | null>(() => {
    const kept = keptResult<PredictionResult>(keptKey);
    return kept && (transferParam ? kept.transfer_id === Number(transferParam) : !formParam) ? kept : null;
  });
  const [loading, setLoading] = useState(false);
  const [initLoading, setInitLoading] = useState(true);
  const [error, setError] = useState("");
  const [initError, setInitError] = useState("");
  const [outcomeOpen, setOutcomeOpen] = useState(false);
  const [outcomePredictionId, setOutcomePredictionId] = useState<number | null>(null);
  const [recentRefreshKey, setRecentRefreshKey] = useState(0);

  // Real figures for the header KPIs. Anything that cannot be computed stays
  // null and renders as an em dash rather than a plausible number.
  const [stats, setStats] = useState<{
    loading: boolean;
    total: number | null;
    sampled: number | null;
    meanProbability: number | null;
    pregnancyRate: number | null;
    pregnancyRateDetail: string | null;
    pregnancyRateWindow: string | null;
    pendingOutcome: number | null;
  }>({
    loading: true,
    total: null,
    sampled: null,
    meanProbability: null,
    pregnancyRate: null,
    pregnancyRateDetail: null,
    pregnancyRateWindow: null,
    pendingOutcome: null,
  });

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([
      api.get("/predict/history", { params: { limit: 500 } }),
      api.get("/dashboard/kpis"),
    ]).then(([historyResult, kpiResult]) => {
      if (cancelled) return;
      let total: number | null = null;
      let sampled: number | null = null;
      let meanProbability: number | null = null;
      let pendingOutcome: number | null = null;
      if (historyResult.status === "fulfilled") {
        const body = historyResult.value.data as {
          total?: number;
          predictions?: { probability: number; actual_outcome?: string | null }[];
        };
        const rows = body.predictions ?? [];
        total = body.total ?? rows.length;
        sampled = rows.length;
        if (rows.length > 0) {
          const mean = rows.reduce((sum, r) => sum + (r.probability ?? 0), 0) / rows.length;
          // The API returns a 0-1 probability; render it as a percentage.
          meanProbability = Math.round(mean * (mean <= 1 ? 100 : 1) * 10) / 10;
          pendingOutcome = rows.filter((r) => !r.actual_outcome).length;
        } else {
          pendingOutcome = 0;
        }
      }
      let pregnancyRate: number | null = null;
      let pregnancyRateDetail: string | null = null;
      let pregnancyRateWindow: string | null = null;
      if (kpiResult.status === "fulfilled") {
        const body = kpiResult.value.data as { kpis?: { key: string; value: number | null; detail?: string | null }[];
          date_from?: string; date_to?: string };
        const kpis = body.kpis ?? [];
        // With no dates asked, the server counts every record from the first to the latest transfer (DEC-170); the card
        // names that span, so it is never read as a recent rate.
        pregnancyRateWindow = body.date_from && body.date_to ? `${fmtDate(body.date_from)} to ${fmtDate(body.date_to)}` : null;
        const rate = kpis.find((k) => k.key === "pregnancy_rate");
        pregnancyRate = rate?.value ?? null;
        // The sample behind it, with "low evidence" under 20 results (SRS FR7.7): 100% from one result read as a finding.
        pregnancyRateDetail = rate?.detail ?? null;
      }
      setStats({ loading: false, total, sampled, meanProbability, pregnancyRate, pregnancyRateDetail, pregnancyRateWindow, pendingOutcome });
    });
    return () => {
      cancelled = true;
    };
  }, [recentRefreshKey]);

  const setField = <K extends keyof FormState>(key: K) => (value: FormState[K]) => {
    setForm((previous) => ({ ...previous, [key]: value }));
  };

  useEffect(() => {
    let cancelled = false;

    async function loadInitialData() {
      setInitLoading(true);
      setInitError("");
      // The lists and the model are loaded apart: a missing model used to fail the lists too, and the screen then
      // blamed "the backend" (audit F-08).
      try {
        const [protocolRows, technicianRows] = await Promise.all([
          fetchAllPages<Protocol>("/protocols/"),
          fetchAllPages<Technician>("/technicians/"),
        ]);
        if (cancelled) return;
        setProtocols(protocolRows);
        setTechnicians(technicianRows);
      } catch (loadError) {
        if (cancelled) return;
        setInitError(apiErrorDetail(loadError) ?? "The protocol and technician lists could not be loaded");
      }
      try {
        const modelRes = await api.get<ModelInfo>("/predict/model-info");
        if (cancelled) return;
        if (isModelInfo(modelRes.data)) setModelInfo(modelRes.data);
        setModelUnavailable("");
      } catch (modelError) {
        if (cancelled) return;
        setModelUnavailable(apiErrorDetail(modelError) ?? "Prediction is not available: the model could not be reached");
      } finally {
        if (!cancelled) setInitLoading(false);
      }
    }

    if (token !== null) void loadInitialData();
    return () => {
      cancelled = true;
    };
  }, [token]);

  // Pre-fill from a transfer (SRS FR5.6). The estimate made from it carries its link (FR5.5). From a new transfer's
  // form, not saved yet, it carries none and does not count (FR5.21).
  useEffect(() => {
    if ((!transferParam && !formParam) || token === null) return;
    let cancelled = false;
    let typed: unknown = null;
    if (!transferParam) {
      try {
        typed = JSON.parse(formParam ?? "");
      } catch {
        setError("The transfer form's values could not be read; open the estimate from the form again.");
        return;
      }
    }
    (transferParam
      ? api.get<TransferInputs>(`/predict/transfer-inputs/${encodeURIComponent(transferParam)}`)
      : api.post<TransferInputs>("/predict/form-inputs", typed))
      .then(({ data }) => {
        if (cancelled) return;
        const i = data.inputs;
        const text = (value: unknown) => (value === null || value === undefined ? "" : String(value));
        setForm((previous) => ({
          ...previous,
          caseId: data.transfer_label,
          clSize: text(i.cl_measure_mm),
          embryoStage: text(i.embryo_stage),
          embryoGrade: text(i.embryo_grade),
          daysPostEstrus: text(i.heat_day),
          // As recorded, in quarter points (step 20a): toFixed(1) turned 3.25 into 3.3, which no option matched, so the
          // screen showed no BCS while the model was sent 3.3.
          bcs: i.bc_score === null || i.bc_score === undefined ? "" : Number(i.bc_score).toFixed(2),
          clSide: text(i.cl_side),
          syncProtocol: text(i.protocol_name),
          embryoType: text(i.fresh_or_frozen),
          technicianName: text(i.technician_name),
          donorBreed: text(i.donor_breed),
          semenType: text(i.semen_type),
          donorBwEpd: text(i.donor_bw_epd),
          sireBwEpd: text(i.sire_bw_epd),
          embryoDay: text(i.days_opu_to_et),
          customerId: text(i.customer_id),
        }));
        if (data.transfer_id != null) setLinkedTransfer({ id: data.transfer_id, label: data.transfer_label, refusal: data.refusal });
        else setFromForm({ refusal: data.refusal });
      })
      .catch((loadError: unknown) => {
        if (!cancelled) setError(apiErrorDetail(loadError) ?? "The transfer could not be loaded");
      });
    return () => {
      cancelled = true;
    };
  }, [transferParam, formParam, token]);

  // What the API needs: the CL size and the embryo stage. Recipient and embryo IDs are not model inputs.
  const canGenerate = Boolean(form.clSize && form.embryoStage) && !modelUnavailable;

  // The deployed artifact records whether its discrimination clears the
  // shuffled-label null for this dataset. It currently does not, and a 21%
  // figure rendered at 6xl with no such caveat reads as a clinical finding.
  // Fetched once per mount and shown beside every estimate.
  const [modelQuality, setModelQuality] = useState<ModelQuality | null>(null);
  useEffect(() => {
    if (token === null) return;
    let cancelled = false;
    api
      .get<ModelPerformanceResponse>("/predict/performance")
      .then((r) => {
        if (cancelled) return;
        const data = r.data;
        if (!data.available) return;
        setModelQuality({
          betterThanChance: Boolean(data.is_better_than_chance),
          interpretation: data.interpretation ?? "",
          version: data.model_version ?? null,
          experimental: data.experimental !== false,
          statement: data.statement ?? null,
        });
      })
      .catch(() => {
        // A missing verdict must not block prediction; the banner simply
        // does not render rather than showing an unverified reassurance.
      });
    return () => {
      cancelled = true;
    };
  }, [token]);

  const bandTone = getBandTone(prediction?.risk_band);

  const generatePrediction = async () => {
    setError("");

    if (!canGenerate) {
      setError(modelUnavailable || "Enter at least the CL size and the embryo stage to estimate.");
      return;
    }

    setLoading(true);
    setPrediction(null);
    keepResult(keptKey, null);

    try {
      const payload = {
        cl_measure_mm: parseFloat(form.clSize),
        cl_side: form.clSide || null,
        embryo_stage: parseInt(form.embryoStage, 10),
        embryo_grade: form.embryoGrade ? parseInt(form.embryoGrade, 10) : null,
        fresh_or_frozen: form.embryoType || null,
        protocol_name: form.syncProtocol || null,
        // Only what was entered: the signed-in user is not the technician, nor the recipient's breed the donor's.
        technician_name: form.technicianName || null,
        donor_breed: form.donorBreed || null,
        semen_type: form.semenType || null,
        heat_day: form.daysPostEstrus ? parseInt(form.daysPostEstrus, 10) : null,
        bc_score: form.bcs ? parseFloat(form.bcs) : null,
        days_opu_to_et: form.embryoDay ? parseInt(form.embryoDay, 10) : null,
        donor_bw_epd: form.donorBwEpd ? parseFloat(form.donorBwEpd) : null,
        sire_bw_epd: form.sireBwEpd ? parseFloat(form.sireBwEpd) : null,
        customer_id: form.customerId || null,
        transfer_id: linkedTransfer?.id ?? null,
      };

      const response = await api.post<PredictionResult>("/predict/pregnancy", payload);
      if (!isPredictionResult(response.data)) throw new Error("Prediction response has an unexpected format.");
      setPrediction(response.data);
      keepResult(keptKey, response.data);
      // The new estimate joins the recent list, where it can be marked as the one that counts (FR5.21).
      setRecentRefreshKey((key) => key + 1);
    } catch (predictError: unknown) {
      setError(getApiErrorMessage(predictError));
    } finally {
      setLoading(false);
    }
  };

  const clearForm = () => {
    setForm(initialForm);
    setPrediction(null);
    keepResult(keptKey, null);
    setError("");
    setLinkedTransfer(null);
  };

  return (
    <>
      <style>{predictionPageStyles}</style>

      <div className="pp-page">
        <main className="mx-auto max-w-7xl px-4 py-8 md:px-8 md:py-12">
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
            className="mb-8"
          >
            <div className="inline-flex items-center gap-2 rounded-full border border-[var(--pp-border)] bg-white/60 px-3 py-1 text-xs text-[var(--pp-muted)] backdrop-blur">
              <Sparkles className="h-3.5 w-3.5 text-[var(--pp-sage)]" />
              {modelQuality?.experimental === false ? "ET decision support" : "Experimental decision support"}
            </div>
            <h1 className="mt-3 font-display text-4xl leading-[1.05] text-[var(--pp-foreground)] md:text-6xl">
              Pregnancy <span className="italic text-[var(--pp-ocean)]">Prediction</span>
            </h1>
            <p className="mt-3 max-w-2xl text-base text-[var(--pp-muted)] md:text-lg">
              An estimate of the chance of pregnancy for a transfer, from its recipient, embryo, donor and transfer
              records.
            </p>
            {modelQuality?.statement && (
              <p data-ai="verdict" className={`mt-3 max-w-2xl rounded-xl border px-3 py-2 text-sm font-medium ${modelQuality.experimental ? "border-[#9d3730]/35 bg-[#9d3730]/10 text-[#9d3730]" : "border-[var(--pp-border)] bg-white/60 text-[var(--pp-foreground)]"}`}>
                {modelQuality.statement}
              </p>
            )}
            <p className="mt-3 max-w-2xl text-xs text-[var(--pp-muted)]/90">
              <Info className="mr-1 inline h-3 w-3" />
              Decision support only. Final reproductive decisions should remain with qualified veterinary and embryology professionals.
            </p>
          </motion.div>

          {/* Computed from /predict/history and /dashboard/kpis. These were
              four hardcoded values ("248", "54%", "47%", "132") sitting beside
              a genuinely API-backed form, which is the most effective way to
              make someone trust the fake ones. */}
          <div className="mb-10 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              icon={Activity}
              label="Total Predictions"
              value={stats.loading ? "…" : stats.total === null ? "—" : stats.total.toLocaleString()}
              caption={stats.loading ? "Loading" : "Predictions recorded for your organization"}
              delay={0.05}
            />
            <KpiCard
              icon={TrendingUp}
              label="Average Predicted Probability"
              value={stats.meanProbability === null ? "—" : `${stats.meanProbability}%`}
              caption={
                stats.total === 0
                  ? "No predictions recorded yet"
                  : `Mean across ${stats.sampled ?? 0} recent prediction(s)`
              }
              delay={0.12}
            />
            <KpiCard
              icon={CheckCircle2}
              label="Observed PC1 pregnancy rate"
              value={stats.pregnancyRate === null ? "—" : `${stats.pregnancyRate}%`}
              caption={`Actual PC1 outcomes, not predictions, of every record${stats.pregnancyRateWindow ? ` (${stats.pregnancyRateWindow})` : ""}${stats.pregnancyRateDetail ? `: ${stats.pregnancyRateDetail}` : ""}`}
              delay={0.19}
            />
            <KpiCard
              icon={ShieldCheck}
              label="Awaiting Outcome"
              value={stats.pendingOutcome === null ? "—" : stats.pendingOutcome.toLocaleString()}
              caption="Predictions with no recorded result yet"
              delay={0.26}
            />
          </div>

          {initLoading && (
            <div className="mb-6 rounded-2xl border border-sky-200 bg-sky-50 px-4 py-3 text-sm font-medium text-sky-700">
              Loading protocols, technicians, and model metadata...
            </div>
          )}

          {initError && (
            <div className="mb-6 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-medium text-amber-800">
              {initError}. You can still fill the form.
            </div>
          )}

          {modelUnavailable ? (
            <div className="mb-6 rounded-2xl border border-[#9d3730]/35 bg-[#9d3730]/10 px-4 py-3 text-sm font-medium text-[#9d3730]" role="status">
              {modelUnavailable}.
            </div>
          ) : modelInfo ? (
            <p className="mb-6 text-xs text-[var(--pp-muted)]">
              Model serving: {modelInfo.model_name}, version {modelInfo.model_version}.
            </p>
          ) : null}

          {fromForm && (
            <div className="mb-6 rounded-2xl border border-[var(--pp-border)] bg-white/60 px-4 py-3 text-sm text-[var(--pp-foreground)]" role="status" data-estimate="from-form">
              Filled from the transfer being entered, not saved yet: the embryo, protocol and technician from their records,
              the rest as typed. This estimate is not linked to a transfer and does not count in the model's monitoring;
              once the transfer is saved, estimate from its page to keep one against it.
              {fromForm.refusal ? <span className="mt-1 block text-[#9d3730]">{fromForm.refusal}.</span> : null}
            </div>
          )}

          {linkedTransfer && (
            <div className="mb-6 rounded-2xl border border-[var(--pp-border)] bg-white/60 px-4 py-3 text-sm text-[var(--pp-foreground)]" role="status">
              Estimate for <span className="font-semibold">{linkedTransfer.label}</span>: the form is filled from its record,
              and the estimate will be stored against it.
              {linkedTransfer.refusal ? <span className="mt-1 block text-[#9d3730]">{linkedTransfer.refusal}.</span> : null}
            </div>
          )}

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-5">
            <div className="space-y-6 lg:col-span-3">
              <SectionShell icon={ClipboardCheck} title="Case Information" helper="Basic embryo transfer case details. This record can be saved under your organization." index={0}>
                <Field label="Case ID" helper="Unique identifier for this embryo transfer case.">
                  <TextInput value={form.caseId} onChange={setField("caseId")} placeholder="ET-2026-00124" />
                </Field>
                <Field label="Organization" helper="Auto-linked from your logged-in profile.">
                  <div className="flex h-11 items-center justify-between rounded-xl border border-[var(--pp-border)] bg-[var(--pp-foam)]/60 px-3">
                    <div className="flex items-center gap-2 text-sm font-medium">
                      <Building2 className="h-4 w-4 text-[var(--pp-primary)]" />
                      {organizationName}
                    </div>
                    <span className="rounded-full bg-[var(--pp-sage)]/30 px-2.5 py-1 text-xs">Assigned</span>
                  </div>
                </Field>
                <Field label="Embryo Transfer Date">
                  <div className="relative">
                    <CalendarDays className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--pp-muted)]" />
                    <input type="date" className="pp-input pl-9" value={form.transferDate} onChange={(event) => setField("transferDate")(event.target.value)} />
                  </div>
                </Field>
                <Field label="ET Specialist">
                  <div className="flex h-11 items-center gap-2 rounded-xl border border-[var(--pp-border)] bg-white/45 px-3 text-sm">
                    <UserRound className="h-4 w-4 text-[var(--pp-primary)]" />
                    {user?.full_name || user?.username || "Logged-in specialist"}
                  </div>
                </Field>
                <Field label="Case Status">
                  <SelectField value={form.status} onValueChange={setField("status")} placeholder="Select status" options={["Draft", "Ready for Prediction", "Prediction Generated", "Outcome Pending", "Outcome Updated", "Archived"]} />
                </Field>
              </SectionShell>

              <SectionShell icon={Stethoscope} title="Recipient Information" helper="Recipient health and reproductive condition are critical for pregnancy success." index={1}>
                <Field label="Recipient ID" helper="Required to generate a case-level prediction.">
                  <TextInput value={form.recipientId} onChange={setField("recipientId")} placeholder="REC-0345" />
                </Field>
                <Field label="Species">
                  <SelectField value={form.species} onValueChange={setField("species")} placeholder="Select species" options={["Cattle", "Buffalo", "Goat", "Sheep", "Other"]} />
                </Field>
                <Field label="Recipient Breed">
                  <SelectField value={form.breed} onValueChange={setField("breed")} placeholder="Select breed" options={["Holstein Friesian", "Sahiwal", "Jersey", "Brahman", "Crossbred", "Nili Ravi", "Kundi", "Other"]} />
                </Field>
                <Field label="Age" helper="Approximate age in years.">
                  <TextInput type="number" min="0" step="0.5" value={form.age} onChange={setField("age")} placeholder="4.5" />
                </Field>
                <Field label="Body Condition Score">
                  <SelectField value={form.bcs} onValueChange={setField("bcs")} placeholder="Select BCS" options={BCS_OPTIONS} />
                </Field>
                <Field label="Reproductive History">
                  <SelectField value={form.history} onValueChange={setField("history")} placeholder="Select history" options={["Previously pregnant", "Recently calved", "Maiden heifer", "Repeated failure", "Abortion history", "Unknown"]} />
                </Field>
              </SectionShell>

              <SectionShell icon={Droplets} title="Synchronization & CL Status" helper="Corpus luteum quality, size, and timing drive much of the biological signal." index={2}>
                <Field label="Synchronization Protocol">
                  <SelectField
                    value={form.syncProtocol}
                    onValueChange={setField("syncProtocol")}
                    placeholder="Select protocol"
                    options={protocols.length ? protocols.map((protocol) => protocol.name) : ["Unknown"]}
                  />
                </Field>
                <Field label="Days Post Estrus">
                  <TextInput type="number" min="0" value={form.daysPostEstrus} onChange={setField("daysPostEstrus")} placeholder="7" />
                </Field>
                <Field label="CL Present">
                  <SelectField value={form.clPresent} onValueChange={setField("clPresent")} placeholder="Select CL status" options={["Yes", "No", "Unclear"]} />
                </Field>
                <Field label="CL Side">
                  <SelectField value={form.clSide} onValueChange={setField("clSide")} placeholder="Select side" options={["Left", "Right"]} />
                </Field>
                <Field label="CL Size (mm)" helper="Required by the prediction API.">
                  <TextInput type="number" min="0" max="50" step="0.01" value={form.clSize} onChange={setField("clSize")} placeholder="18.5" />
                </Field>
                <Field label="CL Quality">
                  <SelectField value={form.clQuality} onValueChange={setField("clQuality")} placeholder="Select quality" options={["Excellent", "Good", "Fair", "Poor", "Unknown"]} />
                </Field>
                <Field label="Uterine Tone">
                  <SelectField value={form.uterineTone} onValueChange={setField("uterineTone")} placeholder="Select tone" options={["Excellent", "Good", "Fair", "Poor", "Unknown"]} />
                </Field>
              </SectionShell>

              <SectionShell icon={FlaskConical} title="Embryo Information" helper="Embryo stage, grade, preservation, and age are mapped to the live prediction payload." index={3}>
                <Field label="Embryo ID" helper="Required to generate case-level decision support.">
                  <TextInput value={form.embryoId} onChange={setField("embryoId")} placeholder="EMB-0456" />
                </Field>
                <Field label="Fresh / Frozen">
                  <SelectField value={form.embryoType} onValueChange={setField("embryoType")} placeholder="Select type" options={["Fresh", "Frozen"]} />
                </Field>
                <Field label="Embryo Stage" helper="Required by the prediction API.">
                  <SelectField value={form.embryoStage} onValueChange={setField("embryoStage")} placeholder="Select stage" options={["4", "5", "6", "7", "8"]} />
                </Field>
                <Field label="Embryo Grade">
                  <SelectField value={form.embryoGrade} onValueChange={setField("embryoGrade")} placeholder="Select grade" options={["1", "2", "3"]} />
                </Field>
                <Field label="Embryo Day / Days OPU to ET">
                  <TextInput type="number" min="0" value={form.embryoDay} onChange={setField("embryoDay")} placeholder="7" />
                </Field>
              </SectionShell>

              <SectionShell icon={Dna} title="Donor & Sire Information" helper="Genetic and semen features can refine the prediction when available." index={4}>
                <Field label="Donor ID">
                  <TextInput value={form.donorId} onChange={setField("donorId")} placeholder="DON-0081" />
                </Field>
                <Field label="Donor Breed">
                  <TextInput value={form.donorBreed} onChange={setField("donorBreed")} placeholder="Angus / Holstein / Crossbred" />
                </Field>
                <Field label="Donor BW EPD">
                  <TextInput type="number" step="0.01" value={form.donorBwEpd} onChange={setField("donorBwEpd")} placeholder="1.25" />
                </Field>
                <Field label="Sire ID / Name">
                  <TextInput value={form.sireId} onChange={setField("sireId")} placeholder="SIRE-112" />
                </Field>
                <Field label="Sire BW EPD">
                  <TextInput type="number" step="0.01" value={form.sireBwEpd} onChange={setField("sireBwEpd")} placeholder="2.10" />
                </Field>
                <Field label="Semen Type">
                  <SelectField value={form.semenType} onValueChange={setField("semenType")} placeholder="Select semen type" options={["Conventional", "Sexed", "Sexed Female", "Unknown"]} />
                </Field>
              </SectionShell>

              <SectionShell icon={Leaf} title="Transfer Procedure" helper="Procedure quality and transfer difficulty can affect embryo survival and implantation." index={5}>
                <Field label="Technician">
                  <SelectField
                    value={form.technicianName}
                    onValueChange={setField("technicianName")}
                    placeholder="Select technician"
                    options={technicians.length ? technicians.map((technician) => technician.name) : ["Unknown"]}
                  />
                </Field>
                <Field label="Transfer Side">
                  <SelectField value={form.transferSide} onValueChange={setField("transferSide")} placeholder="Select side" options={["Ipsilateral to CL", "Contralateral to CL", "Not recorded"]} />
                </Field>
                <Field label="Transfer Difficulty">
                  <SelectField value={form.transferDifficulty} onValueChange={setField("transferDifficulty")} placeholder="Select difficulty" options={["Easy", "Moderate", "Difficult", "Very difficult", "Not recorded"]} />
                </Field>
                <Field label="Environmental Condition">
                  <SelectField value={form.environment} onValueChange={setField("environment")} placeholder="Select condition" options={["Normal", "Heat stress", "Cold stress", "Transport stress", "High humidity", "Unknown"]} />
                </Field>
                <Field label="Customer ID" full>
                  <TextInput value={form.customerId} onChange={setField("customerId")} placeholder="DZF / client identifier" />
                </Field>
              </SectionShell>

              <motion.div
                initial={{ opacity: 0, y: 10 }}
                whileInView={{ opacity: 1, y: 0 }}
                viewport={{ once: true }}
                transition={{ duration: 0.4 }}
                className="pp-glass-card sticky bottom-4 z-30 flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4"
              >
                <div className="text-xs text-[var(--pp-muted)]">
                  {modelUnavailable
                    ? "Prediction is unavailable until a trained model is installed."
                    : canGenerate
                      ? "Ready to estimate."
                      : "Enter at least the CL size and the embryo stage."}
                </div>
                {canRun ? (
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className="pp-button pp-button-ghost" onClick={clearForm}>
                      <RotateCcw className="h-4 w-4" /> Clear
                    </button>
                    <button type="button" onClick={generatePrediction} disabled={loading || Boolean(modelUnavailable)} className="pp-button pp-button-primary">
                      <Sparkles className="h-4 w-4" />
                      {loading ? "Analyzing..." : "Generate Prediction"}
                    </button>
                  </div>
                ) : (
                  <div className="rounded-xl border border-[var(--pp-border)] bg-[var(--pp-foam)] px-4 py-3 text-sm text-[var(--pp-muted)]">
                    <span className="font-semibold text-[var(--pp-foreground)]">Read-only access.</span>{" "}
                    Your role can review predictions and model behaviour but not generate them —
                    running a prediction records a case against this organization.
                  </div>
                )}
              </motion.div>

              {error && (
                <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700">
                  <AlertCircle className="mr-2 inline h-4 w-4" />
                  {error}
                </div>
              )}
            </div>

            <div className="lg:col-span-2">
              <div className="lg:sticky lg:top-24">
                <ResultPanel loading={loading} prediction={prediction} modelQuality={modelQuality} bandTone={bandTone} />
              </div>
            </div>
          </div>

          <RecentPredictions
            refreshKey={recentRefreshKey}
            verdict={modelQuality?.experimental === false ? null : modelQuality?.statement ?? null}
            // Undefined for roles that cannot record an outcome, so the row
            // offers no control rather than one the API will refuse.
            onUpdateOutcome={
              canRecordOutcome
                ? (predictionId) => {
                    setOutcomePredictionId(predictionId);
                    setOutcomeOpen(true);
                  }
                : undefined
            }
          />
        </main>

        <OutcomeModal
          open={outcomeOpen}
          predictionId={outcomePredictionId}
          onOpenChange={setOutcomeOpen}
          onSaved={() => setRecentRefreshKey((key) => key + 1)}
        />

        <footer className="border-t border-[var(--pp-border)] py-8 text-center text-xs text-[var(--pp-muted)]">
          Ovulite · Embryo transfer decision support · Records of {organizationName}
        </footer>
      </div>

    </>
  );
}

function ResultPanel({
  loading,
  prediction,
  modelQuality,
  bandTone,
}: {
  loading: boolean;
  prediction: PredictionResult | null;
  modelQuality: ModelQuality | null;
  bandTone: { label: string; tone: "success" | "sage" | "warning" | "destructive" } | null;
}) {
  const probabilityPct = prediction ? Math.round(prediction.probability * 100) : 0;

  return (
    <div className="pp-glass-card overflow-hidden rounded-2xl">
      <div className="border-b border-[var(--pp-border)] bg-gradient-to-br from-[var(--pp-foam)] to-transparent px-6 py-5">
        <div className="flex items-center gap-2">
          <Baby className="h-5 w-5 text-[var(--pp-primary)]" />
          <h3 className="font-display text-2xl text-[var(--pp-foreground)]">Prediction Result</h3>
        </div>
      </div>

      <div className="p-6">
        <AnimatePresence mode="wait">
          {loading ? (
            <motion.div key="loading" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex flex-col items-center py-16 text-center">
              <motion.div animate={{ rotate: 360 }} transition={{ duration: 2, repeat: Infinity, ease: "linear" }} className="grid h-16 w-16 place-items-center rounded-full bg-[var(--pp-foam)]">
                <Sparkles className="h-7 w-7 text-[var(--pp-primary)]" />
              </motion.div>
              <Working className="mt-5" label="Estimating from the recipient, embryo, donor and transfer values…" />
            </motion.div>
          ) : !prediction ? (
            <motion.div key="empty" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex flex-col items-center py-14 text-center">
              <div className="grid h-16 w-16 place-items-center rounded-full bg-[var(--pp-foam)]">
                <Baby className="h-7 w-7 text-[var(--pp-primary)]/70" />
              </div>
              <p className="mt-5 text-sm font-medium text-[var(--pp-foreground)]">No prediction generated yet</p>
              <p className="mt-2 max-w-xs text-xs text-[var(--pp-muted)]">
                Complete the embryo transfer form to see the estimated probability, the inputs it lacked, and the factors behind it.
              </p>
            </motion.div>
          ) : (
            <motion.div key="result" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4 }} className="space-y-6">
              {prediction.is_ood && (
                <div className="rounded-xl border border-[var(--pp-warning)] bg-[var(--pp-warning)]/10 p-4">
                  <div className="flex items-center gap-2 font-medium text-[var(--pp-foreground)]">
                    <AlertTriangle className="h-4 w-4 text-[var(--pp-warning)]" /> Lower-reliability prediction
                  </div>
                  <ul className="mt-2 list-disc pl-5 text-sm text-[var(--pp-muted)]">
                    {(prediction.ood_reasons ?? []).map((reason) => <li key={reason}>{reason}</li>)}
                  </ul>
                </div>
              )}
              {prediction.experimental !== false && (
                <div data-ai="experimental" className="rounded-xl border border-[#9d3730]/35 bg-[#9d3730]/10 p-4">
                  <div className="flex items-center gap-2 font-medium text-[#9d3730]">
                    <AlertTriangle className="h-4 w-4" /> Experimental estimate
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-[var(--pp-muted)]">
                    {prediction.evaluation_note || modelQuality?.interpretation || "The model's recorded test could not be read, so this estimate is unverified."}
                  </p>
                  <p className="mt-2 text-xs text-[var(--pp-muted)]">
                    The estimate below is what model {prediction.model_version} outputs for these inputs. It is not
                    evidence about this animal, and it should not be used to decide whether to transfer.
                  </p>
                </div>
              )}
              <div>
                <div className="text-xs uppercase tracking-widest text-[var(--pp-muted)]">Predicted Pregnancy Probability</div>
                <div className="mt-2 flex items-end gap-3">
                  <motion.div initial={{ scale: 0.85, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} className="font-display text-6xl leading-none text-[var(--pp-foreground)]">
                    {probabilityPct}%
                  </motion.div>
                  {bandTone && <span className={`pp-badge pp-badge-${bandTone.tone}`}>{bandTone.label}</span>}
                </div>
                <div className="mt-4 h-2 overflow-hidden rounded-full bg-[var(--pp-muted-bg)]">
                  <motion.div initial={{ width: 0 }} animate={{ width: `${probabilityPct}%` }} transition={{ duration: 0.9 }} className="h-full pp-gradient-primary" />
                </div>
                <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                  <dt className="text-[var(--pp-muted)]">Uncertainty</dt>
                  <dd className="text-right font-medium text-[var(--pp-foreground)]">
                    {prediction.confidence_lower !== null && prediction.confidence_upper !== null
                      ? `${(prediction.confidence_lower * 100).toFixed(0)}% – ${(prediction.confidence_upper * 100).toFixed(0)}% (95%)`
                      : "Not quantified"}
                  </dd>
                  <dt className="text-[var(--pp-muted)]">Prediction Band</dt>
                  <dd className="text-right font-medium text-[var(--pp-foreground)]">{prediction.risk_band ?? "—"}</dd>
                </dl>
                <TrainingRateNote rate={prediction.training_rate} />
                {prediction.band_note ? <p data-ai="band-note" className="mt-2 text-xs text-[var(--pp-muted)]">{prediction.band_note}</p> : null}
                {prediction.uncertainty_note ? (
                  <p className="mt-2 text-xs text-[var(--pp-muted)]">{prediction.uncertainty_note}</p>
                ) : null}
                {prediction.transfer_label ? (
                  <p className="mt-2 text-xs text-[var(--pp-muted)]">Stored against {prediction.transfer_label}.</p>
                ) : null}
              </div>

              {/* SRS FR5.22: what the estimate lacked, from the server. This replaces an "Input completeness" figure
                  that started at 40% with nothing entered and counted form fields the model never reads. */}
              <div className="rounded-xl border border-[var(--pp-border)] bg-white/45 p-4">
                <div className="text-sm font-medium text-[var(--pp-foreground)]">Inputs not entered</div>
                {(prediction.missing_inputs ?? []).length === 0 ? (
                  <p className="mt-1 text-xs text-[var(--pp-muted)]">Every model input was entered.</p>
                ) : (
                  <>
                    <p className="mt-1 text-xs text-[var(--pp-muted)]">
                      The model used its training default for these, so the estimate says less about this case:
                    </p>
                    <ul className="mt-2 flex flex-wrap gap-1.5">
                      {(prediction.missing_inputs ?? []).map((name) => (
                        <li key={name} className="rounded-full border border-[var(--pp-border)] bg-white/60 px-2.5 py-1 text-xs text-[var(--pp-foreground)]">
                          {name}
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </div>

              <FactorsBlock title="Inputs raising the estimate" items={derivePositiveFactors(prediction)} tone="pos" />
              <FactorsBlock title="Inputs lowering the estimate" items={deriveRiskFactors(prediction)} tone="neg" />
              <p className="text-xs text-[var(--pp-muted)]">
                {prediction.shap_explanation.method_label
                  ? `Method: ${prediction.shap_explanation.method_label}. ${prediction.shap_explanation.explanation ?? ""}`
                  : "No explanation method was reported for this estimate."}
              </p>

              {prediction.plain_language_summary && (
                <div className="rounded-xl border border-[var(--pp-border)] bg-white/45 p-4 text-sm text-[var(--pp-foreground)]/90">
                  {prediction.plain_language_summary}
                </div>
              )}

              {(prediction.similar_cases?.length ?? 0) > 0 && (
                <div className="rounded-xl border border-[var(--pp-border)] bg-white/45 p-4">
                  <div className="mb-2 text-sm font-medium text-[var(--pp-foreground)]">Similar historical cases</div>
                  <ul className="space-y-1 text-sm text-[var(--pp-muted)]">
                    {prediction.similar_cases!.map((item) => (
                      <li key={`${item.transfer_reference}-${item.et_date}`}>
                        {/* The reference is the register's ET number; the training data stored it as a decimal ("1.0"). */}
                        {Number.isFinite(Number(item.transfer_reference)) ? `ET ${Number(item.transfer_reference)}` : `Transfer ${item.transfer_reference}`}:{" "}
                        {item.outcome ? "Pregnant" : "Open"}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* An "AI-Assisted Recommendation" stood here: fixed advice chosen by the probability ("favorable
                  conditions... proceed", "select an alternative recipient"), beside a model that is not
                  distinguishable from chance. Removed in PLAN 2.4, with a "Data Quality Check" that scored form
                  fields the model never reads. */}

              {/* The buttons that were here ("Save Prediction", "Download
                  Report") had no onClick and did nothing. The prediction is
                  already persisted by the API when it is generated, so the
                  save was also redundant; exports live on Reports & Export. */}
              <p className="text-xs text-[var(--pp-muted)]">
                This prediction is saved automatically and appears in Recent Predictions below.
                Use Reports &amp; Export to download records as CSV.
              </p>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}

function FactorsBlock({ title, items, tone }: { title: string; items: string[]; tone: "pos" | "neg" }) {
  const positive = tone === "pos";
  return (
    <div className="rounded-xl border border-[var(--pp-border)] bg-white/45 p-4">
      <div className="mb-2 text-sm font-medium text-[var(--pp-foreground)]">{title}</div>
      {items.length === 0 ? (
        <div className="text-xs text-[var(--pp-muted)]">None detected.</div>
      ) : (
        <div className="flex flex-wrap gap-1.5">
          {items.map((factor) => (
            <motion.span
              key={factor}
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs ${positive ? "border-green-200 bg-green-50 text-green-700" : "border-red-200 bg-red-50 text-red-700"}`}
            >
              {positive ? <CheckCircle2 className="h-3.5 w-3.5" /> : <AlertTriangle className="h-3.5 w-3.5" />}
              {factor}
            </motion.span>
          ))}
        </div>
      )}
    </div>
  );
}

function RecentPredictions({
  onUpdateOutcome,
  refreshKey,
  verdict,
}: {
  /** Undefined when the viewing role cannot record outcomes. */
  onUpdateOutcome?: (predictionId: number) => void;
  refreshKey: number;
  /** The installed model's verdict when it is experimental (AIG-8), said above its estimates. */
  verdict: string | null;
}) {
  const [items, setItems] = useState<HistoryItem[]>([]);
  // Why the API refused to change which estimate counts (FR5.21), shown above the table.
  const [markError, setMarkError] = useState("");
  // ET numbers for records that carry only transfer_id; never show the id itself as the ET number.
  const etNumbers = useEtNumbers();
  // Loading while the last settled request is for an earlier refresh.
  const [settled, setSettled] = useState<{ key: number; error: string } | null>(null);
  const loading = settled?.key !== refreshKey;
  const loadError = loading ? "" : settled?.error ?? "";

  useEffect(() => {
    let cancelled = false;
    api
      .get<{ predictions: HistoryItem[]; total: number }>("/predict/history", { params: { limit: 10 } })
      .then((res) => {
        if (cancelled) return;
        setItems(res.data.predictions);
        setSettled({ key: refreshKey, error: "" });
      })
      .catch(() => {
        if (!cancelled) setSettled({ key: refreshKey, error: "Could not load recent predictions." });
      });
    return () => {
      cancelled = true;
    };
  }, [refreshKey]);

  const outcomeStyle: Record<string, string> = {
    Pending: "border-amber-200 bg-amber-50 text-amber-800",
    Pregnant: "border-green-200 bg-green-50 text-green-700",
    Open: "border-red-200 bg-red-50 text-red-700",
  };

  // One estimate per transfer counts, chosen before the transfer; the row shows what the API saved.
  const markUsed = async (predictionId: number, selected: boolean) => {
    setMarkError("");
    try {
      const res = await api.patch<HistoryItem>(`/predict/${predictionId}/selection`, { selected });
      setItems((rows) => rows.map((row) => (row.prediction_id === predictionId ? { ...row, ...res.data } : row)));
    } catch (err) {
      setMarkError(getApiErrorMessage(err));
    }
  };

  return (
    <motion.section initial={{ opacity: 0, y: 20 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, amount: 0.1 }} transition={{ duration: 0.5 }} className="mt-12">
      <div className="mb-4 flex items-end justify-between">
        <div>
          <h2 className="font-display text-3xl text-[var(--pp-foreground)]">Recent Pregnancy Predictions</h2>
          <p className="mt-1 text-sm text-[var(--pp-muted)]">Latest ET case predictions from your organization.</p>
          {verdict && <p data-ai="history-verdict" className="mt-1 text-xs font-medium text-[#9d3730]">Estimates from the installed model are experimental. {verdict}</p>}
        </div>
      </div>

      {markError && <p role="alert" className="mb-3 text-sm text-red-600">{markError}</p>}
      <div className="pp-glass-card overflow-hidden rounded-2xl">
        <div className="overflow-x-auto">
          {loading ? (
            <div className="p-6 text-sm text-[var(--pp-muted)]">Loading recent predictions…</div>
          ) : loadError ? (
            <div className="p-6 text-sm text-red-600">{loadError}</div>
          ) : items.length === 0 ? (
            <div className="p-6 text-sm text-[var(--pp-muted)]">No predictions recorded yet — run one above to see it here.</div>
          ) : (
            <table className="w-full min-w-[760px] text-sm">
              <thead>
                <tr className="bg-[var(--pp-foam)]/40 text-left">
                  {["ET #", "Model", "Date", "Probability", "Prediction Band", "Outcome", "Counts?", "Actions"].map((heading) => (
                    <th key={heading} className="px-4 py-3 font-semibold text-[var(--pp-foreground)]">{heading}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {items.map((item) => {
                  const outcomeLabel = item.actual_outcome ?? "Pending";
                  const outcomeDisplay = outcomeLabel === "Open" ? "Not Pregnant" : outcomeLabel;
                  const probabilityPct = Math.round(item.probability * 100);
                  return (
                    <tr key={item.prediction_id} className="border-t border-[var(--pp-border)] hover:bg-[var(--pp-foam)]/25">
                      <td className="px-4 py-3 font-medium text-[var(--pp-foreground)]">
                        {item.transfer_id ? etLabelFor(item.transfer_id, etNumbers) : `Prediction #${item.prediction_id}`}
                      </td>
                      <td className="px-4 py-3 text-[var(--pp-muted)]">{item.model_name}</td>
                      <td className="px-4 py-3 text-[var(--pp-muted)]">{new Date(item.predicted_at).toLocaleDateString()}</td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <div className="h-1.5 w-16 overflow-hidden rounded-full bg-[var(--pp-muted-bg)]">
                            <div className="h-full pp-gradient-primary" style={{ width: `${probabilityPct}%` }} />
                          </div>
                          <span className="font-medium">{probabilityPct}%</span>
                        </div>
                      </td>
                      <td className="px-4 py-3"><span className="rounded-full bg-[var(--pp-ocean)]/10 px-2.5 py-1 text-xs text-[var(--pp-ocean)]">{item.risk_band ?? "—"}</span></td>
                      <td className="px-4 py-3"><span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs ${outcomeStyle[outcomeLabel] ?? outcomeStyle.Pending}`}><Circle className="h-2 w-2 fill-current" />{outcomeDisplay}</span></td>
                      <td className="px-4 py-3 text-xs text-[var(--pp-muted)]" data-state={item.state ?? "Exploratory"}>
                        {STATE_TEXT[item.state ?? "Exploratory"]}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-1">
                          {onUpdateOutcome && item.transfer_id && (item.state ?? "Exploratory") === "Exploratory" && (
                            <button type="button" className="pp-table-button" onClick={() => void markUsed(item.prediction_id, true)}>Count this one</button>
                          )}
                          {onUpdateOutcome && item.state === "Used" && (
                            <button type="button" className="pp-table-button" onClick={() => void markUsed(item.prediction_id, false)}>Unmark</button>
                          )}
                          {onUpdateOutcome && (
                            <button type="button" className="pp-table-button" onClick={() => onUpdateOutcome(item.prediction_id)}>Update Outcome</button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </motion.section>
  );
}

function OutcomeModal({
  open,
  predictionId,
  onOpenChange,
  onSaved,
}: {
  open: boolean;
  predictionId: number | null;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  const [outcome, setOutcome] = useState("");
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");

  if (!open) return null;

  const handleSave = async () => {
    if (!predictionId || !outcome) return;
    setSaving(true);
    setSaveError("");
    try {
      await api.patch(`/predict/${predictionId}/outcome`, { actual_outcome: outcome });
      setOutcome("");
      onOpenChange(false);
      onSaved();
    } catch (err) {
      setSaveError(getApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-sm">
      <div className="pp-glass-card w-full max-w-lg rounded-3xl p-6">
        <h3 className="font-display text-2xl text-[var(--pp-foreground)]">Update Pregnancy Outcome</h3>
        <p className="mt-1 text-sm text-[var(--pp-muted)]">Prediction #{predictionId ?? "-"} · record the confirmed diagnosis for this ET.</p>
        <div className="mt-6 grid grid-cols-1 gap-4">
          <Field label="Confirmed Outcome" helper="'Open' means the recipient was not confirmed pregnant.">
            <SelectField value={outcome} onValueChange={setOutcome} placeholder="Select outcome" options={["Pregnant", "Open"]} />
          </Field>
        </div>
        {saveError && <p className="mt-3 text-sm text-red-600">{saveError}</p>}
        <div className="mt-6 flex justify-end gap-2">
          <button type="button" className="pp-button pp-button-ghost" onClick={() => onOpenChange(false)} disabled={saving}>Cancel</button>
          <button type="button" className="pp-button pp-button-primary" onClick={handleSave} disabled={saving || !outcome}>
            {saving ? "Saving…" : "Save Outcome"}
          </button>
        </div>
      </div>
    </div>
  );
}

type ModelQuality = {
  betterThanChance: boolean;
  interpretation: string;
  version: string | null;
  /** The verdict sentence from the model's record (AIG-8), shown before any estimate. */
  experimental: boolean;
  statement: string | null;
};


/** The chip shows the band the API assigned, never a second one computed here.
 *  This previously banded at 30/50/75 with its own labels while the API banded
 *  at 35/65, so the screen could show "Moderate Probability" beside a Low
 *  prediction band. One source of truth: prediction.risk_band. */
function getBandTone(band: string | null | undefined) {
  switch (band) {
    case "High": return { label: "High band", tone: "success" as const };
    case "Moderate": return { label: "Moderate band", tone: "sage" as const };
    case "Low": return { label: "Low band", tone: "warning" as const };
    default: return null;
  }
}

/** "Fresh or frozen: Fresh": the input and this case's value (SRS FR5.9). No factor is invented when there is none. */
function describeContribution(contribution: ShapContribution) {
  const label = INPUT_LABELS[contribution.feature] ?? formatFeatureName(contribution.feature);
  return contribution.case_value ? `${label}: ${contribution.case_value}` : label;
}

function derivePositiveFactors(prediction: PredictionResult) {
  return prediction.shap_explanation.contributions
    .filter((contribution) => contribution.value > 0)
    .sort((a, b) => b.value - a.value)
    .slice(0, 4)
    .map(describeContribution);
}

function deriveRiskFactors(prediction: PredictionResult) {
  return prediction.shap_explanation.contributions
    .filter((contribution) => contribution.value < 0)
    .sort((a, b) => a.value - b.value)
    .slice(0, 4)
    .map(describeContribution);
}

function isModelInfo(value: unknown): value is ModelInfo {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Record<string, unknown>;
  return typeof candidate.model_name === "string" && typeof candidate.model_version === "string" && typeof candidate.n_features === "number";
}

function isPredictionResult(value: unknown): value is PredictionResult {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Record<string, unknown>;
  const shap = candidate.shap_explanation as Record<string, unknown> | undefined;
  return (
    typeof candidate.probability === "number" &&
    typeof candidate.risk_band === "string" &&
    !!shap &&
    Array.isArray(shap.contributions)
  );
}

/** The server's reason first (for example which key inputs are missing, SRS FR5.22), never "status code 422". */
function getApiErrorMessage(error: unknown) {
  return apiErrorMessage(error);
}

function formatFeatureName(name: string): string {
  if (name.includes("__")) {
    const [base, value] = name.split("__");
    const label = base.replace(/_/g, " ").replace(/\b\w/g, (char) => char.toUpperCase());
    return `${label}: ${value}`;
  }
  return name
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase())
    .replace("Cl ", "CL ")
    .replace("Bc ", "BC ")
    .replace("Bw ", "BW ")
    .replace("Opu", "OPU");
}

const predictionPageStyles = `
  .pp-page {
    --pp-background: #EAF1F1;
    --pp-foreground: #2E3645;
    --pp-card: rgba(255,255,255,0.9);
    --pp-muted: #3F4758;
    --pp-muted-bg: #EAF1F1;
    --pp-border: rgba(46, 54, 69, 0.1);
    --pp-primary: #2E3645;
    --pp-sage: #94A9BE;
    --pp-ocean: #3d6f81;
    --pp-leaf: #94A9BE;
    --pp-foam: #f6faf7;
    --pp-success: #596070;
    --pp-warning: #7a5a12;
    --pp-destructive: #9d3730;
    min-height: 100vh;
    color: var(--pp-foreground);
    background:
      radial-gradient(ellipse at top left, rgba(148, 169, 190, 0.30), transparent 45%),
      radial-gradient(ellipse at bottom right, rgba(234, 241, 241, 0.55), transparent 45%),
      var(--pp-background);
    border-radius: 28px;
    overflow: hidden;
  }

  .pp-glass-card {
    background: var(--pp-card);
    border: 1px solid var(--pp-border);
    box-shadow: 0 18px 48px -26px rgba(46, 54, 69, 0.3), inset 0 1px 0 rgba(255,255,255,0.7);
    backdrop-filter: blur(16px) saturate(1.15);
    -webkit-backdrop-filter: blur(16px) saturate(1.15);
  }

  .pp-gradient-primary {
    background: linear-gradient(135deg, #2E3645, #596070);
  }

  .pp-input {
    width: 100%;
    min-height: 44px;
    border-radius: 12px;
    border: 1px solid var(--pp-border);
    background: rgba(255,255,255,0.7);
    padding: 0 12px;
    color: var(--pp-foreground);
    outline: none;
    transition: border-color 0.2s, box-shadow 0.2s, background 0.2s;
  }

  .pp-input:focus {
    border-color: rgba(89, 96, 112, 0.7);
    box-shadow: 0 0 0 5px rgba(89, 96, 112, 0.12);
    background: white;
  }

  textarea.pp-input {
    padding-top: 12px;
    padding-bottom: 12px;
  }

  .pp-button {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 8px;
    border-radius: 12px;
    padding: 10px 14px;
    font-size: 14px;
    font-weight: 700;
    transition: transform 0.2s, opacity 0.2s, background 0.2s;
  }

  .pp-button:hover:not(:disabled) {
    transform: translateY(-1px);
  }

  .pp-button:disabled {
    cursor: not-allowed;
    opacity: 0.65;
  }

  .pp-button-primary {
    border: 1px solid transparent;
    background: linear-gradient(135deg, #2E3645, #596070);
    color: white;
    box-shadow: 0 10px 30px -14px rgba(89, 96, 112, 0.55);
  }

  .pp-button-outline {
    border: 1px solid var(--pp-border);
    background: rgba(255,255,255,0.56);
    color: var(--pp-foreground);
  }

  .pp-button-ghost {
    border: 1px solid transparent;
    background: transparent;
    color: var(--pp-foreground);
  }

  .pp-icon-button,
  .pp-table-button {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    border-radius: 10px;
    padding: 8px;
    color: var(--pp-foreground);
    transition: background 0.2s;
  }

  .pp-table-button {
    padding: 8px 10px;
    font-size: 12px;
    font-weight: 700;
  }

  .pp-icon-button:hover,
  .pp-table-button:hover {
    background: rgba(23, 129, 111, 0.1);
  }

  .pp-badge {
    display: inline-flex;
    align-items: center;
    border-radius: 999px;
    border: 1px solid;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 700;
  }

  .pp-badge-success { border-color: rgba(27,155,103,0.3); background: rgba(27,155,103,0.12); color: var(--pp-success); }
  .pp-badge-sage { border-color: rgba(148, 169, 190,0.45); background: rgba(148, 169, 190,0.2); color: var(--pp-foreground); }
  .pp-badge-warning { border-color: rgba(214,158,46,0.38); background: rgba(214,158,46,0.15); color: #8a5a00; }
  .pp-badge-destructive { border-color: rgba(217,77,77,0.3); background: rgba(217,77,77,0.12); color: var(--pp-destructive); }
`;
