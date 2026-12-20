import { useHomeQuery } from "@/features/dashboard/homeQuery";
import { useReloadOnSave } from "@/lib/useReloadOnSave";

/**
 * Counts of work waiting for an administrator, read from the server's home figures (GET /dashboard/home). The keys are
 * the figures' own keys; the paths are the sidebar entries they belong to. Nothing here is a number: a count the server
 * did not return is absent, and the screens show it as a dash, never as zero.
 */
export const WAITING = {
  messages: { key: "messages_waiting", path: "/messages", label: "Messages from visitors" },
  approvals: { key: "signups_waiting", path: "/settings/users", label: "Sign-ups waiting for approval" },
  reviewFlags: { key: "review_flags_open", path: "/data/review-flags", label: "Review flags open" },
} as const;

/** The count for each waiting figure, by its figure key. Undefined until the server answers for this role. */
export function useWaitingCounts(): Partial<Record<string, number>> {
  const home = useHomeQuery();
  useReloadOnSave(home.reload);  // DEC-200: a message answered leaves the count at once
  const counts: Partial<Record<string, number>> = {};
  for (const item of home.data?.items ?? []) {
    if (typeof item.value === "number") counts[item.key] = item.value;
  }
  return counts;
}
