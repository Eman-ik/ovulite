import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import api from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import type { DashboardAISummaryResponse } from "@/lib/types";
import { AlertTriangle, Brain } from "lucide-react";
import { etLabel } from "@/lib/etNumber";

interface ModelInfo {
  model_name: string;
  model_version: string;
  n_features: number;
  best_model_key: string;
  artifact_integrity_verified: boolean;
}

/** The model's recorded evaluation (GET /predict/performance), the same source as the prediction screen's warning. */
interface ModelVerdict {
  available: boolean;
  is_better_than_chance?: boolean | null;
}

const SHOWN_ROWS = 5;

export default function IntelligencePanel() {
  const { user } = useAuth();
  // Recording a pregnancy check is the field's work: the same permission as the Record checks screen.
  const canRecordOutcomes = getPermissions(user?.role).canEnterETData;
  const [modelInfo, setModelInfo] = useState<ModelInfo | null>(null);
  const [summary, setSummary] = useState<DashboardAISummaryResponse | null>(null);
  const [atChance, setAtChance] = useState(false);
  const [modelError, setModelError] = useState<string | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.allSettled([
      api.get<ModelInfo>("/predict/model-info"),
      api.get<DashboardAISummaryResponse>("/dashboard/ai-summary"),
      api.get<ModelVerdict>("/predict/performance"),
    ]).then(([modelRes, summaryRes, verdictRes]) => {
      if (cancelled) return;
      if (modelRes.status === "fulfilled") setModelInfo(modelRes.value.data);
      else setModelError("No prediction model is currently loaded.");
      if (summaryRes.status === "fulfilled") setSummary(summaryRes.value.data);
      else setSummaryError("Could not load pending outcomes or predicted bands.");
      // Only a recorded "not better than chance" adds the warning; no verdict adds nothing.
      if (verdictRes.status === "fulfilled") {
        const v = verdictRes.value.data;
        setAtChance(v.available && v.is_better_than_chance === false);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const recordLink = canRecordOutcomes ? (
    <Link to="/pregnancy/diagnosis" className="underline underline-offset-2 dash-heading">
      Record checks
    </Link>
  ) : (
    <span>Record checks</span>
  );

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <Brain className="h-[18px] w-[18px] text-[var(--primary)]" strokeWidth={1.75} />
        <h3 className="text-base font-semibold dash-heading">Ovulite Intelligence</h3>
      </div>

      {modelError && !modelInfo ? (
        <p className="text-sm dash-muted">{modelError}</p>
      ) : modelInfo ? (
        <div className="dash-tile p-3.5 text-sm">
          <p className="font-medium text-[var(--primary)]">
            {modelInfo.model_name} · {modelInfo.model_version}
          </p>
          <p className="mt-0.5 text-xs dash-muted">
            {modelInfo.n_features} features · best model: {modelInfo.best_model_key} ·{" "}
            {modelInfo.artifact_integrity_verified
              ? "model files match their checksums"
              : "model files do not match their checksums"}
          </p>
        </div>
      ) : (
        <p className="text-sm dash-muted">Loading model info…</p>
      )}

      {atChance && (
        <p className="flex items-start gap-1.5 text-xs text-[#7a5a12]">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
          Experimental: in its recorded evaluation this model is not distinguishable from chance, so its bands are not
          evidence about any transfer.
        </p>
      )}

      {summaryError ? (
        <p className="text-sm dash-muted">{summaryError}</p>
      ) : summary ? (
        <div className="space-y-3">
          <div>
            <p className="text-sm dash-muted">
              <span className="font-semibold dash-heading">{summary.pending_predictions_count}</span> predictions have
              no recorded pregnancy outcome yet.
            </p>
            {summary.pending_predictions_count > 0 && (
              <p className="mt-0.5 text-xs dash-muted">Record the result on {recordLink} to close them.</p>
            )}
          </div>

          <div>
            {/* risk_band "High" is a high predicted chance of pregnancy (ml/config.py, target 1 = Pregnant), not a risk. */}
            <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide dash-muted">
              Banded High, awaiting a first check ({summary.high_risk_total})
            </p>
            <p className="mb-1.5 text-xs dash-muted">
              The model predicted a {(summary.high_risk_threshold * 100).toFixed(0)}% or higher chance of pregnancy.
              These are model outputs, not results.
            </p>
            {summary.high_risk_total === 0 ? (
              <p className="text-sm dash-muted opacity-70">No transfer banded High is waiting for a first check.</p>
            ) : (
              <>
                <ul className="space-y-1.5">
                  {summary.high_risk_transfers.slice(0, SHOWN_ROWS).map((t) => (
                    <li
                      key={t.transfer_id}
                      className="flex items-center justify-between rounded-xl border border-[var(--border)] bg-white/60 px-3 py-2 text-xs text-[#2E3645]"
                    >
                      <span>
                        {etLabel(t)} {t.et_date ? `(${t.et_date})` : ""}
                      </span>
                      <span className="font-semibold">{(t.probability * 100).toFixed(0)}% predicted</span>
                    </li>
                  ))}
                </ul>
                {summary.high_risk_total > SHOWN_ROWS && (
                  <p className="mt-1.5 text-xs dash-muted">
                    Showing {SHOWN_ROWS} of {summary.high_risk_total}.
                  </p>
                )}
              </>
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
