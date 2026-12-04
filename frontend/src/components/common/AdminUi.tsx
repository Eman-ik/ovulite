import { useEffect, type ReactNode } from "react";
import { AlertTriangle, Check, X, type LucideIcon } from "lucide-react";

/**
 * Small pieces of the administrators' forms: a labelled field, a submit row, an icon button, a banner and a modal.
 * Shared by Users & Roles and the farms' Sites tab (moved out of the Users page on 4 December 2026, DEC-167).
 */

export function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-medium uppercase tracking-wide dash-muted">
        {label}
      </span>
      {children}
      {hint && <p className="mt-1 text-xs dash-muted">{hint}</p>}
    </label>
  );
}

export function SubmitRow({
  busy,
  disabled,
  label,
}: {
  busy: boolean;
  disabled: boolean;
  label: string;
}) {
  return (
    <button
      type="submit"
      disabled={busy || disabled}
      className="mt-2 inline-flex h-10 w-full items-center justify-center rounded-xl bg-[var(--primary)] text-sm font-semibold text-[var(--primary-foreground)] transition hover:bg-[#596070] disabled:opacity-40"
    >
      {busy ? "Working…" : label}
    </button>
  );
}

export function IconButton({
  label,
  icon: Icon,
  onClick,
}: {
  label: string;
  icon: LucideIcon;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      onClick={onClick}
      className="rounded-lg p-2 dash-muted transition hover:bg-black/[0.05]"
    >
      <Icon className="h-4 w-4" />
    </button>
  );
}

export function Banner({
  tone,
  title,
  body,
}: {
  tone: "ok" | "warn" | "error";
  title: string;
  body?: string;
}) {
  const styles = {
    ok: "border-[rgba(148, 169, 190,0.34)] bg-[#eef2f6] text-[#3F4758]",
    warn: "border-[rgba(122,90,18,0.28)] bg-[#f8f1e3] text-[#7a5a12]",
    error: "border-[rgba(157,55,48,0.28)] bg-[#f7eceb] text-[#9d3730]",
  }[tone];
  return (
    <div className={`rounded-2xl border p-4 text-sm ${styles}`}>
      <p className="flex items-center gap-2 font-semibold">
        {tone === "ok" ? <Check className="h-4 w-4" /> : <AlertTriangle className="h-4 w-4" />}
        {title}
      </p>
      {body && <p className="mt-1">{body}</p>}
    </div>
  );
}

export function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      onClick={onClose}
      role="presentation"
    >
      <div
        className="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-2xl bg-[var(--card)] p-5 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-label={title}
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-base font-semibold dash-heading">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="rounded-lg p-1.5 dash-muted transition hover:bg-black/[0.05]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}
