import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  ArrowRight,
  Ban,
  DoorOpen,
  FilePenLine,
  LogOut,
  Plus,
  Save,
  Scale,
  Ticket as TicketIcon,
  TriangleAlert,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { z } from "zod";

import { BranchLabel, IdChip, PartyLabel, ProductLabel, StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormError, FormGrid, FormSection, Input, Select, Textarea } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { useBranch, usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { fmtDateTime, fmtDecimal, fmtRelative, nowLocalInput, localInputToIso } from "@/lib/format";
import { useLookups } from "@/lib/hooks";
import { STATUS_OPTIONS } from "@/lib/status";

const gateSchema = z.object({
  branch_id: z.string().min(1, "Select a branch"),
  vehicle_registration: z.string().trim().min(3, "Enter the vehicle registration"),
  vehicle_type: z.string().optional(),
  trailer_registration: z.string().optional(),
  transporter_party_id: z.string().optional(),
  supplier_party_id: z.string().optional(),
  contract_id: z.string().optional(),
  purchase_order_id: z.string().optional(),
  purchase_order_line_id: z.string().optional(),
  expected_product_id: z.string().optional(),
  entry_purpose: z.string().optional(),
  remarks: z.string().optional(),
});
type GateValues = z.infer<typeof gateSchema>;

type Scope = "active" | "incomplete" | "all";

export function GatePage() {
  const { branchId } = useBranch();
  const { can } = usePermissions();
  const lookups = useLookups();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [scope, setScope] = useState<Scope>("active");
  const [open, setOpen] = useState(params.get("new") === "1");

  useEffect(() => {
    if (params.get("new") === "1") {
      setOpen(true);
      params.delete("new");
      setParams(params, { replace: true });
    }
  }, [params, setParams]);

  const entries = useQuery({
    queryKey: ["gate-entries", scope, branchId],
    queryFn: () =>
      scope === "incomplete"
        ? api.get<any[]>("/procurement/gate-entries/incomplete", { query: { branch_id: branchId ?? undefined, limit: 200 } })
        : api.get<any[]>("/procurement/gate-entries", {
            query: {
              branch_id: branchId ?? undefined,
              limit: 200,
              statuses: scope === "active" ? ["registered", "weighing", "weighment_completed"] : undefined,
            },
          }),
    enabled: can("procurement:gate_entries.read"),
  });

  const all = entries.data ?? [];
  const counts = useMemo(() => {
    const active = all.filter((g) => ["registered", "weighing", "weighment_completed"].includes(g.status));
    return {
      inside: scope === "active" ? all.length : active.length,
      weighing: all.filter((g) => g.status === "weighing").length,
      weighed: all.filter((g) => g.status === "weighment_completed").length,
    };
  }, [all, scope]);

  const columns = useMemo<ColumnDef<any>[]>(
    () => [
      {
        header: "Gate entry",
        accessorKey: "gate_entry_number",
        cell: ({ row }) => (
          <div>
            <p className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{row.original.gate_entry_number}</p>
            <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">Arrived {fmtRelative(row.original.arrival_at)}</p>
          </div>
        ),
      },
      {
        header: "Vehicle",
        accessorKey: "vehicle_registration_display",
        cell: ({ row }) => (
          <div>
            <p className="font-semibold tracking-wide text-[var(--ink)]">{row.original.vehicle_registration_display}</p>
            <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">
              {[row.original.vehicle_type, row.original.trailer_registration].filter(Boolean).join(" · ") || "No vehicle type"}
            </p>
          </div>
        ),
      },
      {
        header: "Supplier / transporter",
        id: "parties",
        cell: ({ row }) => (
          <div className="space-y-0.5 text-[0.8rem]">
            <p><PartyLabel partyId={row.original.supplier_party_id} lookups={lookups} /></p>
            <p className="text-[0.72rem] text-[var(--muted)]">
              {row.original.transporter_party_id ? <PartyLabel partyId={row.original.transporter_party_id} lookups={lookups} /> : "Own transport"}
            </p>
          </div>
        ),
      },
      {
        header: "Source",
        id: "source",
        cell: ({ row }) => (
          <div className="space-y-0.5 text-[0.78rem]">
            {row.original.purchase_order_id ? (
              <p className="mono text-[var(--info)]">PO {lookups.maps.purchaseOrder.get(row.original.purchase_order_id)?.order_number ?? row.original.purchase_order_id.slice(0, 8)}</p>
            ) : row.original.contract_id ? (
              <p className="mono text-[var(--info)]">{lookups.maps.contract.get(row.original.contract_id)?.contract_number ?? row.original.contract_id.slice(0, 8)}</p>
            ) : (
              <p className="text-[var(--muted)]">Spot purchase</p>
            )}
            {row.original.expected_product_id ? (
              <p className="text-[0.72rem] text-[var(--muted)]">{lookups.maps.product.get(row.original.expected_product_id)?.name ?? "Product"}</p>
            ) : null}
          </div>
        ),
      },
      {
        header: "Arrival",
        accessorKey: "arrival_at",
        cell: ({ row }) => <span className="whitespace-nowrap text-[0.8rem] text-[var(--ink-soft)]">{fmtDateTime(row.original.arrival_at)}</span>,
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      { header: "", id: "open", cell: () => <ArrowRight className="size-4 text-[var(--muted)]" /> },
    ],
    [lookups],
  );

  return (
    <div>
      <PageHeader
        eyebrow="Procure to pay"
        title="Gate entry"
        description="Register every vehicle that arrives at the mill, link it to its commercial source and follow it through weighing to departure."
        icon={DoorOpen}
        actions={
          can("procurement:gate_entries.register") ? (
            <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => setOpen(true)}>
              Register gate entry
            </Button>
          ) : null
        }
      />

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-1">
          {(
            [
              { key: "active", label: "On site" },
              { key: "incomplete", label: "Incomplete visits" },
              { key: "all", label: "All entries" },
            ] as const
          ).map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => setScope(item.key)}
              className={cn(
                "rounded-xl px-3.5 py-1.5 text-[0.8rem] font-semibold transition-colors",
                scope === item.key
                  ? "bg-[var(--primary)] text-[var(--primary-ink)] shadow-[0_8px_18px_-10px_color-mix(in_srgb,var(--primary)_80%,transparent)]"
                  : "text-[var(--muted)] hover:text-[var(--ink)]",
              )}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[0.76rem] text-[var(--muted)]">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--panel)] px-3 py-1.5">
            <span className="size-1.5 rounded-full bg-[var(--amber)]" /> {counts.inside} on site
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--panel)] px-3 py-1.5">
            <span className="size-1.5 rounded-full bg-[var(--info)]" /> {counts.weighing} weighing
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--panel)] px-3 py-1.5">
            <span className="size-1.5 rounded-full bg-[var(--pine)]" /> {counts.weighed} weighed
          </span>
        </div>
      </div>

      {scope === "incomplete" && all.length > 0 ? (
        <InlineNote tone="amber" className="mb-4" icon={<TriangleAlert className="size-4" />}>
          These vehicles are still on site without a completed journey. Weigh, finalize or depart them before the yard closes.
        </InlineNote>
      ) : null}

      <DataTable
        data={all}
        columns={columns}
        loading={entries.isLoading}
        error={entries.error}
        onRetry={() => void entries.refetch()}
        onRowClick={(row) => navigate(`/procurement/gate/${row.id}`)}
        getRowId={(row) => row.id}
        emptyTitle={scope === "incomplete" ? "No incomplete visits" : "No gate entries"}
        emptyDescription={
          scope === "incomplete"
            ? "Every vehicle that arrived has a completed journey."
            : "Register the first arriving vehicle to start the weighment journey."
        }
        emptyAction={
          scope !== "incomplete" && can("procurement:gate_entries.register") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setOpen(true)}>
              Register gate entry
            </Button>
          ) : undefined
        }
      />

      {open ? <GateFormSheet onClose={() => setOpen(false)} /> : null}
    </div>
  );
}

