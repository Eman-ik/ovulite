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
import { useAllClients, useAllDonors, useAllSires, useControlledList } from "@/lib/resources";
import { paths } from "@/lib/entityPaths";
import { fmtDate } from "@/lib/format";
import { stepAction } from "@/lib/orderSteps";
import { saveBase64File, type Base64File } from "@/lib/download";
import { DataTable, type Column } from "@/components/common/DataTable";
import { EmbryoLink, EntityLink, FarmClientLink } from "@/components/common/EntityLink";
import { Field } from "@/components/common/FormField";
import { MetricCard } from "@/components/common/MetricCard";
import { PageHeader } from "@/components/common/PageHeader";
import { DetailList, Panel } from "@/components/common/Panel";
import { Modal } from "@/components/common/AdminUi";
import { StatusBadge, type Tone } from "@/components/common/StatusBadge";
import { ErrorState, LoadingSkeleton } from "@/components/common/states";
import { Timeline, type TimelineItem } from "@/components/common/Timeline";
import Working from "@/components/common/Working";
import { useEmbryoNames } from "@/lib/embryoNames";

/**
 * Client orders (SRS FR2.53–FR2.58, §3.12.9; DEC-107 step 7, DEC-108). What each client ordered and how far each order
 * has got, counted by the server from the linked transfers and inseminations only. "Delivered" is counted only under a
 * definition the order records (first check, second check, or days after); without one the screen says "Not counted"
 * and why. The figures written in the order sheets are shown beside the counts, never added to them. Staff read;
 * administrators write, link records and read the terms.
 */

type State = "delivered" | "pregnant" | "awaiting" | "failed" | "lost" | "lost_to_follow_up";
type OrderStatus = "New" | "In progress" | "Completed" | "Closed" | "Cancelled";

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
  /** DEC-175: still awaited, split: no result yet, or pregnant with the confirming check still to come. */
  awaiting_result?: number;
  awaiting_confirmation?: number;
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
  /** DEC-175: the handover that gave this pregnancy to the client, if any. */
  delivery_id?: number | null;
  handed_over_on?: string | null;
}
/** A confirmed pregnancy handed to the client (DEC-175). */
interface Delivery {
  delivery_id: number;
  kind: "transfer" | "insemination";
  record_id: number;
  label: string;
  delivered_on: string;
  note: string | null;
  recorded_by: string | null;
}
/** DEC-176: what the running work cannot give, and how it is being made up. */
interface Shortfall {
  short: number; ordered: number; on_the_way: number; ready: number; planned?: number; frozen: number; client_frozen?: number; first_frozen_id: number | null;
  laboratory_busy: boolean; ended_rounds?: number; plan: "Frozen embryos" | "Another OPU" | "Another insemination" | null; another_opu_on: string | null; needs_choice: boolean;
}
/** DEC-176: on an order without storage, the embryos left after the transfer, and telling the client. */
interface Leftover {
  embryos: { embryo_id: number; since: string; status: string }[]; to_tell: number; since: string | null;
  told_on: string | null; told_by: string | null; message: string | null; client_phone: string | null; client_email: string | null;
  told_way?: string | null; told_text?: string | null;  // DEC-187: how, and the words sent (the words for administrators)
}
const TOLD_WAYS = ["WhatsApp", "Email", "Phone call", "In person"] as const;
interface OrderEvent { on: string | null; kind: string; what: string; detail: string | null; who: string | null; link: string | null }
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
  beyond_order?: number | null;  // DEC-206: confirmed beyond the number ordered
  handed_not_confirmed?: string[];  // DEC-206: handed over, no longer confirmed by its checks
}
interface OrderFields {
  order_id: number;
  code: string | null;
  tracking_code?: string | null;  // DEC-191: administrators only
  client_id: number;
  client_name: string | null;
  order_date: string | null;
  pregnancies_ordered: number | null;
  delivered_definition: string | null;
  delivered_basis: "First check" | "Second check" | "Days after" | null;
  delivered_min_days: number | null;
  /** SRS FR3.18 (migration 061): months the client's embryos are stored; 0: not frozen. */
  storage_months?: number | null;
  /** DEC-173: the first work's planned day and whom it is for, once an administrator started the order. */
  planned_start_on?: string | null;
  assigned_to_id?: number | null;
  assigned_to_name?: string | null;
  started_at?: string | null;
  first_work?: "OPU" | "Insemination";
  donor_breed?: string | null;
  sire_breed?: string | null;
  recipient_breed?: string | null;
  donor_supplied_by: string | null;
  semen_supplied_by: string | null;
  recipients_supplied_by: string | null;
  status: OrderStatus;
  status_recorded: string | null;
  cancel_reason: string | null;
  close_reason?: string | null;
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
  progress: Counts & Definition & { embryos_in_storage: number; differences: number; handed_over?: number };
  /** DEC-203: what the order waits for now and whose it is; null when nothing is waiting. */
  next_step?: { title: string; who: string; state: "overdue" | "due" | "to schedule" | "upcoming"; due_on: string | null; days_late: number | null; others: number } | null;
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
  progress: Counts & Definition & { embryos_in_storage: StoredEmbryo[]; differences: Difference[]; handed_over?: number; deliveries?: Delivery[] };
  lines: OrderLine[];
  follow_up?: { shortfall: Shortfall | null; leftover: Leftover | null } | null;
  open_embryos?: OpenEmbryo[];
  recipients?: OrderRecipient[];
  embryos?: OrderEmbryo[];
}
/** DEC-204: one embryo of the order and where it is now. */
interface OrderEmbryo {
  embryo_id: number; code: string | null; order_line_id: number | null; status: string | null;
  stage: number | null; grade: number | null; made_on: string | null; freezing_date: string | null;
  thawed_on: string | null; thaw_survived: boolean | null; location: string | null; discarded_reason: string | null;
  released_on: string | null; transfer_id: number | null; transfer_label: string | null; transferred_on: string | null;
}
/** DEC-184: a recipient prepared for the order: her latest evaluation for it, her plan with one of its embryos. */
interface OrderRecipient {
  recipient_id: number; tag: string | null; breed: string | null; farm: string | null;
  evaluation: { evaluation_id: number; evaluated_on: string; eligibility: string | null; cl_mm: number | null; bcs: number | null } | null;
  plan: { planned_id: number; planned_on: string; embryo_id: number; status: string; transfer_id: number | null } | null;
}
/** DEC-182: an embryo of the order still in the programme, decided when the order is cancelled or closed. */
interface OpenEmbryo { embryo_id: number; status: string; frozen: boolean; planned: boolean; straw_label: string | null; fates: ("Keep" | "Discard")[] }

const STATE_TEXT: Record<State, [string, Tone]> = {
  delivered: ["Confirmed", "positive"],
  pregnant: ["Pregnant, not counted", "info"],
  awaiting: ["Awaiting a check", "pending"],
  failed: ["Not pregnant at the first check", "negative"],
  lost: ["Lost", "danger"],
  lost_to_follow_up: ["Lost to follow-up", "warning"],
};
const STATUS_TONE: Record<OrderStatus, Tone> = { New: "neutral", "In progress": "info", Completed: "positive", Closed: "pending", Cancelled: "warning" };
/** DEC-182: Closed is an order ended with fewer pregnancies than ordered, the client accepting them. */
const statusText = (s: OrderStatus) => (s === "Closed" ? "Closed, partly delivered" : s);
const SUPPLIERS = ["Client", "Programme"] as const;
const NEW_CLIENT = "new";
const control = "h-9 w-full rounded-xl border border-[var(--border)] bg-[var(--input)] px-2.5 text-sm text-[var(--foreground)]";
const button = "inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium hover:bg-black/[0.03] disabled:opacity-50";
const small = "rounded-lg px-2.5 py-1 text-xs font-semibold text-[#3F4758] hover:bg-black/[0.05]";

const orderName = (o: Pick<OrderFields, "code" | "order_id">) => o.code ?? `Order ${o.order_id}`;
/** DEC-175: the programme commits to a pregnancy confirmed at the order's check, PC2 for a new order. */
const confirmedLabel = (o: Pick<OrderFields, "delivered_basis" | "delivered_min_days">) =>
  o.delivered_basis === "Second check" ? "Confirmed (PC2)"
    : o.delivered_basis === "First check" ? "Confirmed (PC1)"
      : o.delivered_basis === "Days after" ? `Confirmed (${o.delivered_min_days} days)` : "Confirmed";
const EVENT_TONE: Record<string, Tone> = { order: "neutral", status: "info", laboratory: "neutral", transfer: "info", insemination: "info", check: "pending", calving: "positive", handover: "positive", "follow-up": "warning", discard: "danger" };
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

/** DEC-203: the order's next step, whose it is and its day. */
function NextStepCell({ step }: { step: OrderSummary["next_step"] }) {
  if (!step) return <>—</>;
  const when = step.due_on ? `${step.state === "upcoming" ? "from" : step.state === "overdue" ? "since" : "due"} ${fmtDate(step.due_on)}` : step.state === "to schedule" ? "to schedule" : null;
  return (
    <span className="block min-w-[11rem]" data-order-next={step.state}>
      <span className="font-medium">{step.title}</span>{step.others > 0 && <span className="text-xs text-[#3F4758]"> +{step.others} more</span>}
      <span className="block text-xs text-[#3F4758]">{[step.who, when].filter(Boolean).join(" · ")}</span>
    </span>
  );
}

