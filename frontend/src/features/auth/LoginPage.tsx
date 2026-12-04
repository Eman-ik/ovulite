import { useState, type FormEvent } from "react";
import { usePublicVisit } from "@/lib/publicVisit";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Eye, EyeOff } from "lucide-react";
import { useAuth } from "@/contexts/auth";
import { getRoleLandingPath } from "@/lib/roleRoutes";
import { apiErrorDetail } from "@/lib/useApiQuery";
import { ASK_PATH, useSignupOpen } from "@/lib/publicOptions";
import ovuliteMark from "@/assets/ovulite-mark.png";
import { SilkBackdrop } from "@/components/backdrop/SilkBackdrop";

/** Underlined fields, as in the approved reference. The label sits above the field, not inside it. */
const fieldClass =
  "w-full border-b border-[#0F1B24]/30 bg-transparent py-3.5 pr-10 text-[17px] text-[#0F1B24] outline-none transition " +
  "placeholder:text-[#5C3B26]/80 focus:border-[#0F1B24]";

export function LoginPage() {
  usePublicVisit("login");  // SRS FR7.34: counted by page only
  const signup = useSignupOpen();
  const navigate = useNavigate();
  const { user, login, isLoading: authLoading } = useAuth();
  // Set when the session ended after the idle period (FR1.7, PLAN step 2.5).
  const [searchParams] = useSearchParams();
  const signedOutIdle = searchParams.get("signedOut") === "idle";
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState("");

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center px-4">
        <div className="flex items-center gap-3 rounded-2xl border border-white/30 bg-white/60 px-6 py-4 shadow-lg backdrop-blur-xl">
          <span className="h-5 w-5 animate-spin rounded-full border-2 border-blue-500 border-t-transparent" />
          <span className="text-sm text-slate-600">Authenticating secure session...</span>
        </div>
      </div>
    );
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setIsLoading(true);
    try {
      await login(username, password);
    } catch (err) {
      const status = (err as { response?: { status?: number } }).response?.status;
      if (status === 401) {
        setError("Wrong username or password. Please try again.");
      } else if (status === 429) {
        // Too many failed sign-ins from here or for this username in the last minute (FR1.22): the server says how long.
        setError(apiErrorDetail(err) ?? "Too many attempts. Please wait a minute and try again.");
      } else if (status === 403) {
        // The password was right, but the account cannot sign in: awaiting approval, not approved, or disabled.
        setError(apiErrorDetail(err) ?? "This account cannot sign in.");
      } else {
        setError(err instanceof Error ? err.message : "Login failed. Please try again.");
      }
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="relative isolate flex min-h-screen w-full items-center justify-center px-4 py-10 sm:px-8">
      <SilkBackdrop />
      <div className="grid w-full max-w-[1160px] gap-3 rounded-[40px] border border-white/40 bg-white p-4 shadow-[0_30px_80px_-30px_rgba(120,40,0,0.45)] md:grid-cols-2 md:p-6">
        {/* The owner's farm illustration: decoration only. */}
        <div className="relative h-64 overflow-hidden rounded-[30px] md:h-auto md:min-h-[600px]">
          <img
            src="/images/farm/farm-scene.webp"
            alt="A cartoon farm with a barn, a cow, a calf and embryo stages"
            className="absolute inset-0 h-full w-full object-cover"
          />
        </div>

        <div className="flex flex-col justify-center px-2 py-8 sm:px-12">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-base font-semibold text-[#0F1B24]">
              <img src={ovuliteMark} alt="" className="h-7 w-7 rounded-lg" />
              OVULITE
            </span>
            <button
              type="button"
              onClick={() => navigate(signup.open ? "/signup" : ASK_PATH)}
              className="text-[16px] font-semibold text-[#0F1B24] hover:underline"
            >
              {signup.open ? "Sign up" : "Ask us"}
            </button>
          </div>

          <h1 className="mt-12 text-center text-[40px] font-semibold tracking-tight text-[#0F1B24]">Welcome Back!</h1>
          <p className="mt-2 text-center text-base text-[#3D2414]">Enter your details below</p>

          {user && (
            <div className="mt-6 flex items-center justify-between gap-3 rounded-2xl border border-white/50 bg-white/50 px-4 py-3 text-sm text-[#0F1B24]">
              <span>
                Signed in as <strong>{user.username}</strong>.
              </span>
              <button
                type="button"
                onClick={() => navigate(getRoleLandingPath(user.role))}
                className="font-semibold text-[#0F1B24] hover:underline"
              >
                Continue
              </button>
            </div>
          )}

          {signedOutIdle && !user && (
            <div role="status" id="idleSignedOut" className="mt-6 rounded-2xl border border-white/50 bg-white/50 px-4 py-3 text-sm text-[#0F1B24]">
              You were signed out because there was no activity for a while. Sign in again to continue.
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-10 space-y-7 px-2 sm:px-8">
            <label className="block">
              <span className="text-sm font-medium text-[#3D2414]">Email or username</span>
              <input
                id="email"
                type="text"
                required
                autoComplete="username"
                placeholder="Enter your email or username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className={`mt-1 ${fieldClass}`}
              />
            </label>

            <label className="block">
              <span className="text-sm font-medium text-[#3D2414]">Password</span>
              <span className="relative block">
                <input
                  id="password"
                  type={showPassword ? "text" : "password"}
                  required
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className={`mt-1 ${fieldClass}`}
                />
                <button
                  type="button"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute right-0 top-1/2 -translate-y-1/2 text-[#4A6272]"
                >
                  {showPassword ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
                </button>
              </span>
            </label>

            {error && (
              <div role="alert" className="rounded-2xl border border-[#fecaca] bg-[#fef2f2] p-3 text-sm text-[#b91c1c]">
                {error}
              </div>
            )}

            <button
              id="loginBtn"
              type="submit"
              disabled={isLoading}
              className="flex w-full items-center justify-center rounded-full bg-[#0F1B24] py-5 text-[18px] font-semibold text-white transition hover:bg-[#1B2C38] disabled:opacity-60"
            >
              {isLoading ? "Signing in..." : "Log in"}
            </button>

            {/* SRS FR1.10, USE-13: offered only where a link can be emailed. */}
            {signup.passwordReset && (
              <button type="button" onClick={() => navigate("/forgot-password")} className="w-full text-center text-sm font-semibold text-[#0F1B24] hover:underline">
                Forgot password?
              </button>
            )}
          </form>
        </div>
      </div>
    </div>
  );
}

export default LoginPage;
