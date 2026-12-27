import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  ArrowRight,
  Ban,
  CheckCircle2,
  FilePenLine,
  Lock,
  Plus,
  Save,
  ScrollText,
  Send,
  Trash2,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { z } from "zod";

import { BranchLabel, IdChip, MoneyText, PartyLabel, QtyText, StatusPill } from "@/components/common";
import { Button, IconButton } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormError, FormGrid, FormSection, Input, Select, Textarea } from "@/components/ui/Form";
import { Card, CardHeader, KeyValue, PageHeader, SectionLabel, SpotlightCard, Tabs, TabPanel } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { useBranch, usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { dateDaysFromNow, fmtDate, fmtDateTime, fmtDecimal, fmtMoney, todayInput } from "@/lib/format";
import { useLookups } from "@/lib/hooks";
import { STATUS_OPTIONS } from "@/lib/status";

const CURRENCIES = ["PKR", "USD", "AED", "SAR", "EUR", "GBP"];

/* ========================================================================== */
/*  List                                                                      */
/* ========================================================================== */

const createSchema = z
  .object({
    branch_id: z.string().min(1, "Select a branch"),
    supplier_party_id: z.string().min(1, "Select a supplier"),
    contract_date: z.string().min(1, "Required"),
    effective_date: z.string().min(1, "Required"),
    expiry_date: z.string().min(1, "Required"),
    currency: z.string().min(3).max(3),
    external_ref: z.string().optional(),
    payment_terms: z.string().optional(),
    delivery_terms: z.string().optional(),
    commercial_terms: z.string().optional(),
    notes: z.string().optional(),
  })
  .refine((data) => data.expiry_date >= data.effective_date, {
    path: ["expiry_date"],
    message: "Expiry must be on or after the effective date",
  });

type CreateValues = z.infer<typeof createSchema>;

export function ContractsPage() {
  const { branchId } = useBranch();
  const { can } = usePermissions();
  const lookups = useLookups();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [status, setStatus] = useState("");
  const [open, setOpen] = useState(params.get("new") === "1");

  useEffect(() => {
    if (params.get("new") === "1") {
      setOpen(true);
      params.delete("new");
      setParams(params, { replace: true });
    }
  }, [params, setParams]);

  const query = useQuery({
    queryKey: ["contracts", branchId, status],
    queryFn: () =>
      api.get<any[]>("/procurement/contracts", {
        query: { branch_id: branchId ?? undefined, status: status || undefined, limit: 200 },
      }),
    enabled: can("procurement:contracts.read"),
  });

  const columns = useMemo<ColumnDef<any>[]>(
    () => [
      {
        header: "Contract",
        accessorKey: "contract_number",
        cell: ({ row }) => (
          <div className="min-w-0">
            <p className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{row.original.contract_number}</p>
            <p className="mt-0.5 truncate text-[0.72rem] text-[var(--muted)]">
              {row.original.external_ref || `Rev ${row.original.revision}`}
            </p>
          </div>
        ),
      },
      {
        header: "Supplier",
        accessorKey: "supplier_party_id",
        cell: ({ row }) => <PartyLabel partyId={row.original.supplier_party_id} lookups={lookups} />,
      },
      {
        header: "Branch",
        accessorKey: "branch_id",
        cell: ({ row }) => (
          <span className="text-[0.82rem] text-[var(--ink-soft)]">
            <BranchLabel branchId={row.original.branch_id} lookups={lookups} />
          </span>
        ),
      },
      {
        header: "Term",
        id: "term",
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-[0.8rem] text-[var(--ink-soft)]">
            {fmtDate(row.original.effective_date)} <span className="text-[var(--muted)]">→</span> {fmtDate(row.original.expiry_date)}
          </span>
        ),
      },
      {
        header: "Value",
        accessorKey: "total_amount",
        cell: ({ row }) => (
          <MoneyText value={row.original.total_amount} currency={row.original.currency} bold />
        ),
      },
      {
        header: "Status",
        accessorKey: "status",
        cell: ({ row }) => <StatusPill status={row.original.status} />,
      },
      {
        header: "",
        id: "open",
        cell: () => <ArrowRight className="size-4 text-[var(--muted)]" />,
      },
    ],
    [lookups],
  );

  const activeParties = lookups.parties;
  const {
    register,
    handleSubmit,
    reset,
    watch,
    formState: { errors },
  } = useForm<CreateValues>({
    resolver: zodResolver(createSchema),
    defaultValues: {
      branch_id: branchId ?? "",
      supplier_party_id: "",
      contract_date: todayInput(),
      effective_date: todayInput(),
      expiry_date: dateDaysFromNow(180),
      currency: "PKR",
      external_ref: "",
      payment_terms: "",
      delivery_terms: "",
      commercial_terms: "",
      notes: "",
    },
  });

  useEffect(() => {
    reset((prev) => ({ ...prev, branch_id: prev.branch_id || branchId || "" }));
  }, [branchId, reset]);

  const create = useMutation({
    mutationFn: (values: CreateValues) => {
      const payload = Object.fromEntries(
        Object.entries(values).map(([k, v]) => [k, typeof v === "string" && v.trim() === "" ? null : typeof v === "string" ? v.trim() : v]),
      );
      return api.post<any>("/procurement/contracts", { body: payload });
    },
    onSuccess: async (created) => {
      toast.success("Contract drafted", { description: `${created.contract_number} is ready for lines.` });
      setOpen(false);
      navigate(`/procurement/contracts/${created.id}`);
    },
  });

  const onSubmit = handleSubmit((values) => create.mutateAsync(values).catch(() => undefined));

  if (!can("procurement:contracts.read")) {
    return (
      <Card>
        <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view contracts." }} />
      </Card>
    );
  }

  return (
    <div>
      <PageHeader
        eyebrow="Procure to pay"
        title="Contracts"
        description="Forward agreements with suppliers and farmers — versioned, amended with reasons, and reconciled against every receipt."
        icon={ScrollText}
        actions={
          can("procurement:contracts.create") ? (
            <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => setOpen(true)}>
              New contract
            </Button>
          ) : null
        }
      />

      <DataTable
        data={query.data ?? []}
        columns={columns}
        loading={query.isLoading}
        error={query.error}
        onRetry={() => void query.refetch()}
        onRowClick={(row) => navigate(`/procurement/contracts/${row.id}`)}
        getRowId={(row) => row.id}
        emptyTitle="No contracts yet"
        emptyDescription="Draft a contract to fix quantities, price basis and delivery windows before raising purchase orders."
        emptyAction={
          can("procurement:contracts.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setOpen(true)}>
              Draft first contract
            </Button>
          ) : undefined
        }
        searchPlaceholder="Search contracts…"
        toolbar={
          <Select compact value={status} onChange={(event) => setStatus(event.target.value)} className="!w-auto !min-w-[10.5rem]">
            <option value="">All statuses</option>
            {STATUS_OPTIONS.contract.map((item) => (
              <option key={item} value={item}>
                {item.replace(/_/g, " ")}
              </option>
            ))}
          </Select>
        }
      />

      <Sheet
        open={open}
        onOpenChange={setOpen}
        title="Draft a supply contract"
        description="Set the commercial frame. Lines are added after the contract exists so version checks stay exact."
        size="lg"
        footer={
          <>
            <Button variant="ghost" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" loading={create.isPending} leftIcon={<Save className="size-4" />} onClick={() => void onSubmit()}>
              Save draft
            </Button>
          </>
        }
      >
        <form onSubmit={onSubmit} className="space-y-6" noValidate>
          {create.error ? <FormError message={errorMessage(create.error)} /> : null}
          <FormSection title="Parties & scope">
            <FormGrid cols={2}>
              <Field label="Branch" required error={errors.branch_id?.message}>
                <Select {...register("branch_id")} invalid={!!errors.branch_id}>
                  <option value="">Select branch…</option>
                  {lookups.branches.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.code} · {b.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Supplier party" required error={errors.supplier_party_id?.message}>
                <Select {...register("supplier_party_id")} invalid={!!errors.supplier_party_id}>
                  <option value="">Select supplier…</option>
                  {activeParties.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.display_name}
                    </option>
                  ))}
                </Select>
              </Field>
            </FormGrid>
          </FormSection>

          <FormSection title="Dates & currency">
            <FormGrid cols={2}>
              <Field label="Contract date" required error={errors.contract_date?.message}>
                <Input type="date" {...register("contract_date")} />
              </Field>
              <Field label="External reference" error={errors.external_ref?.message}>
                <Input placeholder="Supplier PO / file reference" {...register("external_ref")} />
              </Field>
              <Field label="Effective from" required error={errors.effective_date?.message}>
                <Input type="date" {...register("effective_date")} />
              </Field>
              <Field label="Expires on" required error={errors.expiry_date?.message}>
                <Input type="date" {...register("expiry_date")} />
              </Field>
              <Field label="Currency" required error={errors.currency?.message}>
                <Select {...register("currency")}>
                  {CURRENCIES.map((code) => (
                    <option key={code} value={code}>
                      {code}
                    </option>
                  ))}
                </Select>
              </Field>
            </FormGrid>
          </FormSection>

          <FormSection title="Commercial terms" description="Optional narrative terms stored with the contract and carried into amendments.">
            <FormGrid cols={2}>
              <Field label="Payment terms">
                <Textarea rows={2} placeholder="e.g. 50% on weighment, balance on settlement" {...register("payment_terms")} />
              </Field>
              <Field label="Delivery terms">
                <Textarea rows={2} placeholder="e.g. Supplier delivers to mill gate, freight included" {...register("delivery_terms")} />
              </Field>
            </FormGrid>
            <Field label="Commercial terms">
              <Textarea rows={2} placeholder="Quality basis, moisture deduction, weight basis…" {...register("commercial_terms")} />
            </Field>
            <Field label="Internal notes">
              <Textarea rows={2} {...register("notes")} />
            </Field>
          </FormSection>
          <button type="submit" className="hidden" aria-hidden tabIndex={-1} />
        </form>
      </Sheet>
    </div>
  );
}

