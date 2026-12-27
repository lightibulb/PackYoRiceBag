import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  Ban,
  Calculator,
  CheckCircle2,
  Copy,
  FilePlus2,
  History,
  Plus,
  Receipt,
  Scale,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";

import { BranchLabel, MoneyText, PartyLabel, StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormGrid, Input, Select, Textarea } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard, TabPanel, Tabs } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { useBranch, usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { RECONCILIATION_SCOPES } from "@/lib/constants";
import { fmtDate, fmtDateTime, fmtDecimal, fmtMoney, fmtRelative, todayInput } from "@/lib/format";
import { useLookups } from "@/lib/hooks";
import { STATUS_OPTIONS } from "@/lib/status";

export function ReconciliationsPage() {
  const { branchId } = useBranch();
  const { can } = usePermissions();
  const lookups = useLookups();
  const [status, setStatus] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["reconciliations", branchId, status],
    queryFn: () =>
      api.get<any[]>("/procurement/reconciliations", {
        query: { branch_id: branchId ?? undefined, status: status || undefined, limit: 200 },
      }),
    enabled: can("procurement:reconciliations.read"),
  });

  const rows = list.data ?? [];
  const stats = useMemo(
    () => ({
      draft: rows.filter((r) => r.status === "draft").length,
      calculated: rows.filter((r) => r.status === "calculated").length,
      approved: rows.filter((r) => r.status === "approved").length,
      open: rows.filter((r) => ["draft", "calculated"].includes(r.status)).length,
    }),
    [rows],
  );

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Reconciliation",
        accessorKey: "reconciliation_number",
        cell: ({ row }) => (
          <div>
            <p className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{row.original.reconciliation_number}</p>
            <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">{fmtDate(row.original.reconciliation_date)} · {fmtRelative(row.original.created_at)}</p>
          </div>
        ),
      },
      {
        header: "Supplier",
        accessorKey: "supplier_party_id",
        cell: ({ row }) => <PartyLabel partyId={row.original.supplier_party_id} lookups={lookups} />,
      },
      {
        header: "Scope",
        id: "scope",
        cell: ({ row }) => (
          <div className="text-[0.8rem]">
            <p className="font-medium capitalize text-[var(--ink)]">{row.original.scope_type.replace(/_/g, " ")}</p>
            <p className="mono text-[0.72rem] text-[var(--info)]">
              {row.original.purchase_order_id
                ? lookups.maps.purchaseOrder.get(row.original.purchase_order_id)?.order_number ?? row.original.purchase_order_id.slice(0, 8)
                : row.original.contract_id
                  ? lookups.maps.contract.get(row.original.contract_id)?.contract_number ?? row.original.contract_id.slice(0, 8)
                  : "—"}
            </p>
          </div>
        ),
      },
      { header: "Currency", accessorKey: "currency", cell: ({ row }) => <span className="mono text-[0.78rem]">{row.original.currency}</span> },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      {
        header: "Approved",
        accessorKey: "approved_at",
        cell: ({ row }) => <span className="whitespace-nowrap text-[0.78rem] text-[var(--muted)]">{row.original.approved_at ? fmtDateTime(row.original.approved_at) : "—"}</span>,
      },
    ],
    [lookups],
  );

  if (!can("procurement:reconciliations.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view reconciliations." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Procure to pay"
        title="Reconciliation"
        description="Turn posted receipts, quality deductions and contracted prices into a controlled commercial position — line by line, with every discrepancy surfaced before approval."
        icon={Calculator}
        actions={
          can("procurement:reconciliations.create") ? (
            <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => setCreateOpen(true)}>
              New reconciliation
            </Button>
          ) : null
        }
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {[
          { label: "Draft", value: stats.draft, hint: "Created, not yet calculated", tone: "text-[var(--muted)]" },
          { label: "Calculated", value: stats.calculated, hint: "Awaiting approval or resolution", tone: "text-[var(--info)]" },
          { label: "Approved", value: stats.approved, hint: "Ready for settlement preparation", tone: "text-[var(--pine)]" },
          { label: "In flight", value: stats.open, hint: "Draft + calculated", tone: "text-[var(--primary)]" },
        ].map((item) => (
          <SpotlightCard key={item.label} className="p-4">
            <SectionLabel>{item.label}</SectionLabel>
            <p className={cn("font-display-clean mt-2 text-[1.6rem] font-semibold leading-none", item.tone)}>{item.value}</p>
            <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">{item.hint}</p>
          </SpotlightCard>
        ))}
      </div>

      <DataTable
        data={rows}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => setDetailId(row.id)}
        getRowId={(row) => row.id}
        emptyTitle="No reconciliations yet"
        emptyDescription="Create a reconciliation for a contract or purchase order once its receipts are posted. The engine snapshots every line, adjustment and discrepancy."
        emptyAction={
          can("procurement:reconciliations.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New reconciliation
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            <Select compact value={status} onChange={(event) => setStatus(event.target.value)} className="!w-auto !min-w-[10.5rem]">
              <option value="">All statuses</option>
              {STATUS_OPTIONS.reconciliation.map((item) => (
                <option key={item} value={item}>
                  {item.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
            {can("procurement:reconciliations.create") ? (
              <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                New reconciliation
              </Button>
            ) : null}
          </>
        }
      />

      {createOpen ? (
        <ReconciliationCreateSheet
          onClose={() => setCreateOpen(false)}
          onCreated={(created) => {
            setCreateOpen(false);
            void list.refetch();
            setDetailId(created.id);
          }}
        />
      ) : null}

      {detailId ? (
        <ReconciliationDetailSheet
          reconciliationId={detailId}
          embedded={false}
          onClose={() => {
            setDetailId(null);
            void list.refetch();
          }}
        />
      ) : null}
    </div>
  );
}

function ReconciliationCreateSheet({ onClose, onCreated }: { onClose: () => void; onCreated: (r: any) => void }) {
  const { branchId } = useBranch();
  const lookups = useLookups();
  const [scopeType, setScopeType] = useState<"contract" | "purchase_order">("purchase_order");
  const [scopeId, setScopeId] = useState("");
  const [date, setDate] = useState(todayInput());
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const options =
    scopeType === "contract"
      ? lookups.contracts.filter((c) => c.status === "approved")
      : lookups.purchaseOrders.filter((o) => ["approved", "issued"].includes(o.status));

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<any>("/procurement/reconciliations", {
        body: {
          scope_type: scopeType,
          contract_id: scopeType === "contract" ? scopeId : null,
          purchase_order_id: scopeType === "purchase_order" ? scopeId : null,
          reconciliation_date: date || null,
          notes: notes || null,
        },
      });
      toast.success("Reconciliation drafted", { description: created.reconciliation_number });
      onCreated(created);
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
      title="Draft a reconciliation"
      description="Pick the commercial scope. Once receipts are posted you can calculate the reconciliation to see line positions and discrepancies."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!scopeId} onClick={() => void submit()}>
            Save draft
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Scope type" required>
            <Select
              value={scopeType}
              onChange={(event) => {
                setScopeType(event.target.value as "contract" | "purchase_order");
                setScopeId("");
              }}
            >
              {RECONCILIATION_SCOPES.map((item) => (
                <option key={item} value={item}>
                  {item === "purchase_order" ? "Purchase order" : "Contract"}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Reconciliation date">
            <Input type="date" value={date} onChange={(event) => setDate(event.target.value)} />
          </Field>
        </FormGrid>
        <Field label={scopeType === "contract" ? "Approved contract" : "Purchase order"} required hint={branchId ? "Scoped to the selected branch unless none selected." : undefined}>
          <Select value={scopeId} onChange={(event) => setScopeId(event.target.value)}>
            <option value="">Select {scopeType === "contract" ? "contract" : "purchase order"}…</option>
            {options.map((item: any) => (
              <option key={item.id} value={item.id}>
                {"contract_number" in item ? `${item.contract_number} · ${lookups.maps.party.get(item.supplier_party_id)?.display_name ?? "Supplier"}` : `${item.order_number} · ${lookups.maps.party.get(item.supplier_party_id)?.display_name ?? "Supplier"}`}
              </option>
            ))}
          </Select>
        </Field>
        {options.length === 0 ? (
          <InlineNote tone="amber">No eligible approved documents found. Approve a contract or issue a purchase order first.</InlineNote>
        ) : null}
        <Field label="Notes">
          <Textarea rows={2} value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Period covered, correspondence reference, special instructions…" />
        </Field>
      </div>
    </Sheet>
  );
}

export function ReconciliationDetailSheet({
  reconciliationId,
  embedded,
  onClose,
}: {
  reconciliationId: string;
  embedded?: boolean;
  onClose: () => void;
}) {
  const { can } = usePermissions();
  const lookups = useLookups();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState("position");
  const [dialog, setDialog] = useState<null | "approve" | "cancel" | "supersede" | "settle" | "resolve">(null);
  const [resolveTarget, setResolveTarget] = useState<any | null>(null);
  const [supplierOpen, setSupplierOpen] = useState(false);

  const detail = useQuery({
    queryKey: ["reconciliation", reconciliationId],
    queryFn: () => api.get<any>(`/procurement/reconciliations/${reconciliationId}`),
    enabled: !!reconciliationId,
  });
  const breakdown = useQuery({
    queryKey: ["reconciliation-breakdown", reconciliationId],
    queryFn: () => api.get<any>(`/procurement/reconciliations/${reconciliationId}/breakdown`),
    enabled: !!reconciliationId && !!detail.data,
    retry: false,
  });
  const calculations = useQuery({
    queryKey: ["reconciliation-calculations", reconciliationId],
    queryFn: () => api.get<any[]>(`/procurement/reconciliations/${reconciliationId}/calculations`),
    enabled: !!reconciliationId && !!detail.data,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["reconciliation", reconciliationId] });
    void queryClient.invalidateQueries({ queryKey: ["reconciliation-breakdown", reconciliationId] });
    void queryClient.invalidateQueries({ queryKey: ["reconciliation-calculations", reconciliationId] });
    void queryClient.invalidateQueries({ queryKey: ["reconciliations"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard-recons"] });
  };

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Reconciliation" size="2xl">
        <div className="skeleton h-64 rounded-2xl" />
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Reconciliation" size="2xl">
        <ProblemAlert error={detail.error ?? new Error("Reconciliation not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const rec = detail.data;
  const calc = breakdown.data?.calculation;
  const lines: any[] = breakdown.data?.lines ?? [];
  const receipts: any[] = breakdown.data?.receipts ?? [];
  const adjustments: any[] = breakdown.data?.adjustments ?? [];
  const discrepancies: any[] = breakdown.data?.discrepancies ?? [];
  const preparations: any[] = breakdown.data?.settlement_preparations ?? [];

  const openDiscrepancies = discrepancies.filter((d) => d.status === "open");
  const blocking = openDiscrepancies.filter((d) => d.severity === "blocking");

  const act = async (path: string, body?: unknown) => {
    const result = await api.post<any>(`/procurement/reconciliations/${reconciliationId}/${path}`, {
      body: body ?? undefined,
      query: { expected_version: rec.version },
    });
    refresh();
    return result;
  };

  const body = (
    <div className="space-y-5">
      {rec.status === "cancelled" ? (
        <InlineNote tone="amber">
          <span className="font-semibold">Cancelled {fmtDateTime(rec.cancelled_at)}</span> — {rec.cancel_reason}
        </InlineNote>
      ) : null}
      {rec.status === "superseded" ? (
        <InlineNote tone="amber">
          <span className="font-semibold">Superseded {fmtDateTime(rec.superseded_at)}</span> — {rec.supersede_reason}
        </InlineNote>
      ) : null}

      <div className="flex flex-wrap items-center gap-2">
        {["draft", "calculated"].includes(rec.status) && can("procurement:reconciliations.calculate") ? (
          <Button
            size="sm"
            variant="primary"
            leftIcon={<Sparkles className="size-3.5" />}
            onClick={async () => {
              try {
                const result = await act("calculate");
                toast.success("Reconciliation calculated", { description: result.status === "calculated" ? "Review line positions and resolve any discrepancies." : `Status: ${result.status}` });
                setTab("position");
              } catch (err) {
                toast.error(errorMessage(err));
              }
            }}
          >
            {rec.status === "draft" ? "Calculate" : "Recalculate"}
          </Button>
        ) : null}
        {rec.status === "calculated" && can("procurement:reconciliations.approve") ? (
          <Button size="sm" variant="primary" leftIcon={<CheckCircle2 className="size-3.5" />} onClick={() => setDialog("approve")}>
            Approve
          </Button>
        ) : null}
        {rec.status === "approved" && can("procurement:settlement_preparations.create") ? (
          <Button size="sm" variant="primary" leftIcon={<FilePlus2 className="size-3.5" />} onClick={() => setDialog("settle")}>
            Prepare settlement
          </Button>
        ) : null}
        {rec.status === "approved" && can("procurement:reconciliations.supersede") ? (
          <Button size="sm" variant="secondary" leftIcon={<Copy className="size-3.5" />} onClick={() => setDialog("supersede")}>
            Supersede
          </Button>
        ) : null}
        {["draft", "calculated"].includes(rec.status) && can("procurement:reconciliations.cancel") ? (
          <Button size="sm" variant="ghost" leftIcon={<Ban className="size-3.5" />} onClick={() => setDialog("cancel")}>
            Cancel
          </Button>
        ) : null}
        <Button size="sm" variant="ghost" onClick={() => setSupplierOpen(true)}>
          Supplier position
        </Button>
      </div>

      {rec.status === "draft" && !calc ? (
        <EmptyState
          compact
          icon={Calculator}
          title="Draft reconciliation"
          description="Run the calculation once receipts are posted. The engine snapshots every receipt, adjustment and discrepancy against the current version."
        />
      ) : (
        <>
          {calc ? (
            <div className="grid gap-3 sm:grid-cols-3">
              <SpotlightCard className="p-4">
                <SectionLabel>Gross commercial amount</SectionLabel>
                <p className="font-display-clean mt-2 text-[1.5rem] font-semibold leading-none text-[var(--ink)]">
                  <MoneyText value={calc.gross_commercial_amount} currency={calc.currency} />
                </p>
              </SpotlightCard>
              <SpotlightCard className="p-4">
                <SectionLabel>Approved adjustments</SectionLabel>
                <p className="font-display-clean mt-2 text-[1.5rem] font-semibold leading-none text-[var(--ink)]">
                  <MoneyText value={calc.approved_adjustment_amount} currency={calc.currency} />
                </p>
              </SpotlightCard>
              <SpotlightCard className="p-4">
                <SectionLabel>Proposed payable</SectionLabel>
                <p className="font-display-clean mt-2 text-[1.5rem] font-semibold leading-none text-[var(--primary)]">
                  <MoneyText value={calc.proposed_payable_amount} currency={calc.currency} />
                </p>
                <p className="mt-1.5 text-[0.72rem] text-[var(--muted)]">Calculation v{calc.version_no} · {fmtDateTime(calc.calculated_at)}</p>
              </SpotlightCard>
            </div>
          ) : null}

          {rec.status !== "approved" && openDiscrepancies.length > 0 ? (
            <InlineNote tone={blocking.length > 0 ? "amber" : "primary"} icon={<ShieldAlert className="size-4" />}>
              <span className="font-semibold">{openDiscrepancies.length} open discrepanc{openDiscrepancies.length === 1 ? "y" : "ies"}</span>
              {blocking.length > 0 ? ` — ${blocking.length} blocking must be resolved before approval.` : " — all warnings/info; review before approving."}
            </InlineNote>
          ) : null}

          <Tabs
            value={tab}
            onValueChange={setTab}
            tabs={[
              { value: "position", label: "Line position", count: lines.length },
              { value: "receipts", label: "Receipts", count: receipts.length },
              { value: "adjustments", label: "Deductions", count: adjustments.length },
              { value: "discrepancies", label: "Discrepancies", count: discrepancies.length },
              { value: "history", label: "Calculations", count: calculations.data?.length },
              { value: "settlement", label: "Settlements", count: preparations.length },
            ]}
          >
            <TabPanel value="position">
              {lines.length === 0 ? (
                <EmptyState compact icon={Scale} title="No calculated lines" description="Calculate the reconciliation to see each commercial line's quantity and value position." />
              ) : (
                <div className="space-y-3">
                  {lines.map((line: any) => (
                    <Card key={line.id} className="overflow-hidden">
                      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[var(--line)] px-5 py-3.5">
                        <div>
                          <p className="text-[0.9rem] font-semibold text-[var(--ink)]">
                            {lookups.maps.product.get(line.product_id)?.name ?? "Product"}
                            <span className="mono ml-2 text-[0.72rem] font-normal text-[var(--muted)]">
                              {line.line_type.replace(/_/g, " ")} · line {line.line_number}
                            </span>
                          </p>
                          <p className="mt-0.5 text-[0.74rem] text-[var(--muted)]">
                            Contracted {fmtDecimal(line.contracted_quantity_kg, 0)} kg · {fmtMoney(line.unit_price, line.currency)} per {fmtDecimal(line.price_basis_quantity, 0)} {line.price_basis_unit_code_snapshot}
                          </p>
                        </div>
                        <div className="text-right">
                          <p className="text-[0.64rem] font-bold uppercase tracking-[0.12em] text-[var(--muted)]">Proposed payable</p>
                          <p className="font-display-clean text-[1.2rem] font-semibold leading-tight text-[var(--primary)]">
                            <MoneyText value={line.proposed_payable_amount} currency={line.currency} />
                          </p>
                        </div>
                      </div>
                      <div className="grid grid-cols-2 gap-x-4 gap-y-3 px-5 py-4 sm:grid-cols-4 xl:grid-cols-7">
                        {[
                          ["Weighed", line.weighed_quantity_kg, "kg"],
                          ["Inspected", line.inspected_quantity_kg, "kg"],
                          ["Accepted physical", line.accepted_physical_quantity_kg, "kg"],
                          ["Posted inventory", line.posted_inventory_quantity_kg, "kg"],
                          ["Commercial payable", line.commercial_payable_quantity_kg, "kg"],
                          ["Quality deduction", line.quality_deduction_quantity_kg, "kg"],
                          ["Outstanding", line.outstanding_quantity_kg, "kg"],
                        ].map(([label, value, unit]) => (
                          <div key={label as string}>
                            <p className="text-[0.62rem] font-bold uppercase tracking-[0.1em] text-[var(--muted)]">{label}</p>
                            <p className={cn("tabular mt-0.5 text-[0.86rem] font-semibold", label === "Outstanding" && Number(value) > 0 ? "text-[var(--amber)]" : "text-[var(--ink)]")}>
                              {fmtDecimal(value, 2)} <span className="text-[0.66rem] font-medium text-[var(--muted)]">{unit}</span>
                            </p>
                          </div>
                        ))}
                      </div>
                      <div className="flex flex-wrap items-center gap-x-6 gap-y-1 border-t border-[var(--line)] bg-[var(--surface)] px-5 py-2.5 text-[0.76rem] text-[var(--muted)]">
                        <span>Gross commercial <MoneyText value={line.gross_commercial_amount} currency={line.currency} className="font-semibold text-[var(--ink)]" /></span>
                        <span>Approved adjustments <MoneyText value={line.approved_adjustment_amount} currency={line.currency} className="font-semibold text-[var(--ink)]" /></span>
                        {line.over_received_quantity_kg && Number(line.over_received_quantity_kg) > 0 ? (
                          <span className="text-[var(--amber)]">Over-received {fmtDecimal(line.over_received_quantity_kg, 2)} kg</span>
                        ) : null}
                        {line.open_blocking_discrepancy_count > 0 ? (
                          <StatusBadge status="blocking" />
                        ) : line.open_warning_discrepancy_count > 0 ? (
                          <StatusBadge status="warning" />
                        ) : (
                          <span className="text-[var(--pine)]">No open flags</span>
                        )}
                      </div>
                    </Card>
                  ))}
                </div>
              )}
            </TabPanel>
            <TabPanel value="receipts">
              {receipts.length === 0 ? (
                <EmptyState compact icon={Receipt} title="No receipts in this calculation" description="Receipts appear once posted and included in a calculation." />
              ) : (
                <div className="overflow-x-auto rounded-2xl border border-[var(--line)]">
                  <table className="w-full min-w-[820px] text-left text-[0.82rem]">
                    <thead className="bg-[var(--surface)] text-[0.64rem] font-bold uppercase tracking-[0.12em] text-[var(--muted)]">
                      <tr>
                        <th className="px-4 py-3">Receipt</th>
                        <th className="px-4 py-3 text-right">Weighed</th>
                        <th className="px-4 py-3 text-right">Accepted</th>
                        <th className="px-4 py-3 text-right">Posted</th>
                        <th className="px-4 py-3 text-right">Commercial</th>
                        <th className="px-4 py-3 text-right">Deduction</th>
                        <th className="px-4 py-3">Evidence</th>
                      </tr>
                    </thead>
                    <tbody>
                      {receipts.map((rc) => (
                        <tr key={rc.id} className="border-t border-[var(--line)]">
                          <td className="px-4 py-3">
                            <p className="mono font-semibold text-[var(--ink)]">{rc.receipt_number}</p>
                            <p className="text-[0.72rem] text-[var(--muted)]">{fmtDate(rc.receipt_date)}</p>
                          </td>
                          <td className="tabular px-4 py-3 text-right">{fmtDecimal(rc.weighed_quantity_kg, 2)} kg</td>
                          <td className="tabular px-4 py-3 text-right">{fmtDecimal(rc.accepted_physical_quantity_kg, 2)} kg</td>
                          <td className="tabular px-4 py-3 text-right">{fmtDecimal(rc.posted_inventory_quantity_kg, 2)} kg</td>
                          <td className="tabular px-4 py-3 text-right font-semibold">{fmtDecimal(rc.commercial_payable_quantity_kg, 2)} kg</td>
                          <td className="tabular px-4 py-3 text-right text-[var(--plum)]">{fmtDecimal(rc.quality_deduction_quantity_kg, 2)} kg</td>
                          <td className="px-4 py-3">
                            {rc.source_evidence_valid ? (
                              <span className="inline-flex items-center gap-1 text-[var(--pine)]"><CheckCircle2 className="size-3.5" /> valid</span>
                            ) : (
                              <StatusBadge status="blocking" />
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </TabPanel>
            <TabPanel value="adjustments">
              {adjustments.length === 0 ? (
                <EmptyState compact icon={Scale} title="No deductions applied" description="Quality deduction policy results appear here with their rule, basis and quantity effect." />
              ) : (
                <div className="space-y-2.5">
                  {adjustments.map((adj) => (
                    <div key={adj.id} className="flex flex-wrap items-start justify-between gap-3 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
                      <div className="min-w-0">
                        <p className="text-[0.86rem] font-semibold text-[var(--ink)]">
                          {adj.policy_code} <span className="text-[var(--muted)]">v{adj.policy_version}</span> · {adj.policy_type.replace(/_/g, " ")}
                        </p>
                        <p className="mt-1 text-[0.76rem] leading-relaxed text-[var(--muted)]">{adj.explanation}</p>
                        <p className="mt-1 text-[0.72rem] text-[var(--muted)]">
                          Rule {adj.rule_key} · basis {fmtDecimal(adj.basis_quantity, 3)} · affects {adj.affects.replace(/_/g, " ")}
                        </p>
                      </div>
                      <p className="tabular whitespace-nowrap font-semibold text-[var(--plum)]">− {fmtDecimal(adj.deduction_quantity, 3)} kg</p>
                    </div>
                  ))}
                </div>
              )}
            </TabPanel>
            <TabPanel value="discrepancies">
              {discrepancies.length === 0 ? (
                <EmptyState compact icon={ShieldAlert} title="No discrepancies" description="The calculation found no differences between expected and actual commercial evidence." />
              ) : (
                <div className="space-y-2.5">
                  {discrepancies.map((d) => (
                    <div
                      key={d.id}
                      className={cn(
                        "rounded-2xl border p-4",
                        d.status === "open"
                          ? d.severity === "blocking"
                            ? "border-[color-mix(in_srgb,#9b1c2c_35%,var(--line))] bg-[color-mix(in_srgb,#9b1c2c_5%,var(--panel))]"
                            : "border-[color-mix(in_srgb,var(--amber)_35%,var(--line))] bg-[var(--amber-soft)]"
                          : "border-[var(--line)] bg-[var(--surface)]",
                      )}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="min-w-0">
                          <p className="flex flex-wrap items-center gap-2 text-[0.86rem] font-semibold text-[var(--ink)]">
                            {d.discrepancy_type.replace(/_/g, " ")}
                            <StatusBadge status={d.severity} />
                            <StatusBadge status={d.status} />
                          </p>
                          <p className="mt-1 text-[0.8rem] leading-relaxed text-[var(--ink-soft)]">{d.description}</p>
                          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">
                            Expected {d.expected_value ?? "—"} · Actual {d.actual_value ?? "—"} · Difference {d.difference ?? "—"} {d.value_unit ?? ""}
                          </p>
                          {d.resolution_reason ? (
                            <p className="mt-2 rounded-xl bg-[var(--surface)] px-3 py-2 text-[0.76rem] text-[var(--ink-soft)]">
                              Resolved {fmtDateTime(d.resolved_at)} — {d.resolution_reason}
                              {d.resolution_evidence_reference ? ` · ref ${d.resolution_evidence_reference}` : ""}
                            </p>
                          ) : null}
                        </div>
                        {d.status === "open" && can("procurement:reconciliations.discrepancies.resolve") ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            onClick={() => {
                              setResolveTarget(d);
                              setDialog("resolve");
                            }}
                          >
                            Resolve
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </TabPanel>
            <TabPanel value="history">
              {!calculations.data?.length ? (
                <EmptyState compact icon={History} title="No calculations yet" description="Each calculation run is snapshotted with its version number." />
              ) : (
                <div className="space-y-2.5">
                  {calculations.data.map((c) => (
                    <div key={c.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
                      <div>
                        <p className="text-[0.86rem] font-semibold text-[var(--ink)]">
                          Calculation v{c.version_no}
                          {rec.approved_calculation_id === c.id ? (
                            <span className="ml-2 rounded-full bg-[var(--pine-soft)] px-2 py-0.5 text-[0.64rem] font-bold uppercase tracking-wide text-[var(--pine)]">Approved basis</span>
                          ) : null}
                        </p>
                        <p className="mt-0.5 text-[0.74rem] text-[var(--muted)]">
                          {fmtDateTime(c.calculated_at)} · {c.calculated_by_id.slice(0, 8)} · fingerprint <span className="mono">{c.source_fingerprint.slice(0, 12)}</span>
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-4 text-[0.8rem]">
                        <span className="text-[var(--muted)]">Payable <MoneyText value={c.proposed_payable_amount} currency={c.currency} bold className="text-[var(--ink)]" /></span>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => void breakdown.refetch()}
                          title={`Latest calculation is v${calc?.version_no ?? "?"}`}
                        >
                          Current: v{calc?.version_no ?? "—"}
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </TabPanel>
            <TabPanel value="settlement">
              {preparations.length === 0 ? (
                <EmptyState
                  compact
                  icon={FilePlus2}
                  title="No settlement preparation"
                  description={
                    rec.status === "approved"
                      ? "Create a settlement preparation to freeze the approved payable amount into a package ready for payment."
                      : "Approve the reconciliation before preparing a settlement package."
                  }
                  action={
                    rec.status === "approved" && can("procurement:settlement_preparations.create") ? (
                      <Button size="sm" variant="primary" leftIcon={<FilePlus2 className="size-3.5" />} onClick={() => setDialog("settle")}>
                        Prepare settlement
                      </Button>
                    ) : undefined
                  }
                />
              ) : (
                <div className="space-y-2.5">
                  {preparations.map((p) => (
                    <div key={p.id} className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
                      <div>
                        <p className="mono text-[0.86rem] font-semibold text-[var(--ink)]">{p.preparation_number}</p>
                        <p className="mt-0.5 text-[0.74rem] text-[var(--muted)]">Prepared {fmtDateTime(p.prepared_at)} · {p.prepared_by_id.slice(0, 8)}</p>
                      </div>
                      <div className="flex items-center gap-4">
                        <span className="text-[0.86rem] font-semibold text-[var(--primary)]"><MoneyText value={p.proposed_payable_amount} currency={p.currency} /></span>
                        <StatusPill status={p.status} />
                        <Link to="/procurement/settlements" className="text-[0.78rem] font-semibold text-[var(--primary)] hover:underline">
                          View
                        </Link>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </TabPanel>
          </Tabs>
        </>
      )}
    </div>
  );

  const dialogs = (
    <>
      <ActionDialog
        open={dialog === "approve"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Approve this reconciliation?"
        description={`Approval freezes calculation ${calc ? `v${calc.version_no}` : ""} and a proposed payable of ${fmtMoney(calc?.proposed_payable_amount, rec.currency)}. Open blocking discrepancies prevent approval.`}
        confirmLabel="Approve reconciliation"
        onConfirm={async () => {
          await act("approve");
          toast.success("Reconciliation approved", { description: "A settlement preparation can now be created." });
        }}
      />
      <ActionDialog
        open={dialog === "cancel"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Cancel this reconciliation?"
        description="Cancelling stops work on this reconciliation. Audit history and calculations remain visible."
        confirmLabel="Cancel reconciliation"
        tone="danger"
        requireReason
        onConfirm={async (reason) => {
          await act("cancel", { reason });
          toast.success("Reconciliation cancelled");
        }}
      />
      <ActionDialog
        open={dialog === "supersede"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Supersede this approved reconciliation?"
        description="Superseding marks this approved reconciliation as replaced while keeping it in history. A new reconciliation can then be raised for the same scope."
        confirmLabel="Supersede"
        tone="danger"
        requireReason
        onConfirm={async (reason) => {
          await act("supersede", { reason });
          toast.success("Reconciliation superseded");
        }}
      />
      <ActionDialog
        open={dialog === "settle"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Prepare settlement package?"
        description="A settlement preparation freezes the approved payable amount and supporting evidence into a payment-ready package."
        confirmLabel="Prepare settlement"
        onConfirm={async () => {
          const created = await api.post<any>(`/procurement/reconciliations/${reconciliationId}/settlement-preparations`, {
            query: { expected_version: rec.version },
            body: { notes: null },
          });
          refresh();
          toast.success("Settlement prepared", { description: created.preparation_number });
        }}
      />
      <ResolveDiscrepancyDialog
        open={dialog === "resolve"}
        target={resolveTarget}
        reconciliationId={reconciliationId}
        onClose={() => setDialog(null)}
        onResolved={() => {
          setDialog(null);
          refresh();
        }}
      />
    </>
  );

  return (
    <>
      <Sheet
        open
        onOpenChange={(next) => !next && onClose()}
        title={
          <span className="flex flex-wrap items-center gap-2.5">
            <span className="mono">{rec.reconciliation_number}</span>
            <StatusBadge status={rec.status} />
          </span>
        }
        description={`${lookups.maps.party.get(rec.supplier_party_id)?.display_name ?? "Supplier"} · ${rec.scope_type.replace(/_/g, " ")} · ${rec.currency} · dated ${fmtDate(rec.reconciliation_date)}`}
        size="2xl"
      >
        {body}
      </Sheet>
      {dialogs}
      {supplierOpen ? (
        <SupplierSummarySheet supplierId={rec.supplier_party_id} branchId={rec.branch_id} onClose={() => setSupplierOpen(false)} />
      ) : null}
      {embedded ? null : null}
    </>
  );
}

function ResolveDiscrepancyDialog({
  open,
  target,
  reconciliationId,
  onClose,
  onResolved,
}: {
  open: boolean;
  target: any | null;
  reconciliationId: string;
  onClose: () => void;
  onResolved: () => void;
}) {
  const [reason, setReason] = useState("");
  const [evidence, setEvidence] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async () => {
    if (!target) return;
    setBusy(true);
    setError(null);
    try {
      await api.post(`/procurement/reconciliations/${reconciliationId}/discrepancies/${target.id}/resolve`, {
        body: { reason, evidence_reference: evidence || null },
      });
      toast.success("Discrepancy resolved");
      setReason("");
      setEvidence("");
      onResolved();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet
      open={open}
      onOpenChange={(next) => !next && onClose()}
      title="Resolve discrepancy"
      description={target ? `${target.discrepancy_type.replace(/_/g, " ")} — ${target.description}` : undefined}
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Close
          </Button>
          <Button variant="primary" loading={busy} disabled={!reason.trim()} onClick={() => void submit()}>
            Resolve discrepancy
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Resolution reason" required>
          <Textarea rows={3} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Explain why the difference is accepted and what evidence supports it…" />
        </Field>
        <Field label="Evidence reference" hint="Document, ticket or correspondence reference supporting the resolution.">
          <Input value={evidence} onChange={(event) => setEvidence(event.target.value)} placeholder="e.g. Supplier email 2026-12-20 / revised slip #4421" />
        </Field>
      </div>
    </Sheet>
  );
}

function SupplierSummarySheet({ supplierId, branchId, onClose }: { supplierId: string; branchId?: string; onClose: () => void }) {
  const lookups = useLookups();
  const summary = useQuery({
    queryKey: ["supplier-reconciliation-summary", supplierId, branchId],
    queryFn: () =>
      api.get<any>(`/procurement/suppliers/${supplierId}/reconciliation-summary`, {
        query: { branch_id: branchId ?? undefined },
      }),
  });
  const data = summary.data;
  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={`Supplier position — ${lookups.maps.party.get(supplierId)?.display_name ?? "Supplier"}`}
      description="Reconciliation and settlement summary across contracts and purchase orders for this supplier."
      size="xl"
    >
      {summary.isLoading ? (
        <div className="skeleton h-64 rounded-2xl" />
      ) : summary.error ? (
        <ProblemAlert error={summary.error} onRetry={() => void summary.refetch()} />
      ) : data ? (
        <div className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <div className="panel p-4">
              <SectionLabel>Reconciliations</SectionLabel>
              <p className="font-display-clean mt-2 text-[1.5rem] font-semibold leading-none text-[var(--ink)]">{data.reconciliations?.length ?? 0}</p>
            </div>
            <div className="panel p-4">
              <SectionLabel>Settlement packages</SectionLabel>
              <p className="font-display-clean mt-2 text-[1.5rem] font-semibold leading-none text-[var(--ink)]">{data.settlement_preparations?.length ?? 0}</p>
            </div>
            <div className="panel p-4">
              <SectionLabel>Actual payments</SectionLabel>
              <p className="font-display-clean mt-2 text-[1.3rem] font-semibold leading-none text-[var(--ink)]">
                {data.actual_payments_amount ? fmtMoney(data.actual_payments_amount, "PKR") : "—"}
              </p>
              <p className="mt-1.5 text-[0.72rem] text-[var(--muted)]">{String(data.actual_payments_status ?? "").replace(/_/g, " ")}</p>
            </div>
            <div className="panel p-4">
              <SectionLabel>Currencies</SectionLabel>
              <p className="mt-2 text-[0.86rem] font-semibold text-[var(--ink)]">
                {data.currencies?.map((c: any) => c.currency).join(", ") || "—"}
              </p>
            </div>
          </div>

          <Card className="overflow-hidden">
            <div className="border-b border-[var(--line)] px-5 py-3.5">
              <SectionLabel>Currencies position</SectionLabel>
            </div>
            <div className="divide-y divide-[var(--line)]">
              {data.currencies?.map((c: any) => (
                <div key={c.currency} className="grid grid-cols-2 gap-3 px-5 py-3.5 sm:grid-cols-4">
                  <div>
                    <p className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{c.currency}</p>
                    <p className="text-[0.72rem] text-[var(--muted)]">{c.draft_reconciliation_count ?? 0} draft · {c.approved_reconciliation_count ?? 0} approved</p>
                  </div>
                  <div>
                    <p className="text-[0.64rem] font-bold uppercase tracking-wide text-[var(--muted)]">Approved</p>
                    <p className="tabular text-[0.86rem] font-semibold text-[var(--ink)]">{fmtMoney(c.approved_reconciliation_amount ?? 0, c.currency)}</p>
                  </div>
                  <div>
                    <p className="text-[0.64rem] font-bold uppercase tracking-wide text-[var(--muted)]">Prepared settlements</p>
                    <p className="tabular text-[0.86rem] font-semibold text-[var(--ink)]">{fmtMoney(c.prepared_settlement_amount ?? 0, c.currency)}</p>
                  </div>
                  <div>
                    <p className="text-[0.64rem] font-bold uppercase tracking-wide text-[var(--muted)]">Draft in flight</p>
                    <p className="tabular text-[0.86rem] font-semibold text-[var(--ink)]">{fmtMoney(c.draft_reconciliation_amount ?? 0, c.currency)}</p>
                  </div>
                </div>
              ))}
              {!data.currencies?.length ? <p className="px-5 py-6 text-center text-[0.84rem] text-[var(--muted)]">No reconciliation activity yet.</p> : null}
            </div>
          </Card>

          <Card className="overflow-hidden">
            <div className="border-b border-[var(--line)] px-5 py-3.5">
              <SectionLabel>Reconciliations</SectionLabel>
            </div>
            <div className="divide-y divide-[var(--line)]">
              {data.reconciliations?.map((r: any) => (
                <div key={r.reconciliation_id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                  <div className="flex items-center gap-2.5">
                    <span className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{r.reconciliation_number}</span>
                    <StatusBadge status={r.status} />
                  </div>
                  <div className="flex items-center gap-4 text-[0.8rem] text-[var(--muted)]">
                    <span>Payable <MoneyText value={r.proposed_payable_amount} currency={r.currency} bold className="text-[var(--ink)]" /></span>
                    <span>{fmtDecimal(r.accepted_physical_quantity_kg, 0)} kg accepted</span>
                  </div>
                </div>
              ))}
              {!data.reconciliations?.length ? <p className="px-5 py-6 text-center text-[0.84rem] text-[var(--muted)]">No reconciliations yet.</p> : null}
            </div>
          </Card>
        </div>
      ) : null}
    </Sheet>
  );
}

/* ========================================================================== */
/*  Route-level detail page (deep link)                                        */
/* ========================================================================== */

import { useNavigate, useParams } from "react-router-dom";

export function ReconciliationDetailPage() {
  const { reconciliationId = "" } = useParams();
  const navigate = useNavigate();
  const lookups = useLookups();
  const detail = useQuery({
    queryKey: ["reconciliation", reconciliationId],
    queryFn: () => api.get<any>(`/procurement/reconciliations/${reconciliationId}`),
    enabled: !!reconciliationId,
  });
  return (
    <div>
      <PageHeader
        backTo="/procurement/reconciliations"
        backLabel="Reconciliation"
        eyebrow={detail.data?.reconciliation_number ?? "Reconciliation"}
        title={
          <span className="flex flex-wrap items-center gap-3">
            {detail.data ? lookups.maps.party.get(detail.data.supplier_party_id)?.display_name ?? "Supplier reconciliation" : "Reconciliation"}
            {detail.data ? <StatusBadge status={detail.data.status} /> : null}
          </span>
        }
        description={
          detail.data
            ? `${detail.data.scope_type.replace(/_/g, " ")} · ${detail.data.currency} · ${fmtDate(detail.data.reconciliation_date)} · branch ${lookups.maps.branch.get(detail.data.branch_id)?.name ?? detail.data.branch_id.slice(0, 8)}`
            : "Loading reconciliation…"
        }
        actions={
          <Button variant="secondary" onClick={() => navigate("/procurement/reconciliations")}>
            Back to list
          </Button>
        }
      />
      {detail.error ? (
        <ProblemAlert error={detail.error} onRetry={() => void detail.refetch()} />
      ) : detail.data ? (
        <ReconciliationDetailSheet reconciliationId={reconciliationId} embedded onClose={() => navigate("/procurement/reconciliations")} />
      ) : (
        <div className="skeleton h-80 rounded-2xl" />
      )}
    </div>
  );
}
