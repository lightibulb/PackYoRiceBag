import { useQuery } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  Activity,
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  Download,
  Filter,
  Globe2,
  History,
  RefreshCw,
  Search,
  ShieldAlert,
  X,
} from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, Input, Select } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard, TabPanel, Tabs } from "@/components/ui/Layout";
import { Sheet } from "@/components/ui/Overlay";
import { usePermissions } from "@/app/providers";
import { api, triggerDownload } from "@/lib/api";
import { fmtDateTime, fmtPermission, fmtRelative } from "@/lib/format";

type TabKey = "org" | "platform";

interface AuditFilters {
  action: string;
  category: string;
  actorUserId: string;
  resourceType: string;
  resourceId: string;
  outcome: string;
  sinceDate: string;
  untilDate: string;
}

const EMPTY_FILTERS: AuditFilters = {
  action: "",
  category: "",
  actorUserId: "",
  resourceType: "",
  resourceId: "",
  outcome: "",
  sinceDate: "",
  untilDate: "",
};

function buildQuery(filters: AuditFilters) {
  return {
    action: filters.action.trim() || undefined,
    category: filters.category.trim() || undefined,
    actor_user_id: filters.actorUserId.trim() || undefined,
    resource_type: filters.resourceType.trim() || undefined,
    resource_id: filters.resourceId.trim() || undefined,
    outcome: filters.outcome || undefined,
    since: filters.sinceDate ? new Date(`${filters.sinceDate}T00:00:00`).toISOString() : undefined,
    until: filters.untilDate ? new Date(`${filters.untilDate}T23:59:59.999`).toISOString() : undefined,
    limit: 200,
  };
}

export function AuditPage() {
  const { can } = usePermissions();
  const [tab, setTab] = useState<TabKey>("org");

  const canOrg = can("audit:events.read");
  const canPlatform = can("iam:platform.audit.read");

  if (!canOrg && !canPlatform) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view audit events." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Governance"
        title="Audit trail"
        description="An append-only ledger of security-relevant actions. Organization events are strictly scoped to this organization; platform events cover cross-organization operations and carry request metadata."
        icon={History}
      />
      <Tabs
        value={tab}
        onValueChange={(next) => setTab(next as TabKey)}
        tabs={[
          ...(canOrg ? [{ value: "org" as TabKey, label: "Organization events", icon: ShieldAlert }] : []),
          ...(canPlatform ? [{ value: "platform" as TabKey, label: "Platform events", icon: Globe2 }] : []),
        ]}
      >
        <TabPanel value="org">
          {canOrg ? <OrgEventsTab /> : <ProblemAlert error={{ title: "Access restricted", detail: `Requires ${fmtPermission("audit:events.read")}.` }} />}
        </TabPanel>
        <TabPanel value="platform">
          {canPlatform ? <PlatformEventsTab /> : <ProblemAlert error={{ title: "Access restricted", detail: "Requires platform audit permission." }} />}
        </TabPanel>
      </Tabs>
    </div>
  );
}

function outcomeTone(outcome: string): "pine" | "danger" | "amber" | "neutral" {
  if (outcome === "success") return "pine";
  if (outcome === "failure") return "danger";
  if (outcome === "denied") return "amber";
  return "neutral";
}