/* ========================================================================== */
/*  Detail                                                                    */
/* ========================================================================== */

export function ContractDetailPage() {
  const { contractId = "" } = useParams();
  const lookups = useLookups();
  const { can } = usePermissions();
  const { branchId } = useBranch();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState("lines");
  const [dialog, setDialog] = useState<null | "submit" | "approve" | "cancel" | "close">(null);
  const [lineSheet, setLineSheet] = useState<{ mode: "add" } | { mode: "edit"; line: any } | null>(null);
  const [amendOpen, setAmendOpen] = useState(false);

  const detail = useQuery({
    queryKey: ["contract", contractId],
    queryFn: () => api.get<{ contract: any; lines: any[] }>(`/procurement/contracts/${contractId}`),
    enabled: !!contractId && can("procurement:contracts.read"),
  });

  const summary = useQuery({
    queryKey: ["contract-summary", contractId],
    queryFn: () => api.get<any>(`/procurement/contracts/${contractId}/reconciliation-summary`),
    enabled: !!contractId && !!detail.data && ["approved", "closed"].includes(detail.data.contract.status) && can("procurement:contracts.read"),
    retry: false,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["contract", contractId] });
    void queryClient.invalidateQueries({ queryKey: ["contract-summary", contractId] });
    void queryClient.invalidateQueries({ queryKey: ["contracts"] });
    void queryClient.invalidateQueries({ queryKey: ["lookup", "contracts"] });
  };

  if (detail.isLoading) {
    return <div className="panel h-72 animate-pulse" />;
  }
  if (detail.error || !detail.data) {
    return (
      <div>
        <PageHeader title="Contract" backTo="/procurement/contracts" backLabel="All contracts" />
        <ProblemAlert error={detail.error ?? new Error("Contract not found")} onRetry={() => void detail.refetch()} />
      </div>
    );
  }

  const { contract, lines } = detail.data;
  const isDraft = contract.status === "draft";
  const isApproved = contract.status === "approved";
  const editable = isDraft && can("procurement:contracts.update");
  const version = contract.version;
  const versionQuery = { expected_version: version };

  const act = async (path: string, body?: unknown, query?: Record<string, string | number>) => {
    const result = await api.post<any>(`/procurement/contracts/${contractId}/${path}`, {
      body: body ?? undefined,
      query: query as any,
    });
    refresh();
    return result;
  };

  const addLine = async (payload: any, lineId?: string) => {
    if (lineId) {
      await api.patch(`/procurement/contracts/${contractId}/lines/${lineId}`, { body: payload, query: versionQuery });
    } else {
      await api.post(`/procurement/contracts/${contractId}/lines`, { body: payload, query: versionQuery });
    }
    refresh();
    toast.success(lineId ? "Line updated" : "Line added");
    setLineSheet(null);
  };

  const deleteLine = async (lineId: string) => {
    await api.delete(`/procurement/contracts/${contractId}/lines/${lineId}`, { query: versionQuery });
    refresh();
    toast.success("Line removed");
  };

  const lineColumns: ColumnDef<any>[] = [
    {
      header: "#",
      accessorKey: "line_number",
      cell: ({ row }) => <span className="mono text-[0.76rem] text-[var(--muted)]">{row.original.line_number}</span>,
    },
    {
      header: "Product",
      accessorKey: "product_id",
      cell: ({ row }) => (
        <div className="min-w-[10rem]">
          <p className="font-medium text-[var(--ink)]">{lookups.maps.product.get(row.original.product_id)?.name ?? "Product"}</p>
          <p className="mono text-[0.7rem] text-[var(--muted)]">{lookups.maps.product.get(row.original.product_id)?.code ?? row.original.product_id.slice(0, 8)}</p>
        </div>
      ),
    },
    {
      header: "Contracted",
      id: "qty",
      cell: ({ row }) => <QtyText value={row.original.contracted_quantity} unit={row.original.unit_code_snapshot} />,
    },
    {
      header: "Remaining",
      id: "rem",
      cell: ({ row }) => (
        <div>
          <QtyText value={row.original.remaining_quantity} unit={row.original.unit_code_snapshot} />
          <p className="mt-0.5 text-[0.7rem] text-[var(--muted)]">{fmtDecimal(row.original.remaining_receivable_quantity_kg, 0)} kg receivable</p>
        </div>
      ),
    },
    {
      header: "Unit price",
      id: "price",
      cell: ({ row }) => (
        <div>
          <MoneyText value={row.original.unit_price} currency={contract.currency} />
          <p className="text-[0.7rem] text-[var(--muted)]">per {fmtDecimal(row.original.price_basis_quantity, 0)} {row.original.price_basis_unit_code_snapshot}</p>
        </div>
      ),
    },
    {
      header: "Line amount",
      accessorKey: "line_amount",
      cell: ({ row }) => <MoneyText value={row.original.line_amount} currency={contract.currency} bold />,
    },
    {
      header: "Tolerance",
      accessorKey: "quantity_tolerance_percent",
      cell: ({ row }) => (
        <span className="tabular text-[0.82rem]">{row.original.quantity_tolerance_percent ? `${fmtDecimal(row.original.quantity_tolerance_percent, 2)}%` : "—"}</span>
      ),
    },
    ...(editable
      ? [
          {
            header: "",
            id: "actions",
            cell: ({ row }: any) => (
              <div className="flex items-center justify-end gap-1">
                <IconButton
                  label="Edit line"
                  size="icon-sm"
                  onClick={(event) => {
                    event.stopPropagation();
                    setLineSheet({ mode: "edit", line: row.original });
                  }}
                >
                  <FilePenLine className="size-3.5" />
                </IconButton>
                <DeleteLineButton onConfirm={() => deleteLine(row.original.id)} />
              </div>
            ),
          },
        ]
      : []),
  ];

  const actionConfig: Record<string, { title: string; description: string; confirm: string; requireReason: boolean; run: (reason: string) => Promise<unknown>; tone?: "primary" | "danger" }> = {
    submit: {
      title: "Submit contract for approval?",
      description: `${contract.contract_number} will be locked for editing and sent to an approver. Lines and terms can no longer change until a decision is made.`,
      confirm: "Submit for approval",
      requireReason: false,
      run: () => act("submit"),
    },
    approve: {
      title: "Approve this contract?",
      description: `Approving ${contract.contract_number} freezes revision ${contract.revision}. Purchase orders and gate entries can then draw against its lines.`,
      confirm: "Approve contract",
      requireReason: false,
      run: () => act("approve"),
    },
    cancel: {
      title: "Cancel contract",
      description: "Cancellation is permanent. The contract can no longer be used for purchasing. Provide a reason for the audit trail.",
      confirm: "Cancel contract",
      requireReason: true,
      tone: "danger",
      run: (reason) => act("cancel", { reason }),
    },
    close: {
      title: "Close contract",
      description: "Closing marks the agreement complete for future deliveries. Existing receipts and reconciliation history stay intact.",
      confirm: "Close contract",
      requireReason: true,
      run: (reason) => act("close", { reason }),
    },
  };

  const activeDialog = dialog ? actionConfig[dialog] : null;
  const totals = lines.reduce(
    (acc, line: any) => {
      acc.contractedKg += Number(line.contracted_quantity || 0) * Number(line.unit_factor_snapshot || 1) * (line.dimension_code === "mass" ? 1 : 0);
      acc.receivedKg += Number(line.received_quantity_kg || 0);
      return acc;
    },
    { contractedKg: 0, receivedKg: 0 },
  );

  return (
    <div>
      <PageHeader
        backTo="/procurement/contracts"
        backLabel="All contracts"
        eyebrow={contract.contract_number}
        title={
          <span className="flex flex-wrap items-center gap-3">
            {lookups.maps.party.get(contract.supplier_party_id)?.display_name ?? "Supply contract"}
            <StatusBadge status={contract.status} />
          </span>
        }
        description={`Revision ${contract.revision} · ${contract.currency} · ${fmtDate(contract.effective_date)} to ${fmtDate(contract.expiry_date)} · ${contract.external_ref ?? "no external reference"}`}
        actions={
          <>
            {isDraft && can("procurement:contracts.update") ? (
              <Button variant="secondary" leftIcon={<FilePenLine className="size-4" />} onClick={() => setAmendOpen(true)}>
                Edit terms
              </Button>
            ) : null}
            {isDraft && can("procurement:contracts.submit") ? (
              <Button variant="primary" leftIcon={<Send className="size-4" />} onClick={() => setDialog("submit")}>
                Submit
              </Button>
            ) : null}
            {contract.status === "pending_approval" && can("procurement:contracts.approve") ? (
              <Button variant="primary" leftIcon={<CheckCircle2 className="size-4" />} onClick={() => setDialog("approve")}>
                Approve
              </Button>
            ) : null}
            {isApproved && can("procurement:contracts.amend") ? (
              <Button variant="primary" leftIcon={<FilePenLine className="size-4" />} onClick={() => setAmendOpen(true)}>
                Amend contract
              </Button>
            ) : null}
            {isApproved && can("procurement:contracts.close") ? (
              <Button variant="secondary" leftIcon={<Lock className="size-4" />} onClick={() => setDialog("close")}>
                Close
              </Button>
            ) : null}
            {["draft", "pending_approval", "approved"].includes(contract.status) && can("procurement:contracts.cancel") ? (
              <Button variant="ghost" leftIcon={<Ban className="size-4" />} onClick={() => setDialog("cancel")}>
                Cancel
              </Button>
            ) : null}
          </>
        }
      />

      {contract.status === "cancelled" && contract.cancel_reason ? (
        <InlineNote tone="amber" className="mb-4">
          <span className="font-semibold">Cancelled {fmtDateTime(contract.cancelled_at)}</span> — {contract.cancel_reason}
        </InlineNote>
      ) : null}
      {contract.status === "closed" && contract.close_reason ? (
        <InlineNote tone="pine" className="mb-4">
          <span className="font-semibold">Closed {fmtDateTime(contract.closed_at)}</span> — {contract.close_reason}
        </InlineNote>
      ) : null}

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SpotlightCard className="p-4 sm:p-5">
          <SectionLabel>Total contract value</SectionLabel>
          <p className="mt-2 font-display-clean text-[1.8rem] font-semibold leading-none text-[var(--ink)]">
            <MoneyText value={contract.total_amount} currency={contract.currency} />
          </p>
          <p className="mt-2 text-[0.76rem] text-[var(--muted)]">{lines.length} commercial line{lines.length === 1 ? "" : "s"}</p>
        </SpotlightCard>
        <SpotlightCard className="p-4 sm:p-5">
          <SectionLabel>Received against contract</SectionLabel>
          <p className="mt-2 font-display-clean tabular text-[1.8rem] font-semibold leading-none text-[var(--ink)]">
            {fmtDecimal(totals.receivedKg, 0)} <span className="text-[0.9rem] font-semibold text-[var(--muted)]">kg</span>
          </p>
          <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-[color-mix(in_srgb,var(--ink)_8%,transparent)]">
            <div
              className="h-full rounded-full bg-[var(--pine)]"
              style={{ width: `${Math.min(100, totals.contractedKg ? (totals.receivedKg / totals.contractedKg) * 100 : 0)}%` }}
            />
          </div>
          <p className="mt-2 text-[0.76rem] text-[var(--muted)]">of {fmtDecimal(totals.contractedKg, 0)} kg contracted (mass lines)</p>
        </SpotlightCard>
        <SpotlightCard className="p-4 sm:p-5">
          <SectionLabel>Approval</SectionLabel>
          {contract.approved_at ? (
            <>
              <p className="mt-2 text-[0.92rem] font-semibold text-[var(--pine)]">Approved</p>
              <p className="mt-1 text-[0.76rem] leading-snug text-[var(--muted)]">
                {fmtDateTime(contract.approved_at)}
                <br />
                <IdChip id={contract.approved_by_id} />
              </p>
            </>
          ) : (
            <>
              <p className="mt-2 text-[0.92rem] font-semibold text-[var(--amber)]">Awaiting approval</p>
              <p className="mt-1 text-[0.76rem] leading-snug text-[var(--muted)]">
                {contract.submitted_at ? `Submitted ${fmtDateTime(contract.submitted_at)}` : "Not submitted yet"}
              </p>
            </>
          )}
        </SpotlightCard>
        <SpotlightCard className="p-4 sm:p-5">
          <SectionLabel>Record integrity</SectionLabel>
          <p className="mt-2 mono text-[1.05rem] font-semibold text-[var(--ink)]">v{contract.version} · rev {contract.revision}</p>
          <p className="mt-2 text-[0.76rem] leading-snug text-[var(--muted)]">Created {fmtDateTime(contract.created_at)}</p>
        </SpotlightCard>
      </div>

      <Tabs
        value={tab}
        onValueChange={setTab}
        tabs={[
          { value: "lines", label: "Lines", count: lines.length },
          { value: "terms", label: "Terms & record" },
          ...(isApproved || contract.status === "closed" ? [{ value: "recon", label: "Reconciliation" }] : []),
        ]}
      >
        <TabPanel value="lines">
          <DataTable
            data={lines}
            columns={lineColumns}
            getRowId={(row) => row.id}
            searchable={false}
            emptyTitle="No lines on this contract"
            emptyDescription="Add at least one product line before submitting for approval."
            emptyAction={
              editable ? (
                <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setLineSheet({ mode: "add" })}>
                  Add line
                </Button>
              ) : undefined
            }
            toolbar={
              editable ? (
                <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setLineSheet({ mode: "add" })}>
                  Add line
                </Button>
              ) : (
                <span className="text-[0.76rem] text-[var(--muted)]">Lines are locked once submitted</span>
              )
            }
            footerNote={`${lines.length} line${lines.length === 1 ? "" : "s"} · amounts in ${contract.currency}`}
          />
        </TabPanel>
        <TabPanel value="terms">
          <div className="grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
            <Card className="p-5">
              <SectionLabel>Commercial terms</SectionLabel>
              <div className="mt-4 space-y-4">
                {[
                  ["Payment terms", contract.payment_terms],
                  ["Delivery terms", contract.delivery_terms],
                  ["Commercial terms", contract.commercial_terms],
                  ["Notes", contract.notes],
                ].map(([label, value]) => (
                  <div key={label as string}>
                    <p className="text-[0.68rem] font-bold uppercase tracking-[0.13em] text-[var(--muted)]">{label}</p>
                    <p className="mt-1 whitespace-pre-wrap text-[0.88rem] leading-relaxed text-[var(--ink-soft)]">
                      {value || "Not recorded"}
                    </p>
                  </div>
                ))}
              </div>
            </Card>
            <Card className="p-5">
              <SectionLabel>Record metadata</SectionLabel>
              <KeyValue
                className="mt-4"
                columns={1}
                items={[
                  { label: "Contract number", value: <span className="mono">{contract.contract_number}</span> },
                  { label: "Supplier", value: <PartyLabel partyId={contract.supplier_party_id} lookups={lookups} /> },
                  { label: "Branch", value: <BranchLabel branchId={contract.branch_id} lookups={lookups} /> },
                  { label: "Contract date", value: fmtDate(contract.contract_date) },
                  { label: "Effective / expiry", value: `${fmtDate(contract.effective_date)} → ${fmtDate(contract.expiry_date)}` },
                  { label: "External reference", value: contract.external_ref || "—" },
                  { label: "Created", value: `${fmtDateTime(contract.created_at)} · ${contract.created_by_id.slice(0, 8)}` },
                  { label: "Last updated", value: `${fmtDateTime(contract.updated_at)} · ${contract.updated_by_id.slice(0, 8)}` },
                ]}
              />
            </Card>
          </div>
        </TabPanel>
        {(isApproved || contract.status === "closed") && (
          <TabPanel value="recon">
            {summary.isLoading ? (
              <div className="panel h-48 animate-pulse" />
            ) : summary.error ? (
              <ProblemAlert error={summary.error} onRetry={() => void summary.refetch()} />
            ) : summary.data ? (
              <ContractSummaryPanel summary={summary.data} currency={contract.currency} />
            ) : null}
          </TabPanel>
        )}
      </Tabs>

      {lineSheet ? (
        <LineSheet
          open
          onOpenChange={(next) => !next && setLineSheet(null)}
          initial={lineSheet.mode === "edit" ? lineSheet.line : undefined}
          onSubmit={(payload) => addLine(payload, lineSheet.mode === "edit" ? lineSheet.line.id : undefined)}
        />
      ) : null}

      {amendOpen ? (
        <AmendSheet
          open
          onOpenChange={setAmendOpen}
          contract={contract}
          lines={lines}
          onDone={async () => {
            refresh();
            setAmendOpen(false);
          }}
        />
      ) : null}

      {activeDialog ? (
        <ActionDialog
          open={!!dialog}
          onOpenChange={(next) => !next && setDialog(null)}
          title={activeDialog.title}
          description={activeDialog.description}
          confirmLabel={activeDialog.confirm}
          tone={activeDialog.tone}
          requireReason={activeDialog.requireReason}
          onConfirm={activeDialog.run}
        />
      ) : null}
    </div>
  );
}

