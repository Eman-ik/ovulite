import { useEffect, useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { LogOut } from "lucide-react";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { SilkBackdrop } from "@/components/backdrop/SilkBackdrop";
import api from "@/lib/api";
import { apiErrorDetail } from "@/lib/useApiQuery";

interface Consultation {
  request_id: number;
  message: string;
  status: "Open" | "Handled";
  created_at: string;
  handled_at: string | null;
}

/** A prospective client's consultation requests: send one, see each one's status (SRS FR1.25). */
function ConsultationRequests() {
  const [mine, setMine] = useState<Consultation[]>([]);
  const [message, setMessage] = useState("");
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [sending, setSending] = useState(false);
  const load = () => api.get<Consultation[]>("/consultations/mine").then(({ data }) => setMine(data)).catch(() => setMine([]));
  useEffect(() => { void load(); }, []);

  return (
    <section className="mt-8 space-y-3 text-[15px] text-[#2E3645]" aria-label="Consultation requests">
      <h2 className="text-lg font-medium">Request a consultation</h2>
      <p className="text-[#3F4758]">Tell the programme what you would like to discuss. An administrator will contact you.</p>
      <textarea
        id="consult_message"
        rows={3}
        value={message}
        onChange={(e) => setMessage(e.target.value)}
        placeholder="What would you like to discuss?"
        className="w-full resize-none rounded-2xl border border-white/70 bg-white/70 px-4 py-3 text-[15px] outline-none focus:ring-4 focus:ring-[#2E3645]/15"
      />
      <button
        id="consultBtn"
        type="button"
        disabled={sending || message.trim().length < 3}
        onClick={async () => {
          setSending(true);
          setNote(null);
          try {
            await api.post("/consultations/", { message: message.trim() });
            setMessage("");
            setNote({ ok: true, text: "Request sent. Its status shows below." });
            await load();
          } catch (err) {
            setNote({ ok: false, text: apiErrorDetail(err) ?? "The request could not be sent" });
          } finally {
            setSending(false);
          }
        }}
        className="rounded-full bg-[#2E3645] px-5 py-2.5 text-sm font-semibold text-[#EAF1F1] transition hover:bg-[#3F4758] disabled:opacity-50"
      >
        {sending ? "Sending…" : "Send request"}
      </button>
      {note && <p className={`text-sm ${note.ok ? "text-[#3F4758]" : "text-[#9d3730]"}`}>{note.text}</p>}
      {mine.length > 0 && (
        <ul className="space-y-2" aria-label="Your requests">
          {mine.map((c) => (
            <li key={c.request_id} className="rounded-2xl bg-white/60 px-4 py-3 text-sm">
              <span className="font-semibold">{c.status === "Handled" ? "Handled" : "Open"}</span>
              {" · "}{new Date(c.created_at).toLocaleDateString()}
              <span className="block text-[#3F4758]">{c.message}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

/**
 * Where a viewer lands after signing in. A viewer is an outside prospect (DEC-21): the API refuses them every
 * programme record (PLAN step 2.1), so this page reads none and promises nothing that does not exist. It reads only
 * the viewer's own consultation requests, which they wrote (SRS FR1.25, migration 030). The public results page a
 * viewer will read is PLAN step 5.1.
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
        <ConsultationRequests />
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
