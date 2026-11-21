/** SRS FR2.49, REL-10 (Phase 4b): a stored record that breaks a rule written later, listed all the same, with the rule. */
export function NeedsReview({ issues }: { issues: string[] }) {
  return (
    <span className="text-xs font-medium text-[#7a5a12]" title={issues.join("; ")} data-needs-review>
      Needs review: {issues[0]}{issues.length > 1 ? ` (+${issues.length - 1})` : ""}
    </span>
  );
}
