import { useAuth } from "@/contexts/auth";
import { getPermissions, type Permission } from "@/lib/roleRoutes";

/** SRS FR2.49, REL-10 (Phase 4b): a stored record that breaks a rule written later, listed all the same, with the rule.
 *  Marked only for those who can correct that record (the owner, 20 December; DEC-197); the others see it listed. */
export function NeedsReview({ issues, correctedWith }: { issues: string[]; correctedWith: Permission }) {
  const { user } = useAuth();
  if (!getPermissions(user?.role)[correctedWith]) return null;
  return (
    <span className="block text-xs font-medium text-[#7a5a12]" title={issues.join("; ")} data-needs-review>
      Needs review: {issues[0]}{issues.length > 1 ? ` (+${issues.length - 1})` : ""}
    </span>
  );
}