function OutcomeChip({ outcome }: { outcome: string }) {
  const tone = outcomeTone(outcome);
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[0.7rem] font-semibold capitalize ${
        tone === "pine"
          ? "bg-[var(--pine-soft)] text-[var(--pine)]"
          : tone === "danger"
            ? "bg-[color-mix(in_srgb,#9b1c2c_12%,transparent)] text-[var(--danger)]"
            : tone === "amber"
              ? "bg-[var(--amber-soft)] text-[var(--amber)]"
              : "bg-[var(--surface)] text-[var(--muted)]"
      }`}
    >
      {outcome === "success" ? <CheckCircle2 className="size-3" /> : outcome === "denied" ? <Ban className="size-3" /> : outcome === "failure" ? <AlertTriangle className="size-3" /> : null}
      {outcome}
    </span>
  );
}

function FilterBar({
  filters,
  onChange,
  onClear,
}: {
  filters: AuditFilters;
  onChange: (next: AuditFilters) => void;
  onClear: () => void;
}) {
  const activeCount = Object.values(filters).filter((v) => v.trim() !== "").length;
  return (
    <Card className="mb-4 p-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Filter className="size-4 text-[var(--primary)]" />
          <SectionLabel>Filters</SectionLabel>
          {activeCount > 0 ? (
            <span className="rounded-full bg-[var(--primary-soft)] px-2 py-0.5 text-[0.75rem] font-bold text-[var(--primary)]">{activeCount}</span>
          ) : null}
        </div>
        {activeCount > 0 ? (
          <Button size="sm" variant="ghost" leftIcon={<X className="size-3.5" />} onClick={onClear}>
            Clear filters
          </Button>
        ) : null}
      </div>
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Action">
          <Input value={filters.action} onChange={(event) => onChange({ ...filters, action: event.target.value })} placeholder="e.g. iam.user.created" className="mono !text-[0.78rem]" />
        </Field>
        <Field label="Category">
          <Input value={filters.category} onChange={(event) => onChange({ ...filters, category: event.target.value })} placeholder="e.g. access_control" className="mono !text-[0.78rem]" />
        </Field>
        <Field label="Outcome">
          <Select value={filters.outcome} onChange={(event) => onChange({ ...filters, outcome: event.target.value })}>
            <option value="">Any outcome</option>
            <option value="success">Success</option>
            <option value="failure">Failure</option>
            <option value="denied">Denied</option>
          </Select>
        </Field>
        <Field label="Actor user ID">
          <Input value={filters.actorUserId} onChange={(event) => onChange({ ...filters, actorUserId: event.target.value })} placeholder="UUID" className="mono !text-[0.78rem]" />
        </Field>
        <Field label="Resource type">
          <Input value={filters.resourceType} onChange={(event) => onChange({ ...filters, resourceType: event.target.value })} placeholder="e.g. contract" className="mono !text-[0.78rem]" />
        </Field>
        <Field label="Resource ID">
          <Input value={filters.resourceId} onChange={(event) => onChange({ ...filters, resourceId: event.target.value })} placeholder="UUID or code" className="mono !text-[0.78rem]" />
        </Field>
        <Field label="Since">
          <Input type="date" value={filters.sinceDate} onChange={(event) => onChange({ ...filters, sinceDate: event.target.value })} />
        </Field>
        <Field label="Until">
          <Input type="date" value={filters.untilDate} onChange={(event) => onChange({ ...filters, untilDate: event.target.value })} />
        </Field>
      </div>
    </Card>
  );
}

function OrgEventsTab() {
  const [filters, setFilters] = useState<AuditFilters>(EMPTY_FILTERS);
  const [applied, setApplied] = useState<AuditFilters>(EMPTY_FILTERS);
  const [detail, setDetail] = useState<any | null>(null);

  const events = useQuery({
    queryKey: ["audit-org-events", applied],
    queryFn: () => api.get<any[]>("/audit/events", { query: buildQuery(applied) }),
  });

  const rows = events.data ?? [];

  const stats = useMemo(
    () => ({
      total: rows.length,
      denied: rows.filter((r) => r.outcome === "denied").length,
      failures: rows.filter((r) => r.outcome === "failure").length,
      categories: new Set(rows.map((r) => r.category)).size,
    }),
    [rows],
  );

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "When",
        accessorKey: "occurred_at",
        cell: ({ row }) => (
          <div className="whitespace-nowrap">
            <p className="text-[0.8rem] font-medium text-[var(--ink)]">{fmtRelative(row.original.occurred_at)}</p>
            <p className="text-[0.7rem] text-[var(--muted)]">{fmtDateTime(row.original.occurred_at)}</p>
          </div>
        ),
      },
      {
        header: "Event",
        accessorKey: "action",
        cell: ({ row }) => (
          <div className="min-w-0">
            <p className="mono truncate text-[0.78rem] font-semibold text-[var(--ink)]">{row.original.action}</p>
            <p className="mt-0.5 text-[0.7rem] text-[var(--muted)]">
              <span className="capitalize">{String(row.original.category).replace(/_/g, " ")}</span>
              {row.original.resource_type ? (
                <>
                  {" "}· {row.original.resource_type}
                  {row.original.resource_id ? ` ${String(row.original.resource_id).slice(0, 8)}` : ""}
                </>
              ) : null}
            </p>
          </div>
        ),
      },
      { header: "Outcome", accessorKey: "outcome", cell: ({ row }) => <OutcomeChip outcome={row.original.outcome} /> },
      {
        header: "Severity",
        accessorKey: "severity",
        cell: ({ row }) => <StatusPill status={row.original.severity} />,
      },
      {
        header: "Actor",
        id: "actor",
        cell: ({ row }) => (
          <div className="text-[0.76rem]">
            <p className="capitalize text-[var(--ink-soft)]">{row.original.actor_type}</p>
            {row.original.actor_user_id ? <p className="mono text-[0.75rem] text-[var(--muted)]">{row.original.actor_user_id.slice(0, 8)}</p> : null}
          </div>
        ),
      },
    ],
    [],
  );

  const exportCsv = () => {
    if (rows.length === 0) return;
    const header = "occurred_at,action,category,outcome,severity,actor_type,actor_user_id,resource_type,resource_id,correlation_id\n";
    const csv = rows
      .map((r) =>
        [
          r.occurred_at,
          r.action,
          r.category,
          r.outcome,
          r.severity,
          r.actor_type,
          r.actor_user_id ?? "",
          r.resource_type ?? "",
          r.resource_id ?? "",
          r.correlation_id ?? "",
        ]
          .map((value) => `"${String(value ?? "").replace(/"/g, '""')}"`)
          .join(","),
      )
      .join("\n");
    triggerDownload(`audit-org-events-${new Date().toISOString().slice(0, 10)}.csv`, header + csv);
    toast.success(`Exported ${rows.length} audit events`);
  };

  return (
    <div>
      <div className="mb-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SpotlightCard className="p-4">
          <SectionLabel>Events in view</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--ink)]">{stats.total}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Up to 200 most recent matching</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Denied attempts</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--amber)]">{stats.denied}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Authorization refusals</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Failures</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--danger)]">{stats.failures}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Actions that did not complete</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Categories</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--info)]">{stats.categories}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Distinct functional areas</p>
        </SpotlightCard>
      </div>

      <FilterBar
        filters={filters}
        onChange={setFilters}
        onClear={() => {
          setFilters(EMPTY_FILTERS);
          setApplied(EMPTY_FILTERS);
        }}
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Button variant="primary" size="sm" leftIcon={<Search className="size-3.5" />} onClick={() => setApplied({ ...filters })}>
          Apply filters
        </Button>
        <Button variant="secondary" size="sm" leftIcon={<RefreshCw className="size-3.5" />} onClick={() => void events.refetch()}>
          Refresh
        </Button>
        <Button variant="ghost" size="sm" leftIcon={<Download className="size-3.5" />} disabled={rows.length === 0} onClick={exportCsv}>
          Export current view
        </Button>
        <span className="ml-auto text-[0.76rem] text-[var(--muted)]">
          {events.isFetching ? "Loading…" : `${rows.length} event${rows.length === 1 ? "" : "s"}`}
        </span>
      </div>

      <DataTable
        data={rows}
        columns={columns}
        loading={events.isLoading}
        error={events.error}
        onRetry={() => void events.refetch()}
        onRowClick={(row) => setDetail(row)}
        getRowId={(row) => row.id}
        searchable={false}
        pageSize={50}
        dense
        emptyTitle="No audit events match"
        emptyDescription="Adjust the filters or clear them to see the organization's full recent history."
      />

      {detail ? (
        <Sheet
          open
          onOpenChange={(next) => !next && setDetail(null)}
          title={detail.action}
          description={`${detail.category} · ${fmtDateTime(detail.occurred_at)}`}
          size="lg"
        >
          <AuditDetailBody event={detail} />
        </Sheet>
      ) : null}
    </div>
  );
}

