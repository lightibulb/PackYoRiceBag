import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { Banknote, Ban, FileText, PackageCheck } from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { BranchLabel, MoneyText, PartyLabel, StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Select } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { useBranch, usePermissions } from "@/app/providers";
import { api } from "@/lib/api";
import { fmtDateTime, fmtMoney, fmtRelative, sum } from "@/lib/format";
import { useLookups } from "@/lib/hooks";
import { STATUS_OPTIONS } from "@/lib/status";

export function SettlementsPage() {
  const { branchId } = useBranch();
  const { can } = usePermissions();
  const lookups = useLookups();
  const [status, setStatus] = useState("");
  const [detailId, setDetailId] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["settlement-preparations", branchId, status],
    queryFn: () =>
      api.get<any[]>("/procurement/settlement-preparations", {
        query: { branch_id: branchId ?? undefined, status: status || undefined, limit: 200 },
      }),
    enabled: can("procurement:settlement_preparations.read"),
  });

  const rows = list.data ?? [];
  const stats = useMemo(() => {
    const prepared = rows.filter((r) => r.status === "prepared");
    const cancelled = rows.filter((r) => r.status === "cancelled");
    return {
      prepared: prepared.length,
      cancelled: cancelled.length,
      payable: sum(prepared.map((r) => r.proposed_payable_amount)),
    };
  }, [rows]);

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Preparation",
        accessorKey: "preparation_number",
        cell: ({ row }) => (
          <div>
            <p className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{row.original.preparation_number}</p>
            <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">{fmtRelative(row.original.prepared_at)} · {row.original.prepared_by_id.slice(0, 8)}</p>
          </div>
        ),
      },
      {
        header: "Supplier",
        accessorKey: "supplier_party_id",
        cell: ({ row }) => <PartyLabel partyId={row.original.supplier_party_id} lookups={lookups} />,
      },
      {
        header: "Source",
        id: "source",
        cell: ({ row }) => (
          <div className="text-[0.78rem] text-[var(--ink-soft)]">
            <p className="capitalize">{row.original.contract_id ? `Contract ${lookups.maps.contract.get(row.original.contract_id)?.contract_number ?? row.original.contract_id.slice(0, 8)}` : row.original.purchase_order_id ? `PO ${lookups.maps.purchaseOrder.get(row.original.purchase_order_id)?.order_number ?? row.original.purchase_order_id.slice(0, 8)}` : "—"}</p>
            <p className="mono text-[0.7rem] text-[var(--muted)]">recon {row.original.reconciliation_id.slice(0, 8)}</p>
          </div>
        ),
      },
      {
        header: "Proposed payable",
        accessorKey: "proposed_payable_amount",
        cell: ({ row }) => <MoneyText value={row.original.proposed_payable_amount} currency={row.original.currency} bold />,
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      {
        header: "Prepared",
        accessorKey: "prepared_at",
        cell: ({ row }) => <span className="whitespace-nowrap text-[0.78rem] text-[var(--muted)]">{fmtDateTime(row.original.prepared_at)}</span>,
      },
    ],
    [lookups],
  );

  if (!can("procurement:settlement_preparations.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view settlement preparations." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Procure to pay"
        title="Settlement preparations"
        description="Frozen payable packages produced from approved reconciliations. Each package preserves the supporting calculation snapshot for finance hand-off."
        icon={Banknote}
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        <SpotlightCard className="p-4 sm:p-5">
          <SectionLabel>Prepared packages</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.8rem] font-semibold leading-none text-[var(--pine)]">{stats.prepared}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Awaiting payment by finance</p>
        </SpotlightCard>
        <SpotlightCard className="p-4 sm:p-5">
          <SectionLabel>Total proposed payable</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.8rem] font-semibold leading-none text-[var(--ink)]">{fmtMoney(stats.payable, "PKR")}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Across prepared packages (mixed currencies shown as PKR)</p>
        </SpotlightCard>
        <SpotlightCard className="p-4 sm:p-5">
          <SectionLabel>Cancelled packages</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.8rem] font-semibold leading-none text-[var(--muted)]">{stats.cancelled}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Retained for audit history</p>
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
        emptyTitle="No settlement preparations"
        emptyDescription="Open an approved reconciliation and choose Prepare settlement to freeze the payable package."
        toolbar={
          <Select value={status} onChange={(event) => setStatus(event.target.value)} compact className="!w-auto !min-w-[10.5rem]">
            <option value="">All statuses</option>
            {STATUS_OPTIONS.settlement.map((item) => (
              <option key={item} value={item}>
                {item.replace(/_/g, " ")}
              </option>
            ))}
          </Select>
        }
      />

      {detailId ? <SettlementDetailSheet id={detailId} onClose={() => { setDetailId(null); void list.refetch(); }} /> : null}
    </div>
  );
}

