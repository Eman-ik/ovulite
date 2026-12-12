import { useState, useEffect, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { goneOn } from "@/lib/animalStatus";
import { useUnsavedWork } from "@/lib/unsavedWork";
import api, { fetchAllPages } from "@/lib/api";
import SitePicker from "@/components/SitePicker";
import ListSelect from "@/components/common/ListSelect";
import OrderLineSelect from "@/components/common/OrderLineSelect";
import { useOpenOrderLines, type OpenOrderLine, type OrderLinked } from "@/lib/resources";
import { SortedSexSelect } from "@/components/common/SortedSexSelect";
import type {
  PaginatedResponse,
  OPUSession,
  IVFBatch,
  IVMBatch,
  Donor,
  Sire,
  Technician,
} from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { FindInList } from "@/components/common/FindInList";
import { useFind } from "@/lib/useFind";
import { Textarea } from "@/components/ui/textarea";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import {
  FlaskConical,
  TestTube,
  Plus,
  Pencil,
  Trash2,
  ChevronLeft,
  ChevronRight,
  Loader2,
  X,
} from "lucide-react";

const PAGE_SIZE = 25;

function getApiErrorMessage(err: unknown): string {
  const strip = (msg: string) => msg.replace(/^Value error,\s*/i, "");
  if (err && typeof err === "object" && "response" in err) {
    const response = (err as { response?: { data?: { detail?: unknown } } }).response;
    const detail = response?.data?.detail;
    if (typeof detail === "string") return strip(detail);
    if (Array.isArray(detail) && detail[0]?.msg) return strip(String(detail[0].msg));
  }
  return err instanceof Error ? err.message : "Something went wrong";
}

function formatRate(value: number | null): string {
  return value == null ? "—" : `${(value * 100).toFixed(1)}%`;
}

/* ─── Page ──────────────────────────────────────────────── */

export default function OPUIVFPage() {
  // Opened from an order's step (DEC-178): ?ivf_opu= opens the IVF batch form for that session, its IVM chosen.
  const [params] = useSearchParams();
  const ivfFor = Number(params.get("ivf_opu")) || null;
  const [activeTab, setActiveTab] = useState<"opu" | "ivf">(ivfFor ? "ivf" : "opu");

  const [donors, setDonors] = useState<Donor[]>([]);
  const [sires, setSires] = useState<Sire[]>([]);
  const [technicians, setTechnicians] = useState<Technician[]>([]);

  useEffect(() => {
    Promise.all([
      api.get<PaginatedResponse<Donor>>("/donors/", { params: { page_size: 100 } }),
      api.get<PaginatedResponse<Sire>>("/sires/", { params: { page_size: 100 } }),
      api.get<PaginatedResponse<Technician>>("/technicians/", { params: { page_size: 100 } }),
    ]).then(([donorRes, sireRes, techRes]) => {
      setDonors(donorRes.data.items);
      setSires(sireRes.data.items);
      setTechnicians(techRes.data.items);
    });
  }, []);

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-3">
        <div className="rounded-lg bg-primary/15 p-2">
          <FlaskConical className="h-6 w-6 text-primary" />
        </div>
        <div>
          <h1 className="text-2xl font-bold">OPU & IVF Batches</h1>
          <p className="text-sm text-muted-foreground">
            Ovum-pickup sessions and the laboratory IVF batches produced from them
          </p>
        </div>
      </div>

      <Tabs value={activeTab} onValueChange={(v) => setActiveTab(v as "opu" | "ivf")}>
        <TabsList>
          <TabsTrigger value="opu">OPU Sessions</TabsTrigger>
          <TabsTrigger value="ivf">IVF Batches</TabsTrigger>
        </TabsList>

        <TabsContent value="opu">
          <OPUSessionsTab donors={donors} technicians={technicians} />
        </TabsContent>

        <TabsContent value="ivf">
          <IVFBatchesTab technicians={technicians} sires={sires} openFor={ivfFor} />
        </TabsContent>
      </Tabs>
    </div>
  );
}

/* ─── OPU Sessions tab ──────────────────────────────────── */

