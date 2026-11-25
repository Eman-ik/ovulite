import { useState, type FormEvent } from "react";
import { GoogleLogin, GoogleOAuthProvider, type CredentialResponse } from '@react-oauth/google';
import api from '@/lib/api';
import { apiErrorDetail, apiErrorMessage } from '@/lib/useApiQuery';
import { useAuth } from '@/contexts/auth';

interface GoogleAuthButtonProps {
  isDark: boolean;
  onLoading?: (isLoading: boolean) => void;
  onError?: (error: string) => void;
}

const CLIENT_ID: string = import.meta.env.VITE_GOOGLE_CLIENT_ID ?? "";

/** Google sign-in with its "or" divider, offered only where a real client ID is configured. Otherwise nothing. */
export const GoogleAuthButton = ({ isDark, onLoading, onError }: GoogleAuthButtonProps) => {
  const { loginFromGoogle } = useAuth();
  // SRS FR1.23: a Google account new here gives its contact and reason too, and waits for approval.
  const [finish, setFinish] = useState<{ token: string; email: string } | null>(null);
  const [details, setDetails] = useState({ phone: "", business_name: "", signup_reason: "" });
  const [sent, setSent] = useState(false);
  const [problem, setProblem] = useState("");
  const send = async (e: FormEvent) => {
    e.preventDefault();
    setProblem("");
    try {
      await api.post("/auth/google/sign-up", { token: finish?.token, ...details });
      setSent(true);
    } catch (err) {
      setProblem(apiErrorMessage(err));
    }
  };

  const handleSuccess = async (credentialResponse: CredentialResponse) => {
    onLoading?.(true);
    try {
      // Nothing about the sign-in goes to the browser console (security review P9).
      const res = await api.post("/auth/google", {
        token: credentialResponse.credential, // Google's ID token
      });

      await loginFromGoogle(res.data);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: { code?: string; email?: string } } } })?.response?.data?.detail;
      if (detail?.code === "google_details_required") {
        setFinish({ token: credentialResponse.credential ?? "", email: detail.email ?? "" });
        return;
      }
      onError?.(apiErrorDetail(err) || "Authentication failed");
    } finally {
      onLoading?.(false);
    }
  };

  if (!CLIENT_ID || CLIENT_ID.includes("your-google-client-id")) return null;

  if (finish) {
    const box = "mt-1 block w-full rounded-2xl border border-white/80 bg-white/80 px-4 py-3 text-[15px] text-[#0F1B24]";
    return sent ? (
      <p role="status" className="mt-6 text-sm text-[#2E3645]">Request sent. An administrator has to approve your account before you can log in.</p>
    ) : (
      <form onSubmit={send} className="mt-6 space-y-3 text-sm text-[#2E3645]" data-google-details>
        <p>Finish signing up as {finish.email}.</p>
        {([["phone", "Phone"], ["business_name", "Farm or business"], ["signup_reason", "Why are you signing up?"]] as const).map(([key, label]) => (
          <label key={key} className="block">{label} <span aria-hidden className="text-[#9d3730]">*</span>
            <input required maxLength={key === "phone" ? 40 : 200} value={details[key]} onChange={(e) => setDetails((d) => ({ ...d, [key]: e.target.value }))} className={box} />
          </label>
        ))}
        {problem && <p role="alert" className="text-[#9d3730]">{problem}</p>}
        <button type="submit" className="w-full rounded-full bg-[#0F1B24] py-3 font-semibold text-white">Send the request</button>
      </form>
    );
  }

  return (
    <>
      <div className="my-6 flex items-center gap-3">
        <div className="h-px flex-1 bg-[#1F5468]/20" />
        <span className="text-xs uppercase tracking-wider text-[#3F5A66]">or</span>
        <div className="h-px flex-1 bg-[#1F5468]/20" />
      </div>
      <div className="flex w-full justify-center">
        <GoogleOAuthProvider clientId={CLIENT_ID}>
          <GoogleLogin
            onSuccess={handleSuccess}
            onError={() => onError?.("Google login failed")}
            theme={isDark ? "filled_black" : "outline"}
            shape="pill"
            width="340"
            text="continue_with"
          />
        </GoogleOAuthProvider>
      </div>
    </>
  );
};
