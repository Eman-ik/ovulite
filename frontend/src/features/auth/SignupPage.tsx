import { useState, type FormEvent } from "react";
import { usePublicVisit } from "@/lib/publicVisit";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Building2, CheckCircle, Eye, EyeOff, Lock, Mail, MessageSquare, Phone, User } from "lucide-react";
import { useAuth } from "@/contexts/auth";
import { GoogleAuthButton } from "@/components/GoogleAuthButton";
import { SilkBackdrop } from "@/components/backdrop/SilkBackdrop";
import api from "@/lib/api";
import { apiErrorMessage } from "@/lib/useApiQuery";

const inputClass =
  "w-full rounded-full border border-white/70 bg-white/55 py-4 pl-12 pr-12 text-[15px] text-[#0F1B24] " +
  "placeholder:text-[#4A6272] shadow-sm outline-none transition focus:bg-white/80 focus:ring-4 focus:ring-[#1F5468]/20";

export function SignupPage() {
  usePublicVisit("signup");  // SRS FR7.34: counted by page only
  const navigate = useNavigate();
  const { user } = useAuth();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  // A prospective client's contact and reason (SRS FR1.12, migration 030); the reason is required.
  const [phone, setPhone] = useState("");
  const [businessName, setBusinessName] = useState("");
  const [reason, setReason] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccess(false);

    if (password !== confirmPassword) {
      setError("Passwords do not match");
      return;
    }
    if (reason.trim().length < 3) {
      setError("Say why you are signing up: the administrator reads it before approving your request");
      return;
    }
    // The server's rule (SRS FR1.9); it also refuses very common passwords and says so.
    if (password.length < 10) {
      setError("Password must be at least 10 characters");
      return;
    }

    setIsLoading(true);
    try {
      await api.post("/auth/register", {
        username: email,
        email: email,
        password: password,
        full_name: fullName,
        phone: phone.trim() || null,
        business_name: businessName.trim() || null,
        signup_reason: reason.trim(),
      });
      setSuccess(true);
      setTimeout(() => navigate("/login"), 5000);
    } catch (err) {
      // The server's own reason (an address already used, SRS FR1.11; a common password): an axios error is an
      // Error too, so reading `message` first showed "Request failed with status code 409" instead.
      setError(apiErrorMessage(err));
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="relative isolate flex min-h-screen w-full items-center justify-center overflow-hidden px-4 py-10">
      <SilkBackdrop />
      <div
        className="relative z-10 w-full max-w-[500px] rounded-[36px] p-8 sm:p-10 md:p-12"
        style={{
          background: "rgba(255, 255, 255, 0.3)",
          backdropFilter: "blur(22px) saturate(140%)",
          WebkitBackdropFilter: "blur(22px) saturate(140%)",
          border: "1px solid rgba(255, 255, 255, 0.6)",
          boxShadow:
            "0 24px 60px -18px rgba(31, 84, 104, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.7)",
        }}
      >
        <div className="mb-8 flex items-center justify-between">
          <h1 className="text-[36px] font-medium tracking-tight text-[#0F1B24]">Sign up</h1>
          <button
            type="button"
            onClick={() => navigate("/login")}
            className="text-[15px] font-semibold text-[#1F5468] hover:underline"
          >
            Log in
          </button>
        </div>

        {user && (
          <div className="mb-5 rounded-2xl border border-white/70 bg-white/60 px-4 py-3 text-sm text-[#051F20]">
            Signed in as <strong>{user.username}</strong>. Creating an account here does not sign you out.
          </div>
        )}

        {success && (
          <div role="status" className="mb-5 flex items-center gap-2 rounded-2xl border border-white/70 bg-white/70 px-4 py-3 text-sm text-[#0F1B24]">
            <CheckCircle className="h-5 w-5 text-[#1F5468]" />
            Request sent. An administrator has to approve your account before you can log in.
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <label className="relative block">
            <span className="sr-only">Full name</span>
            <User className="pointer-events-none absolute left-5 top-1/2 h-5 w-5 -translate-y-1/2 text-[#1F5468]" />
            <input
              type="text"
              required
              autoComplete="name"
              placeholder="Full name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className={inputClass}
            />
          </label>

          <label className="relative block">
            <span className="sr-only">Email address</span>
            <Mail className="pointer-events-none absolute left-5 top-1/2 h-5 w-5 -translate-y-1/2 text-[#1F5468]" />
            <input
              type="email"
              required
              autoComplete="email"
              placeholder="Email address"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={inputClass}
            />
          </label>

          <label className="relative block">
            <span className="sr-only">Phone</span>
            <Phone className="pointer-events-none absolute left-5 top-1/2 h-5 w-5 -translate-y-1/2 text-[#1F5468]" />
            <input
              id="signup_phone"
              type="tel"
              autoComplete="tel"
              placeholder="Phone"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className={inputClass}
            />
          </label>

          <label className="relative block">
            <span className="sr-only">Farm or business name</span>
            <Building2 className="pointer-events-none absolute left-5 top-1/2 h-5 w-5 -translate-y-1/2 text-[#1F5468]" />
            <input
              id="signup_business"
              type="text"
              autoComplete="organization"
              placeholder="Farm or business name"
              value={businessName}
              onChange={(e) => setBusinessName(e.target.value)}
              className={inputClass}
            />
          </label>

          <label className="relative block">
            <span className="sr-only">Why are you signing up?</span>
            <MessageSquare className="pointer-events-none absolute left-5 top-5 h-5 w-5 text-[#1F5468]" />
            <textarea
              id="signup_reason"
              required
              rows={3}
              placeholder="Why are you signing up? (required)"
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className={`${inputClass} resize-none rounded-[28px]`}
            />
          </label>

          <label className="relative block">
            <span className="sr-only">Password</span>
            <Lock className="pointer-events-none absolute left-5 top-1/2 h-5 w-5 -translate-y-1/2 text-[#1F5468]" />
            <input
              type={showPassword ? "text" : "password"}
              required
              autoComplete="new-password"
              placeholder="Password (at least 10 characters)"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={inputClass}
            />
            <button
              type="button"
              aria-label={showPassword ? "Hide password" : "Show password"}
              onClick={() => setShowPassword((v) => !v)}
              className="absolute right-5 top-1/2 -translate-y-1/2 text-[#1F5468]"
            >
              {showPassword ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
            </button>
          </label>

          <label className="relative block">
            <span className="sr-only">Confirm password</span>
            <Lock className="pointer-events-none absolute left-5 top-1/2 h-5 w-5 -translate-y-1/2 text-[#1F5468]" />
            <input
              type={showConfirmPassword ? "text" : "password"}
              required
              autoComplete="new-password"
              placeholder="Confirm password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className={inputClass}
            />
            <button
              type="button"
              aria-label={showConfirmPassword ? "Hide password" : "Show password"}
              onClick={() => setShowConfirmPassword((v) => !v)}
              className="absolute right-5 top-1/2 -translate-y-1/2 text-[#1F5468]"
            >
              {showConfirmPassword ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
            </button>
          </label>

          {error && (
            <div role="alert" className="rounded-2xl border border-[#fecaca] bg-[#fef2f2] p-3 text-sm text-[#b91c1c]">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={isLoading || success}
            className="mt-2 flex w-full items-center justify-center gap-2 rounded-full bg-[#0F1B24] py-4 text-[16px] font-semibold text-white shadow-[0_12px_30px_-8px_rgba(15,27,36,0.6)] transition hover:bg-[#1B2C38] disabled:opacity-60"
          >
            {isLoading ? "Creating account..." : "Create account"}
            {!isLoading && <ArrowRight className="h-5 w-5" />}
          </button>
        </form>

        <GoogleAuthButton isDark={false} onLoading={setIsLoading} onError={setError} />

        <p className="mt-8 text-center text-sm text-[#3F5A66]">
          Already have an account?{" "}
          <button
            type="button"
            onClick={() => navigate("/login")}
            className="font-bold text-[#0F1B24] underline underline-offset-4"
          >
            Log in
          </button>
        </p>
      </div>
    </div>
  );
}

export default SignupPage;