function SettlementDetailSheet({ id, onClose }: { id: string; onClose: () => void }) {
  const { can } = usePermissions();
  const lookups = useLookups();
  const queryClient = useQueryClient();
  const [cancelOpen, setCancelOpen] = useState(false);

  const detail = useQuery({
    queryKey: ["settlement-preparation", id],
    queryFn: () => api.get<any>(`/procurement/settlement-preparations/${id}`),
    enabled: !!id,
  });

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Settlement preparation" size="xl">
        <div className="skeleton h-56 rounded-2xl" />
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Settlement preparation" size="xl">
        <ProblemAlert error={detail.error ?? new Error("Settlement preparation not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const p = detail.data;

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          <span className="mono">{p.preparation_number}</span>
          <StatusBadge status={p.status} />
        </span>
      }
      description={`${lookups.maps.party.get(p.supplier_party_id)?.display_name ?? "Supplier"} · ${p.currency} · prepared ${fmtDateTime(p.prepared_at)}`}
      size="xl"
    >
      <div className="space-y-5">
        {p.status === "cancelled" ? (
          <InlineNote tone="amber">
            <span className="font-semibold">Cancelled {fmtDateTime(p.cancelled_at)}</span> — {p.cancel_reason}
          </InlineNote>
        ) : (
          <InlineNote tone="pine" icon={<PackageCheck className="size-4" />}>
            This package is prepared and ready for finance. The payable components below are frozen from the approved reconciliation calculation.
          </InlineNote>
        )}

        {p.status === "prepared" && can("procurement:settlement_preparations.cancel") ? (
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="ghost" leftIcon={<Ban className="size-3.5" />} onClick={() => setCancelOpen(true)}>
              Cancel package
            </Button>
          </div>
        ) : null}

        <div className="grid gap-3 sm:grid-cols-3">
          <SpotlightCard className="p-4">
            <SectionLabel>Gross commercial</SectionLabel>
            <p className="font-display-clean mt-2 text-[1.5rem] font-semibold leading-none text-[var(--ink)]">
              <MoneyText value={p.gross_commercial_amount} currency={p.currency} />
            </p>
          </SpotlightCard>
          <SpotlightCard className="p-4">
            <SectionLabel>Approved adjustments</SectionLabel>
            <p className="font-display-clean mt-2 text-[1.5rem] font-semibold leading-none text-[var(--ink)]">
              <MoneyText value={p.approved_adjustment_amount} currency={p.currency} />
            </p>
          </SpotlightCard>
          <SpotlightCard className="p-4">
            <SectionLabel>Proposed payable</SectionLabel>
            <p className="font-display-clean mt-2 text-[1.5rem] font-semibold leading-none text-[var(--primary)]">
              <MoneyText value={p.proposed_payable_amount} currency={p.currency} />
            </p>
          </SpotlightCard>
        </div>

        <Card className="p-5">
          <SectionLabel>Package record</SectionLabel>
          <KeyValue
            className="mt-4"
            columns={3}
            items={[
              { label: "Preparation number", value: <span className="mono">{p.preparation_number}</span> },
              { label: "Status", value: <StatusPill status={p.status} /> },
              { label: "Version", value: <span className="mono">v{p.version}</span> },
              { label: "Branch", value: <BranchLabel branchId={p.branch_id} lookups={lookups} /> },
              { label: "Supplier", value: <PartyLabel partyId={p.supplier_party_id} lookups={lookups} /> },
              { label: "Currency", value: <span className="mono">{p.currency}</span> },
              { label: "Reconciliation", value: <span className="mono">{p.reconciliation_id}</span> },
              { label: "Source calculation", value: <span className="mono">{p.calculation_id.slice(0, 12)}</span> },
              { label: "Approved", value: `${fmtDateTime(p.approved_at)} · ${p.approved_by_id.slice(0, 8)}` },
              { label: "Contract", value: p.contract_id ? lookups.maps.contract.get(p.contract_id)?.contract_number ?? p.contract_id.slice(0, 8) : "—" },
              { label: "Purchase order", value: p.purchase_order_id ? lookups.maps.purchaseOrder.get(p.purchase_order_id)?.order_number ?? p.purchase_order_id.slice(0, 8) : "—" },
              { label: "Prepared by", value: `${fmtDateTime(p.prepared_at)} · ${p.prepared_by_id.slice(0, 8)}` },
            ]}
          />
          {p.notes ? (
            <div className="mt-5 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
              <SectionLabel>Notes</SectionLabel>
              <p className="mt-1.5 whitespace-pre-wrap text-[0.86rem] leading-relaxed text-[var(--ink-soft)]">{p.notes}</p>
            </div>
          ) : null}
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between">
            <div>
              <SectionLabel>Supporting snapshot</SectionLabel>
              <p className="mt-1 text-[0.78rem] text-[var(--muted)]">Frozen evidence backing this payable amount, as handed to finance.</p>
            </div>
            <FileText className="size-4 text-[var(--muted)]" />
          </div>
          <pre className="mono mt-4 max-h-96 overflow-auto rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4 text-[0.72rem] leading-relaxed text-[var(--ink-soft)]">
            {JSON.stringify(p.supporting_snapshot ?? {}, null, 2)}
          </pre>
        </Card>
      </div>

      <ActionDialog
        open={cancelOpen}
        onOpenChange={setCancelOpen}
        title="Cancel this settlement package?"
        description="Cancelled packages remain in history but should not be paid. A new package can be prepared from the same approved reconciliation if required."
        confirmLabel="Cancel package"
        tone="danger"
        requireReason
        onConfirm={async (reason) => {
          await api.post(`/procurement/settlement-preparations/${id}/cancel`, {
            query: { expected_version: p.version },
            body: { reason },
          });
          toast.success("Settlement package cancelled");
          void queryClient.invalidateQueries({ queryKey: ["settlement-preparation", id] });
          void queryClient.invalidateQueries({ queryKey: ["settlement-preparations"] });
          onClose();
        }}
      />
    </Sheet>
  );
}
