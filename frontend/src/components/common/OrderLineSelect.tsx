import { useOpenOrderLines, type OpenOrderLine } from "@/lib/resources";

/**
 * The client order line an OPU session or IVF batch serves (migration 061). Optional: work for the programme serves
 * none. A line already chosen stays shown when its order has since closed, named by `currentLabel`. `onPick` hears the
 * line chosen, so a form can fill in what the order already says (DEC-174).
 */
export default function OrderLineSelect({ value, onChange, onPick, id, className, currentLabel }: {
  value: string; onChange: (value: string) => void; onPick?: (line: OpenOrderLine | null) => void; id?: string;
  className?: string; currentLabel?: string | null;
}) {
  const lines = useOpenOrderLines();
  const listed = lines.data ?? [];
  const kept = value && !listed.some((l) => String(l.line_id) === value);
  return (
    <select id={id} className={className} value={value} onChange={(e) => { onChange(e.target.value); onPick?.(listed.find((l) => String(l.line_id) === e.target.value) ?? null); }} data-order-line-select>
      <option value="">{lines.loading && !lines.data ? "Loading…" : "None (the programme's own work)"}</option>
      {kept && <option value={value}>{currentLabel ?? `Order line ${value}`}</option>}
      {listed.map((l) => (
        <option key={l.line_id} value={l.line_id}>
          {[l.label, l.client_name, l.donor_tag ? `donor ${l.donor_tag}` : null, l.sire_name ? `sire ${l.sire_name}` : null].filter(Boolean).join(" · ")}
        </option>
      ))}
    </select>
  );
}