function PlatformEventsTab() {
  const [filters, setFilters] = useState<AuditFilters>(EMPTY_FILTERS);
  const [applied, setApplied] = useState<AuditFilters>(EMPTY_FILTERS);
  const [detailId, setDetailId] = useState<string | null>(null);

  const events = useQuery({
    queryKey: ["audit-platform-events", applied],
    queryFn: () => api.get<any[]>("/audit/platform/events", { query: buildQuery(applied), org: false }),
  });

  const rows = events.data ?? [];

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "When",
        accessorKey: "occurred_at",
        cell: ({ row }) => (
          <div className="whitespace-nowrap">
            <p className="text-[0.8rem] font-medium text-[var(--ink)]">{fmtRelative(row.original.occurred_at)}</p>
            <p className="text-[0.7rem] text-[var(--muted)]">{fmtDateTime(row.original.occurred_at)}</p>
          </div>
        ),
      },
      {
        header: "Event",
        accessorKey: "action",
        cell: ({ row }) => (
          <div className="min-w-0">
            <p className="mono truncate text-[0.78rem] font-semibold text-[var(--ink)]">{row.original.action}</p>
            <p className="mt-0.5 text-[0.7rem] text-[var(--muted)]">
              <span className="capitalize">{String(row.original.category).replace(/_/g, " ")}</span>
              {row.original.source ? ` · ${row.original.source}` : ""}
            </p>
          </div>
        ),
      },
      { header: "Outcome", accessorKey: "outcome", cell: ({ row }) => <OutcomeChip outcome={row.original.outcome} /> },
      { header: "Severity", accessorKey: "severity", cell: ({ row }) => <StatusPill status={row.original.severity} /> },
      {
        header: "Actor",
        id: "actor",
        cell: ({ row }) => (
          <div className="text-[0.76rem]">
            <p className="text-[var(--ink-soft)]">{row.original.actor_display || row.original.actor_type}</p>
            {row.original.actor_user_id ? <p className="mono text-[0.75rem] text-[var(--muted)]">{row.original.actor_user_id.slice(0, 8)}</p> : null}
          </div>
        ),
      },
    ],
    [],
  );

  return (
    <div>
      <div className="mb-4">
        <InlineNote tone="primary">
          Platform events are those that carry no organization scope — provisioning, global account administration and platform configuration. They include actor display names, request IDs, source and client IP for forensic review.
        </InlineNote>
      </div>

      <FilterBar
        filters={filters}
        onChange={setFilters}
        onClear={() => {
          setFilters(EMPTY_FILTERS);
          setApplied(EMPTY_FILTERS);
        }}
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Button variant="primary" size="sm" leftIcon={<Search className="size-3.5" />} onClick={() => setApplied({ ...filters })}>
          Apply filters
        </Button>
        <Button variant="secondary" size="sm" leftIcon={<RefreshCw className="size-3.5" />} onClick={() => void events.refetch()}>
          Refresh
        </Button>
        <span className="ml-auto text-[0.76rem] text-[var(--muted)]">
          {events.isFetching ? "Loading…" : `${rows.length} event${rows.length === 1 ? "" : "s"}`}
        </span>
      </div>

      <DataTable
        data={rows}
        columns={columns}
        loading={events.isLoading}
        error={events.error}
        onRetry={() => void events.refetch()}
        onRowClick={(row) => setDetailId(row.id)}
        getRowId={(row) => row.id}
        searchable={false}
        pageSize={50}
        dense
        emptyTitle="No platform events match"
        emptyDescription="Adjust the filters or clear them to see platform-wide activity."
      />

      {detailId ? <PlatformEventDetailSheet eventId={detailId} initial={rows.find((r) => r.id === detailId) ?? null} onClose={() => setDetailId(null)} /> : null}
    </div>
  );
}

