import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Copy, MailPlus } from "lucide-react";
import api from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { apiErrorDetail } from "@/lib/useApiQuery";

/**
 * Invitations (SRS FR1.19, PLAN step 2.5). An administrator invites a member of staff; the server answers with a link
 * that works once, for 7 days. Ovulite sends no email, so the link is shown here, once, to be copied and sent by the
 * administrator's own means. Only a fingerprint of it is stored, so it cannot be shown again: a lost link is cancelled
 * and a new one made.
 */

interface Invitation {
  invitation_id: number;
  email: string;
  role: string;
  status: string;
  expires_at: string;
  accepted_at: string | null;
  created_at: string;
}

interface CreatedInvitation extends Invitation {
  invite_token: string;
  invite_path: string;
}

const INVITABLE: { role: string; label: string }[] = [
  { role: "embryologist", label: "Embryologist" },
  { role: "veterinarian", label: "Veterinarian" },
  { role: "researcher", label: "Researcher" },
  { role: "admin", label: "Administrator" },
];

const label = (role: string) => INVITABLE.find((r) => r.role === role)?.label ?? role;

function statusOf(invitation: Invitation): string {
  if (invitation.status === "pending" && new Date(invitation.expires_at) <= new Date()) return "expired";
  return invitation.status;
}

export function InvitationsSection({ organizationId }: { organizationId: number }) {
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("veterinarian");
  const [created, setCreated] = useState<CreatedInvitation | null>(null);
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const base = `/organizations/${organizationId}/invitations`;

  const load = useCallback(async () => {
    try {
      setInvitations((await api.get<Invitation[]>(base)).data);
    } catch (err) {
      setError(apiErrorDetail(err) ?? "The invitations could not be loaded.");
    }
  }, [base]);

  useEffect(() => {
    void load();
  }, [load]);

  const invite = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setCopied(false);
    try {
      const res = await api.post<CreatedInvitation>(base, { email: email.trim(), role });
      setCreated(res.data);
      setEmail("");
      await load();
    } catch (err) {
      setError(apiErrorDetail(err) ?? "The invitation could not be created.");
    } finally {
      setBusy(false);
    }
  };

  const cancel = async (invitation: Invitation) => {
    setError(null);
    try {
      await api.post(`${base}/${invitation.invitation_id}/cancel`);
      await load();
    } catch (err) {
      setError(apiErrorDetail(err) ?? "The invitation could not be cancelled.");
    }
  };

  const link = created ? `${window.location.origin}${created.invite_path}` : "";
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <section className="dash-card rounded-2xl p-5" aria-labelledby="invitations-title">
      <h2 id="invitations-title" className="flex items-center gap-2 text-base font-semibold dash-heading">
        <MailPlus className="h-4 w-4" />
        Invite a member of staff
      </h2>
      <p className="mt-1 text-sm dash-muted-strong">
        The invited person opens the link, chooses a username and password, and can sign in at once with the role you
        give here. The link works once, for 7 days. Ovulite sends no email: copy the link and send it yourself.
      </p>

      <form onSubmit={invite} className="mt-4 flex flex-wrap items-end gap-3">
        <label className="min-w-[220px] flex-1">
          <span className="mb-1.5 block text-xs font-medium uppercase tracking-wide dash-muted">Email</span>
          <input
            id="inviteEmail"
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="h-10 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-3 text-sm text-[var(--foreground)]"
          />
        </label>
        <label>
          <span className="mb-1.5 block text-xs font-medium uppercase tracking-wide dash-muted">Role</span>
          <select
            id="inviteRole"
            value={role}
            onChange={(e) => setRole(e.target.value)}
            className="h-10 rounded-xl border border-[var(--border)] bg-[var(--input)] px-3 text-sm text-[var(--foreground)]"
          >
            {INVITABLE.map((r) => (
              <option key={r.role} value={r.role}>
                {r.label}
              </option>
            ))}
          </select>
        </label>
        <button
          id="inviteBtn"
          type="submit"
          disabled={busy}
          className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-[var(--primary)] px-4 text-sm font-semibold text-[var(--primary-foreground)] transition hover:bg-[#596070] disabled:opacity-40"
        >
          {busy ? "Working…" : "Create invitation link"}
        </button>
      </form>

      {error && (
        <p role="alert" className="mt-3 text-sm text-[#9d3730]">
          {error}
        </p>
      )}

      {created && (
        <div className="mt-4 rounded-xl border border-[rgba(148,169,190,0.5)] bg-[rgba(201,217,230,0.35)] p-4 text-sm text-[#2E3645]">
          <p className="font-semibold">
            Link for {created.email} ({label(created.role)}). It is shown only now.
          </p>
          <div className="mt-2 flex gap-2">
            <input
              id="inviteLink"
              readOnly
              value={link}
              onFocus={(e) => e.target.select()}
              className="h-9 flex-1 rounded-lg border border-[var(--border)] bg-white px-2 font-mono text-xs text-[#2E3645]"
            />
            <button
              type="button"
              onClick={copy}
              className="inline-flex h-9 items-center gap-1 rounded-lg border border-[#94A9BE] px-3 text-xs font-semibold"
            >
              <Copy className="h-3.5 w-3.5" />
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
          <p className="mt-2 text-xs text-[#3F4758]">Valid until {fmtDateTime(created.expires_at)}.</p>
        </div>
      )}

      {invitations.length > 0 && (
        <table className="mt-5 w-full text-sm" id="invitationsTable">
          <thead>
            <tr className="text-left text-xs uppercase tracking-wide dash-muted">
              <th className="py-2">Email</th>
              <th className="py-2">Role</th>
              <th className="py-2">Status</th>
              <th className="py-2">Valid until</th>
              <th className="py-2" aria-label="Actions" />
            </tr>
          </thead>
          <tbody>
            {invitations.map((invitation) => {
              const status = statusOf(invitation);
              return (
                <tr key={invitation.invitation_id} className="border-t border-[var(--border)]">
                  <td className="py-2">{invitation.email}</td>
                  <td className="py-2">{label(invitation.role)}</td>
                  <td className="py-2 capitalize">{status === "pending" ? "waiting" : status}</td>
                  <td className="py-2">{status === "pending" ? fmtDateTime(invitation.expires_at) : "—"}</td>
                  <td className="py-2 text-right">
                    {status === "pending" && (
                      <button
                        type="button"
                        onClick={() => void cancel(invitation)}
                        className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-[#9d3730] hover:bg-[rgba(157,55,48,0.08)]"
                      >
                        Cancel
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
    </section>
  );
}
