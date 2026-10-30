import type { ReactNode } from "react";
import { AlertTriangle, Inbox, Lock, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import { cn } from "@/lib/utils";

/** Grey placeholder block; the shimmer stops under prefers-reduced-motion. */
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("ov-skeleton h-4", className)} />;
}

export function LoadingSkeleton({ rows = 6, label = "Loading" }: { rows?: number; label?: string }) {
  return (
    <div role="status" aria-live="polite" className="space-y-3">
      <span className="sr-only">{label}…</span>
      <Skeleton className="h-9 w-full" />
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-7" />
      ))}
    </div>
  );
}

export function CardsSkeleton({ count = 4 }: { count?: number }) {
  return (
    <div role="status" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <span className="sr-only">Loading…</span>
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="dash-card space-y-3">
          <Skeleton className="h-3 w-24" />
          <Skeleton className="h-8 w-20" />
          <Skeleton className="h-3 w-32" />
        </div>
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
  icon: Icon = Inbox,
  compact,
}: {
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  icon?: typeof Inbox;
  compact?: boolean;
}) {
  return (
    <div className={cn("flex flex-col items-center text-center", compact ? "py-6" : "py-12")}>
      <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-2xl bg-[#EEF3F6] text-[#3F4758]">
        <Icon className="h-5 w-5" strokeWidth={1.75} aria-hidden />
      </div>
      <p className="text-sm font-semibold text-[var(--foreground)]">{title}</p>
      {description && <div className="mt-1 max-w-md text-sm text-[var(--muted-foreground)]">{description}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title = "This could not be loaded",
  message,
  onRetry,
  compact,
}: {
  title?: string;
  message?: string | null;
  onRetry?: () => void;
  compact?: boolean;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-center rounded-2xl border border-[#e6c0bd] bg-[#fdf6f5] text-center",
        compact ? "px-4 py-5" : "px-6 py-10"
      )}
    >
      <AlertTriangle className="mb-2 h-5 w-5 text-[#9d3730]" strokeWidth={1.75} aria-hidden />
      <p className="text-sm font-semibold text-[#9d3730]">{title}</p>
      {message && <p className="mt-1 max-w-lg text-sm text-[#3F4758]">{message}</p>}
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 inline-flex items-center gap-2 rounded-xl border border-[var(--border)] bg-white px-3 py-1.5 text-xs font-medium text-[var(--foreground)] hover:bg-black/[0.03]"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden /> Try again
        </button>
      )}
    </div>
  );
}

export function AccessDenied({ what = "this page" }: { what?: string }) {
  return (
    <div className="dash-card mx-auto mt-6 max-w-xl">
      <EmptyState
        icon={Lock}
        title={`Your role does not have access to ${what}`}
        description="Ask an administrator if you need it. The server enforces the same rule, so hiding the link is not the only protection."
        action={
          <Link to="/dashboard" className="text-sm font-medium text-[var(--foreground)] underline underline-offset-4">
            Back to the dashboard
          </Link>
        }
      />
    </div>
  );
}
