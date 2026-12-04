import { useCallback, useEffect, useState } from "react";
import { Check, Pencil, Plus, X } from "lucide-react";
import { Banner, Field, IconButton, Modal, SubmitRow } from "@/components/common/AdminUi";
import { errorText, inputClass } from "@/lib/adminForm";
import { PageHeader } from "@/components/common/PageHeader";
import api from "@/lib/api";
import { confirmOrStop } from "@/lib/confirmAction";
import { useAllClients } from "@/lib/resources";
import type { Laboratory, LaboratoryUsage, PaginatedResponse } from "@/lib/types";

/**
 * The register of sites (laboratories, satellites, farms, customers): add, edit, hide or delete one. It was the Sites
 * tab of Administration; the owner moved it under Farms & clients on 4 December 2026 (CHANGES_WANTED #24, #27;
 * DEC-167), where it is a tab of its own. A site's city and contact are no longer shown or asked for (#28); the
 * values a record already holds are kept as they are.
 */
export default function SitesPage() {
  return (
    <div className="space-y-5">
      <PageHeader eyebrow="Farm operations" title="Sites" description="Add a farm, laboratory or other site, rename one, or hide one that is no longer used." />
      <SitesPanel />
    </div>
  );
}

/* ─────────────────────────────── Sites ─────────────────────────────── */

type SiteDraft = {
  name: string;
  site_type: string;
  /** SRS FR2.33: keeps animals (every Farm does). */
  is_farm: boolean;
  /** SRS FR2.51 (Phase 4c): the client the farm belongs to, where known (an id, or empty). */
  client_id: string;
  code: string;
  city: string;
  country: string;
  contact_name: string;
  contact_phone: string;
  contact_email: string;
};

const EMPTY_SITE: SiteDraft = {
  name: "",
  site_type: "Laboratory",
  is_farm: false,
  client_id: "",
  code: "",
  city: "",
  country: "",
  contact_name: "",
  contact_phone: "",
  contact_email: "",
};

const SITE_TYPES = ["Laboratory", "Satellite", "Farm", "Customer"];

