import { useState } from "react";
import api from "@/lib/api";
import { useAllClients, useAllSites } from "@/lib/resources";
import { apiErrorMessage } from "@/lib/useApiQuery";

const control = "h-9 w-full rounded-xl border border-[var(--border)] bg-white px-2 text-sm";

/**
 * SRS FR2.52, FR4.30 (Phase 4c): a cycle's client and farm, linked once they are known (none of the 38 imported cycles
 * but two names its client). The farm comes from the farms register; the server refuses a site that keeps no animals.
 */
export function CycleLinks<T extends { cycle_id: number; client_id?: number | null; farm_id?: number | null }>({ cycle, onSaved }: {
  cycle: T;
  onSaved: (updated: T) => void;
}) {
  const clients = useAllClients();
  const sites = useAllSites();
  const farms = (sites.data ?? []).filter((s) => s.is_farm);
  const [clientId, setClientId] = useState(cycle.client_id != null ? String(cycle.client_id) : "");
  const [farmId, setFarmId] = useState(cycle.farm_id != null ? String(cycle.farm_id) : "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const changed = clientId !== (cycle.client_id != null ? String(cycle.client_id) : "")
    || farmId !== (cycle.farm_id != null ? String(cycle.farm_id) : "");

  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const { data } = await api.patch<T>(`/inseminations/${cycle.cycle_id}`, {
        client_id: clientId ? Number(clientId) : null, farm_id: farmId ? Number(farmId) : null,
      });
      onSaved(data);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid gap-2 rounded-xl border border-[var(--border)] p-3 sm:grid-cols-[1fr_1fr_auto]" data-cycle-links>
      <label className="text-xs dash-muted">Client
        <select id="cycle_client" className={control} value={clientId} onChange={(e) => setClientId(e.target.value)}>
          <option value="">Client not recorded</option>
          {(clients.data ?? []).map((c) => <option key={c.client_id} value={c.client_id}>{c.name}</option>)}
        </select>
      </label>
      <label className="text-xs dash-muted">Farm
        <select id="cycle_farm" className={control} value={farmId} onChange={(e) => setFarmId(e.target.value)}>
          <option value="">Farm not recorded</option>
          {farms.map((f) => <option key={f.laboratory_id} value={f.laboratory_id}>{f.name}</option>)}
        </select>
      </label>
      <button type="button" disabled={busy || !changed} onClick={() => void save()}
        className="h-9 self-end rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium disabled:opacity-50">
        {busy ? "Saving…" : "Save links"}
      </button>
      {error && <p role="alert" className="text-xs text-[#9d3730] sm:col-span-3">{error}</p>}
    </div>
  );
}
