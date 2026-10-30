import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { NOT_RECORDED } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * A link to a record, or the label as plain text when there is no verified
 * link to follow. Never links to a guessed id.
 */
export function EntityLink({
  to,
  children,
  className,
  mono,
}: {
  to: string | null | undefined;
  children: ReactNode;
  className?: string;
  /** Monospace, for identifiers where leading zeros and punctuation matter. */
  mono?: boolean;
}) {
  const empty = children === null || children === undefined || children === "";
  const content = empty ? NOT_RECORDED : children;
  const cls = cn(mono && "font-mono text-[0.92em]", className);
  if (!to || empty) return <span className={cn(cls, empty && "text-[#3F4758]")}>{content}</span>;
  return (
    <Link
      to={to}
      className={cn(
        "font-medium text-[var(--foreground)] underline decoration-[rgba(46,54,69,0.3)] underline-offset-[3px] hover:decoration-[var(--foreground)]",
        cls
      )}
    >
      {content}
    </Link>
  );
}
