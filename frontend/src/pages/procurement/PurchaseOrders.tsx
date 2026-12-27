import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  ArrowRight,
  Ban,
  CheckCircle2,
  ClipboardList,
  FilePenLine,
  Plus,
  Save,
  Send,
  Trash2,
  Truck,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { z } from "zod";

import { BranchLabel, MoneyText, PartyLabel, QtyText, StatusPill } from "@/components/common";
import { Button, IconButton } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormError, FormGrid, FormSection, Input, Select, Textarea } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard, Tabs, TabPanel } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { useBranch, usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { dateDaysFromNow, fmtDate, fmtDateTime, fmtDecimal, fmtMoney, todayInput } from "@/lib/format";
import { useLookups } from "@/lib/hooks";
import { STATUS_OPTIONS } from "@/lib/status";

const CURRENCIES = ["PKR", "USD", "AED", "SAR", "EUR", "GBP"];

const createSchema = z.object({
  branch_id: z.string().min(1, "Select a branch"),
  supplier_party_id: z.string().min(1, "Select a supplier"),
  contract_id: z.string().optional(),
  order_date: z.string().min(1, "Required"),
  expected_delivery_date: z.string().optional(),
  delivery_window_start_date: z.string().optional(),
  delivery_window_end_date: z.string().optional(),
  currency: z.string().min(3).max(3),
  external_ref: z.string().optional(),
  payment_terms: z.string().optional(),
  delivery_terms: z.string().optional(),
  commercial_terms: z.string().optional(),
  notes: z.string().optional(),
});
type CreateValues = z.infer<typeof createSchema>;

export function PurchaseOrdersPage() {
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
    queryKey: ["purchase-orders-list", branchId, status],
    queryFn: () =>
      api.get<any[]>("/procurement/purchase-orders", {
        query: { branch_id: branchId ?? undefined, status: status || undefined, limit: 200 },
      }),
    enabled: can("procurement:purchase_orders.read"),
  });

  const columns = useMemo<ColumnDef<any>[]>(
    () => [
      {
        header: "Purchase order",
        accessorKey: "order_number",
        cell: ({ row }) => (
          <div>
            <p className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{row.original.order_number}</p>
            <p className="mt-0.5 truncate text-[0.72rem] text-[var(--muted)]">{row.original.external_ref || "No external ref"}</p>
          </div>
        ),
      },
      {
        header: "Supplier",
        accessorKey: "supplier_party_id",
        cell: ({ row }) => <PartyLabel partyId={row.original.supplier_party_id} lookups={lookups} />,
      },
      {
        header: "Ordered / expected",
        id: "dates",
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-[0.8rem] text-[var(--ink-soft)]">
            {fmtDate(row.original.order_date)} <span className="text-[var(--muted)]">·</span>{" "}
            {row.original.expected_delivery_date ? fmtDate(row.original.expected_delivery_date) : "—"}
          </span>
        ),
      },
      {
        header: "Contract",
        accessorKey: "contract_id",
        cell: ({ row }) =>
          row.original.contract_id ? (
            <span className="mono text-[0.76rem] text-[var(--info)]">{lookups.maps.contract.get(row.original.contract_id)?.contract_number ?? row.original.contract_id.slice(0, 8)}</span>
          ) : (
            <span className="text-[var(--muted)]">Direct</span>
          ),
      },
      {
        header: "Value",
        accessorKey: "total_amount",
        cell: ({ row }) => <MoneyText value={row.original.total_amount} currency={row.original.currency} bold />,
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      { header: "", id: "open", cell: () => <ArrowRight className="size-4 text-[var(--muted)]" /> },
    ],
    [lookups],
  );

  const {
    register,
    handleSubmit,
    watch,
    setValue,
    reset,
    formState: { errors },
  } = useForm<CreateValues>({
    resolver: zodResolver(createSchema),
    defaultValues: {
      branch_id: branchId ?? "",
      supplier_party_id: "",
      contract_id: "",
      order_date: todayInput(),
      expected_delivery_date: dateDaysFromNow(14),
      delivery_window_start_date: "",
      delivery_window_end_date: "",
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

  const selectedBranch = watch("branch_id");
  const supplierId = watch("supplier_party_id");
  const eligibleContracts = lookups.contracts.filter(
    (c) => c.status === "approved" && c.supplier_party_id === supplierId && (!selectedBranch || c.branch_id === selectedBranch),
  );

  const create = useMutation({
    mutationFn: (values: CreateValues) => {
      const payload: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(values)) {
        if (typeof v === "string") payload[k] = v.trim() === "" ? null : v.trim();
        else payload[k] = v;
      }
      return api.post<any>("/procurement/purchase-orders", { body: payload });
    },
    onSuccess: (created) => {
      toast.success("Purchase order drafted", { description: `${created.order_number} created. Add lines to proceed.` });
      setOpen(false);
      navigate(`/procurement/purchase-orders/${created.id}`);
    },
  });

  const onSubmit = handleSubmit((values) => create.mutateAsync(values).catch(() => undefined));

  if (!can("procurement:purchase_orders.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view purchase orders." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Procure to pay"
        title="Purchase orders"
        description="Commitments issued to suppliers, either against an approved contract or as a direct purchase, with price-basis lines that drive receipts."
        icon={ClipboardList}
        actions={
          can("procurement:purchase_orders.create") ? (
            <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => setOpen(true)}>
              New purchase order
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
        onRowClick={(row) => navigate(`/procurement/purchase-orders/${row.id}`)}
        getRowId={(row) => row.id}
        emptyTitle="No purchase orders yet"
        emptyDescription="Raise a purchase order against an approved contract or directly with a supplier."
        emptyAction={
          can("procurement:purchase_orders.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setOpen(true)}>
              Create purchase order
            </Button>
          ) : undefined
        }
        toolbar={
          <Select compact value={status} onChange={(event) => setStatus(event.target.value)} className="!w-auto !min-w-[10.5rem]">
            <option value="">All statuses</option>
            {STATUS_OPTIONS.purchaseOrder.map((item) => (
              <option key={item} value={item}>
                {item.replace(/_/g, " ")}
              </option>
            ))}
          </Select>
        }
        searchPlaceholder="Search by order number, supplier or reference…"
      />

      <Sheet
        open={open}
        onOpenChange={setOpen}
        title="Raise a purchase order"
        description="Header details first. Product lines are added on the order page so totals are calculated by the backend."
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
          <FormSection title="Supplier & branch">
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
                  {lookups.parties.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.display_name}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field
                label="Approved contract (optional)"
                hint={supplierId ? (eligibleContracts.length ? "Only approved contracts for this supplier and branch are listed." : "No approved contract found for this supplier and branch — this will be a direct PO.") : "Choose a supplier first."}
              >
                <Select {...register("contract_id")} disabled={!supplierId}>
                  <option value="">Direct purchase (no contract)</option>
                  {eligibleContracts.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.contract_number} · {c.currency}
                    </option>
                  ))}
                </Select>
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
          <FormSection title="Dates & reference">
            <FormGrid cols={2}>
              <Field label="Order date" required error={errors.order_date?.message}>
                <Input type="date" {...register("order_date")} />
              </Field>
              <Field label="Expected delivery date">
                <Input type="date" {...register("expected_delivery_date")} />
              </Field>
              <Field label="Delivery window opens">
                <Input type="date" {...register("delivery_window_start_date")} />
              </Field>
              <Field label="Delivery window closes">
                <Input type="date" {...register("delivery_window_end_date")} />
              </Field>
              <Field label="External reference">
                <Input placeholder="Supplier acknowledgement / file no." {...register("external_ref")} />
              </Field>
            </FormGrid>
          </FormSection>
          <FormSection title="Terms">
            <FormGrid cols={2}>
              <Field label="Payment terms">
                <Textarea rows={2} {...register("payment_terms")} />
              </Field>
              <Field label="Delivery terms">
                <Textarea rows={2} {...register("delivery_terms")} />
              </Field>
            </FormGrid>
            <Field label="Commercial terms">
              <Textarea rows={2} {...register("commercial_terms")} />
            </Field>
            <Field label="Notes">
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
/*  Detail                                                                     */
/* ========================================================================== */

export function PurchaseOrderDetailPage() {
  const { poId = "" } = useParams();
  const lookups = useLookups();
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState("lines");
  const [dialog, setDialog] = useState<null | "submit" | "approve" | "issue" | "cancel">(null);
  const [lineSheet, setLineSheet] = useState<{ mode: "add" } | { mode: "edit"; line: any } | null>(null);

  const detail = useQuery({
    queryKey: ["purchase-order", poId],
    queryFn: () => api.get<{ purchase_order: any; lines: any[] }>(`/procurement/purchase-orders/${poId}`),
    enabled: !!poId && can("procurement:purchase_orders.read"),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["purchase-order", poId] });
    void queryClient.invalidateQueries({ queryKey: ["purchase-orders-list"] });
    void queryClient.invalidateQueries({ queryKey: ["purchase-orders"] });
    void queryClient.invalidateQueries({ queryKey: ["lookup", "purchase-orders"] });
  };

  if (detail.isLoading) return <div className="panel h-72 animate-pulse" />;
  if (detail.error || !detail.data) {
    return (
      <div>
        <PageHeader title="Purchase order" backTo="/procurement/purchase-orders" backLabel="All purchase orders" />
        <ProblemAlert error={detail.error ?? new Error("Purchase order not found")} onRetry={() => void detail.refetch()} />
      </div>
    );
  }

  const { purchase_order: po, lines } = detail.data;
  const isDraft = po.status === "draft";
  const editable = isDraft && can("procurement:purchase_orders.update");
  const versionQuery = { expected_version: po.version };

  const act = async (path: string, body?: unknown) => {
    const result = await api.post<any>(`/procurement/purchase-orders/${poId}/${path}`, {
      body: body ?? undefined,
      query: versionQuery,
    });
    refresh();
    return result;
  };

  const saveLine = async (payload: any, lineId?: string) => {
    if (lineId) {
      await api.patch(`/procurement/purchase-orders/${poId}/lines/${lineId}`, { body: payload, query: versionQuery });
    } else {
      await api.post(`/procurement/purchase-orders/${poId}/lines`, { body: payload, query: versionQuery });
    }
    refresh();
    toast.success(lineId ? "Line updated" : "Line added");
    setLineSheet(null);
  };

  const deleteLine = async (lineId: string) => {
    await api.delete(`/procurement/purchase-orders/${poId}/lines/${lineId}`, { query: versionQuery });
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
      cell: ({ row }) => {
        const product = lookups.maps.product.get(row.original.product_id);
        return (
          <div className="min-w-[10rem]">
            <p className="font-medium text-[var(--ink)]">{product?.name ?? "Product"}</p>
            <p className="mono text-[0.7rem] text-[var(--muted)]">{product?.code ?? row.original.product_id.slice(0, 8)}</p>
          </div>
        );
      },
    },
    { header: "Ordered", id: "qty", cell: ({ row }) => <QtyText value={row.original.ordered_quantity} unit={row.original.unit_code_snapshot} /> },
    {
      header: "Received / remaining",
      id: "recv",
      cell: ({ row }) => (
        <div>
          <p className="tabular text-[0.84rem] font-medium text-[var(--ink)]">{fmtDecimal(row.original.received_quantity_kg, 0)} kg received</p>
          <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">{fmtDecimal(row.original.remaining_receivable_quantity_kg, 0)} kg remaining</p>
        </div>
      ),
    },
    {
      header: "Unit price",
      id: "price",
      cell: ({ row }) => (
        <div>
          <MoneyText value={row.original.unit_price} currency={po.currency} />
          <p className="text-[0.7rem] text-[var(--muted)]">per {fmtDecimal(row.original.price_basis_quantity, 0)} {row.original.price_basis_unit_code_snapshot}</p>
        </div>
      ),
    },
    { header: "Amount", accessorKey: "line_amount", cell: ({ row }) => <MoneyText value={row.original.line_amount} currency={po.currency} bold /> },
    {
      header: "Delivery",
      accessorKey: "expected_delivery_date",
      cell: ({ row }) => <span className="whitespace-nowrap text-[0.8rem] text-[var(--ink-soft)]">{fmtDate(row.original.expected_delivery_date)}</span>,
    },
    ...(editable
      ? [
          {
            header: "",
            id: "actions",
            cell: ({ row }: any) => (
              <div className="flex justify-end gap-1">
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
                <PODLineDeleteButton onConfirm={() => deleteLine(row.original.id)} />
              </div>
            ),
          },
        ]
      : []),
  ];

  const dialogs: Record<string, { title: string; description: string; confirm: string; requireReason: boolean; tone?: "primary" | "danger"; run: (reason: string) => Promise<unknown> }> = {
    submit: {
      title: "Submit purchase order for approval?",
      description: `${po.order_number} will lock for editing and enter the approval queue.`,
      confirm: "Submit for approval",
      requireReason: false,
      run: () => act("submit"),
    },
    approve: {
      title: "Approve purchase order?",
      description: `Approval authorises ${po.order_number} commercially. It must then be issued to the supplier before gate entries can reference it.`,
      confirm: "Approve order",
      requireReason: false,
      run: () => act("approve"),
    },
    issue: {
      title: "Issue purchase order to supplier?",
      description: `${po.order_number} becomes an active commitment. Gate entries and receipts can now draw down its lines.`,
      confirm: "Issue order",
      requireReason: false,
      run: () => act("issue"),
    },
    cancel: {
      title: "Cancel purchase order",
      description: "Cancellation is final and recorded in the audit trail.",
      confirm: "Cancel order",
      requireReason: true,
      tone: "danger",
      run: (reason) => act("cancel", { reason }),
    },
  };
  const active = dialog ? dialogs[dialog] : null;

  return (
    <div>
      <PageHeader
        backTo="/procurement/purchase-orders"
        backLabel="All purchase orders"
        eyebrow={po.order_number}
        title={
          <span className="flex flex-wrap items-center gap-3">
            {lookups.maps.party.get(po.supplier_party_id)?.display_name ?? "Purchase order"}
            <StatusBadge status={po.status} />
          </span>
        }
        description={`Ordered ${fmtDate(po.order_date)} · ${po.currency} · ${po.contract_id ? `against contract ${lookups.maps.contract.get(po.contract_id)?.contract_number ?? po.contract_id.slice(0, 8)}` : "direct purchase"}`}
        actions={
          <>
            {isDraft && can("procurement:purchase_orders.submit") ? (
              <Button variant="primary" leftIcon={<Send className="size-4" />} onClick={() => setDialog("submit")}>
                Submit
              </Button>
            ) : null}
            {po.status === "pending_approval" && can("procurement:purchase_orders.approve") ? (
              <Button variant="primary" leftIcon={<CheckCircle2 className="size-4" />} onClick={() => setDialog("approve")}>
                Approve
              </Button>
            ) : null}
            {po.status === "approved" && can("procurement:purchase_orders.issue") ? (
              <Button variant="primary" leftIcon={<Truck className="size-4" />} onClick={() => setDialog("issue")}>
                Issue to supplier
              </Button>
            ) : null}
            {["draft", "pending_approval", "approved"].includes(po.status) && can("procurement:purchase_orders.cancel") ? (
              <Button variant="ghost" leftIcon={<Ban className="size-4" />} onClick={() => setDialog("cancel")}>
                Cancel
              </Button>
            ) : null}
          </>
        }
      />

      {po.status === "cancelled" && po.cancel_reason ? (
        <InlineNote tone="amber" className="mb-4">
          <span className="font-semibold">Cancelled {fmtDateTime(po.cancelled_at)}</span> — {po.cancel_reason}
        </InlineNote>
      ) : null}
      {po.status === "issued" ? (
        <InlineNote tone="pine" className="mb-4" icon={<Truck className="size-4" />}>
          This order is issued and accepting deliveries. Gate entries can reference its lines and remaining receivable quantities update as receipts are posted.
        </InlineNote>
      ) : null}

      <div className="mb-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SpotlightCard className="p-4 sm:p-5">
          <SectionLabel>Order value</SectionLabel>
          <p className="mt-2 font-display-clean text-[1.8rem] font-semibold leading-none text-[var(--ink)]">
            <MoneyText value={po.total_amount} currency={po.currency} />
          </p>
          <p className="mt-2 text-[0.76rem] text-[var(--muted)]">{lines.length} line{lines.length === 1 ? "" : "s"} in {po.currency}</p>
        </SpotlightCard>
        <SpotlightCard className="p-4 sm:p-5">
          <SectionLabel>Expected delivery</SectionLabel>
          <p className="mt-2 font-display-clean text-[1.4rem] font-semibold leading-tight text-[var(--ink)]">{fmtDate(po.expected_delivery_date)}</p>
          <p className="mt-2 text-[0.76rem] text-[var(--muted)]">
            {po.delivery_window_start_date || po.delivery_window_end_date
              ? `Window ${fmtDate(po.delivery_window_start_date)} → ${fmtDate(po.delivery_window_end_date)}`
              : "No delivery window set"}
          </p>
        </SpotlightCard>
        <SpotlightCard className="p-4 sm:p-5">
          <SectionLabel>Record version</SectionLabel>
          <p className="mt-2 mono text-[1.05rem] font-semibold text-[var(--ink)]">v{po.version}</p>
          <p className="mt-2 text-[0.76rem] leading-snug text-[var(--muted)]">
            Created {fmtDateTime(po.created_at)}
            <br />
            Updated {fmtDateTime(po.updated_at)}
          </p>
        </SpotlightCard>
        <SpotlightCard className="p-4 sm:p-5">
          <SectionLabel>Supplier</SectionLabel>
          <p className="mt-2 text-[1rem] font-semibold leading-snug text-[var(--ink)]">
            <PartyLabel partyId={po.supplier_party_id} lookups={lookups} />
          </p>
          <p className="mt-1 text-[0.76rem] text-[var(--muted)]">
            <BranchLabel branchId={po.branch_id} lookups={lookups} />
          </p>
        </SpotlightCard>
      </div>

      <Tabs
        value={tab}
        onValueChange={setTab}
        tabs={[
          { value: "lines", label: "Lines", count: lines.length },
          { value: "terms", label: "Terms & record" },
        ]}
      >
        <TabPanel value="lines">
          <DataTable
            data={lines}
            columns={lineColumns}
            getRowId={(row) => row.id}
            searchable={false}
            emptyTitle="No lines yet"
            emptyDescription="Add at least one product line to price this purchase order."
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
                <span className="text-[0.76rem] text-[var(--muted)]">Lines are editable only while the order is a draft</span>
              )
            }
          />
        </TabPanel>
        <TabPanel value="terms">
          <div className="grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
            <Card className="p-5">
              <SectionLabel>Commercial terms</SectionLabel>
              <div className="mt-4 space-y-4">
                {[
                  ["Payment terms", po.payment_terms],
                  ["Delivery terms", po.delivery_terms],
                  ["Commercial terms", po.commercial_terms],
                  ["Notes", po.notes],
                ].map(([label, value]) => (
                  <div key={label as string}>
                    <p className="text-[0.68rem] font-bold uppercase tracking-[0.13em] text-[var(--muted)]">{label}</p>
                    <p className="mt-1 whitespace-pre-wrap text-[0.88rem] leading-relaxed text-[var(--ink-soft)]">{value || "Not recorded"}</p>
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
                  { label: "Order number", value: <span className="mono">{po.order_number}</span> },
                  { label: "Contract", value: po.contract_id ? <span className="mono">{po.contract_id}</span> : "Direct purchase" },
                  { label: "External reference", value: po.external_ref || "—" },
                  { label: "Submitted", value: po.submitted_at ? fmtDateTime(po.submitted_at) : "Not yet" },
                  { label: "Approved", value: po.approved_at ? fmtDateTime(po.approved_at) : "Not yet" },
                  { label: "Created", value: `${fmtDateTime(po.created_at)} · ${po.created_by_id.slice(0, 8)}` },
                  { label: "Last updated", value: `${fmtDateTime(po.updated_at)} · ${po.updated_by_id.slice(0, 8)}` },
                ]}
              />
            </Card>
          </div>
        </TabPanel>
      </Tabs>

      {lineSheet ? (
        <POLineSheet
          open
          onOpenChange={(next) => !next && setLineSheet(null)}
          initial={lineSheet.mode === "edit" ? lineSheet.line : undefined}
          contractId={po.contract_id}
          currency={po.currency}
          onSubmit={(payload) => saveLine(payload, lineSheet.mode === "edit" ? lineSheet.line.id : undefined)}
        />
      ) : null}

      {active ? (
        <ActionDialog
          open={!!dialog}
          onOpenChange={(next) => !next && setDialog(null)}
          title={active.title}
          description={active.description}
          confirmLabel={active.confirm}
          tone={active.tone}
          requireReason={active.requireReason}
          onConfirm={active.run}
        />
      ) : null}
    </div>
  );
}

