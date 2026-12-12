import { useState, useEffect } from "react";
import { useAllClients, useAllSites } from "@/lib/resources";
import { useNavigate } from "react-router-dom";
import api from "@/lib/api";
import type {
  PaginatedResponse,
  ETTransferDetail,
  Protocol,
  Technician,
} from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  Card,
  CardContent,
} from "@/components/ui/card";
import { ChevronLeft, ChevronRight, Plus, Search } from "lucide-react";

const filterLabel = "text-xs font-medium text-[#3F4758]";
const filterSelect = "w-44";  // one width for every list, as the dashboard's bar: a long name is cut, never widening its box

const normalizePregnancyResult = (value: string | null | undefined) => {
  const normalized = value?.trim().toLowerCase();
  if (["pregnant", "p", "positive"].includes(normalized ?? "")) return "Pregnant";
  if (["open", "o", "negative"].includes(normalized ?? "")) return "Open";
  if (["recheck", "pending"].includes(normalized ?? "")) return "Recheck";
  return null;
};

export default function DataEntryPage() {
  const navigate = useNavigate();
  const [transfers, setTransfers] = useState<ETTransferDetail[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(0);
  const [search, setSearch] = useState("");
  const [filterResult, setFilterResult] = useState("");
  const [filterProtocol, setFilterProtocol] = useState("");
  const [filterTech, setFilterTech] = useState("");
  // SRS FR2.8 (Phase 4a): farm, client and a date range, combined with the others.
  const [filterFarm, setFilterFarm] = useState("");
  const [filterClient, setFilterClient] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const sites = useAllSites();
  const clients = useAllClients();
  const farmNames = [...new Set((sites.data ?? []).filter((s) => s.is_farm || s.site_type === "Farm").map((s) => s.name))].sort();
  // The list is loading until the answer for the current filters has come (none is set inside the effect).
  const query = JSON.stringify([page, search, filterResult, filterProtocol, filterTech, filterFarm, filterClient, dateFrom, dateTo]);
  const [loadedQuery, setLoadedQuery] = useState<string | null>(null);
  const loading = loadedQuery !== query;
  const [error, setError] = useState<string | null>(null);
  const [protocols, setProtocols] = useState<Protocol[]>([]);
  const [technicians, setTechnicians] = useState<Technician[]>([]);

  const pageSize = 25;

  // Load reference data
  useEffect(() => {
    let cancelled = false;

    Promise.all([
      api.get<PaginatedResponse<Protocol>>("/protocols/", {
        params: { page_size: 100 },
      }),
      api.get<PaginatedResponse<Technician>>("/technicians/", {
        params: { page_size: 100 },
      }),
    ])
      .then(([protocolRes, techRes]) => {
        if (cancelled) return;
        setProtocols(protocolRes.data.items);
        setTechnicians(techRes.data.items);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        const msg =
          err instanceof Error
            ? err.message
            : "Failed to load protocols and technicians";
        setError(msg);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  // Load transfers
  useEffect(() => {
    let cancelled = false;
    const params: Record<string, string | number> = {
      page,
      page_size: pageSize,
    };
    if (search) params.search = search;
    if (filterResult) params.pc1_result = filterResult;
    if (filterProtocol) params.protocol_id = filterProtocol;
    if (filterTech) params.technician_id = filterTech;
    if (filterFarm) params.farm = filterFarm;
    if (filterClient) params.client_id = filterClient;
    if (dateFrom) params.date_from = dateFrom;
    if (dateTo) params.date_to = dateTo;

    api
      .get<PaginatedResponse<ETTransferDetail>>("/transfers/", { params })
      .then((res) => {
        if (cancelled) return;
        setError(null);
        setTransfers(res.data.items);
        setTotal(res.data.total);
        setPages(res.data.pages);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        const msg =
          err instanceof Error ? err.message : "Failed to load transfer records";
        setError(msg);
        setTransfers([]);
        setTotal(0);
        setPages(0);
      })
      .finally(() => { if (!cancelled) setLoadedQuery(query); });
    return () => {
      cancelled = true;
    };
  }, [page, search, filterResult, filterProtocol, filterTech, filterFarm, filterClient, dateFrom, dateTo, query]);

  const resultBadge = (result: string | null) => {
    const cleanResult = normalizePregnancyResult(result);
    if (!cleanResult) return <span className="text-muted-foreground">—</span>;
    const variant =
      cleanResult === "Pregnant"
        ? "success"
        : cleanResult === "Open"
          ? "destructive"
          : "secondary";
    return <Badge variant={variant}>{cleanResult}</Badge>;
  };

  const clearFilters = () => {
    setSearch(""); setFilterResult(""); setFilterProtocol(""); setFilterTech(""); setFilterFarm(""); setFilterClient("");
    setDateFrom(""); setDateTo(""); setPage(1);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h2 className="text-2xl font-bold">ET Transfer Records</h2>
          <p className="text-sm text-muted-foreground">
            {total} total records
          </p>
        </div>
        <div className="flex w-full flex-wrap gap-2 sm:w-auto">
          <Button onClick={() => navigate("/transfers/new")}>
            <Plus className="mr-2 h-4 w-4" />
            New Transfer
          </Button>
        </div>
      </div>

      {/* Filters */}
      <Card>
        <CardContent className="pt-4">
          {error && (
            <div className="mb-3 rounded-md bg-destructive/10 p-3 text-sm text-destructive">
              {error}
            </div>
          )}
          {/* The dashboard's filter bar, field for field: each with its name above, side by side, wrapping (owner, 13 December). */}
          <div className="flex flex-wrap items-end gap-3" data-transfer-filters>
            <div className="flex min-w-0 flex-[1_1_18rem] flex-col gap-1">
              <Label htmlFor="transfer-search" className={filterLabel}>Search</Label>
              <div className="relative">
                <Search className="absolute left-3 top-3 h-4 w-4 text-muted-foreground" />
                <Input
                  id="transfer-search"
                  placeholder="ET number, recipient tag, donor, sire, embryo, farm or client"
                  className="pl-9"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                />
              </div>
            </div>
            <div className="flex flex-col gap-1">
              <Label htmlFor="transfer-from" className={filterLabel}>From</Label>
              <Input id="transfer-from" type="date" data-filter="from" className="w-44" value={dateFrom} max={dateTo || undefined}
                onChange={(e) => { setDateFrom(e.target.value); setPage(1); }} />
            </div>
            <div className="flex flex-col gap-1">
              <Label htmlFor="transfer-to" className={filterLabel}>To</Label>
              <Input id="transfer-to" type="date" data-filter="to" className="w-44" value={dateTo} min={dateFrom || undefined}
                onChange={(e) => { setDateTo(e.target.value); setPage(1); }} />
            </div>
            <div className="flex flex-col gap-1">
              <Label htmlFor="transfer-farm" className={filterLabel}>Farm</Label>
              <Select id="transfer-farm" data-filter="farm" className={filterSelect} value={filterFarm} onChange={(e) => { setFilterFarm(e.target.value); setPage(1); }}>
                <option value="">All Farms</option>
                {farmNames.map((f) => <option key={f} value={f}>{f}</option>)}
              </Select>
            </div>
            <div className="flex flex-col gap-1">
              <Label htmlFor="transfer-client" className={filterLabel}>Client</Label>
              <Select id="transfer-client" data-filter="client" className={filterSelect} value={filterClient} onChange={(e) => { setFilterClient(e.target.value); setPage(1); }}>
                <option value="">All Clients</option>
                {(clients.data ?? []).map((c) => <option key={c.client_id} value={c.client_id}>{c.name}</option>)}
              </Select>
            </div>
            <div className="flex flex-col gap-1">
              <Label htmlFor="transfer-outcome" className={filterLabel}>Outcome</Label>
              <Select id="transfer-outcome" className={filterSelect} value={filterResult} onChange={(e) => { setFilterResult(e.target.value); setPage(1); }}>
                <option value="">All Outcomes</option>
                <option value="Pregnant">Pregnant</option>
                <option value="Open">Open</option>
                <option value="Recheck">Recheck</option>
              </Select>
            </div>
            <div className="flex flex-col gap-1">
              <Label htmlFor="transfer-protocol" className={filterLabel}>Protocol</Label>
              <Select id="transfer-protocol" className={filterSelect} value={filterProtocol} onChange={(e) => { setFilterProtocol(e.target.value); setPage(1); }}>
                <option value="">All Protocols</option>
                {protocols.map((p) => (
                  <option key={p.protocol_id} value={p.protocol_id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            </div>
            <div className="flex flex-col gap-1">
              <Label htmlFor="transfer-technician" className={filterLabel}>ET Technician</Label>
              <Select id="transfer-technician" className={filterSelect} value={filterTech} onChange={(e) => { setFilterTech(e.target.value); setPage(1); }}>
                <option value="">All Technicians</option>
                {technicians.map((t) => (
                  <option key={t.technician_id} value={t.technician_id}>
                    {t.name}
                  </option>
                ))}
              </Select>
            </div>
            <button
              type="button"
              onClick={clearFilters}
              className="h-10 rounded-xl border border-[var(--border)] bg-[var(--card)] px-3 text-xs font-medium text-[#3F4758] transition hover:bg-black/[0.05] hover:text-[var(--foreground)]"
              data-clear-filters
            >
              Clear filters
            </button>
          </div>
        </CardContent>
      </Card>

      {/* Table */}
      <Card>
        <CardContent className="p-0">
          {loading ? (
            <div className="flex h-40 items-center justify-center">
              <div className="h-6 w-6 animate-spin rounded-full border-2 border-primary border-t-transparent" />
            </div>
          ) : transfers.length === 0 ? (
            <div className="flex h-40 flex-col items-center justify-center text-muted-foreground">
              <p>No transfer records found</p>
              <p className="text-xs mt-1">
                Import data or create a new record
              </p>
            </div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-16">#</TableHead>
                  <TableHead>Date</TableHead>
                  <TableHead>Donor</TableHead>
                  <TableHead>Sire</TableHead>
                  <TableHead>Recipient</TableHead>
                  <TableHead>Protocol</TableHead>
                  <TableHead>CL (mm)</TableHead>
                  <TableHead>Tech</TableHead>
                  <TableHead>Result</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {transfers.map((t) => (
                  <TableRow
                    key={t.transfer_id}
                    className="cursor-pointer"
                    onClick={() =>
                      navigate(`/transfers/${t.transfer_id}/edit`)
                    }
                  >
                    <TableCell className="font-mono text-xs">
                      {t.et_number ?? t.transfer_id}
                    </TableCell>
                    <TableCell>{t.et_date}</TableCell>
                    <TableCell>
                      {t.donor_tag ?? "—"}
                      {t.donor_breed && (
                        <span className="ml-1 text-xs text-muted-foreground">
                          ({t.donor_breed})
                        </span>
                      )}
                    </TableCell>
                    <TableCell>{t.sire_name ?? "—"}</TableCell>
                    <TableCell>{t.recipient_tag ?? "—"}</TableCell>
                    <TableCell className="max-w-[150px] truncate text-xs">
                      {t.protocol_name ?? "—"}
                    </TableCell>
                    <TableCell>
                      {t.cl_measure_mm != null ? t.cl_measure_mm : "—"}
                    </TableCell>
                    <TableCell>{t.technician_name ?? "—"}</TableCell>
                    <TableCell>{resultBadge(t.pc1_result)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Pagination */}
      {pages > 1 && (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-sm text-muted-foreground">
            Page {page} of {pages} ({total} records)
          </p>
          <div className="flex gap-2 self-start sm:self-auto">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              <ChevronLeft className="h-4 w-4" />
              Previous
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={page >= pages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

