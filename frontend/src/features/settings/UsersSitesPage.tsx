import { confirmOrStop } from "@/lib/confirmAction";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Check,
  Clock,
  KeyRound,
  LockOpen,
  MessageSquare,
  Pencil,
  Plus,
  Search,
  ShieldCheck,
  UserCog,
  X,
} from "lucide-react";
import api from "@/lib/api";
import { Banner, Field, IconButton, Modal, SubmitRow } from "@/components/common/AdminUi";
import { InfoTip } from "@/components/common/InfoTip";
import { errorText, inputClass } from "@/lib/adminForm";
import { ConsultationsPanel } from "./ConsultationsPanel";
import { fmtDateTime } from "@/lib/format";
import { useAuth } from "@/contexts/auth";
import { InvitationsSection } from "./InvitationsSection";
import type {
  AdminUser,
  PaginatedResponse,
  RoleDescriptor,
} from "@/lib/types";

/**
 * Administration — users and roles. Sites moved to Farms & clients › Sites (4 December 2026, DEC-167).
 *
 * Until this page existed, adding a user or changing a role meant opening
 * Postgres directly: `/auth/register` is self-service signup and nothing else
 * touched the users table. The whole RBAC design was therefore unusable by the
 * person it was designed for.
 *
 * The role picker is built from `/admin/roles`, which derives each role's
 * capabilities from the same tuples the API dependencies enforce. That keeps
 * this screen from claiming a permission the backend would refuse.
 */


function formatDate(value: string | null): string {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? "—" : parsed.toISOString().slice(0, 10);
}

const MIN_PASSWORD_LENGTH = 10;

/** A sign-in lock that has not run out yet (SRS FR1.6). */
function isLocked(u: AdminUser): boolean {
  return Boolean(u.locked_until && new Date(u.locked_until).getTime() > Date.now());
}

type Tab = "users" | "consultations";

export default function AdminPage() {
  const [tab, setTab] = useState<Tab>("users");

  return (
    <div className="space-y-5">
      <div>
        {/* The last-admin rule is enforced server-side; the (i) says so, so that a deactivation does not meet it as a 409
            (the notice that said it on the page went into the (i) at the owner's word, CHANGES_WANTED #26, DEC-168). */}
        <div className="flex items-center gap-1.5">
          <h1 className="text-2xl font-semibold dash-heading">Administration</h1>
          <InfoTip label="About Administration">
            The organization always keeps one active administrator: the last one cannot be demoted or deactivated. Add a
            second administrator first.
          </InfoTip>
        </div>
        <p className="mt-1 text-sm dash-muted-strong">
          Accounts and roles for your organization. Changes here take effect on the
          user's next request.
        </p>
      </div>

      <div className="flex gap-1 rounded-xl bg-black/[0.04] p-1" role="tablist">
        {(
          [
            { key: "users", label: "Users & Roles", icon: UserCog },
            { key: "consultations", label: "Consultations", icon: MessageSquare },
          ] as const
        ).map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={`inline-flex flex-1 items-center justify-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition ${
              tab === key
                ? "bg-[var(--card)] dash-heading shadow-sm"
                : "dash-muted-strong hover:bg-black/[0.03]"
            }`}
          >
            <Icon className="h-4 w-4" />
            {label}
          </button>
        ))}
      </div>

      {tab === "users" ? <UsersPanel /> : <ConsultationsPanel />}
    </div>
  );
}

/* ─────────────────────────── Consultations ─────────────────────────── */


/* ─────────────────────────────── Users ─────────────────────────────── */

type UserDraft = {
  username: string;
  password: string;
  role: string;
  full_name: string;
  email: string;
};

const EMPTY_DRAFT: UserDraft = {
  username: "",
  password: "",
  role: "viewer",
  full_name: "",
  email: "",
};

