import { GoogleLogin, GoogleOAuthProvider, type CredentialResponse } from '@react-oauth/google';
import api from '@/lib/api';
import { apiErrorDetail } from '@/lib/useApiQuery';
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

  const handleSuccess = async (credentialResponse: CredentialResponse) => {
    onLoading?.(true);
    try {
      console.log("[GoogleAuth] Received JWT (ID Token), sending to backend...");
      const res = await api.post("/auth/google", {
        token: credentialResponse.credential, // This is the JWT
      });

      await loginFromGoogle(res.data.access_token, res.data.refresh_token);
    } catch (err: unknown) {
      console.error("[GoogleAuth] Auth failed:", err);
      onError?.(apiErrorDetail(err) || "Authentication failed");
    } finally {
      onLoading?.(false);
    }
  };

  if (!CLIENT_ID || CLIENT_ID.includes("your-google-client-id")) return null;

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
