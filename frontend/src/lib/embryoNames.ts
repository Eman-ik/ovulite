import api from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { useApiQuery } from "@/lib/useApiQuery";

/**
 * An embryo is named by its code, EM-<year>-<nnnn> (DEC-188), never by its database number. An answer that carries
 * the embryo itself has `code`; a screen that knows only `embryo_id` reads every code once (`GET /embryos/codes`,
 * for the roles that read embryos) and falls back to "#id" until it has it, or for a role that does not.
 */
export const embryoName = (e: { embryo_id: number; code?: string | null }) => e.code || `#${e.embryo_id}`;

/** Under "list:embryos", so a screen that changes an embryo and clears that list clears this too. */
const KEY = "list:embryos:codes";

export function useEmbryoNames(): (id: number | null | undefined) => string {
  const { user } = useAuth();
  const p = getPermissions(user?.role);
  const reads = p.canViewLab || p.canEnterETData;  // GET /embryos/ is administrators', the laboratory's and the vets'
  const q = useApiQuery<Record<number, string>>(reads ? KEY : null, async (signal) => {
    const { data } = await api.get<{ embryo_id: number; code: string }[]>("/embryos/codes", { signal });
    return Object.fromEntries(data.map((c) => [c.embryo_id, c.code]));
  }, { staleMs: 60_000 });
  return (id) => (id == null ? "" : q.data?.[id] ?? `#${id}`);
}
