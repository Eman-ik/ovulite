import { Link, Navigate } from "react-router-dom";
import { LogOut } from "lucide-react";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { SilkBackdrop } from "@/components/backdrop/SilkBackdrop";

/**
 * Where a viewer lands after signing in. A viewer is an outside prospect (DEC-21): the API refuses them every
 * programme record (PLAN step 2.1), so this page reads nothing from it and promises nothing that does not exist.
 * The public results page a viewer will read is PLAN step 5.1.
 */
export default function ViewerWelcomePage() {
  const { user, logout } = useAuth();
  if (user && getPermissions(user.role).canViewStaffData) return <Navigate to="/dashboard" replace />;

  return (
    <div className="relative isolate flex min-h-screen w-full items-center justify-center overflow-hidden px-4 py-10">
      <SilkBackdrop />
      <main
        className="relative z-10 w-full max-w-[560px] rounded-[36px] p-8 sm:p-10"
        style={{
          background: "rgba(255, 255, 255, 0.74)",
          backdropFilter: "blur(22px) saturate(140%)",
          WebkitBackdropFilter: "blur(22px) saturate(140%)",
          border: "1px solid rgba(255, 255, 255, 0.6)",
          boxShadow: "0 24px 60px -18px rgba(46, 54, 69, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.7)",
        }}
      >
        <h1 className="text-[30px] font-medium tracking-tight text-[#2E3645]">Welcome{user ? `, ${user.username}` : ""}</h1>
        <div className="mt-4 space-y-3 text-[15px] leading-relaxed text-[#2E3645]">
          <p>Your account has been approved as a viewer.</p>
          <p>
            Ovulite's transfer, laboratory and animal records are for the programme's own team, so a viewer account does
            not open them. A page of the programme's published results, for visitors and viewers, is being built; it
            is not ready yet.
          </p>
          <p className="text-[#3F4758]">
            If you work on the programme, ask an administrator to give your account the role you need.
          </p>
        </div>
        <div className="mt-8 flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={logout}
            className="inline-flex items-center gap-2 rounded-full bg-[#2E3645] px-5 py-2.5 text-sm font-semibold text-[#EAF1F1] transition hover:bg-[#3F4758]"
          >
            <LogOut className="h-4 w-4" aria-hidden />
            Sign out
          </button>
          <Link to="/change-password" className="text-sm font-semibold text-[#2E3645] underline underline-offset-4">
            Change password
          </Link>
          <Link to="/" className="text-sm font-semibold text-[#2E3645] underline underline-offset-4">
            Ovulite home page
          </Link>
        </div>
      </main>
    </div>
  );
}
