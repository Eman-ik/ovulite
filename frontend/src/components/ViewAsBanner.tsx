import { useState } from "react";
import api from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { getRoleDisplayName } from "@/lib/roleRoutes";
import { apiErrorMessage } from "@/lib/useApiQuery";
import { setViewAsRole } from "@/lib/viewAs";

/** SRS FR1.26: said on every screen while an administrator views as another role, with the way back. */
export function ViewAsBanner() {
  const { user } = useAuth();
  const [error, setError] = useState("");
  if (!user?.viewing_as) return null;
  const stop = async () => {
    try {
      await api.post("/auth/view-as", { role: null });
    } catch (err) {
      setError(apiErrorMessage(err));
    }
    setViewAsRole(null);
    window.location.assign("/settings");
  };
  return (
    <div role="status" data-viewing-as={user.viewing_as} className="sticky top-0 z-[70] flex flex-wrap items-center justify-center gap-3 bg-[#2E3645] px-4 py-2 text-sm text-[#EAF1F1]">
      <span>Viewing as {getRoleDisplayName(user.viewing_as)}, read-only: nothing can be changed.{error && ` ${error}`}</span>
      <button type="button" onClick={() => void stop()} className="rounded-full bg-[#EAF1F1] px-4 py-1 text-xs font-semibold text-[#2E3645]">Stop viewing</button>
    </div>
  );
}