function UsersPanel() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [roles, setRoles] = useState<RoleDescriptor[]>([]);
  const [search, setSearch] = useState("");
  // SRS FR1.18: how many sign-ups wait, counted by the server (a search or the first 100 rows would undercount).
  const [awaitingApproval, setAwaitingApproval] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState<UserDraft>(EMPTY_DRAFT);
  const [editing, setEditing] = useState<AdminUser | null>(null);
  const [resetting, setResetting] = useState<AdminUser | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [userRes, roleRes, waitingRes] = await Promise.all([
        api.get<PaginatedResponse<AdminUser>>("/admin/users", {
          params: { page_size: 100, ...(search.trim() ? { search: search.trim() } : {}) },
        }),
        api.get<RoleDescriptor[]>("/admin/roles"),
        api.get<PaginatedResponse<AdminUser>>("/admin/users", { params: { approval_status: "pending", page_size: 1 } }),
      ]);
      setUsers(userRes.data.items);
      setAwaitingApproval(waitingRes.data.total);
      setRoles(roleRes.data);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    const timer = setTimeout(() => void load(), search ? 300 : 0);
    return () => clearTimeout(timer);
  }, [load, search]);

  const roleLabel = useMemo(() => {
    const map = new Map(roles.map((r) => [r.role, r.label]));
    return (role: string | null) => (role ? map.get(role) ?? role : "—");
  }, [roles]);

  const run = async (action: () => Promise<void>, success: string) => {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
      setNotice(success);
      await load();
      return true;
    } catch (err) {
      setError(errorText(err));
      return false;
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      {error && <Banner tone="error" title="That didn't work" body={error} />}
      {notice && <Banner tone="ok" title={notice} />}

      <div className="flex flex-wrap items-center gap-3">
        <label className="relative flex-1 min-w-[220px]">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 dash-muted" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search username, name or email"
            className="h-10 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] pl-9 pr-3 text-sm text-[var(--foreground)]"
          />
        </label>
        <button
          type="button"
          onClick={() => {
            setDraft(EMPTY_DRAFT);
            setCreating(true);
          }}
          className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-[var(--primary)] px-4 text-sm font-semibold text-[var(--primary-foreground)] transition hover:bg-[#596070]"
        >
          <Plus className="h-4 w-4" />
          Add user
        </button>
      </div>

      {awaitingApproval > 0 && (
        <Banner
          tone="warn"
          title={`${awaitingApproval} sign-up${awaitingApproval === 1 ? "" : "s"} awaiting approval`}
          body="A new account sees nothing until it is approved. Approve makes it a viewer; change the role with Edit."
        />
      )}

      <div className="dash-card p-0">
        <div className="custom-scrollbar overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wide dash-muted">
                <th className="px-4 py-3 font-medium">User</th>
                <th className="px-4 py-3 font-medium">Role</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Last login</th>
                <th className="px-4 py-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center dash-muted">
                    Loading…
                  </td>
                </tr>
              )}
              {!loading && users.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center dash-muted">
                    No users match that search.
                  </td>
                </tr>
              )}
              {users.map((u) => {
                const isSelf = u.user_id === currentUser?.user_id;
                return (
                  <tr key={u.user_id} className="border-b border-[var(--border)] last:border-0">
                    <td className="px-4 py-3">
                      <div className="font-medium dash-heading">
                        {u.username}
                        {isSelf && (
                          <span className="ml-2 rounded-full bg-[rgba(148, 169, 190,0.22)] px-2 py-0.5 text-[10px] font-semibold text-[#3F4758]">
                            you
                          </span>
                        )}
                      </div>
                      <div className="text-xs dash-muted">
                        {u.full_name || "—"}
                        {u.email ? ` · ${u.email}` : ""}
                      </div>
                      {/* What a prospective client gave at sign-up, read before approving (SRS FR1.12). */}
                      {u.approval_status !== "approved" && (u.signup_reason || u.business_name || u.phone) && (
                        <div className="mt-1 max-w-md text-xs dash-muted-strong">
                          {[u.business_name, u.phone].filter(Boolean).join(" · ")}
                          {u.signup_reason && <span className="block">Reason: {u.signup_reason}</span>}
                        </div>
                      )}
                      {/* SRS FR1.18: the note given with the decision. */}
                      {u.approval_note && (
                        <div className="mt-1 max-w-md text-xs dash-muted-strong" data-approval-note>Note: {u.approval_note}</div>
                      )}
                    </td>
                    <td className="px-4 py-3 dash-muted">
                      {roleLabel(u.role)}
                      {u.data_manager && <span className="block text-xs dash-muted-strong" data-data-manager-mark>Data manager</span>}
                    </td>
                    <td className="px-4 py-3">
                      {u.approval_status === "pending" ? (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-[#7a5a12]">
                          <Clock className="h-3.5 w-3.5" /> Awaiting approval
                        </span>
                      ) : u.approval_status === "rejected" ? (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-[#9d3730]">
                          <X className="h-3.5 w-3.5" /> Not approved
                        </span>
                      ) : u.active ? (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-[#3F4758]">
                          <Check className="h-3.5 w-3.5" /> Active
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-[#9d3730]">
                          <X className="h-3.5 w-3.5" /> Deactivated
                        </span>
                      )}
                      {isLocked(u) && (
                        <div className="mt-1 text-xs font-medium text-[#9d3730]">
                          Locked until {fmtDateTime(u.locked_until)} after repeated failed sign-ins
                        </div>
                      )}
                      {u.must_change_password && (
                        <div className="mt-1 text-xs text-[#3F4758]">Sets a new password at the next sign-in</div>
                      )}
                    </td>
                    <td className="px-4 py-3 dash-muted">{formatDate(u.last_login)}</td>
                    <td className="px-4 py-3">
                      <div className="flex justify-end gap-1.5">
                        <IconButton label="Edit" icon={Pencil} onClick={() => setEditing(u)} />
                        <IconButton
                          label="Reset password"
                          icon={KeyRound}
                          onClick={() => setResetting(u)}
                        />
                        {isLocked(u) && (
                          <IconButton
                            label="Unlock sign-in"
                            icon={LockOpen}
                            onClick={() =>
                              void run(
                                async () => {
                                  await api.post(`/admin/users/${u.user_id}/unlock`);
                                },
                                `${u.username} can sign in again.`,
                              )
                            }
                          />
                        )}
                        {u.active && (
                          <button
                            type="button"
                            disabled={busy || isSelf}
                            title={
                              isSelf
                                ? "You cannot deactivate your own account"
                                : "Deactivate this user"
                            }
                            onClick={() =>
                              void run(
                                async () => {
                                  confirmOrStop(`Deactivate ${u.username}? They can no longer sign in; their records stay.`);
                                  await api.delete(`/admin/users/${u.user_id}`);
                                },
                                `${u.username} deactivated.`,
                              )
                            }
                            className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-[#9d3730] transition hover:bg-[rgba(157,55,48,0.10)] disabled:opacity-35"
                          >
                            Deactivate
                          </button>
                        )}
                        {/* A sign-up is approved (as a viewer; change the role with Edit), not reactivated: approval
                            is its own audited action, and the API refuses to activate a pending account directly. */}
                        {u.approval_status !== "approved" && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              void run(
                                async () => {
                                  // SRS FR1.18: an optional note, kept with the decision; Cancel stops the approval.
                                  const note = window.prompt(`Approve ${u.username} as a viewer. Note (optional):`, "");
                                  if (note === null) throw new Error("Approval cancelled.");
                                  await api.post(`/admin/users/${u.user_id}/approve`, note.trim() ? { note: note.trim() } : {});
                                },
                                `${u.username} approved as a viewer.`,
                              )
                            }
                            className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-[#3F4758] transition hover:bg-[rgba(89, 96, 112,0.10)] disabled:opacity-35"
                          >
                            Approve
                          </button>
                        )}
                        {u.approval_status === "pending" && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              void run(
                                async () => {
                                  const note = window.prompt(`Reject the sign-up of ${u.username}. Note (optional):`, "");
                                  if (note === null) throw new Error("Rejection cancelled.");
                                  await api.post(`/admin/users/${u.user_id}/reject`, note.trim() ? { note: note.trim() } : {});
                                },
                                `${u.username}'s sign-up rejected.`,
                              )
                            }
                            className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-[#9d3730] transition hover:bg-[rgba(157,55,48,0.10)] disabled:opacity-35"
                          >
                            Reject
                          </button>
                        )}
                        {!u.active && u.approval_status === "approved" && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              void run(
                                async () => {
                                  await api.put(`/admin/users/${u.user_id}`, { active: true }, { params: { version: u.version } });
                                },
                                `${u.username} reactivated.`,
                              )
                            }
                            className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-[#3F4758] transition hover:bg-[rgba(89, 96, 112,0.10)] disabled:opacity-35"
                          >
                            Reactivate
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {currentUser?.organization_id != null && <InvitationsSection organizationId={currentUser.organization_id} />}

      <RoleReference roles={roles} />

      {creating && (
        <Modal title="Add user" onClose={() => setCreating(false)}>
          <UserForm
            draft={draft}
            roles={roles}
            onChange={setDraft}
            requirePassword
            busy={busy}
            submitLabel="Create user"
            onSubmit={async () => {
              const ok = await run(
                async () => {
                  await api.post("/admin/users", {
                    username: draft.username.trim(),
                    password: draft.password,
                    role: draft.role,
                    full_name: draft.full_name.trim() || null,
                    email: draft.email.trim() || null,
                  });
                },
                `${draft.username.trim()} created.`,
              );
              if (ok) setCreating(false);
            }}
          />
        </Modal>
      )}

      {editing && (
        <Modal title={`Edit ${editing.username}`} onClose={() => setEditing(null)}>
          <EditUserForm
            user={editing}
            roles={roles}
            busy={busy}
            onSubmit={async (changes) => {
              const ok = await run(
                async () => {
                  // SRS REL-8 (Phase 4f): the version this form read; a save over a newer change is refused.
                  await api.put(`/admin/users/${editing.user_id}`, changes, { params: { version: editing.version } });
                },
                `${editing.username} updated.`,
              );
              if (ok) setEditing(null);
            }}
          />
        </Modal>
      )}

      {resetting && (
        <Modal title={`Reset password — ${resetting.username}`} onClose={() => setResetting(null)}>
          <PasswordForm
            busy={busy}
            onSubmit={async (password) => {
              const ok = await run(
                async () => {
                  await api.post(`/admin/users/${resetting.user_id}/password`, {
                    new_password: password,
                  });
                },
                `Password reset for ${resetting.username}. They choose a new one at their next sign-in.`,
              );
              if (ok) setResetting(null);
            }}
          />
        </Modal>
      )}
    </div>
  );
}

function RoleReference({ roles }: { roles: RoleDescriptor[] }) {
  if (roles.length === 0) return null;
  return (
    <div className="dash-card">
      <div className="flex items-center gap-2">
        <ShieldCheck className="h-4 w-4 dash-muted" />
        <h2 className="text-base font-semibold dash-heading">What each role can do</h2>
      </div>
      <p className="mt-1 text-xs dash-muted">
        Served from the API, derived from the same role groups the endpoints enforce — this table
        cannot claim a permission the backend would refuse.
      </p>
      <div className="custom-scrollbar mt-3 overflow-x-auto">
        <table className="w-full min-w-[640px] text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wide dash-muted">
              <th className="py-2 pr-4 font-medium">Role</th>
              <th className="py-2 pr-4 font-medium">Lab data</th>
              <th className="py-2 pr-4 font-medium">ET data</th>
              <th className="py-2 pr-4 font-medium">Run predictions</th>
              <th className="py-2 font-medium">Admin</th>
            </tr>
          </thead>
          <tbody>
            {roles.map((r) => (
              <tr key={r.role} className="border-b border-[var(--border)] last:border-0">
                <td className="py-2.5 pr-4">
                  <div className="font-medium dash-heading">{r.label}</div>
                  <div className="text-xs dash-muted">{r.description}</div>
                </td>
                <Yes on={r.can_write_lab} />
                <Yes on={r.can_write_et} />
                <Yes on={r.can_run_predictions} />
                <Yes on={r.is_admin} last />
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Yes({ on, last = false }: { on: boolean; last?: boolean }) {
  return (
    <td className={`py-2.5 ${last ? "" : "pr-4"}`}>
      {on ? (
        <Check className="h-4 w-4 text-[#3F4758]" aria-label="yes" />
      ) : (
        <span className="dash-muted" aria-label="no">
          —
        </span>
      )}
    </td>
  );
}

function UserForm({
  draft,
  roles,
  onChange,
  onSubmit,
  busy,
  requirePassword,
  submitLabel,
}: {
  draft: UserDraft;
  roles: RoleDescriptor[];
  onChange: (next: UserDraft) => void;
  onSubmit: () => void | Promise<void>;
  busy: boolean;
  requirePassword: boolean;
  submitLabel: string;
}) {
  const passwordTooShort =
    requirePassword && draft.password.length > 0 && draft.password.length < MIN_PASSWORD_LENGTH;
  const canSubmit =
    draft.username.trim().length >= 3 &&
    (!requirePassword || draft.password.length >= MIN_PASSWORD_LENGTH);

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (canSubmit) void onSubmit();
      }}
    >
      <Field label="Username">
        <input
          value={draft.username}
          onChange={(e) => onChange({ ...draft, username: e.target.value })}
          autoFocus
          className={inputClass}
        />
      </Field>
      {requirePassword && (
        <Field
          label="Password"
          hint={`At least ${MIN_PASSWORD_LENGTH} characters. The user cannot change it themselves yet — you set it and tell them.`}
        >
          <input
            type="password"
            value={draft.password}
            onChange={(e) => onChange({ ...draft, password: e.target.value })}
            className={inputClass}
          />
          {passwordTooShort && (
            <p className="mt-1 text-xs text-[#9d3730]">
              {MIN_PASSWORD_LENGTH - draft.password.length} more character
              {MIN_PASSWORD_LENGTH - draft.password.length === 1 ? "" : "s"} needed.
            </p>
          )}
        </Field>
      )}
      <Field label="Role">
        <select
          value={draft.role}
          onChange={(e) => onChange({ ...draft, role: e.target.value })}
          className={inputClass}
        >
          {roles.map((r) => (
            <option key={r.role} value={r.role}>
              {r.label}
            </option>
          ))}
        </select>
        <p className="mt-1 text-xs dash-muted">
          {roles.find((r) => r.role === draft.role)?.description ?? ""}
        </p>
      </Field>
      <Field label="Full name (optional)">
        <input
          value={draft.full_name}
          onChange={(e) => onChange({ ...draft, full_name: e.target.value })}
          className={inputClass}
        />
      </Field>
      <Field label="Email (optional)">
        <input
          type="email"
          value={draft.email}
          onChange={(e) => onChange({ ...draft, email: e.target.value })}
          className={inputClass}
        />
      </Field>
      <SubmitRow busy={busy} disabled={!canSubmit} label={submitLabel} />
    </form>
  );
}

function EditUserForm({
  user,
  roles,
  onSubmit,
  busy,
}: {
  user: AdminUser;
  roles: RoleDescriptor[];
  onSubmit: (changes: Record<string, unknown>) => void | Promise<void>;
  busy: boolean;
}) {
  const [role, setRole] = useState(user.role ?? "viewer");
  const [fullName, setFullName] = useState(user.full_name ?? "");
  const [email, setEmail] = useState(user.email ?? "");
  // SRS FR2.26 (migration 046): staff who write records may be let import files; a viewer or researcher may not.
  const [dataManager, setDataManager] = useState(Boolean(user.data_manager));
  const mayManage = ["embryologist", "veterinarian", "et team"].includes(role);

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        void onSubmit({
          role,
          full_name: fullName.trim() || null,
          email: email.trim() || null,
          ...(mayManage ? { data_manager: dataManager } : {}),
        });
      }}
    >
      <Field label="Role">
        <select value={role} onChange={(e) => setRole(e.target.value)} className={inputClass}>
          {roles.map((r) => (
            <option key={r.role} value={r.role}>
              {r.label}
            </option>
          ))}
        </select>
        <p className="mt-1 text-xs dash-muted">
          {roles.find((r) => r.role === role)?.description ?? ""}
        </p>
      </Field>
      <Field label="Full name">
        <input value={fullName} onChange={(e) => setFullName(e.target.value)} className={inputClass} />
      </Field>
      <Field label="Email">
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className={inputClass}
        />
      </Field>
      {mayManage && (
        <label className="flex items-start gap-2 text-sm" data-data-manager>
          <input type="checkbox" checked={dataManager} onChange={(e) => setDataManager(e.target.checked)} className="mt-1" />
          <span>
            Data manager: may import files (Data import). Administrators always may.
          </span>
        </label>
      )}
      <SubmitRow busy={busy} disabled={false} label="Save changes" />
    </form>
  );
}

function PasswordForm({
  onSubmit,
  busy,
}: {
  onSubmit: (password: string) => void | Promise<void>;
  busy: boolean;
}) {
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const tooShort = password.length > 0 && password.length < MIN_PASSWORD_LENGTH;
  const mismatch = confirm.length > 0 && confirm !== password;
  const canSubmit = password.length >= MIN_PASSWORD_LENGTH && confirm === password;

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (canSubmit) void onSubmit(password);
      }}
    >
      <Field label="New password" hint={`At least ${MIN_PASSWORD_LENGTH} characters.`}>
        <input
          type="password"
          value={password}
          autoFocus
          onChange={(e) => setPassword(e.target.value)}
          className={inputClass}
        />
        {tooShort && <p className="mt-1 text-xs text-[#9d3730]">Too short.</p>}
      </Field>
      <Field label="Confirm">
        <input
          type="password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          className={inputClass}
        />
        {mismatch && <p className="mt-1 text-xs text-[#9d3730]">Passwords do not match.</p>}
      </Field>
      <p className="text-xs dash-muted">
        Recorded as its own audit event, separate from any other edit to this account.
      </p>
      <SubmitRow busy={busy} disabled={!canSubmit} label="Reset password" />
    </form>
  );
}
