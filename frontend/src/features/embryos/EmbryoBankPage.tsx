import { confirmAction } from "@/lib/confirmAction";
import { useMemo, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AlertTriangle, Archive, CalendarClock, MapPin, Plus, Snowflake } from "lucide-react";
import api, { fetchAllPages } from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { getPermissions } from "@/lib/roleRoutes";
import { invalidateQueries, useApiQuery } from "@/lib/useApiQuery";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { useAllClients, useAllDonors, useAllIvfBatches, useAllSires, useAllTechnicians } from "@/lib/resources";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { tankName } from "@/lib/tankName";
import type { Embryo } from "@/lib/types";
import { CorrectRecord } from "@/components/common/CorrectRecord";
import { DataTable, type Column } from "@/components/common/DataTable";
import { EntityLink, FarmClientLink } from "@/components/common/EntityLink";
import { Field } from "@/components/common/FormField";
import { MetricCard } from "@/components/common/MetricCard";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { StatusBadge } from "@/components/common/StatusBadge";
import { LoadingSkeleton } from "@/components/common/states";
import { BankStock } from "./BankStock";
import { useEmbryoNames, embryoName } from "@/lib/embryoNames";

/**
 * The frozen embryo bank (SRS FR3.16–FR3.21; migration 029, DEC-101; DEC-107 step 9). Where each frozen embryo is, how
 * it was frozen, whose it is and until when it is kept. The server holds every rule (`app/services/embryo_bank.py`):
 * a place is set only by placing or moving the embryo, one embryo per straw; an embryo leaves the bank only by its
 * thaw, recorded on the transfer form; a client's embryo keeps its order line and storage end date; nothing is
 * discarded automatically (BR3.21). The laboratory writes; administrators read with it.
 */

interface Place {
  location_id: number;
  tank: string;
  canister: string;
  cane: string;
  position: string;
  label: string;
  active: boolean;
  version?: number;
  embryo_id: number | null;
}
interface BankRecord {
  embryo_id: number;
  status: string | null;
  location: string;
  freezing: string;
  straw_label: string | null;
  owner: string;
  owner_client_id: number | null;
  order_line_id: number | null;
  storage_end_date: string | null;
  moves: { move_id: number; from_location: string | null; to_location: string; moved_on: string; recorded_by: string | null; notes: string | null }[];
  thaw: { thawed_at: string; survived: boolean; stage: number | null; grade: number | null; recorded_by?: string | null; notes: string | null } | null;
}
interface LineChoice { line_id: number; order_id: number; label: string }

const FREEZING_METHODS = ["Slow freezing", "Vitrification", "Direct transfer", "Other"] as const;
const control = "h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const button = "inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03] disabled:opacity-50";
const small = "rounded-lg px-2.5 py-1 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]";

function localToday(): string {
  const now = new Date();
  return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}
const daysUntil = (day: string) => Math.round((Date.parse(day) - Date.parse(localToday())) / 86_400_000);

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg.replace(/^Value error, /, "");
  }
  return err instanceof Error ? err.message : "The request failed";
}

/** The storage end date with what it means today: a past date or one inside the window is marked. */
function StorageEnd({ day, windowDays = 60 }: { day: string | null | undefined; windowDays?: number }) {
  if (!day) return <span className="text-[#3F4758]">Not set</span>;
  const left = daysUntil(day);
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      {fmtDate(day)}
      {left < 0 ? <StatusBadge tone="danger">{-left} days past</StatusBadge>
        : left <= windowDays ? <StatusBadge tone="warning">in {left} days</StatusBadge> : null}
    </span>
  );
}

/** A client's order lines, for choosing which one a client-owned embryo belongs to (FR2.55, FR3.18). */
function useClientLines(clientId: number | null) {
  return useApiQuery<LineChoice[]>(clientId ? `bank:lines:${clientId}` : null, async (signal) => {
    const orders = await fetchAllPages<{ order_id: number; code: string | null }>("/orders/", { client_id: clientId }, 100, 10, signal);
    const details = await Promise.all(orders.map((o) => api.get<{ lines: { line_id: number; line_number: number | null; line_type_recorded: string | null }[] }>(
      `/orders/${o.order_id}`, { signal }).then((r) => ({ order: o, lines: r.data.lines }))));
    return details.flatMap(({ order, lines }) => lines.map((l) => ({
      line_id: l.line_id, order_id: order.order_id,
      label: `${order.code ?? `Order ${order.order_id}`} · ${l.line_number != null ? `line ${l.line_number}` : `line record ${l.line_id}`}${l.line_type_recorded ? ` (${l.line_type_recorded})` : ""}`,
    })));
  });
}

