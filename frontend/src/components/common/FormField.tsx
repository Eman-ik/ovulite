import type { ReactNode } from "react";

/** A labelled control. Required fields carry *, optional ones say so; an error replaces the hint. */
export function Field({
  label,
  required,
  hint,
  error,
  unit,
  children,
}: {
  label: string;
  required?: boolean;
  hint?: string;
  error?: string;
  /** Shown after the label, e.g. "mm" or "count". */
  unit?: string;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="text-sm font-medium text-[var(--foreground)]">
        {label}
        {unit && <span className="font-normal text-[#3F4758]"> ({unit})</span>}
        {required ? <span className="text-[#9d3730]"> *</span> : <span className="font-normal text-[#3F4758]"> · optional</span>}
      </span>
      <div className="mt-1">{children}</div>
      {error ? <span className="mt-1 block text-xs text-[#9d3730]">{error}</span> : hint ? <span className="mt-1 block text-xs text-[#3F4758]">{hint}</span> : null}
    </label>
  );
}