function SitesPanel() {
  const [sites, setSites] = useState<Laboratory[]>([]);
  const [usage, setUsage] = useState<Record<number, LaboratoryUsage>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState<SiteDraft>(EMPTY_SITE);
  const [editing, setEditing] = useState<Laboratory | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.get<PaginatedResponse<Laboratory>>("/laboratories/", {
        params: { page_size: 100, include_inactive: true },
      });
      setSites(res.data.items);
      // Usage decides whether a site can be deleted or only deactivated, so it
      // is fetched up front rather than on click.
      const usages = await Promise.all(
        res.data.items.map((s) =>
          api
            .get<LaboratoryUsage>(`/laboratories/${s.laboratory_id}/usage`)
            .then((r) => r.data)
            .catch(() => null),
        ),
      );
      const map: Record<number, LaboratoryUsage> = {};
      usages.forEach((u) => {
        if (u) map[u.laboratory_id] = u;
      });
      setUsage(map);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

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

      <div className="flex items-center justify-between gap-3">
        <p className="text-sm dash-muted-strong">
          Sites replaced the free-text location that used to be typed on each transfer. Renaming one
          here re-labels every record attached to it.
        </p>
        <button
          type="button"
          onClick={() => {
            setDraft(EMPTY_SITE);
            setCreating(true);
          }}
          className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-xl bg-[var(--primary)] px-4 text-sm font-semibold text-[var(--primary-foreground)] transition hover:bg-[#596070]"
        >
          <Plus className="h-4 w-4" />
          Add site
        </button>
      </div>

      <div className="dash-card p-0">
        <div className="custom-scrollbar overflow-x-auto">
          <table className="w-full min-w-[760px] text-sm">
            <thead>
              <tr className="border-b border-[var(--border)] text-left text-xs uppercase tracking-wide dash-muted">
                <th className="px-4 py-3 font-medium">Site</th>
                <th className="px-4 py-3 font-medium">Type</th>
                <th className="px-4 py-3 font-medium">Attached records</th>
                <th className="px-4 py-3 font-medium">Status</th>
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
              {!loading && sites.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center dash-muted">
                    No sites yet.
                  </td>
                </tr>
              )}
              {sites.map((s) => {
                const u = usage[s.laboratory_id];
                const attached = u ? u.transfers + u.opu_sessions + u.recipients + u.inseminations : 0;
                return (
                  <tr key={s.laboratory_id} className="border-b border-[var(--border)] last:border-0">
                    <td className="px-4 py-3">
                      <div className="font-medium dash-heading">{s.name}</div>
                      <div className="text-xs dash-muted">
                        {[s.code, s.country].filter(Boolean).join(" · ") || "—"}
                      </div>
                    </td>
                    <td className="px-4 py-3 dash-muted">
                      {s.site_type ?? "—"}
                      {s.is_farm && s.site_type !== "Farm" && <span className="block text-xs">Also a farm</span>}
                    </td>
                    <td className="px-4 py-3 dash-muted">
                      {u ? (
                        <span title={`${u.transfers} transfers, ${u.opu_sessions} OPU sessions, ${u.recipients} recipients, ${u.inseminations} insemination cycles (voided records included)`}>
                          {attached.toLocaleString()}
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {s.active ? (
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-[#3F4758]">
                          <Check className="h-3.5 w-3.5" /> Active
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs font-medium dash-muted">
                          <X className="h-3.5 w-3.5" /> Hidden
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex justify-end gap-1.5">
                        <IconButton label="Edit" icon={Pencil} onClick={() => setEditing(s)} />
                        {s.active ? (
                          <button
                            type="button"
                            disabled={busy}
                            title={
                              attached > 0
                                ? `${attached} records point at this site — it will be hidden from pickers, not deleted.`
                                : "Nothing references this site, so it will be deleted outright."
                            }
                            onClick={() =>
                              void run(
                                async () => {
                                  confirmOrStop(`Remove the site ${s.name}? A site records point to is deactivated, not deleted.`);
                                  await api.delete(`/laboratories/${s.laboratory_id}`);
                                },
                                attached > 0 ? `${s.name} hidden.` : `${s.name} deleted.`,
                              )
                            }
                            className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-[#9d3730] transition hover:bg-[rgba(157,55,48,0.10)] disabled:opacity-35"
                          >
                            {attached > 0 ? "Hide" : "Delete"}
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() =>
                              void run(
                                async () => {
                                  await api.put(`/laboratories/${s.laboratory_id}`, { active: true });
                                },
                                `${s.name} restored.`,
                              )
                            }
                            className="rounded-lg px-2.5 py-1.5 text-xs font-semibold text-[#3F4758] transition hover:bg-[rgba(89, 96, 112,0.10)] disabled:opacity-35"
                          >
                            Restore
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

      {creating && (
        <Modal title="Add site" onClose={() => setCreating(false)}>
          <SiteForm
            draft={draft}
            onChange={setDraft}
            busy={busy}
            submitLabel="Create site"
            onSubmit={async () => {
              const ok = await run(
                async () => {
                  await api.post("/laboratories/", {
                    name: draft.name.trim(),
                    site_type: draft.site_type,
                    is_farm: draft.site_type === "Farm" || draft.is_farm,
                    client_id: draft.client_id ? Number(draft.client_id) : null,
                    code: draft.code.trim() || null,
                    city: draft.city.trim() || null,
                    country: draft.country.trim() || null,
                    contact_name: draft.contact_name.trim() || null,
                    contact_phone: draft.contact_phone.trim() || null,
                    contact_email: draft.contact_email.trim() || null,
                  });
                },
                `${draft.name.trim()} created.`,
              );
              if (ok) setCreating(false);
            }}
          />
        </Modal>
      )}

      {editing && (
        <Modal title={`Edit ${editing.name}`} onClose={() => setEditing(null)}>
          <SiteForm
            draft={{
              name: editing.name,
              site_type: editing.site_type ?? "Laboratory",
              is_farm: Boolean(editing.is_farm),
              client_id: editing.client_id != null ? String(editing.client_id) : "",
              code: editing.code ?? "",
              city: editing.city ?? "",
              country: editing.country ?? "",
              contact_name: editing.contact_name ?? "",
              contact_phone: editing.contact_phone ?? "",
              contact_email: editing.contact_email ?? "",
            }}
            onChange={() => undefined}
            controlled={false}
            busy={busy}
            submitLabel="Save changes"
            onSubmit={async (next) => {
              const ok = await run(
                async () => {
                  await api.put(`/laboratories/${editing.laboratory_id}`, {
                    name: next.name.trim(),
                    site_type: next.site_type,
                    is_farm: next.site_type === "Farm" || next.is_farm,
                    client_id: next.client_id ? Number(next.client_id) : null,
                    code: next.code.trim() || null,
                    city: next.city.trim() || null,
                    country: next.country.trim() || null,
                    contact_name: next.contact_name.trim() || null,
                    contact_phone: next.contact_phone.trim() || null,
                    contact_email: next.contact_email.trim() || null,
                  }, { params: { version: editing.version } }); // the version read (SRS REL-8)
                },
                `${next.name.trim()} updated.`,
              );
              if (ok) setEditing(null);
            }}
          />
        </Modal>
      )}
    </div>
  );
}

function SiteForm({
  draft,
  onChange,
  onSubmit,
  busy,
  submitLabel,
  controlled = true,
}: {
  draft: SiteDraft;
  onChange: (next: SiteDraft) => void;
  onSubmit: (next: SiteDraft) => void | Promise<void>;
  busy: boolean;
  submitLabel: string;
  controlled?: boolean;
}) {
  const [local, setLocal] = useState<SiteDraft>(draft);
  const value = controlled ? draft : local;
  const clients = useAllClients();
  const update = (next: SiteDraft) => {
    if (controlled) onChange(next);
    else setLocal(next);
  };
  const canSubmit = value.name.trim().length > 0;

  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        if (canSubmit) void onSubmit(value);
      }}
    >
      <Field label="Name">
        <input
          value={value.name}
          autoFocus
          onChange={(e) => update({ ...value, name: e.target.value })}
          className={inputClass}
        />
      </Field>
      <Field label="Type">
        <select
          value={value.site_type}
          onChange={(e) => update({ ...value, site_type: e.target.value })}
          className={inputClass}
        >
          {SITE_TYPES.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
      </Field>
      {/* SRS FR2.33: the farms register is the sites that keep animals; a Farm always does. */}
      <label className="flex items-start gap-2 text-sm" data-site-farm>
        <input type="checkbox" className="mt-1" checked={value.site_type === "Farm" || value.is_farm}
          disabled={value.site_type === "Farm"} onChange={(e) => update({ ...value, is_farm: e.target.checked })} />
        <span>Keeps animals: listed in the farms register, chosen on the animal, OPU and transfer forms</span>
      </label>
      {/* SRS FR2.33, FR2.51: a farm belongs to its client where known; none is "client not known". */}
      <Field label="Client (for a farm)">
        <select id="site_client" value={value.client_id} onChange={(e) => update({ ...value, client_id: e.target.value })}
          className={inputClass}>
          <option value="">Client not known</option>
          {(clients.data ?? []).map((c) => <option key={c.client_id} value={c.client_id}>{c.name}</option>)}
        </select>
      </Field>
      <Field label="Code (optional)">
        <input
          value={value.code}
          onChange={(e) => update({ ...value, code: e.target.value })}
          className={inputClass}
        />
      </Field>
      <SubmitRow busy={busy} disabled={!canSubmit} label={submitLabel} />
    </form>
  );
}
