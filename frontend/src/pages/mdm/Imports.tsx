import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  FileUp,
  Play,
  RefreshCw,
  ShieldAlert,
  Trash2,
  Upload,
} from "lucide-react";
import { useMemo, useRef, useState } from "react";
import { toast } from "sonner";

import { StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormGrid, FormSection, Input, Select } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard, TabPanel, Tabs } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { usePermissions } from "@/app/providers";
import { api, errorMessage, triggerDownload } from "@/lib/api";
import { EXPORT_ENTITY_TYPES, IMPORT_ENTITY_TYPES } from "@/lib/constants";
import { fmtDateTime } from "@/lib/format";
import { STATUS_OPTIONS } from "@/lib/status";

type TabKey = "jobs" | "templates" | "governance" | "export";

const ENTITY_LABELS: Record<string, string> = {
  party: "Parties",
  product_category: "Product categories",
  product: "Products",
  product_attribute: "Product attributes",
  unit: "Units",
  product_unit: "Product units",
  product_conversion: "Product conversions",
};

function entityLabel(value: string): string {
  return ENTITY_LABELS[value] ?? value.replace(/_/g, " ");
}

export function ImportsPage() {
  const [tab, setTab] = useState<TabKey>("jobs");
  const { can } = usePermissions();

  const canRead = can("mdm:imports.read") || can("mdm:governance.read") || can("mdm:master_data.export");
  if (!canRead) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view master data imports or exports." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Master data"
        title="Imports & data exchange"
        description="Bulk-load master data from CSV with validated previews and explicit approval, audit governance findings across records, and export clean snapshots for migration or backup."
        icon={FileSpreadsheet}
      />
      <Tabs
        value={tab}
        onValueChange={(next) => setTab(next as TabKey)}
        tabs={[
          { value: "jobs", label: "Import jobs", icon: FileUp },
          { value: "templates", label: "Templates", icon: FileSpreadsheet },
          { value: "governance", label: "Governance", icon: ShieldAlert },
          { value: "export", label: "Export & retention", icon: Download },
        ]}
      >
        <TabPanel value="jobs">
          <JobsTab />
        </TabPanel>
        <TabPanel value="templates">
          <TemplatesTab />
        </TabPanel>
        <TabPanel value="governance">
          <GovernanceTab />
        </TabPanel>
        <TabPanel value="export">
          <ExportTab />
        </TabPanel>
      </Tabs>
    </div>
  );
}

/* ========================================================================== */
/*  Jobs                                                                      */
/* ========================================================================== */