const listColumns: Column<OrderSummary>[] = [
  { key: "order", header: "Order", value: (o) => orderName(o), cell: (o) => <EntityLink to={paths.order(o.order_id)}>{orderName(o)}</EntityLink> },
  { key: "client", header: "Client", value: (o) => o.client_name, cell: (o) => <FarmClientLink to={paths.client(o.client_id)}>{o.client_name ?? `Client ${o.client_id}`}</FarmClientLink> },
  { key: "date", header: "Ordered on", value: (o) => o.order_date, cell: (o) => fmtDate(o.order_date) },
  { key: "status", header: "Status", value: (o) => o.status, cell: (o) => <StatusBadge tone={STATUS_TONE[o.status]}>{statusText(o.status)}</StatusBadge> },
  {
    key: "next_step", header: "Next step", headerTitle: "What the order waits for now and whose it is. The most overdue step first; open the order to see them all",
    value: (o) => o.next_step?.title ?? null, cell: (o) => <NextStepCell step={o.next_step ?? null} />,
  },
  {
    key: "days_late", header: "Days late", align: "right", headerTitle: "Days past the step's day, or past the end of a check's window",
    value: (o) => o.next_step?.days_late ?? null,
    cell: (o) => (o.next_step?.days_late != null ? <span className="font-semibold text-[#9d3730]">{o.next_step.days_late}</span> : "—"),
  },
  { key: "ordered", header: "Ordered", headerTitle: "Pregnancies ordered", align: "right", value: (o) => o.pregnancies_ordered },
  {
    key: "delivered", header: "Confirmed", align: "right", headerTitle: "Pregnancies confirmed under the order's own definition (PC2 for a new order); not counted where none is recorded",
    value: (o) => o.progress.delivered, cell: (o) => <Delivered p={o.progress} />,
  },
  // "Still to deliver" and "Awaiting a check" are shown on the order's own page only (CHANGES_WANTED #29, DEC-167).
  { key: "handed_over", header: "Handed over", align: "right", headerTitle: "Confirmed pregnancies an administrator recorded as handed to the client", value: (o) => o.progress.handed_over ?? 0 },
  { key: "linked", header: "Linked records", align: "right", headerTitle: "Transfers and inseminations linked to the order's lines", value: (o) => o.progress.linked, hidden: true },
  { key: "lines", header: "Lines", align: "right", value: (o) => o.line_count, hidden: true },
  { key: "differences", header: "Differences", headerTitle: "Figures in the order sheets that the linked records do not give", align: "right", value: (o) => o.progress.differences, hidden: true },
  { key: "definition", header: "Counts as confirmed", value: (o) => o.progress.definition ?? "Not recorded", hidden: true },
];

