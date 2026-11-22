import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { KeyRound, LogOut } from "lucide-react";
import { useAuth } from "@/contexts/auth";
import { getRoleLandingPath } from "@/lib/roleRoutes";
import { apiErrorDetail } from "@/lib/useApiQuery";
import { SilkBackdrop } from "@/components/backdrop/SilkBackdrop";

/** The server's rule (SRS FR1.9); it also refuses very common passwords and says why. */
const MIN_PASSWORD_LENGTH = 10;

const inputClass =
  "w-full rounded-2xl border border-[var(--border)] bg-white/80 px-4 py-3 text-[15px] text-[#2E3645] outline-none " +
  "transition focus:bg-white focus:ring-4 focus:ring-[#596070]/20";

/**
 * A signed-in user sets a new password (SRS FR1.21). It is also where an account lands after an administrator's
 * reset (FR1.10): until a new password is set the API answers nothing else, and ProtectedRoute sends every other URL
 * here. It stands outside the staff shell, so a viewer can use it too.
 */
export default function ChangePasswordPage() {
  const { user, changePassword, logout } = useAuth();
  const forced = Boolean(user?.must_change_password);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const tooShort = next.length > 0 && next.length < MIN_PASSWORD_LENGTH;
  const mismatch = confirm.length > 0 && confirm !== next;
  const canSubmit = current.length > 0 && next.length >= MIN_PASSWORD_LENGTH && confirm === next && !busy;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSubmit) return;
    setBusy(true);
    setError("");
    try {
      await changePassword(current, next);
    } catch (err) {
      setError(apiErrorDetail(err) ?? "The password could not be changed. Please try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="relative isolate flex min-h-screen w-full items-center justify-center overflow-hidden px-4 py-10">
      <SilkBackdrop />
      <main
        className="relative z-10 w-full max-w-[520px] rounded-[36px] p-8 sm:p-10"
        style={{
          background: "rgba(255, 255, 255, 0.74)",
          backdropFilter: "blur(22px) saturate(140%)",
          WebkitBackdropFilter: "blur(22px) saturate(140%)",
          border: "1px solid rgba(255, 255, 255, 0.6)",
          boxShadow: "0 24px 60px -18px rgba(46, 54, 69, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.7)",
        }}
      >
        <h1 className="flex items-center gap-2.5 text-[28px] font-medium tracking-tight text-[#2E3645]">
          <KeyRound className="h-6 w-6" aria-hidden /> Change your password
        </h1>
        <p className="mt-3 text-[15px] leading-relaxed text-[#2E3645]">
          {forced
            ? "An administrator has reset your password. Choose a new one to continue; until then your account can do nothing else."
            : "Changing your password signs you out everywhere else."}
        </p>

        <form onSubmit={submit} className="mt-6 space-y-4">
          <label className="block">
            <span className="mb-1.5 block text-sm font-medium text-[#2E3645]">
              {forced ? "The password the administrator gave you" : "Current password"} *
            </span>
            <input type="password" autoComplete="current-password" required value={current}
                   onChange={(e) => setCurrent(e.target.value)} className={inputClass} />
          </label>
          <label className="block">
            <span className="mb-1.5 block text-sm font-medium text-[#2E3645]">New password *</span>
            <input type="password" autoComplete="new-password" required value={next}
                   onChange={(e) => setNext(e.target.value)} className={inputClass}
                   aria-describedby="new-password-rule" />
            <span id="new-password-rule" className={`mt-1 block text-xs ${tooShort ? "text-[#9d3730]" : "text-[#3F4758]"}`}>
              At least {MIN_PASSWORD_LENGTH} characters. Very common passwords are refused.
            </span>
          </label>
          <label className="block">
            <span className="mb-1.5 block text-sm font-medium text-[#2E3645]">New password again *</span>
            <input type="password" autoComplete="new-password" required value={confirm}
                   onChange={(e) => setConfirm(e.target.value)} className={inputClass} />
            {mismatch && <span className="mt-1 block text-xs text-[#9d3730]">The two new passwords differ.</span>}
          </label>

          {error && (
            <p role="alert" className="rounded-2xl border border-[rgba(157,55,48,0.3)] bg-white/70 px-4 py-3 text-sm text-[#9d3730]">
              {error}
            </p>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <button type="submit" disabled={!canSubmit}
                    className="rounded-full bg-[#2E3645] px-5 py-2.5 text-sm font-semibold text-[#EAF1F1] transition hover:bg-[#3F4758] disabled:opacity-40">
              {busy ? "Saving…" : "Save the new password"}
            </button>
            {!forced && user && (
              <Link to={getRoleLandingPath(user.role)} className="text-sm font-semibold text-[#2E3645] underline underline-offset-4">
                Cancel
              </Link>
            )}
            <button type="button" onClick={logout}
                    className="ml-auto inline-flex items-center gap-1.5 text-sm font-semibold text-[#2E3645] underline underline-offset-4">
              <LogOut className="h-4 w-4" aria-hidden /> Sign out
            </button>
          </div>
        </form>
      </main>
    </div>
  );
}
