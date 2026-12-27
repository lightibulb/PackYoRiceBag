import {
  flexRender,
  getCoreRowModel,
  getFilteredRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ArrowUpDown, ChevronLeft, ChevronRight, Search, X, type LucideIcon } from "lucide-react";
import { useEffect, useMemo, useState, type ReactNode } from "react";

import { EmptyState, LoadingBlock, ProblemAlert } from "@/components/ui/Feedback";
import { cn } from "@/lib/cn";

export interface DataTableProps<T> {
  data: T[];
  columns: ColumnDef<T, any>[];
  loading?: boolean;
  error?: unknown;
  onRetry?: () => void;
  onRowClick?: (row: T) => void;
  getRowId?: (row: T, index: number) => string;
  emptyTitle?: string;
  emptyDescription?: string;
  emptyAction?: ReactNode;
  emptyIcon?: LucideIcon;
  searchable?: boolean;
  searchPlaceholder?: string;
  toolbar?: ReactNode;
  initialSorting?: SortingState;
  pageSize?: number;
  dense?: boolean;
  initialGlobalFilter?: string;
  className?: string;
  footerNote?: ReactNode;
}

export function DataTable<T>({
  data,
  columns,
  loading = false,
  error,
  onRetry,
  onRowClick,
  getRowId,
  emptyTitle = "Nothing here yet",
  emptyDescription,
  emptyAction,
  emptyIcon,
  searchable = true,
  searchPlaceholder = "Search…",
  toolbar,
  initialSorting = [],
  pageSize = 25,
  dense = false,
  initialGlobalFilter = "",
  className,
  footerNote,
}: DataTableProps<T>) {
  const [sorting, setSorting] = useState<SortingState>(initialSorting);
  const [globalFilter, setGlobalFilter] = useState(initialGlobalFilter);
  const [page, setPage] = useState(0);

  const table = useReactTable({
    data,
    columns,
    state: { sorting, globalFilter },
    onSortingChange: setSorting,
    onGlobalFilterChange: setGlobalFilter,
    getRowId,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    globalFilterFn: (row, _columnId, filterValue) => {
      const needle = String(filterValue).toLowerCase().trim();
      if (!needle) return true;
      try {
        return JSON.stringify(row.original).toLowerCase().includes(needle);
      } catch {
        return false;
      }
    },
  });

  const rows = table.getRowModel().rows;
  const pageCount = Math.max(1, Math.ceil(rows.length / pageSize));
  useEffect(() => {
    setPage(0);
  }, [globalFilter, data]);
  useEffect(() => {
    if (page > pageCount - 1) setPage(pageCount - 1);
  }, [page, pageCount]);
  const paged = useMemo(() => rows.slice(page * pageSize, (page + 1) * pageSize), [rows, page, pageSize]);
  const totalFiltered = rows.length;

  return (
    <div className={cn("panel overflow-hidden", className)}>
      {(toolbar || searchable) && (
        <div className="flex flex-col gap-2.5 border-b border-[var(--line)] px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          {searchable ? (
            <label className="relative block w-full sm:max-w-xs">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-[var(--muted)]" />
              <input
                value={globalFilter}
                onChange={(event) => setGlobalFilter(event.target.value)}
                placeholder={searchPlaceholder}
                aria-label={searchPlaceholder}
                className="control control-sm !pl-9 !pr-8"
              />
              {globalFilter ? (
                <button
                  type="button"
                  aria-label="Clear search"
                  onClick={() => setGlobalFilter("")}
                  className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-0.5 text-[var(--muted)] hover:text-[var(--ink)]"
                >
                  <X className="size-3.5" />
                </button>
              ) : null}
            </label>
          ) : (
            <span />
          )}
          {toolbar ? <div className="flex flex-wrap items-center gap-2">{toolbar}</div> : null}
        </div>
      )}

      {error && data.length === 0 ? (
        <div className="p-4">
          <ProblemAlert error={error} onRetry={onRetry} />
        </div>
      ) : loading && data.length === 0 ? (
        <LoadingBlock rows={6} />
      ) : data.length === 0 ? (
        <EmptyState
          icon={emptyIcon}
          title={emptyTitle}
          description={emptyDescription}
          action={emptyAction}
          compact
        />
      ) : rows.length === 0 ? (
        <EmptyState title="No matches" description="Try a different search phrase." compact />
      ) : (
        <>
          <div className="relative overflow-x-auto">
            {loading ? (
              <div className="absolute inset-x-0 top-0 z-10 h-0.5 overflow-hidden bg-[var(--primary-soft)]">
                <div className="h-full w-1/3 animate-pulse rounded-full bg-[var(--primary)]" />
              </div>
            ) : null}
            <table className="w-full min-w-[640px] border-collapse text-left">
              <thead>
                <tr className="bg-[var(--surface)]/80">
                  {table.getHeaderGroups()[0]?.headers.map((header) => {
                    const canSort = header.column.getCanSort();
                    const sorted = header.column.getIsSorted();
                    return (
                      <th
                        key={header.id}
                        scope="col"
                        className={cn(
                          "whitespace-nowrap border-b border-[var(--line)] px-4 text-[0.66rem] font-bold uppercase tracking-[0.13em] text-[var(--muted)]",
                          dense ? "py-2.5" : "py-3",
                        )}
                      >
                        {header.isPlaceholder ? null : canSort ? (
                          <button
                            type="button"
                            onClick={header.column.getToggleSortingHandler()}
                            className="inline-flex items-center gap-1.5 rounded-md text-left uppercase tracking-[0.13em] transition-colors hover:text-[var(--ink)]"
                          >
                            {flexRender(header.column.columnDef.header, header.getContext())}
                            {sorted === "asc" ? (
                              <ArrowUp className="size-3 text-[var(--primary)]" />
                            ) : sorted === "desc" ? (
                              <ArrowDown className="size-3 text-[var(--primary)]" />
                            ) : (
                              <ArrowUpDown className="size-3 opacity-40" />
                            )}
                          </button>
                        ) : (
                          flexRender(header.column.columnDef.header, header.getContext())
                        )}
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {paged.map((row, index) => (
                  <tr
                    key={row.id}
                    onClick={onRowClick ? () => onRowClick(row.original) : undefined}
                    onKeyDown={
                      onRowClick
                        ? (event) => {
                            if (event.key === "Enter" || event.key === " ") {
                              event.preventDefault();
                              onRowClick(row.original);
                            }
                          }
                        : undefined
                    }
                    tabIndex={onRowClick ? 0 : undefined}
                    role={onRowClick ? "button" : undefined}
                    className={cn(
                      "fade-up border-b border-[var(--line)] last:border-b-0",
                      onRowClick &&
                        "cursor-pointer transition-colors duration-150 hover:bg-[color-mix(in_srgb,var(--primary)_5%,var(--surface))] focus-visible:bg-[var(--primary-soft)]",
                    )}
                    style={{ animationDelay: `${Math.min(index, 12) * 22}ms` }}
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td
                        key={cell.id}
                        className={cn(
                          "px-4 align-middle text-[0.85rem] text-[var(--ink)]",
                          dense ? "py-2.5" : "py-3.5",
                        )}
                      >
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--line)] bg-[var(--surface)]/60 px-4 py-2.5 text-[0.75rem] text-[var(--muted)]">
            <span>
              {footerNote ?? (
                <>
                  Showing{" "}
                  <span className="font-semibold text-[var(--ink-soft)]">
                    {rows.length === 0 ? 0 : page * pageSize + 1}–{Math.min((page + 1) * pageSize, totalFiltered)}
                  </span>{" "}
                  of <span className="font-semibold text-[var(--ink-soft)]">{totalFiltered}</span>
                  {totalFiltered !== data.length ? ` (filtered from ${data.length})` : ""}
                </>
              )}
            </span>
            {pageCount > 1 ? (
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  aria-label="Previous page"
                  disabled={page === 0}
                  onClick={() => setPage((p) => Math.max(0, p - 1))}
                  className="flex size-7 items-center justify-center rounded-lg border border-[var(--line)] bg-[var(--panel)] text-[var(--ink-soft)] disabled:opacity-40 enabled:hover:border-[var(--primary)]"
                >
                  <ChevronLeft className="size-3.5" />
                </button>
                <span className="tabular px-1 font-medium text-[var(--ink-soft)]">
                  {page + 1} / {pageCount}
                </span>
                <button
                  type="button"
                  aria-label="Next page"
                  disabled={page >= pageCount - 1}
                  onClick={() => setPage((p) => Math.min(pageCount - 1, p + 1))}
                  className="flex size-7 items-center justify-center rounded-lg border border-[var(--line)] bg-[var(--panel)] text-[var(--ink-soft)] disabled:opacity-40 enabled:hover:border-[var(--primary)]"
                >
                  <ChevronRight className="size-3.5" />
                </button>
              </div>
            ) : null}
          </div>
        </>
      )}
    </div>
  );
}