function DeleteLineButton({ onConfirm }: { onConfirm: () => Promise<void> }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <IconButton
        label="Delete line"
        size="icon-sm"
        onClick={(event) => {
          event.stopPropagation();
          setOpen(true);
        }}
      >
        <Trash2 className="size-3.5" />
      </IconButton>
      <ActionDialog
        open={open}
        onOpenChange={setOpen}
        title="Remove this line?"
        description="The line is deleted from the draft contract. Any existing allocations cannot reference it."
        confirmLabel="Remove line"
        tone="danger"
        onConfirm={onConfirm}
      />
    </>
  );
}

/* ------------------------------- Line sheet ------------------------------- */

const lineSchema = z.object({
  product_id: z.string().min(1, "Select a product"),
  contracted_quantity: z.string().regex(/^\d+(\.\d+)?$/, "Enter a positive quantity"),
  unit_id: z.string().min(1, "Select a unit"),
  price_basis_quantity: z.string().regex(/^\d+(\.\d+)?$/, "Enter a positive quantity"),
  price_basis_unit_id: z.string().min(1, "Select a price-basis unit"),
  unit_price: z.string().regex(/^\d+(\.\d+)?$/, "Enter a positive price"),
  quantity_tolerance_percent: z.string().optional(),
  delivery_window_start_date: z.string().optional(),
  delivery_window_end_date: z.string().optional(),
  commercial_notes: z.string().optional(),
});

