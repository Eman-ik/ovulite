import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import api from "@/lib/api";
import { apiErrorDetail } from "@/lib/useApiQuery";
import { SilkBackdrop } from "@/components/backdrop/SilkBackdrop";

/**
 * Accepting an invitation (SRS FR1.19, PLAN step 2.5). Opened from the link an administrator sent; needs no sign-in.
 * The role and the email come from the invitation; the person chooses a username and a password (10 characters, not
 * a common one). The account is active at once, and the link stops working.
 */

interface Preview {
  organization_name: string;
  email: string;
  role: string;
  expires_at: string;
}

const ROLE_LABELS: Record<string, string> = {
  admin: "Administrator",
  embryologist: "Embryologist",
  veterinarian: "Veterinarian",
  researcher: "Researcher",
};

const inputClass =
  "w-full rounded-2xl border border-white/70 bg-white/60 px-4 py-3 text-[15px] text-[#0F1B24] " +
  "placeholder:text-[#4A6272] outline-none focus:bg-white/85 focus:ring-4 focus:ring-[#1F5468]/20";

export default function AcceptInvitationPage() {
  const { token = "" } = useParams();
  const [preview, setPreview] = useState<Preview | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .get<Preview>(`/auth/invitations/${encodeURIComponent(token)}`)
      .then((res) => !cancelled && setPreview(res.data))
      .catch((err) => !cancelled && setProblem(apiErrorDetail(err) ?? "This invitation link cannot be opened."));
    return () => {
      cancelled = true;
    };
  }, [token]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (password !== confirm) {
      setError("The two passwords are not the same.");
      return;
    }
    setBusy(true);
    try {
      await api.post(`/auth/invitations/${encodeURIComponent(token)}/accept`, {
        username: username.trim(),
        full_name: fullName.trim() || null,
        password,
      });
      setDone(true);
    } catch (err) {
      setError(apiErrorDetail(err) ?? "The account could not be created.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="relative isolate flex min-h-screen w-full items-center justify-center overflow-hidden px-4 py-10">
      <SilkBackdrop />
      <div
        className="relative z-10 w-full max-w-[520px] rounded-[32px] p-8 sm:p-10"
        style={{
          background: "rgba(255, 255, 255, 0.45)",
          backdropFilter: "blur(22px) saturate(140%)",
          WebkitBackdropFilter: "blur(22px) saturate(140%)",
          border: "1px solid rgba(255, 255, 255, 0.6)",
        }}
      >
        <h1 className="text-[30px] font-medium tracking-tight text-[#0F1B24]">Join Ovulite</h1>

        {problem && (
          <div role="alert" id="inviteProblem" className="mt-6 rounded-2xl border border-[#fecaca] bg-[#fef2f2] p-4 text-sm text-[#b91c1c]">
            {problem} Ask your administrator for a new invitation.
          </div>
        )}

        {!problem && !preview && <p className="mt-6 text-sm text-[#2E3645]">Opening the invitation…</p>}

        {preview && done && (
          <div role="status" id="inviteDone" className="mt-6 space-y-4 text-[15px] text-[#2E3645]">
            <p>
              Your account <strong>{username.trim()}</strong> is ready, as {ROLE_LABELS[preview.role] ?? preview.role} in{" "}
              {preview.organization_name}.
            </p>
            <Link
              to="/login"
              className="inline-flex rounded-full bg-[#0F1B24] px-6 py-3 text-sm font-semibold text-white hover:bg-[#1B2C38]"
            >
              Sign in
            </Link>
          </div>
        )}

        {preview && !done && (
          <>
            <p className="mt-3 text-[15px] text-[#2E3645]">
              You are invited to <strong>{preview.organization_name}</strong> as{" "}
              <strong>{ROLE_LABELS[preview.role] ?? preview.role}</strong>, with the email {preview.email}.
            </p>
            <form onSubmit={submit} className="mt-6 space-y-3">
              <input
                id="inviteUsername"
                required
                minLength={3}
                autoComplete="username"
                placeholder="Username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className={inputClass}
              />
              <input
                id="inviteFullName"
                autoComplete="name"
                placeholder="Full name (optional)"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className={inputClass}
              />
              <input
                id="invitePassword"
                type="password"
                required
                autoComplete="new-password"
                placeholder="Password (at least 10 characters)"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className={inputClass}
              />
              <input
                id="inviteConfirm"
                type="password"
                required
                autoComplete="new-password"
                placeholder="Password again"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                className={inputClass}
              />
              {error && (
                <div role="alert" className="rounded-2xl border border-[#fecaca] bg-[#fef2f2] p-3 text-sm text-[#b91c1c]">
                  {error}
                </div>
              )}
              <button
                id="acceptInviteBtn"
                type="submit"
                disabled={busy}
                className="flex w-full items-center justify-center rounded-full bg-[#0F1B24] py-3.5 text-[15px] font-semibold text-white hover:bg-[#1B2C38] disabled:opacity-60"
              >
                {busy ? "Creating your account…" : "Create my account"}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
