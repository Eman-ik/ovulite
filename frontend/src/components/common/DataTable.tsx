import { useContext, useEffect, useMemo, useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Columns3, Download, Search } from "lucide-react";
import { cn } from "@/lib/utils";
import { EmptyState, ErrorState, LoadingSkeleton } from "./states";
import { AuthContext } from "@/contexts/auth";
import api from "@/lib/api";

export interface Column<T> {
  key: string;
  header: string;
  /** Rendered cell. Defaults to `value`, or "—" when that is empty. */
  cell?: (row: T) => ReactNode;
  /** Plain value used for sorting, search and CSV export. */
  value?: (row: T) => string | number | boolean | null | undefined;
  align?: "left" | "right" | "center";
  /** Starts hidden; the user can show it from the Columns menu. */
  hidden?: boolean;
  /** Excluded from search and sort (e.g. an actions column). */
  inert?: boolean;
  headerTitle?: string;
  className?: string;
}

export interface DataTableProps<T> {
  rows: T[] | undefined;
  columns: Column<T>[];
  rowKey: (row: T) => string | number;
  /** Rows open this URL on click or Enter. */
  rowHref?: (row: T) => string | null;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  emptyTitle?: string;
  emptyDescription?: ReactNode;
  searchPlaceholder?: string;
  searchable?: boolean;
  pageSize?: number;
  initialSort?: { key: string; dir: "asc" | "desc" };
  /** Extra filter controls shown beside search. */
  toolbar?: ReactNode;
  /** Enables "Export CSV" of the filtered rows, using this file name. */
  exportName?: string;
  /** Accessible name for the table. */
  caption: string;
  /** Shown under the table, e.g. what a row means. */
  footnote?: ReactNode;
}

type Sort = { key: string; dir: "asc" | "desc" } | null;

function compare(a: unknown, b: unknown): number {
  // Missing values sort last in both directions handled by caller.
  if (typeof a === "number" && typeof b === "number") return a - b;
  return String(a).localeCompare(String(b), "en", { numeric: true, sensitivity: "base" });
}

const isEmpty = (v: unknown) => v === null || v === undefined || v === "";

/**
 * Sorting, search, pagination, column visibility and CSV export over rows
 * already in memory. Identifiers are compared as text with numeric collation,
 * so "007" keeps its leading zeros and still sorts before "12".
 */