function PlatformEventDetailSheet({
  eventId,
  initial,
  onClose,
}: {
  eventId: string;
  initial: any | null;
  onClose: () => void;
}) {
  const detail = useQuery({
    queryKey: ["audit-platform-event", eventId],
    queryFn: () => api.get<any>(`/audit/platform/events/${eventId}`, { org: false }),
    initialData: initial ?? undefined,
  });

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Platform audit event" size="lg">
        <div className="skeleton h-48 rounded-2xl" />
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Platform audit event" size="lg">
        <ProblemAlert error={detail.error ?? new Error("Event not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const event = detail.data;
  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={event.action}
      description={`${event.category} · ${fmtDateTime(event.occurred_at)}`}
      size="lg"
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <OutcomeChip outcome={event.outcome} />
          <StatusBadge status={event.severity} />
          <span className="rounded-full bg-[var(--surface)] px-2.5 py-0.5 text-[0.7rem] font-semibold text-[var(--muted)]">schema v{event.schema_version}</span>
        </div>
        <AuditDetailBody event={event} />
      </div>
    </Sheet>
  );
}

function AuditDetailBody({ event }: { event: any }) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <OutcomeChip outcome={event.outcome} />
        <StatusBadge status={event.severity} />
      </div>
      <Card className="p-5">
        <SectionLabel>Event identity</SectionLabel>
        <KeyValue
          className="mt-4"
          columns={2}
          items={[
            { label: "Event ID", value: <span className="mono break-all text-[0.72rem]">{event.id}</span> },
            { label: "Action", value: <span className="mono">{event.action}</span> },
            { label: "Category", value: <span className="capitalize">{String(event.category).replace(/_/g, " ")}</span> },
            { label: "Outcome", value: <span className="capitalize">{event.outcome}</span> },
            { label: "Severity", value: <span className="capitalize">{event.severity}</span> },
            { label: "Occurred", value: fmtDateTime(event.occurred_at) },
            { label: "Persisted", value: fmtDateTime(event.persisted_at) },
            { label: "Actor type", value: <span className="capitalize">{event.actor_type}</span> },
            {
              label: "Actor",
              value: event.actor_display ? (
                <span>
                  {event.actor_display}
                  {event.actor_user_id ? <span className="mono ml-1.5 text-[0.72rem] text-[var(--muted)]">{event.actor_user_id}</span> : null}
                </span>
              ) : event.actor_user_id ? (
                <span className="mono text-[0.74rem]">{event.actor_user_id}</span>
              ) : (
                "—"
              ),
            },
            { label: "Organization", value: event.org_id ? <span className="mono text-[0.72rem]">{event.org_id}</span> : "— (platform)" },
            { label: "Branch", value: event.branch_id ? <span className="mono text-[0.72rem]">{event.branch_id}</span> : "—" },
            { label: "Warehouse", value: event.warehouse_id ? <span className="mono text-[0.72rem]">{event.warehouse_id}</span> : "—" },
          ]}
        />
      </Card>

      <Card className="p-5">
        <SectionLabel>Resource &amp; correlation</SectionLabel>
        <KeyValue
          className="mt-4"
          columns={2}
          items={[
            { label: "Resource type", value: event.resource_type || "—" },
            { label: "Resource ID", value: event.resource_id ? <span className="mono break-all text-[0.72rem]">{event.resource_id}</span> : "—" },
            { label: "Correlation ID", value: event.correlation_id ? <span className="mono break-all text-[0.72rem]">{event.correlation_id}</span> : "—" },
            ...(event.request_id !== undefined ? [{ label: "Request ID", value: event.request_id ? <span className="mono break-all text-[0.72rem]">{event.request_id}</span> : "—" }] : []),
            ...(event.source !== undefined ? [{ label: "Source", value: event.source || "—" }] : []),
            ...(event.client_ip !== undefined ? [{ label: "Client IP", value: <span className="mono text-[0.72rem]">{event.client_ip || "—"}</span> }] : []),
          ]}
        />
      </Card>

      <Card className="p-5">
        <SectionLabel>Metadata</SectionLabel>
        {event.metadata && Object.keys(event.metadata).length > 0 ? (
          <pre className="mono mt-3 overflow-x-auto whitespace-pre-wrap break-all rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3.5 text-[0.76rem] leading-relaxed text-[var(--ink-soft)]">
            {JSON.stringify(event.metadata, null, 2)}
          </pre>
        ) : (
          <p className="mt-2 text-[0.8rem] text-[var(--muted)]">No structured metadata recorded (or redacted for this event).</p>
        )}
      </Card>
    </div>
  );
}