function OPUSessionsTab({ donors, technicians }: { donors: Donor[]; technicians: Technician[] }) {
  const [items, setItems] = useState<OPUSession[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(0);
  const [filterDonor, setFilterDonor] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [refreshNonce, setRefreshNonce] = useState(0);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<OPUSession | null>(null);

  // Loading while the last settled request is for another page, filter or refresh (saving bumps refreshNonce).
  // State changes only when a request settles, and a superseded request is ignored.
  const requestKey = `${page}|${filterDonor}|${refreshNonce}`;
  const [settledKey, setSettledKey] = useState<string | null>(null);
  const loading = settledKey !== requestKey;

  useEffect(() => {
    let cancelled = false;
    const params: Record<string, string | number> = { page, page_size: PAGE_SIZE };
    if (filterDonor) params.donor_id = filterDonor;
    api
      .get<PaginatedResponse<OPUSession>>("/opu-sessions/", { params })
      .then((res) => {
        if (cancelled) return;
        setItems(res.data.items);
        setTotal(res.data.total);
        setPages(res.data.pages);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(getApiErrorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setSettledKey(requestKey);
      });
    return () => {
      cancelled = true;
    };
  }, [page, filterDonor, requestKey]);

  // Voided, never deleted (SRS FR2.47): the session is kept with the reason and left out of every list and count.
  const handleDelete = async (s: OPUSession) => {
    const reason = window.prompt(`Void OPU session #${s.opu_id} (${s.donor_tag ?? s.donor_id}, ${s.opu_date}) as entered in error? It stays in the records for administrators. Why?`);
    if (!reason?.trim()) return;
    try {
      await api.delete(`/opu-sessions/${s.opu_id}`, { params: { reason: reason.trim() } });
      setRefreshNonce((n) => n + 1);
    } catch (err) {
      alert(getApiErrorMessage(err));
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-muted-foreground">{total} total OPU sessions</p>
        <div className="flex flex-wrap gap-2">
          <Select aria-label="Donor" value={filterDonor} onChange={(e) => { setFilterDonor(e.target.value); setPage(1); }}>
            <option value="">All Donors</option>
            {donors.map((d) => (
              <option key={d.donor_id} value={d.donor_id}>{d.tag_id}</option>
            ))}
          </Select>
          <Button onClick={() => { setEditing(null); setModalOpen(true); }}>
            <Plus className="mr-2 h-4 w-4" />
            New OPU Session
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">{error}</div>
      )}

      <Card>
        <CardContent className="p-0">
          {loading ? (
            <div className="flex h-40 items-center justify-center">
              <Loader2 className="h-6 w-6 animate-spin text-primary" />
            </div>
          ) : items.length === 0 ? (
            <div className="flex h-40 flex-col items-center justify-center text-muted-foreground">
              <p>No OPU sessions found</p>
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-16">#</TableHead>
                  <TableHead>Donor</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Technician</TableHead>
                  <TableHead>Follicles</TableHead>
                  <TableHead>Recovered</TableHead>
                  <TableHead>Viable</TableHead>
                  <TableHead>Recovery Rate</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((s) => (
                  <TableRow key={s.opu_id}>
                    <TableCell className="font-mono text-xs">{s.opu_id}</TableCell>
                    <TableCell>{s.donor_tag ?? s.donor_id}</TableCell>
                    <TableCell>{s.opu_date}</TableCell>
                    <TableCell>{s.technician_name ?? "—"}</TableCell>
                    <TableCell>{s.total_follicles ?? "—"}</TableCell>
                    <TableCell>{s.oocytes_recovered ?? "—"}</TableCell>
                    <TableCell>{s.viable_oocytes ?? "—"}</TableCell>
                    <TableCell>
                      {s.recovery_rate == null ? (
                        <span className="text-muted-foreground">—</span>
                      ) : (
                        <Badge variant="secondary">{formatRate(s.recovery_rate)}</Badge>
                      )}
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="flex justify-end gap-1">
                        <Button variant="ghost" size="sm" aria-label={`Edit OPU session ${s.opu_id}`} onClick={() => { setEditing(s); setModalOpen(true); }}>
                          <Pencil className="h-4 w-4" />
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => handleDelete(s)} title="Void as entered in error" aria-label="Void as entered in error">
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {pages > 1 && (
        <Pagination page={page} pages={pages} total={total} onPageChange={setPage} />
      )}

      {modalOpen && (
        <OPUSessionModal
          donors={donors}
          technicians={technicians}
          editing={editing}
          onClose={() => setModalOpen(false)}
          onSaved={() => { setModalOpen(false); setRefreshNonce((n) => n + 1); }}
        />
      )}
    </div>
  );
}

/* ─── IVF Batches tab ───────────────────────────────────── */

function IVFBatchesTab({ technicians, sires, openFor }: { technicians: Technician[]; sires: Sire[]; openFor?: number | null }) {
  const [items, setItems] = useState<IVFBatch[]>([]);
  const [opuSessions, setOpuSessions] = useState<OPUSession[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(0);
  const [filterOpu, setFilterOpu] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [refreshNonce, setRefreshNonce] = useState(0);

  const [modalOpen, setModalOpen] = useState(Boolean(openFor))  // DEC-178: opened for a session of an order;
  const [editing, setEditing] = useState<IVFBatch | null>(null);
  const presetOpu = openFor ?? null;

  useEffect(() => {
    // Every session, newest first: the first page alone left a new session out of the form (found 10 December).
    fetchAllPages<OPUSession>("/opu-sessions/")
      .then((rows) => setOpuSessions([...rows].sort((x, y) => (y.opu_date ?? "").localeCompare(x.opu_date ?? "") || y.opu_id - x.opu_id)));
  }, [refreshNonce]);

  // Loading while the last settled request is for another page, filter or refresh (saving bumps refreshNonce).
  // State changes only when a request settles, and a superseded request is ignored.
  const requestKey = `${page}|${filterOpu}|${refreshNonce}`;
  const [settledKey, setSettledKey] = useState<string | null>(null);
  const loading = settledKey !== requestKey;

  useEffect(() => {
    let cancelled = false;
    const params: Record<string, string | number> = { page, page_size: PAGE_SIZE };
    if (filterOpu) params.opu_id = filterOpu;
    api
      .get<PaginatedResponse<IVFBatch>>("/ivf-batches/", { params })
      .then((res) => {
        if (cancelled) return;
        setItems(res.data.items);
        setTotal(res.data.total);
        setPages(res.data.pages);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(getApiErrorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setSettledKey(requestKey);
      });
    return () => {
      cancelled = true;
    };
  }, [page, filterOpu, requestKey]);

  // Voided, never deleted (SRS FR2.47): the batch is kept with the reason and left out of every list and count.
  const handleDelete = async (b: IVFBatch) => {
    const reason = window.prompt(`Void IVF batch #${b.ivf_batch_id} as entered in error? It stays in the records for administrators. Why?`);
    if (!reason?.trim()) return;
    try {
      await api.delete(`/ivf-batches/${b.ivf_batch_id}`, { params: { reason: reason.trim() } });
      setRefreshNonce((n) => n + 1);
    } catch (err) {
      alert(getApiErrorMessage(err));
    }
  };

  const opuLabel = (s: OPUSession) => [s.donor_tag ?? `Donor ${s.donor_id}`, s.opu_date, (s as OPUSession & OrderLinked).order_label].filter(Boolean).join(" · ");

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-sm text-muted-foreground">{total} total IVF batches</p>
        <div className="flex flex-wrap gap-2">
          <Select aria-label="OPU session" value={filterOpu} onChange={(e) => { setFilterOpu(e.target.value); setPage(1); }}>
            <option value="">All OPU Sessions</option>
            {opuSessions.map((s) => (
              <option key={s.opu_id} value={s.opu_id}>{opuLabel(s)}</option>
            ))}
          </Select>
          <Button onClick={() => { setEditing(null); setModalOpen(true); }} disabled={opuSessions.length === 0}>
            <Plus className="mr-2 h-4 w-4" />
            New IVF Batch
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">{error}</div>
      )}

      <Card>
        <CardContent className="p-0">
          {loading ? (
            <div className="flex h-40 items-center justify-center">
              <Loader2 className="h-6 w-6 animate-spin text-primary" />
            </div>
          ) : items.length === 0 ? (
            <div className="flex h-40 flex-col items-center justify-center text-muted-foreground">
              <p>No IVF batches found</p>
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-16">#</TableHead>
                  <TableHead>OPU Session</TableHead>
                  <TableHead>Sire</TableHead>
                  <TableHead>IVF Date</TableHead>
                  <TableHead>Oocytes Used</TableHead>
                  <TableHead>Cleaved</TableHead>
                  <TableHead>Blastocysts</TableHead>
                  <TableHead>Cleavage Rate</TableHead>
                  <TableHead>Blastocyst Rate</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((b) => (
                  <TableRow key={b.ivf_batch_id}>
                    <TableCell className="font-mono text-xs">{b.ivf_batch_id}</TableCell>
                    <TableCell>
                      {b.opu_donor_tag ?? b.opu_id}
                      {b.opu_date && <span className="ml-1 text-xs text-muted-foreground">({b.opu_date})</span>}
                    </TableCell>
                    <TableCell>{b.sire_name ?? "—"}</TableCell>
                    <TableCell>{b.ivf_date ?? "—"}</TableCell>
                    <TableCell>{b.oocytes_used ?? "—"}</TableCell>
                    <TableCell>{b.cleaved_embryos ?? "—"}</TableCell>
                    <TableCell>{b.blastocysts ?? "—"}</TableCell>
                    <TableCell>
                      {b.cleavage_rate == null ? (
                        <span className="text-muted-foreground">—</span>
                      ) : (
                        <Badge variant="secondary">{formatRate(b.cleavage_rate)}</Badge>
                      )}
                    </TableCell>
                    <TableCell>
                      {b.blastocyst_rate == null ? (
                        <span className="text-muted-foreground">—</span>
                      ) : (
                        <Badge variant="secondary">{formatRate(b.blastocyst_rate)}</Badge>
                      )}
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="flex justify-end gap-1">
                        <Button variant="ghost" size="sm" aria-label={`Edit IVF batch ${b.ivf_batch_id}`} onClick={() => { setEditing(b); setModalOpen(true); }}>
                          <Pencil className="h-4 w-4" />
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => handleDelete(b)} title="Void as entered in error" aria-label="Void as entered in error">
                          <Trash2 className="h-4 w-4" />
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {pages > 1 && (
        <Pagination page={page} pages={pages} total={total} onPageChange={setPage} />
      )}

      {modalOpen && (
        <IVFBatchModal
          presetOpu={editing ? null : presetOpu}
          opuSessions={opuSessions}
          sires={sires}
          technicians={technicians}
          editing={editing}
          onClose={() => setModalOpen(false)}
          onSaved={() => { setModalOpen(false); setRefreshNonce((n) => n + 1); }}
        />
      )}
    </div>
  );
}

/* ─── Shared pagination ─────────────────────────────────── */

function Pagination({
  page, pages, total, onPageChange,
}: { page: number; pages: number; total: number; onPageChange: (p: number) => void }) {
  return (
    <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <p className="text-sm text-muted-foreground">Page {page} of {pages} ({total} records)</p>
      <div className="flex gap-2">
        <Button variant="outline" size="sm" aria-label="Previous page" disabled={page <= 1} onClick={() => onPageChange(page - 1)}>
          <ChevronLeft className="h-4 w-4" />
          Previous
        </Button>
        <Button variant="outline" size="sm" aria-label="Next page" disabled={page >= pages} onClick={() => onPageChange(page + 1)}>
          Next
          <ChevronRight className="h-4 w-4" />
        </Button>
      </div>
    </div>
  );
}

/* ─── Modal shell ───────────────────────────────────────── */

function ModalShell({
  title, icon: Icon, onClose, children,
}: { title: string; icon: typeof FlaskConical; onClose: () => void; children: React.ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4 backdrop-blur-sm">
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-background p-6 shadow-2xl">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Icon className="h-5 w-5 text-primary" />
            <h3 className="text-lg font-bold">{title}</h3>
          </div>
          <Button variant="ghost" size="sm" aria-label="Close" onClick={onClose}>
            <X className="h-4 w-4" />
          </Button>
        </div>
        {children}
      </div>
    </div>
  );
}

/* ─── OPU Session create/edit modal ─────────────────────── */

function OPUSessionModal({
  donors, technicians, editing, onClose, onSaved,
}: {
  donors: Donor[];
  technicians: Technician[];
  editing: OPUSession | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [opened] = useState({
    donor_id: (editing?.donors?.[0]?.donor_id ?? editing?.donor_id)?.toString() ?? "",
    // A pooled session (DEC-94): the second donor, so an edit keeps both.
    pooled_with: editing?.donors?.[1]?.donor_id?.toString() ?? "",
    opu_date: editing?.opu_date ?? "",
    technician_id: editing?.technician_id?.toString() ?? "",
    farm_location: editing?.farm_location ?? "",
    laboratory_id: editing?.laboratory_id ?? null,
    total_follicles: editing?.total_follicles?.toString() ?? "",
    oocytes_recovered: editing?.oocytes_recovered?.toString() ?? "",
    viable_oocytes: editing?.viable_oocytes?.toString() ?? "",
    notes: editing?.notes ?? "",
    order_line_id: (editing as (OPUSession & OrderLinked) | null)?.order_line_id?.toString() ?? "",
  });
  const [form, setForm] = useState(opened);
  // SRS USE-12: asked about before leaving or cancelling, and kept as a draft until saved.
  const unsavedWork = useUnsavedWork({ form: editing ? `opu-modal-edit-${editing.opu_id}` : "opu-modal-new", values: form,
    initial: opened, onRestore: setForm });
  const close = () => { if (unsavedWork.cancel()) onClose(); };
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const set = (field: keyof typeof form) => (
    e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>
  ) => setForm((prev) => ({ ...prev, [field]: e.target.value }));
  // DEC-185: hundreds of donors; a finder shortens each list (the selects are unchanged).
  const findDonor = useFind(donors, (d) => d.tag_id, (d) => String(d.donor_id) === form.donor_id);
  const findPooled = useFind(donors, (d) => d.tag_id, (d) => String(d.donor_id) === form.pooled_with);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (!form.donor_id || !form.opu_date) {
      setError("Donor and OPU date are required");
      return;
    }
    if (form.pooled_with && form.pooled_with === form.donor_id) {
      setError("A session cannot be pooled with the same donor");
      return;
    }
    setSaving(true);
    const payload: Record<string, unknown> = form.pooled_with
      ? { donor_ids: [parseInt(form.donor_id), parseInt(form.pooled_with)], opu_date: form.opu_date }
      : { donor_id: parseInt(form.donor_id), opu_date: form.opu_date };
    if (form.technician_id) payload.technician_id = parseInt(form.technician_id);
    if (form.laboratory_id !== null) payload.laboratory_id = form.laboratory_id;
    if (form.total_follicles) payload.total_follicles = parseInt(form.total_follicles);
    if (form.oocytes_recovered) payload.oocytes_recovered = parseInt(form.oocytes_recovered);
    if (form.viable_oocytes) payload.viable_oocytes = parseInt(form.viable_oocytes);
    if (form.notes) payload.notes = form.notes;
    // DEC-172: the client order line it serves; an edit that clears it sends null.
    if (form.order_line_id || editing) payload.order_line_id = form.order_line_id ? parseInt(form.order_line_id) : null;

    try {
      if (editing) {
        // The version this form read (SRS REL-8): refused, naming who changed it, if someone saved since.
        await api.put(`/opu-sessions/${editing.opu_id}`, payload, { params: { version: editing.version } });
      } else {
        await api.post("/opu-sessions/", payload);
      }
      unsavedWork.saved();
      onSaved();
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <ModalShell title={editing ? `Edit OPU Session #${editing.opu_id}` : "New OPU Session"} icon={FlaskConical} onClose={close}>
      <form onSubmit={handleSubmit} className="space-y-4">
        {unsavedWork.banner}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="opu-donor">Donor *</Label>
            <FindInList id="opu-donor-find" query={findDonor.query} onQuery={findDonor.setQuery}
              shown={findDonor.shown.length} total={findDonor.total} what="donor" />
            <Select id="opu-donor" value={form.donor_id} onChange={set("donor_id")} required>
              <option value="">Select...</option>
              {findDonor.shown.map((d) => { const gone = goneOn(d, form.opu_date); return <option key={d.donor_id} value={d.donor_id} disabled={gone !== null && String(d.donor_id) !== form.donor_id}>{d.tag_id}{gone ? ` (${gone})` : ""}</option>; })}
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="opu-pooled-with">Pooled with (if the oocytes were collected together)</Label>
            <FindInList id="opu-pooled-with-find" query={findPooled.query} onQuery={findPooled.setQuery}
              shown={findPooled.shown.length} total={findPooled.total} what="donor" />
            <Select id="opu-pooled-with" value={form.pooled_with} onChange={set("pooled_with")}>
              <option value="">No: one donor</option>
              {findPooled.shown.map((d) => { const gone = goneOn(d, form.opu_date); return <option key={d.donor_id} value={d.donor_id} disabled={gone !== null && String(d.donor_id) !== form.pooled_with}>{d.tag_id}{gone ? ` (${gone})` : ""}</option>; })}
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="opu-date">OPU Date *</Label>
            <Input id="opu-date" type="date" value={form.opu_date} onChange={set("opu_date")} required />
          </div>
          <div className="space-y-2">
            <Label htmlFor="opu-technician">Technician</Label>
            <Select id="opu-technician" value={form.technician_id} onChange={set("technician_id")}>
              <option value="">Select...</option>
              {technicians.map((t) => <option key={t.technician_id} value={t.technician_id}>{t.name}</option>)}
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="opu-site">Site</Label>
            <SitePicker
              id="opu-site"
              value={form.laboratory_id}
              legacyText={form.farm_location || null}
              onChange={(laboratory_id) => setForm((f) => ({ ...f, laboratory_id }))}
            />
          </div>
          <div className="space-y-2">
            <Label htmlFor="opu-follicles">Total Follicles</Label>
            <Input id="opu-follicles" type="number" min="0" value={form.total_follicles} onChange={set("total_follicles")} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="opu-recovered">Oocytes Recovered</Label>
            <Input id="opu-recovered" type="number" min="0" value={form.oocytes_recovered} onChange={set("oocytes_recovered")} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="opu-viable">Viable Oocytes</Label>
            <Input id="opu-viable" type="number" min="0" value={form.viable_oocytes} onChange={set("viable_oocytes")} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="opu-order-line">Client order</Label>
            <OrderLineSelect id="opu-order-line" value={form.order_line_id}
              currentLabel={(editing as (OPUSession & OrderLinked) | null)?.order_label}
              className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              onChange={(v) => setForm((f) => ({ ...f, order_line_id: v }))}
              onPick={(line) => line?.donor_id && setForm((f) => (f.donor_id ? f : { ...f, donor_id: String(line.donor_id) }))} />
          </div>
        </div>
        <div className="space-y-2">
          <Label htmlFor="opu-notes">Notes</Label>
          <Textarea id="opu-notes" value={form.notes} onChange={set("notes")} rows={2} />
        </div>

        {error && <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">{error}</div>}

        <div className="flex justify-end gap-3">
          <Button type="button" variant="outline" onClick={close}>Cancel</Button>
          <Button type="submit" disabled={saving}>{saving ? "Saving..." : editing ? "Update" : "Create"}</Button>
        </div>
      </form>
    </ModalShell>
  );
}

/* ─── IVF Batch create/edit modal ───────────────────────── */

function IVFBatchModal({
  presetOpu, opuSessions, sires, technicians, editing, onClose, onSaved,
}: {
  presetOpu?: number | null;
  opuSessions: OPUSession[];
  sires: Sire[];
  technicians: Technician[];
  editing: IVFBatch | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [opened] = useState({
    opu_id: editing?.opu_id?.toString() ?? (presetOpu ? String(presetOpu) : ""),
    ivm_batch_id: editing?.ivm_batch_id?.toString() ?? "",
    sire_id: editing?.sire_id?.toString() ?? "",
    semen_type: editing?.semen_type ?? "",
    sorted_sex: editing?.sorted_sex ?? "",
    ivf_date: editing?.ivf_date ?? "",
    oocytes_used: editing?.oocytes_used?.toString() ?? "",
    mature_oocytes: editing?.mature_oocytes?.toString() ?? "",
    cleaved_embryos: editing?.cleaved_embryos?.toString() ?? "",
    blastocysts: editing?.blastocysts?.toString() ?? "",
    degenerated_embryos: editing?.degenerated_embryos?.toString() ?? "",
    culture_media: editing?.culture_media ?? "",
    embryologist_id: editing?.embryologist_id?.toString() ?? "",
    laboratory_id: editing?.laboratory_id?.toString() ?? "",
    notes: editing?.notes ?? "",
    order_line_id: (editing as (IVFBatch & OrderLinked) | null)?.order_line_id?.toString() ?? "",
  });
  const [form, setForm] = useState(opened);
  // SRS USE-12: asked about before leaving or cancelling, and kept as a draft until saved.
  const unsavedWork = useUnsavedWork({ form: editing ? `ivf-modal-edit-${editing.ivf_batch_id}` : presetOpu ? `ivf-modal-new-${presetOpu}` : "ivf-modal-new", values: form,
    initial: opened, onRestore: setForm });
  const close = () => { if (unsavedWork.cancel()) onClose(); };
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  // DEC-174: the order the batch serves (its own line, else its session's) fills the sire and puts the sires of the
  // order's breed first.
  const openLines = useOpenOrderLines();
  const sessionLine = (opuId: string) =>
    (opuSessions.find((o) => String(o.opu_id) === opuId) as (OPUSession & OrderLinked) | undefined)?.order_line_id ?? null;
  const lineOf = (id: number | string | null | undefined) =>
    id ? (openLines.data ?? []).find((l) => String(l.line_id) === String(id)) ?? null : null;
  const orderLine = lineOf(form.order_line_id || sessionLine(form.opu_id));
  const fillSire = (line: OpenOrderLine | null) =>
    line?.sire_id && setForm((f) => (f.sire_id ? f : { ...f, sire_id: String(line.sire_id) }));
  // DEC-178: opened for a session of an order, the order's sire is filled in as soon as the order is read.
  const orderSire = !editing && orderLine?.sire_id ? String(orderLine.sire_id) : "";
  const breed = orderLine?.sire_breed?.trim().toLowerCase() ?? "";
  const ofBreed = breed ? sires.filter((s) => (s.breed ?? "").trim().toLowerCase() === breed) : [];
  const otherSires = breed ? sires.filter((s) => (s.breed ?? "").trim().toLowerCase() !== breed) : sires;
  // IVM batches for the chosen OPU session. The lab sequence is OPU -> IVM -> IVF,
  // so an IVF batch needs one of these.
  const [ivmOptions, setIvmOptions] = useState<IVMBatch[]>([]);

  useEffect(() => {
    if (!form.opu_id) {
      setIvmOptions([]);
      return;
    }
    let cancelled = false;
    api
      .get<{ ivm_batches: IVMBatch[] }>(`/lab/opu-sessions/${form.opu_id}/processing`)
      .then((r) => {
        if (cancelled) return;
        setIvmOptions(r.data.ivm_batches);
        // DEC-178: a new batch takes the session's latest IVM, its day and its mature oocytes, unless already given.
        const last = [...r.data.ivm_batches].sort((a, b) => (a.ivm_date ?? "").localeCompare(b.ivm_date ?? "") || a.ivm_batch_id - b.ivm_batch_id).pop();
        if (!editing && last) setForm((f) => ({
          ...f,
          ivm_batch_id: f.ivm_batch_id || String(last.ivm_batch_id),
          ivf_date: f.ivf_date || (last.ivm_date ?? ""),
          oocytes_used: f.oocytes_used || (last.mature_oocytes_out != null ? String(last.mature_oocytes_out) : ""),
          mature_oocytes: f.mature_oocytes || (last.mature_oocytes_out != null ? String(last.mature_oocytes_out) : ""),
        }));
      })
      .catch(() => {
        if (!cancelled) setIvmOptions([]);
      });
    return () => {
      cancelled = true;
    };
  }, [form.opu_id, editing]);

  const set = (field: keyof typeof form) => (
    e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>
  ) => setForm((prev) => ({ ...prev, [field]: e.target.value }));

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    if (!form.opu_id) {
      setError("OPU session is required");
      return;
    }
    if (!editing && !form.ivm_batch_id) {
      setError("Choose the IVM batch this IVF comes from. Record one on Oocytes & IVM first if none is listed.");
      return;
    }
    setSaving(true);
    const payload: Record<string, unknown> = { opu_id: parseInt(form.opu_id) };
    if (form.ivm_batch_id) payload.ivm_batch_id = parseInt(form.ivm_batch_id);
    if (form.sire_id || orderSire) payload.sire_id = parseInt(form.sire_id || orderSire);
    // SRS FR3.3 (Phase 4d): an edit that clears either sends null; a sex that no longer fits the semen is dropped.
    if (form.semen_type || editing) payload.semen_type = form.semen_type || null;
    const sexFits = form.semen_type === "Sexed" ? ["Female", "Male"].includes(form.sorted_sex)
      : form.semen_type === "Conventional" && form.sorted_sex === "Not sorted";
    if (form.sorted_sex || editing) payload.sorted_sex = sexFits ? form.sorted_sex : null;
    if (form.ivf_date) payload.ivf_date = form.ivf_date;
    if (form.oocytes_used) payload.oocytes_used = parseInt(form.oocytes_used);
    if (form.mature_oocytes) payload.mature_oocytes = parseInt(form.mature_oocytes);
    if (form.cleaved_embryos) payload.cleaved_embryos = parseInt(form.cleaved_embryos);
    if (form.blastocysts) payload.blastocysts = parseInt(form.blastocysts);
    if (form.degenerated_embryos) payload.degenerated_embryos = parseInt(form.degenerated_embryos);
    if (form.culture_media) payload.culture_media = form.culture_media;
    payload.laboratory_id = form.laboratory_id ? parseInt(form.laboratory_id) : null;  // SRS FR2.12
    if (form.embryologist_id) payload.embryologist_id = parseInt(form.embryologist_id);
    if (form.notes) payload.notes = form.notes;
    // DEC-172: the client order line; a new batch left empty takes its OPU session's.
    if (form.order_line_id || editing) payload.order_line_id = form.order_line_id ? parseInt(form.order_line_id) : null;

    try {
      if (editing) {
        // The version this form read (SRS REL-8).
        await api.put(`/ivf-batches/${editing.ivf_batch_id}`, payload, { params: { version: editing.version } });
      } else {
        await api.post("/ivf-batches/", payload);
      }
      unsavedWork.saved();
      onSaved();
    } catch (err) {
      setError(getApiErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const opuLabel = (s: OPUSession) => [s.donor_tag ?? `Donor ${s.donor_id}`, s.opu_date, (s as OPUSession & OrderLinked).order_label].filter(Boolean).join(" · ");

  return (
    <ModalShell title={editing ? `Edit IVF Batch #${editing.ivf_batch_id}` : "New IVF Batch"} icon={TestTube} onClose={close}>
      <form onSubmit={handleSubmit} className="space-y-4">
        {unsavedWork.banner}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="space-y-2">
            <Label htmlFor="ivf-opu">OPU Session *</Label>
            <Select id="ivf-opu" value={form.opu_id} required
              onChange={(e) => { const v = e.target.value; setForm((f) => ({ ...f, opu_id: v })); fillSire(lineOf(sessionLine(v))); }}>
              <option value="">Select...</option>
              {opuSessions.map((s) => <option key={s.opu_id} value={s.opu_id}>{opuLabel(s)}</option>)}
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-ivm">IVM Batch {editing ? "" : "*"}</Label>
            <Select id="ivf-ivm" value={form.ivm_batch_id} onChange={set("ivm_batch_id")} required={!editing} disabled={!form.opu_id}>
              <option value="">Select...</option>
              {ivmOptions.map((b) => (
                <option key={b.ivm_batch_id} value={b.ivm_batch_id}>
                  {/* DEC-178: by its day and oocytes, never a number to remember */}
                  IVM of {b.ivm_date ?? "day not recorded"}{b.oocytes_in != null ? ` · ${b.oocytes_in} in` : ""}{b.mature_oocytes_out != null ? ` → ${b.mature_oocytes_out} mature` : ""}
                </option>
              ))}
            </Select>
            {form.opu_id && ivmOptions.length === 0 && (
              <p className="text-xs text-[#9d3730]">
                No IVM batch for this OPU session yet. Record one on Oocytes &amp; IVM first.
              </p>
            )}
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-sire">Sire</Label>
            <Select id="ivf-sire" value={form.sire_id || orderSire} onChange={set("sire_id")}>
              <option value="">Select...</option>
              {ofBreed.length > 0 && (
                <optgroup label={`The order's breed: ${orderLine?.sire_breed}`} data-order-breed-sires>
                  {ofBreed.map((s) => <option key={s.sire_id} value={s.sire_id}>{s.name}</option>)}
                </optgroup>
              )}
              {ofBreed.length > 0
                ? <optgroup label="Other sires">{otherSires.map((s) => <option key={s.sire_id} value={s.sire_id}>{s.name}{s.breed ? ` · ${s.breed}` : ""}</option>)}</optgroup>
                : otherSires.map((s) => <option key={s.sire_id} value={s.sire_id}>{s.name}</option>)}
            </Select>
            {orderLine?.sire_breed && ofBreed.length === 0 && (
              <p className="text-xs text-[#7a5a12]">No sire of the order's breed ({orderLine.sire_breed}) is registered.</p>
            )}
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-semen-type">Semen type</Label>
            <Select id="ivf-semen-type" value={form.semen_type} onChange={set("semen_type")}>
              <option value="">Not recorded</option>
              <option value="Conventional">Conventional</option>
              <option value="Sexed">Sexed</option>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-sorted-sex">Sorted to</Label>
            {/* SRS FR3.3, DR-7: Female or Male for sexed semen, Not sorted for conventional. */}
            <SortedSexSelect id="ivf-sorted-sex" semenType={form.semen_type} value={form.sorted_sex}
              className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              onChange={(v) => setForm((f) => ({ ...f, sorted_sex: v }))} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-date">IVF Date</Label>
            <Input id="ivf-date" type="date" value={form.ivf_date} onChange={set("ivf_date")} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-embryologist">Embryologist</Label>
            <Select id="ivf-embryologist" value={form.embryologist_id} onChange={set("embryologist_id")}>
              <option value="">Select...</option>
              {technicians.map((t) => <option key={t.technician_id} value={t.technician_id}>{t.name}</option>)}
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-oocytes-used">Oocytes Used</Label>
            <Input id="ivf-oocytes-used" type="number" min="0" value={form.oocytes_used} onChange={set("oocytes_used")} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-mature">Mature Oocytes</Label>
            <Input id="ivf-mature" type="number" min="0" value={form.mature_oocytes} onChange={set("mature_oocytes")} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-cleaved">Cleaved Embryos</Label>
            <Input id="ivf-cleaved" type="number" min="0" value={form.cleaved_embryos} onChange={set("cleaved_embryos")} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-blastocysts">Blastocysts</Label>
            <Input id="ivf-blastocysts" type="number" min="0" value={form.blastocysts} onChange={set("blastocysts")} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-degenerated">Degenerated Embryos</Label>
            <Input id="ivf-degenerated" type="number" min="0" value={form.degenerated_embryos} onChange={set("degenerated_embryos")} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-media">Culture Media</Label>
            {/* SRS FR2.12: from the culture media list, never typed. */}
            <ListSelect listName="culture_medium" id="ivf-media" value={form.culture_media}
              className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              onChange={(v) => setForm((f) => ({ ...f, culture_media: v }))} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-site">Site</Label>
            <SitePicker id="ivf-site" value={form.laboratory_id ? Number(form.laboratory_id) : null}
              onChange={(v) => setForm((f) => ({ ...f, laboratory_id: v == null ? "" : String(v) }))} />
          </div>
          <div className="space-y-2">
            <Label htmlFor="ivf-order-line">Client order</Label>
            <OrderLineSelect id="ivf-order-line" value={form.order_line_id}
              currentLabel={(editing as (IVFBatch & OrderLinked) | null)?.order_label}
              className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              onChange={(v) => setForm((f) => ({ ...f, order_line_id: v }))} onPick={fillSire} />
            {!editing && !form.order_line_id && <p className="text-xs text-[#3F4758]">Empty: the OPU session's order, if it has one.</p>}
          </div>
        </div>
        <div className="space-y-2">
          <Label htmlFor="ivf-notes">Notes</Label>
          <Textarea id="ivf-notes" value={form.notes} onChange={set("notes")} rows={2} />
        </div>

        {error && <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">{error}</div>}

        <div className="flex justify-end gap-3">
          <Button type="button" variant="outline" onClick={close}>Cancel</Button>
          <Button type="submit" disabled={saving}>{saving ? "Saving..." : editing ? "Update" : "Create"}</Button>
        </div>
      </form>
    </ModalShell>
  );
}
