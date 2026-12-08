import { confirmAction } from "@/lib/confirmAction";
import { SortedSexSelect } from "@/components/common/SortedSexSelect";
import { useMemo, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { AlertTriangle, CheckCircle2, ClipboardList, FileText, Hourglass, Pencil, Plus } from "lucide-react";
import api, { fetchAllPages } from "@/lib/api";
import { useAuth } from "@/contexts/auth";
import { getPermissions, normalizeRole } from "@/lib/roleRoutes";
import { invalidateQueries, useApiQuery } from "@/lib/useApiQuery";
import { useUnsavedWork } from "@/lib/unsavedWork";
import { useAllClients, useAllDonors, useAllSires } from "@/lib/resources";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { saveBase64File, type Base64File } from "@/lib/download";
import { DataTable, type Column } from "@/components/common/DataTable";
import { EmbryoLink, EntityLink, FarmClientLink } from "@/components/common/EntityLink";
import { Field } from "@/components/common/FormField";
import { MetricCard } from "@/components/common/MetricCard";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { StatusBadge, type Tone } from "@/components/common/StatusBadge";
import { ErrorState, LoadingSkeleton } from "@/components/common/states";
import Working from "@/components/common/Working";

/**
 * Client orders (SRS FR2.53–FR2.58, §3.12.9; DEC-107 step 7, DEC-108). What each client ordered and how far each order
 * has got, counted by the server from the linked transfers and inseminations only. "Delivered" is counted only under a
 * definition the order records (first check, second check, or days after); without one the screen says "Not counted"
 * and why. The figures written in the order sheets are shown beside the counts, never added to them. Staff read;
 * administrators write, link records and read the terms.
 */

type State = "delivered" | "pregnant" | "awaiting" | "failed" | "lost" | "lost_to_follow_up";
type OrderStatus = "New" | "In progress" | "Completed" | "Cancelled";

interface Counts {
  linked: number;
  delivered: number | null;
  delivered_then_lost: number | null;
  pregnant: number;
  awaiting: number;
  failed: number;
  lost: number;
  lost_to_follow_up: number;
  pregnant_at_first_check: number;
  pregnant_at_second_check: number;
  ever_pregnant: number;
}
interface Difference { where: string; figure: string; reported: number; computed: number | null }
interface LinkedRecord {
  kind: "transfer" | "insemination";
  record_id: number;
  label: string;
  date: string | null;
  state: State;
  detail: string;
  delivered_then_lost: boolean;
}
interface StoredEmbryo {
  embryo_id: number;
  order_line_id: number | null;
  stage: number | null;
  grade: number | null;
  freezing_date: string | null;
  storage_end_date: string | null;
  past_storage_end: boolean;
  location: string | null;
}
interface Definition {
  definition: string | null;
  definition_missing: string | null;
  ordered: number | null;
  still_to_deliver: number | null;
}
interface OrderFields {
  order_id: number;
  code: string | null;
  client_id: number;
  client_name: string | null;
  order_date: string | null;
  pregnancies_ordered: number | null;
  delivered_definition: string | null;
  delivered_basis: "First check" | "Second check" | "Days after" | null;
  delivered_min_days: number | null;
  /** SRS FR3.18 (migration 047): years the client's embryos are stored, from the order's terms. */
  storage_years?: number | null;
  donor_supplied_by: string | null;
  semen_supplied_by: string | null;
  recipients_supplied_by: string | null;
  status: OrderStatus;
  status_recorded: string | null;
  cancel_reason: string | null;
  terms_recorded: string | null;
  reported_first_check: number | null;
  reported_second_check: number | null;
  reported_remaining: number | null;
  notes: string | null;
  source_reference: string | null;
  line_count: number;
  version: number;
}
interface OrderSummary extends OrderFields {
  progress: Counts & Definition & { embryos_in_storage: number; differences: number };
}
interface OrderLine {
  line_id: number;
  line_number: number | null;
  line_type_recorded: string | null;
  purpose: "Embryo transfer" | "Insemination" | null;
  donor_id: number | null;
  donor_tag: string | null;
  dam_recorded: string | null;
  sire_id: number | null;
  sire_name: string | null;
  sire_recorded: string | null;
  semen_type: string | null;
  /** SRS FR2.54, DR-7 (migration 047): Female or Male for sexed semen, Not sorted for conventional. */
  sorted_sex?: string | null;
  quantity: number | null;
  status_recorded: string | null;
  reported_pregnancies: number | null;
  reported_aborted: number | null;
  reported_pending: number | null;
  reported_embryos_in_stock: number | null;
  et_date_recorded: string | null;
  recipient_tag_recorded: string | null;
  notes: string | null;
  source_reference: string | null;
  version: number;
  progress: Counts;
  records: LinkedRecord[];
  embryos_in_storage: number;
  differences: Difference[];
}
interface OrderDetail extends OrderFields {
  progress: Counts & Definition & { embryos_in_storage: StoredEmbryo[]; differences: Difference[] };
  lines: OrderLine[];
}

const STATE_TEXT: Record<State, [string, Tone]> = {
  delivered: ["Delivered", "positive"],
  pregnant: ["Pregnant, not counted", "info"],
  awaiting: ["Awaiting a check", "pending"],
  failed: ["Not pregnant at the first check", "negative"],
  lost: ["Lost", "danger"],
  lost_to_follow_up: ["Lost to follow-up", "warning"],
};
const STATUS_TONE: Record<OrderStatus, Tone> = { New: "neutral", "In progress": "info", Completed: "positive", Cancelled: "warning" };
const SUPPLIERS = ["Client", "Programme"] as const;
const NEW_CLIENT = "new";
const control = "h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const button = "inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03] disabled:opacity-50";
const small = "rounded-lg px-2.5 py-1 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]";

