import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { SilkBackdrop } from "@/components/backdrop/SilkBackdrop";
import api from "@/lib/api";
import { apiErrorMessage } from "@/lib/useApiQuery";

/**
 * SRS FR1.10, FR1.24 (migration 057, DEC-153): a password set through an emailed link, and a sign-up's address confirmed. The link's
 * token is in the address's fragment, which the browser never sends to a server.
 */

const input = "mt-1 block w-full rounded-2xl border border-white/80 bg-white/80 px-4 py-3 text-[15px] text-[#0F1B24]";
const button = "w-full rounded-full bg-[#0F1B24] py-3.5 text-[15px] font-semibold text-white disabled:opacity-60";
const token = () => window.location.hash.slice(1);

function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="relative isolate flex min-h-screen w-full items-center justify-center px-4 py-10">
      <SilkBackdrop />
      <div className="w-full max-w-[480px] space-y-4 rounded-[36px] border border-white/60 bg-white/40 p-8 backdrop-blur-xl sm:p-10">
        <h1 className="text-[30px] font-medium tracking-tight text-[#0F1B24]">{title}</h1>
        {children}
        <p className="text-sm text-[#2E3645]"><Link to="/login" className="font-semibold underline underline-offset-4">Back to sign in</Link></p>
      </div>
    </div>
  );
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      setMessage((await api.post<{ message: string }>("/auth/forgot-password", { email })).data.message);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title="Forgot password">
      {message ? <p role="status" className="text-sm text-[#2E3645]">{message}</p> : (
        <form onSubmit={submit} className="space-y-4">
          <label className="block text-sm text-[#2E3645]">Your account's email <span aria-hidden className="text-[#9d3730]">*</span>
            <input type="email" required maxLength={200} autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} className={input} />
          </label>
          <button type="submit" disabled={busy} className={button}>{busy ? "Sending…" : "Send the link"}</button>
        </form>
      )}
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
    </Card>
  );
}

export function ResetPasswordPage() {
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (next !== again) { setError("The two passwords are not the same"); return; }
    setBusy(true);
    setError("");
    try {
      setMessage((await api.post<{ message: string }>("/auth/reset-password", { token: token(), new_password: next })).data.message);
    } catch (err) {
      setError(apiErrorMessage(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title="Set a new password">
      {message ? <p role="status" className="text-sm text-[#2E3645]">{message}</p> : (
        <form onSubmit={submit} className="space-y-4">
          <label className="block text-sm text-[#2E3645]">New password (at least 10 characters) <span aria-hidden className="text-[#9d3730]">*</span>
            <input type="password" required minLength={10} maxLength={200} autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} className={input} />
          </label>
          <label className="block text-sm text-[#2E3645]">The same again <span aria-hidden className="text-[#9d3730]">*</span>
            <input type="password" required minLength={10} maxLength={200} autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} className={input} />
          </label>
          <button type="submit" disabled={busy || next.length < 10} className={button}>{busy ? "Saving…" : "Set the password"}</button>
        </form>
      )}
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
    </Card>
  );
}

export function ConfirmEmailPage() {
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const asked = useRef(false);
  useEffect(() => {
    if (asked.current) return;  // the link works once
    asked.current = true;
    api.post<{ message: string }>("/auth/confirm-email", { token: token() })
      .then(({ data }) => setMessage(data.message))
      .catch((err: unknown) => setError(apiErrorMessage(err)));
  }, []);
  return (
    <Card title="Confirm your email address">
      {message && <p role="status" className="text-sm text-[#2E3645]">{message}</p>}
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      {!message && !error && <p role="status" className="text-sm text-[#2E3645]">Confirming…</p>}
    </Card>
  );
}