export function EmbryoBankPage() {
  const { user } = useAuth();
  const canWrite = getPermissions(user?.role).canEnterLabData;
  const [search, setSearch] = useSearchParams();
  const selected = Number(search.get("embryo")) || null;
  const embryos = useApiQuery<Embryo[]>("bank:frozen", (signal) => fetchAllPages<Embryo>("/embryos/", { status: "Frozen" }, 100, 50, signal));
  const places = useApiQuery<Place[]>("bank:places", (signal) => api.get<Place[]>("/storage-locations/", { signal }).then((r) => r.data));
  const donors = useAllDonors();
  const sires = useAllSires();
  const clients = useAllClients();
  const [form, setForm] = useState<"record" | "places" | null>(null);
  const [windowDays, setWindowDays] = useState(60);

  const donorTag = useMemo(() => new Map((donors.data ?? []).map((d) => [d.donor_id, d.tag_id])), [donors.data]);
  const sireName = useMemo(() => new Map((sires.data ?? []).map((s) => [s.sire_id, s.name])), [sires.data]);
  const clientName = useMemo(() => new Map((clients.data ?? []).map((c) => [c.client_id, c.name])), [clients.data]);
  const frozen = embryos.data;
  const loading = embryos.loading && !frozen;
  const active = (places.data ?? []).filter((p) => p.active);
  const ending = (frozen ?? []).filter((e) => e.storage_end_date && daysUntil(e.storage_end_date) <= windowDays)
    .sort((a, b) => (a.storage_end_date! < b.storage_end_date! ? -1 : 1));
  const refresh = () => { invalidateQueries("bank:"); invalidateQueries("list:embryos"); embryos.reload(); places.reload(); };
  const open = (id: number | null) => setSearch(id ? { embryo: String(id) } : {});

  const owner = (e: Embryo) => (e.owner_client_id
    ? <FarmClientLink to={paths.client(e.owner_client_id)}>{clientName.get(e.owner_client_id) ?? `Client ${e.owner_client_id}`}</FarmClientLink>
    : "The programme");
  const columns: Column<Embryo>[] = [
    { key: "embryo", header: "Embryo", value: (e) => embryoName(e), cell: (e) => <Link className="font-medium underline-offset-4 hover:underline" to={`/embryos/bank?embryo=${e.embryo_id}`}>{embryoName(e)}</Link> },
    { key: "pairing", header: "Donor × sire", value: (e) => [e.donor_id && donorTag.get(e.donor_id), e.sire_id && sireName.get(e.sire_id)].filter(Boolean).join(" × ") || null },
    { key: "stage", header: "Stage", align: "right", value: (e) => e.stage },
    { key: "grade", header: "Grade", align: "right", value: (e) => e.grade },
    { key: "frozen", header: "Frozen on", value: (e) => e.freezing_date, cell: (e) => fmtDate(e.freezing_date) },
    { key: "method", header: "Method", value: (e) => e.freezing_method },
    { key: "straw", header: "Straw label", value: (e) => e.straw_label },
    { key: "place", header: "Place", value: (e) => e.storage_location_label ?? "Not placed",
      cell: (e) => (e.storage_location_label ?? <StatusBadge tone="warning">Not placed</StatusBadge>) },
    { key: "owner", header: "Owner", value: (e) => (e.owner_client_id ? clientName.get(e.owner_client_id) ?? `Client ${e.owner_client_id}` : "The programme"), cell: owner },
    { key: "ends", header: "Storage ends", value: (e) => e.storage_end_date, cell: (e) => <StorageEnd day={e.storage_end_date} windowDays={windowDays} /> },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Clinical & laboratory"
        title="Embryo Bank"
        description="Frozen embryos: where each one is, how it was frozen, whose it is and until when it is kept. A place is set only by placing or moving the embryo, one embryo per straw; an embryo leaves the bank only by its thaw, recorded on the transfer form. No embryo is discarded automatically."
        actions={canWrite ? <>
          <button type="button" className={button} onClick={() => setForm(form === "record" ? null : "record")}><Snowflake className="h-3.5 w-3.5" aria-hidden /> Record a frozen embryo</button>
          <button type="button" className={button} onClick={() => setForm(form === "places" ? null : "places")}><Plus className="h-3.5 w-3.5" aria-hidden /> Add storage places</button>
        </> : undefined}
      />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5" aria-label="Bank figures">
        <MetricCard label="Frozen embryos in the bank" value={frozen?.length} loading={loading} icon={Snowflake} />
        <MetricCard label="Not placed yet" value={frozen?.filter((e) => !e.storage_location_id).length} loading={loading} icon={AlertTriangle} detail="Frozen with no straw position recorded" />
        <MetricCard label="Free places" value={places.data ? active.filter((p) => !p.embryo_id).length : undefined} loading={places.loading && !places.data} icon={MapPin} detail={places.data ? `of ${active.length} on the list` : undefined} />
        <MetricCard label={`Storage ends within ${windowDays} days`} value={frozen?.filter((e) => e.storage_end_date && daysUntil(e.storage_end_date) >= 0 && daysUntil(e.storage_end_date) <= windowDays).length} loading={loading} icon={CalendarClock} />
        <MetricCard label="Past their storage end" value={frozen?.filter((e) => e.storage_end_date && daysUntil(e.storage_end_date) < 0).length} loading={loading} icon={Archive} />
      </div>

      {form === "record" && <RecordFrozenEmbryo onDone={(id) => { setForm(null); refresh(); open(id); }} onCancel={() => setForm(null)} />}
      {form === "places" && <AddPlaces places={places.data ?? []} onDone={() => { refresh(); }} onCancel={() => setForm(null)} />}

      {selected && (
        <EmbryoBankPanel key={selected} embryoId={selected} places={active} canWrite={canWrite} clients={clients.data ?? []}
          onChanged={refresh} onClose={() => open(null)} />
      )}

      <Panel
        title="Storage ending"
        description="Embryos whose storage ends soon or has ended, for an administrator to contact the owner (FR3.21). No embryo is discarded automatically."
        actions={
          <label className="flex items-center gap-2 text-xs text-[#3F4758]">Within
            <select aria-label="Days ahead" className={`${control} w-24`} value={windowDays} onChange={(e) => setWindowDays(Number(e.target.value))}>
              {[30, 60, 90, 180].map((d) => <option key={d} value={d}>{d} days</option>)}
            </select>
          </label>
        }
      >
        {ending.length === 0 ? (
          <p className="text-sm text-[#3F4758]">{loading ? "Loading…" : `No frozen embryo's storage ends within ${windowDays} days, and none has passed its end.`}</p>
        ) : (
          <ul className="space-y-1.5 text-sm" aria-label="Storage ending">
            {ending.map((e) => (
              <li key={e.embryo_id} className="flex flex-wrap items-center gap-2">
                <Link className="font-medium underline-offset-4 hover:underline" to={`/embryos/bank?embryo=${e.embryo_id}`}>{embryoName(e)}</Link>
                <span>{owner(e)}</span>
                <StorageEnd day={e.storage_end_date} windowDays={windowDays} />
              </li>
            ))}
          </ul>
        )}
      </Panel>

      <Panel title="Frozen embryos" description="Every embryo now in the bank. Open one to place or move it, or to record its owner.">
        <DataTable
          caption="Frozen embryos"
          rows={loading ? undefined : frozen}
          columns={columns}
          rowKey={(e) => e.embryo_id}
          rowHref={(e) => `/embryos/bank?embryo=${e.embryo_id}`}
          loading={loading}
          error={embryos.error}
          onRetry={embryos.reload}
          exportName="ovulite-embryo-bank"
          initialSort={{ key: "ends", dir: "asc" }}
          emptyTitle="No frozen embryo is in the bank"
          emptyDescription={canWrite ? "Record a frozen embryo to start." : undefined}
        />
      </Panel>

      <StorageMap places={active} canWrite={canWrite} onChanged={refresh} loading={places.loading && !places.data} error={places.error} />
      {/* SRS FR3.22: the bank's summary and stock counts are the laboratory's (the veterinarian thaws, DEC-82). */}
      {getPermissions(user?.role).canViewLab && <BankStock canWrite={canWrite} />}
    </div>
  );
}