/* ------------------------------ Register sheet ----------------------------- */

function GateFormSheet({ onClose }: { onClose: () => void }) {
  const { branchId } = useBranch();
  const lookups = useLookups();
  const navigate = useNavigate();
  const {
    register,
    handleSubmit,
    watch,
    reset,
    formState: { errors },
  } = useForm<GateValues>({
    resolver: zodResolver(gateSchema),
    defaultValues: {
      branch_id: branchId ?? "",
      vehicle_registration: "",
      vehicle_type: "",
      trailer_registration: "",
      transporter_party_id: "",
      supplier_party_id: "",
      contract_id: "",
      purchase_order_id: "",
      purchase_order_line_id: "",
      expected_product_id: "",
      entry_purpose: "",
      remarks: "",
    },
  });

  useEffect(() => {
    reset((prev) => ({ ...prev, branch_id: prev.branch_id || branchId || "" }));
  }, [branchId, reset]);

  const selectedBranch = watch("branch_id");
  const supplierId = watch("supplier_party_id");
  const poId = watch("purchase_order_id");
  const contractId = watch("contract_id");

  const poDetail = useQuery({
    queryKey: ["po-lines-for-gate", poId],
    queryFn: () => api.get<{ purchase_order: any; lines: any[] }>(`/procurement/purchase-orders/${poId}`),
    enabled: !!poId,
  });

  const eligiblePOs = lookups.purchaseOrders.filter(
    (po) =>
      ["approved", "issued"].includes(po.status) &&
      (!selectedBranch || po.branch_id === selectedBranch) &&
      (!supplierId || po.supplier_party_id === supplierId),
  );
  const eligibleContracts = lookups.contracts.filter(
    (c) => c.status === "approved" && (!selectedBranch || c.branch_id === selectedBranch) && (!supplierId || c.supplier_party_id === supplierId),
  );

  const create = useMutation({
    mutationFn: (values: GateValues) => {
      const payload: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(values)) {
        if (k === "expected_product_variant_id") continue;
        if (typeof v === "string") payload[k] = v.trim() === "" ? null : v.trim();
        else payload[k] = v;
      }
      return api.post<any>("/procurement/gate-entries", { body: payload });
    },
    onSuccess: (created) => {
      toast.success("Gate entry registered", { description: `${created.gate_entry_number} · ${created.vehicle_registration_display}` });
      onClose();
      navigate(`/procurement/gate/${created.id}`);
    },
  });

  const onSubmit = handleSubmit((values) => create.mutateAsync(values).catch(() => undefined));

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title="Register a gate entry"
      description="Capture the vehicle and, where applicable, link the visit to its contract, purchase order or expected product."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={create.isPending} leftIcon={<Save className="size-4" />} onClick={() => void onSubmit()}>
            Register arrival
          </Button>
        </>
      }
    >
      <form onSubmit={onSubmit} className="space-y-6" noValidate>
        {create.error ? <FormError message={errorMessage(create.error)} /> : null}
        <FormSection title="Vehicle">
          <FormGrid cols={2}>
            <Field label="Vehicle registration" required error={errors.vehicle_registration?.message}>
              <Input placeholder="e.g. LES-7842" autoCapitalize="characters" spellCheck={false} {...register("vehicle_registration")} />
            </Field>
            <Field label="Vehicle type">
              <Input placeholder="Truck, tractor trolley, container…" {...register("vehicle_type")} />
            </Field>
            <Field label="Trailer registration">
              <Input placeholder="Optional trailer / dumper plate" {...register("trailer_registration")} />
            </Field>
            <Field label="Branch" required error={errors.branch_id?.message}>
              <Select {...register("branch_id")}>
                <option value="">Select branch…</option>
                {lookups.branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.code} · {b.name}
                  </option>
                ))}
              </Select>
            </Field>
          </FormGrid>
        </FormSection>

        <FormSection title="Parties">
          <FormGrid cols={2}>
            <Field label="Supplier party">
              <Select {...register("supplier_party_id")}>
                <option value="">Not linked / spot purchase</option>
                {lookups.parties.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.display_name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Transporter party">
              <Select {...register("transporter_party_id")}>
                <option value="">Own transport</option>
                {lookups.parties.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.display_name}
                  </option>
                ))}
              </Select>
            </Field>
          </FormGrid>
        </FormSection>

        <FormSection title="Commercial source" description="Linking a source lets receiving and reconciliation inherit the agreed price and quality basis.">
          <FormGrid cols={2}>
            <Field label="Contract">
              <Select {...register("contract_id")} disabled={!!poId}>
                <option value="">No contract</option>
                {eligibleContracts.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.contract_number} · {c.currency}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Purchase order">
              <Select {...register("purchase_order_id")}>
                <option value="">No purchase order</option>
                {eligiblePOs.map((po) => (
                  <option key={po.id} value={po.id}>
                    {po.order_number} · {po.currency}
                  </option>
                ))}
              </Select>
            </Field>
            {poId ? (
              <Field label="Purchase order line" className="sm:col-span-2">
                <Select {...register("purchase_order_line_id")}>
                  <option value="">Select line…</option>
                  {poDetail.data?.lines?.map((line) => (
                    <option key={line.id} value={line.id}>
                      #{line.line_number} · {lookups.maps.product.get(line.product_id)?.name ?? line.product_id.slice(0, 8)} · {fmtDecimal(line.remaining_receivable_quantity_kg, 0)} kg remaining
                    </option>
                  ))}
                </Select>
              </Field>
            ) : null}
            <Field label="Expected product">
              <Select {...register("expected_product_id")}>
                <option value="">Not specified</option>
                {lookups.products.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.code})
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Entry purpose">
              <Input placeholder="Paddy procurement, by-product, service visit…" {...register("entry_purpose")} />
            </Field>
          </FormGrid>
        </FormSection>

        <Field label="Gate remarks">
          <Textarea rows={2} placeholder="Driver name, seal number, anything the weighbridge operator should know…" {...register("remarks")} />
        </Field>
        <button type="submit" className="hidden" aria-hidden tabIndex={-1} />
      </form>
    </Sheet>
  );
}