export function OrdersPage() {
  const admin = useIsAdmin();
  const navigate = useNavigate();
  const q = useApiQuery<OrderSummary[]>("orders:list", (signal) => fetchAllPages<OrderSummary>("/orders/", {}, 100, 50, signal));
  const [creating, setCreating] = useState(false);
  // DEC-181: "New order" on a lead (Messages) opens this form filled from what the visitor told.
  const [search, setSearch] = useSearchParams();
  const leadId = Number(search.get("lead")) || null;
  const leads = useApiQuery<LeadForOrder[]>(admin && leadId ? `orders:lead:${leadId}` : null,
    (signal) => api.get<LeadForOrder[]>("/consultations/inquiries", { signal }).then((r) => r.data));
  const lead = leads.data?.find((l) => l.inquiry_id === leadId && l.client_id != null) ?? null;
  const closeForm = () => { setCreating(false); if (leadId) setSearch({}, { replace: true }); };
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
        actions={admin && !creating && !lead ? <button type="button" className={button} onClick={() => setCreating(true)}><Plus className="h-3.5 w-3.5" aria-hidden /> New order</button> : undefined}
      />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricCard label="Orders" value={orders?.length} loading={loading} icon={ClipboardList} />
        <MetricCard label="In progress" value={count("In progress")} loading={loading} icon={Hourglass} detail={orders ? `${count("New")} new` : undefined} />
        <MetricCard label="Completed" value={count("Completed")} loading={loading} icon={CheckCircle2} detail={orders ? `${count("Closed")} closed partly delivered, ${count("Cancelled")} cancelled` : undefined} />
        <MetricCard
          label="With a definition of delivered"
          value={defined}
          loading={loading}
          icon={AlertTriangle}
          detail={orders ? `of ${orders.length}; the others count no delivered pregnancy` : undefined}
        />
      </div>
      {leadId && leads.data && !lead && (
        <p role="alert" className="text-sm text-[#9d3730]">That message is not found, or it is not a client yet: make the client on Messages first.</p>
      )}
      {(creating || lead) && (
        <Panel title={lead ? `New order for ${lead.client_code ?? lead.farm ?? lead.name}` : "New order"}
          info={lead ? "Filled from the visitor's message: the client, the service, the breed, the pregnancies wanted, the farm and who brings the animals. Check each before saving." : "An order starts New; it is In progress once a line is added."}>
          <OrderForm
            key={lead ? `lead-${lead.inquiry_id}` : "new"}
            start={lead ? fromLead(lead) : undefined}
            draft={lead ? `order-from-lead-${lead.inquiry_id}` : undefined}
            onCancel={closeForm}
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

const BREED_FIELDS = [
  { key: "donor_breed", label: "Donor breed", id: "order_donor_breed" },
  { key: "sire_breed", label: "Sire breed", id: "order_sire_breed" },
  { key: "recipient_breed", label: "Recipient breed", id: "order_recipient_breed" },
] as const;
type BreedKey = (typeof BREED_FIELDS)[number]["key"];
const NEW_BREED = "__new__";
/** Who supplies each kind, its breed and, for the client's own animals, their tags if known (DEC-178). */
const SUPPLY_COLUMNS = [
  { supplierKey: "donor_supplied_by", supplierLabel: "Donor supplied by", breedIndex: 0, tagsKey: "client_donors", tagsLabel: "The client's donor tags",
    tagsHint: "If known: one per line or with commas. Each becomes a donor and a line of the order." },
  { supplierKey: "semen_supplied_by", supplierLabel: "Semen supplied by", breedIndex: 1, tagsKey: "client_sires", tagsLabel: "The client's sire names",
    tagsHint: "If known: one per line or with commas" },
  { supplierKey: "recipients_supplied_by", supplierLabel: "Recipients supplied by", breedIndex: 2, tagsKey: "client_recipients", tagsLabel: "The client's recipient tags",
    tagsHint: "If known: one per line or with commas" },
] as const;
/** Tags or names written one per line or separated by commas. */
const listOf = (s: string) => s.split(/[\n,]+/).map((t) => t.trim()).filter(Boolean);

/** Owner, 10 December (DEC-172): 0 months (not frozen) or 6 to 36. */
function storageProblem(s: string): string | null {
  if (!s.trim()) return null;
  const n = Number(s);
  if (!Number.isInteger(n) || (n !== 0 && (n < 6 || n > 36))) return "0 months (not frozen) or 6 to 36 months";
  return null;
}
const storageText = (m: number | null | undefined) =>
  m == null ? "Not recorded (the default of 2 years)" : m === 0 ? "Not frozen (0 months)" : `${m} months`;

/** A visitor's message (a lead) an order is made from (DEC-181): what it told fills the new order. */
interface LeadForOrder {
  inquiry_id: number; name: string; farm: string | null; animals: string | null; animal_count: number | null;
  breed: string | null; service: string | null; pregnancies_wanted: number | null; client_id: number | null;
  client_code: string | null; created_at: string;
}

/** The new order's fields from the lead: its client, the service, the breed (when one), the pregnancies wanted, the
 *  farm and who brings the animals. Nothing the visitor did not say is chosen. */
function fromLead(l: LeadForOrder): Record<string, string> {
  const purpose = l.service === "Insemination" ? "Insemination" : l.service === "Embryo transfer" || l.service === "IVF" ? "Embryo transfer" : "";
  const breeds = (l.breed ?? "").split(",").map((b) => b.trim()).filter(Boolean);
  const brings = (kind: "Donors" | "Recipients") => (l.animals === kind || l.animals === "Both" ? "Client" : "");
  const said = [
    l.breed && breeds.length > 1 && `breeds wanted: ${l.breed}`,
    l.animals && l.animals !== "None" && `their animals: ${l.animals.toLowerCase()}${l.animal_count != null ? ` (about ${l.animal_count})` : ""}`,
    l.animals === "None" && "no animals yet",
  ].filter(Boolean);
  return {
    client_id: l.client_id != null ? String(l.client_id) : "",
    pregnancies_ordered: l.pregnancies_wanted != null ? String(l.pregnancies_wanted) : "",
    purpose,
    ...(breeds.length === 1 ? { [purpose === "Insemination" ? "sire_breed" : "donor_breed"]: breeds[0] } : {}),
    donor_supplied_by: brings("Donors"),
    recipients_supplied_by: brings("Recipients"),
    client_farm: l.farm ?? "",
    notes: `From ${l.name}'s message on the public page, ${new Date(l.created_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}${said.length ? `: ${said.join("; ")}` : ""}.`,
  };
}

function OrderForm({ order, start, draft, onSaved, onCancel }: { order?: OrderFields; start?: Record<string, string>; draft?: string;
  onSaved: (o: OrderFields) => void; onCancel: () => void }) {
  const clients = useAllClients();
  const breeds = useControlledList("breed");
  const [opened] = useState(() => ({
    client_id: order ? String(order.client_id) : "",
    order_date: order?.order_date ?? (order ? "" : new Date().toLocaleDateString("en-CA")),
    pregnancies_ordered: order?.pregnancies_ordered != null ? String(order.pregnancies_ordered) : "",
    purpose: "",
    delivered_basis: order ? order.delivered_basis ?? "" : "Second check",  // DEC-175: the programme commits to PC2
    delivered_min_days: order?.delivered_min_days != null ? String(order.delivered_min_days) : "",
    delivered_definition: order?.delivered_definition ?? "",
    donor_supplied_by: order?.donor_supplied_by ?? "",
    semen_supplied_by: order?.semen_supplied_by ?? "",
    recipients_supplied_by: order?.recipients_supplied_by ?? "",
    client_farm: "",
    client_donors: "",
    client_sires: "",
    client_recipients: "",
    donor_breed: order?.donor_breed ?? "",
    sire_breed: order?.sire_breed ?? "",
    recipient_breed: order?.recipient_breed ?? "",
    new_donor_breed: "",
    new_sire_breed: "",
    new_recipient_breed: "",
    terms_recorded: order?.terms_recorded ?? "",
    notes: order?.notes ?? "",
    storage_months: order ? (order.storage_months != null ? String(order.storage_months) : "") : "6",
    ...(order ? {} : start),
  }));
  const [v, setV] = useState(opened);
  // SRS USE-12: asked about before leaving or cancelling, and kept as a draft until saved.
  const unsavedWork = useUnsavedWork({ form: order ? `order-edit-${order.order_id}` : draft ?? "order-new", values: v, initial: opened,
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
  const storageError = storageProblem(v.storage_months);
  const clientBrings = !order && (v.donor_supplied_by === "Client" || v.recipients_supplied_by === "Client");
  const breedOf = (k: BreedKey) => (v[k] === NEW_BREED ? text(v[`new_${k}` as const]) : text(v[k]));

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (storageError) { setError(`Embryo storage: ${storageError}.`); return; }
    setSaving(true);
    setError("");
    const newBreeds = [...new Set(BREED_FIELDS.filter((b) => v[b.key] === NEW_BREED).map((b) => breedOf(b.key)).filter((b): b is string => !!b))];
    const body: Record<string, unknown> = {
      order_date: text(v.order_date), pregnancies_ordered: num(v.pregnancies_ordered),
      delivered_basis: v.delivered_basis || null, delivered_min_days: v.delivered_basis === "Days after" ? num(v.delivered_min_days) : null,
      delivered_definition: text(v.delivered_definition), donor_supplied_by: v.donor_supplied_by || null,
      semen_supplied_by: v.semen_supplied_by || null, recipients_supplied_by: v.recipients_supplied_by || null,
      terms_recorded: text(v.terms_recorded), notes: text(v.notes), storage_months: num(v.storage_months),
      donor_breed: breedOf("donor_breed"), sire_breed: breedOf("sire_breed"), recipient_breed: breedOf("recipient_breed"),
      new_breeds: newBreeds,
    };
    if (!order) {
      Object.assign(body, {
        purpose: v.purpose || null,
        client_farm: clientBrings ? text(v.client_farm) : null,
        client_donors: v.donor_supplied_by === "Client" ? listOf(v.client_donors) : [],
        client_sires: v.semen_supplied_by === "Client" ? listOf(v.client_sires) : [],
        client_recipients: v.recipients_supplied_by === "Client" ? listOf(v.client_recipients) : [],
      });
    }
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
      invalidateQueries("list:controlled");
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
      <select id={`order_${k}`} className={control} value={v[k]} onChange={set(k)}>
        <option value="">Not recorded</option>
        {SUPPLIERS.map((s) => <option key={s} value={s}>{s === "Programme" ? "The programme" : "The client"}</option>)}
      </select>
    </Field>
  );
  const animals = (k: "client_donors" | "client_sires" | "client_recipients", label: string, hint: string) => (
    <Field label={label} hint={hint}>
      <textarea id={`order_${k}`} className={`${control} h-16 py-2`} value={v[k]} onChange={set(k)} maxLength={3000} />
    </Field>
  );
  const breed = ({ key, label, id }: (typeof BREED_FIELDS)[number]) => (
    <div key={key} className="space-y-2">
      <Field label={label}>
        <select id={id} className={control} value={v[key]} onChange={set(key)}>
          <option value="">Any or not recorded</option>
          {v[key] && v[key] !== NEW_BREED && !(breeds.data ?? []).some((b) => b.name === v[key]) && <option value={v[key]}>{v[key]}</option>}
          {(breeds.data ?? []).map((b) => <option key={b.item_id} value={b.name}>{b.name}</option>)}
          <option value={NEW_BREED}>+ New breed (the client brings it)…</option>
        </select>
      </Field>
      {v[key] === NEW_BREED && (
        <Field label={`New ${label.toLowerCase()}`} required hint="Added to the breed list for this order">
          <input id={`${id}_new`} className={control} value={v[`new_${key}` as const]} onChange={set(`new_${key}` as const)} maxLength={100} required />
        </Field>
      )}
    </div>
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
        <div className="block">
          <span className="text-sm font-medium text-[var(--foreground)]">Order code</span>
          <p className="mt-1 flex h-9 items-center text-sm text-[#2E3645]" data-order-code={order?.code ?? ""}>
            {order?.code ?? "Given when saved (CO-year-number)"}
          </p>
        </div>
        <Field label="Ordered on"><input id="order_date" type="date" className={control} value={v.order_date} onChange={set("order_date")} /></Field>
        <Field label="Pregnancies ordered" required><input id="order_ordered" type="number" min={1} max={10000} className={control} value={v.pregnancies_ordered} onChange={set("pregnancies_ordered")} required /></Field>
        {!order && (
          <Field label="Service" hint="Every line of the order is for it">
            <select id="order_purpose" className={control} value={v.purpose} onChange={set("purpose")}>
              <option value="">Not recorded</option>
              <option value="Embryo transfer">Embryo transfer</option>
              <option value="Insemination">Insemination</option>
            </select>
          </Field>
        )}
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Counts as confirmed" hint="How the records decide a confirmed pregnancy: the programme commits to the second check (PC2). Without it, none is counted.">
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
      <fieldset className="space-y-3 rounded-xl border border-[var(--border)] p-3" aria-label="Who supplies what">
        <legend className="px-1 text-sm font-semibold text-[#2E3645]">Who supplies what</legend>
        {/* Owner, 10 December (DEC-178): each kind has its supplier and, beside it, the breed wanted, whoever supplies it;
            the client's tags are optional, given only when known (each given tag registers the animal on the order). */}
        <div className="grid gap-4 sm:grid-cols-3">
          {SUPPLY_COLUMNS.map(({ supplierKey, supplierLabel, breedIndex, tagsKey, tagsLabel, tagsHint }) => (
            <div key={supplierKey} className="space-y-2" data-supply={supplierKey}>
              {supplier(supplierKey, supplierLabel)}
              {breed(BREED_FIELDS[breedIndex])}
              {!order && v[supplierKey] === "Client" && (
                <details className="text-sm" open={!!v[tagsKey]}>
                  <summary className="cursor-pointer text-[#3F4758]">{tagsLabel} (optional)</summary>
                  {animals(tagsKey, tagsLabel, tagsHint)}
                </details>
              )}
            </div>
          ))}
        </div>
        {clientBrings && (
          <Field label="The client's farm" hint="Where the client's animals are registered. Empty: the client's only farm; a new name is registered as the client's farm.">
            <input id="order_client_farm" className={control} value={v.client_farm} onChange={set("client_farm")} maxLength={200} />
          </Field>
        )}
      </fieldset>
      {/* SRS FR3.18, owner 10 December (DEC-172): months, 0 = the embryos are not frozen. */}
      <Field label="Embryo storage" unit="months" error={storageError ?? undefined}
        hint="0: the order's embryos are not frozen. Otherwise 6 to 36 months; 6 unless the terms say otherwise.">
        <input id="order_storage_months" type="number" min={0} max={36} className={control} value={v.storage_months} onChange={set("storage_months")} />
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

// ── Starting an order (DEC-173) ─────────────────────────────────────────────────────────────────────────────────

interface StaffAccount { user_id: number; username: string; full_name: string | null; role: string | null; active: boolean }
/** Whom the first work (the OPU at the farm) is planned for: active veterinarians and administrators (DEC-178). */
const WORK_ROLES = ["admin", "organization_admin", "veterinarian", "et team"];
const ROLE_NAME: Record<string, string> = { admin: "administrator", organization_admin: "administrator", veterinarian: "veterinarian", embryologist: "embryologist", "et team": "ET team" };

function StartOrderForm({ order, onDone, onCancel }: { order: OrderFields; onDone: () => void; onCancel: () => void }) {
  const staff = useApiQuery<StaffAccount[]>("orders:staff-accounts", (signal) => fetchAllPages<StaffAccount>("/admin/users", {}, 100, 20, signal));
  const [day, setDay] = useState(order.planned_start_on ?? "");
  const [person, setPerson] = useState(order.assigned_to_id != null ? String(order.assigned_to_id) : "");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const work = order.first_work === "Insemination" ? "insemination" : "OPU";
  const people = (staff.data ?? []).filter((a) => a.active && WORK_ROLES.includes(a.role ?? ""));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    const body = { planned_start_on: day, assigned_to_id: person ? Number(person) : null };
    try {
      if (order.status === "New") await api.post(`/orders/${order.order_id}/start`, body, { params: { version: order.version } });
      else await api.put(`/orders/${order.order_id}`, body, { params: { version: order.version } });
      onDone();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4" aria-label="Start the order">
      <p className="text-sm text-[#3F4758]">
        The {work} is done at the farm: it goes on the worklist, marked for the veterinarian or administrator you choose, until a
        record serves the order. The order is In progress from now on.
      </p>
      <Field label={`${work === "OPU" ? "OPU" : "Insemination"} planned on`} required>
        <input id="order_planned_start" type="date" className={control} value={day} min={order.order_date ?? undefined} onChange={(e) => setDay(e.target.value)} required autoFocus />
      </Field>
      <Field label="For" hint="Empty: anyone on the team">
        <select id="order_assigned_to" className={control} value={person} onChange={(e) => setPerson(e.target.value)}>
          <option value="">{staff.loading && !staff.data ? "Loading…" : "Anyone on the team"}</option>
          {people.map((a) => <option key={a.user_id} value={a.user_id}>{a.full_name || a.username} ({ROLE_NAME[a.role ?? ""] ?? a.role})</option>)}
        </select>
      </Field>
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      <div className="flex gap-2">
        <button type="submit" className={button} disabled={saving || !day}>{saving ? "Saving…" : order.status === "New" ? "Start the order" : "Save the plan"}</button>
        <button type="button" className={button} onClick={onCancel}>Cancel</button>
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
  const labWrites = getPermissions(user?.role).canEnterLabData;
  const id = orderId && /^\d+$/.test(orderId) ? Number(orderId) : null;
  const q = useApiQuery<OrderDetail>(id != null ? `orders:${id}` : null, (signal) => api.get<OrderDetail>(`/orders/${id}`, { signal }).then((r) => r.data));
  const [editing, setEditing] = useState(false);
  const [starting, setStarting] = useState(false);
  const [handingOver, setHandingOver] = useState(false);
  const [ending, setEnding] = useState<"Cancelled" | "Closed" | null>(null);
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
  const refresh = () => { invalidateQueries("orders:"); invalidateQueries("notifications/orders"); q.reload(); };
  // DEC-175: the confirmed pregnancies not handed over yet, which an administrator can hand to the client.
  const toHandOver = o.lines.flatMap((l) => l.records).filter((r) => r.state === "delivered" && r.delivery_id == null);
  const confirmed = confirmedLabel(o);
  const voidHandover = (d: Delivery) => {
    const reason = window.prompt(`Why is the handover of ${d.label} voided? It stays in the history.`);
    if (reason && reason.trim().length >= 3) void act(() => api.post(`/orders/${o.order_id}/deliveries/${d.delivery_id}/void`, { reason: reason.trim() }));
  };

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
          {o.status === "Cancelled" && o.cancel_reason ? ` · cancelled: ${o.cancel_reason}` : ""}
          {o.status === "Closed" && o.close_reason ? ` · closed: ${o.close_reason}` : ""}
        </>}
        actions={<>
          <StatusBadge tone={STATUS_TONE[o.status]}>{statusText(o.status)}</StatusBadge>
          {admin && !editing && o.status !== "Cancelled" && (
            <button type="button" className={button} onClick={() => setEditing(true)}><Pencil className="h-3.5 w-3.5" aria-hidden /> Edit order</button>
          )}
          {/* DEC-173: an order starts with its first work planned, which goes on the worklist; never "in progress" by hand. */}
          {admin && o.status === "New" && <button type="button" className={button} disabled={busy} onClick={() => setStarting(true)} data-start-order>Start order</button>}
          {admin && o.status === "In progress" && o.started_at && o.planned_start_on && <button type="button" className={button} disabled={busy} onClick={() => setStarting(true)}>Change the plan</button>}
          {admin && (o.status === "In progress" || o.status === "Completed" || o.status === "Closed") && toHandOver.length > 0 && (
            <button type="button" className={button} disabled={busy} onClick={() => setHandingOver(true)} data-hand-over>Hand over</button>
          )}
          {admin && o.status === "In progress" && <button type="button" className={button} disabled={busy} onClick={() => void setStatus("Completed")}>Mark completed</button>}
          {admin && o.status === "In progress" && <button type="button" className={button} disabled={busy} onClick={() => setEnding("Closed")} data-close-order>Close, partly delivered</button>}
          {admin && (o.status === "Completed" || o.status === "Closed") && (
            <button type="button" className={button} disabled={busy} title="A correction: you are asked why" onClick={() => void setStatus("In progress")}>Reopen</button>
          )}
          {admin && open && <button type="button" className={button} disabled={busy} onClick={() => setEnding("Cancelled")} data-cancel-order>Cancel order</button>}
          {admin && <ClientReportButtons path={`/reports/order/${o.order_id}`} />}
        </>}
      />
      {error && <p role="alert" className="dash-card border-l-4 border-[#9d3730] text-sm text-[#9d3730]">{error}</p>}

      {starting && (
        <Modal title={o.status === "New" ? `Start ${orderName(o)}` : `The plan for ${orderName(o)}`} onClose={() => setStarting(false)}>
          <StartOrderForm order={o} onCancel={() => setStarting(false)} onDone={() => { setStarting(false); refresh(); }} />
        </Modal>
      )}

      {ending && (
        <Modal title={ending === "Closed" ? `Close ${orderName(o)}, partly delivered` : `Cancel ${orderName(o)}`} onClose={() => setEnding(null)}>
          <EndOrderForm order={o} ending={ending} onCancel={() => setEnding(null)} onDone={() => { setEnding(null); refresh(); }} />
        </Modal>
      )}

      {handingOver && (
        <Modal title={`Hand over: ${orderName(o)}`} onClose={() => setHandingOver(false)}>
          <HandOverForm order={o} records={toHandOver} confirmed={confirmed} onCancel={() => setHandingOver(false)} onDone={() => { setHandingOver(false); refresh(); }} />
        </Modal>
      )}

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
          <span className="font-semibold text-[var(--foreground)]">Counts as confirmed:</span> {p.definition}. The programme's commitment; a calving is welcome, not the promise.
        </p>
      )}

      {/* The review's #21 (DEC-206): what to do next comes first; the counts follow it. */}
      <NextSteps orderId={o.order_id} />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Order progress" data-order-progress>
        <MetricCard label="Pregnancies ordered" value={o.pregnancies_ordered ?? "Not recorded"} />
        <MetricCard label={confirmed} value={<Delivered p={p} />} detail={p.delivered_then_lost ? `${p.delivered_then_lost} lost after the confirmation: the commitment was met, not replaced` : p.delivered == null && p.pregnant ? `${p.pregnant} pregnant, not counted` : undefined} />
        <MetricCard label="Handed over to the client" value={p.handed_over ?? 0} detail={p.delivered != null ? `of ${p.delivered} confirmed` : undefined} />
        <MetricCard label="Still to confirm" value={p.still_to_deliver ?? "Not counted"} detail={o.pregnancies_ordered != null ? `to reach the ${o.pregnancies_ordered} ordered` : undefined} />
        {/* The secondary counts show when there is something to count; a zero is said once, below (#21). */}
        {(p.awaiting_confirmation ?? 0) > 0 && <MetricCard label={p.definition ? "Pregnant, awaiting the confirming check" : "Pregnant, awaiting a check"} value={p.awaiting_confirmation} />}
        {(p.awaiting_result ?? p.awaiting) > 0 && <MetricCard label="No result yet" value={p.awaiting_result ?? p.awaiting} detail={`of ${p.linked} linked transfers and inseminations`} />}
        {p.failed > 0 && <MetricCard label="Not pregnant at the first check" value={p.failed} />}
        {p.lost > 0 && <MetricCard label="Lost before the confirmation" value={p.lost} detail="Pregnant, then a loss or a later open result" />}
        {p.lost_to_follow_up > 0 && <MetricCard label="Lost to follow-up" value={p.lost_to_follow_up} />}
        {p.embryos_in_storage.length > 0 && <MetricCard label="Embryos in storage" value={p.embryos_in_storage.length} detail={p.embryos_in_storage.some((e) => e.past_storage_end) ? "Some are past their storage end date" : undefined} />}
      </div>
      {(() => {
        const none = [
          (p.awaiting_confirmation ?? 0) === 0 && (p.definition ? "awaiting the confirming check" : "awaiting a check"),
          (p.awaiting_result ?? p.awaiting) === 0 && "no result yet", p.failed === 0 && "not pregnant at the first check",
          p.lost === 0 && "lost before the confirmation", p.lost_to_follow_up === 0 && "lost to follow-up",
          p.embryos_in_storage.length === 0 && "embryos in storage",
        ].filter(Boolean);
        return none.length ? <p className="text-xs text-[#3F4758]" data-order-zero>None so far: {none.join(", ")}.</p> : null;
      })()}
      {(p.handed_not_confirmed?.length ?? 0) > 0 && (
        <div className="dash-card flex gap-2 border-l-4 border-[#9d3730] text-sm" role="alert" data-handed-not-confirmed>
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#9d3730]" aria-hidden />
          <p><span className="font-semibold">Handed over, no longer confirmed:</span> {p.handed_not_confirmed!.join(", ")}. Its checks were changed after the handover. Correct the check, or void the handover with the reason.</p>
        </div>
      )}
      {(p.beyond_order ?? 0) > 0 && (
        <p className="text-sm text-[#3F4758]" role="note" data-beyond-order>
          <span className="font-semibold text-[var(--foreground)]">{p.beyond_order} confirmed beyond the {o.pregnancies_ordered} ordered.</span> They are counted, and can be handed over like the others.
        </p>
      )}

      {o.follow_up?.shortfall && <ShortfallPanel order={o} sf={o.follow_up.shortfall} admin={admin} busy={busy} act={act} />}
      {o.follow_up?.leftover && (o.follow_up.leftover.embryos.length > 0 || o.follow_up.leftover.to_tell > 0 || o.follow_up.leftover.told_on) && (
        <LeftoverPanel order={o} lo={o.follow_up.leftover} admin={admin} lab={labWrites} busy={busy} act={act} />
      )}

      <div className="grid gap-5 xl:grid-cols-2">
        <Panel title="The order">
          <DetailList
            items={[
              {
                label: "First work",
                value: o.planned_start_on
                  ? <span data-order-plan>{o.first_work ?? "OPU"} planned on {fmtDate(o.planned_start_on)}{o.assigned_to_name ? ` · for ${o.assigned_to_name}` : " · for anyone on the team"}</span>
                  : o.status === "New" ? "Not started: Start order plans it" : "Not planned",
              },
              { label: "Donor supplied by", value: o.donor_supplied_by },
              { label: "Semen supplied by", value: o.semen_supplied_by },
              { label: "Recipients supplied by", value: o.recipients_supplied_by },
              { label: "Donor breed", value: o.donor_breed },
              { label: "Sire breed", value: o.sire_breed },
              { label: "Recipient breed", value: o.recipient_breed },
              { label: "Embryo storage", value: storageText(o.storage_months) },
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

      {admin && o.tracking_code && (
        <TrackingPanel order={o} busy={busy}
          onReplace={() => act(() => api.post(`/orders/${o.order_id}/tracking-code`, null, { params: { version: o.version } }))} />
      )}
      {o.lines.length > 0 && <OrderStepsPanel orderId={o.order_id} version={o.version} lines={o.lines.length} />}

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

      <Panel title={`Handed over to the client (${p.deliveries?.length ?? 0})`} info={`The ${confirmed.toLowerCase()} pregnancies an administrator recorded as handed to the client. The order is Completed when they reach the number ordered; a handover voided in error opens it again.`}>
        {(p.deliveries ?? []).length === 0 ? (
          <p className="text-sm text-[#3F4758]">{toHandOver.length > 0 ? `${toHandOver.length} confirmed, none handed over yet.` : "None handed over yet."}</p>
        ) : (
          <ul className="space-y-2" aria-label="Handovers" data-handovers>
            {(p.deliveries ?? []).map((d) => (
              <li key={d.delivery_id} className="flex flex-wrap items-center gap-2 text-sm" data-handover={d.label}>
                <EntityLink to={d.kind === "transfer" ? paths.transfer(d.record_id) : seesInseminations ? `/insemination/${d.record_id}` : null}>{d.label}</EntityLink>
                <span className="text-[#3F4758]">handed over on {fmtDate(d.delivered_on)}{d.recorded_by ? `, recorded by ${d.recorded_by}` : ""}</span>
                {d.note && <span className="text-[#3F4758]">· {d.note}</span>}
                {admin && <button type="button" className={small} disabled={busy} onClick={() => voidHandover(d)}>Void</button>}
              </li>
            ))}
          </ul>
        )}
      </Panel>

      {o.lines.some((l) => l.purpose !== "Insemination") && (
        <OrderRecipientsPanel order={o} canMatch={getPermissions(user?.role).canViewRecords} />
      )}

      <OrderHistoryPanel orderId={o.order_id} version={o.version} />

      {o.lines.some((l) => l.purpose !== "Insemination") && <OrderEmbryosPanel order={o} />}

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

// ── Every embryo of the order and where it is now (DEC-204) ─────────────────────────────────────────────────────────

function OrderEmbryosPanel({ order }: { order: OrderDetail }) {
  const { user } = useAuth();
  const rows = order.embryos ?? [];
  const counts = new Map<string, number>();
  for (const e of rows) counts.set(e.status ?? "Status not recorded", (counts.get(e.status ?? "Status not recorded") ?? 0) + 1);
  const summary = [...counts.entries()].sort((a, b) => b[1] - a[1]).map(([status, n]) => `${n} ${status.toLowerCase()}`).join(" · ");
  return (
    <Panel title={`Embryos of this order (${rows.length})`}
      info="Every embryo made for one of this order's lines, or taken from the client's bank for it, and where each is now: from its own record.">
      {rows.length > 0 && <p className="mb-3 text-sm text-[#3F4758]" data-order-embryo-counts>{summary}</p>}
      <DataTable
        caption={`Embryos of ${orderName(order)}`}
        rows={rows}
        columns={orderEmbryoColumns(order.lines)}
        rowKey={(e) => e.embryo_id}
        rowHref={getPermissions(user?.role).canViewLab ? (e) => paths.embryo(e.embryo_id) : undefined}
        exportName={`ovulite-order-${order.order_id}-all-embryos`}
        initialSort={{ key: "embryo", dir: "asc" }}
        emptyTitle="No embryo recorded for this order yet"
      />
    </Panel>
  );
}

const orderEmbryoColumns = (lines: OrderLine[]): Column<OrderEmbryo>[] => [
  { key: "embryo", header: "Embryo", value: (e) => e.code ?? e.embryo_id, cell: (e) => <EmbryoLink id={e.embryo_id} /> },
  { key: "line", header: "Line", value: (e) => { const l = lines.find((x) => x.line_id === e.order_line_id); return l ? lineName(l) : null; } },
  { key: "status", header: "Now", value: (e) => e.status },
  { key: "stage", header: "Stage", align: "right", value: (e) => e.stage },
  { key: "grade", header: "Grade", align: "right", value: (e) => e.grade },
  { key: "made", header: "Made (IVF)", value: (e) => e.made_on, cell: (e) => fmtDate(e.made_on) },
  { key: "frozen", header: "Frozen on", value: (e) => e.freezing_date, cell: (e) => fmtDate(e.freezing_date) },
  {
    key: "thawed", header: "Thawed", value: (e) => e.thawed_on,
    cell: (e) => (e.thawed_on ? <>{fmtDate(e.thawed_on)}{e.thaw_survived === false ? " (did not survive)" : ""}</> : null),
  },
  { key: "location", header: "Where", value: (e) => e.location },
  {
    key: "transfer", header: "Transfer", value: (e) => e.transferred_on,
    cell: (e) => (e.transfer_id ? <><EntityLink to={paths.transfer(e.transfer_id)}>{e.transfer_label}</EntityLink> {fmtDate(e.transferred_on)}</> : null),
  },
  { key: "reason", header: "Why discarded", value: (e) => e.discarded_reason },
];

// ── The recipients prepared for the order (DEC-184) ─────────────────────────────────────────────────────────────

function OrderRecipientsPanel({ order, canMatch }: { order: OrderDetail; canMatch: boolean }) {
  const nameOf = useEmbryoNames();  // DEC-188: an embryo is named by its code
  const rows = order.recipients ?? [];
  const open = order.status === "New" || order.status === "In progress";
  return (
    <Panel title={`Recipients for this order (${rows.length})`}
      info={`The recipients evaluated for this order (choose the order in a recipient's evaluation) and those planned for one of its embryos.${order.recipient_breed ? ` The order asks for ${order.recipient_breed} recipients: another recorded breed is refused.` : ""} Matching opens on the order's own embryos and these recipients.`}>
      {open && canMatch && (
        <p className="mb-3 text-sm">
          <Link className="font-semibold underline underline-offset-4" to={`/matching?order=${order.order_id}`} data-order-matching={order.order_id}>Find recipients in Matching</Link>
          <span className="text-[#3F4758]"> for this order's embryos{order.recipient_breed ? `, ${order.recipient_breed} recipients` : ""}.</span>
        </p>
      )}
      <DataTable
        caption={`Recipients for ${orderName(order)}`}
        rows={rows}
        rowKey={(r) => r.recipient_id}
        rowHref={(r) => paths.recipient(r.recipient_id)}
        searchable={false}
        emptyTitle="No recipient prepared for this order yet"
        columns={[
          { key: "tag", header: "Recipient", value: (r) => r.tag },
          { key: "breed", header: "Breed", value: (r) => r.breed },
          { key: "farm", header: "Farm", value: (r) => r.farm },
          { key: "evaluated", header: "Evaluated for it", value: (r) => r.evaluation?.evaluated_on ?? null,
            cell: (r) => (r.evaluation ? [fmtDate(r.evaluation.evaluated_on), r.evaluation.eligibility, r.evaluation.cl_mm != null ? `CL ${r.evaluation.cl_mm} mm` : null,
              r.evaluation.bcs != null ? `BCS ${r.evaluation.bcs}` : null].filter(Boolean).join(" · ") : "Not for this order") },
          { key: "plan", header: "Planned transfer", value: (r) => r.plan?.planned_on ?? null,
            cell: (r) => (r.plan ? `${fmtDate(r.plan.planned_on)}, embryo ${nameOf(r.plan.embryo_id)}${r.plan.status === "Done" ? ", carried out" : ""}` : "None") },
        ]}
      />
    </Panel>
  );
}

// ── Handing over and the order's history (DEC-175) ──────────────────────────────────────────────────────────────

const todayIso = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };

/** DEC-182: an order cancelled, or closed with fewer pregnancies than ordered, decides each of its embryos still in the
 *  programme: a frozen one (never thawed) kept in the bank for the client, or discarded with the order's reason. */
function EndOrderForm({ order, ending, onDone, onCancel }: {
  order: OrderDetail; ending: "Cancelled" | "Closed"; onDone: () => void; onCancel: () => void;
}) {
  const embryos = order.open_embryos ?? [];
  const [reason, setReason] = useState("");
  const [fates, setFates] = useState<Record<number, string>>(() => Object.fromEntries(embryos.filter((e) => e.fates.length === 1).map((e) => [e.embryo_id, e.fates[0]])));
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const closing = ending === "Closed";
  const undecided = embryos.filter((e) => !fates[e.embryo_id]).length;
  const discarding = embryos.filter((e) => fates[e.embryo_id] === "Discard").length;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (discarding && !(confirmAction(`Discard ${discarding} embryo${discarding === 1 ? "" : "s"} of ${orderName(order)}? A discarded embryo is final.`))) return;
    setSaving(true);
    setError("");
    try {
      await api.put(`/orders/${order.order_id}`, {
        status: ending, ...(closing ? { close_reason: reason.trim() } : { cancel_reason: reason.trim() }),
        ...(embryos.length ? { embryo_fates: embryos.map((x) => ({ embryo_id: x.embryo_id, fate: fates[x.embryo_id] })) } : {}),
      }, { params: { version: order.version } });
      onDone();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4" aria-label={closing ? "Close the order, partly delivered" : "Cancel the order"} data-end-order={ending}>
      <p className="text-sm text-[#3F4758]">
        {closing
          ? `The order ends with ${order.progress.delivered ?? "an uncounted number"} of the ${order.pregnancies_ordered ?? "unrecorded number"} pregnancies ordered, the client accepting them. It can be reopened as a correction.`
          : "Cancelling is final: the order takes no more work."}
      </p>
      <Field label={closing ? "Why it closes short" : "Why it is cancelled"} required>
        <input id="end_reason" className={control} value={reason} minLength={3} maxLength={500} onChange={(e) => setReason(e.target.value)} required />
      </Field>
      {embryos.length > 0 && (
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm font-semibold">The order's embryos still here ({embryos.length}) <span aria-hidden className="text-[#9d3730]">*</span></legend>
          <p className="text-xs text-[#3F4758]">A frozen embryo can stay in the bank for the client; a fresh or thawed one is discarded (freeze a fresh one first to keep it). A planned transfer of one is cancelled with the order.</p>
          {embryos.map((x) => (
            <label key={x.embryo_id} className="flex flex-wrap items-center gap-2 text-sm" data-end-embryo={x.embryo_id}>
              <Link className="font-medium underline-offset-4 hover:underline" to={paths.embryo(x.embryo_id)}>Embryo {x.embryo_id}</Link>
              <span className="text-[#3F4758]">{x.status}{x.straw_label ? `, straw ${x.straw_label}` : ""}{x.planned ? ", planned for a transfer" : ""}</span>
              <select className={`${control} w-auto`} aria-label={`Embryo ${x.embryo_id}`} value={fates[x.embryo_id] ?? ""} required onChange={(e) => setFates((f) => ({ ...f, [x.embryo_id]: e.target.value }))}>
                {x.fates.length > 1 && <option value="">Choose</option>}
                {x.fates.map((f) => <option key={f} value={f}>{f === "Keep" ? "Keep in the bank" : "Discard"}</option>)}
              </select>
            </label>
          ))}
        </fieldset>
      )}
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      <div className="flex gap-2">
        <button type="submit" className={button} disabled={saving || reason.trim().length < 3 || undecided > 0}>
          {saving ? "Saving…" : closing ? "Close the order" : "Cancel the order"}
        </button>
        <button type="button" className={button} onClick={onCancel}>Back</button>
      </div>
    </form>
  );
}

function HandOverForm({ order, records, confirmed, onDone, onCancel }: {
  order: OrderDetail; records: LinkedRecord[]; confirmed: string; onDone: () => void; onCancel: () => void;
}) {
  const [chosen, setChosen] = useState<string[]>([]);
  const [day, setDay] = useState(todayIso());
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const key = (r: LinkedRecord) => `${r.kind}:${r.record_id}`;
  const toggle = (k: string) => setChosen((c) => (c.includes(k) ? c.filter((x) => x !== k) : [...c, k]));

  async function submit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError("");
    const ids = (kind: string) => chosen.filter((k) => k.startsWith(`${kind}:`)).map((k) => Number(k.split(":")[1]));
    try {
      await api.post(`/orders/${order.order_id}/deliveries`, { transfer_ids: ids("transfer"), cycle_ids: ids("insemination"), delivered_on: day, note: note.trim() || null });
      onDone();
    } catch (err) {
      setError(errorText(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4" aria-label="Hand over confirmed pregnancies">
      <p className="text-sm text-[#3F4758]">
        Only pregnancies {confirmed.toLowerCase()} under the order's definition are listed. The order is Completed once those handed over
        reach the {order.pregnancies_ordered ?? "unrecorded number"} ordered.
      </p>
      <fieldset className="space-y-1.5">
        <legend className="mb-1 text-sm font-semibold">Pregnancies handed over <span aria-hidden className="text-[#9d3730]">*</span></legend>
        {records.map((r) => (
          <label key={key(r)} className="flex items-start gap-2 text-sm" data-hand-over-record={r.label}>
            <input type="checkbox" className="mt-1" checked={chosen.includes(key(r))} onChange={() => toggle(key(r))} />
            <span><span className="font-medium">{r.label}</span> <span className="text-[#3F4758]">{r.detail}</span></span>
          </label>
        ))}
      </fieldset>
      <Field label="Handed over on" required>
        <input id="handover_day" type="date" className={control} value={day} max={todayIso()} onChange={(e) => setDay(e.target.value)} required />
      </Field>
      <Field label="Note" hint="Optional: where, to whom">
        <input id="handover_note" className={control} value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
      </Field>
      {error && <p role="alert" className="text-sm text-[#9d3730]">{error}</p>}
      <div className="flex gap-2">
        <button type="submit" className={button} disabled={saving || chosen.length === 0 || !day}>{saving ? "Saving…" : `Record the handover (${chosen.length})`}</button>
        <button type="button" className={button} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

// ── What comes next on this order, each with the button that starts it (DEC-178) ──────────────────────────────────

interface StepRow { key: string; step: string; title: string; detail: string; team: string; state: string; link: string;
  due_on: string | null; assigned_to_name: string | null; order_id: number }
interface StartRow { order_id: number; kind: string; planned_on: string; state: string; link?: string; assigned_to_name: string | null;
  line_id?: number | null; donors?: string[] }

function NextSteps({ orderId }: { orderId: number }) {
  const w = useApiQuery<{ orders_to_start?: StartRow[]; order_steps?: StepRow[] }>(`orders:next:${orderId}`,
    (signal) => api.get("/vet/worklist", { signal }).then((r) => r.data));
  const starts = (w.data?.orders_to_start ?? []).filter((r) => r.order_id === orderId);
  const steps = (w.data?.order_steps ?? []).filter((r) => r.order_id === orderId && !["shortfall", "discard", "tell", "handover", "complete", "not_started", "unconfirmed"].includes(r.step));
  if (!w.data || (!starts.length && !steps.length)) return null;
  const rows = [
    ...starts.map((r) => ({ key: `start:${r.order_id}:${r.line_id ?? ""}`,
      title: r.kind === "OPU" && r.donors?.length ? `OPU to start: donor ${r.donors[0]}` : `${r.kind} to start`, who: r.assigned_to_name ? `for ${r.assigned_to_name}` : "the veterinarians",
      when: r.planned_on, state: r.state, link: r.link || `/orders/${r.order_id}`, action: stepAction("start", r.link ?? "", r.kind) })),
    ...steps.map((r) => ({ key: r.key, title: r.title, who: r.assigned_to_name ? `for ${r.assigned_to_name}` : `the ${r.team === "Team" ? "team" : r.team.toLowerCase()}`,
      when: r.due_on, state: r.state, link: r.link, action: stepAction(r.step, r.link) })),
  ];
  return (
    <Panel title="Next step" info="What this order waits for now, and whose it is. The button opens the work's own form with the order's details already filled in; the same steps are on each person's bell and worklist.">
      <ul className="space-y-2" data-next-steps>
        {rows.map((r) => (
          <li key={r.key} className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-white/70 px-3 py-2" data-next-step={r.key}>
            <span className="text-sm">
              <span className="font-semibold">{r.title}</span>
              <span className="text-[#3F4758]"> · {r.who}{r.when ? ` · ${r.state === "overdue" ? "overdue since" : "due"} ${fmtDate(r.when)}` : ""}</span>
            </span>
            <Link to={r.link} className="inline-flex h-9 items-center rounded-xl bg-[#2E3645] px-3 text-sm font-semibold text-[#EAF1F1]">{r.action}</Link>
          </li>
        ))}
      </ul>
    </Panel>
  );
}

// ── The order's follow-up (DEC-176) ────────────────────────────────────────────────────────────────────────────

type Act = (run: () => Promise<unknown>) => Promise<void>;

function ShortfallPanel({ order, sf, admin, busy, act }: { order: OrderDetail; sf: Shortfall; admin: boolean; busy: boolean; act: Act }) {
  const [planning, setPlanning] = useState(false);
  if (sf.plan === "Another insemination") {
    return (
      <Panel title={`Short by ${sf.short}`} info="The order's inseminations (confirmed, or still awaiting a check) cannot give the pregnancies ordered. The only way to make it up is to inseminate another cow, so nothing is chosen here: the veterinarians are asked for it on their bell and worklist.">
        <p className="text-sm" data-shortfall data-shortfall-plan>The inseminations can give {sf.on_the_way} of the {sf.ordered} pregnancies ordered. The veterinarians are asked to inseminate {sf.short === 1 ? "another cow" : `${sf.short} more cows`}: see Next step.</p>
      </Panel>
    );
  }
  const usable = sf.frozen + (sf.client_frozen ?? 0);  // DEC-201: the order's, and the client's own that no order holds
  const choose = (body: Record<string, unknown>) => act(() => api.post(`/orders/${order.order_id}/shortfall`, body, { params: { version: order.version } }));
  return (
    <Panel title={`Short by ${sf.short}`} info="The pregnancies the order's running work cannot give: the confirmed ones, those awaiting a check and the embryos ready to transfer fall short of the number ordered. An administrator chooses how it is made up: the order's frozen embryos, then the client's own that no other order holds (only as many as it is short by; they become this order's), which the veterinarians thaw and transfer, or another OPU, whose IVF, embryos and transfer follow as before.">
      <div className="space-y-3 text-sm" data-shortfall>
        <p>The running work gives {sf.on_the_way} of the {sf.ordered} pregnancies ordered{sf.ready ? `, ${sf.ready} of them embryos ready to transfer` : ""}{sf.planned ? `, ${sf.planned} planned for a recipient` : ""}. {sf.frozen} of the order's embryos are frozen in the bank{!sf.plan && sf.client_frozen ? `, and the client has ${sf.client_frozen} more there that no order holds` : ""}.</p>
        {sf.laboratory_busy && <p className="text-[#3F4758]">Work of this order is still in the laboratory: its embryos may make up the number.</p>}
        {!!sf.ended_rounds && <p className="text-[#3F4758]" data-ended-rounds>{sf.ended_rounds === 1 ? "One OPU or IVF batch" : `${sf.ended_rounds} OPU sessions or IVF batches`} of this order ended in the laboratory with nothing to go on (no usable oocyte, or no embryo developed).</p>}
        {sf.plan === "Frozen embryos" && <p data-shortfall-plan>Chosen: the order's frozen embryos. The veterinarians are asked to thaw and transfer them.</p>}
        {sf.plan === "Another OPU" && <p data-shortfall-plan>Chosen: another OPU, on {fmtDate(sf.another_opu_on)}. The team is asked to record it.</p>}
        {admin && (
          <div className="flex flex-wrap gap-2">
            <button type="button" className={button} disabled={busy || usable === 0} onClick={() => void choose({ plan: "Frozen embryos" })} data-use-frozen>
              Use frozen embryos ({usable})
            </button>
            <button type="button" className={button} disabled={busy} onClick={() => setPlanning(true)} data-plan-opu>Plan another OPU</button>
          </div>
        )}
      </div>
      {planning && (
        <Modal title={`Another OPU for ${orderName(order)}`} onClose={() => setPlanning(false)}>
          <AnotherOpuForm onCancel={() => setPlanning(false)} onSave={(body) => { setPlanning(false); void choose(body); }} />
        </Modal>
      )}
    </Panel>
  );
}

function AnotherOpuForm({ onSave, onCancel }: { onSave: (body: Record<string, unknown>) => void; onCancel: () => void }) {
  const staff = useApiQuery<StaffAccount[]>("orders:staff-accounts", (signal) => fetchAllPages<StaffAccount>("/admin/users", {}, 100, 20, signal));
  const [day, setDay] = useState("");
  const [person, setPerson] = useState("");
  const people = (staff.data ?? []).filter((a) => a.active && WORK_ROLES.includes(a.role ?? ""));
  return (
    <form className="space-y-4" aria-label="Plan another OPU" onSubmit={(e) => { e.preventDefault(); onSave({ plan: "Another OPU", opu_on: day, for_id: person ? Number(person) : null }); }}>
      <p className="text-sm text-[#3F4758]">A new round: the OPU goes on the worklist of the team, marked for the one you choose, until it is recorded on the order.</p>
      <Field label="OPU planned on" required>
        <input id="another_opu_on" type="date" className={control} value={day} min={todayIso()} onChange={(e) => setDay(e.target.value)} required autoFocus />
      </Field>
      <Field label="For" hint="Empty: anyone on the team">
        <select id="another_opu_for" className={control} value={person} onChange={(e) => setPerson(e.target.value)}>
          <option value="">{staff.loading && !staff.data ? "Loading…" : "Anyone on the team"}</option>
          {people.map((a) => <option key={a.user_id} value={a.user_id}>{a.full_name || a.username} ({ROLE_NAME[a.role ?? ""] ?? a.role})</option>)}
        </select>
      </Field>
      <div className="flex gap-2">
        <button type="submit" className={button} disabled={!day}>Plan the OPU</button>
        <button type="button" className={button} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

/** A Pakistani number written 03xx goes to WhatsApp as 923xx. */
const whatsAppNumber = (phone: string) => { const d = phone.replace(/\D/g, ""); return d.startsWith("0") ? `92${d.slice(1)}` : d; };

function LeftoverPanel({ order, lo, admin, lab, busy, act }: { order: OrderDetail; lo: Leftover; admin: boolean; lab: boolean; busy: boolean; act: Act }) {
  const n = lo.embryos.length;
  const since = lo.embryos.map((e) => e.since).sort()[0];
  // DEC-187: the words as sent (the administrator may change them first) and how, kept with "Client told".
  const [words, setWords] = useState(lo.message ?? "");
  const [way, setWay] = useState("");
  const told = () => void act(() => api.post(`/orders/${order.order_id}/leftover/told`, { way, text: words.trim() }, { params: { version: order.version } }));
  const discard = () => {
    if (!confirmAction(`Discard these ${n} embryos? The order keeps no storage. Discarding is final, and the reason is written for you.`)) return;
    void act(() => api.post(`/orders/${order.order_id}/leftover/discard`, { embryo_ids: lo.embryos.map((e) => e.embryo_id) }));
  };
  return (
    <Panel title="Embryos left over without storage" info="This order keeps no embryos frozen (storage 0 months): the fresh embryos left the day after the transfer are discarded by the laboratory, and an administrator tells the client.">
      <div className="space-y-3 text-sm" data-leftover>
        {n > 0 ? (
          <p>
            {n === 1 ? "1 embryo" : `${n} embryos`} left after the transfer of {fmtDate(since)}:{" "}
            {lo.embryos.map((e, i) => <span key={e.embryo_id}>{i ? ", " : ""}<EmbryoLink id={e.embryo_id} /></span>)}.
          </p>
        ) : <p>No embryo is left over now.</p>}
        {lab && n > 0 && <button type="button" className={button} disabled={busy} onClick={discard} data-discard-leftover>Discard these {n}</button>}
        {lo.to_tell > 0 && admin && lo.message && (
          <div className="space-y-2" data-tell-client>
            <p className="font-semibold">Tell the client</p>
            <Field label="The message" required hint="Kept as sent with Client told">
              <textarea id="client_message" className={`${control} h-24 py-2`} value={words} maxLength={2000} onChange={(e) => setWords(e.target.value)} required data-client-message />
            </Field>
            <div className="flex flex-wrap gap-2">
              {lo.client_phone && <a className={button} href={`https://wa.me/${whatsAppNumber(lo.client_phone)}?text=${encodeURIComponent(words)}`} target="_blank" rel="noreferrer" onClick={() => setWay("WhatsApp")}>WhatsApp</a>}
              {lo.client_email && <a className={button} href={`mailto:${lo.client_email}?subject=${encodeURIComponent(`Your order ${orderName(order)}`)}&body=${encodeURIComponent(words)}`} onClick={() => setWay("Email")}>Email</a>}
            </div>
            <div className="flex flex-wrap items-end gap-2">
              <Field label="How the client was told" required>
                <select id="client_told_way" className={control} value={way} onChange={(e) => setWay(e.target.value)} required>
                  <option value="">Choose how</option>
                  {TOLD_WAYS.map((w) => <option key={w} value={w}>{w}</option>)}
                </select>
              </Field>
              <button type="button" className={button} disabled={busy || !way || !words.trim()} onClick={told} data-client-told>Client told</button>
            </div>
            {!lo.client_phone && !lo.client_email && <p className="text-[#3F4758]">No phone or email is recorded for this client.</p>}
          </div>
        )}
        {lo.to_tell > 0 && !admin && <p className="text-[#3F4758]">An administrator is to tell the client.</p>}
        {lo.told_on && (
          <div className="space-y-1 text-[#3F4758]" data-client-told-record>
            <p>Client told on {fmtDate(lo.told_on)}{lo.told_by ? ` by ${lo.told_by}` : ""}{lo.told_way ? ` (${lo.told_way})` : ""}.</p>
            {lo.told_text && <p className="whitespace-pre-wrap rounded-xl bg-white/70 px-3 py-2" data-client-told-text>{lo.told_text}</p>}
          </div>
        )}
      </div>
    </Panel>
  );
}

// DEC-191: the client's tracking ID, to copy and send; the client follows the order on /track without signing in.
function TrackingPanel({ order, busy, onReplace }: { order: OrderDetail; busy: boolean; onReplace: () => void }) {
  const [copied, setCopied] = useState<"" | "id" | "link">("");
  const [copyError, setCopyError] = useState("");
  const code = order.tracking_code ?? "";
  const link = `${window.location.origin}/track#${code}`;
  const message = `Your Ovulite order ${order.code ?? ""}: follow its progress at ${link} (tracking ID ${code}).`;
  const copy = (what: "id" | "link", text: string) => {
    setCopyError("");
    navigator.clipboard.writeText(text).then(() => setCopied(what),
      () => setCopyError("This browser did not allow copying: select the ID and copy it by hand."));
  };
  const replace = () => {
    if (confirmAction(`Make a new tracking ID for ${orderName(order)}? The one the client has stops working at once.`)) onReplace();
  };
  return (
    <div data-tracking><Panel title="Tracking ID for the client"
      info="The client enters it on the website's Track your order page to see the order's stages, without signing in. It shows no names, animals or laboratory counts. Only administrators see it.">
      <div className="flex flex-wrap items-center gap-2">
        <code className="rounded-lg bg-[#EAF1F1] px-3 py-1.5 text-sm font-semibold tracking-wide text-[#2E3645]" data-tracking-code>{code}</code>
        <button type="button" className={button} onClick={() => copy("id", code)} data-copy-tracking>{copied === "id" ? "Copied" : "Copy ID"}</button>
        <button type="button" className={button} onClick={() => copy("link", link)} data-copy-tracking-link>{copied === "link" ? "Copied" : "Copy link"}</button>
        <a className={button} href={`https://wa.me/?text=${encodeURIComponent(message)}`} target="_blank" rel="noreferrer" data-share-tracking>WhatsApp</a>
        <button type="button" className={button} onClick={replace} disabled={busy} data-replace-tracking>Make a new ID</button>
      </div>
      {copyError && <p role="alert" className="mt-2 text-xs text-[#9d3730]">{copyError}</p>}
    </Panel></div>
  );
}

// DEC-189: where each line stands, worked out on the server from its records (GET /orders/{id}/steps).
type StepState = "done" | "now" | "waiting" | "ended";
interface OrderStep { key: string; label: string; state: StepState; on: string | null; who: string | null; detail: string | null }
const STEP_WORD: Record<StepState, string> = { done: "Done", now: "Next", waiting: "Waiting", ended: "Ended" };
const STEP_MARK: Record<StepState, string> = {
  done: "border-[#35748a] bg-[#35748a] text-white",
  now: "border-[#7a5a12] bg-white text-[#7a5a12] ring-2 ring-[#7a5a12]/30",
  waiting: "border-dashed border-[#757F99] bg-white text-[#3F4758]",
  ended: "border-[#3F4758] bg-[#EAF1F1] text-[#3F4758]",
};

function OrderStepsPanel({ orderId, version, lines }: { orderId: number; version: number; lines: number }) {
  const q = useApiQuery<{ lines: { line_id: number; line_number: number | null; steps: OrderStep[] }[] }>(
    `orders:${orderId}:steps:${version}`, (signal) => api.get(`/orders/${orderId}/steps`, { signal }).then((r) => r.data));
  return (
    <Panel title="Where each line stands" info="Each step from the line's own records: done, the next one, waiting, or ended when the records leave nothing to go on (no usable oocyte, no embryo, no pregnancy to confirm). The day and who recorded it come from the records and the audit trail.">
      {q.error && !q.data ? <ErrorState message={q.error} onRetry={q.reload} />
        : !q.data ? <LoadingSkeleton rows={2} label="Loading the steps" />
          : (
            <div className="space-y-5" data-order-steps>
              {q.data.lines.map((line) => (
                <section key={line.line_id} aria-label={`Line ${line.line_number ?? line.line_id}`} data-line-steps={line.line_id}>
                  {lines > 1 && <h3 className="mb-2 text-sm font-semibold text-[#2E3645]">Line {line.line_number ?? line.line_id}</h3>}
                  <ol className="flex flex-wrap gap-x-1 gap-y-3">
                    {line.steps.map((step, i) => (
                      <li key={step.key} className="flex min-w-[7.5rem] max-w-[10rem] flex-1 items-start gap-2" data-step={step.key} data-step-state={step.state}>
                        <span aria-hidden className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-[11px] font-semibold ${STEP_MARK[step.state]}`}>
                          {step.state === "done" ? <CheckCircle2 className="h-4 w-4" /> : i + 1}
                        </span>
                        <span className="min-w-0 text-xs leading-snug">
                          <span className="block font-semibold text-[#2E3645]">{step.label}</span>
                          <span className="block text-[#3F4758]">{STEP_WORD[step.state]}{step.on ? ` · ${fmtDate(step.on)}` : ""}</span>
                          {step.who && <span className="block text-[#3F4758]">by {step.who}</span>}
                          {step.detail && <span className="block text-[#3F4758]">{step.detail}</span>}
                        </span>
                      </li>
                    ))}
                  </ol>
                </section>
              ))}
            </div>
          )}
    </Panel>
  );
}

function OrderHistoryPanel({ orderId, version }: { orderId: number; version: number }) {
  const q = useApiQuery<{ events: OrderEvent[] }>(`orders:${orderId}:history:${version}`, (signal) =>
    api.get<{ events: OrderEvent[] }>(`/orders/${orderId}/history`, { signal }).then((r) => r.data));
  const items: TimelineItem[] = (q.data?.events ?? []).map((e, i) => ({
    id: `${i}`, date: e.on, title: e.what, tone: EVENT_TONE[e.kind] ?? "neutral", href: e.link ?? undefined,
    detail: [e.detail, e.who ? `Recorded by ${e.who}` : null].filter(Boolean).join(" · ") || undefined,
  }));
  return (
    <Panel title="History" info="What happened to the order, from its records: the order, the laboratory, the transfers, their checks and the handovers, with who recorded each.">
      {q.error && !q.data ? <ErrorState message={q.error} onRetry={q.reload} />
        : !q.data ? <LoadingSkeleton rows={4} label="Loading the history" />
          : <div data-order-history><Timeline items={items} /></div>}
    </Panel>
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
  { key: "embryo", header: "Embryo", value: (e) => e.embryo_id, cell: (e) => <EmbryoLink id={e.embryo_id} /> },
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
                    {r.handed_over_on && <StatusBadge tone="positive">Handed over {fmtDate(r.handed_over_on)}</StatusBadge>}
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
