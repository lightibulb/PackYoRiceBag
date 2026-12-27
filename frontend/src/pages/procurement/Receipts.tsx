import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  Ban,
  CheckCircle2,
  MapPin,
  PackageCheck,
  Plus,
  RotateCcw,
  Save,
  Warehouse,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";

import { BranchLabel, PartyLabel, QtyText, StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormGrid, Input, Select, Textarea } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard, TabPanel, Tabs } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { useBranch, usePermissions } from "@/app/providers";
import { api } from "@/lib/api";
import { fmtDate, fmtDateTime, fmtDecimal, fmtRelative, todayInput } from "@/lib/format";
import { useLookups } from "@/lib/hooks";
import { STATUS_OPTIONS } from "@/lib/status";

export function ReceiptsPage() {
  const { branchId } = useBranch();
  const { can } = usePermissions();
  const lookups = useLookups();
  const [status, setStatus] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["purchase-receipts", branchId, status],
    queryFn: () =>
      api.get<any[]>("/procurement/purchase-receipts", {
        query: { branch_id: branchId ?? undefined, status: status || undefined, limit: 200 },
      }),
    enabled: can("procurement:purchase_receipts.read"),
  });

  const rows = list.data ?? [];
  const stats = useMemo(
    () => ({
      draft: rows.filter((r) => r.status === "draft").length,
      posted: rows.filter((r) => r.status === "posted").length,
      reversed: rows.filter((r) => r.status === "reversed").length,
      postedQty: rows.filter((r) => r.status === "posted").reduce((acc, r) => acc + Number(r.inventory_quantity || 0), 0),
    }),
    [rows],
  );

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Receipt",
        accessorKey: "receipt_number",
        cell: ({ row }) => (
          <div>
            <p className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{row.original.receipt_number}</p>
            <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">{fmtDate(row.original.receipt_date)} · {fmtRelative(row.original.created_at)}</p>
          </div>
        ),
      },
      {
        header: "Supplier / product",
        id: "supplier",
        cell: ({ row }) => (
          <div className="min-w-[10rem]">
            <p className="truncate text-[0.82rem] font-medium text-[var(--ink)]"><PartyLabel partyId={row.original.supplier_party_id} lookups={lookups} /></p>
            <p className="truncate text-[0.72rem] text-[var(--muted)]">{lookups.maps.product.get(row.original.product_id)?.name ?? "Product"}</p>
          </div>
        ),
      },
      {
        header: "Inventory qty",
        accessorKey: "inventory_quantity",
        cell: ({ row }) => <QtyText value={row.original.inventory_quantity} unit={row.original.unit_code} bold />,
      },
      {
        header: "Storage",
        id: "storage",
        cell: ({ row }) => (
          <div className="text-[0.78rem] text-[var(--ink-soft)]">
            <p>{lookups.maps.warehouse.get(row.original.warehouse_id)?.name ?? row.original.warehouse_id.slice(0, 8)}</p>
            <p className="mono text-[0.7rem] text-[var(--muted)]">location {row.original.location_id.slice(0, 8)}</p>
          </div>
        ),
      },
      {
        header: "Lot",
        accessorKey: "lot_code",
        cell: ({ row }) => (row.original.lot_code ? <span className="mono text-[0.78rem] text-[var(--info)]">{row.original.lot_code}</span> : <span className="text-[var(--muted)]">—</span>),
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
    ],
    [lookups],
  );

  if (!can("procurement:purchase_receipts.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view purchase receipts." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Procure to pay"
        title="Receiving"
        description="Quality-accepted loads become inventory. Receipts create lots and stock movements when posted, and preserve the exact quality evidence snapshot."
        icon={PackageCheck}
        actions={
          can("procurement:purchase_receipts.create") ? (
            <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => setCreateOpen(true)}>
              New receipt
            </Button>
          ) : null
        }
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SpotlightCard className="p-4">
          <SectionLabel>Draft receipts</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--amber)]">{stats.draft}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Awaiting posting to inventory</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Posted receipts</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--pine)]">{stats.posted}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Stock and lots recorded</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Posted inventory</SectionLabel>
          <p className="font-display-clean tabular mt-2 text-[1.6rem] font-semibold leading-none text-[var(--ink)]">{fmtDecimal(stats.postedQty, 0)}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">in base receiving units</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Reversed receipts</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--plum)]">{stats.reversed}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Posted entries later reversed</p>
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
        emptyTitle="No purchase receipts"
        emptyDescription="Receipts are raised from a finalized, accepted quality inspection. Create one to bring accepted paddy into inventory."
        emptyAction={
          can("procurement:purchase_receipts.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New receipt
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            <Select compact value={status} onChange={(event) => setStatus(event.target.value)} className="!w-auto !min-w-[10.5rem]">
              <option value="">All statuses</option>
              {STATUS_OPTIONS.receipt.map((item) => (
                <option key={item} value={item}>
                  {item.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
            {can("procurement:purchase_receipts.create") ? (
              <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                New receipt
              </Button>
            ) : null}
          </>
        }
      />

      {createOpen ? (
        <ReceiptCreateSheet
          onClose={() => setCreateOpen(false)}
          onCreated={(receipt) => {
            setCreateOpen(false);
            void list.refetch();
            setDetailId(receipt.id);
          }}
        />
      ) : null}

      {detailId ? (
        <ReceiptDetailSheet
          receiptId={detailId}
          onClose={() => {
            setDetailId(null);
            void list.refetch();
          }}
        />
      ) : null}
    </div>
  );
}

function LocationSelect({
  warehouseId,
  value,
  onChange,
  purpose = "receiving",
}: {
  warehouseId: string;
  value: string;
  onChange: (value: string) => void;
  purpose?: string;
}) {
  const locations = useQuery({
    queryKey: ["locations-for-warehouse", warehouseId, purpose],
    queryFn: () =>
      api.get<any[]>(`/org/warehouses/${warehouseId}/locations`, {
        query: { limit: 200, sort_by: "code", order: "asc" },
      }),
    enabled: !!warehouseId,
  });
  const all = locations.data ?? [];
  const preferred = all.filter((l) => l.purpose === purpose);
  const list = preferred.length > 0 ? preferred : all;
  return (
    <Field label="Storage location" required hint={warehouseId ? (preferred.length > 0 ? `Showing ${purpose} locations.` : "No purpose-specific locations; showing all active locations.") : "Choose a warehouse first."}>
      <Select value={value} onChange={(event) => onChange(event.target.value)} disabled={!warehouseId}>
        <option value="">Select location…</option>
        {list.map((loc) => (
          <option key={loc.id} value={loc.id}>
            {loc.code} · {loc.name} ({loc.purpose.replace(/_/g, " ")})
          </option>
        ))}
      </Select>
    </Field>
  );
}

function ReceiptCreateSheet({ onClose, onCreated }: { onClose: () => void; onCreated: (receipt: any) => void }) {
  const { branchId } = useBranch();
  const lookups = useLookups();
  const [inspectionId, setInspectionId] = useState("");
  const [warehouseId, setWarehouseId] = useState("");
  const [locationId, setLocationId] = useState("");
  const [receiptDate, setReceiptDate] = useState(todayInput());
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const eligible = useQuery({
    queryKey: ["eligible-inspections-for-receipt", branchId],
    queryFn: () =>
      api.get<any[]>("/procurement/quality-operations/inspections", {
        query: { view: "eligible_for_receiving", branch_id: branchId ?? undefined, limit: 200 },
      }),
  });

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<any>("/procurement/purchase-receipts", {
        body: {
          quality_inspection_id: inspectionId,
          warehouse_id: warehouseId,
          location_id: locationId,
          receipt_date: receiptDate || null,
          notes: notes || null,
        },
      });
      toast.success("Purchase receipt drafted", { description: created.receipt_number });
      onCreated(created);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  // Receipt commit happens on post; informational confirmation shown in sheet footer.

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title="Draft a purchase receipt"
      description="Choose a quality inspection that is eligible for receiving, then route the physical quantity to a warehouse and location."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            loading={busy}
            disabled={!inspectionId || !warehouseId || !locationId}
            leftIcon={<Save className="size-4" />}
            onClick={() => void submit()}
          >
            Save draft
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Quality inspection" required hint="Only finalized inspections with an authoritative accepted or conditionally accepted decision are eligible.">
          <Select value={inspectionId} onChange={(event) => setInspectionId(event.target.value)}>
            <option value="">Select eligible inspection…</option>
            {eligible.data?.map((ins) => (
              <option key={ins.id} value={ins.id}>
                {ins.inspection_number} · {lookups.maps.product.get(ins.product_id)?.name ?? "Product"} · {lookups.maps.party.get(ins.supplier_party_id)?.display_name ?? "Supplier"}
              </option>
            ))}
          </Select>
        </Field>
        {eligible.isSuccess && eligible.data.length === 0 ? (
          <InlineNote tone="amber">
            No inspections are currently eligible for receiving. Finalize a quality decision as accepted or conditionally accepted first.
          </InlineNote>
        ) : null}
        <FormGrid cols={2}>
          <Field label="Warehouse" required>
            <Select
              value={warehouseId}
              onChange={(event) => {
                setWarehouseId(event.target.value);
                setLocationId("");
              }}
            >
              <option value="">Select warehouse…</option>
              {lookups.warehouses.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.code} · {w.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Receipt date">
            <Input type="date" value={receiptDate} onChange={(event) => setReceiptDate(event.target.value)} />
          </Field>
        </FormGrid>
        <LocationSelect warehouseId={warehouseId} value={locationId} onChange={setLocationId} />
        <Field label="Receiving notes">
          <Textarea rows={2} value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Godown condition, bag count, stack assignment…" />
        </Field>
      </div>
    </Sheet>
  );
}

function ReceiptDetailSheet({ receiptId, onClose }: { receiptId: string; onClose: () => void }) {
  const { can } = usePermissions();
  const lookups = useLookups();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState("overview");
  const [dialog, setDialog] = useState<null | "post" | "cancel" | "reverse">(null);
  const [editOpen, setEditOpen] = useState(false);

  const detail = useQuery({
    queryKey: ["purchase-receipt", receiptId],
    queryFn: () => api.get<any>(`/procurement/purchase-receipts/${receiptId}`),
    enabled: !!receiptId,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["purchase-receipt", receiptId] });
    void queryClient.invalidateQueries({ queryKey: ["purchase-receipts"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard-receipts"] });
  };

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Purchase receipt" size="xl">
        <div className="skeleton h-64 rounded-2xl" />
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Purchase receipt" size="xl">
        <ProblemAlert error={detail.error ?? new Error("Receipt not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const r = detail.data;
  const movements: any[] = r.inventory_movements ?? [];
  const canPost = r.status === "draft" && can("procurement:purchase_receipts.post");
  const canCancel = r.status === "draft" && can("procurement:purchase_receipts.cancel");
  const canReverse = r.status === "posted" && can("procurement:purchase_receipts.reverse");
  const canEdit = r.status === "draft" && can("procurement:purchase_receipts.update");

  const act = async (path: string, body?: unknown) => {
    await api.post(`/procurement/purchase-receipts/${receiptId}/${path}`, {
      body: body ?? undefined,
      query: { expected_version: r.version },
    });
    refresh();
  };

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          <span className="mono">{r.receipt_number}</span>
          <StatusBadge status={r.status} />
        </span>
      }
      description={`${lookups.maps.party.get(r.supplier_party_id)?.display_name ?? "Supplier"} · ${lookups.maps.product.get(r.product_id)?.name ?? "Product"} · ${fmtDate(r.receipt_date)}`}
      size="xl"
    >
      <div className="space-y-5">
        {r.status === "cancelled" ? (
          <InlineNote tone="amber">
            <span className="font-semibold">Cancelled {fmtDateTime(r.cancelled_at)}</span> — {r.cancel_reason}
          </InlineNote>
        ) : null}
        {r.status === "reversed" ? (
          <InlineNote tone="amber">
            <span className="font-semibold">Reversed {fmtDateTime(r.reversed_at)}</span> — {r.reverse_reason}
          </InlineNote>
        ) : null}
        {r.status === "posted" ? (
          <InlineNote tone="pine">
            Posted {fmtDateTime(r.posted_at)} to {lookups.maps.warehouse.get(r.warehouse_id)?.name ?? "warehouse"}.
            {r.lot_code ? ` Inventory lot ${r.lot_code} created.` : ""}
          </InlineNote>
        ) : null}

        <div className="flex flex-wrap gap-2">
          {canEdit ? (
            <Button size="sm" variant="secondary" onClick={() => setEditOpen(true)}>
              Edit draft
            </Button>
          ) : null}
          {canPost ? (
            <Button size="sm" variant="primary" leftIcon={<CheckCircle2 className="size-3.5" />} onClick={() => setDialog("post")}>
              Post to inventory
            </Button>
          ) : null}
          {canCancel ? (
            <Button size="sm" variant="ghost" leftIcon={<Ban className="size-3.5" />} onClick={() => setDialog("cancel")}>
              Cancel receipt
            </Button>
          ) : null}
          {canReverse ? (
            <Button size="sm" variant="ghost" leftIcon={<RotateCcw className="size-3.5" />} onClick={() => setDialog("reverse")}>
              Reverse posting
            </Button>
          ) : null}
          {r.quality_inspection_id ? (
            <Link to={`/procurement/quality`} className="inline-flex items-center text-[0.8rem] font-semibold text-[var(--primary)] hover:underline">
              Quality evidence
            </Link>
          ) : null}
        </div>

        <div className="grid gap-3 sm:grid-cols-3">
          <div className="panel p-4">
            <SectionLabel>Inventory quantity</SectionLabel>
            <p className="font-display-clean tabular mt-2 text-[1.5rem] font-semibold leading-none text-[var(--ink)]">
              {fmtDecimal(r.inventory_quantity, 3)} <span className="text-[0.8rem] text-[var(--muted)]">{r.unit_code}</span>
            </p>
          </div>
          <div className="panel p-4">
            <SectionLabel>Physical quantity</SectionLabel>
            <p className="font-display-clean tabular mt-2 text-[1.5rem] font-semibold leading-none text-[var(--ink)]">
              {fmtDecimal(r.physical_quantity, 3)} <span className="text-[0.8rem] text-[var(--muted)]">{r.unit_code}</span>
            </p>
          </div>
          <div className="panel p-4">
            <SectionLabel>Quality adjusted</SectionLabel>
            <p className="font-display-clean tabular mt-2 text-[1.5rem] font-semibold leading-none text-[var(--primary)]">
              {fmtDecimal(r.quality_adjusted_quantity, 3)} <span className="text-[0.8rem] text-[var(--muted)]">{r.unit_code}</span>
            </p>
          </div>
        </div>

        {r.status === "draft" && (r.source_ticket_status !== "finalized" || r.quality_decision_authoritative === false || r.source_evidence_valid === false) ? (
          <InlineNote tone="amber">
            Source evidence checks: ticket {r.source_ticket_status ?? "unknown"}, decision authoritative {String(r.quality_decision_authoritative ?? "unknown")}, evidence valid {String(r.source_evidence_valid ?? "unknown")}. Posting may be rejected until evidence is restored.
          </InlineNote>
        ) : null}

        <Tabs
          value={tab}
          onValueChange={setTab}
          tabs={[
            { value: "overview", label: "Overview" },
            { value: "inventory", label: "Lot & movements", count: movements.length },
            { value: "quality", label: "Quality snapshot" },
          ]}
        >
          <TabPanel value="overview">
            <Card className="p-5">
              <SectionLabel>Receipt record</SectionLabel>
              <KeyValue
                className="mt-4"
                columns={3}
                items={[
                  { label: "Receipt number", value: <span className="mono">{r.receipt_number}</span> },
                  { label: "Branch", value: <BranchLabel branchId={r.branch_id} lookups={lookups} /> },
                  { label: "Status", value: <StatusPill status={r.status} /> },
                  { label: "Supplier", value: <PartyLabel partyId={r.supplier_party_id} lookups={lookups} /> },
                  { label: "Product", value: lookups.maps.product.get(r.product_id)?.name ?? r.product_id.slice(0, 8) },
                  { label: "Receipt date", value: fmtDate(r.receipt_date) },
                  { label: "Warehouse", value: lookups.maps.warehouse.get(r.warehouse_id)?.name ?? r.warehouse_id.slice(0, 8) },
                  { label: "Location", value: <span className="mono">{r.location_id}</span> },
                  { label: "Lot", value: r.lot_code ? <span className="mono text-[var(--info)]">{r.lot_code}</span> : "Not yet created" },
                  { label: "Gate entry", value: <span className="mono">{r.gate_entry_id.slice(0, 8)}</span> },
                  { label: "Ticket", value: <span className="mono">{r.weighbridge_ticket_id.slice(0, 8)}</span> },
                  { label: "Inspection", value: <span className="mono">{r.quality_inspection_id.slice(0, 8)}</span> },
                  { label: "Contract", value: r.contract_id ? <span className="mono">{lookups.maps.contract.get(r.contract_id)?.contract_number ?? r.contract_id.slice(0, 8)}</span> : "—" },
                  { label: "Purchase order", value: r.purchase_order_id ? <span className="mono">{lookups.maps.purchaseOrder.get(r.purchase_order_id)?.order_number ?? r.purchase_order_id.slice(0, 8)}</span> : "—" },
                  { label: "Version", value: <span className="mono">v{r.version}</span> },
                ]}
              />
              {r.notes ? (
                <div className="mt-5 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
                  <SectionLabel>Receiving notes</SectionLabel>
                  <p className="mt-1.5 whitespace-pre-wrap text-[0.86rem] leading-relaxed text-[var(--ink-soft)]">{r.notes}</p>
                </div>
              ) : null}
            </Card>
          </TabPanel>
          <TabPanel value="inventory">
            {movements.length === 0 ? (
              <EmptyState
                compact
                icon={Warehouse}
                title="No inventory movements yet"
                description="Posting the receipt creates the lot and stock movements in the warehouse location."
              />
            ) : (
              <div className="space-y-2.5">
                {movements.map((m: any) => (
                  <div key={m.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
                    <div>
                      <p className="text-[0.86rem] font-semibold text-[var(--ink)]">
                        {m.movement_kind.replace(/_/g, " ")} · <span className="mono">{fmtDecimal(m.quantity_delta, 3)} {m.unit_code}</span>
                      </p>
                      <p className="mt-0.5 text-[0.74rem] text-[var(--muted)]">
                        {m.source_module} · {m.source_document_number} line {m.source_line_no} · posted {fmtDateTime(m.posted_at)}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 text-[0.76rem] text-[var(--muted)]">
                      <MapPin className="size-3.5" /> location <span className="mono">{m.location_id.slice(0, 8)}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </TabPanel>
          <TabPanel value="quality">
            <Card className="p-5">
              <SectionLabel>Quality evidence snapshot</SectionLabel>
              <p className="mt-1.5 text-[0.78rem] text-[var(--muted)]">
                Frozen at receipt creation so later policy or inspection changes never rewrite posted history.
              </p>
              <pre className="mono mt-4 max-h-96 overflow-auto rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4 text-[0.72rem] leading-relaxed text-[var(--ink-soft)]">
                {JSON.stringify(r.quality_snapshot ?? {}, null, 2)}
              </pre>
            </Card>
          </TabPanel>
        </Tabs>
      </div>

      {editOpen ? (
        <ReceiptEditSheet
          receipt={r}
          onClose={() => setEditOpen(false)}
          onSaved={() => {
            setEditOpen(false);
            refresh();
          }}
        />
      ) : null}

      <ActionDialog
        open={dialog === "post"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Post receipt to inventory?"
        description="Posting creates the inventory lot and stock movement. The receipt becomes immutable except for a governed reversal."
        confirmLabel="Post receipt"
        onConfirm={async () => {
          await act("post");
          toast.success("Receipt posted", { description: "Inventory lot and movement created." });
        }}
      />
      <ActionDialog
        open={dialog === "cancel"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Cancel draft receipt?"
        description="The draft receipt will be cancelled. Quality evidence is untouched; a new receipt can be drafted from the same inspection."
        confirmLabel="Cancel receipt"
        tone="danger"
        requireReason
        onConfirm={async (reason) => {
          await act("cancel", { reason });
          toast.success("Receipt cancelled");
        }}
      />
      <ActionDialog
        open={dialog === "reverse"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Reverse posted receipt?"
        description="A contra stock movement offsets the original posting while both records remain in the ledger. A reason is mandatory."
        confirmLabel="Reverse receipt"
        tone="danger"
        requireReason
        onConfirm={async (reason) => {
          await act("reverse", { reason });
          toast.success("Receipt reversed");
        }}
      />
    </Sheet>
  );
}

function ReceiptEditSheet({ receipt, onClose, onSaved }: { receipt: any; onClose: () => void; onSaved: () => void }) {
  const lookups = useLookups();
  const [warehouseId, setWarehouseId] = useState(receipt.warehouse_id);
  const [locationId, setLocationId] = useState(receipt.location_id);
  const [receiptDate, setReceiptDate] = useState(receipt.receipt_date?.slice(0, 10) ?? todayInput());
  const [notes, setNotes] = useState(receipt.notes ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.patch(`/procurement/purchase-receipts/${receipt.id}`, {
        query: { expected_version: receipt.version },
        body: {
          warehouse_id: warehouseId,
          location_id: locationId,
          receipt_date: receiptDate,
          notes: notes || null,
        },
      });
      toast.success("Receipt draft updated");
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
      title="Edit receipt draft"
      description="Warehouse, location, date and notes can change until the receipt is posted."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Save changes
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Warehouse" required>
            <Select
              value={warehouseId}
              onChange={(event) => {
                setWarehouseId(event.target.value);
                setLocationId("");
              }}
            >
              {lookups.warehouses.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.code} · {w.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Receipt date">
            <Input type="date" value={receiptDate} onChange={(event) => setReceiptDate(event.target.value)} />
          </Field>
        </FormGrid>
        <LocationSelect warehouseId={warehouseId} value={locationId} onChange={setLocationId} />
        <Field label="Notes">
          <Textarea rows={2} value={notes} onChange={(event) => setNotes(event.target.value)} />
        </Field>
      </div>
    </Sheet>
  );
}
