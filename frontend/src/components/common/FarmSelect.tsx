import { useAllSites } from "@/lib/resources";

/**
 * A farm chosen from the farms register (SRS FR2.33, FR2.12; Phase 4b, migration 046): the sites that keep animals.
 * Nothing is typed, so a spelling cannot make a second farm; an administrator adds a farm in Settings › Users and
 * sites. A value already on the record that is not in the register is kept and shown as recorded.
 */
export default function FarmSelect({ id, value, onChange, className }: {
  id?: string;
  value: string;
  onChange: (farm: string) => void;
  className?: string;
}) {
  const sites = useAllSites();
  const farms = (sites.data ?? []).filter((s) => s.is_farm && s.active).map((s) => s.name)
    .sort((a, b) => a.localeCompare(b));
  const recorded = value && !farms.some((f) => f.toLowerCase() === value.trim().toLowerCase()) ? value : null;
  return (
    <select id={id} className={className} value={value} onChange={(e) => onChange(e.target.value)} data-farm-select>
      <option value="">No farm</option>
      {recorded && <option value={recorded}>{recorded} (as recorded, not in the register)</option>}
      {farms.map((f) => <option key={f} value={f}>{f}</option>)}
    </select>
  );
}
