import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  Ban,
  Building2,
  CheckCircle2,
  MapPin,
  Network,
  Plus,
  Save,
  Store,
  Warehouse,
} from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { BranchLabel, StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormGrid, Input, Select } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard, TabPanel, Tabs } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { usePermissions } from "@/app/providers";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useLookups } from "@/lib/hooks";

type TabKey = "branches" | "warehouses";

export function NetworkPage() {
  const [tab, setTab] = useState<TabKey>("branches");
  const { can } = usePermissions();

  const canRead = can("org:branches.read") || can("org:warehouses.read");
  if (!canRead) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view branches or warehouses." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Organization"
        title="Network & warehouses"
        description="Branches anchor fiscal calendars, document numbering and branch-level settings. Warehouses belong to a branch and hold the physical location tree where inventory lives."
        icon={Network}
      />
      <Tabs
        value={tab}
        onValueChange={(next) => setTab(next as TabKey)}
        tabs={[
          { value: "branches", label: "Branches", icon: Building2 },
          { value: "warehouses", label: "Warehouses", icon: Warehouse },
        ]}
      >
        <TabPanel value="branches">
          <BranchesTab />
        </TabPanel>
        <TabPanel value="warehouses">
          <WarehousesTab />
        </TabPanel>
      </Tabs>
    </div>
  );
}

function BranchesTab() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [toggleTarget, setToggleTarget] = useState<any | null>(null);

  const list = useQuery({
    queryKey: ["org-branches"],
    queryFn: () => api.get<any[]>("/org/branches"),
    enabled: can("org:branches.read"),
  });

  const warehouses = useQuery({
    queryKey: ["org-warehouses", "all"],
    queryFn: () => api.get<any[]>("/org/warehouses", { query: { limit: 200 } }),
    enabled: can("org:warehouses.read"),
  });

  const rows = list.data ?? [];

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Branch",
        accessorKey: "name",
        cell: ({ row }) => (
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-[var(--primary-soft)] text-[var(--primary)]">
              <Building2 className="size-4" />
            </span>
            <div>
              <p className="text-[0.86rem] font-semibold text-[var(--ink)]">{row.original.name}</p>
              <p className="mono text-[0.72rem] text-[var(--muted)]">{row.original.code}</p>
            </div>
          </div>
        ),
      },
      {
        header: "Warehouses",
        id: "warehouses",
        cell: ({ row }) => (
          <span className="tabular text-[0.82rem] text-[var(--ink-soft)]">
            {(warehouses.data ?? []).filter((w) => w.branch_id === row.original.id).length}
          </span>
        ),
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      { header: "Organization", accessorKey: "organization_id", cell: ({ row }) => <span className="mono text-[0.72rem] text-[var(--muted)]">{row.original.organization_id.slice(0, 8)}</span> },
    ],
    [warehouses.data],
  );

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["org-branches"] });
    void queryClient.invalidateQueries({ queryKey: ["lookup", "branches"] });
  };

  const toggle = async () => {
    if (!toggleTarget) return;
    const wasActive = toggleTarget.status === "active";
    await api.post(`/org/branches/${toggleTarget.id}/${wasActive ? "deactivate" : "activate"}`);
    toast.success(wasActive ? "Branch deactivated" : "Branch activated");
    setToggleTarget(null);
    refresh();
  };

  if (!can("org:branches.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view branches." }} />;
  }

  const activeCount = rows.filter((b) => b.status === "active").length;

  return (
    <div>
      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        <SpotlightCard className="p-4">
          <SectionLabel>Branches</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.7rem] font-semibold leading-none text-[var(--ink)]">{rows.length}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">{activeCount} active</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Warehouses</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.7rem] font-semibold leading-none text-[var(--pine)]">{warehouses.data?.length ?? "—"}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Across all branches</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Scope tip</SectionLabel>
          <p className="mt-2 text-[0.82rem] leading-relaxed text-[var(--ink-soft)]">
            Switch branch in the top bar to scope procurement documents and operational views.
          </p>
        </SpotlightCard>
      </div>

      <DataTable
        data={rows}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => (can("org:branches.update") || can("org:branches.deactivate") ? setToggleTarget(row) : undefined)}
        getRowId={(row) => row.id}
        searchPlaceholder="Search branch code or name…"
        emptyTitle="No branches yet"
        emptyDescription="Create the mill's first branch — usually the head office or primary mill site. Every document and warehouse belongs to a branch."
        emptyAction={
          can("org:branches.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New branch
            </Button>
          ) : undefined
        }
        toolbar={
          can("org:branches.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New branch
            </Button>
          ) : undefined
        }
      />

      {createOpen ? (
        <BranchSheet
          onClose={() => setCreateOpen(false)}
          onSaved={() => {
            setCreateOpen(false);
            refresh();
          }}
        />
      ) : null}

      <ActionDialog
        open={!!toggleTarget}
        onOpenChange={(next) => !next && setToggleTarget(null)}
        title={toggleTarget?.status === "active" ? `Deactivate ${toggleTarget?.name}?` : `Activate ${toggleTarget?.name}?`}
        description={
          toggleTarget?.status === "active"
            ? "Inactive branches cannot be selected on new documents or settings. Existing records stay attached to this branch."
            : "The branch becomes available for new documents, warehouses and settings again."
        }
        confirmLabel={toggleTarget?.status === "active" ? "Deactivate branch" : "Activate branch"}
        tone={toggleTarget?.status === "active" ? "danger" : "primary"}
        onConfirm={toggle}
      />
    </div>
  );
}