const orderName = (o: Pick<OrderFields, "code" | "order_id">) => o.code ?? `Order ${o.order_id}`;
const lineName = (l: Pick<OrderLine, "line_number" | "line_id">) => (l.line_number != null ? `Line ${l.line_number}` : `Line record ${l.line_id}`);
const pairing = (l: OrderLine) =>
  [l.donor_tag ? `Donor ${l.donor_tag}` : l.dam_recorded, l.sire_name ? `Sire ${l.sire_name}` : l.sire_recorded].filter(Boolean).join(" × ") || null;

function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string };
    if (first?.msg) return first.msg.replace(/^Value error, /, "");
  }
  return err instanceof Error ? err.message : "The request failed";
}

function useIsAdmin() {
  const { user } = useAuth();
  return normalizeRole(user?.role) === "admin";
}

/** Delivered, or "Not counted" with the reason, never a zero the records do not give. */
function Delivered({ p }: { p: Counts & Definition }) {
  if (p.delivered == null) return <span title={p.definition_missing ?? undefined} className="text-[#3F4758]">Not counted</span>;
  return <>{p.delivered}</>;
}

// ── The list ─────────────────────────────────────────────────────────────────────────────────────────────────────────

const listColumns: Column<OrderSummary>[] = [
  { key: "order", header: "Order", value: (o) => orderName(o), cell: (o) => <EntityLink to={paths.order(o.order_id)}>{orderName(o)}</EntityLink> },
  { key: "client", header: "Client", value: (o) => o.client_name, cell: (o) => <FarmClientLink to={paths.client(o.client_id)}>{o.client_name ?? `Client ${o.client_id}`}</FarmClientLink> },
  { key: "date", header: "Ordered on", value: (o) => o.order_date, cell: (o) => fmtDate(o.order_date) },
  { key: "status", header: "Status", value: (o) => o.status, cell: (o) => <StatusBadge tone={STATUS_TONE[o.status]}>{o.status}</StatusBadge> },
  { key: "ordered", header: "Ordered", headerTitle: "Pregnancies ordered", align: "right", value: (o) => o.pregnancies_ordered },
  {
    key: "delivered", header: "Delivered", align: "right", headerTitle: "Under the order's own definition; not counted where none is recorded",
    value: (o) => o.progress.delivered, cell: (o) => <Delivered p={o.progress} />,
  },
  // "Still to deliver" and "Awaiting a check" are shown on the order's own page only (CHANGES_WANTED #29, DEC-167).
  { key: "linked", header: "Linked records", align: "right", headerTitle: "Transfers and inseminations linked to the order's lines", value: (o) => o.progress.linked },
  { key: "lines", header: "Lines", align: "right", value: (o) => o.line_count, hidden: true },
  { key: "differences", header: "Differences", headerTitle: "Figures in the order sheets that the linked records do not give", align: "right", value: (o) => o.progress.differences },
  { key: "definition", header: "Counts as delivered", value: (o) => o.progress.definition ?? "Not recorded", hidden: true },
];

export function OrdersPage() {
  const admin = useIsAdmin();
  const navigate = useNavigate();
  const q = useApiQuery<OrderSummary[]>("orders:list", (signal) => fetchAllPages<OrderSummary>("/orders/", {}, 100, 50, signal));
  const [creating, setCreating] = useState(false);
  const orders = q.data;
  const loading = q.loading && !orders;
  const count = (s: OrderStatus) => orders?.filter((o) => o.status === s).length;
  const defined = orders?.filter((o) => o.progress.definition).length;

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Farm operations"
        title="Client Orders"
        description="What each client ordered and how far each order has got, counted from the transfers and inseminations linked to its lines. A pregnancy counts as delivered only under the order's own definition; the figures written in the order sheets are shown beside the counts, never added to them."
        actions={admin && !creating ? <button type="button" className={button} onClick={() => setCreating(true)}><Plus className="h-3.5 w-3.5" aria-hidden /> New order</button> : undefined}
      />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Orders" value={orders?.length} loading={loading} icon={ClipboardList} />
        <MetricCard label="In progress" value={count("In progress")} loading={loading} icon={Hourglass} detail={orders ? `${count("New")} new` : undefined} />
        <MetricCard label="Completed" value={count("Completed")} loading={loading} icon={CheckCircle2} detail={orders ? `${count("Cancelled")} cancelled` : undefined} />
        <MetricCard
          label="With a definition of delivered"
          value={defined}
          loading={loading}
          icon={AlertTriangle}
          detail={orders ? `of ${orders.length}; the others count no delivered pregnancy` : undefined}
        />
      </div>
      {creating && (
        <Panel title="New order" description="An order starts New; it is In progress once a line is added.">
          <OrderForm
            onCancel={() => setCreating(false)}
            onSaved={(o) => { invalidateQueries("orders:"); navigate(paths.order(o.order_id)); }}
          />
        </Panel>
      )}
      <Panel title="Orders">
        <DataTable
          caption="Client orders"
          rows={loading ? undefined : orders}
          columns={listColumns}
          rowKey={(o) => o.order_id}
          rowHref={(o) => paths.order(o.order_id)}
          loading={loading}
          error={q.error}
          onRetry={q.reload}
          exportName="ovulite-client-orders"
          initialSort={{ key: "date", dir: "desc" }}
          emptyTitle="No orders recorded"
        />
      </Panel>
    </div>
  );
}

// ── The order form (administrators) ──────────────────────────────────────────────────────────────────────────────────

