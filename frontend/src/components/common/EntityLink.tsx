import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "@/contexts/auth";
import { paths } from "@/lib/entityPaths";
import { NOT_RECORDED } from "@/lib/format";
import { getPermissions } from "@/lib/roleRoutes";
import { useEmbryoNames } from "@/lib/embryoNames";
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

/**
 * A link to a farm's or a client's page. Those pages are the administrators' (owner, 2 December, DEC-161): for any
 * other role the farm or client is named as plain text, not linked to a page that would refuse them.
 */
export function FarmClientLink({ to, children, mono }: { to: string | null | undefined; children: ReactNode; mono?: boolean }) {
  const { user } = useAuth();
  return <EntityLink to={getPermissions(user?.role).canViewFarmsAndClients ? to : null} mono={mono}>{children}</EntityLink>;
}

/**
 * A link to an embryo's page. That page is the laboratory's: for a role that does not read the lab (veterinarians,
 * DEC-82) the embryo is named as plain text, not linked to a page that would refuse them.
 */
export function EmbryoLink({ id, children }: { id: number; children?: ReactNode }) {
  const { user } = useAuth();
  const name = useEmbryoNames();  // DEC-188: named by its code unless told otherwise
  return <EntityLink to={getPermissions(user?.role).canViewLab ? paths.embryo(id) : null}>{children ?? name(id)}</EntityLink>;
}