function BranchSheet({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post("/org/branches", { body: { code: code.trim().toUpperCase(), name: name.trim() } });
      toast.success("Branch created");
      onSaved();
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
      title="New branch"
      description="Branches are created within the active organization. Codes are immutable and appear on document numbers."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!code.trim() || !name.trim()} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Create branch
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Branch code" required hint="Short uppercase key, e.g. LHR.">
            <Input value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} className="mono" placeholder="e.g. HQ" />
          </Field>
          <Field label="Branch name" required>
            <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Head Office" />
          </Field>
        </FormGrid>
      </div>
    </Sheet>
  );
}

function WarehousesTab() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const lookups = useLookups();
  const [branchFilter, setBranchFilter] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [toggleTarget, setToggleTarget] = useState<any | null>(null);
  const [detailId, setDetailId] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["org-warehouses", branchFilter],
    queryFn: () =>
      api.get<any[]>("/org/warehouses", {
        query: { branch_id: branchFilter || undefined, limit: 200 },
      }),
    enabled: can("org:warehouses.read"),
  });

  const rows = list.data ?? [];

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Warehouse",
        accessorKey: "name",
        cell: ({ row }) => (
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-[var(--info-soft)] text-[var(--info)]">
              <Warehouse className="size-4" />
            </span>
            <div>
              <p className="text-[0.86rem] font-semibold text-[var(--ink)]">{row.original.name}</p>
              <p className="mono text-[0.72rem] text-[var(--muted)]">{row.original.code}</p>
            </div>
          </div>
        ),
      },
      {
        header: "Branch",
        accessorKey: "branch_id",
        cell: ({ row }) => <BranchLabel branchId={row.original.branch_id} lookups={lookups} />,
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      {
        header: "Warehouse ID",
        accessorKey: "id",
        cell: ({ row }) => <span className="mono text-[0.7rem] text-[var(--muted)]">{row.original.id.slice(0, 8)}</span>,
      },
    ],
    [lookups],
  );

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["org-warehouses"] });
    void queryClient.invalidateQueries({ queryKey: ["lookup", "warehouses"] });
  };

  const toggle = async () => {
    if (!toggleTarget) return;
    const wasActive = toggleTarget.status === "active";
    await api.post(`/org/warehouses/${toggleTarget.id}/${wasActive ? "deactivate" : "activate"}`);
    toast.success(wasActive ? "Warehouse deactivated" : "Warehouse activated");
    setToggleTarget(null);
    refresh();
  };

  if (!can("org:warehouses.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view warehouses." }} />;
  }

  return (
    <div>
      <div className="mb-5">
        <InlineNote tone="primary">
          Warehouses organise storage locations. Open a warehouse to manage its location tree in <span className="font-semibold">Storage locations</span>.
        </InlineNote>
      </div>
      <DataTable
        data={rows}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => setDetailId(row.id)}
        getRowId={(row) => row.id}
        searchPlaceholder="Search warehouse code or name…"
        emptyTitle="No warehouses in this view"
        emptyDescription="Create a warehouse inside a branch — receipts and inventory movements require a warehouse and location."
        emptyAction={
          can("org:warehouses.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New warehouse
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            <Select compact value={branchFilter} onChange={(event) => setBranchFilter(event.target.value)} className="!w-auto">
              <option value="">All branches</option>
              {lookups.branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.code} · {b.name}
                </option>
              ))}
            </Select>
            {can("org:warehouses.create") ? (
              <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                New warehouse
              </Button>
            ) : null}
          </>
        }
      />

      {createOpen ? (
        <WarehouseSheet
          branches={lookups.branches}
          defaultBranchId={branchFilter}
          onClose={() => setCreateOpen(false)}
          onSaved={(warehouse) => {
            setCreateOpen(false);
            refresh();
            setDetailId(warehouse.id);
          }}
        />
      ) : null}

      {detailId ? (
        <WarehouseDetailSheet
          warehouseId={detailId}
          onClose={() => setDetailId(null)}
          onToggle={(warehouse) => {
            setDetailId(null);
            setToggleTarget(warehouse);
          }}
        />
      ) : null}

      <ActionDialog
        open={!!toggleTarget}
        onOpenChange={(next) => !next && setToggleTarget(null)}
        title={toggleTarget?.status === "active" ? `Deactivate ${toggleTarget?.name}?` : `Activate ${toggleTarget?.name}?`}
        description={
          toggleTarget?.status === "active"
            ? "Inactive warehouses cannot be selected on new receipts, movements or adjustments. Existing stock stays where it is."
            : "The warehouse becomes available for receiving and inventory operations again."
        }
        confirmLabel={toggleTarget?.status === "active" ? "Deactivate warehouse" : "Activate warehouse"}
        tone={toggleTarget?.status === "active" ? "danger" : "primary"}
        onConfirm={toggle}
      />
    </div>
  );
}