function OrderForm({ order, onSaved, onCancel }: { order?: OrderFields; onSaved: (o: OrderFields) => void; onCancel: () => void }) {
  const clients = useAllClients();
  const [opened] = useState({
    client_id: order ? String(order.client_id) : "",
    code: order?.code ?? "",
    order_date: order?.order_date ?? "",
    pregnancies_ordered: order?.pregnancies_ordered != null ? String(order.pregnancies_ordered) : "",
    delivered_basis: order?.delivered_basis ?? "",
    delivered_min_days: order?.delivered_min_days != null ? String(order.delivered_min_days) : "",
    delivered_definition: order?.delivered_definition ?? "",
    donor_supplied_by: order?.donor_supplied_by ?? "",
    semen_supplied_by: order?.semen_supplied_by ?? "",
    recipients_supplied_by: order?.recipients_supplied_by ?? "",
    terms_recorded: order?.terms_recorded ?? "",
    notes: order?.notes ?? "",
    storage_years: order?.storage_years != null ? String(order.storage_years) : "",
  });
  const [v, setV] = useState(opened);
  // SRS USE-12: asked about before leaving or cancelling, and kept as a draft until saved.
  const unsavedWork = useUnsavedWork({ form: order ? `order-edit-${order.order_id}` : "order-new", values: v, initial: opened,
    onRestore: setV });
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  // "+ New client…" (owner, 9 December): a client not yet registered is named here and made when the order is saved.
  const [newClient, setNewClient] = useState("");
  const [made, setMade] = useState<{ client_id: number; name: string } | null>(null);
  const known = [...(clients.data ?? []), ...(made && !(clients.data ?? []).some((c) => c.client_id === made.client_id) ? [made] : [])];
  const sameName = newClient.trim() ? known.find((c) => c.name.trim().toLowerCase() === newClient.trim().toLowerCase()) : undefined;
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV((s) => ({ ...s, [k]: e.target.value }));
  const text = (s: string) => (s.trim() ? s.trim() : null);
  const num = (s: string) => (s.trim() ? Number(s) : null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    const body: Record<string, unknown> = {
      code: text(v.code), order_date: text(v.order_date), pregnancies_ordered: num(v.pregnancies_ordered),
      delivered_basis: v.delivered_basis || null, delivered_min_days: v.delivered_basis === "Days after" ? num(v.delivered_min_days) : null,
      delivered_definition: text(v.delivered_definition), donor_supplied_by: v.donor_supplied_by || null,
      semen_supplied_by: v.semen_supplied_by || null, recipients_supplied_by: v.recipients_supplied_by || null,
      terms_recorded: text(v.terms_recorded), notes: text(v.notes), storage_years: num(v.storage_years),
    };
    try {
      let clientId = Number(v.client_id);
      if (!order && v.client_id === NEW_CLIENT) {
        const { data } = await api.post<{ client_id: number; name: string }>("/clients/", { name: newClient.trim() });
        setMade(data);
        setV((s) => ({ ...s, client_id: String(data.client_id) }));
        setNewClient("");
        clientId = data.client_id;
      }
      const saved = order
        ? await api.put<OrderFields>(`/orders/${order.order_id}`, body, { params: { version: order.version } })
        : await api.post<OrderFields>("/orders/", { ...body, client_id: clientId });
      unsavedWork.saved();
      onSaved(saved.data);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  const supplier = (k: "donor_supplied_by" | "semen_supplied_by" | "recipients_supplied_by", label: string) => (
    <Field label={label}>
      <select className={control} value={v[k]} onChange={set(k)}>
        <option value="">Not recorded</option>
        {SUPPLIERS.map((s) => <option key={s} value={s}>{s === "Programme" ? "The programme" : "The client"}</option>)}
      </select>
    </Field>
  );

  return (
    <form onSubmit={submit} className="space-y-4" aria-label={order ? "Edit order" : "New order"}>
      {unsavedWork.banner}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {!order && (
          <Field label="Client" required>
            <select id="order_client" className={control} value={v.client_id} onChange={set("client_id")} required>
              <option value="">Choose the client</option>
              {known.map((c) => <option key={c.client_id} value={c.client_id}>{c.name}</option>)}
              <option value={NEW_CLIENT}>+ New client…</option>
            </select>
          </Field>
        )}
        {!order && v.client_id === NEW_CLIENT && (
          <Field label="New client's name" required>
            <input id="order_new_client" className={control} value={newClient} onChange={(e) => setNewClient(e.target.value)} maxLength={200} required />
            {sameName && <span className="mt-1 block text-xs text-[#7a5a12]">A client named {sameName.name} is already registered: choose it from the list if it is the same client.</span>}
          </Field>
        )}
        <Field label="Order code"><input id="order_code" className={control} value={v.code} onChange={set("code")} maxLength={50} /></Field>
        <Field label="Ordered on"><input type="date" className={control} value={v.order_date} onChange={set("order_date")} /></Field>
        <Field label="Pregnancies ordered"><input id="order_ordered" type="number" min={0} className={control} value={v.pregnancies_ordered} onChange={set("pregnancies_ordered")} /></Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Counts as delivered" hint="How the records decide a delivered pregnancy. Without it, none is counted.">
          <select id="order_basis" className={control} value={v.delivered_basis} onChange={set("delivered_basis")}>
            <option value="">Not recorded</option>
            <option value="First check">Pregnant at the first check</option>
            <option value="Second check">Pregnant at the second check</option>
            <option value="Days after">Pregnant at a check some days after</option>
          </select>
        </Field>
        {v.delivered_basis === "Days after" && (
          <Field label="Days after the transfer or insemination" required unit="days">
            <input id="order_min_days" type="number" min={1} max={300} className={control} value={v.delivered_min_days} onChange={set("delivered_min_days")} required />
          </Field>
        )}
        <Field label="As the order words it" hint={'For example "3 months of gestation"'}>
          <input className={control} value={v.delivered_definition} onChange={set("delivered_definition")} maxLength={500} />
        </Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        {supplier("donor_supplied_by", "Donor supplied by")}
        {supplier("semen_supplied_by", "Semen supplied by")}
        {supplier("recipients_supplied_by", "Recipients supplied by")}
      </div>
      {/* SRS FR3.18: the storage period the terms give, as a number the bank uses (the terms are free text). */}
      <Field label="Embryo storage, years" hint="From the terms; empty means the default of 2 years for this client's frozen embryos">
        <input id="order_storage_years" type="number" min={1} max={30} className={control} value={v.storage_years} onChange={set("storage_years")} />
      </Field>
      <Field label="Terms as written" hint="With any prices. Shown to administrators only.">
        <textarea className={`${control} h-20 py-2`} value={v.terms_recorded} onChange={set("terms_recorded")} maxLength={20000} />
      </Field>
      <Field label="Notes"><textarea className={`${control} h-16 py-2`} value={v.notes} onChange={set("notes")} maxLength={5000} /></Field>
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      <div className="flex gap-2">
        <button type="submit" className={button} disabled={saving}>{saving ? "Saving…" : order ? "Save the order" : "Record the order"}</button>
        <button type="button" className={button} onClick={() => { if (unsavedWork.cancel()) onCancel(); }}>Cancel</button>
      </div>
    </form>
  );
}

// ── One order ────────────────────────────────────────────────────────────────────────────────────────────────────────

export function OrderDetailPage() {
  const { orderId } = useParams();
  const [search, setSearch] = useSearchParams();
  const admin = useIsAdmin();
  const { user } = useAuth();
  const seesInseminations = getPermissions(user?.role).canEnterETData || getPermissions(user?.role).canViewAnalytics;
  const id = orderId && /^\d+$/.test(orderId) ? Number(orderId) : null;
  const q = useApiQuery<OrderDetail>(id != null ? `orders:${id}` : null, (signal) => api.get<OrderDetail>(`/orders/${id}`, { signal }).then((r) => r.data));
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const o = q.data;
  const selectedLine = useMemo(() => {
    const lineId = Number(search.get("line"));
    return o?.lines.find((l) => l.line_id === lineId) ?? null;
  }, [o, search]);

  if (id == null) return <ErrorState message="No such order." />;
  if (q.error && !o) return <ErrorState message={q.error} onRetry={q.reload} />;
  if (!o) return <div className="dash-card"><LoadingSkeleton rows={10} label="Loading order" /></div>;

  const open = o.status === "New" || o.status === "In progress";
  const p = o.progress;
  const refresh = () => { invalidateQueries("orders:"); q.reload(); };

  /** Every write answers with the order as it now stands; its errors (and the server's reasons) show above. */
  async function act(run: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await run();
      refresh();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  }
  const setStatus = (status: OrderStatus, extra: Record<string, unknown> = {}) =>
    act(() => api.put(`/orders/${o.order_id}`, { status, ...extra }, { params: { version: o.version } }));
  const cancel = () => {
    const reason = window.prompt("Why is the order cancelled? Cancelling is final.");
    if (reason && reason.trim().length >= 3) void setStatus("Cancelled", { cancel_reason: reason.trim() });
  };

  const lineColumns: Column<OrderLine>[] = [
    { key: "line", header: "Line", value: (l) => l.line_number, cell: (l) => <Link className="font-medium underline-offset-4 hover:underline" to={`${paths.order(o.order_id)}?line=${l.line_id}`}>{lineName(l)}</Link> },
    // The sheets repeat a line number (one row per pairing, another per ordered pregnancy); their type tells them apart.
    { key: "type", header: "Type in the sheet", value: (l) => l.line_type_recorded },
    { key: "purpose", header: "For", value: (l) => l.purpose },
    { key: "pairing", header: "Pairing", value: (l) => pairing(l) },
    { key: "semen", header: "Semen", value: (l) => [l.semen_type, l.sorted_sex].filter(Boolean).join(", ") },
    { key: "quantity", header: "Quantity", align: "right", value: (l) => l.quantity },
    { key: "linked", header: "Linked", align: "right", value: (l) => l.progress.linked },
    { key: "delivered", header: p.delivered == null ? "Pregnant (not counted)" : "Delivered", align: "right", value: (l) => (p.delivered == null ? l.progress.pregnant : l.progress.delivered) },
    { key: "awaiting", header: "Awaiting", align: "right", value: (l) => l.progress.awaiting },
    { key: "reported", header: "Sheet: pregnancies", headerTitle: "As written in the order sheet; not added to the counts", align: "right", value: (l) => l.reported_pregnancies },
    { key: "differences", header: "Differences", align: "right", value: (l) => l.differences.length },
    { key: "status_recorded", header: "Sheet: status", value: (l) => l.status_recorded, hidden: true },
    { key: "recipient", header: "Sheet: recipient", value: (l) => l.recipient_tag_recorded, hidden: true },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Client order"
        title={orderName(o)}
        description={<>
          <FarmClientLink to={paths.client(o.client_id)}>{o.client_name ?? `Client ${o.client_id}`}</FarmClientLink>
          {o.order_date ? ` · ordered on ${fmtDate(o.order_date)}` : " · order date not recorded"}
          {o.cancel_reason ? ` · cancelled: ${o.cancel_reason}` : ""}
        </>}
        actions={<>
          <StatusBadge tone={STATUS_TONE[o.status]}>{o.status}</StatusBadge>
          {admin && !editing && o.status !== "Cancelled" && (
            <button type="button" className={button} onClick={() => setEditing(true)}><Pencil className="h-3.5 w-3.5" aria-hidden /> Edit order</button>
          )}
          {admin && o.status === "New" && <button type="button" className={button} disabled={busy} onClick={() => void setStatus("In progress")}>Mark in progress</button>}
          {admin && o.status === "In progress" && <button type="button" className={button} disabled={busy} onClick={() => void setStatus("Completed")}>Mark completed</button>}
          {admin && o.status === "Completed" && (
            <button type="button" className={button} disabled={busy} title="A correction: you are asked why" onClick={() => void setStatus("In progress")}>Reopen</button>
          )}
          {admin && open && <button type="button" className={button} disabled={busy} onClick={cancel}>Cancel order</button>}
          {admin && <ClientReportButtons path={`/reports/order/${o.order_id}`} />}
        </>}
      />
      {error && <p role="alert" className="dash-card border-l-4 border-[#9d3730] text-sm text-[#9d3730]">{error}</p>}

      {editing && (
        <Panel title="Edit order">
          <OrderForm order={o} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); refresh(); }} />
        </Panel>
      )}

      {p.definition_missing ? (
        <div className="dash-card flex gap-2 border-l-4 border-[#7a5a12] text-sm" role="note" aria-label="Definition of delivered">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#7a5a12]" aria-hidden />
          <p>{p.definition_missing}{o.delivered_definition ? ` The order words it as "${o.delivered_definition}".` : ""}</p>
        </div>
      ) : (
        <p className="text-sm text-[#3F4758]" aria-label="Definition of delivered">
          <span className="font-semibold text-[var(--foreground)]">Counts as delivered:</span> {p.definition}.
        </p>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Order progress">
        <MetricCard label="Pregnancies ordered" value={o.pregnancies_ordered ?? "Not recorded"} />
        <MetricCard label="Delivered" value={<Delivered p={p} />} detail={p.delivered_then_lost ? `${p.delivered_then_lost} later lost; the terms decide a replacement` : p.delivered == null && p.pregnant ? `${p.pregnant} pregnant, not counted` : undefined} />
        <MetricCard label="Still to deliver" value={p.still_to_deliver ?? "Not counted"} />
        <MetricCard label="Awaiting a check" value={p.awaiting} detail={`of ${p.linked} linked transfers and inseminations`} />
        <MetricCard label="Not pregnant at the first check" value={p.failed} />
        <MetricCard label="Lost" value={p.lost} detail="Pregnant, then a loss or a later open result" />
        <MetricCard label="Lost to follow-up" value={p.lost_to_follow_up} />
        <MetricCard label="Embryos in storage" value={p.embryos_in_storage.length} detail={p.embryos_in_storage.some((e) => e.past_storage_end) ? "Some are past their storage end date" : undefined} />
      </div>

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title="The order">
          <DetailList
            items={[
              { label: "Donor supplied by", value: o.donor_supplied_by },
              { label: "Semen supplied by", value: o.semen_supplied_by },
              { label: "Recipients supplied by", value: o.recipients_supplied_by },
              { label: "Status in the order sheet", value: o.status_recorded },
              { label: "Notes", value: o.notes },
              { label: "Source", value: o.source_reference },
            ]}
          />
          {admin && (
            <div className="mt-4" aria-label="Terms">
              <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#3F4758]">Terms as written · administrators only</p>
              <p className="mt-0.5 whitespace-pre-line text-sm">{o.terms_recorded ?? "Not recorded"}</p>
            </div>
          )}
        </Panel>
        <Panel
          title="The order sheets' figures"
          description="As written in the order sheets, shown beside what the linked records give and never added to the counts. A difference often means a transfer the sheet counts is not linked to the order yet."
        >
          <DetailList
            columns={3}
            items={[
              { label: "Pregnant at the first check", value: o.reported_first_check, hint: `The records give ${p.pregnant_at_first_check}` },
              { label: "Pregnant at the second check", value: o.reported_second_check, hint: `The records give ${p.pregnant_at_second_check}` },
              { label: "Remaining", value: o.reported_remaining },
            ]}
          />
          <div className="mt-4">
            <Differences rows={p.differences} caption={`Differences for ${orderName(o)}`} />
          </div>
        </Panel>
      </div>

      <Panel
        title={`Lines (${o.lines.length})`}
        description="The pairings or single pregnancies ordered. Open a line to see the records that serve it."
        actions={admin && open ? <AddLine orderId={o.order_id} onDone={refresh} onError={setError} /> : undefined}
      >
        <DataTable
          caption={`Lines of ${orderName(o)}`}
          rows={o.lines}
          columns={lineColumns}
          rowKey={(l) => l.line_id}
          rowHref={(l) => `${paths.order(o.order_id)}?line=${l.line_id}`}
          exportName={`ovulite-order-${o.order_id}-lines`}
          initialSort={{ key: "line", dir: "asc" }}
          emptyTitle="No lines yet"
          emptyDescription={admin && open ? "Add the first pairing; the order is then In progress." : undefined}
        />
      </Panel>

      {selectedLine && (
        <LinePanel
          key={selectedLine.line_id}
          line={selectedLine}
          order={o}
          admin={admin}
          seesInseminations={seesInseminations}
          onClose={() => setSearch({})}
          onChanged={refresh}
          onError={setError}
        />
      )}

      <Panel title="Embryos in storage" description="The client's frozen embryos: owned by the client or produced for one of this order's lines.">
        <DataTable
          caption={`Embryos in storage for ${orderName(o)}`}
          rows={p.embryos_in_storage}
          columns={embryoColumns(o.lines)}
          rowKey={(e) => e.embryo_id}
          rowHref={(e) => paths.embryo(e.embryo_id)}
          exportName={`ovulite-order-${o.order_id}-embryos`}
          initialSort={{ key: "ends", dir: "asc" }}
          emptyTitle="No frozen embryos recorded for this client"
        />
      </Panel>
    </div>
  );
}

/** A compact table: a handful of rows needs no search or export, and must fit a half-width panel. */
function Differences({ rows, caption }: { rows: Difference[]; caption: string }) {
  if (rows.length === 0) return <p className="text-sm text-[#3F4758]">The sheets' figures agree with the records.</p>;
  return (
    <table className="w-full text-sm" aria-label={caption}>
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr className="text-left text-[11px] font-semibold uppercase tracking-[0.08em] text-[#3F4758]">
          <th className="py-1 pr-2 font-semibold">Where</th>
          <th className="py-1 pr-2 font-semibold">Figure</th>
          <th className="py-1 pr-2 text-right font-semibold">Sheet</th>
          <th className="py-1 text-right font-semibold">Records</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((d) => (
          <tr key={`${d.where}-${d.figure}`} className="border-t border-black/5">
            <td className="py-1.5 pr-2">{d.where}</td>
            <td className="py-1.5 pr-2">{d.figure}</td>
            <td className="py-1.5 pr-2 text-right tabular-nums">{d.reported}</td>
            <td className="py-1.5 text-right tabular-nums">
              {d.computed == null ? <span className="text-[#3F4758]" title="The order records no definition of delivered">Not counted</span> : d.computed}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const embryoColumns = (lines: OrderLine[]): Column<StoredEmbryo>[] => [
  { key: "embryo", header: "Embryo", value: (e) => e.embryo_id, cell: (e) => <EmbryoLink id={e.embryo_id}>#{e.embryo_id}</EmbryoLink> },
  { key: "line", header: "Line", value: (e) => { const l = lines.find((x) => x.line_id === e.order_line_id); return l ? lineName(l) : null; } },
  { key: "stage", header: "Stage", align: "right", value: (e) => e.stage },
  { key: "grade", header: "Grade", align: "right", value: (e) => e.grade },
  { key: "frozen", header: "Frozen on", value: (e) => e.freezing_date, cell: (e) => fmtDate(e.freezing_date) },
  {
    key: "ends", header: "Storage ends", value: (e) => e.storage_end_date,
    cell: (e) => (e.storage_end_date ? <>{fmtDate(e.storage_end_date)} {e.past_storage_end && <StatusBadge tone="warning">Past</StatusBadge>}</> : null),
  },
  { key: "location", header: "Where", value: (e) => e.location },
];

// ── Lines (administrators add, change, link) ─────────────────────────────────────────────────────────────────────────

function AddLine({ orderId, onDone, onError }: { orderId: number; onDone: () => void; onError: (m: string) => void }) {
  const [purpose, setPurpose] = useState("");
  const add = async () => {
    try {
      await api.post(`/orders/${orderId}/lines`, { purpose: purpose || null });
      onDone();
    } catch (err) {
      onError(errorText(err));
    }
  };
  return (
    <div className="flex items-center gap-2">
      <select aria-label="The new line is for" className={`${control} w-44`} value={purpose} onChange={(e) => setPurpose(e.target.value)}>
        <option value="">For either</option>
        <option value="Embryo transfer">Embryo transfer</option>
        <option value="Insemination">Insemination</option>
      </select>
      <button type="button" className={button} onClick={() => void add()}><Plus className="h-3.5 w-3.5" aria-hidden /> Add a line</button>
    </div>
  );
}

function LinePanel({ line, order, admin, seesInseminations, onClose, onChanged, onError }: {
  line: OrderLine; order: OrderDetail; admin: boolean; seesInseminations: boolean;
  onClose: () => void; onChanged: () => void; onError: (m: string) => void;
}) {
  const open = order.status === "New" || order.status === "In progress";
  const [editing, setEditing] = useState(false);
  const run = async (call: () => Promise<unknown>) => {
    try {
      await call();
      onChanged();
    } catch (err) {
      onError(errorText(err));
    }
  };
  const recordHref = (r: LinkedRecord) =>
    r.kind === "transfer" ? paths.transfer(r.record_id) : seesInseminations ? `/insemination/${r.record_id}` : null;

  return (
    <Panel
      title={`${lineName(line)}${line.purpose ? ` · ${line.purpose}` : ""}`}
      description={pairing(line) ?? "No pairing recorded"}
      actions={<>
        {admin && order.status !== "Cancelled" && !editing && <button type="button" className={small} onClick={() => setEditing(true)}>Edit line</button>}
        {admin && open && !line.source_reference && line.progress.linked === 0 && (
          <button type="button" className={small} onClick={() => confirmAction("Remove this order line? Only a line you added can be removed.") && void run(async () => { await api.delete(`/orders/lines/${line.line_id}`); onClose(); })}>Remove line</button>
        )}
        <button type="button" className={small} onClick={onClose}>Close</button>
      </>}
    >
      <div aria-label={`Line ${line.line_number ?? line.line_id}`} className="space-y-4">
        {editing && <LineForm line={line} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); onChanged(); }} onError={onError} />}
        <DetailList
          columns={3}
          items={[
            { label: "Semen", value: [line.semen_type, line.sorted_sex].filter(Boolean).join(", ") || null },
            { label: "Quantity", value: line.quantity },
            { label: "Type in the sheet", value: line.line_type_recorded },
            { label: "Sheet: pregnancies", value: line.reported_pregnancies },
            { label: "Sheet: aborted", value: line.reported_aborted },
            { label: "Sheet: pending", value: line.reported_pending },
            { label: "Sheet: embryos in stock", value: line.reported_embryos_in_stock },
            { label: "Sheet: ET date, recipient", value: [fmtDate(line.et_date_recorded), line.recipient_tag_recorded].filter((x) => x && x !== "—").join(", ") || null },
            { label: "Notes", value: line.notes },
          ]}
        />
        <div>
          <h3 className="text-sm font-semibold">Records serving this line ({line.records.length})</h3>
          {line.records.length === 0 ? (
            <p className="mt-1 text-sm text-[#3F4758]">No transfer or insemination is linked to this line.</p>
          ) : (
            <ul className="mt-2 space-y-2" aria-label="Records serving this line">
              {line.records.map((r) => {
                const [text, tone] = STATE_TEXT[r.state];
                return (
                  <li key={`${r.kind}-${r.record_id}`} className="flex flex-wrap items-center gap-2 text-sm" data-state={r.state}>
                    <EntityLink to={recordHref(r)}>{r.label}</EntityLink>
                    <span className="text-[#3F4758]">{fmtDate(r.date)}</span>
                    <StatusBadge tone={tone}>{text}</StatusBadge>
                    <span className="text-[#3F4758]">{r.detail}</span>
                    {admin && open && (
                      <button type="button" className={small} onClick={() => confirmAction("Unlink this record from the order line? The record itself stays.") && void run(() => api.delete(`/orders/lines/${line.line_id}/${r.kind === "transfer" ? "transfers" : "inseminations"}/${r.record_id}`))}>
                        Unlink
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
        {line.differences.length > 0 && <Differences rows={line.differences} caption={`Differences for ${lineName(line)}`} />}
        {admin && open && (
          <div className="grid gap-4 lg:grid-cols-2">
            {line.purpose !== "Insemination" && <LinkTransfer lineId={line.line_id} onLinked={onChanged} onError={onError} />}
            {line.purpose !== "Embryo transfer" && <LinkInsemination lineId={line.line_id} onLinked={onChanged} onError={onError} />}
          </div>
        )}
      </div>
    </Panel>
  );
}

function LineForm({ line, onSaved, onCancel, onError }: { line: OrderLine; onSaved: () => void; onCancel: () => void; onError: (m: string) => void }) {
  const donors = useAllDonors();
  const sires = useAllSires();
  const [opened] = useState({
    purpose: line.purpose ?? "", donor_id: line.donor_id != null ? String(line.donor_id) : "",
    sire_id: line.sire_id != null ? String(line.sire_id) : "", semen_type: line.semen_type ?? "",
    sorted_sex: line.sorted_sex ?? "",
    quantity: line.quantity != null ? String(line.quantity) : "", notes: line.notes ?? "",
  });
  const [v, setV] = useState(opened);
  // SRS USE-12: asked about before leaving or cancelling, and kept as a draft until saved.
  const unsavedWork = useUnsavedWork({ form: `order-line-edit-${line.line_id}`, values: v, initial: opened, onRestore: setV });
  const set = (k: keyof typeof v) => (e: { target: { value: string } }) => setV((s) => ({ ...s, [k]: e.target.value }));
  const save = async (e: FormEvent) => {
    e.preventDefault();
    try {
      await api.put(`/orders/lines/${line.line_id}`, {
        purpose: v.purpose || null, donor_id: v.donor_id ? Number(v.donor_id) : null, sire_id: v.sire_id ? Number(v.sire_id) : null,
        semen_type: v.semen_type || null, sorted_sex: v.sorted_sex || null,
        quantity: v.quantity ? Number(v.quantity) : null, notes: v.notes.trim() || null,
      }, { params: { version: line.version } });
      unsavedWork.saved();
      onSaved();
    } catch (err) {
      onError(errorText(err));
    }
  };
  return (
    <form onSubmit={save} className="grid gap-3 rounded-xl border border-[var(--border)] p-3 sm:grid-cols-3" aria-label="Edit line">
      {unsavedWork.banner && <div className="sm:col-span-3">{unsavedWork.banner}</div>}
      <Field label="For">
        <select className={control} value={v.purpose} onChange={set("purpose")}>
          <option value="">Either</option><option value="Embryo transfer">Embryo transfer</option><option value="Insemination">Insemination</option>
        </select>
      </Field>
      <Field label="Donor" hint={line.dam_recorded ? `The sheet wrote "${line.dam_recorded}"` : undefined}>
        <select className={control} value={v.donor_id} onChange={set("donor_id")}>
          <option value="">Not linked</option>
          {(donors.data ?? []).map((d) => <option key={d.donor_id} value={d.donor_id}>{d.tag_id}</option>)}
        </select>
      </Field>
      <Field label="Sire" hint={line.sire_recorded ? `The sheet wrote "${line.sire_recorded}"` : undefined}>
        <select className={control} value={v.sire_id} onChange={set("sire_id")}>
          <option value="">Not linked</option>
          {(sires.data ?? []).map((s) => <option key={s.sire_id} value={s.sire_id}>{s.name}</option>)}
        </select>
      </Field>
      <Field label="Semen">
        <select className={control} value={v.semen_type} onChange={(e) => setV((s) => ({ ...s, semen_type: e.target.value, sorted_sex: "" }))}>
          <option value="">Not recorded</option><option value="Conventional">Conventional</option><option value="Sexed">Sexed</option>
        </select>
      </Field>
      {/* SRS FR2.54, DR-7: the sex the semen was sorted to; offered for the semen type chosen. */}
      <Field label="Sorted sex">
        <SortedSexSelect id="line_sorted_sex" className={control} semenType={v.semen_type} value={v.sorted_sex}
          onChange={(value) => setV((s) => ({ ...s, sorted_sex: value }))} />
      </Field>
      <Field label="Quantity"><input type="number" min={0} className={control} value={v.quantity} onChange={set("quantity")} /></Field>
      <Field label="Notes"><input className={control} value={v.notes} onChange={set("notes")} maxLength={5000} /></Field>
      <div className="flex gap-2 sm:col-span-3">
        <button type="submit" className={button}>Save the line</button>
        <button type="button" className={button} onClick={() => { if (unsavedWork.cancel()) onCancel(); }}>Cancel</button>
      </div>
    </form>
  );
}

/** A one-box action (find, link): labelled like a field, without the form's "optional" marker. */
function ActionLabel({ label, hint, children }: { label: string; hint: string; children: ReactNode }) {
  return (
    <label className="block flex-1">
      <span className="text-sm font-medium text-[var(--foreground)]">{label}</span>
      <div className="mt-1">{children}</div>
      <span className="mt-1 block text-xs text-[#3F4758]">{hint}</span>
    </label>
  );
}

function LinkTransfer({ lineId, onLinked, onError }: { lineId: number; onLinked: () => void; onError: (m: string) => void }) {
  const [et, setEt] = useState("");
  const link = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const found = await api.get<{ items: { transfer_id: number }[] }>("/transfers/", { params: { et_number: et.trim() } });
      const transfer = found.data.items[0];
      if (!transfer) { onError(`No transfer has ET number ${et.trim()}.`); return; }
      await api.post(`/orders/lines/${lineId}/transfers`, { transfer_id: transfer.transfer_id });
      setEt("");
      onLinked();
    } catch (err) {
      onError(errorText(err));
    }
  };
  return (
    <form onSubmit={link} className="flex items-end gap-2" aria-label="Link a transfer">
      <ActionLabel label="Link a transfer" hint="It then counts toward this line only (FR2.55).">
        <input id="link_et" className={control} inputMode="numeric" placeholder="ET number" value={et} onChange={(e) => setEt(e.target.value)} required />
      </ActionLabel>
      <button type="submit" className={`${button} mb-5`}>Link</button>
    </form>
  );
}

interface CycleRow { cycle_id: number; code: string | null; animal_tag: string; insemination_date: string | null; decision: string }

function LinkInsemination({ lineId, onLinked, onError }: { lineId: number; onLinked: () => void; onError: (m: string) => void }) {
  const [tag, setTag] = useState("");
  const [found, setFound] = useState<CycleRow[] | null>(null);
  const find = async (e: FormEvent) => {
    e.preventDefault();
    try {
      const r = await api.get<{ items: CycleRow[] }>("/inseminations/", { params: { search: tag.trim() } });
      setFound(r.data.items.filter((c) => c.decision === "Inseminated"));
    } catch (err) {
      onError(errorText(err));
    }
  };
  const link = (cycleId: number) => api.post(`/orders/lines/${lineId}/inseminations`, { cycle_id: cycleId })
    .then(() => { setTag(""); onLinked(); }).catch((err: unknown) => onError(errorText(err)));
  return (
    <div aria-label="Link an insemination">
      <form onSubmit={find} className="flex items-end gap-2">
        <ActionLabel label="Link an insemination" hint="Find the cow's inseminations by her tag.">
          <input className={control} placeholder="Cow tag" value={tag} onChange={(e) => { setTag(e.target.value); setFound(null); }} required />
        </ActionLabel>
        <button type="submit" className={`${button} mb-5`}>Find</button>
      </form>
      {found && (found.length === 0 ? <p className="text-sm text-[#3F4758]">No insemination found for that tag.</p> : (
        <ul className="space-y-1 text-sm">
          {found.map((c) => (
            <li key={c.cycle_id} className="flex items-center gap-2">
              <span>{c.code ?? `Cycle ${c.cycle_id}`} · cow {c.animal_tag} · {fmtDate(c.insemination_date)}</span>
              <button type="button" className={small} onClick={() => void link(c.cycle_id)}>Link</button>
            </li>
          ))}
        </ul>
      ))}
    </div>
  );
}

/**
 * The client report (SRS FR10.14, DEC-107 step 8): the server builds it from the records, as PDF or CSV, for a client
 * (`/reports/client/:id`) or an order (`/reports/order/:id`). Administrators only. The file's name is the server's.
 */
export function ClientReportButtons({ path }: { path: string }) {
  const [busy, setBusy] = useState<"pdf" | "csv" | null>(null);
  const [note, setNote] = useState("");
  const get = async (format: "pdf" | "csv") => {
    setBusy(format);
    setNote("");
    try {
      // Asked for as JSON, not as the file: a download manager (Internet Download Manager on the demo laptop) takes a
      // PDF answer away from the page and leaves it a "Network Error". JSON reaches the page; the page saves the file.
      const { data } = await api.get<Base64File & { number: number }>(path, { params: { format, delivery: "json" } });
      const name = saveBase64File(data);
      // FR10.15: every report produced is kept; the client's page lists it.
      invalidateQueries("client-history:");
      setNote(`Downloaded ${name}; kept as report ${data.number}`);
    } catch (err) {
      setNote(errorText(err));
    } finally {
      setBusy(null);
    }
  };
  return (
    <span className="inline-flex flex-wrap items-center gap-2" aria-label="Client report">
      <button type="button" className={button} disabled={busy != null} onClick={() => void get("pdf")}>
        <FileText className="h-3.5 w-3.5" aria-hidden /> {busy === "pdf" ? "Preparing…" : "Client report (PDF)"}
      </button>
      <button type="button" className={button} disabled={busy != null} onClick={() => void get("csv")}>
        {busy === "csv" ? "Preparing…" : "Client report (CSV)"}
      </button>
      {busy && <Working label={`Building the client report (${busy.toUpperCase()}) from the records…`} />}
      {note && <span role="status" className="text-xs text-[#3F4758]">{note}</span>}
    </span>
  );
}

/** The orders of one client, for the client's page. */
export function ClientOrdersPanel({ clientId }: { clientId: number | string }) {
  const q = useApiQuery<OrderSummary[]>(`orders:client:${clientId}`, (signal) =>
    fetchAllPages<OrderSummary>("/orders/", { client_id: clientId }, 100, 10, signal));
  const columns = listColumns.filter((c) => c.key !== "client");
  return (
    <Panel title="Orders" description="This client's orders, with progress counted from the linked records.">
      <DataTable
        caption="Orders of this client"
        rows={q.data}
        columns={columns}
        rowKey={(o) => o.order_id}
        rowHref={(o) => paths.order(o.order_id)}
        loading={q.loading && !q.data}
        error={q.error}
        onRetry={q.reload}
        searchable={false}
        emptyTitle="No orders recorded for this client"
      />
    </Panel>
  );
}