function PODLineDeleteButton({ onConfirm }: { onConfirm: () => Promise<void> }) {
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
        description="The product line will be removed from the draft order."
        confirmLabel="Remove line"
        tone="danger"
        onConfirm={onConfirm}
      />
    </>
  );
}

const lineSchema = z.object({
  product_id: z.string().min(1, "Select a product"),
  ordered_quantity: z.string().regex(/^\d+(\.\d+)?$/, "Enter a positive quantity"),
  unit_id: z.string().min(1, "Select a unit"),
  price_basis_quantity: z.string().regex(/^\d+(\.\d+)?$/, "Enter a positive quantity"),
  price_basis_unit_id: z.string().min(1, "Select a price-basis unit"),
  unit_price: z.string().regex(/^\d+(\.\d+)?$/, "Enter a positive price"),
  expected_delivery_date: z.string().optional(),
  commercial_terms: z.string().optional(),
});
type POLineValues = z.infer<typeof lineSchema>;

function POLineSheet({
  open,
  onOpenChange,
  initial,
  currency,
  onSubmit,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  initial?: any;
  contractId?: string | null;
  currency: string;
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
  } = useForm<POLineValues>({
    resolver: zodResolver(lineSchema),
    defaultValues: initial
      ? {
          product_id: initial.product_id,
          ordered_quantity: String(initial.ordered_quantity),
          unit_id: initial.unit_id,
          price_basis_quantity: String(initial.price_basis_quantity),
          price_basis_unit_id: initial.price_basis_unit_id,
          unit_price: String(initial.unit_price),
          expected_delivery_date: initial.expected_delivery_date ?? "",
          commercial_terms: initial.commercial_terms ?? "",
        }
      : {
          product_id: "",
          ordered_quantity: "",
          unit_id: "",
          price_basis_quantity: "1",
          price_basis_unit_id: "",
          unit_price: "",
          expected_delivery_date: "",
          commercial_terms: "",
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
      await onSubmit({
        product_id: values.product_id,
        ordered_quantity: values.ordered_quantity,
        unit_id: values.unit_id,
        price_basis_quantity: values.price_basis_quantity,
        price_basis_unit_id: values.price_basis_unit_id,
        unit_price: values.unit_price,
        expected_delivery_date: values.expected_delivery_date || null,
        commercial_terms: values.commercial_terms || null,
      });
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
      title={initial ? "Edit order line" : "Add order line"}
      description={`Priced in ${currency}. Ordered quantity is captured in the chosen unit and converted to kg for fulfillment tracking.`}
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
          <Field label="Ordered quantity" required error={errors.ordered_quantity?.message}>
            <Input type="number" step="any" min="0" placeholder="e.g. 800" {...register("ordered_quantity")} />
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
          <Field label={`Unit price (${currency})`} required error={errors.unit_price?.message}>
            <Input type="number" step="any" min="0" {...register("unit_price")} />
          </Field>
        </FormGrid>
        <Field label="Expected delivery date for this line">
          <Input type="date" {...register("expected_delivery_date")} />
        </Field>
        <Field label="Line commercial terms">
          <Textarea rows={2} {...register("commercial_terms")} />
        </Field>
        <button type="submit" className="hidden" aria-hidden tabIndex={-1} />
      </form>
    </Sheet>
  );
}