type LineValues = z.infer<typeof lineSchema>;

function LineSheet({
  open,
  onOpenChange,
  initial,
  onSubmit,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initial?: any;
  onSubmit: (payload: any) => Promise<void>;
}) {
  const lookups = useLookups();
  const [serverError, setServerError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const {
    register,
    handleSubmit,
    watch,
    setValue,
    formState: { errors },
  } = useForm<LineValues>({
    resolver: zodResolver(lineSchema),
    defaultValues: initial
      ? {
          product_id: initial.product_id,
          contracted_quantity: String(initial.contracted_quantity),
          unit_id: initial.unit_id,
          price_basis_quantity: String(initial.price_basis_quantity),
          price_basis_unit_id: initial.price_basis_unit_id,
          unit_price: String(initial.unit_price),
          quantity_tolerance_percent: initial.quantity_tolerance_percent ?? "",
          delivery_window_start_date: initial.delivery_window_start_date ?? "",
          delivery_window_end_date: initial.delivery_window_end_date ?? "",
          commercial_notes: initial.commercial_notes ?? "",
        }
      : {
          product_id: "",
          contracted_quantity: "",
          unit_id: "",
          price_basis_quantity: "1",
          price_basis_unit_id: "",
          unit_price: "",
          quantity_tolerance_percent: "",
          delivery_window_start_date: "",
          delivery_window_end_date: "",
          commercial_notes: "",
        },
  });
  const unitId = watch("unit_id");
  useEffect(() => {
    if (unitId && !initial) setValue("price_basis_unit_id", unitId);
  }, [unitId, initial, setValue]);

  const submit = handleSubmit(async (values) => {
    setBusy(true);
    setServerError(null);
    try {
      const payload: Record<string, unknown> = {
        product_id: values.product_id,
        contracted_quantity: values.contracted_quantity,
        unit_id: values.unit_id,
        price_basis_quantity: values.price_basis_quantity,
        price_basis_unit_id: values.price_basis_unit_id,
        unit_price: values.unit_price,
        quantity_tolerance_percent: values.quantity_tolerance_percent || null,
        delivery_window_start_date: values.delivery_window_start_date || null,
        delivery_window_end_date: values.delivery_window_end_date || null,
        commercial_notes: values.commercial_notes || null,
      };
      await onSubmit(payload);
    } catch (error) {
      setServerError(error);
    } finally {
      setBusy(false);
    }
  });

  return (
    <Sheet
      open={open}
      onOpenChange={onOpenChange}
      title={initial ? "Edit contract line" : "Add contract line"}
      description="Quantities are captured in the chosen unit; price basis defines what the unit price applies to."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            {initial ? "Save line" : "Add line"}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-5" noValidate>
        {serverError ? <FormError message={errorMessage(serverError)} /> : null}
        <Field label="Product" required error={errors.product_id?.message}>
          <Select {...register("product_id")}>
            <option value="">Select product…</option>
            {lookups.products.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.code})
              </option>
            ))}
          </Select>
        </Field>
        <FormGrid cols={2}>
          <Field label="Contracted quantity" required error={errors.contracted_quantity?.message}>
            <Input type="number" step="any" min="0" placeholder="e.g. 1000" {...register("contracted_quantity")} />
          </Field>
          <Field label="Quantity unit" required error={errors.unit_id?.message}>
            <Select {...register("unit_id")}>
              <option value="">Select unit…</option>
              {lookups.units.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name} ({u.code})
                </option>
              ))}
            </Select>
          </Field>
        </FormGrid>
        <FormGrid cols={3}>
          <Field label="Price basis quantity" required error={errors.price_basis_quantity?.message}>
            <Input type="number" step="any" min="0" {...register("price_basis_quantity")} />
          </Field>
          <Field label="Price basis unit" required error={errors.price_basis_unit_id?.message}>
            <Select {...register("price_basis_unit_id")}>
              <option value="">Select unit…</option>
              {lookups.units.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.code} · {u.dimension_code}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Unit price" required error={errors.unit_price?.message}>
            <Input type="number" step="any" min="0" placeholder="e.g. 9500" {...register("unit_price")} />
          </Field>
        </FormGrid>
        <Field label="Quantity tolerance %" hint="Optional over/under-delivery allowance applied at reconciliation.">
          <Input type="number" step="any" placeholder="e.g. 2" {...register("quantity_tolerance_percent")} />
        </Field>
        <FormGrid cols={2}>
          <Field label="Delivery window opens">
            <Input type="date" {...register("delivery_window_start_date")} />
          </Field>
          <Field label="Delivery window closes">
            <Input type="date" {...register("delivery_window_end_date")} />
          </Field>
        </FormGrid>
        <Field label="Commercial notes">
          <Textarea rows={2} {...register("commercial_notes")} />
        </Field>
        <button type="submit" className="hidden" aria-hidden tabIndex={-1} />
      </form>
    </Sheet>
  );
}