function JobsTab() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [entityFilter, setEntityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [uploadOpen, setUploadOpen] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["mdm-imports", entityFilter, statusFilter],
    queryFn: () =>
      api.get<any[]>("/mdm/imports", {
        query: {
          entity_type: entityFilter || undefined,
          status: statusFilter || undefined,
          limit: 200,
        },
      }),
    enabled: can("mdm:imports.read"),
  });

  const rows = list.data ?? [];

  const stats = useMemo(
    () => ({
      total: rows.length,
      active: rows.filter((r) => ["uploaded", "preview_ready", "approved", "processing"].includes(r.status)).length,
      failed: rows.filter((r) => ["validation_failed", "failed"].includes(r.status)).length,
      completed: rows.filter((r) => ["completed", "completed_with_errors"].includes(r.status)).length,
    }),
    [rows],
  );

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Job",
        accessorKey: "file_name",
        cell: ({ row }) => (
          <div className="min-w-[12rem]">
            <p className="truncate text-[0.86rem] font-semibold text-[var(--ink)]">{row.original.file_name}</p>
            <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">
              {entityLabel(row.original.entity_type)} · {row.original.row_count} rows · {row.original.byte_size} B
            </p>
          </div>
        ),
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      {
        header: "Outcome",
        id: "outcome",
        cell: ({ row }) => (
          <div className="flex flex-wrap items-center gap-1.5 text-[0.74rem]">
            <span className="rounded-full bg-[var(--pine-soft)] px-2 py-0.5 font-semibold text-[var(--pine)]">{row.original.created_count} created</span>
            {row.original.exists_count > 0 ? (
              <span className="rounded-full bg-[var(--info-soft)] px-2 py-0.5 font-semibold text-[var(--info)]">{row.original.exists_count} exist</span>
            ) : null}
            {row.original.blocked_count > 0 ? (
              <span className="rounded-full bg-[var(--amber-soft)] px-2 py-0.5 font-semibold text-[var(--amber)]">{row.original.blocked_count} blocked</span>
            ) : null}
            {row.original.failed_count > 0 ? (
              <span className="rounded-full bg-[var(--danger-soft,#fde8ea)] px-2 py-0.5 font-semibold text-[var(--danger)]">{row.original.failed_count} failed</span>
            ) : null}
            {row.original.warning_count > 0 ? (
              <span className="rounded-full bg-[var(--amber-soft)] px-2 py-0.5 font-semibold text-[var(--amber)]">{row.original.warning_count} warnings</span>
            ) : null}
          </div>
        ),
      },
      {
        header: "Uploaded",
        accessorKey: "created_at",
        cell: ({ row }) => <span className="whitespace-nowrap text-[0.78rem] text-[var(--muted)]">{fmtDateTime(row.original.created_at)}</span>,
      },
    ],
    [],
  );

  if (!can("mdm:imports.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view import jobs." }} />;
  }

  return (
    <div>
      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SpotlightCard className="p-4">
          <SectionLabel>Import jobs</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--ink)]">{stats.total}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">All uploaded files</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>In progress</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--amber)]">{stats.active}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Awaiting preview, approval or execution</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Completed</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--pine)]">{stats.completed}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Executed with or without errors</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Failed validation</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--primary)]">{stats.failed}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Fix rows and re-upload</p>
        </SpotlightCard>
      </div>

      <DataTable
        data={rows}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => setDetailId(row.id)}
        getRowId={(row) => row.id}
        searchPlaceholder="Search file name or entity…"
        emptyTitle="No imports yet"
        emptyDescription="Upload a CSV built from a template. Uploads stay quarantined until previewed, approved and executed."
        emptyAction={
          can("mdm:imports.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Upload className="size-3.5" />} onClick={() => setUploadOpen(true)}>
              Upload CSV
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            <Select compact value={entityFilter} onChange={(event) => setEntityFilter(event.target.value)} className="!w-auto">
              <option value="">All entities</option>
              {IMPORT_ENTITY_TYPES.map((item) => (
                <option key={item} value={item}>
                  {entityLabel(item)}
                </option>
              ))}
            </Select>
            <Select compact value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)} className="!w-auto">
              <option value="">All statuses</option>
              {STATUS_OPTIONS.importJob.map((item) => (
                <option key={item} value={item}>
                  {item.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
            {can("mdm:imports.create") ? (
              <Button variant="primary" size="sm" leftIcon={<Upload className="size-3.5" />} onClick={() => setUploadOpen(true)}>
                Upload CSV
              </Button>
            ) : null}
          </>
        }
      />

      {uploadOpen ? (
        <UploadSheet
          onClose={() => setUploadOpen(false)}
          onUploaded={(job) => {
            setUploadOpen(false);
            void queryClient.invalidateQueries({ queryKey: ["mdm-imports"] });
            setDetailId(job.id);
          }}
        />
      ) : null}

      {detailId ? (
        <JobDetailSheet
          jobId={detailId}
          onClose={() => {
            setDetailId(null);
            void queryClient.invalidateQueries({ queryKey: ["mdm-imports"] });
          }}
        />
      ) : null}
    </div>
  );
}

function UploadSheet({ onClose, onUploaded }: { onClose: () => void; onUploaded: (job: any) => void }) {
  const [entityType, setEntityType] = useState<string>("party");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const template = useQuery({
    queryKey: ["import-template", entityType],
    queryFn: () => api.get<any>(`/mdm/import-templates/${entityType}`),
  });

  const submit = async () => {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const text = await file.text();
      const job = await api.post<any>("/mdm/imports", {
        rawBody: text,
        headers: { "Content-Type": "text/csv" },
        query: { entity_type: entityType, file_name: file.name },
      });
      toast.success("CSV uploaded", { description: `${job.row_count} rows read — preview to validate.` });
      onUploaded(job);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title="Upload CSV"
      description="The file is stored as an immutable payload. Preview validates every row before anything is written to master data."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!file} leftIcon={<Upload className="size-4" />} onClick={() => void submit()}>
            Upload file
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="What are you importing?" required>
          <Select value={entityType} onChange={(event) => setEntityType(event.target.value)}>
            {IMPORT_ENTITY_TYPES.map((item) => (
              <option key={item} value={item}>
                {entityLabel(item)}
              </option>
            ))}
          </Select>
        </Field>

        {template.data ? (
          <div className="rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
            <SectionLabel>Expected CSV header</SectionLabel>
            <p className="mono mt-2 break-all rounded-xl border border-[var(--line)] bg-[var(--panel)] px-3 py-2 text-[0.74rem] text-[var(--ink-soft)]">
              {template.data.csv_header}
            </p>
            <p className="mt-2 text-[0.76rem] leading-relaxed text-[var(--muted)]">
              {template.data.help_text} Natural key: <span className="mono">{template.data.natural_key_field}</span>
            </p>
          </div>
        ) : null}

        <Field label="CSV file" required hint="UTF-8 encoded .csv with the header row shown above.">
          <input
            ref={inputRef}
            type="file"
            accept=".csv,text/csv"
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            className="block w-full cursor-pointer rounded-xl border border-dashed border-[var(--line-strong)] bg-[var(--surface)] px-4 py-6 text-[0.82rem] text-[var(--ink-soft)] file:mr-3 file:cursor-pointer file:rounded-lg file:border-0 file:bg-[var(--primary)] file:px-3 file:py-1.5 file:text-[0.78rem] file:font-semibold file:text-[var(--primary-ink)]"
          />
        </Field>
        {file ? (
          <InlineNote tone="primary">
            Selected <span className="font-semibold">{file.name}</span> · {Math.max(1, Math.round(file.size / 1024))} KB. Upload, then open the job to preview.
          </InlineNote>
        ) : null}
      </div>
    </Sheet>
  );
}

