import { useState } from "react";
import { Panel } from "@/components/common/Panel";
import api from "@/lib/api";
import { getRoleDisplayName, getRoleLandingPath } from "@/lib/roleRoutes";
import { apiErrorMessage } from "@/lib/useApiQuery";
import { setViewAsRole, VIEW_AS_ROLES, type ViewAsRole } from "@/lib/viewAs";

/** SRS FR1.26 (DEC-82): an administrator opens the application as another role, read-only; each use is audited. */
export function ViewAsPanel() {
  const [error, setError] = useState("");
  const start = async (role: ViewAsRole) => {
    setError("");
    try {
      await api.post("/auth/view-as", { role });
      setViewAsRole(role);
      window.location.assign(getRoleLandingPath(role));
    } catch (err) {
      setError(apiErrorMessage(err));
    }
  };
  return (
    <Panel title="View as a role" description="Opens the application exactly as that role sees it. Nothing can be changed while you view, and each use is kept in the audit trail.">
      <div className="flex flex-wrap gap-2" data-view-as>
        {VIEW_AS_ROLES.map((role) => (
          <button key={role} type="button" onClick={() => void start(role)} className="rounded-xl border border-[var(--border)] bg-white px-4 py-2 text-sm font-medium hover:bg-black/[0.03]">
            {getRoleDisplayName(role)}
          </button>
        ))}
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-[#9d3730]">{error}</p>}
    </Panel>
  );
}
