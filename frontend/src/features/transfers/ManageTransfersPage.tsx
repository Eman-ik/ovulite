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
import { ChevronLeft, ChevronRight, Plus, Search, Upload } from "lucide-react";
import Working from "@/components/common/Working";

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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [protocols, setProtocols] = useState<Protocol[]>([]);
  const [technicians, setTechnicians] = useState<Technician[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [refreshNonce, setRefreshNonce] = useState(0);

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
    setLoading(true);
    setError(null);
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
        setTransfers(res.data.items);
        setTotal(res.data.total);
        setPages(res.data.pages);
      })
      .catch((err: unknown) => {
        const msg =
          err instanceof Error ? err.message : "Failed to load transfer records";
        setError(msg);
        setTransfers([]);
        setTotal(0);
        setPages(0);
      })
      .finally(() => setLoading(false));
  }, [page, search, filterResult, filterProtocol, filterTech, filterFarm, filterClient, dateFrom, dateTo, refreshNonce]);

  const handleFileUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;

    // CSV clinical data and ZIP image batches share the validated intake gate.
    if (!/\.(csv|zip)$/i.test(file.name)) {
      setUploadError("Please upload a CSV dataset or ZIP image archive");
      return;
    }

    setUploading(true);
    setUploadError(null);
    setUploadSuccess(null);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await api.post<{
        message: string;
        quarantined: boolean;
        metadata: { file_name: string; checksum: string; intake_id: string; image_count?: number };
        summary: { status: string; accepted_rows?: number; warning_rows: number; critical_rows: number; image_count?: number; reason?: string };
        rows_read?: number;
        rows_ingested?: number;
        rows_skipped?: number;
      }>("/import/file", formData);

      const { summary, metadata, quarantined } = response.data;
      if (quarantined) {
        setUploadError(`File quarantined: ${summary.reason ?? "validation policy violation"} (intake ${metadata.intake_id})`);
      } else if (summary.status === "IMAGE_ACCEPTED") {
        setUploadSuccess(`Image archive accepted: ${summary.image_count ?? 0} images; checksum ${metadata.checksum.slice(0, 12)}…`);
      } else {
        setUploadSuccess(`Validated import: ${response.data.rows_ingested ?? 0} database rows, ${summary.warning_rows} warnings, ${summary.critical_rows} rejected`);
      }

      // Auto-dismiss success message after 5 seconds
      setTimeout(() => setUploadSuccess(null), 5000);

      // Refresh the transfers list
      setPage(1);
      setSearch("");
      setFilterResult("");
      setFilterProtocol("");
      setFilterTech("");
      setRefreshNonce((value) => value + 1);
      window.dispatchEvent(new Event("ovulite-data-imported"));
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to upload CSV file";
      setUploadError(msg);
    } finally {
      setUploading(false);
      // Reset file input
      event.target.value = "";
    }
  };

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
          <input
            type="file"
            id="csv-upload"
              accept=".zip"
            className="hidden"
            onChange={handleFileUpload}
            disabled={uploading}
          />
          <Button
            variant="outline"
            onClick={() => document.getElementById("csv-upload")?.click()}
            disabled={uploading}
          >
            {uploading ? (
              <>
                <div className="mr-2 h-4 w-4 animate-spin rounded-full border-2 border-primary border-t-transparent" />
                Uploading…
              </>
            ) : (
              <>
                <Upload className="mr-2 h-4 w-4" />
                 Upload image archive
              </>
            )}
          </Button>
          <Button
            variant="ghost"
            onClick={() => navigate("/data/import")}
            disabled={loading}
          >
            Import CSV / canonical entry
          </Button>
          <Button onClick={() => navigate("/transfers/new")}>
            <Plus className="mr-2 h-4 w-4" />
            New Transfer
          </Button>
        </div>
      </div>

      {/* Upload feedback */}
      {uploading && <Working label="Uploading the image archive and checking each file…" />}
      {uploadSuccess && (
        <div className="rounded-md border border-primary/30 bg-primary/15 p-3 text-sm text-foreground">
          {uploadSuccess}
        </div>
      )}
      {uploadError && (
        <div className="rounded-md bg-destructive/10 p-3 text-sm text-destructive">
          {uploadError}
        </div>
      )}

      {/* Filters */}
      <Card>
        <CardContent className="pt-4">
          {error && (
            <div className="mb-3 rounded-md bg-destructive/10 p-3 text-sm text-destructive">
              {error}
            </div>
          )}
          <div className="flex flex-wrap gap-3">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                placeholder="ET number, recipient tag (now or earlier), donor, sire, embryo ID, farm or client"
                aria-label="Search transfers"
                className="pl-8"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
              />
            </div>
            <Select aria-label="Outcome"
              value={filterResult}
              onChange={(e) => {
                setFilterResult(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Outcomes</option>
              <option value="Pregnant">Pregnant</option>
              <option value="Open">Open</option>
              <option value="Recheck">Recheck</option>
            </Select>
            <Select aria-label="Protocol"
              value={filterProtocol}
              onChange={(e) => {
                setFilterProtocol(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Protocols</option>
              {protocols.map((p) => (
                <option key={p.protocol_id} value={p.protocol_id}>
                  {p.name}
                </option>
              ))}
            </Select>
            <Select aria-label="Technician"
              value={filterTech}
              onChange={(e) => {
                setFilterTech(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Technicians</option>
              {technicians.map((t) => (
                <option key={t.technician_id} value={t.technician_id}>
                  {t.name}
                </option>
              ))}
            </Select>
            <Select aria-label="Farm" data-filter="farm" value={filterFarm} onChange={(e) => { setFilterFarm(e.target.value); setPage(1); }}>
              <option value="">All Farms</option>
              {farmNames.map((f) => <option key={f} value={f}>{f}</option>)}
            </Select>
            <Select aria-label="Client" data-filter="client" value={filterClient} onChange={(e) => { setFilterClient(e.target.value); setPage(1); }}>
              <option value="">All Clients</option>
              {(clients.data ?? []).map((c) => <option key={c.client_id} value={c.client_id}>{c.name}</option>)}
            </Select>
            <label className="flex items-center gap-1 text-xs text-muted-foreground">From
              <Input type="date" aria-label="From" data-filter="from" className="w-36" value={dateFrom} max={dateTo || undefined}
                onChange={(e) => { setDateFrom(e.target.value); setPage(1); }} />
            </label>
            <label className="flex items-center gap-1 text-xs text-muted-foreground">To
              <Input type="date" aria-label="To" data-filter="to" className="w-36" value={dateTo} min={dateFrom || undefined}
                onChange={(e) => { setDateTo(e.target.value); setPage(1); }} />
            </label>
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