function JobDetailSheet({ jobId, onClose }: { jobId: string; onClose: () => void }) {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [rowStatus, setRowStatus] = useState("");
  const [busyAction, setBusyAction] = useState<string | null>(null);

  const job = useQuery({
    queryKey: ["mdm-import", jobId],
    queryFn: () => api.get<any>(`/mdm/imports/${jobId}`),
  });
  const rows = useQuery({
    queryKey: ["mdm-import-rows", jobId, rowStatus],
    queryFn: () => api.get<any[]>(`/mdm/imports/${jobId}/rows`, { query: { status: rowStatus || undefined, limit: 200 } }),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["mdm-import", jobId] });
    void queryClient.invalidateQueries({ queryKey: ["mdm-import-rows", jobId] });
    void queryClient.invalidateQueries({ queryKey: ["mdm-imports"] });
  };

  const act = async (action: "preview" | "approve" | "execute") => {
    setBusyAction(action);
    try {
      const updated = await api.post<any>(`/mdm/imports/${jobId}/${action}`);
      toast.success(
        action === "preview" ? "Preview complete" : action === "approve" ? "Import approved" : "Import executed",
        {
          description:
            action === "execute"
              ? `${updated.created_count} created · ${updated.failed_count} failed · ${updated.blocked_count} blocked`
              : action === "preview"
                ? `${updated.row_count} rows · ${updated.warning_count} warnings`
                : undefined,
        },
      );
      refresh();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusyAction(null);
    }
  };

  if (job.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Import job" size="xl">
        <div className="skeleton h-56 rounded-2xl" />
      </Sheet>
    );
  }
  if (job.error || !job.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Import job" size="xl">
        <ProblemAlert error={job.error ?? new Error("Import job not found")} onRetry={() => void job.refetch()} />
      </Sheet>
    );
  }

  const j = job.data;
  const rowList: any[] = rows.data ?? [];

  const rowColumns: ColumnDef<any>[] = [
    {
      header: "Row",
      accessorKey: "row_number",
      cell: ({ row }) => <span className="mono text-[0.78rem] text-[var(--muted)]">#{row.original.row_number}</span>,
    },
    {
      header: "Natural key",
      accessorKey: "natural_key",
      cell: ({ row }) => <span className="mono text-[0.8rem] font-medium text-[var(--ink)]">{row.original.natural_key || "—"}</span>,
    },
    { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
    {
      header: "Detail",
      id: "detail",
      cell: ({ row }) => (
        <div className="max-w-md text-[0.78rem] leading-snug">
          {row.original.error_detail ? (
            <p className="text-[var(--danger)]">
              {row.original.error_field ? <span className="mono mr-1 font-semibold">{row.original.error_field}:</span> : null}
              {row.original.error_detail}
            </p>
          ) : null}
          {row.original.warning_detail ? <p className="text-[var(--amber)]">{row.original.warning_detail}</p> : null}
          {!row.original.error_detail && !row.original.warning_detail ? <span className="text-[var(--muted)]">—</span> : null}
        </div>
      ),
    },
  ];

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          <span className="truncate">{j.file_name}</span>
          <StatusBadge status={j.status} />
        </span>
      }
      description={`${entityLabel(j.entity_type)} · ${j.row_count} rows · sha256 ${j.file_sha256.slice(0, 12)}… · uploaded ${fmtDateTime(j.created_at)}`}
      size="xl"
    >
      <div className="space-y-5">
        {j.status === "validation_failed" ? (
          <InlineNote tone="amber">Validation found blocking errors. Review the failed rows below, correct the CSV and upload a new file.</InlineNote>
        ) : null}
        {j.status === "preview_ready" ? (
          <InlineNote tone="primary">Preview is ready. Review the row outcomes then approve to authorize execution.</InlineNote>
        ) : null}
        {j.status === "approved" ? (
          <InlineNote tone="pine">Approved and ready to execute. Execution writes valid rows and leaves blocked rows untouched.</InlineNote>
        ) : null}

        <div className="flex flex-wrap gap-2">
          {can("mdm:imports.preview") && ["uploaded", "preview_ready", "validation_failed"].includes(j.status) ? (
            <Button
              size="sm"
              variant="secondary"
              loading={busyAction === "preview"}
              leftIcon={<RefreshCw className="size-3.5" />}
              onClick={() => void act("preview")}
            >
              Preview rows
            </Button>
          ) : null}
          {can("mdm:imports.preview") && j.status === "preview_ready" ? (
            <Button
              size="sm"
              variant="primary"
              loading={busyAction === "approve"}
              leftIcon={<CheckCircle2 className="size-3.5" />}
              onClick={() => void act("approve")}
            >
              Approve import
            </Button>
          ) : null}
          {can("mdm:imports.execute") && j.status === "approved" ? (
            <Button
              size="sm"
              variant="primary"
              loading={busyAction === "execute"}
              leftIcon={<Play className="size-3.5" />}
              onClick={() => void act("execute")}
            >
              Execute import
            </Button>
          ) : null}
        </div>

        <Card className="p-5">
          <SectionLabel>Job summary</SectionLabel>
          <KeyValue
            className="mt-4"
            columns={4}
            items={[
              { label: "Entity", value: entityLabel(j.entity_type) },
              { label: "Mode", value: <span className="capitalize">{j.mode}</span> },
              { label: "Rows", value: <span className="tabular">{j.row_count}</span> },
              { label: "Created", value: <span className="tabular font-semibold text-[var(--pine)]">{j.created_count}</span> },
              { label: "Already exist", value: <span className="tabular text-[var(--info)]">{j.exists_count}</span> },
              { label: "Blocked", value: <span className="tabular text-[var(--amber)]">{j.blocked_count}</span> },
              { label: "Failed", value: <span className="tabular text-[var(--danger)]">{j.failed_count}</span> },
              { label: "Warnings", value: <span className="tabular text-[var(--amber)]">{j.warning_count}</span> },
              { label: "Previewed", value: j.previewed_at ? fmtDateTime(j.previewed_at) : "—" },
              { label: "Approved", value: j.approved_at ? fmtDateTime(j.approved_at) : "—" },
              { label: "Executed", value: j.executed_at ? fmtDateTime(j.executed_at) : "—" },
              { label: "Completed", value: j.completed_at ? fmtDateTime(j.completed_at) : "—" },
            ]}
          />
        </Card>

        <div>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <SectionLabel>Row results</SectionLabel>
            <Select compact value={rowStatus} onChange={(event) => setRowStatus(event.target.value)} className="!w-auto">
              <option value="">All rows</option>
              {STATUS_OPTIONS.importRow.map((item) => (
                <option key={item} value={item}>
                  {item.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
          </div>
          <DataTable
            data={rowList}
            columns={rowColumns}
            loading={rows.isLoading}
            error={rows.error}
            onRetry={() => void rows.refetch()}
            getRowId={(row) => row.id}
            searchable={false}
            pageSize={50}
            dense
            emptyTitle="No row details"
            emptyDescription="Preview the job to populate per-row validation results."
          />
        </div>
      </div>
    </Sheet>
  );
}

/* ========================================================================== */
/*  Templates                                                                 */
/* ========================================================================== */

function TemplatesTab() {
  const [selected, setSelected] = useState<string>("party");

  const list = useQuery({
    queryKey: ["mdm-import-templates"],
    queryFn: () => api.get<any[]>("/mdm/import-templates"),
  });

  const template = useQuery({
    queryKey: ["import-template", selected],
    queryFn: () => api.get<any>(`/mdm/import-templates/${selected}`),
  });

  const downloadTemplate = () => {
    if (!template.data) return;
    triggerDownload(`${selected}-import-template.csv`, `${template.data.csv_header}\n`);
  };

  const fieldColumns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Column",
        accessorKey: "name",
        cell: ({ row }) => (
          <div>
            <p className="mono text-[0.8rem] font-semibold text-[var(--ink)]">{row.original.name}</p>
            <p className="mt-0.5 max-w-sm text-[0.74rem] leading-snug text-[var(--muted)]">{row.original.help_text}</p>
          </div>
        ),
      },
      {
        header: "Kind",
        accessorKey: "kind",
        cell: ({ row }) => (
          <span className="inline-flex items-center rounded-full bg-[var(--info-soft)] px-2 py-0.5 text-[0.68rem] font-bold uppercase tracking-wide text-[var(--info)]">
            {row.original.kind}
          </span>
        ),
      },
      {
        header: "Required",
        accessorKey: "required",
        cell: ({ row }) =>
          row.original.required ? (
            <span className="text-[0.78rem] font-semibold text-[var(--primary)]">Required</span>
          ) : (
            <span className="text-[0.78rem] text-[var(--muted)]">Optional</span>
          ),
      },
      {
        header: "Rules",
        id: "rules",
        cell: ({ row }) => (
          <div className="space-y-1 text-[0.74rem] text-[var(--ink-soft)]">
            <p>max {row.original.max_length}</p>
            {row.original.choices?.length ? (
              <p className="mono break-all text-[0.68rem] text-[var(--muted)]">{row.original.choices.join(" | ")}</p>
            ) : null}
            {row.original.ref_entity ? <p className="text-[var(--muted)]">ref: {row.original.ref_entity}</p> : null}
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <div className="grid gap-4 lg:grid-cols-[16rem_1fr]">
      <Card className="h-fit p-2">
        <div className="space-y-0.5">
          {(list.data ?? []).map((item) => (
            <button
              key={item.entity_type}
              type="button"
              onClick={() => setSelected(item.entity_type)}
              className={`flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2.5 text-left text-[0.82rem] font-medium transition-colors ${
                selected === item.entity_type
                  ? "bg-[var(--primary-soft)] text-[var(--primary)]"
                  : "text-[var(--ink-soft)] hover:bg-[var(--surface)]"
              }`}
            >
              <span>{entityLabel(item.entity_type)}</span>
              <span className="tabular text-[0.7rem] text-[var(--muted)]">{item.fields.length}</span>
            </button>
          ))}
        </div>
      </Card>

      <div>
        {template.isLoading ? (
          <div className="skeleton h-64 rounded-2xl" />
        ) : template.error ? (
          <ProblemAlert error={template.error} onRetry={() => void template.refetch()} />
        ) : template.data ? (
          <Card className="p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-display text-[1.3rem] font-semibold text-[var(--ink)]">{entityLabel(template.data.entity_type)}</p>
                <p className="mt-1 max-w-2xl text-[0.82rem] leading-relaxed text-[var(--muted)]">{template.data.help_text}</p>
              </div>
              <Button size="sm" variant="secondary" leftIcon={<Download className="size-3.5" />} onClick={downloadTemplate}>
                Download header CSV
              </Button>
            </div>
            <div className="mt-4 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
              <SectionLabel>CSV header</SectionLabel>
              <p className="mono mt-2 break-all text-[0.78rem] text-[var(--ink-soft)]">{template.data.csv_header}</p>
              <p className="mt-2 text-[0.76rem] text-[var(--muted)]">
                Natural key field: <span className="mono font-semibold text-[var(--ink)]">{template.data.natural_key_field}</span>
              </p>
            </div>
            <div className="mt-5">
              <SectionLabel>Fields ({template.data.fields.length})</SectionLabel>
              <div className="mt-2.5">
                <DataTable
                  data={template.data.fields}
                  columns={fieldColumns}
                  getRowId={(row) => row.name}
                  searchable={false}
                  dense
                  emptyTitle="No fields"
                />
              </div>
            </div>
          </Card>
        ) : null}
      </div>
    </div>
  );
}

/* ========================================================================== */
/*  Governance                                                                */
/* ========================================================================== */

function GovernanceTab() {
  const { can } = usePermissions();
  const findings = useQuery({
    queryKey: ["mdm-governance-findings"],
    queryFn: () => api.get<any[]>("/mdm/governance/findings", { query: { limit: 200 } }),
    enabled: can("mdm:governance.read"),
  });

  const rows = findings.data ?? [];

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Entity",
        accessorKey: "entity_code",
        cell: ({ row }) => (
          <div>
            <p className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{row.original.entity_code}</p>
            <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">{entityLabel(row.original.entity_type)}</p>
          </div>
        ),
      },
      {
        header: "Check",
        accessorKey: "check",
        cell: ({ row }) => <span className="mono text-[0.78rem] text-[var(--ink-soft)]">{row.original.check}</span>,
      },
      { header: "Severity", accessorKey: "severity", cell: ({ row }) => <StatusPill status={row.original.severity} /> },
      {
        header: "Message",
        accessorKey: "message",
        cell: ({ row }) => <span className="text-[0.82rem] leading-snug text-[var(--ink-soft)]">{row.original.message}</span>,
      },
    ],
    [],
  );

  if (!can("mdm:governance.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view governance findings." }} />;
  }

  const bySeverity = (severity: string) => rows.filter((r) => r.severity === severity).length;

  return (
    <div>
      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        <SpotlightCard className="p-4">
          <SectionLabel>Blocking findings</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--primary)]">{bySeverity("blocking")}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Must be resolved before clean export</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Warnings</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--amber)]">{bySeverity("warning")}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Review for data quality</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Information</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--info)]">{bySeverity("info")}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Helpful observations</p>
        </SpotlightCard>
      </div>

      <DataTable
        data={rows}
        columns={columns}
        loading={findings.isLoading}
        error={findings.error}
        onRetry={() => void findings.refetch()}
        getRowId={(row) => `${row.entity_type}-${row.entity_id}-${row.check}`}
        searchPlaceholder="Search code, check or message…"
        emptyTitle="No governance findings"
        emptyDescription="Master data passed every governance rule — duplicate checks, missing links and reference integrity are clean."
        toolbar={
          <Button size="sm" variant="secondary" leftIcon={<RefreshCw className="size-3.5" />} onClick={() => void findings.refetch()}>
            Re-scan
          </Button>
        }
      />
    </div>
  );
}

