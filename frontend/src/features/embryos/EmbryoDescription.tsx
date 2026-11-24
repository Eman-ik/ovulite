import { useState } from "react";
import api from "@/lib/api";
import { Panel } from "@/components/common/Panel";
import Working from "@/components/common/Working";
import { apiErrorMessage } from "@/lib/useApiQuery";

interface Description { embryo_id: number; described_at: string; note: string; parts: { title: string; text: string; ai: boolean }[] }

/**
 * SRS FR6.20 (Phase 7g): this embryo described from its own saved records and the installed models' kept results, asked for
 * by its ID. Nothing is generated and no question is answered; AI parts are labelled, and what is not recorded is said.
 */
export function EmbryoDescription({ embryoId }: { embryoId: number }) {
  const [description, setDescription] = useState<Description | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ask = async () => {
    setBusy(true);
    setError(null);
    try {
      setDescription((await api.get<Description>(`/embryos/${embryoId}/description`)).data);
    } catch (e) {
      setError(apiErrorMessage(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Panel title="Description" description="Written from this embryo's records and the installed models' kept results only (SRS FR6.20)."
      actions={<button type="button" disabled={busy} onClick={() => void ask()} className="h-8 rounded-lg border border-[var(--border)] bg-white px-3 text-xs font-medium">Describe this embryo</button>}>
      <div data-embryo-description>
        {busy && <Working label="Reading this embryo's records" />}
        {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
        {!description && !busy && !error && <p className="text-sm text-[#3F4758]">Not asked for yet.</p>}
        {description && (
          <div className="space-y-3 text-sm text-[#2E3645]">
            {description.parts.map((p) => (
              <div key={p.title} data-ai={p.ai}>
                <p className="font-semibold">{p.title}</p>
                <p className={p.ai ? "border-l-2 border-[#94A9BE] pl-3" : undefined}>{p.text}</p>
              </div>
            ))}
            <p className="text-xs text-[#3F4758]">{description.note}</p>
          </div>
        )}
      </div>
    </Panel>
  );
}