// ── One embryo: its record, placing or moving, owner and storage end ────────────────────────────────────────────────

function EmbryoBankPanel({ embryoId, places, canWrite, clients, onChanged, onClose }: {
  embryoId: number; places: Place[]; canWrite: boolean; clients: { client_id: number; name: string }[];
  onChanged: () => void; onClose: () => void;
}) {
  const nameOf = useEmbryoNames();  // DEC-188: an embryo is named by its code
  const record = useApiQuery<BankRecord>(`bank:record:${embryoId}`, (signal) => api.get<BankRecord>(`/embryos/${embryoId}/bank`, { signal }).then((r) => r.data));
  const embryo = useApiQuery<Embryo>(`bank:embryo:${embryoId}`, (signal) => api.get<Embryo>(`/embryos/${embryoId}`, { signal }).then((r) => r.data));
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const r = record.data;
  const e = embryo.data;
  const lines = useClientLines(r?.owner_client_id ?? null);
  const line = lines.data?.find((l) => l.line_id === r?.order_line_id);
  const reload = () => { invalidateQueries("bank:lines:"); record.reload(); embryo.reload(); onChanged(); };
  const inBank = r?.status === "Frozen";

  return (
    <Panel
      title={`Embryo ${nameOf(embryoId)}`}
      description={r ? `${r.status ?? "Status not recorded"} · ${r.location}` : undefined}
      actions={<>
        <EntityLink to={paths.embryo(embryoId)}>Embryo record</EntityLink>
        <button type="button" className={small} onClick={onClose}>Close</button>
      </>}
    >
      <div aria-label="Embryo in the bank" className="space-y-4">
        {record.error && <p role="alert" className="text-sm text-[#9d3730]">{record.error}</p>}
        {!r ? <LoadingSkeleton rows={4} label="Loading the embryo's bank record" /> : (
          <>
            <DetailList
              columns={3}
              items={[
                { label: "Place", value: r.location },
                { label: "Freezing", value: r.freezing },
                { label: "Straw label", value: r.straw_label },
                { label: "Owner", value: r.owner },
                { label: "Order line", value: r.order_line_id
                  ? (line ? <EntityLink to={paths.order(line.order_id)}>{line.label}</EntityLink> : `Line record ${r.order_line_id}`)
                  : null },
                { label: "Storage ends", value: <StorageEnd day={r.storage_end_date} /> },
              ]}
            />
            <div>
              <h3 className="text-sm font-semibold">Moves ({r.moves.length})</h3>
              {r.moves.length === 0 ? <p className="text-sm text-[#3F4758]">Never placed in the bank.</p> : (
                <ul className="mt-1 space-y-1 text-sm" aria-label="Moves">
                  {r.moves.map((m) => (
                    <li key={m.move_id}>
                      {fmtDate(m.moved_on)}: {m.from_location ? `from ${m.from_location} to ${m.to_location}` : `placed at ${m.to_location}`}
                      {m.recorded_by ? <span className="text-[#3F4758]"> · recorded by {m.recorded_by}</span> : null}
                      {m.notes ? <span className="text-[#3F4758]"> · {m.notes}</span> : null}
                    </li>
                  ))}
                </ul>
              )}
            </div>
            {r.thaw && (
              <p className="text-sm">
                Thawed {fmtDate(r.thaw.thawed_at)}: {r.thaw.survived ? "survived" : "did not survive (discarded)"}
                {r.thaw.stage != null ? `, stage ${r.thaw.stage}` : ""}{r.thaw.grade != null ? `, grade ${r.thaw.grade}` : ""}
              </p>
            )}
          </>
        )}
        {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
        {note && <p role="status" className="text-sm text-[#3F4758]">{note}</p>}
        {canWrite && inBank && e && (
          <div className="grid gap-4 lg:grid-cols-2">
            <PlaceOrMove embryo={e} places={places} onDone={(text) => { setError(""); setNote(text); reload(); }} onError={setError} />
            <OwnerForm embryo={e} clients={clients} onDone={(text) => { setError(""); setNote(text); reload(); }} onError={setError} />
          </div>
        )}
        {inBank && <p className="text-xs text-[#3F4758]">The thaw is recorded on the transfer form, when the embryo is chosen for a transfer (FR3.20).</p>}
        {canWrite && inBank && (
          <DiscardFrozen embryoId={embryoId} onDone={(text) => { setError(""); setNote(text); reload(); }} onError={setError} />
        )}
      </div>
    </Panel>
  );
}

/** A frozen embryo found unsuitable, damaged or no longer wanted is discarded by the laboratory or an administrator,
 *  with the reason (owner, 10 December 2026, DEC-178): it leaves its straw and every count, and its record stays. */
function DiscardFrozen({ embryoId, onDone, onError }: { embryoId: number; onDone: (t: string) => void; onError: (m: string) => void }) {
  const nameOf = useEmbryoNames();  // DEC-188: an embryo is named by its code
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const save = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!reason.trim()) return;
    if (!confirmAction(`Discard frozen embryo ${nameOf(embryoId)}? It leaves its straw and every count; this is final, and its record and the reason stay.`)) return;
    setBusy(true);
    try {
      await api.patch(`/lab/embryos/${embryoId}/status`, { status: "Discarded", discarded_reason: reason.trim() });
      setReason("");
      onDone(`Embryo ${nameOf(embryoId)} discarded: ${reason.trim()}.`);
    } catch (err) {
      onError(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  return (
    <form onSubmit={save} className="space-y-2 rounded-xl border border-[var(--border)] p-3" aria-label="Discard the frozen embryo" data-discard-frozen>
      <h3 className="text-sm font-semibold">Discard this frozen embryo</h3>
      <Field label="Why it is discarded" required hint="For example: straw damaged, not viable, client asked">
        <input id={`discard_reason_${embryoId}`} className={control} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} required />
      </Field>
      <button type="submit" className={button} disabled={busy || !reason.trim()}>Discard the embryo</button>
    </form>
  );
}

function PlaceOrMove({ embryo, places, onDone, onError }: { embryo: Embryo; places: Place[]; onDone: (t: string) => void; onError: (m: string) => void }) {
  const free = places.filter((p) => !p.embryo_id);
  const [to, setTo] = useState("");
  const [on, setOn] = useState(localToday());
  const [notes, setNotes] = useState("");
  const placed = Boolean(embryo.storage_location_id);
  // SRS USE-12: asked about before leaving, and kept as a draft for this embryo until saved.
  const unsavedWork = useUnsavedWork({ form: `bank-move-${embryo.embryo_id}`, values: { to, on, notes },
    initial: { to: "", on: localToday(), notes: "" }, onRestore: (v) => { setTo(v.to); setOn(v.on); setNotes(v.notes); } });
  const save = async (ev: FormEvent) => {
    ev.preventDefault();
    try {
      await api.post(`/embryos/${embryo.embryo_id}/moves`, { to_location_id: Number(to), moved_on: on, notes: notes.trim() || null },
        { params: { version: embryo.version } });
      const label = free.find((p) => String(p.location_id) === to)?.label ?? "the new place";
      unsavedWork.saved();
      onDone(placed ? `Moved to ${label}.` : `Placed at ${label}.`);
      setTo("");
      setOn(localToday());
      setNotes("");
    } catch (err) {
      onError(errorText(err));
    }
  };
  return (
    <form onSubmit={save} className="space-y-2 rounded-xl border border-[var(--border)] p-3" aria-label={placed ? "Move the embryo" : "Place the embryo"}>
      <h3 className="text-sm font-semibold">{placed ? "Move to another straw" : "Place in the bank"}</h3>
      {unsavedWork.banner}
      <Field label="Free place" required hint={free.length === 0 ? "No free place on the list: add storage places first." : undefined}>
        <select id="bank_place" className={control} value={to} onChange={(ev) => setTo(ev.target.value)} required>
          <option value="">Choose a free place</option>
          {free.map((p) => <option key={p.location_id} value={p.location_id}>{p.label}</option>)}
        </select>
      </Field>
      <Field label={placed ? "Moved on" : "Placed on"} required>
        <input id="bank_moved_on" type="date" className={control} value={on} max={localToday()} onChange={(ev) => setOn(ev.target.value)} required />
      </Field>
      <Field label="Notes"><input className={control} value={notes} onChange={(ev) => setNotes(ev.target.value)} /></Field>
      <button type="submit" className={button} disabled={!to}>{placed ? "Record the move" : "Place it"}</button>
    </form>
  );
}

function OwnerForm({ embryo, clients, onDone, onError }: {
  embryo: Embryo; clients: { client_id: number; name: string }[]; onDone: (t: string) => void; onError: (m: string) => void;
}) {
  const [ownerId, setOwnerId] = useState(embryo.owner_client_id ? String(embryo.owner_client_id) : "");
  const [lineId, setLineId] = useState(embryo.order_line_id ? String(embryo.order_line_id) : "");
  const [end, setEnd] = useState(embryo.storage_end_date ?? "");
  const lines = useClientLines(ownerId ? Number(ownerId) : null);
  // SRS USE-12: compared with the record as it stands; kept as a draft for this embryo until saved.
  const unsavedWork = useUnsavedWork({ form: `bank-owner-${embryo.embryo_id}`, values: { ownerId, lineId, end },
    initial: { ownerId: embryo.owner_client_id ? String(embryo.owner_client_id) : "",
      lineId: embryo.order_line_id ? String(embryo.order_line_id) : "", end: embryo.storage_end_date ?? "" },
    onRestore: (v) => { setOwnerId(v.ownerId); setLineId(v.lineId); setEnd(v.end); } });
  const save = async (ev: FormEvent) => {
    ev.preventDefault();
    try {
      await api.put(`/embryos/${embryo.embryo_id}`, {
        owner_client_id: ownerId ? Number(ownerId) : null,
        order_line_id: ownerId && lineId ? Number(lineId) : null,
        storage_end_date: ownerId ? (end || null) : null,
      }, { params: { version: embryo.version } });
      unsavedWork.saved();
      onDone("Owner and storage saved.");
    } catch (err) {
      onError(errorText(err));
    }
  };
  return (
    <form onSubmit={save} className="space-y-2 rounded-xl border border-[var(--border)] p-3" aria-label="Owner and storage">
      <h3 className="text-sm font-semibold">Owner and storage end</h3>
      {unsavedWork.banner}
      <Field label="Owner">
        <select id="bank_owner" className={control} value={ownerId} onChange={(ev) => { setOwnerId(ev.target.value); setLineId(""); }}>
          <option value="">The programme</option>
          {clients.map((c) => <option key={c.client_id} value={c.client_id}>{c.name}</option>)}
        </select>
      </Field>
      {ownerId && (
        <>
          <Field label="Order line" hint={lines.data && lines.data.length === 0 ? "This client has no order on record." : "The order this embryo belongs to (FR2.55)."}>
            <select id="bank_line" className={control} value={lineId} onChange={(ev) => setLineId(ev.target.value)}>
              <option value="">Not linked to an order</option>
              {(lines.data ?? []).map((l) => <option key={l.line_id} value={l.line_id}>{l.label}</option>)}
            </select>
          </Field>
          <Field label="Storage ends" hint="Left empty, it is set 2 years after the freezing (FR3.18).">
            <input id="bank_end" type="date" className={control} value={end} onChange={(ev) => setEnd(ev.target.value)} />
          </Field>
        </>
      )}
      <button type="submit" className={button}>Save owner and storage</button>
    </form>
  );
}

// ── Recording a frozen embryo, adding places, the map ────────────────────────────────────────────────────────────────

function RecordFrozenEmbryo({ onDone, onCancel }: { onDone: (id: number) => void; onCancel: () => void }) {
  const donors = useAllDonors();
  const sires = useAllSires();
  const technicians = useAllTechnicians();
  const batches = useAllIvfBatches();
  const clients = useAllClients();
  const blank = () => ({ origin: "", origin_note: "", donor_id: "", sire_id: "", ivf_batch_id: "", stage: "", grade: "", freezing_date: localToday(),
    freezing_method: "", frozen_by_technician_id: "", straw_label: "", owner_client_id: "", notes: "" });
  const [v, setV] = useState(blank);
  // SRS USE-12: asked about before leaving or cancelling, and kept as a draft until saved.
  const unsavedWork = useUnsavedWork({ form: "bank-frozen-new", values: v, initial: blank(), onRestore: setV });
  const [error, setError] = useState("");
  const set = (k: keyof typeof v) => (ev: { target: { value: string } }) => setV((s) => ({ ...s, [k]: ev.target.value }));
  const id = (s: string) => (s ? Number(s) : null);
  const save = async (ev: FormEvent) => {
    ev.preventDefault();
    try {
      const { data } = await api.post<Embryo>("/embryos/", {
        // SRS FR3.5 (Phase 4d): made here comes from its IVF batch; MOET or brought in has none.
        origin: v.origin || null, origin_note: v.origin !== "IVF" ? v.origin_note.trim() || null : null,
        fresh_or_frozen: "Frozen", status: "Frozen", donor_id: id(v.donor_id), sire_id: id(v.sire_id),
        ivf_batch_id: v.origin === "IVF" ? id(v.ivf_batch_id) : null,
        stage: id(v.stage), grade: id(v.grade), freezing_date: v.freezing_date, freezing_method: v.freezing_method || null,
        frozen_by_technician_id: id(v.frozen_by_technician_id), straw_label: v.straw_label.trim() || null,
        owner_client_id: id(v.owner_client_id), notes: v.notes.trim() || null,
      });
      unsavedWork.saved();
      onDone(data.embryo_id);
    } catch (err) {
      setError(errorText(err));
    }
  };
  return (
    <Panel title="Record a frozen embryo" description="Then place it in a free straw. The freezing date follows the IVF batch's date and is not in the future (DR-5).">
      <form onSubmit={save} className="space-y-3" aria-label="Record a frozen embryo">
        {unsavedWork.banner}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Field label="Donor">
            <select id="frz_donor" className={control} value={v.donor_id} onChange={set("donor_id")}>
              <option value="">Not recorded</option>
              {(donors.data ?? []).map((d) => <option key={d.donor_id} value={d.donor_id}>{d.tag_id}</option>)}
            </select>
          </Field>
          <Field label="Sire">
            <select id="frz_sire" className={control} value={v.sire_id} onChange={set("sire_id")}>
              <option value="">Not recorded</option>
              {(sires.data ?? []).map((s) => <option key={s.sire_id} value={s.sire_id}>{s.name}</option>)}
            </select>
          </Field>
          <Field label="Where it came from" required hint="Stages are not skipped: an embryo made here needs its IVF batch (FR3.5).">
            <select id="frz_origin" className={control} value={v.origin} onChange={set("origin")} required>
              <option value="" disabled>Choose where it came from</option>
              <option value="IVF">Made here (IVF)</option>
              <option value="MOET">MOET (flushed)</option>
              <option value="Brought in">Brought in from elsewhere</option>
            </select>
          </Field>
          {v.origin !== "IVF" ? (
            <Field label="Where from (optional)">
              <input id="frz_origin_note" className={control} maxLength={500} value={v.origin_note} onChange={set("origin_note")}
                placeholder="For example, the laboratory it came from" />
            </Field>
          ) : (
          <Field label="IVF batch" required>
            <select id="frz_batch" className={control} value={v.ivf_batch_id} onChange={set("ivf_batch_id")} required>
              <option value="" disabled>Choose the IVF batch</option>
              {(batches.data ?? []).map((b) => (
                <option key={b.ivf_batch_id} value={b.ivf_batch_id}>
                  #{b.ivf_batch_id} · {b.ivf_date ? fmtDate(b.ivf_date) : "date not recorded"}{b.opu_donor_tag ? ` · ${b.opu_donor_tag}` : ""}{b.sire_name ? ` × ${b.sire_name}` : ""}
                </option>
              ))}
            </select>
          </Field>
          )}
          <Field label="Stage / grade">
            <div className="flex gap-2">
              <input id="frz_stage" aria-label="Stage" type="number" min={1} max={9} placeholder="Stage" className={control} value={v.stage} onChange={set("stage")} />
              <input id="frz_grade" aria-label="Grade" type="number" min={1} max={3} placeholder="Grade" className={control} value={v.grade} onChange={set("grade")} />
            </div>
          </Field>
          <Field label="Frozen on" required>
            <input id="frz_date" type="date" className={control} value={v.freezing_date} max={localToday()} onChange={set("freezing_date")} required />
          </Field>
          <Field label="Method">
            <select id="frz_method" className={control} value={v.freezing_method} onChange={set("freezing_method")}>
              <option value="">Not recorded</option>
              {FREEZING_METHODS.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </Field>
          <Field label="Frozen by">
            <select className={control} value={v.frozen_by_technician_id} onChange={set("frozen_by_technician_id")}>
              <option value="">Not recorded</option>
              {(technicians.data ?? []).filter((t) => t.active).map((t) => <option key={t.technician_id} value={t.technician_id}>{t.name}</option>)}
            </select>
          </Field>
          <Field label="Straw label"><input id="frz_straw" className={control} value={v.straw_label} onChange={set("straw_label")} maxLength={60} /></Field>
          <Field label="Owner" hint="A client's embryo is kept 2 years from its freezing unless set otherwise.">
            <select id="frz_owner" className={control} value={v.owner_client_id} onChange={set("owner_client_id")}>
              <option value="">The programme</option>
              {(clients.data ?? []).map((c) => <option key={c.client_id} value={c.client_id}>{c.name}</option>)}
            </select>
          </Field>
          <Field label="Notes"><input className={control} value={v.notes} onChange={set("notes")} /></Field>
        </div>
        {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
        <div className="flex gap-2">
          <button type="submit" className={button}>Record the frozen embryo</button>
          <button type="button" className={button} onClick={() => { if (unsavedWork.cancel()) onCancel(); }}>Cancel</button>
        </div>
      </form>
    </Panel>
  );
}

/** "1-10", "1, 2, 5" or "A3": the positions to add, at most 50 at once. */
const NEW = "__new__";
const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("");
const byNumber = (a: string, b: string) => (Number(a) || 0) - (Number(b) || 0) || a.localeCompare(b);
const counts = (ps: Place[]) => ({ total: ps.length, occupied: ps.filter((p) => p.embryo_id != null).length });

/** Adding straw positions (owner, 11 December 2026, DEC-179): the tank, its canister and its cane are chosen from what
 *  the bank has, or a new one is named (the next letter or number is offered); the positions are the cane's next
 *  numbers, as many as asked, numbered by the server. Nothing is typed that the bank already knows. */
function AddPlaces({ places, onDone, onCancel }: { places: Place[]; onDone: () => void; onCancel: () => void }) {
  const blank = { tank: "", newTank: "", canister: "", newCanister: "", cane: "", newCane: "", count: "" };
  const [v, setV] = useState(blank);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  // SRS USE-12: asked about before leaving or closing, and kept as a draft until the places are added.
  const unsavedWork = useUnsavedWork({ form: "bank-places-new", values: v, initial: blank, onRestore: setV });
  const set = (k: keyof typeof v) => (ev: { target: { value: string } }) => setV((s) => ({ ...s, [k]: ev.target.value }));
  const tanks = [...new Set(places.map((p) => p.tank))].sort(byNumber);
  const tank = v.tank === NEW ? v.newTank.trim() : v.tank;
  const inTank = places.filter((p) => p.tank === tank);
  const canisters = [...new Set(inTank.map((p) => p.canister))].sort();
  const nextLetter = LETTERS.find((l) => !canisters.includes(l)) ?? "";
  const canister = v.canister === NEW ? (v.newCanister || nextLetter) : v.canister;
  const inCanister = inTank.filter((p) => p.canister === canister);
  const canes = [...new Set(inCanister.map((p) => p.cane))].sort(byNumber);
  const nextCane = String(Math.max(0, ...canes.map((c) => Number(c) || 0)) + 1);
  const cane = v.cane === NEW ? (v.newCane || nextCane) : v.cane;
  const onCane = inCanister.filter((p) => p.cane === cane);
  const lastPosition = Math.max(0, ...onCane.map((p) => Number(p.position) || 0));
  const count = Number(v.count);
  const tankNumber = Math.max(0, ...tanks.map((t) => Number(t.replace(/^\D+/, "")) || 0)) + 1;
  // What each field says is wrong, before anything is sent; the server says the same.
  const problems: Record<string, string> = {};
  if (v.tank === NEW && !/^[A-Za-z0-9]([A-Za-z0-9 -]{0,38}[A-Za-z0-9])?$/.test(v.newTank.trim())) problems.tank = "Letters, numbers, spaces and hyphens, for example Tank " + tankNumber;
  if (v.tank === NEW && tanks.includes(v.newTank.trim())) problems.tank = "This tank is on the list already: choose it above";
  if (v.canister === NEW && v.newCanister && canisters.includes(v.newCanister)) problems.canister = "This canister is in the tank already";
  if (v.cane === NEW && v.newCane && !/^[1-9][0-9]?$/.test(v.newCane)) problems.cane = "A whole number from 1 to 99";
  if (v.cane === NEW && v.newCane && canes.includes(v.newCane)) problems.cane = "This cane is in the canister already";
  if (v.count && (!Number.isInteger(count) || count < 1 || count > 50)) problems.count = "From 1 to 50 at a time";
  else if (v.count && lastPosition + count > 99) problems.count = `This cane has positions up to ${lastPosition}; at most ${99 - lastPosition} more`;
  const ready = tank && canister && cane && v.count && !Object.keys(problems).length;
  const save = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post<Place[]>("/storage-locations/batch", { tank, canister, cane, count });
      setNote(`${data.length} place${data.length === 1 ? "" : "s"} added: ${tank} · canister ${canister} · cane ${cane}, positions ${data[0]?.position} to ${data[data.length - 1]?.position}.`);
      unsavedWork.saved();
      setV({ ...blank, tank: v.tank === NEW ? v.newTank.trim() : v.tank, canister, cane });
      onDone();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  const summary = (label: string, ps: Place[]) => { const c = counts(ps); return `${label}: ${c.total} place${c.total === 1 ? "" : "s"}, ${c.occupied} holding an embryo, ${c.total - c.occupied} free`; };
  return (
    <Panel title="Add storage places" description="Choose the tank, its canister and its cane, or add a new one; the straw positions are numbered on from the cane's last. A place that holds an embryo cannot be removed.">
      <form onSubmit={save} className="space-y-3" aria-label="Add storage places" data-add-places>
        {unsavedWork.banner}
        <div className="grid gap-3 sm:grid-cols-4">
          <div className="space-y-2">
            <Field label="Tank" required error={problems.tank}>
              <select id="place_tank" className={control} value={v.tank} onChange={(e) => setV({ ...v, tank: e.target.value, canister: "", cane: "" })} required>
                <option value="">Choose the tank</option>
                {tanks.map((t) => <option key={t} value={t}>{t}</option>)}
                <option value={NEW}>+ New tank…</option>
              </select>
            </Field>
            {v.tank === NEW && <input id="place_new_tank" className={control} value={v.newTank} onChange={set("newTank")} maxLength={40} placeholder={`Tank ${tankNumber}`} aria-label="New tank's name" required />}
          </div>
          <div className="space-y-2">
            <Field label="Canister" required hint="One letter, A to Z" error={problems.canister}>
              <select id="place_canister" className={control} value={v.canister} onChange={(e) => setV({ ...v, canister: e.target.value, cane: "" })} disabled={!tank} required>
                <option value="">{tank ? "Choose the canister" : "Choose the tank first"}</option>
                {canisters.map((c) => <option key={c} value={c}>{c}</option>)}
                {nextLetter && <option value={NEW}>+ New canister…</option>}
              </select>
            </Field>
            {v.canister === NEW && (
              <select id="place_new_canister" className={control} value={v.newCanister || nextLetter} onChange={set("newCanister")} aria-label="New canister's letter">
                {LETTERS.filter((l) => !canisters.includes(l)).map((l) => <option key={l} value={l}>{l}</option>)}
              </select>
            )}
          </div>
          <div className="space-y-2">
            <Field label="Cane or goblet" required hint="A number from 1" error={problems.cane}>
              <select id="place_cane" className={control} value={v.cane} onChange={set("cane")} disabled={!canister} required>
                <option value="">{canister ? "Choose the cane" : "Choose the canister first"}</option>
                {canes.map((c) => <option key={c} value={c}>{c}</option>)}
                <option value={NEW}>+ New cane…</option>
              </select>
            </Field>
            {v.cane === NEW && <input id="place_new_cane" type="number" min={1} max={99} step={1} className={control} value={v.newCane || nextCane} onChange={set("newCane")} aria-label="New cane's number" />}
          </div>
          <Field label="How many straw positions" required error={problems.count}
            hint={cane ? `Numbered ${lastPosition + 1}${count > 1 ? ` to ${lastPosition + count}` : ""}; at most 50 at a time` : "At most 50 at a time"}>
            <input id="place_count" type="number" min={1} max={50} step={1} className={control} value={v.count} onChange={set("count")} disabled={!cane} required placeholder="1 to 50" />
          </Field>
        </div>
        {tank && (
          <ul className="space-y-0.5 text-sm text-[#3F4758]" data-place-counts>
            <li>{summary(tank, inTank)}</li>
            {canister && v.canister !== NEW && <li>{summary(`Canister ${canister}`, inCanister)}</li>}
            {cane && v.cane !== NEW && <li>{summary(`Cane ${cane}`, onCane)}</li>}
          </ul>
        )}
        {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
        {note && <p role="status" className="text-sm text-[#3F4758]">{note}</p>}
        <div className="flex gap-2">
          <button type="submit" className={button} disabled={!ready || busy}>Add the places</button>
          <button type="button" className={button} onClick={() => { if (unsavedWork.cancel()) onCancel(); }}>Close</button>
        </div>
      </form>
    </Panel>
  );
}

function StorageMap({ places, canWrite, onChanged, loading, error }: {
  places: Place[]; canWrite: boolean; onChanged: () => void; loading: boolean; error: string | null;
}) {
  const nameOf = useEmbryoNames();  // DEC-188: an embryo is named by its code
  const [problem, setProblem] = useState("");
  const tanks = useMemo(() => {
    const out = new Map<string, Map<string, Place[]>>();
    for (const p of places) {
      const tank = out.get(p.tank) ?? new Map<string, Place[]>();
      const key = `Canister ${p.canister} · Cane ${p.cane}`;
      tank.set(key, [...(tank.get(key) ?? []), p]);
      out.set(p.tank, tank);
    }
    return [...out.entries()];
  }, [places]);
  const remove = async (p: Place) => {
    if (!confirmAction(`Remove the storage place ${p.label}? Only an empty place can be removed.`)) return;
    try {
      await api.delete(`/storage-locations/${p.location_id}`);
      setProblem("");
      onChanged();
    } catch (err) {
      setProblem(errorText(err));
    }
  };
  return (
    <Panel title={`Storage places (${places.length})`} description="Each straw position on the list, with the embryo it holds. A free place can be removed from the list; one that holds an embryo cannot.">
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      {problem && <p role="alert" className="text-sm text-[#9d3730]">{problem}</p>}
      {loading ? <LoadingSkeleton rows={3} label="Loading storage places" /> : tanks.length === 0 ? (
        <p className="text-sm text-[#3F4758]">No storage place is on the list yet.{canWrite ? " Add the tank's places to start." : ""}</p>
      ) : (
        <div className="space-y-4" aria-label="Storage map">
          {tanks.map(([tank, canes]) => (
            <div key={tank}>
              <h3 className="text-sm font-semibold">{tankName(tank)}</h3>
              <div className="mt-1 space-y-1.5">
                {[...canes.entries()].map(([cane, list]) => (
                  <div key={cane} className="flex flex-wrap items-center gap-1.5 text-xs">
                    <span className="w-44 shrink-0 text-[#3F4758]">{cane}</span>
                    {list.map((p) => (
                      <span key={p.location_id} data-place={p.label}
                        className={`inline-flex items-center gap-1 rounded-lg border px-2 py-1 ${p.embryo_id ? "border-[#35748a] bg-[#e6f0f3]" : "border-[var(--border)] bg-white"}`}>
                        Straw {p.position}:
                        {p.embryo_id ? <Link className="font-semibold underline-offset-4 hover:underline" to={`/embryos/bank?embryo=${p.embryo_id}`}>{nameOf(p.embryo_id)}</Link> : <span className="text-[#3F4758]">free</span>}
                        {canWrite && !p.embryo_id && (
                          <button type="button" className="ml-0.5 text-[#3F4758] hover:text-[#9d3730]" aria-label={`Remove ${p.label} from the list`} onClick={() => void remove(p)}>×</button>
                        )}
                      </span>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
      {canWrite && <CorrectRecord name="place" title="Correct a storage place" method="put" url={(n) => `/storage-locations/${n}`} onDone={onChanged}
        items={places.map((p) => ({ id: p.location_id, label: p.label, version: p.version, values: p }))}
        fields={[{ key: "tank", label: "Tank", required: true }, { key: "canister", label: "Canister", required: true }, { key: "cane", label: "Cane", required: true }, { key: "position", label: "Position", required: true }]} />}
    </Panel>
  );
}

/** The embryo's bank record on its own page (FR3.16–FR3.20), for any role that reads embryos. */
export function EmbryoBankSummary({ embryoId, canOpenBank }: { embryoId: number; canOpenBank: boolean }) {
  const record = useApiQuery<BankRecord>(`bank:record:${embryoId}`, (signal) => api.get<BankRecord>(`/embryos/${embryoId}/bank`, { signal }).then((r) => r.data));
  const r = record.data;
  return (
    <Panel title="Embryo bank" description="Where the embryo is kept, how it was frozen, whose it is, its moves and its thaw."
      actions={canOpenBank && r?.status === "Frozen" ? <Link to={`/embryos/bank?embryo=${embryoId}`} className="text-sm font-medium underline underline-offset-4">Open in the embryo bank</Link> : undefined}>
      {record.error ? <p role="alert" className="text-sm text-[#9d3730]">{record.error}</p> : !r ? <LoadingSkeleton rows={3} label="Loading the bank record" /> : (
        <DetailList
          columns={3}
          items={[
            { label: "Place", value: r.location },
            { label: "Freezing", value: r.freezing },
            { label: "Owner", value: r.owner },
            { label: "Storage ends", value: <StorageEnd day={r.storage_end_date} /> },
            { label: "Moves", value: r.moves.length ? r.moves.map((m) => `${fmtDate(m.moved_on)}: ${m.to_location}`).join("; ") : "None recorded" },
            // An imported frozen embryo was thawed for its transfer with no thaw record: say "none recorded", not "not thawed".
            { label: "Thaw", value: r.thaw ? `${fmtDate(r.thaw.thawed_at)}: ${r.thaw.survived ? "survived" : "did not survive"}` : "No thaw recorded" },
          ]}
        />
      )}
    </Panel>
  );
}