/* ------------------------------- Amend sheet ------------------------------ */

function AmendSheet({
  open,
  onOpenChange,
  contract,
  lines,
  onDone,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  contract: any;
  lines: any[];
  onDone: () => Promise<void>;
}) {
  const [reason, setReason] = useState("");
  const [effectiveDate, setEffectiveDate] = useState(contract.effective_date);
  const [expiryDate, setExpiryDate] = useState(contract.expiry_date);
  const [notes, setNotes] = useState(contract.notes ?? "");
  const [paymentTerms, setPaymentTerms] = useState(contract.payment_terms ?? "");
  const [deliveryTerms, setDeliveryTerms] = useState(contract.delivery_terms ?? "");
  const [commercialTerms, setCommercialTerms] = useState(contract.commercial_terms ?? "");
  const [lineEdits, setLineEdits] = useState<Record<string, { contracted_quantity: string; unit_price: string }>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const lookups = useLookups();
  const isDraft = contract.status === "draft";

  const submit = async () => {
    if (!reason.trim() && !isDraft) {
      setError(new Error("A reason is required to amend an approved contract."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (isDraft) {
        await api.patch(`/procurement/contracts/${contract.id}`, {
          query: { expected_version: contract.version },
          body: {
            effective_date: effectiveDate,
            expiry_date: expiryDate,
            notes: notes || null,
            payment_terms: paymentTerms || null,
            delivery_terms: deliveryTerms || null,
            commercial_terms: commercialTerms || null,
          },
        });
        toast.success("Contract terms updated");
      } else {
        const changedLines = Object.entries(lineEdits)
          .filter(([lineId, edit]) => {
            const original = lines.find((l) => l.id === lineId);
            return original && (String(original.contracted_quantity) !== edit.contracted_quantity || String(original.unit_price) !== edit.unit_price);
          })
          .map(([lineId, edit]) => ({ line_id: lineId, contracted_quantity: edit.contracted_quantity, unit_price: edit.unit_price }));
        await api.post(`/procurement/contracts/${contract.id}/amend`, {
          query: { expected_version: contract.version },
          body: {
            reason: reason.trim(),
            effective_date: effectiveDate,
            expiry_date: expiryDate,
            notes: notes || null,
            payment_terms: paymentTerms || null,
            delivery_terms: deliveryTerms || null,
            commercial_terms: commercialTerms || null,
            lines: changedLines.length > 0 ? changedLines : null,
          },
        });
        toast.success("Contract amended", { description: "A new revision is now in force." });
      }
      await onDone();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet
      open={open}
      onOpenChange={(next) => !busy && onOpenChange(next)}
      title={isDraft ? "Edit draft terms" : "Amend contract"}
      description={isDraft ? "Update commercial terms before submitting for approval." : "Amendments create a new revision, require a reason and leave the previous revision in history."}
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={() => onOpenChange(false)} disabled={busy}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} leftIcon={<Save className="size-4" />} onClick={() => void submit()} disabled={!isDraft && !reason.trim()}>
            {isDraft ? "Save changes" : "Apply amendment"}
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        {error ? <ProblemAlert error={error} /> : null}
        {!isDraft ? (
          <Field label="Amendment reason" required hint="Recorded in the audit trail and visible on the contract record.">
            <Textarea value={reason} onChange={(event) => setReason(event.target.value)} placeholder="e.g. Supplier requested revised price for December deliveries" />
          </Field>
        ) : null}
        <FormGrid cols={2}>
          <Field label="Effective from">
            <Input type="date" value={effectiveDate} onChange={(event) => setEffectiveDate(event.target.value)} />
          </Field>
          <Field label="Expires on">
            <Input type="date" value={expiryDate} onChange={(event) => setExpiryDate(event.target.value)} />
          </Field>
        </FormGrid>
        <FormGrid cols={2}>
          <Field label="Payment terms">
            <Textarea rows={2} value={paymentTerms} onChange={(event) => setPaymentTerms(event.target.value)} />
          </Field>
          <Field label="Delivery terms">
            <Textarea rows={2} value={deliveryTerms} onChange={(event) => setDeliveryTerms(event.target.value)} />
          </Field>
        </FormGrid>
        <Field label="Commercial terms">
          <Textarea rows={2} value={commercialTerms} onChange={(event) => setCommercialTerms(event.target.value)} />
        </Field>
        <Field label="Notes">
          <Textarea rows={2} value={notes} onChange={(event) => setNotes(event.target.value)} />
        </Field>

        {!isDraft ? (
          <div>
            <SectionLabel>Line amendments (optional)</SectionLabel>
            <p className="mt-1 text-[0.78rem] text-[var(--muted)]">
              Change contracted quantity or unit price where required. Unchanged lines are left untouched.
            </p>
            <div className="mt-3 space-y-2.5">
              {lines.map((line) => {
                const edit = lineEdits[line.id] ?? {
                  contracted_quantity: String(line.contracted_quantity),
                  unit_price: String(line.unit_price),
                };
                return (
                  <div key={line.id} className="rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-3.5">
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-[0.84rem] font-semibold text-[var(--ink)]">
                        {line.line_number}. {lookups.maps.product.get(line.product_id)?.name ?? `Product ${line.product_id.slice(0, 8)}`}
                      </p>
                      <span className="mono text-[0.7rem] text-[var(--muted)]">{line.unit_code_snapshot}</span>
                    </div>
                    <div className="mt-3 grid grid-cols-2 gap-3">
                      <Field label={`Quantity (${line.unit_code_snapshot})`}>
                        <Input
                          type="number"
                          step="any"
                          value={edit.contracted_quantity}
                          onChange={(event) =>
                            setLineEdits((prev) => ({
                              ...prev,
                              [line.id]: { ...edit, contracted_quantity: event.target.value },
                            }))
                          }
                          className="control-sm"
                        />
                      </Field>
                      <Field label={`Unit price (${contract.currency})`}>
                        <Input
                          type="number"
                          step="any"
                          value={edit.unit_price}
                          onChange={(event) =>
                            setLineEdits((prev) => ({ ...prev, [line.id]: { ...edit, unit_price: event.target.value } }))
                          }
                          className="control-sm"
                        />
                      </Field>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        ) : null}
      </div>
    </Sheet>
  );
}

/* --------------------------- Summary panel -------------------------------- */

function ContractSummaryPanel({ summary, currency }: { summary: any; currency: string }) {
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {[
          { label: "Approved payable", value: fmtMoney(summary.approved_reconciliation_amount, currency), hint: `${summary.approved_reconciliation_count} approved reconciliations` },
          { label: "Draft in flight", value: fmtMoney(summary.draft_reconciliation_amount, currency), hint: `${summary.draft_reconciliation_count} draft or calculated` },
          { label: "Prepared settlements", value: fmtMoney(summary.prepared_settlement_amount, currency), hint: `${summary.prepared_settlement_count} packages ready` },
          { label: "Open discrepancies", value: String(summary.discrepancies.open_count), hint: `${summary.discrepancies.open_blocking_count} blocking · ${summary.discrepancies.open_warning_count} warning` },
        ].map((item) => (
          <div key={item.label} className="panel p-4">
            <p className="text-[0.66rem] font-bold uppercase tracking-[0.13em] text-[var(--muted)]">{item.label}</p>
            <p className="mt-2 tabular text-[1.35rem] font-semibold leading-none text-[var(--ink)]">{item.value}</p>
            <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">{item.hint}</p>
          </div>
        ))}
      </div>
      <Card className="overflow-hidden">
        <CardHeader title="Contract lines — reconciliation position" description="Contractual, accepted, posted and remaining quantities alongside payable value." />
        <div className="overflow-x-auto">
          <table className="w-full min-w-[900px] text-left text-[0.82rem]">
            <thead>
              <tr className="border-b border-[var(--line)] bg-[var(--surface)] text-[0.64rem] font-bold uppercase tracking-[0.12em] text-[var(--muted)]">
                <th className="px-4 py-3">Line</th>
                <th className="px-4 py-3 text-right">Contracted</th>
                <th className="px-4 py-3 text-right">Accepted</th>
                <th className="px-4 py-3 text-right">Posted</th>
                <th className="px-4 py-3 text-right">Commercial qty</th>
                <th className="px-4 py-3 text-right">Outstanding</th>
                <th className="px-4 py-3 text-right">Proposed payable</th>
                <th className="px-4 py-3 text-right">Open flags</th>
              </tr>
            </thead>
            <tbody>
              {summary.lines?.map((line: any) => (
                <tr key={line.contract_line_id ?? Math.random()} className="border-b border-[var(--line)] last:border-0">
                  <td className="px-4 py-3">
                    <p className="font-medium text-[var(--ink)]">{line.product_id ? `${line.product_id.slice(0, 8)}…` : "Unassigned"}</p>
                    <p className="mono text-[0.68rem] text-[var(--muted)]">{line.unit_code_snapshot}</p>
                  </td>
                  <td className="px-4 py-3 text-right tabular">{fmtDecimal(line.contracted_quantity_kg, 0)} kg</td>
                  <td className="px-4 py-3 text-right tabular">{fmtDecimal(line.accepted_physical_quantity_kg, 0)} kg</td>
                  <td className="px-4 py-3 text-right tabular">{fmtDecimal(line.posted_inventory_quantity_kg, 0)} kg</td>
                  <td className="px-4 py-3 text-right tabular">{fmtDecimal(line.commercial_payable_quantity_kg, 0)} kg</td>
                  <td className={cn("px-4 py-3 text-right tabular", Number(line.outstanding_quantity_kg) > 0 && "text-[var(--amber)]")}>
                    {fmtDecimal(line.outstanding_quantity_kg, 0)} kg
                  </td>
                  <td className="px-4 py-3 text-right font-semibold tabular">{fmtMoney(line.proposed_payable_amount, currency)}</td>
                  <td className="px-4 py-3 text-right">
                    {line.open_blocking_discrepancy_count > 0 ? (
                      <StatusBadge status="blocking" />
                    ) : line.open_warning_discrepancy_count > 0 ? (
                      <StatusBadge status="warning" />
                    ) : (
                      <span className="text-[var(--pine)]">Clear</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card className="overflow-hidden">
        <CardHeader title="Reconciliations raised on this contract" />
        {summary.reconciliations?.length ? (
          <ul className="divide-y divide-[var(--line)]">
            {summary.reconciliations.map((item: any) => (
              <li key={item.reconciliation_id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5">
                <div className="flex items-center gap-3">
                  <span className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{item.reconciliation_number}</span>
                  <StatusBadge status={item.status} />
                </div>
                <div className="flex flex-wrap items-center gap-4 text-[0.8rem] text-[var(--muted)]">
                  <span>Payable <MoneyText value={item.proposed_payable_amount} currency={item.currency} bold className="text-[var(--ink)]" /></span>
                  <span>{fmtDecimal(item.accepted_physical_quantity_kg, 0)} kg accepted</span>
                  <Link
                    to={`/procurement/reconciliations/${item.reconciliation_id}`}
                    className="inline-flex items-center gap-1 font-semibold text-[var(--primary)] hover:underline"
                  >
                    Open <ArrowRight className="size-3.5" />
                  </Link>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="px-5 py-8 text-center text-[0.84rem] text-[var(--muted)]">No reconciliations yet. Received paddy can be reconciled once receipts are posted.</p>
        )}
      </Card>
    </div>
  );
}
