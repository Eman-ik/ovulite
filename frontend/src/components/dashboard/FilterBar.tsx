import { useState } from "react";
import type { DashboardFilterOptions, DashboardFilterValues } from "@/lib/types";
import { datesReady } from "./dashboardFilters";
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
      {/* Remade whenever the saved range changes (a chart click, the topbar), so the fields start from it. */}
      <DateFields
        key={`${filters.date_from ?? ""}|${filters.date_to ?? ""}`}
        savedFrom={filters.date_from}
        savedTo={filters.date_to}
        showFrom={visible.has("date_from")}
        showTo={visible.has("date_to")}
        onRange={(date_from, date_to) => set({ date_from, date_to })}
      />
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

/**
 * The From and To fields. What is typed stays here; it reaches the filters (and the server) only as a whole range: neither
 * date, or both, each from 2000 on, the first not after the second (datesReady). A date field reports every half-typed
 * value ("0002-01-02" after two digits of the year), which once made the dashboard say it could not load (2 December).
 */
function DateFields({ savedFrom, savedTo, showFrom, showTo, onRange }: {
  savedFrom?: string;
  savedTo?: string;
  showFrom: boolean;
  showTo: boolean;
  onRange: (from: string | undefined, to: string | undefined) => void;
}) {
  const [from, setFrom] = useState(savedFrom ?? "");
  const [to, setTo] = useState(savedTo ?? "");
  const setDates = (nextFrom: string, nextTo: string) => {
    setFrom(nextFrom);
    setTo(nextTo);
    if (datesReady(nextFrom, nextTo)) onRange(nextFrom || undefined, nextTo || undefined);
  };
  if (!showFrom && !showTo) return null;
  return (
    <>
      {showFrom && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">From</Label>
          <input
            aria-label="From"
            type="date"
            value={from}
            onChange={(e) => setDates(e.target.value, to)}
            className="h-9 rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]"
          />
        </div>
      )}
      {showTo && (
        <div className="flex flex-col gap-1">
          <Label className="text-xs dash-muted">To</Label>
          <input
            aria-label="To"
            type="date"
            value={to}
            onChange={(e) => setDates(from, e.target.value)}
            className="h-9 rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]"
          />
        </div>
      )}
      {!datesReady(from, to) && (
        <p className="basis-full text-xs text-[#7a5a12]" role="status" data-dates-pending>
          Choose both dates, from 2000 on, the first not after the second. Until then the figures keep the last full range.
        </p>
      )}
    </>
  );
}