/* ========================================================================== */
/*  Export & retention                                                        */
/* ========================================================================== */

function ExportTab() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [entityType, setEntityType] = useState<string>("product");
  const [busy, setBusy] = useState(false);
  const [purgeOpen, setPurgeOpen] = useState(false);
  const [olderThanDays, setOlderThanDays] = useState("30");
  const [purgeLimit, setPurgeLimit] = useState("");

  const exportEntity = async () => {
    setBusy(true);
    try {
      const result = await api.get<any>(`/mdm/master-data/export/${entityType}`, { query: { limit: 2000 } });
      triggerDownload(result.file_name, result.csv_text);
      toast.success(`Exported ${result.row_count} ${entityLabel(entityType).toLowerCase()}`, {
        description: result.file_name,
      });
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="p-5">
        <div className="flex items-center gap-2">
          <Download className="size-4 text-[var(--primary)]" />
          <SectionLabel>Governed CSV export</SectionLabel>
        </div>
        <p className="mt-2 text-[0.82rem] leading-relaxed text-[var(--muted)]">
          Export a clean, formula-neutralised CSV snapshot of any governed entity. Exports include only this organization&apos;s records and preserve reference codes.
        </p>
        <div className="mt-4 flex flex-wrap items-end gap-2.5">
          <Field label="Entity" className="min-w-[14rem] flex-1">
            <Select value={entityType} onChange={(event) => setEntityType(event.target.value)}>
              {EXPORT_ENTITY_TYPES.map((item) => (
                <option key={item} value={item}>
                  {entityLabel(item)}
                </option>
              ))}
            </Select>
          </Field>
          <Button
            variant="primary"
            loading={busy}
            disabled={!can("mdm:master_data.export")}
            leftIcon={<Download className="size-4" />}
            onClick={() => void exportEntity()}
          >
            Export CSV
          </Button>
        </div>
        {!can("mdm:master_data.export") ? (
          <div className="mt-3">
            <InlineNote tone="amber">Your role does not include the master data export permission.</InlineNote>
          </div>
        ) : null}
      </Card>

      <Card className="p-5">
        <div className="flex items-center gap-2">
          <Archive className="size-4 text-[var(--primary)]" />
          <SectionLabel>Payload retention & purge</SectionLabel>
        </div>
        <p className="mt-2 text-[0.82rem] leading-relaxed text-[var(--muted)]">
          Uploaded CSV payloads are retained for a bounded window for audit and re-preview. Purge removes original payloads older than the chosen age; job metadata and row outcomes stay intact.
        </p>
        <div className="mt-4">
          <InlineNote tone="amber">
            <span className="font-semibold">Irreversible:</span> purged payloads cannot be re-previewed. Only completed or abandoned jobs outside the window are purged.
          </InlineNote>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-2.5">
          <Button
            variant="danger"
            leftIcon={<Trash2 className="size-4" />}
            disabled={!can("mdm:imports.retention.manage")}
            onClick={() => setPurgeOpen(true)}
          >
            Purge old payloads
          </Button>
          {!can("mdm:imports.retention.manage") ? (
            <span className="text-[0.76rem] text-[var(--muted)]">Requires the import retention permission.</span>
          ) : null}
        </div>
      </Card>

      {purgeOpen ? (
        <Sheet
          open
          onOpenChange={(next) => !next && setPurgeOpen(false)}
          title="Purge old import payloads"
          description="Deletes stored CSV payloads for jobs older than the threshold and expires abandoned uploads."
          size="sm"
          footer={
            <>
              <Button variant="ghost" onClick={() => setPurgeOpen(false)}>
                Cancel
              </Button>
              <Button
                variant="danger"
                leftIcon={<Trash2 className="size-4" />}
                disabled={!olderThanDays || Number(olderThanDays) <= 0}
                onClick={async () => {
                  try {
                    const result = await api.post<any>("/mdm/imports/purge-payloads", {
                      query: {
                        older_than_days: Number(olderThanDays),
                        limit: purgeLimit ? Number(purgeLimit) : undefined,
                      },
                    });
                    toast.success(`Purged ${result.purged_count} payload${result.purged_count === 1 ? "" : "s"}`, {
                      description: `${result.abandoned_jobs_expired} abandoned jobs expired · ${result.abandoned_rows_cleared} rows cleared`,
                    });
                    setPurgeOpen(false);
                    void queryClient.invalidateQueries({ queryKey: ["mdm-imports"] });
                  } catch (err) {
                    toast.error(errorMessage(err));
                  }
                }}
              >
                Purge payloads
              </Button>
            </>
          }
        >
          <div className="space-y-4">
            <FormSection title="Threshold">
              <FormGrid cols={2}>
                <Field label="Older than (days)" required hint="Minimum job age to purge.">
                  <Input type="number" min="1" value={olderThanDays} onChange={(event) => setOlderThanDays(event.target.value)} className="mono" />
                </Field>
                <Field label="Batch limit" hint="Optional cap per run.">
                  <Input type="number" min="1" value={purgeLimit} onChange={(event) => setPurgeLimit(event.target.value)} className="mono" placeholder="No limit" />
                </Field>
              </FormGrid>
            </FormSection>
            <InlineNote tone="amber">
              Abandoned uploads older than the abandonment window are expired regardless of age threshold. Completed jobs keep their audit trail.
            </InlineNote>
          </div>
        </Sheet>
      ) : null}
    </div>
  );
}