export function DataTable<T>({
  rows,
  columns,
  rowKey,
  rowHref,
  loading,
  error,
  onRetry,
  emptyTitle = "No records",
  emptyDescription,
  searchPlaceholder = "Search",
  searchable = true,
  pageSize = 25,
  initialSort,
  toolbar,
  exportName,
  caption,
  footnote,
}: DataTableProps<T>) {
  const navigate = useNavigate();
  const auth = useContext(AuthContext);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<Sort>(initialSort ?? null);
  const [page, setPage] = useState(1);
  const [hidden, setHidden] = useState<Set<string>>(() => new Set(columns.filter((c) => c.hidden).map((c) => c.key)));
  const [columnsOpen, setColumnsOpen] = useState(false);
  const columnsRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!columnsOpen) return;
    const close = (e: globalThis.MouseEvent) => {
      if (!columnsRef.current?.contains(e.target as Node)) setColumnsOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [columnsOpen]);

  const visibleColumns = columns.filter((c) => !hidden.has(c.key));

  const filtered = useMemo(() => {
    const all = rows ?? [];
    const needle = query.trim().toLowerCase();
    if (!needle) return all;
    const searchable = columns.filter((c) => c.value && !c.inert);
    return all.filter((row) =>
      searchable.some((c) => {
        const v = c.value!(row);
        return !isEmpty(v) && String(v).toLowerCase().includes(needle);
      })
    );
  }, [rows, query, columns]);

  const sorted = useMemo(() => {
    if (!sort) return filtered;
    const col = columns.find((c) => c.key === sort.key);
    if (!col?.value) return filtered;
    const sign = sort.dir === "asc" ? 1 : -1;
    return [...filtered].sort((a, b) => {
      const va = col.value!(a);
      const vb = col.value!(b);
      if (isEmpty(va) && isEmpty(vb)) return 0;
      if (isEmpty(va)) return 1;
      if (isEmpty(vb)) return -1;
      return sign * compare(va, vb);
    });
  }, [filtered, sort, columns]);

  const pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
  const current = Math.min(page, pageCount);
  const pageRows = sorted.slice((current - 1) * pageSize, current * pageSize);

  // New rows (a filter changed upstream) start again at page 1.
  const [pagedRows, setPagedRows] = useState(rows);
  if (rows !== pagedRows) {
    setPagedRows(rows);
    setPage(1);
  }

  const toggleSort = (key: string) => {
    setSort((s) => (s?.key !== key ? { key, dir: "asc" } : s.dir === "asc" ? { key, dir: "desc" } : null));
  };

  const open = (row: T, e: MouseEvent | KeyboardEvent) => {
    if (!rowHref) return;
    // Let links, buttons and inputs inside the row do their own thing.
    if ((e.target as HTMLElement).closest("a,button,input,select,textarea,label")) return;
    const href = rowHref(row);
    if (href) navigate(href);
  };

  const exportCsv = () => {
    const cols = visibleColumns.filter((c) => c.value && !c.inert);
    const escape = (v: unknown) => {
      if (isEmpty(v)) return "";
      let s = String(v);
      // Keep a spreadsheet from executing a text cell as a formula.
      if (typeof v === "string" && /^[=+\-@\t\r]/.test(s)) s = `'${s}`;
      return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
    };
    // What the file holds, in opening "#" lines (SRS FR10.7, PLAN 2.6): free of commas and quotes, so a spreadsheet
    // keeps each in one cell and nothing in them can start a formula.
    const plain = (text: string) => text.replace(/[,"\r\n]+/g, " ").trim();
    const sortedBy = sort ? columns.find((c) => c.key === sort.key)?.header : undefined;
    const description = [
      `Ovulite table export: ${exportName}`,
      `Generated: ${new Date().toISOString().slice(0, 19)}Z (UTC)${auth?.user ? ` by ${auth.user.username}` : ""}`,
      `Filters: ${query.trim() ? `search ${query.trim()}` : "none: every row of the table"}`,
      `Sorted by: ${sortedBy ? `${sortedBy} ${sort?.dir === "desc" ? "descending" : "ascending"}` : "as listed"}`,
      `Rows: ${sorted.length}`,
      "Text that begins with = + - or @ starts with an apostrophe so a spreadsheet does not run it as a formula",
    ].map((line) => `# ${plain(line)}`);
    const lines = [...description, cols.map((c) => escape(c.header)).join(",")];
    for (const row of sorted) lines.push(cols.map((c) => escape(c.value!(row))).join(","));
    const blob = new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${exportName}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    // SRS FR10.3 (Phase 4f): the export made here is recorded in the audit trail too (dataset, rows, filters). The
    // file is already saved; a refusal (a role that may not export) or a network failure does not take it back.
    void api.post("/reports/export-note", {
      dataset: (exportName ?? "table").slice(0, 100), rows: sorted.length,
      filters: (query.trim() ? `search ${query.trim()}` : "none").slice(0, 300),
    }).catch(() => undefined);
  };

  const total = rows?.length ?? 0;

  return (
    <div className="min-w-0">
      {(searchable || toolbar || exportName) && (
        <div className="mb-3 flex flex-wrap items-center gap-2">
          {searchable && (
            <label className="relative min-w-[200px] flex-1 sm:max-w-xs">
              <span className="sr-only">{searchPlaceholder}</span>
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#3F4758]" aria-hidden />
              <input
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(1);
                }}
                placeholder={searchPlaceholder}
                className="h-9 w-full rounded-xl border border-[var(--border)] bg-white pl-9 pr-3 text-sm text-[var(--foreground)] placeholder:text-[#3F4758]"
              />
            </label>
          )}
          {toolbar}
          <div className="ml-auto flex items-center gap-2">
            <div className="relative" ref={columnsRef}>
              <button
                type="button"
                onClick={() => setColumnsOpen((o) => !o)}
                aria-expanded={columnsOpen}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium text-[var(--foreground)] hover:bg-black/[0.03]"
              >
                <Columns3 className="h-3.5 w-3.5" aria-hidden /> Columns
              </button>
              {columnsOpen && (
                <div className="dash-card-tight absolute right-0 top-[calc(100%+0.35rem)] z-30 w-56 !p-2">
                  {columns.map((c) => (
                    <label key={c.key} className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-black/[0.03]">
                      <input
                        type="checkbox"
                        checked={!hidden.has(c.key)}
                        onChange={() =>
                          setHidden((h) => {
                            const next = new Set(h);
                            if (next.has(c.key)) next.delete(c.key);
                            else next.add(c.key);
                            return next;
                          })
                        }
                      />
                      {c.header || c.key}
                    </label>
                  ))}
                </div>
              )}
            </div>
            {exportName && (
              <button
                type="button"
                onClick={exportCsv}
                disabled={!sorted.length}
                title="Download the filtered rows as CSV"
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[var(--border)] bg-white px-3 text-xs font-medium text-[var(--foreground)] hover:bg-black/[0.03] disabled:opacity-50"
              >
                <Download className="h-3.5 w-3.5" aria-hidden /> Export CSV
              </button>
            )}
          </div>
        </div>
      )}

      {error ? (
        <ErrorState message={error} onRetry={onRetry} compact />
      ) : loading && !rows ? (
        <LoadingSkeleton rows={6} />
      ) : (
        <>
          <div className="custom-scrollbar overflow-x-auto rounded-2xl border border-[var(--border)] bg-white">
            <table className="w-full min-w-max border-collapse text-sm">
              <caption className="sr-only">{caption}</caption>
              <thead>
                <tr className="border-b border-[var(--border)] bg-[#F4F7F9]">
                  {visibleColumns.map((c) => {
                    const sortable = Boolean(c.value) && !c.inert;
                    const active = sort?.key === c.key;
                    const Icon = !active ? ArrowUpDown : sort!.dir === "asc" ? ArrowUp : ArrowDown;
                    return (
                      <th
                        key={c.key}
                        scope="col"
                        title={c.headerTitle}
                        aria-sort={active ? (sort!.dir === "asc" ? "ascending" : "descending") : undefined}
                        className={cn(
                          "whitespace-nowrap px-3 py-2.5 text-left text-[11px] font-semibold uppercase tracking-[0.06em] text-[#3F4758]",
                          c.align === "right" && "text-right",
                          c.align === "center" && "text-center"
                        )}
                      >
                        {sortable && c.header ? (
                          <button
                            type="button"
                            onClick={() => toggleSort(c.key)}
                            className={cn("inline-flex items-center gap-1 uppercase hover:text-[#2E3645]", active && "text-[#2E3645]")}
                          >
                            {c.header}
                            <Icon className={cn("h-3 w-3", !active && "opacity-50")} aria-hidden />
                          </button>
                        ) : (
                          c.header
                        )}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {pageRows.map((row) => {
                  const href = rowHref?.(row);
                  return (
                    <tr
                      key={rowKey(row)}
                      onClick={href ? (e) => open(row, e) : undefined}
                      onKeyDown={href ? (e) => e.key === "Enter" && open(row, e) : undefined}
                      tabIndex={href ? 0 : undefined}
                      className={cn(
                        "border-b border-[var(--border)] last:border-0",
                        href && "cursor-pointer hover:bg-[#F4F7F9] focus-visible:bg-[#F4F7F9]"
                      )}
                    >
                      {visibleColumns.map((c) => {
                        const content = c.cell ? c.cell(row) : c.value ? c.value(row) : null;
                        return (
                          <td
                            key={c.key}
                            className={cn(
                              "whitespace-nowrap px-3 py-2.5 align-middle text-[var(--foreground)]",
                              c.align === "right" && "text-right tabular-nums",
                              c.align === "center" && "text-center",
                              c.className
                            )}
                          >
                            {isEmpty(content) ? <span className="text-[#3F4758]">—</span> : content}
                          </td>
                        );
                      })}
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {!pageRows.length && (
              <EmptyState
                compact
                title={total && query ? "No records match this search" : emptyTitle}
                description={total && query ? `Nothing in ${total.toLocaleString("en-GB")} records matches "${query}".` : emptyDescription}
              />
            )}
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[#3F4758]">
            <span aria-live="polite">
              {sorted.length
                ? `Showing ${((current - 1) * pageSize + 1).toLocaleString("en-GB")}–${Math.min(current * pageSize, sorted.length).toLocaleString("en-GB")} of ${sorted.length.toLocaleString("en-GB")}${sorted.length !== total ? ` (filtered from ${total.toLocaleString("en-GB")})` : ""}`
                : `0 of ${total.toLocaleString("en-GB")}`}
              {loading && rows ? " · refreshing…" : ""}
            </span>
            {pageCount > 1 && (
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={current <= 1}
                  aria-label="Previous page"
                  className="rounded-lg border border-[var(--border)] bg-white p-1.5 disabled:opacity-40"
                >
                  <ChevronLeft className="h-4 w-4" aria-hidden />
                </button>
                <span className="px-2">
                  Page {current} of {pageCount}
                </span>
                <button
                  type="button"
                  onClick={() => setPage((p) => Math.min(pageCount, p + 1))}
                  disabled={current >= pageCount}
                  aria-label="Next page"
                  className="rounded-lg border border-[var(--border)] bg-white p-1.5 disabled:opacity-40"
                >
                  <ChevronRight className="h-4 w-4" aria-hidden />
                </button>
              </div>
            )}
          </div>
          {footnote && <div className="mt-2 text-xs text-[#3F4758]">{footnote}</div>}
        </>
      )}
    </div>
  );
}