// silence unused helper import warning if tree-shaking differs
void localInputToIso;

/* ========================================================================== */
/*  Detail                                                                     */
/* ========================================================================== */

export function GateDetailPage() {
  const { gateEntryId = "" } = useParams();
  const lookups = useLookups();
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [editOpen, setEditOpen] = useState(false);
  const [dialog, setDialog] = useState<null | "depart" | "cancel">(null);
  const [ticketSheet, setTicketSheet] = useState(false);

  const detail = useQuery({
    queryKey: ["gate-entry", gateEntryId],
    queryFn: () => api.get<any>(`/procurement/gate-entries/${gateEntryId}/detail`),
    enabled: !!gateEntryId && can("procurement:gate_entries.read"),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["gate-entry", gateEntryId] });
    void queryClient.invalidateQueries({ queryKey: ["gate-entries"] });
  };

  if (detail.isLoading) return <div className="panel h-72 animate-pulse" />;
  if (detail.error || !detail.data) {
    return (
      <div>
        <PageHeader title="Gate entry" backTo="/procurement/gate" backLabel="Gate entry" />
        <ProblemAlert error={detail.error ?? new Error("Gate entry not found")} onRetry={() => void detail.refetch()} />
      </div>
    );
  }

  const { gate_entry: gate, ticket, measurements = [] } = detail.data as { gate_entry: any; ticket?: any | null; measurements?: any[] };

  const depart = async () => {
    await api.post(`/procurement/gate-entries/${gateEntryId}/depart`, { query: { expected_version: gate.version } });
    refresh();
    toast.success("Vehicle departed", { description: `${gate.vehicle_registration_display} has left the mill.` });
  };
  const cancel = async (reason: string) => {
    await api.post(`/procurement/gate-entries/${gateEntryId}/cancel`, {
      query: { expected_version: gate.version },
      body: { reason },
    });
    refresh();
    toast.success("Gate entry cancelled");
  };

  const steps = [
    { key: "registered", label: "Arrival registered", at: gate.arrival_at },
    { key: "weighing", label: "On weight bridge", at: ticket?.created_at ?? ticket?.updated_at },
    { key: "weighment_completed", label: "Weighment completed", at: ticket?.finalized_at },
    { key: "departed", label: "Departed mill", at: gate.departure_at },
  ];
  const order = ["registered", "weighing", "weighment_completed", "departed"];
  const currentIndex = order.indexOf(gate.status);
  const stageIndex = gate.status === "cancelled" ? -1 : currentIndex;

  return (
    <div>
      <PageHeader
        backTo="/procurement/gate"
        backLabel="Gate entry"
        eyebrow={gate.gate_entry_number}
        title={
          <span className="flex flex-wrap items-center gap-3">
            {gate.vehicle_registration_display}
            <StatusBadge status={gate.status} />
          </span>
        }
        description={`Arrived ${fmtDateTime(gate.arrival_at)} · ${[gate.vehicle_type, gate.trailer_registration].filter(Boolean).join(" · ") || "Vehicle type not recorded"}`}
        actions={
          <>
            {["registered", "weighing", "weighment_completed"].includes(gate.status) && can("procurement:gate_entries.register") ? (
              <Button variant="secondary" leftIcon={<FilePenLine className="size-4" />} onClick={() => setEditOpen(true)}>
                Edit details
              </Button>
            ) : null}
            {!ticket && !["departed", "cancelled"].includes(gate.status) && can("procurement:weighbridge_tickets.create") ? (
              <Button variant="primary" leftIcon={<TicketIcon className="size-4" />} onClick={() => setTicketSheet(true)}>
                Open weighbridge ticket
              </Button>
            ) : null}
            {ticket && ticket.status !== "voided" ? (
              <Link to={`/procurement/weighbridge?ticket=${ticket.id}`}>
                <Button variant="secondary" leftIcon={<Scale className="size-4" />}>
                  View ticket {ticket.ticket_number}
                </Button>
              </Link>
            ) : null}
            {["weighment_completed"].includes(gate.status) && can("procurement:gate_entries.depart") ? (
              <Button variant="primary" leftIcon={<LogOut className="size-4" />} onClick={() => setDialog("depart")}>
                Record departure
              </Button>
            ) : null}
            {!["departed", "cancelled"].includes(gate.status) && can("procurement:gate_entries.register") ? (
              <Button variant="ghost" leftIcon={<Ban className="size-4" />} onClick={() => setDialog("cancel")}>
                Cancel visit
              </Button>
            ) : null}
          </>
        }
      />

      {gate.status === "cancelled" && gate.cancel_reason ? (
        <InlineNote tone="amber" className="mb-4">
          <span className="font-semibold">Cancelled {fmtDateTime(gate.cancelled_at)}</span> — {gate.cancel_reason}
        </InlineNote>
      ) : null}

      <SpotlightCard className="mb-5 p-5 sm:p-6">
        <SectionLabel>Visit journey</SectionLabel>
        <div className="mt-5 grid gap-4 sm:grid-cols-4">
          {steps.map((step, index) => {
            const done = stageIndex >= index && gate.status !== "cancelled";
            const active = stageIndex === index && gate.status !== "cancelled";
            return (
              <div key={step.key} className="relative">
                <div className="flex items-center gap-2.5">
                  <span
                    className={cn(
                      "flex size-8 shrink-0 items-center justify-center rounded-full border-2 text-[0.72rem] font-bold transition-colors",
                      done
                        ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-ink)]"
                        : "border-[var(--line-strong)] bg-[var(--panel)] text-[var(--muted)]",
                      active && "ring-4 ring-[color-mix(in_srgb,var(--primary)_18%,transparent)]",
                    )}
                  >
                    {index + 1}
                  </span>
                  {index < steps.length - 1 ? (
                    <span className={cn("hidden h-0.5 flex-1 rounded-full sm:block", done ? "bg-[var(--primary)]" : "bg-[var(--line)]")} />
                  ) : null}
                </div>
                <p className={cn("mt-2.5 text-[0.84rem] font-semibold", done ? "text-[var(--ink)]" : "text-[var(--muted)]")}>{step.label}</p>
                <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">
                  {done && step.at ? fmtDateTime(step.at) : index === 0 ? "Recorded" : "Pending"}
                </p>
              </div>
            );
          })}
        </div>
      </SpotlightCard>

      <div className="grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
        <Card className="p-5 sm:p-6">
          <SectionLabel>Vehicle & visit</SectionLabel>
          <KeyValue
            className="mt-4"
            columns={2}
            items={[
              { label: "Gate entry number", value: <span className="mono">{gate.gate_entry_number}</span> },
              { label: "Branch", value: <BranchLabel branchId={gate.branch_id} lookups={lookups} /> },
              { label: "Vehicle", value: gate.vehicle_registration_display },
              { label: "Trailer", value: gate.trailer_registration || "—" },
              { label: "Entry purpose", value: gate.entry_purpose || "—" },
              { label: "Version", value: <span className="mono">v{gate.version}</span> },
              { label: "Arrival", value: fmtDateTime(gate.arrival_at) },
              { label: "Departure", value: gate.departure_at ? fmtDateTime(gate.departure_at) : "Still on site" },
            ]}
          />
          {gate.remarks ? (
            <div className="mt-5 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
              <p className="text-[0.66rem] font-bold uppercase tracking-[0.13em] text-[var(--muted)]">Gate remarks</p>
              <p className="mt-1.5 whitespace-pre-wrap text-[0.86rem] leading-relaxed text-[var(--ink-soft)]">{gate.remarks}</p>
            </div>
          ) : null}
        </Card>

        <div className="space-y-4">
          <Card className="p-5 sm:p-6">
            <SectionLabel>Commercial linkage</SectionLabel>
            <KeyValue
              className="mt-4"
              columns={2}
              items={[
                { label: "Supplier", value: <PartyLabel partyId={gate.supplier_party_id} lookups={lookups} /> },
                { label: "Transporter", value: <PartyLabel partyId={gate.transporter_party_id} lookups={lookups} /> },
                {
                  label: "Contract",
                  value: gate.contract_id ? (
                    <Link to={`/procurement/contracts/${gate.contract_id}`} className="mono text-[var(--primary)] hover:underline">
                      {lookups.maps.contract.get(gate.contract_id)?.contract_number ?? gate.contract_id.slice(0, 8)}
                    </Link>
                  ) : (
                    "—"
                  ),
                },
                {
                  label: "Purchase order",
                  value: gate.purchase_order_id ? (
                    <Link to={`/procurement/purchase-orders/${gate.purchase_order_id}`} className="mono text-[var(--primary)] hover:underline">
                      {lookups.maps.purchaseOrder.get(gate.purchase_order_id)?.order_number ?? gate.purchase_order_id.slice(0, 8)}
                    </Link>
                  ) : (
                    "—"
                  ),
                },
                { label: "Expected product", value: <ProductLabel productId={gate.expected_product_id} lookups={lookups} /> },
                { label: "PO line", value: <IdChip id={gate.purchase_order_line_id} /> },
              ]}
            />
          </Card>

          <Card className="p-5 sm:p-6">
            <div className="flex items-center justify-between">
              <SectionLabel>Weighbridge ticket</SectionLabel>
              {ticket ? <StatusPill status={ticket.status} /> : null}
            </div>
            {ticket ? (
              <div className="mt-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="mono text-[0.92rem] font-semibold text-[var(--ink)]">{ticket.ticket_number}</p>
                  <Link to={`/procurement/weighbridge?ticket=${ticket.id}`} className="inline-flex items-center gap-1 text-[0.78rem] font-semibold text-[var(--primary)] hover:underline">
                    Open ticket <ArrowRight className="size-3.5" />
                  </Link>
                </div>
                <div className="grid grid-cols-3 gap-2">
                  {[
                    { label: "Gross", value: ticket.loaded_weight_canonical },
                    { label: "Tare", value: ticket.empty_weight_canonical },
                    { label: "Net load", value: ticket.net_load_weight },
                  ].map((item) => (
                    <div key={item.label} className="rounded-xl bg-[var(--surface)] px-3 py-2.5">
                      <p className="text-[0.62rem] font-bold uppercase tracking-[0.12em] text-[var(--muted)]">{item.label}</p>
                      <p className="tabular mt-1 text-[0.9rem] font-semibold text-[var(--ink)]">
                        {item.value ? `${fmtDecimal(item.value, 3)} ${item.label === "Net load" ? ticket.net_load_unit_code ?? "kg" : "g"}` : "—"}
                      </p>
                    </div>
                  ))}
                </div>
                {measurements.length > 0 ? (
                  <ul className="space-y-1.5">
                    {measurements.map((m) => (
                      <li key={m.id} className="flex items-center justify-between rounded-xl border border-[var(--line)] px-3 py-2 text-[0.78rem]">
                        <span className="font-semibold text-[var(--ink-soft)]">{m.measurement_role} · {fmtDecimal(m.weight_value, 3)} {m.unit_code_snapshot}</span>
                        <span className="text-[var(--muted)]">{fmtDateTime(m.measured_at)}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-[0.8rem] text-[var(--muted)]">No measurements recorded yet.</p>
                )}
              </div>
            ) : (
              <div className="mt-4 rounded-2xl border border-dashed border-[var(--line-strong)] p-4 text-center">
                <Scale className="mx-auto size-5 text-[var(--muted)]" />
                <p className="mt-2 text-[0.84rem] font-semibold text-[var(--ink)]">No ticket raised for this visit</p>
                <p className="mt-1 text-[0.78rem] leading-relaxed text-[var(--muted)]">
                  Open a weighbridge ticket to start capturing loaded and empty weights.
                </p>
                {can("procurement:weighbridge_tickets.create") && !["departed", "cancelled"].includes(gate.status) ? (
                  <Button size="sm" variant="primary" className="mt-3" leftIcon={<TicketIcon className="size-3.5" />} onClick={() => setTicketSheet(true)}>
                    Open ticket
                  </Button>
                ) : null}
              </div>
            )}
          </Card>
        </div>
      </div>

      {editOpen ? (
        <GateEditSheet
          gate={gate}
          onClose={() => setEditOpen(false)}
          onSaved={() => {
            refresh();
            setEditOpen(false);
          }}
        />
      ) : null}

      {ticketSheet ? (
        <TicketCreateSheet
          gate={gate}
          onClose={() => setTicketSheet(false)}
          onCreated={() => {
            refresh();
            setTicketSheet(false);
          }}
        />
      ) : null}

      <ActionDialog
        open={dialog === "depart"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Record vehicle departure?"
        description={`Confirm ${gate.vehicle_registration_display} is leaving the mill. The gate entry will be marked departed and cannot be edited further.`}
        confirmLabel="Confirm departure"
        onConfirm={depart}
      />
      <ActionDialog
        open={dialog === "cancel"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Cancel this gate entry"
        description="Cancelling stops the visit. Any ticket already raised must be voided separately."
        confirmLabel="Cancel gate entry"
        tone="danger"
        requireReason
        onConfirm={cancel}
      />
    </div>
  );
}

function GateEditSheet({ gate, onClose, onSaved }: { gate: any; onClose: () => void; onSaved: () => void }) {
  const [vehicle, setVehicle] = useState(gate.vehicle_registration_display);
  const [vehicleType, setVehicleType] = useState(gate.vehicle_type ?? "");
  const [trailer, setTrailer] = useState(gate.trailer_registration ?? "");
  const [purpose, setPurpose] = useState(gate.entry_purpose ?? "");
  const [remarks, setRemarks] = useState(gate.remarks ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.patch(`/procurement/gate-entries/${gate.id}`, {
        query: { expected_version: gate.version },
        body: {
          vehicle_registration: vehicle,
          vehicle_type: vehicleType || null,
          trailer_registration: trailer || null,
          entry_purpose: purpose || null,
          remarks: remarks || null,
        },
      });
      toast.success("Gate entry updated");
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
      title="Edit gate entry"
      description="Only vehicle and narrative fields can change after arrival."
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
        <Field label="Vehicle registration" required>
          <Input value={vehicle} onChange={(event) => setVehicle(event.target.value)} />
        </Field>
        <FormGrid cols={2}>
          <Field label="Vehicle type">
            <Input value={vehicleType} onChange={(event) => setVehicleType(event.target.value)} />
          </Field>
          <Field label="Trailer registration">
            <Input value={trailer} onChange={(event) => setTrailer(event.target.value)} />
          </Field>
        </FormGrid>
        <Field label="Entry purpose">
          <Input value={purpose} onChange={(event) => setPurpose(event.target.value)} />
        </Field>
        <Field label="Remarks">
          <Textarea rows={3} value={remarks} onChange={(event) => setRemarks(event.target.value)} />
        </Field>
      </div>
    </Sheet>
  );
}

export function TicketCreateSheet({
  gate,
  onClose,
  onCreated,
}: {
  gate: any;
  onClose: () => void;
  onCreated: (ticket: any) => void;
}) {
  const { branchId } = useBranch();
  const [stationId, setStationId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const stations = useQuery({
    queryKey: ["stations", gate.branch_id ?? branchId],
    queryFn: () => api.get<any[]>("/procurement/weighbridge-stations", { query: { branch_id: gate.branch_id ?? branchId ?? undefined, is_active: true, limit: 200 } }),
  });

  const submit = async () => {
    if (!stationId) {
      setError(new Error("Choose a weighbridge station."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const ticket = await api.post<any>("/procurement/tickets", { body: { gate_entry_id: gate.id, station_id: stationId } });
      toast.success("Weighbridge ticket opened", { description: ticket.ticket_number });
      onCreated(ticket);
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
      title="Open weighbridge ticket"
      description={`Create a weighing ticket for ${gate.vehicle_registration_display}. Loaded and empty weights are recorded against the ticket.`}
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!stationId} onClick={() => void submit()}>
            Open ticket
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Weighbridge station" required hint="Only active stations in the gate entry's branch are shown.">
          <Select value={stationId} onChange={(event) => setStationId(event.target.value)}>
            <option value="">Select station…</option>
            {stations.data?.map((station) => (
              <option key={station.id} value={station.id}>
                {station.code} · {station.name}
              </option>
            ))}
          </Select>
        </Field>
        {stations.isSuccess && stations.data.length === 0 ? (
          <InlineNote tone="amber">
            No active stations exist for this branch. Create one in the Weighbridge workspace first.
          </InlineNote>
        ) : null}
      </div>
    </Sheet>
  );
}

void nowLocalInput;
