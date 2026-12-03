import api from "@/lib/api";
import { useApiQuery } from "@/lib/useApiQuery";
import type { RoleHomeResponse } from "@/lib/types";

/** The role's home figures from the server (GET /dashboard/home). Shared by the home cards and the administrator's page. */
export function useHomeQuery() {
  return useApiQuery<RoleHomeResponse>(
    "dashboard/home",
    (signal) => api.get<RoleHomeResponse>("/dashboard/home", { signal }).then((r) => r.data),
    { staleMs: 15_000 },
  );
}