function WarehouseSheet({
  branches,
  defaultBranchId,
  onClose,
  onSaved,
}: {
  branches: any[];
  defaultBranchId?: string;
  onClose: () => void;
  onSaved: (warehouse: any) => void;
}) {
  const [branchId, setBranchId] = useState(defaultBranchId || branches.find((b) => b.status === "active")?.id || "");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<any>("/org/warehouses", {
        body: { branch_id: branchId, code: code.trim().toUpperCase(), name: name.trim() },
      });
      toast.success("Warehouse created");
      onSaved(created);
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
      title="New warehouse"
      description="A warehouse belongs to exactly one branch. After creation, define zones, racks and bins inside it."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!branchId || !code.trim() || !name.trim()} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Create warehouse
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Branch" required>
          <Select value={branchId} onChange={(event) => setBranchId(event.target.value)}>
            <option value="">Select branch…</option>
            {branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.code} · {b.name}
                {b.status !== "active" ? " (inactive)" : ""}
              </option>
            ))}
          </Select>
        </Field>
        <FormGrid cols={2}>
          <Field label="Warehouse code" required>
            <Input value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} className="mono" placeholder="e.g. MAIN-WH" />
          </Field>
          <Field label="Warehouse name" required>
            <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Main Mill Warehouse" />
          </Field>
        </FormGrid>
      </div>
    </Sheet>
  );
}

function WarehouseDetailSheet({
  warehouseId,
  onClose,
  onToggle,
}: {
  warehouseId: string;
  onClose: () => void;
  onToggle: (warehouse: any) => void;
}) {
  const { can } = usePermissions();
  const lookups = useLookups();

  const detail = useQuery({
    queryKey: ["warehouse", warehouseId],
    queryFn: async () => {
      const all = await api.get<any[]>("/org/warehouses", { query: { limit: 200 } });
      return all.find((w) => w.id === warehouseId) ?? null;
    },
  });

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Warehouse" size="md">
        <div className="skeleton h-40 rounded-2xl" />
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Warehouse" size="md">
        <ProblemAlert error={detail.error ?? new Error("Warehouse not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const warehouse = detail.data;
  const branch = lookups.maps.branch.get(warehouse.branch_id);

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          {warehouse.name} <StatusBadge status={warehouse.status} />
        </span>
      }
      description={`${warehouse.code} · ${branch ? branch.name : warehouse.branch_id.slice(0, 8)}`}
      size="md"
    >
      <div className="space-y-4">
        {(can("org:warehouses.update") || can("org:warehouses.deactivate")) && (
          <div className="flex flex-wrap gap-2">
            <Button
              size="sm"
              variant={warehouse.status === "active" ? "ghost" : "primary"}
              leftIcon={warehouse.status === "active" ? <Ban className="size-3.5" /> : <CheckCircle2 className="size-3.5" />}
              onClick={() => onToggle(warehouse)}
            >
              {warehouse.status === "active" ? "Deactivate warehouse" : "Activate warehouse"}
            </Button>
          </div>
        )}
        <Card className="p-5">
          <SectionLabel>Warehouse record</SectionLabel>
          <KeyValue
            className="mt-4"
            columns={2}
            items={[
              { label: "Code", value: <span className="mono">{warehouse.code}</span> },
              { label: "Name", value: warehouse.name },
              { label: "Branch", value: branch ? `${branch.code} · ${branch.name}` : warehouse.branch_id },
              { label: "Status", value: <StatusPill status={warehouse.status} /> },
              { label: "Warehouse ID", value: <span className="mono text-[0.72rem]">{warehouse.id}</span> },
              { label: "Branch ID", value: <span className="mono text-[0.72rem]">{warehouse.branch_id}</span> },
            ]}
          />
        </Card>
        <EmptyState
          compact
          icon={MapPin}
          title="Location tree lives in Storage locations"
          description="Open Organization → Storage locations and select this warehouse to add zones, racks and bins."
          className="!border-[var(--line)] !bg-[var(--surface)]"
        />
        <div className="hidden">
          <Store className="size-4" />
        </div>
      </div>
    </Sheet>
  );
}
