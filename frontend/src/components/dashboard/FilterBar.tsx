import type { DashboardFilterOptions, DashboardFilterValues } from "@/lib/types";
import { Select } from "@/components/ui/select";
import { Label } from "@/components/ui/label";

type FilterBarProps = {
  filters: DashboardFilterValues;
  options: DashboardFilterOptions | null;
  onChange: (next: DashboardFilterValues) => void;
  visibleFields?: Array<keyof DashboardFilterValues>;
};

const ALL_FIELDS: Array<keyof DashboardFilterValues> = [
  "date_from",
  "date_to",
  "farm_location",
  "breed",
  "donor_id",
  "sire_id",
  "embryologist_id",
  "technician_id",
  "protocol_id",
  "fresh_or_frozen",
];

export default function FilterBar({ filters, options, onChange, visibleFields }: FilterBarProps) {
  const visible = new Set(visibleFields ?? ALL_FIELDS);

  const set = (patch: Partial<DashboardFilterValues>) => onChange({ ...filters, ...patch });

  return (
    <div className="dash-card flex flex-wrap items-end gap-3 !p-4">
      {visible.has("date_from") && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">From</Label>
          <input
            aria-label="From"
            type="date"
            value={filters.date_from ?? ""}
            onChange={(e) => set({ date_from: e.target.value || undefined })}
            className="h-9 rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]"
          />
        </div>
      )}
      {visible.has("date_to") && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">To</Label>
          <input
            aria-label="To"
            type="date"
            value={filters.date_to ?? ""}
            onChange={(e) => set({ date_to: e.target.value || undefined })}
            className="h-9 rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]"
          />
        </div>
      )}
      {visible.has("farm_location") && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">Farm</Label>
          <Select
            aria-label="Farm"
            value={filters.farm_location ?? ""}
            onChange={(e) => set({ farm_location: e.target.value || undefined })}
            className="min-w-[140px]"
          >
            <option value="">All Farms</option>
            {options?.farm_locations.map((f) => (
              <option key={f} value={f}>{f}</option>
            ))}
          </Select>
        </div>
      )}
      {visible.has("breed") && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">Breed</Label>
          <Select
            aria-label="Breed"
            value={filters.breed ?? ""}
            onChange={(e) => set({ breed: e.target.value || undefined })}
            className="min-w-[120px]"
          >
            <option value="">All Breeds</option>
            {options?.breeds.map((b) => (
              <option key={b} value={b}>{b}</option>
            ))}
          </Select>
        </div>
      )}
      {visible.has("donor_id") && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">Donor</Label>
          <Select
            aria-label="Donor"
            value={filters.donor_id ?? ""}
            onChange={(e) => set({ donor_id: e.target.value ? Number(e.target.value) : undefined })}
            className="min-w-[120px]"
          >
            <option value="">All Donors</option>
            {options?.donors.map((d) => (
              <option key={d.id} value={d.id}>{d.label}</option>
            ))}
          </Select>
        </div>
      )}
      {visible.has("sire_id") && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">Sire</Label>
          <Select
            aria-label="Sire"
            value={filters.sire_id ?? ""}
            onChange={(e) => set({ sire_id: e.target.value ? Number(e.target.value) : undefined })}
            className="min-w-[140px]"
          >
            <option value="">All Sires</option>
            {options?.sires.map((s) => (
              <option key={s.id} value={s.id}>{s.label}</option>
            ))}
          </Select>
        </div>
      )}
      {visible.has("embryologist_id") && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">Embryologist</Label>
          <Select
            aria-label="Embryologist"
            value={filters.embryologist_id ?? ""}
            onChange={(e) => set({ embryologist_id: e.target.value ? Number(e.target.value) : undefined })}
            className="min-w-[140px]"
          >
            <option value="">All Embryologists</option>
            {options?.technicians.map((t) => (
              <option key={t.id} value={t.id}>{t.label}</option>
            ))}
          </Select>
        </div>
      )}
      {visible.has("technician_id") && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">ET Technician</Label>
          <Select
            aria-label="ET Technician"
            value={filters.technician_id ?? ""}
            onChange={(e) => set({ technician_id: e.target.value ? Number(e.target.value) : undefined })}
            className="min-w-[140px]"
          >
            <option value="">All Technicians</option>
            {options?.technicians.map((t) => (
              <option key={t.id} value={t.id}>{t.label}</option>
            ))}
          </Select>
        </div>
      )}
      {visible.has("protocol_id") && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">Protocol</Label>
          <Select
            aria-label="Protocol"
            value={filters.protocol_id ?? ""}
            onChange={(e) => set({ protocol_id: e.target.value ? Number(e.target.value) : undefined })}
            className="min-w-[160px]"
          >
            <option value="">All Protocols</option>
            {options?.protocols.map((p) => (
              <option key={p.id} value={p.id}>{p.label}</option>
            ))}
          </Select>
        </div>
      )}
      {visible.has("fresh_or_frozen") && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">Fresh/Frozen</Label>
          <Select
            aria-label="Fresh/Frozen"
            value={filters.fresh_or_frozen ?? ""}
            onChange={(e) => set({ fresh_or_frozen: e.target.value || undefined })}
            className="min-w-[120px]"
          >
            <option value="">Both</option>
            {options?.fresh_or_frozen.map((f) => (
              <option key={f} value={f}>{f}</option>
            ))}
          </Select>
        </div>
      )}
      <button
        onClick={() => onChange({})}
        className="h-9 rounded-xl border border-[var(--border)] bg-[var(--card)] px-3 text-xs font-medium dash-muted transition hover:bg-black/[0.05] hover:text-[var(--foreground)]"
      >
        Clear filters
      </button>
    </div>
  );
}
