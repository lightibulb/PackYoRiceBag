import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  Beaker,
  CheckCircle2,
  ClipboardCheck,
  FlaskConical,
  Gavel,
  Plus,
  RefreshCcw,
  Save,
  Scale,
  Settings2,
  SlidersHorizontal,
  Trash2,
  XCircle,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";

import { BranchLabel, PartyLabel, QtyText, StatusPill } from "@/components/common";
import { Button, IconButton } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormError, FormGrid, FormSection, Input, Select, Textarea } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard, TabPanel, Tabs } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { useBranch, usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import {
  AFFECTS_LABELS,
  POLICY_LABELS,
  QUALITY_AFFECTS,
  QUALITY_BASIS_LABELS,
  QUALITY_CALCULATION_BASES,
  OPERATIONAL_VIEW_LABELS,
  QUALITY_OPERATIONAL_VIEWS,
  QUALITY_POLICY_TYPES,
} from "@/lib/constants";
import { dateDaysFromNow, fmtDateTime, fmtDecimal, fmtRelative, todayInput } from "@/lib/format";
import { useLookups } from "@/lib/hooks";
import { STATUS_OPTIONS } from "@/lib/status";

type TabKey = "inspections" | "specifications" | "policies" | "parameters";

export function QualityPage() {
  const [tab, setTab] = useState<TabKey>("inspections");
  const { can } = usePermissions();

  return (
    <div>
      <PageHeader
        eyebrow="Procure to pay"
        title="Quality lab"
        description="Sampling, measurements and governed quality decisions. Deduction policies and specifications are versioned, approved and snapshotted into every evaluation."
        icon={FlaskConical}
      />
      <Tabs
        value={tab}
        onValueChange={(next) => setTab(next as TabKey)}
        tabs={[
          { value: "inspections", label: "Inspections & decisions", icon: FlaskConical },
          { value: "specifications", label: "Specifications", icon: ClipboardCheck },
          { value: "policies", label: "Deduction policies", icon: SlidersHorizontal },
          { value: "parameters", label: "Parameters", icon: Settings2 },
        ]}
      >
        <TabPanel value="inspections">
          {can("procurement:quality_inspections.read") || can("procurement:quality_operations.read") ? (
            <InspectionsTab />
          ) : (
            <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view quality inspections." }} />
          )}
        </TabPanel>
        <TabPanel value="specifications">
          <SpecificationsTab />
        </TabPanel>
        <TabPanel value="policies">
          <PoliciesTab />
        </TabPanel>
        <TabPanel value="parameters">
          <ParametersTab />
        </TabPanel>
      </Tabs>
    </div>
  );
}

/* ========================================================================== */
/*  Inspections                                                                */
/* ========================================================================== */

function InspectionsTab() {
  const { branchId } = useBranch();
  const { can } = usePermissions();
  const lookups = useLookups();
  const canReadInspections = can("procurement:quality_inspections.read");
  const canReadOperations = can("procurement:quality_operations.read");
  const [view, setView] = useState<string>("");
  const [status, setStatus] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);
  const effectiveView =
    canReadOperations && (view || !canReadInspections) ? view || "awaiting_evaluation" : "";

  const list = useQuery({
    queryKey: ["quality-inspections", branchId, status, effectiveView],
    queryFn: () =>
      effectiveView
        ? api.get<any[]>("/procurement/quality-operations/inspections", {
            query: { view: effectiveView, branch_id: branchId ?? undefined, limit: 200 },
          })
        : api.get<any[]>("/procurement/quality-inspections", {
            query: { branch_id: branchId ?? undefined, status: status || undefined, limit: 200 },
          }),
    enabled: effectiveView ? canReadOperations : canReadInspections,
  });

  const rows = list.data ?? [];

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Inspection",
        accessorKey: "inspection_number",
        cell: ({ row }) => (
          <div>
            <p className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{row.original.inspection_number}</p>
            <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">
              {row.original.inspection_method || "Lab inspection"} · {fmtRelative(row.original.updated_at)}
            </p>
          </div>
        ),
      },
      {
        header: "Supplier / product",
        id: "supplier",
        cell: ({ row }) => (
          <div className="min-w-[9rem]">
            <p className="truncate text-[0.82rem] font-medium text-[var(--ink)]">
              <PartyLabel partyId={row.original.supplier_party_id} lookups={lookups} />
            </p>
            <p className="truncate text-[0.72rem] text-[var(--muted)]">
              {row.original.product_id ? lookups.maps.product.get(row.original.product_id)?.name ?? "Product" : "—"}
            </p>
          </div>
        ),
      },
      {
        header: "Specification",
        accessorKey: "specification_id",
        cell: ({ row }) => {
          const spec = lookups.maps.specification.get(row.original.specification_id);
          return (
            <span className="text-[0.8rem] text-[var(--ink-soft)]">
              {spec ? `${spec.code} v${spec.spec_version}` : <span className="mono">{row.original.specification_id.slice(0, 8)}</span>}
            </span>
          );
        },
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      {
        header: "Date",
        accessorKey: "inspection_date",
        cell: ({ row }) => <span className="whitespace-nowrap text-[0.8rem] text-[var(--ink-soft)]">{fmtDateTime(row.original.inspected_at ?? row.original.inspection_date)}</span>,
      },
      {
        header: "Finalized",
        accessorKey: "finalized_at",
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-[0.78rem] text-[var(--muted)]">
            {row.original.finalized_at ? fmtDateTime(row.original.finalized_at) : "—"}
          </span>
        ),
      },
    ],
    [lookups],
  );

  const viewCounts = QUALITY_OPERATIONAL_VIEWS;

  return (
    <div>
      <div className="mb-4 flex flex-wrap gap-2">
        {canReadInspections ? (
          <button
            type="button"
            onClick={() => setView("")}
            className={cn(
              "rounded-full border px-3 py-1.5 text-[0.76rem] font-semibold transition-colors",
              !effectiveView
                ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-ink)]"
                : "border-[var(--line)] bg-[var(--panel)] text-[var(--muted)] hover:text-[var(--ink)]",
            )}
          >
            All inspections
          </button>
        ) : null}
        {canReadOperations
          ? viewCounts.map((item) => (
              <button
                key={item}
                type="button"
                onClick={() => setView(item)}
                className={cn(
                  "rounded-full border px-3 py-1.5 text-[0.76rem] font-semibold transition-colors",
                  effectiveView === item
                    ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-ink)]"
                    : "border-[var(--line)] bg-[var(--panel)] text-[var(--muted)] hover:text-[var(--ink)]",
                )}
              >
                {OPERATIONAL_VIEW_LABELS[item] ?? item.replace(/_/g, " ")}
              </button>
            ))
          : null}
      </div>

      <DataTable
        data={rows}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => {
          if (canReadInspections) setDetailId(row.id);
        }}
        getRowId={(row) => row.id}
        emptyTitle="No quality inspections"
        emptyDescription="Create an inspection from a finalized weighbridge ticket to start sampling and recording lab measurements."
        emptyAction={
          can("procurement:quality_inspections.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New inspection
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            {!effectiveView ? (
              <Select compact value={status} onChange={(event) => setStatus(event.target.value)} className="!w-auto !min-w-[11rem]">
                <option value="">All statuses</option>
                {STATUS_OPTIONS.inspection.map((item) => (
                  <option key={item} value={item}>
                    {item.replace(/_/g, " ")}
                  </option>
                ))}
              </Select>
            ) : null}
            {can("procurement:quality_inspections.create") ? (
              <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                New inspection
              </Button>
            ) : null}
          </>
        }
      />

      {createOpen ? (
        <InspectionCreateSheet
          onClose={() => setCreateOpen(false)}
          onCreated={(created) => {
            setCreateOpen(false);
            void list.refetch();
            setDetailId(created.id);
          }}
        />
      ) : null}

      {detailId ? (
        <InspectionDetailSheet
          inspectionId={detailId}
          onClose={() => {
            setDetailId(null);
            void list.refetch();
          }}
        />
      ) : null}
    </div>
  );
}

function InspectionCreateSheet({ onClose, onCreated }: { onClose: () => void; onCreated: (inspection: any) => void }) {
  const { branchId } = useBranch();
  const lookups = useLookups();
  const [ticketId, setTicketId] = useState("");
  const [specId, setSpecId] = useState("");
  const [method, setMethod] = useState("");
  const [supplierId, setSupplierId] = useState("");
  const [productId, setProductId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const tickets = useQuery({
    queryKey: ["tickets-for-quality", branchId],
    queryFn: () =>
      api.get<any[]>("/procurement/tickets", {
        query: {
          branch_id: branchId ?? undefined,
          status: "finalized",
          exclude_active_inspection: true,
          limit: 200,
        },
      }),
  });
  const selectedTicket = tickets.data?.find((ticket) => ticket.id === ticketId);
  const ticketDetail = useQuery({
    queryKey: ["quality-ticket-context", selectedTicket?.id],
    queryFn: () => api.get<any>(`/procurement/tickets/${selectedTicket!.id}/detail`),
    enabled: !!selectedTicket?.id,
  });

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<any>("/procurement/quality-inspections", {
        body: {
          weighbridge_ticket_id: ticketId,
          specification_id: specId || null,
          inspection_method: method || null,
          supplier_party_id: supplierId || null,
          product_id: productId || null,
        },
      });
      toast.success("Inspection created", { description: created.inspection_number });
      onCreated(created);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const inspectionDate = todayInput();
  const gate = ticketDetail.data?.gate_entry;
  const scopeBranchId = selectedTicket?.branch_id ?? branchId ?? null;
  const scopeProductId = gate ? gate.expected_product_id ?? (productId || null) : null;
  const scopeContractId = gate ? gate.contract_id ?? null : null;
  const activeSpecs = lookups.specifications.filter((spec) => {
    if (spec.status !== "active") return false;
    if (spec.effective_from.slice(0, 10) > inspectionDate) return false;
    if (spec.effective_to && spec.effective_to.slice(0, 10) < inspectionDate) return false;
    if (spec.branch_id && scopeBranchId && spec.branch_id !== scopeBranchId) return false;
    if (spec.branch_id && !scopeBranchId) return false;
    if (gate) {
      if (scopeProductId) {
        if (spec.product_id && spec.product_id !== scopeProductId) return false;
      } else if (spec.product_id) {
        return false;
      }
      if (scopeContractId === null) {
        if (spec.contract_id !== null) return false;
      } else if (spec.contract_id !== scopeContractId) {
        return false;
      }
    }
    return true;
  });

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title="Open quality inspection"
      description="An inspection is raised against a finalized weighbridge ticket. The ticket's net load becomes the physical evidence for evaluation."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!ticketId} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Create inspection
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Finalized weighbridge ticket" required hint="Only finalized, non-voided tickets can be inspected.">
          <Select
            value={ticketId}
            onChange={(event) => {
              setTicketId(event.target.value);
              setSpecId("");
            }}
          >
            <option value="">Select ticket…</option>
            {tickets.data?.map((ticket) => (
              <option key={ticket.id} value={ticket.id}>
                {ticket.ticket_number} · net {fmtDecimal(ticket.net_load_weight, 3)} {ticket.net_load_unit_code ?? "kg"}
              </option>
            ))}
          </Select>
        </Field>
        {tickets.isSuccess && tickets.data.length === 0 ? (
          <InlineNote tone="amber">
            No finalized tickets are waiting. Finalize a weighbridge ticket first, or check another branch.
          </InlineNote>
        ) : null}
        <Field label="Quality specification (optional)" hint="Active specifications are resolved and snapshotted when the inspection is created; they cannot be changed at evaluation time.">
          <Select value={specId} onChange={(event) => setSpecId(event.target.value)}>
            <option value="">Auto-select an eligible active specification</option>
            {activeSpecs.map((spec) => (
              <option key={spec.id} value={spec.id}>
                {spec.code} v{spec.spec_version}
              </option>
            ))}
          </Select>
        </Field>
        <FormGrid cols={2}>
          <Field label="Supplier override">
            <Select value={supplierId} onChange={(event) => setSupplierId(event.target.value)}>
              <option value="">From ticket / gate</option>
              {lookups.parties.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.display_name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Product override">
            <Select
              value={productId}
              onChange={(event) => {
                setProductId(event.target.value);
                setSpecId("");
              }}
            >
              <option value="">From ticket / gate</option>
              {lookups.products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </Field>
        </FormGrid>
        <Field label="Inspection method">
          <Input value={method} onChange={(event) => setMethod(event.target.value)} placeholder="e.g. Moisture meter, visual & sieve" />
        </Field>
      </div>
    </Sheet>
  );
}

const DETAIL_PAGE_SIZE = 200;

async function loadInspectionDetail(inspectionId: string) {
  const detail = await api.get<any>(`/procurement/quality-inspections/${inspectionId}/detail`, {
    query: { sample_limit: DETAIL_PAGE_SIZE, limit: DETAIL_PAGE_SIZE },
  });
  let samples: any[] = detail.samples ?? [];
  if (samples.length === DETAIL_PAGE_SIZE) {
    let page = samples;
    while (page.length === DETAIL_PAGE_SIZE) {
      page = await api.get<any[]>(`/procurement/quality-inspections/${inspectionId}/samples`, {
        query: { limit: DETAIL_PAGE_SIZE, offset: samples.length },
      });
      samples = samples.concat(page);
    }
  }
  let observations: any[] = detail.observations ?? [];
  if (observations.length === DETAIL_PAGE_SIZE) {
    let page = observations;
    while (page.length === DETAIL_PAGE_SIZE) {
      page = await api.get<any[]>(`/procurement/quality-inspections/${inspectionId}/observations`, {
        query: { limit: DETAIL_PAGE_SIZE, offset: observations.length },
      });
      observations = observations.concat(page);
    }
  }
  return { ...detail, samples, observations };
}

function InspectionDetailSheet({ inspectionId, onClose }: { inspectionId: string; onClose: () => void }) {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const lookups = useLookups();
  const [tab, setTab] = useState("overview");
  const [sampleOpen, setSampleOpen] = useState(false);
  const [obsOpen, setObsOpen] = useState<{ correct?: any } | null>(null);
  const [evaluateOpen, setEvaluateOpen] = useState(false);
  const [finalizeOpen, setFinalizeOpen] = useState(false);
  const [reinspectOpen, setReinspectOpen] = useState(false);
  const [voidOpen, setVoidOpen] = useState(false);
  const [designateOpen, setDesignateOpen] = useState<{ sampleId?: string } | null>(null);

  const detail = useQuery({
    queryKey: ["quality-inspection-detail", inspectionId],
    queryFn: () => loadInspectionDetail(inspectionId),
    enabled: !!inspectionId,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["quality-inspection-detail", inspectionId] });
    void queryClient.invalidateQueries({ queryKey: ["quality-inspections"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard-lab"] });
  };

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Inspection" size="xl">
        <div className="space-y-3">
          <div className="skeleton h-40 rounded-2xl" />
          <div className="skeleton h-56 rounded-2xl" />
        </div>
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Inspection" size="xl">
        <ProblemAlert error={detail.error ?? new Error("Inspection not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const { inspection: ins, samples = [], observations = [], current_evaluation: evaluation, decision } = detail.data;
  const isFinal = ins.status === "finalized";
  const editable = !isFinal && ins.status !== "voided" && ins.status !== "superseded";

  async function submitForReview() {
    try {
      await api.post(`/procurement/quality-inspections/${inspectionId}/submit-review`, {
        body: { expected_version: ins.version },
      });
      toast.success("Submitted for review");
      refresh();
    } catch (err) {
      toast.error(errorMessage(err));
    }
  }

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          <span className="mono">{ins.inspection_number}</span>
          <StatusBadge status={ins.status} />
        </span>
      }
      description={`Gate ${ins.gate_entry_id.slice(0, 8)} · ticket ${ins.weighbridge_ticket_id.slice(0, 8)} · ${ins.inspection_method ?? "standard lab inspection"}`}
      size="xl"
    >
      <div className="space-y-5">
        {ins.status === "voided" ? (
          <InlineNote tone="amber">
            <span className="font-semibold">Voided {fmtDateTime(ins.voided_at)}</span> — {ins.void_reason}
          </InlineNote>
        ) : null}
        {ins.status === "superseded" ? (
          <InlineNote tone="amber">Superseded by a reinspection {fmtDateTime(ins.superseded_at)}.</InlineNote>
        ) : null}
        {ins.status === "pending_review" ? (
          <InlineNote tone="amber">This inspection was submitted for reviewer assent. A reviewer with decision authority can finalize it.</InlineNote>
        ) : null}

        <div className="flex flex-wrap gap-2">
          {editable && can("procurement:quality_inspections.record") ? (
            <>
              <Button size="sm" variant="primary" leftIcon={<Beaker className="size-3.5" />} onClick={() => setSampleOpen(true)}>
                Collect sample
              </Button>
              <Button size="sm" variant="secondary" leftIcon={<Scale className="size-3.5" />} disabled={samples.length === 0} onClick={() => setObsOpen({})}>
                Record observation
              </Button>
            </>
          ) : null}
          {editable && samples.length > 0 && ins.designated_sample_id !== samples[0]?.id && can("procurement:quality_inspections.record") ? (
            <Button size="sm" variant="secondary" leftIcon={<CheckCircle2 className="size-3.5" />} onClick={() => setDesignateOpen({})}>
              Designate sample
            </Button>
          ) : null}
          {ins.status === "ready_for_evaluation" && can("procurement:quality_inspections.evaluate") ? (
            <Button size="sm" variant="primary" leftIcon={<FlaskConical className="size-3.5" />} onClick={() => setEvaluateOpen(true)}>
              Run evaluation
            </Button>
          ) : null}
          {["evaluated", "pending_review"].includes(ins.status) && can("procurement:quality_inspections.finalize") ? (
            <Button size="sm" variant="primary" leftIcon={<Gavel className="size-3.5" />} onClick={() => setFinalizeOpen(true)}>
              Finalize decision
            </Button>
          ) : null}
          {ins.status === "evaluated" && can("procurement:quality_inspections.evaluate") ? (
            <Button size="sm" variant="ghost" leftIcon={<ClipboardCheck className="size-3.5" />} onClick={() => submitForReview()}>
              Submit for review
            </Button>
          ) : null}
          {["evaluated", "pending_review", "finalized"].includes(ins.status) && can("procurement:quality_inspections.reinspect") ? (
            <Button size="sm" variant="secondary" leftIcon={<RefreshCcw className="size-3.5" />} onClick={() => setReinspectOpen(true)}>
              Reinspect
            </Button>
          ) : null}
          {!["superseded", "voided"].includes(ins.status) && can("procurement:quality_inspections.void") ? (
            <Button size="sm" variant="ghost" leftIcon={<XCircle className="size-3.5" />} onClick={() => setVoidOpen(true)}>
              Void
            </Button>
          ) : null}
        </div>

        <Tabs
          value={tab}
          onValueChange={setTab}
          tabs={[
            { value: "overview", label: "Overview" },
            { value: "samples", label: "Samples", count: samples.length },
            { value: "observations", label: "Observations", count: observations.length },
            { value: "evaluation", label: "Evaluation" },
            { value: "decision", label: "Decision" },
          ]}
        >
          <TabPanel value="overview">
            <div className="grid gap-4 lg:grid-cols-2">
              <Card className="p-5">
                <SectionLabel>Inspection record</SectionLabel>
                <KeyValue
                  className="mt-4"
                  columns={2}
                  items={[
                    { label: "Number", value: <span className="mono">{ins.inspection_number}</span> },
                    { label: "Status", value: <StatusPill status={ins.status} /> },
                    { label: "Branch", value: <BranchLabel branchId={ins.branch_id} lookups={lookups} /> },
                    { label: "Supplier", value: <PartyLabel partyId={ins.supplier_party_id} lookups={lookups} /> },
                    { label: "Product", value: ins.product_id ? lookups.maps.product.get(ins.product_id)?.name ?? ins.product_id.slice(0, 8) : "—" },
                    { label: "Inspection date", value: fmtDateTime(ins.inspected_at ?? ins.inspection_date) },
                    { label: "Specification", value: ins.specification_id ? lookups.maps.specification.get(ins.specification_id)?.code ?? ins.specification_id.slice(0, 8) : "Not set" },
                    { label: "Version", value: <span className="mono">v{ins.version}</span> },
                  ]}
                />
              </Card>
              <Card className="p-5">
                <SectionLabel>Sampling evidence</SectionLabel>
                <p className="mt-3 text-[0.84rem] leading-relaxed text-[var(--ink-soft)]">
                  {ins.designated_sample_id ? (
                    <>
                      Sample <span className="mono">{samples.find((s: any) => s.id === ins.designated_sample_id)?.sequence_no ?? ins.designated_sample_id.slice(0, 8)}</span> is designated for evaluation.
                      {ins.designated_sample_reason ? <span className="block mt-1 text-[var(--muted)]">“{ins.designated_sample_reason}”</span> : null}
                    </>
                  ) : (
                    "No sample has been designated yet. The first collected sample is used automatically when evaluating, unless one is designated with a reason."
                  )}
                </p>
                <Link
                  to={`/procurement/weighbridge?ticket=${ins.weighbridge_ticket_id}`}
                  className="mt-4 inline-flex items-center gap-1 text-[0.8rem] font-semibold text-[var(--primary)] hover:underline"
                >
                  Open source weighbridge ticket
                </Link>
              </Card>
            </div>
          </TabPanel>

          <TabPanel value="samples">
            {samples.length === 0 ? (
              <EmptyState
                compact
                icon={Beaker}
                title="No samples collected"
                description="Collect at least one physical sample before recording measurements."
                action={
                  editable && can("procurement:quality_inspections.record") ? (
                    <Button size="sm" variant="primary" leftIcon={<Plus className="size-3.5" />} onClick={() => setSampleOpen(true)}>
                      Collect sample
                    </Button>
                  ) : undefined
                }
              />
            ) : (
              <div className="space-y-2.5">
                {samples.map((sample: any) => {
                  const designated = ins.designated_sample_id === sample.id;
                  return (
                    <div
                      key={sample.id}
                      className={cn(
                        "flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-4",
                        designated ? "border-[var(--pine)]/40 bg-[var(--pine-soft)]" : "border-[var(--line)] bg-[var(--surface)]",
                      )}
                    >
                      <div>
                        <p className="text-[0.88rem] font-semibold text-[var(--ink)]">
                          Sample #{sample.sequence_no}
                          {designated ? (
                            <span className="ml-2 inline-flex items-center gap-1 rounded-full bg-[var(--pine)] px-2 py-0.5 text-[0.75rem] font-bold uppercase tracking-wide text-white">
                              <CheckCircle2 className="size-3" /> Designated
                            </span>
                          ) : null}
                        </p>
                        <p className="mt-1 text-[0.76rem] text-[var(--muted)]">
                          Collected {fmtDateTime(sample.collected_at)} · by {sample.collected_by_id.slice(0, 8)}
                          {sample.notes ? ` · ${sample.notes}` : ""}
                        </p>
                      </div>
                      {editable && !designated && can("procurement:quality_inspections.record") ? (
                        <Button size="sm" variant="ghost" onClick={() => setDesignateOpen({ sampleId: sample.id })}>
                          Designate this sample
                        </Button>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            )}
          </TabPanel>

          <TabPanel value="observations">
            {observations.length === 0 ? (
              <EmptyState
                compact
                icon={Scale}
                title="No observations recorded"
                description="Record the measured value of each required parameter against a sample. Corrections preserve the original observation as history."
                action={
                  editable && can("procurement:quality_inspections.record") ? (
                    <Button size="sm" variant="primary" leftIcon={<Plus className="size-3.5" />} disabled={samples.length === 0} onClick={() => setObsOpen({})}>
                      Record observation
                    </Button>
                  ) : undefined
                }
              />
            ) : (
              <div className="space-y-2">
                {observations.map((obs: any) => (
                  <div
                    key={obs.id}
                    className={cn(
                      "flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-3.5",
                      obs.is_active ? "border-[var(--line)] bg-[var(--surface)]" : "border-dashed border-[var(--line)] opacity-60",
                    )}
                  >
                    <div>
                      <p className="text-[0.86rem] font-semibold text-[var(--ink)]">
                        {obs.parameter_name} <span className="mono text-[var(--primary)]">{fmtDecimal(obs.observed_value, 4)}</span>
                      </p>
                      <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">
                        {obs.parameter_code} · seq {obs.sequence_no} · measured {fmtDateTime(obs.measured_at)}
                        {obs.correction_reason ? ` · corrected: ${obs.correction_reason}` : ""}
                        {!obs.is_active ? " · superseded" : ""}
                      </p>
                    </div>
                    {obs.is_active && editable && can("procurement:quality_inspections.record") ? (
                      <Button size="sm" variant="ghost" onClick={() => setObsOpen({ correct: obs })}>
                        Correct value
                      </Button>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </TabPanel>

          <TabPanel value="evaluation">
            {!evaluation ? (
              <EmptyState
                compact
                icon={FlaskConical}
                title="Not evaluated yet"
                description="Run the evaluation engine against the active specification. Every deduction and rule is snapshotted into the result."
              />
            ) : (
              <div className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-4">
                  <EvalStat label="Physical net load" value={fmtDecimal(evaluation.physical_net_load, 3)} unit={evaluation.physical_net_load_unit_code} />
                  <EvalStat label="Total deduction" value={fmtDecimal(evaluation.total_deduction, 3)} unit={evaluation.physical_net_load_unit_code} />
                  <EvalStat
                    label="Quality adjusted qty"
                    value={fmtDecimal(evaluation.quality_adjusted_quantity, 3)}
                    unit={evaluation.physical_net_load_unit_code}
                    highlight
                  />
                  <div className="panel p-4">
                    <SectionLabel>Recommendation</SectionLabel>
                    <div className="mt-2">
                      <StatusBadge status={evaluation.recommendation} />
                    </div>
                    <p className="mt-2 text-[0.72rem] text-[var(--muted)]">
                      Seq {evaluation.sequence_no} · {evaluation.calculation_version}
                    </p>
                  </div>
                </div>
                {evaluation.mandatory_rejection ? (
                  <InlineNote tone="amber">A mandatory rejection threshold was breached. The only permitted decision is rejection.</InlineNote>
                ) : null}
                {evaluation.warnings?.length > 0 ? (
                  <InlineNote tone="amber">
                    <span className="font-semibold">Warnings:</span> {evaluation.warnings.join(" · ")}
                  </InlineNote>
                ) : null}
                <Card className="p-5">
                  <SectionLabel>Calculated at</SectionLabel>
                  <p className="mt-1.5 text-[0.84rem] text-[var(--ink-soft)]">
                    {fmtDateTime(evaluation.calculated_at)} · {evaluation.calculated_by_id.slice(0, 8)}
                  </p>
                </Card>
              </div>
            )}
          </TabPanel>

          <TabPanel value="decision">
            {!decision ? (
              <EmptyState
                compact
                icon={Gavel}
                title="No decision yet"
                description="Finalizing produces an authoritative quality decision that gates receiving and drives commercial deductions."
              />
            ) : (
              <div className="space-y-4">
                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="panel p-4">
                    <SectionLabel>Outcome</SectionLabel>
                    <div className="mt-2">
                      <StatusBadge status={decision.outcome} />
                    </div>
                  </div>
                  <div className="panel p-4">
                    <SectionLabel>Engine recommendation</SectionLabel>
                    <div className="mt-2">
                      <StatusBadge status={decision.calculated_recommendation} />
                    </div>
                  </div>
                  <div className="panel p-4">
                    <SectionLabel>Authority</SectionLabel>
                    <p className="mt-2 text-[0.86rem] font-semibold text-[var(--ink)]">
                      {decision.is_override ? "Override applied" : "Matches recommendation"}
                    </p>
                    <p className="mt-1 text-[0.72rem] text-[var(--muted)]">
                      {decision.is_authoritative ? "Authoritative" : "Not authoritative"} · {fmtDateTime(decision.decided_at)}
                    </p>
                  </div>
                </div>
                {decision.reason ? (
                  <Card className="p-5">
                    <SectionLabel>Decision reason</SectionLabel>
                    <p className="mt-2 whitespace-pre-wrap text-[0.86rem] leading-relaxed text-[var(--ink-soft)]">{decision.reason}</p>
                  </Card>
                ) : null}
                {decision.override_reason ? (
                  <InlineNote tone="amber">
                    <span className="font-semibold">Override reason:</span> {decision.override_reason} · authorised {fmtDateTime(decision.override_authorized_at)}
                  </InlineNote>
                ) : null}
              </div>
            )}
          </TabPanel>
        </Tabs>
      </div>

      {sampleOpen ? (
        <SampleSheet
          inspectionId={inspectionId}
          onClose={() => setSampleOpen(false)}
          onSaved={() => {
            setSampleOpen(false);
            refresh();
          }}
        />
      ) : null}
      {obsOpen ? (
        <ObservationSheet
          inspectionId={inspectionId}
          samples={samples}
          parameters={lookups.parameters}
          correct={obsOpen.correct}
          onClose={() => setObsOpen(null)}
          onSaved={() => {
            setObsOpen(null);
            refresh();
          }}
        />
      ) : null}
      {designateOpen ? (
        <DesignateSampleSheet
          inspectionId={inspectionId}
          samples={samples}
          version={ins.version}
          current={ins.designated_sample_id}
          initialSampleId={designateOpen.sampleId}
          onClose={() => setDesignateOpen(null)}
          onSaved={() => {
            setDesignateOpen(null);
            refresh();
          }}
        />
      ) : null}
      {evaluateOpen ? (
        <EvaluateSheet
          inspectionId={inspectionId}
          version={ins.version}
          specId={ins.specification_id}
          onClose={() => setEvaluateOpen(false)}
          onDone={() => {
            setEvaluateOpen(false);
            refresh();
            setTab("evaluation");
          }}
        />
      ) : null}
      {finalizeOpen ? (
        <FinalizeSheet
          inspectionId={inspectionId}
          suggestion={evaluation?.recommendation}
          mandatoryRejection={!!evaluation?.mandatory_rejection}
          canOverride={can("procurement:quality_inspections.override")}
          version={ins.version}
          onClose={() => setFinalizeOpen(false)}
          onDone={() => {
            setFinalizeOpen(false);
            refresh();
            setTab("decision");
          }}
        />
      ) : null}
      {reinspectOpen ? (
        <ReinspectSheet
          inspectionId={inspectionId}
          onClose={() => setReinspectOpen(false)}
          onDone={() => {
            setReinspectOpen(false);
            refresh();
            void queryClient.invalidateQueries({ queryKey: ["quality-inspections"] });
          }}
        />
      ) : null}

      <ActionDialog
        open={voidOpen}
        onOpenChange={setVoidOpen}
        title="Void this inspection?"
        description="Voiding invalidates the inspection and any in-flight evaluation. A new inspection can be raised if the goods are still on site."
        confirmLabel="Void inspection"
        tone="danger"
        requireReason
        onConfirm={async (reason) => {
          await api.post(`/procurement/quality-inspections/${inspectionId}/void`, { body: { reason } });
          toast.success("Inspection voided");
          refresh();
        }}
      />

    </Sheet>
  );
}

function EvalStat({ label, value, unit, highlight }: { label: string; value: string; unit: string; highlight?: boolean }) {
  return (
    <div className={cn("panel p-4", highlight && "border-[var(--primary)]/40 bg-[var(--primary-soft)]")}>
      <SectionLabel>{label}</SectionLabel>
      <p className={cn("font-display-clean tabular mt-2 text-[1.4rem] font-semibold leading-none", highlight ? "text-[var(--primary)]" : "text-[var(--ink)]")}>
        {value}
      </p>
      <p className="mt-1 text-[0.7rem] font-semibold text-[var(--muted)]">{unit}</p>
    </div>
  );
}

function SampleSheet({ inspectionId, onClose, onSaved }: { inspectionId: string; onClose: () => void; onSaved: () => void }) {
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/procurement/quality-inspections/${inspectionId}/samples`, {
        body: { collected_at: new Date().toISOString(), notes: notes || null },
      });
      toast.success("Sample collected");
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
      title="Collect sample"
      description="Each sample receives a sequence number and is timed by the server."
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Record sample
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Sampling notes">
          <Textarea rows={3} value={notes} onChange={(event) => setNotes(event.target.value)} placeholder="Bag number, sampling point, condition on arrival…" />
        </Field>
      </div>
    </Sheet>
  );
}

function ObservationSheet({
  inspectionId,
  samples,
  parameters,
  correct,
  onClose,
  onSaved,
}: {
  inspectionId: string;
  samples: any[];
  parameters: any[];
  correct?: any;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [sampleId, setSampleId] = useState(correct?.sample_id ?? samples.find((s) => s.sequence_no === 1)?.id ?? samples[0]?.id ?? "");
  const [parameterId, setParameterId] = useState(correct?.parameter_id ?? "");
  const [value, setValue] = useState(correct ? String(correct.observed_value) : "");
  const [method, setMethod] = useState(correct?.measurement_method ?? "");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const selectedParam = parameters.find((p) => p.id === parameterId);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      if (correct) {
        await api.post(`/procurement/quality-inspections/${inspectionId}/observations/${correct.id}/correct`, {
          body: {
            value,
            reason,
            measured_at: new Date().toISOString(),
            measurement_method: method || null,
          },
        });
        toast.success("Observation corrected", { description: "The original value is retained in history." });
      } else {
        await api.post(`/procurement/quality-inspections/${inspectionId}/observations`, {
          body: {
            sample_id: sampleId,
            parameter_id: parameterId,
            value,
            measured_at: new Date().toISOString(),
            measurement_method: method || null,
          },
        });
        toast.success("Observation recorded");
      }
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
      title={correct ? "Correct observation" : "Record observation"}
      description={
        correct
          ? "The existing observation is superseded, not overwritten. Provide a reason for the correction."
          : "Enter the measured value of a parameter for the selected sample."
      }
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            loading={busy}
            disabled={!value || !parameterId || (!!correct && !reason.trim())}
            leftIcon={<Save className="size-4" />}
            onClick={() => void submit()}
          >
            {correct ? "Save correction" : "Record observation"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {!correct ? (
          <Field label="Sample" required>
            <Select value={sampleId} onChange={(event) => setSampleId(event.target.value)}>
              {samples.map((sample) => (
                <option key={sample.id} value={sample.id}>
                  Sample #{sample.sequence_no} · {fmtDateTime(sample.collected_at)}
                </option>
              ))}
            </Select>
          </Field>
        ) : null}
        <Field
          label="Parameter"
          required
          hint={selectedParam ? `Typical range ${fmtDecimal(selectedParam.min_value, 4)} – ${fmtDecimal(selectedParam.max_value, 4)} · up to ${selectedParam.decimal_places} decimal places` : undefined}
        >
          <Select value={parameterId} onChange={(event) => setParameterId(event.target.value)} disabled={!!correct}>
            <option value="">Select parameter…</option>
            {parameters.map((param) => (
              <option key={param.id} value={param.id}>
                {param.name} ({param.code})
              </option>
            ))}
          </Select>
        </Field>
        <FormGrid cols={2}>
          <Field label="Observed value" required>
            <Input type="number" step="any" inputMode="decimal" className="mono" value={value} onChange={(event) => setValue(event.target.value)} />
          </Field>
          <Field label="Measurement method">
            <Input value={method} onChange={(event) => setMethod(event.target.value)} placeholder="e.g. Oven dry method" />
          </Field>
        </FormGrid>
        {correct ? (
          <Field label="Correction reason" required>
            <Textarea rows={2} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="e.g. Transposed digits from bench sheet; rechecked with supervisor" />
          </Field>
        ) : null}
      </div>
    </Sheet>
  );
}

function DesignateSampleSheet({
  inspectionId,
  samples,
  version,
  current,
  initialSampleId,
  onClose,
  onSaved,
}: {
  inspectionId: string;
  samples: any[];
  version: number;
  current?: string | null;
  initialSampleId?: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [sampleId, setSampleId] = useState(initialSampleId ?? current ?? samples[0]?.id ?? "");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/procurement/quality-inspections/${inspectionId}/designated-sample`, {
        body: { sample_id: sampleId, reason },
        query: { expected_version: version },
      });
      toast.success("Designated sample recorded");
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
      title="Designate evaluation sample"
      description="The designated sample is the authoritative specimen for evaluation. The reason is recorded for the audit trail."
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!sampleId || !reason.trim()} onClick={() => void submit()}>
            Designate sample
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Sample" required>
          <Select value={sampleId} onChange={(event) => setSampleId(event.target.value)}>
            {samples.map((sample) => (
              <option key={sample.id} value={sample.id}>
                Sample #{sample.sequence_no} · {fmtDateTime(sample.collected_at)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Reason" required>
          <Textarea rows={2} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="e.g. Representative of average moisture across the lot" />
        </Field>
      </div>
    </Sheet>
  );
}

function EvaluateSheet({
  inspectionId,
  version,
  specId,
  onClose,
  onDone,
}: {
  inspectionId: string;
  version: number;
  specId: string | null;
  onClose: () => void;
  onDone: () => void;
}) {
  const [packagingQty, setPackagingQty] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<any>(`/procurement/quality-inspections/${inspectionId}/evaluate`, {
        body: {
          packaging_quantity: packagingQty ? Number(packagingQty) : null,
          expected_version: version,
        },
      });
      toast.success("Evaluation complete", {
        description: `Recommended: ${String(result?.evaluation?.recommendation ?? result?.recommendation ?? "calculated").replace(/_/g, " ")}`,
      });
      onDone();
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
      title="Run quality evaluation"
      description="The engine checks every required parameter against the inspection's specification, applies active deduction policies in sequence and snapshots the inputs used."
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} leftIcon={<FlaskConical className="size-4" />} onClick={() => void submit()}>
            Evaluate
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {!specId ? (
          <InlineNote tone="amber">No specification is attached to this inspection. The specification is selected when the inspection is created and cannot be chosen during evaluation.</InlineNote>
        ) : null}
        <Field label="Packaging quantity (optional)" hint="Number of bags/packages, required only when a packaging tare policy applies.">
          <Input type="number" min="1" step="1" value={packagingQty} onChange={(event) => setPackagingQty(event.target.value)} placeholder="e.g. 120" />
        </Field>
        <p className="text-[0.76rem] leading-relaxed text-[var(--muted)]">
          Required observations and the designated sample are validated first. Missing evidence stops the evaluation with a precise error.
        </p>
      </div>
    </Sheet>
  );
}

function FinalizeSheet({
  inspectionId,
  suggestion,
  mandatoryRejection,
  canOverride,
  version,
  onClose,
  onDone,
}: {
  inspectionId: string;
  suggestion?: string;
  mandatoryRejection: boolean;
  canOverride: boolean;
  version: number;
  onClose: () => void;
  onDone: () => void;
}) {
  const [outcome, setOutcome] = useState("");
  const [reason, setReason] = useState("");
  const [overrideReason, setOverrideReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const isOverride =
    !!suggestion &&
    !!outcome &&
    (outcome !== suggestion ||
      (["accepted", "conditionally_accepted"].includes(outcome) && mandatoryRejection));
  const approvalRequired = isOverride || outcome === "conditionally_accepted";
  const blocked = approvalRequired && !canOverride;
  const requiresDecisionReason = outcome === "rejected" || outcome === "requires_review";
  const reasonsSatisfied =
    (!requiresDecisionReason || !!reason.trim()) &&
    (!approvalRequired || !!(reason.trim() || overrideReason.trim()));

  const optionNeedsOverride = (item: string) =>
    (!!suggestion &&
      (item !== suggestion ||
        (["accepted", "conditionally_accepted"].includes(item) && mandatoryRejection))) ||
    item === "conditionally_accepted";

  const submit = async () => {
    if (blocked || !reasonsSatisfied) return;
    setBusy(true);
    setError(null);
    try {
      await api.post(`/procurement/quality-inspections/${inspectionId}/finalize`, {
        body: {
          outcome,
          reason: reason.trim() || null,
          override_reason: isOverride && overrideReason.trim() ? overrideReason.trim() : null,
          expected_version: version,
        },
      });
      toast.success("Quality decision finalized", { description: `Outcome: ${outcome.replace(/_/g, " ")}` });
      onDone();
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
      title="Finalize quality decision"
      description="A finalized decision is authoritative. Accepted and conditionally accepted decisions make the receipt eligible for posting."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            loading={busy}
            disabled={!outcome || blocked || !reasonsSatisfied}
            leftIcon={<Gavel className="size-4" />}
            onClick={() => void submit()}
          >
            Finalize decision
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {suggestion ? (
          <InlineNote tone="primary">
            Engine recommendation: <span className="font-semibold">{suggestion.replace(/_/g, " ")}</span>.
            {mandatoryRejection
              ? " A mandatory rejection threshold was breached; accepting or conditionally accepting requires override authority."
              : " Choosing a different outcome requires override authority."}
            {approvalRequired ? " Conditional acceptance and overrides require a documented reason." : ""}
          </InlineNote>
        ) : null}
        {blocked ? (
          <InlineNote tone="amber">
            Your role does not have the override capability required for this outcome. Choose an outcome that follows the engine recommendation.
          </InlineNote>
        ) : null}
        <Field label="Decision outcome" required>
          <Select value={outcome} onChange={(event) => setOutcome(event.target.value)}>
            <option value="">Select outcome…</option>
            {["accepted", "conditionally_accepted", "rejected", "requires_review"].map((item) => (
              <option key={item} value={item} disabled={!canOverride && optionNeedsOverride(item)}>
                {item.replace(/_/g, " ")}
              </option>
            ))}
          </Select>
        </Field>
        <Field
          label={outcome === "requires_review" ? "Review reason" : "Decision reason"}
          required={requiresDecisionReason || (approvalRequired && !isOverride)}
          hint={
            requiresDecisionReason
              ? "A rejection or review decision requires a documented reason."
              : approvalRequired
                ? "A reason or override reason is required for conditional acceptance and overrides."
                : "Optional when following the engine; helpful context for the audit trail."
          }
        >
          <Textarea rows={2} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="e.g. Moisture within accepted band; minor impurities adjusted commercially" />
        </Field>
        {isOverride ? (
          <Field
            label="Override reason"
            required={approvalRequired && !requiresDecisionReason && !reason.trim()}
            hint="Explains why the engine recommendation is being overridden; if left blank, the decision reason is recorded as the override reason."
          >
            <Textarea rows={2} value={overrideReason} onChange={(event) => setOverrideReason(event.target.value)} placeholder="Explain why the engine recommendation is being overridden…" />
          </Field>
        ) : null}
      </div>
    </Sheet>
  );
}

function ReinspectSheet({ inspectionId, onClose, onDone }: { inspectionId: string; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await api.post<any>(`/procurement/quality-inspections/${inspectionId}/reinspect`, {
        body: { reason, specification_id: null },
      });
      toast.success("Reinspection raised", { description: created.inspection_number });
      onDone();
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
      title="Raise a reinspection"
      description="A new inspection is created and linked to this finalized one. This record is marked superseded but remains as evidence."
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!reason.trim()} onClick={() => void submit()}>
            Create reinspection
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Reinspection reason" required>
          <Textarea rows={3} value={reason} onChange={(event) => setReason(event.target.value)} placeholder="e.g. Supplier disputed moisture result; fresh sample requested" />
        </Field>
      </div>
    </Sheet>
  );
}

/* ========================================================================== */
/*  Specifications                                                             */
/* ========================================================================== */

function SpecificationsTab() {
  const { branchId } = useBranch();
  const { can } = usePermissions();
  const lookups = useLookups();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["quality-specifications", branchId, status],
    queryFn: () =>
      api.get<any[]>("/procurement/quality-specifications", {
        query: { branch_id: branchId ?? undefined, status: status || undefined, limit: 200 },
      }),
    enabled: can("procurement:quality_specifications.read"),
  });

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Specification",
        accessorKey: "code",
        cell: ({ row }) => (
          <div>
            <p className="mono text-[0.84rem] font-semibold text-[var(--ink)]">
              {row.original.code} <span className="text-[var(--muted)]">v{row.original.spec_version}</span>
            </p>
            <p className="mt-0.5 truncate text-[0.72rem] text-[var(--muted)]">{row.original.description || "No description"}</p>
          </div>
        ),
      },
      {
        header: "Applies to",
        id: "scope",
        cell: ({ row }) => (
          <div className="text-[0.8rem] text-[var(--ink-soft)]">
            <p>{row.original.product_id ? lookups.maps.product.get(row.original.product_id)?.name ?? "Product" : "Any product"}</p>
            <p className="text-[0.72rem] text-[var(--muted)]">
              {row.original.contract_id ? `Contract ${lookups.maps.contract.get(row.original.contract_id)?.contract_number ?? row.original.contract_id.slice(0, 8)}` : "All contracts"}
            </p>
            <p className="text-[0.72rem] text-[var(--muted)]">
              {row.original.branch_id ? lookups.maps.branch.get(row.original.branch_id)?.name ?? "Branch" : "Organization-wide"}
            </p>
          </div>
        ),
      },
      { header: "Requirements", accessorKey: "requirement_count", cell: ({ row }) => <span className="tabular">{row.original.requirement_count}</span> },
      {
        header: "Effective",
        id: "effective",
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-[0.78rem] text-[var(--ink-soft)]">
            {row.original.effective_from?.slice(0, 10)}
            {row.original.effective_to ? ` → ${row.original.effective_to.slice(0, 10)}` : " → open"}
          </span>
        ),
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
    ],
    [lookups],
  );

  return (
    <div>
      <DataTable
        data={list.data ?? []}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => setDetailId(row.id)}
        getRowId={(row) => row.id}
        emptyTitle="No quality specifications"
        emptyDescription="A specification defines the parameters, acceptance thresholds and deduction policies used to evaluate each inspected commodity."
        emptyAction={
          can("procurement:quality_specifications.manage") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New specification
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            <Select compact value={status} onChange={(event) => setStatus(event.target.value)} className="!w-auto !min-w-[10.5rem]">
              <option value="">All statuses</option>
              {STATUS_OPTIONS.qualityDocument.map((item) => (
                <option key={item} value={item}>
                  {item.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
            {can("procurement:quality_specifications.manage") ? (
              <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                New specification
              </Button>
            ) : null}
          </>
        }
      />

      {createOpen ? (
        <SpecCreateSheet
          onClose={() => setCreateOpen(false)}
          onCreated={(id) => {
            setCreateOpen(false);
            void list.refetch();
            setDetailId(id);
          }}
        />
      ) : null}

      {detailId ? (
        <SpecDetailSheet
          specId={detailId}
          onClose={() => {
            setDetailId(null);
            void list.refetch();
            void queryClient.invalidateQueries({ queryKey: ["lookup", "specifications"] });
          }}
        />
      ) : null}
    </div>
  );
}

interface ReqDraft {
  parameter_id: string;
  reference_value: string;
  min_acceptable: string;
  max_acceptable: string;
  warning_threshold: string;
  rejection_threshold: string;
  required: boolean;
  deduction_policy_id: string;
}

const emptyReq: ReqDraft = {
  parameter_id: "",
  reference_value: "",
  min_acceptable: "",
  max_acceptable: "",
  warning_threshold: "",
  rejection_threshold: "",
  required: true,
  deduction_policy_id: "",
};

function RequirementFields({
  value,
  onChange,
  parameters,
}: {
  value: ReqDraft;
  onChange: (next: ReqDraft) => void;
  parameters: any[];
}) {
  return (
    <div className="space-y-3">
      <Field label="Parameter" required>
        <Select value={value.parameter_id} onChange={(event) => onChange({ ...value, parameter_id: event.target.value })}>
          <option value="">Select parameter…</option>
          {parameters.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name} ({p.code})
            </option>
          ))}
        </Select>
      </Field>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <Field label="Reference value">
          <Input type="number" step="any" value={value.reference_value} onChange={(event) => onChange({ ...value, reference_value: event.target.value })} />
        </Field>
        <Field label="Min acceptable">
          <Input type="number" step="any" value={value.min_acceptable} onChange={(event) => onChange({ ...value, min_acceptable: event.target.value })} />
        </Field>
        <Field label="Max acceptable">
          <Input type="number" step="any" value={value.max_acceptable} onChange={(event) => onChange({ ...value, max_acceptable: event.target.value })} />
        </Field>
        <Field label="Warning threshold">
          <Input type="number" step="any" value={value.warning_threshold} onChange={(event) => onChange({ ...value, warning_threshold: event.target.value })} />
        </Field>
        <Field label="Rejection threshold">
          <Input type="number" step="any" value={value.rejection_threshold} onChange={(event) => onChange({ ...value, rejection_threshold: event.target.value })} />
        </Field>
      </div>
      <label className="flex items-center gap-2 text-[0.82rem] font-medium text-[var(--ink-soft)]">
        <input
          type="checkbox"
          className="size-4 accent-[var(--primary)]"
          checked={value.required}
          onChange={(event) => onChange({ ...value, required: event.target.checked })}
        />
        Mandatory for evaluation
      </label>
    </div>
  );
}

function SpecCreateSheet({ onClose, onCreated }: { onClose: () => void; onCreated: (id: string) => void }) {
  const { branchId } = useBranch();
  const lookups = useLookups();
  const [code, setCode] = useState("");
  const [description, setDescription] = useState("");
  const [branch, setBranch] = useState(branchId ?? "");
  const [contractId, setContractId] = useState("");
  const [productId, setProductId] = useState("");
  const [packagingPolicyId, setPackagingPolicyId] = useState("");
  const [effectiveFrom, setEffectiveFrom] = useState(todayInput());
  const [effectiveTo, setEffectiveTo] = useState("");
  const [reqs, setReqs] = useState<ReqDraft[]>([{ ...emptyReq }]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const update = (index: number, next: ReqDraft) => setReqs((prev) => prev.map((item, i) => (i === index ? next : item)));

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const parse = (v: string) => (v.trim() === "" ? null : v.trim());
      const body = {
        code: code.trim(),
        effective_from: effectiveFrom,
        effective_to: effectiveTo || null,
        branch_id: branch || null,
        description: description || null,
        contract_id: contractId || null,
        product_id: productId || null,
        packaging_policy_id: packagingPolicyId || null,
        requirements: reqs
          .filter((r) => r.parameter_id)
          .map((r) => ({
            parameter_id: r.parameter_id,
            reference_value: parse(r.reference_value),
            min_acceptable: parse(r.min_acceptable),
            max_acceptable: parse(r.max_acceptable),
            warning_threshold: parse(r.warning_threshold),
            rejection_threshold: parse(r.rejection_threshold),
            required: r.required,
            deduction_policy_id: r.deduction_policy_id || null,
          })),
      };
      const created = await api.post<any>("/procurement/quality-specifications", { body });
      toast.success("Specification drafted", { description: `${body.code} v${created.specification?.spec_version ?? 1}` });
      onCreated((created.specification ?? created).id);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const policies = lookups.policies.filter((p) => ["draft", "approved", "active"].includes(p.status));

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title="Draft a quality specification"
      description="Define where the spec applies, its validity window and the parameter requirements. It must be approved and activated before inspections can use it."
      size="xl"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!code.trim() || !effectiveFrom} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Save draft
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Specification code" required>
            <Input value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} placeholder="e.g. PADDY-BASMATI-STD" className="mono" />
          </Field>
          <Field label="Branch" hint="Leave blank for an organization-wide specification.">
            <Select value={branch} onChange={(event) => setBranch(event.target.value)}>
              <option value="">Organization-wide</option>
              {lookups.branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.code} · {b.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Product" hint="Blank applies to any product.">
            <Select
              value={productId}
              onChange={(event) => {
                setProductId(event.target.value);
                setSpecId("");
              }}
            >
              <option value="">Any product</option>
              {lookups.products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Contract" hint="Blank applies to all contracts.">
            <Select value={contractId} onChange={(event) => setContractId(event.target.value)}>
              <option value="">All contracts</option>
              {lookups.contracts.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.contract_number}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Effective from" required>
            <Input type="date" value={effectiveFrom} onChange={(event) => setEffectiveFrom(event.target.value)} />
          </Field>
          <Field label="Effective to" hint="Leave blank for open-ended validity.">
            <Input type="date" value={effectiveTo} onChange={(event) => setEffectiveTo(event.target.value)} />
          </Field>
          <Field label="Packaging deduction policy" className="sm:col-span-2">
            <Select value={packagingPolicyId} onChange={(event) => setPackagingPolicyId(event.target.value)}>
              <option value="">None</option>
              {policies
                .filter((p) => p.policy_type === "packaging_tare" || p.policy_type === "fixed_mass_deduction")
                .map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.code} v{p.policy_version} · {POLICY_LABELS[p.policy_type] ?? p.policy_type}
                  </option>
                ))}
            </Select>
          </Field>
        </FormGrid>
        <Field label="Description">
          <Textarea rows={2} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="Purpose, grade and any guidance for lab technicians…" />
        </Field>

        <FormSection title="Parameter requirements" description="Each required parameter needs an observation before an inspection can be evaluated.">
          <div className="space-y-3">
            {reqs.map((req, index) => (
              <div key={index} className="rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
                <div className="mb-3 flex items-center justify-between">
                  <p className="text-[0.78rem] font-bold uppercase tracking-wide text-[var(--muted)]">Requirement {index + 1}</p>
                  {reqs.length > 1 ? (
                    <IconButton label="Remove requirement" size="icon-sm" onClick={() => setReqs((prev) => prev.filter((_, i) => i !== index))}>
                      <Trash2 className="size-3.5" />
                    </IconButton>
                  ) : null}
                </div>
                <RequirementFields value={req} onChange={(next) => update(index, next)} parameters={lookups.parameters} />
              </div>
            ))}
            <Button size="sm" variant="secondary" leftIcon={<Plus className="size-3.5" />} onClick={() => setReqs((prev) => [...prev, { ...emptyReq }])}>
              Add requirement
            </Button>
          </div>
        </FormSection>
      </div>
    </Sheet>
  );
}

function SpecDetailSheet({ specId, onClose }: { specId: string; onClose: () => void }) {
  const { can } = usePermissions();
  const lookups = useLookups();
  const queryClient = useQueryClient();
  const [reqSheet, setReqSheet] = useState<{ edit?: any } | null>(null);
  const [retireOpen, setRetireOpen] = useState(false);
  const [editOpen, setEditOpen] = useState(false);

  const detail = useQuery({
    queryKey: ["quality-specification", specId],
    queryFn: () => api.get<any>(`/procurement/quality-specifications/${specId}`),
    enabled: !!specId,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["quality-specification", specId] });
    void queryClient.invalidateQueries({ queryKey: ["quality-specifications"] });
    void queryClient.invalidateQueries({ queryKey: ["lookup", "specifications"] });
  };

  const act = async (path: string, body?: unknown, requireVersion = true) => {
    await api.post(`/procurement/quality-specifications/${specId}/${path}`, {
      body: body ?? undefined,
      query: requireVersion && spec ? { expected_version: spec.version } : undefined,
    });
    refresh();
  };

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Specification" size="xl">
        <div className="skeleton h-64 rounded-2xl" />
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Specification" size="xl">
        <ProblemAlert error={detail.error ?? new Error("Specification not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const { specification: spec, requirements = [] } = detail.data;
  const editable = spec.status === "draft" && can("procurement:quality_specifications.manage");
  const canApprove = spec.status === "draft" && can("procurement:quality_specifications.approve");
  const canActivate = spec.status === "approved" && can("procurement:quality_specifications.approve");
  const canRetire = spec.status === "active" && can("procurement:quality_specifications.approve");

  const deleteReq = async (reqId: string) => {
    await api.delete(`/procurement/quality-specifications/${specId}/requirements/${reqId}`, {
      query: { expected_version: spec.version },
    });
    refresh();
    toast.success("Requirement removed");
  };

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          <span className="mono">{spec.code}</span>
          <span className="text-[var(--muted)]">v{spec.spec_version}</span>
          <StatusBadge status={spec.status} />
        </span>
      }
      description={spec.description || "Quality specification and its parameter requirements."}
      size="xl"
    >
      <div className="space-y-5">
        <div className="flex flex-wrap gap-2">
          {editable && can("procurement:quality_specifications.manage") ? (
            <Button size="sm" variant="secondary" onClick={() => setEditOpen(true)}>
              Edit details
            </Button>
          ) : null}
          {editable && can("procurement:quality_specifications.manage") ? (
            <Button size="sm" variant="primary" leftIcon={<Plus className="size-3.5" />} onClick={() => setReqSheet({})}>
              Add requirement
            </Button>
          ) : null}
          {canApprove ? (
            <Button size="sm" variant="primary" leftIcon={<CheckCircle2 className="size-3.5" />} onClick={() => void act("approve").then(() => toast.success("Specification approved"))}>
              Approve
            </Button>
          ) : null}
          {canActivate ? (
            <Button size="sm" variant="primary" leftIcon={<CheckCircle2 className="size-3.5" />} onClick={() => void act("activate").then(() => toast.success("Specification activated"))}>
              Activate
            </Button>
          ) : null}
          {can("procurement:quality_specifications.manage") && ["draft", "approved", "active", "retired"].includes(spec.status) ? (
            <Button size="sm" variant="secondary" onClick={() => void act("new-version", undefined, false).then(() => toast.success("New editable version created"))}>
              New version
            </Button>
          ) : null}
          {canRetire ? (
            <Button size="sm" variant="ghost" leftIcon={<XCircle className="size-3.5" />} onClick={() => setRetireOpen(true)}>
              Retire
            </Button>
          ) : null}
        </div>

        {spec.status === "retired" ? (
          <InlineNote tone="amber">
            Retired {fmtDateTime(spec.retired_at)} — {spec.retire_reason}
          </InlineNote>
        ) : null}
        {spec.status === "active" ? (
          <InlineNote tone="pine">Active since {fmtDateTime(spec.activated_at)}. New inspections snapshot this version and its requirements.</InlineNote>
        ) : null}

        <Card className="p-5">
          <SectionLabel>Scope & validity</SectionLabel>
          <KeyValue
            className="mt-4"
            columns={3}
            items={[
              { label: "Branch", value: spec.branch_id ? <BranchLabel branchId={spec.branch_id} lookups={lookups} /> : "Organization-wide" },
              { label: "Product", value: spec.product_id ? lookups.maps.product.get(spec.product_id)?.name ?? spec.product_id.slice(0, 8) : "Any product" },
              { label: "Contract", value: spec.contract_id ? lookups.maps.contract.get(spec.contract_id)?.contract_number ?? spec.contract_id.slice(0, 8) : "All contracts" },
              { label: "Effective from", value: spec.effective_from?.slice(0, 10) ?? "—" },
              { label: "Effective to", value: spec.effective_to?.slice(0, 10) ?? "Open-ended" },
              { label: "Packaging policy", value: spec.packaging_policy_id ? lookups.maps.policy.get(spec.packaging_policy_id)?.code ?? spec.packaging_policy_id.slice(0, 8) : "None" },
              { label: "Version", value: <span className="mono">v{spec.version}</span> },
              { label: "Approved", value: spec.approved_at ? fmtDateTime(spec.approved_at) : "Not approved" },
              { label: "Activated", value: spec.activated_at ? fmtDateTime(spec.activated_at) : "Not active" },
            ]}
          />
        </Card>

        <div>
          <SectionLabel>Requirements ({requirements.length})</SectionLabel>
          {requirements.length === 0 ? (
            <EmptyState compact icon={ClipboardCheck} title="No requirements yet" description="Add at least one parameter requirement before approval." />
          ) : (
            <div className="mt-3 space-y-2.5">
              {requirements.map((req: any) => (
                <div key={req.id} className="rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="text-[0.88rem] font-semibold text-[var(--ink)]">
                        {req.sequence_no}. {req.parameter_name}
                        <span className="mono ml-2 text-[0.72rem] font-normal text-[var(--muted)]">{req.parameter_code}</span>
                        {req.required ? (
                          <span className="ml-2 rounded-full bg-[var(--primary-soft)] px-2 py-0.5 text-[0.75rem] font-bold uppercase tracking-wide text-[var(--primary)]">Required</span>
                        ) : null}
                      </p>
                      <div className="mt-2 grid grid-cols-2 gap-x-5 gap-y-1.5 text-[0.78rem] sm:grid-cols-5">
                        {[
                          ["Reference", req.reference_value],
                          ["Min acceptable", req.min_acceptable],
                          ["Max acceptable", req.max_acceptable],
                          ["Warning", req.warning_threshold],
                          ["Rejection", req.rejection_threshold],
                        ].map(([label, val]) => (
                          <div key={label as string}>
                            <p className="text-[0.75rem] font-bold uppercase tracking-wide text-[var(--muted)]">{label}</p>
                            <p className="tabular mt-0.5 font-semibold text-[var(--ink)]">{val !== null && val !== undefined ? fmtDecimal(val, 4) : "—"}</p>
                          </div>
                        ))}
                      </div>
                      {req.deduction_policy_code ? (
                        <p className="mt-2 text-[0.74rem] text-[var(--muted)]">
                          Deduction policy: <span className="mono font-semibold text-[var(--info)]">{req.deduction_policy_code} v{req.deduction_policy_version}</span>
                        </p>
                      ) : null}
                    </div>
                    {editable ? (
                      <div className="flex gap-1">
                        <IconButton label="Edit requirement" size="icon-sm" onClick={() => setReqSheet({ edit: req })}>
                          <SlidersHorizontal className="size-3.5" />
                        </IconButton>
                        <IconButton label="Remove requirement" size="icon-sm" onClick={() => void deleteReq(req.id).catch((err) => toast.error(errorMessage(err)))}>
                          <Trash2 className="size-3.5" />
                        </IconButton>
                      </div>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {reqSheet ? (
        <RequirementSheet
          specId={specId}
          version={spec.version}
          existing={reqSheet.edit}
          policies={lookups.policies.filter((p) => p.status !== "retired")}
          parameters={lookups.parameters}
          onClose={() => setReqSheet(null)}
          onSaved={() => {
            setReqSheet(null);
            refresh();
          }}
        />
      ) : null}

      {editOpen ? (
        <SpecEditSheet
          spec={spec}
          onClose={() => setEditOpen(false)}
          onSaved={() => {
            setEditOpen(false);
            refresh();
          }}
        />
      ) : null}

      <ActionDialog
        open={retireOpen}
        onOpenChange={setRetireOpen}
        title="Retire this specification?"
        description="Retired specifications can no longer be used for new evaluations. Existing decisions remain valid and evidence is preserved."
        confirmLabel="Retire specification"
        tone="danger"
        requireReason
        onConfirm={async (reason) => {
          await act("retire", { reason });
          toast.success("Specification retired");
        }}
      />
    </Sheet>
  );
}

function RequirementSheet({
  specId,
  version,
  existing,
  policies,
  parameters,
  onClose,
  onSaved,
}: {
  specId: string;
  version: number;
  existing?: any;
  policies: any[];
  parameters: any[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [draft, setDraft] = useState<ReqDraft>({
    parameter_id: existing?.parameter_id ?? "",
    reference_value: existing?.reference_value !== null && existing?.reference_value !== undefined ? String(existing.reference_value) : "",
    min_acceptable: existing?.min_acceptable !== null && existing?.min_acceptable !== undefined ? String(existing.min_acceptable) : "",
    max_acceptable: existing?.max_acceptable !== null && existing?.max_acceptable !== undefined ? String(existing.max_acceptable) : "",
    warning_threshold: existing?.warning_threshold !== null && existing?.warning_threshold !== undefined ? String(existing.warning_threshold) : "",
    rejection_threshold: existing?.rejection_threshold !== null && existing?.rejection_threshold !== undefined ? String(existing.rejection_threshold) : "",
    required: existing?.required ?? true,
    deduction_policy_id: existing?.deduction_policy_id ?? "",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const parse = (v: string) => (v.trim() === "" ? null : v.trim());
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const body: Record<string, unknown> = {
        parameter_id: draft.parameter_id,
        reference_value: parse(draft.reference_value),
        min_acceptable: parse(draft.min_acceptable),
        max_acceptable: parse(draft.max_acceptable),
        warning_threshold: parse(draft.warning_threshold),
        rejection_threshold: parse(draft.rejection_threshold),
        required: draft.required,
        deduction_policy_id: draft.deduction_policy_id || null,
      };
      if (existing) {
        await api.patch(`/procurement/quality-specifications/${specId}/requirements/${existing.id}`, {
          body,
          query: { expected_version: version },
        });
        toast.success("Requirement updated");
      } else {
        await api.post(`/procurement/quality-specifications/${specId}/requirements`, {
          body,
          query: { expected_version: version },
        });
        toast.success("Requirement added");
      }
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
      title={existing ? "Edit requirement" : "Add requirement"}
      description="Thresholds are expressed in the parameter's native unit. Evaluation applies them in specification order."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!draft.parameter_id} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            {existing ? "Save requirement" : "Add requirement"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <RequirementFields value={draft} onChange={setDraft} parameters={parameters} />
        <Field label="Deduction policy" hint="Optional commercial deduction applied when this parameter drives a deduction.">
          <Select value={draft.deduction_policy_id} onChange={(event) => setDraft({ ...draft, deduction_policy_id: event.target.value })}>
            <option value="">None</option>
            {policies.map((p) => (
              <option key={p.id} value={p.id}>
                {p.code} v{p.policy_version} · {POLICY_LABELS[p.policy_type] ?? p.policy_type}
              </option>
            ))}
          </Select>
        </Field>
      </div>
    </Sheet>
  );
}

function SpecEditSheet({ spec, onClose, onSaved }: { spec: any; onClose: () => void; onSaved: () => void }) {
  const lookups = useLookups();
  const [description, setDescription] = useState(spec.description ?? "");
  const [branch, setBranch] = useState(spec.branch_id ?? "");
  const [productId, setProductId] = useState(spec.product_id ?? "");
  const [contractId, setContractId] = useState(spec.contract_id ?? "");
  const [packagingPolicyId, setPackagingPolicyId] = useState(spec.packaging_policy_id ?? "");
  const [effectiveFrom, setEffectiveFrom] = useState(spec.effective_from?.slice(0, 10) ?? "");
  const [effectiveTo, setEffectiveTo] = useState(spec.effective_to?.slice(0, 10) ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.patch(`/procurement/quality-specifications/${spec.id}`, {
        query: { expected_version: spec.version },
        body: {
          branch_id: branch || null,
          description: description || null,
          contract_id: contractId || null,
          product_id: productId || null,
          packaging_policy_id: packagingPolicyId || null,
          effective_from: effectiveFrom,
          effective_to: effectiveTo || null,
        },
      });
      toast.success("Specification updated");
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
      title={`Edit ${spec.code}`}
      description="Draft specifications remain editable until approved."
      size="lg"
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
        <Field label="Description">
          <Textarea rows={2} value={description} onChange={(event) => setDescription(event.target.value)} />
        </Field>
        <FormGrid cols={2}>
          <Field label="Branch">
            <Select value={branch} onChange={(event) => setBranch(event.target.value)}>
              <option value="">Organization-wide</option>
              {lookups.branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.code} · {b.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Product">
            <Select
              value={productId}
              onChange={(event) => {
                setProductId(event.target.value);
                setSpecId("");
              }}
            >
              <option value="">Any product</option>
              {lookups.products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Contract">
            <Select value={contractId} onChange={(event) => setContractId(event.target.value)}>
              <option value="">All contracts</option>
              {lookups.contracts.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.contract_number}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Packaging policy">
            <Select value={packagingPolicyId} onChange={(event) => setPackagingPolicyId(event.target.value)}>
              <option value="">None</option>
              {lookups.policies.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code} v{p.policy_version}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Effective from">
            <Input type="date" value={effectiveFrom} onChange={(event) => setEffectiveFrom(event.target.value)} />
          </Field>
          <Field label="Effective to">
            <Input type="date" value={effectiveTo} onChange={(event) => setEffectiveTo(event.target.value)} />
          </Field>
        </FormGrid>
      </div>
    </Sheet>
  );
}

/* ========================================================================== */
/*  Deduction policies                                                         */
/* ========================================================================== */

function PoliciesTab() {
  const { branchId } = useBranch();
  const { can } = usePermissions();
  const lookups = useLookups();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["quality-deduction-policies", branchId, status],
    queryFn: () =>
      api.get<any[]>("/procurement/quality-deduction-policies", {
        query: { branch_id: branchId ?? undefined, status: status || undefined, limit: 200 },
      }),
    enabled: can("procurement:quality_specifications.read"),
  });

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Policy",
        accessorKey: "code",
        cell: ({ row }) => (
          <div>
            <p className="mono text-[0.84rem] font-semibold text-[var(--ink)]">
              {row.original.code} <span className="text-[var(--muted)]">v{row.original.policy_version}</span>
            </p>
            <p className="mt-0.5 truncate text-[0.72rem] text-[var(--muted)]">{row.original.description || "No description"}</p>
          </div>
        ),
      },
      {
        header: "Type",
        accessorKey: "policy_type",
        cell: ({ row }) => (
          <div className="text-[0.8rem]">
            <p className="font-medium text-[var(--ink)]">{POLICY_LABELS[row.original.policy_type] ?? row.original.policy_type}</p>
            <p className="text-[0.72rem] text-[var(--muted)]">
              {row.original.parameter_id ? lookups.maps.parameter.get(row.original.parameter_id)?.name ?? "Parameter" : "No parameter"}
            </p>
            <p className="text-[0.72rem] text-[var(--muted)]">
              {row.original.branch_id ? lookups.maps.branch.get(row.original.branch_id)?.name ?? "Branch" : "Organization-wide"}
            </p>
          </div>
        ),
      },
      {
        header: "Basis / affects",
        id: "basis",
        cell: ({ row }) => (
          <div className="text-[0.78rem] text-[var(--ink-soft)]">
            <p>{QUALITY_BASIS_LABELS[row.original.calculation_basis] ?? row.original.calculation_basis}</p>
            <p className="text-[0.72rem] text-[var(--muted)]">{AFFECTS_LABELS[row.original.affects] ?? row.original.affects}</p>
          </div>
        ),
      },
      {
        header: "Effective",
        id: "effective",
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-[0.78rem] text-[var(--ink-soft)]">
            {row.original.effective_from?.slice(0, 10)}
            {row.original.effective_to ? ` → ${row.original.effective_to.slice(0, 10)}` : " → open"}
          </span>
        ),
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
    ],
    [lookups],
  );

  return (
    <div>
      <DataTable
        data={list.data ?? []}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => setDetailId(row.id)}
        getRowId={(row) => row.id}
        emptyTitle="No deduction policies"
        emptyDescription="Deduction policies translate lab measurements into commercial or physical quantity adjustments — moisture, impurities, fixed mass or packaging tare."
        emptyAction={
          can("procurement:quality_specifications.manage") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New policy
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            <Select compact value={status} onChange={(event) => setStatus(event.target.value)} className="!w-auto !min-w-[10.5rem]">
              <option value="">All statuses</option>
              {STATUS_OPTIONS.qualityDocument.map((item) => (
                <option key={item} value={item}>
                  {item.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
            {can("procurement:quality_specifications.manage") ? (
              <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                New policy
              </Button>
            ) : null}
          </>
        }
      />

      {createOpen ? (
        <PolicySheet
          onClose={() => setCreateOpen(false)}
          onSaved={(id) => {
            setCreateOpen(false);
            void list.refetch();
            setDetailId(id);
          }}
        />
      ) : null}

      {detailId ? (
        <PolicyDetailSheet
          policyId={detailId}
          onClose={() => {
            setDetailId(null);
            void list.refetch();
            void queryClient.invalidateQueries({ queryKey: ["lookup", "policies"] });
          }}
        />
      ) : null}
    </div>
  );
}

function PolicyFields({
  draft,
  setDraft,
  lookups,
  editing = true,
}: {
  draft: Record<string, any>;
  setDraft: (next: Record<string, any>) => void;
  lookups: ReturnType<typeof useLookups>;
  editing?: boolean;
}) {
  const type = draft.policy_type;
  const needsParam = ["moisture_direct_percentage_point", "dry_matter_equivalent", "impurity_percentage"].includes(type);
  const needsRef = ["moisture_direct_percentage_point", "dry_matter_equivalent", "impurity_percentage"].includes(type);
  const needsFixed = type === "fixed_mass_deduction";
  const needsTare = type === "packaging_tare";
  return (
    <div className="space-y-4">
      <FormGrid cols={2}>
        <Field label="Policy code" required>
          <Input value={draft.code} onChange={(event) => setDraft({ ...draft, code: event.target.value.toUpperCase() })} disabled={!editing} placeholder="e.g. MOIST-DEDUCT" className="mono" />
        </Field>
        <Field label="Policy type" required>
          <Select value={draft.policy_type} onChange={(event) => setDraft({ ...draft, policy_type: event.target.value })} disabled={!editing}>
            <option value="">Select type…</option>
            {QUALITY_POLICY_TYPES.map((item) => (
              <option key={item} value={item}>
                {POLICY_LABELS[item]}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Calculation basis" required>
          <Select value={draft.calculation_basis} onChange={(event) => setDraft({ ...draft, calculation_basis: event.target.value })}>
            <option value="">Select basis…</option>
            {QUALITY_CALCULATION_BASES.map((item) => (
              <option key={item} value={item}>
                {QUALITY_BASIS_LABELS[item]}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Affects" required>
          <Select value={draft.affects} onChange={(event) => setDraft({ ...draft, affects: event.target.value })}>
            <option value="">Select scope…</option>
            {QUALITY_AFFECTS.map((item) => (
              <option key={item} value={item}>
                {AFFECTS_LABELS[item]}
              </option>
            ))}
          </Select>
        </Field>
        {needsParam ? (
          <Field label="Parameter" required hint="The measured parameter that drives this deduction.">
            <Select value={draft.parameter_id} onChange={(event) => setDraft({ ...draft, parameter_id: event.target.value })}>
              <option value="">Select parameter…</option>
              {lookups.parameters.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.code})
                </option>
              ))}
            </Select>
          </Field>
        ) : null}
        {needsRef ? (
          <Field label="Reference value" hint="Value at/below which no deduction applies (e.g. 12% standard moisture).">
            <Input type="number" step="any" value={draft.reference_value} onChange={(event) => setDraft({ ...draft, reference_value: event.target.value })} />
          </Field>
        ) : null}
        {needsFixed ? (
          <Field label="Fixed mass deduction (kg)" required>
            <Input type="number" step="any" value={draft.fixed_mass_kg} onChange={(event) => setDraft({ ...draft, fixed_mass_kg: event.target.value })} />
          </Field>
        ) : null}
        {needsTare ? (
          <Field label="Tare per package (kg)" required>
            <Input type="number" step="any" value={draft.tare_per_package_kg} onChange={(event) => setDraft({ ...draft, tare_per_package_kg: event.target.value })} />
          </Field>
        ) : null}
        <Field label="Branch" hint="Blank applies organization-wide.">
          <Select value={draft.branch_id} onChange={(event) => setDraft({ ...draft, branch_id: event.target.value })}>
            <option value="">Organization-wide</option>
            {lookups.branches.map((b) => (
              <option key={b.id} value={b.id}>
                {b.code} · {b.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Effective from" required>
          <Input type="date" value={draft.effective_from} onChange={(event) => setDraft({ ...draft, effective_from: event.target.value })} />
        </Field>
        <Field label="Effective to">
          <Input type="date" value={draft.effective_to} onChange={(event) => setDraft({ ...draft, effective_to: event.target.value })} />
        </Field>
        <Field label="Rounding scale" hint="Decimal places for deduction quantity.">
          <Input type="number" min="0" max="6" value={draft.rounding_scale} onChange={(event) => setDraft({ ...draft, rounding_scale: event.target.value })} />
        </Field>
      </FormGrid>
      <Field label="Description">
        <Textarea rows={2} value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} />
      </Field>
    </div>
  );
}

function parseNullable(v: any) {
  if (v === "" || v === null || v === undefined) return null;
  return v;
}

function PolicySheet({
  existing,
  onClose,
  onSaved,
}: {
  existing?: any;
  onClose: () => void;
  onSaved: (id: string) => void;
}) {
  const lookups = useLookups();
  const { branchId: currentBranch } = useBranch();
  const [draft, setDraft] = useState<Record<string, any>>(
    existing
      ? {
          code: existing.code,
          policy_type: existing.policy_type,
          calculation_basis: existing.calculation_basis,
          affects: existing.affects,
          parameter_id: existing.parameter_id ?? "",
          reference_value: existing.reference_value ?? "",
          fixed_mass_kg: existing.fixed_mass_kg ?? "",
          tare_per_package_kg: existing.tare_per_package_kg ?? "",
          branch_id: existing.branch_id ?? "",
          effective_from: existing.effective_from?.slice(0, 10) ?? todayInput(),
          effective_to: existing.effective_to?.slice(0, 10) ?? "",
          rounding_scale: existing.rounding_scale ?? 3,
          description: existing.description ?? "",
        }
      : {
          code: "",
          policy_type: "",
          calculation_basis: "original_net_load",
          affects: "",
          parameter_id: "",
          reference_value: "",
          fixed_mass_kg: "",
          tare_per_package_kg: "",
          branch_id: currentBranch ?? "",
          effective_from: todayInput(),
          effective_to: dateDaysFromNow(365),
          rounding_scale: 3,
          description: "",
        },
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const body: Record<string, unknown> = {
        policy_type: draft.policy_type,
        parameter_id: draft.parameter_id || null,
        reference_value: parseNullable(draft.reference_value),
        calculation_basis: draft.calculation_basis,
        fixed_mass_kg: parseNullable(draft.fixed_mass_kg),
        tare_per_package_kg: parseNullable(draft.tare_per_package_kg),
        rounding_scale: Number(draft.rounding_scale),
        affects: draft.affects,
        branch_id: draft.branch_id || null,
        description: draft.description || null,
        effective_from: draft.effective_from,
        effective_to: draft.effective_to || null,
      };
      if (existing) {
        await api.patch(`/procurement/quality-deduction-policies/${existing.id}`, {
          body,
          query: { expected_version: existing.version },
        });
        toast.success("Policy updated");
        onSaved(existing.id);
      } else {
        const created = await api.post<any>("/procurement/quality-deduction-policies", { body: { code: draft.code.trim(), ...body } });
        toast.success("Deduction policy drafted", { description: `${created.code} v${created.policy_version}` });
        onSaved(created.id);
      }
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
      title={existing ? `Edit ${existing.code}` : "Draft deduction policy"}
      description="Only draft policies can be edited. Later changes create a new version while approved versions remain reproducible for historical evaluations."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            loading={busy}
            disabled={!draft.policy_type || !draft.calculation_basis || !draft.affects || !draft.effective_from || (!existing && !draft.code.trim())}
            leftIcon={<Save className="size-4" />}
            onClick={() => void submit()}
          >
            {existing ? "Save changes" : "Save draft"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <PolicyFields draft={draft} setDraft={setDraft} lookups={lookups} editing={!existing} />
      </div>
    </Sheet>
  );
}

function PolicyDetailSheet({ policyId, onClose }: { policyId: string; onClose: () => void }) {
  const { can } = usePermissions();
  const lookups = useLookups();
  const queryClient = useQueryClient();
  const [editOpen, setEditOpen] = useState(false);
  const [retireOpen, setRetireOpen] = useState(false);
  const detail = useQuery({
    queryKey: ["quality-deduction-policy", policyId],
    queryFn: () => api.get<any>(`/procurement/quality-deduction-policies/${policyId}`),
    enabled: !!policyId,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["quality-deduction-policy", policyId] });
    void queryClient.invalidateQueries({ queryKey: ["quality-deduction-policies"] });
    void queryClient.invalidateQueries({ queryKey: ["lookup", "policies"] });
  };

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Deduction policy" size="lg">
        <div className="skeleton h-64 rounded-2xl" />
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Deduction policy" size="lg">
        <ProblemAlert error={detail.error ?? new Error("Policy not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const policy = detail.data;
  const act = async (path: string, body?: unknown, withVersion = true) => {
    await api.post(`/procurement/quality-deduction-policies/${policyId}/${path}`, {
      body: body ?? undefined,
      query: withVersion ? { expected_version: policy.version } : undefined,
    });
    refresh();
  };

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          <span className="mono">{policy.code}</span>
          <span className="text-[var(--muted)]">v{policy.policy_version}</span>
          <StatusBadge status={policy.status} />
        </span>
      }
      description={policy.description || "Versioned deduction policy."}
      size="lg"
    >
      <div className="space-y-5">
        <div className="flex flex-wrap gap-2">
          {policy.status === "draft" && can("procurement:quality_specifications.manage") ? (
            <Button size="sm" variant="secondary" onClick={() => setEditOpen(true)}>
              Edit policy
            </Button>
          ) : null}
          {policy.status === "draft" && can("procurement:quality_specifications.approve") ? (
            <Button size="sm" variant="primary" leftIcon={<CheckCircle2 className="size-3.5" />} onClick={() => void act("approve").then(() => toast.success("Policy approved"))}>
              Approve
            </Button>
          ) : null}
          {policy.status === "approved" && can("procurement:quality_specifications.approve") ? (
            <Button size="sm" variant="primary" leftIcon={<CheckCircle2 className="size-3.5" />} onClick={() => void act("activate").then(() => toast.success("Policy activated"))}>
              Activate
            </Button>
          ) : null}
          {can("procurement:quality_specifications.manage") && ["draft", "approved", "active", "retired"].includes(policy.status) ? (
            <Button size="sm" variant="secondary" onClick={() => void act("new-version", undefined, false).then(() => toast.success("New editable version created"))}>
              New version
            </Button>
          ) : null}
          {policy.status === "active" && can("procurement:quality_specifications.approve") ? (
            <Button size="sm" variant="ghost" leftIcon={<XCircle className="size-3.5" />} onClick={() => setRetireOpen(true)}>
              Retire
            </Button>
          ) : null}
        </div>

        {policy.status === "retired" ? (
          <InlineNote tone="amber">
            Retired {fmtDateTime(policy.retired_at)} — {policy.retire_reason}
          </InlineNote>
        ) : null}

        <Card className="p-5">
          <SectionLabel>Policy definition</SectionLabel>
          <KeyValue
            className="mt-4"
            columns={2}
            items={[
              { label: "Policy type", value: POLICY_LABELS[policy.policy_type] ?? policy.policy_type },
              { label: "Parameter", value: policy.parameter_id ? lookups.maps.parameter.get(policy.parameter_id)?.name ?? policy.parameter_id.slice(0, 8) : "Not parameter-driven" },
              { label: "Calculation basis", value: QUALITY_BASIS_LABELS[policy.calculation_basis] ?? policy.calculation_basis },
              { label: "Affects", value: AFFECTS_LABELS[policy.affects] ?? policy.affects },
              { label: "Reference value", value: policy.reference_value !== null ? fmtDecimal(policy.reference_value, 4) : "—" },
              { label: "Fixed mass deduction", value: policy.fixed_mass_kg ? `${fmtDecimal(policy.fixed_mass_kg, 3)} kg` : "—" },
              { label: "Tare per package", value: policy.tare_per_package_kg ? `${fmtDecimal(policy.tare_per_package_kg, 3)} kg` : "—" },
              { label: "Rounding", value: `${policy.rounding_scale} dp · ${policy.rounding_mode}` },
              { label: "Branch", value: policy.branch_id ? <BranchLabel branchId={policy.branch_id} lookups={lookups} /> : "Organization-wide" },
              { label: "Effective from", value: policy.effective_from?.slice(0, 10) },
              { label: "Effective to", value: policy.effective_to?.slice(0, 10) ?? "Open-ended" },
              { label: "Version", value: <span className="mono">v{policy.version}</span> },
            ]}
          />
        </Card>
      </div>

      {editOpen ? (
        <PolicySheet
          existing={policy}
          onClose={() => setEditOpen(false)}
          onSaved={() => {
            setEditOpen(false);
            refresh();
          }}
        />
      ) : null}

      <ActionDialog
        open={retireOpen}
        onOpenChange={setRetireOpen}
        title="Retire this deduction policy?"
        description="Retired policies cannot be applied to new evaluations. Previously snapshotted calculations remain reproducible."
        confirmLabel="Retire policy"
        tone="danger"
        requireReason
        onConfirm={async (reason) => {
          await act("retire", { reason });
          toast.success("Policy retired");
        }}
      />
    </Sheet>
  );
}

/* ========================================================================== */
/*  Parameters                                                                 */
/* ========================================================================== */

function ParametersTab() {
  const { can } = usePermissions();
  const [createOpen, setCreateOpen] = useState(false);
  const [edit, setEdit] = useState<any | null>(null);
  const list = useQuery({
    queryKey: ["quality-parameters"],
    queryFn: () => api.get<any[]>("/procurement/quality-parameters", { query: { limit: 200 } }),
  });

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Parameter",
        accessorKey: "name",
        cell: ({ row }) => (
          <div>
            <p className="text-[0.86rem] font-semibold text-[var(--ink)]">{row.original.name}</p>
            <p className="mono mt-0.5 text-[0.72rem] text-[var(--muted)]">{row.original.code}</p>
          </div>
        ),
      },
      {
        header: "Expected range",
        id: "range",
        cell: ({ row }) => (
          <span className="tabular text-[0.82rem] text-[var(--ink-soft)]">
            {fmtDecimal(row.original.min_value, 4)} – {fmtDecimal(row.original.max_value, 4)}
          </span>
        ),
      },
      { header: "Precision", accessorKey: "decimal_places", cell: ({ row }) => <span className="tabular">{row.original.decimal_places} dp</span> },
      { header: "Method", accessorKey: "measurement_method", cell: ({ row }) => <span className="text-[0.8rem] text-[var(--ink-soft)]">{row.original.measurement_method || row.original.description || "—"}</span> },
      { header: "Status", id: "active", cell: ({ row }) => <StatusPill status={row.original.is_active ? "active" : "inactive"} /> },
    ],
    [],
  );

  return (
    <div>
      <DataTable
        data={list.data ?? []}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => can("procurement:quality_specifications.manage") && setEdit(row)}
        getRowId={(row) => row.id}
        emptyTitle="No quality parameters"
        emptyDescription="Parameters define the lab measurements available to specifications and observations — e.g. moisture %, foreign matter %, broken grains %."
        emptyAction={
          can("procurement:quality_specifications.manage") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New parameter
            </Button>
          ) : undefined
        }
        toolbar={
          can("procurement:quality_specifications.manage") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New parameter
            </Button>
          ) : null
        }
      />

      {createOpen ? (
        <ParameterSheet
          onClose={() => setCreateOpen(false)}
          onSaved={() => {
            setCreateOpen(false);
            void list.refetch();
          }}
        />
      ) : null}
      {edit ? (
        <ParameterSheet
          existing={edit}
          onClose={() => setEdit(null)}
          onSaved={() => {
            setEdit(null);
            void list.refetch();
          }}
        />
      ) : null}
    </div>
  );
}

function ParameterSheet({ existing, onClose, onSaved }: { existing?: any; onClose: () => void; onSaved: () => void }) {
  const [code, setCode] = useState(existing?.code ?? "");
  const [name, setName] = useState(existing?.name ?? "");
  const [description, setDescription] = useState(existing?.description ?? "");
  const [minValue, setMinValue] = useState(existing?.min_value !== undefined ? String(existing.min_value) : "0");
  const [maxValue, setMaxValue] = useState(existing?.max_value !== undefined ? String(existing.max_value) : "100");
  const [decimalPlaces, setDecimalPlaces] = useState(String(existing?.decimal_places ?? 2));
  const [method, setMethod] = useState(existing?.measurement_method ?? "");
  const [active, setActive] = useState(existing?.is_active ?? true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      if (existing) {
        await api.patch(`/procurement/quality-parameters/${existing.id}`, {
          body: { name, description: description || null, measurement_method: method || null, is_active: active },
        });
        toast.success("Parameter updated");
      } else {
        await api.post("/procurement/quality-parameters", {
          body: {
            code: code.trim().toUpperCase(),
            name,
            description: description || null,
            min_value: minValue,
            max_value: maxValue,
            decimal_places: Number(decimalPlaces),
            measurement_method: method || null,
          },
        });
        toast.success("Parameter created");
      }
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
      title={existing ? `Edit ${existing.code}` : "New quality parameter"}
      description={existing ? "Code, range and precision are immutable once observations exist; the name and method remain editable." : "Define the measurement scale and expected range for lab observations."}
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!name || (!existing && !code.trim())} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            {existing ? "Save changes" : "Create parameter"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Code" required>
            <Input value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} disabled={!!existing} className="mono" placeholder="e.g. MOISTURE" />
          </Field>
          <Field label="Name" required>
            <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Moisture content" />
          </Field>
          {!existing ? (
            <>
              <Field label="Minimum expected value">
                <Input type="number" step="any" value={minValue} onChange={(event) => setMinValue(event.target.value)} />
              </Field>
              <Field label="Maximum expected value">
                <Input type="number" step="any" value={maxValue} onChange={(event) => setMaxValue(event.target.value)} />
              </Field>
              <Field label="Decimal places" hint="0–6">
                <Input type="number" min="0" max="6" value={decimalPlaces} onChange={(event) => setDecimalPlaces(event.target.value)} />
              </Field>
            </>
          ) : (
            <Field label="Status">
              <Select value={active ? "true" : "false"} onChange={(event) => setActive(event.target.value === "true")}>
                <option value="true">Active</option>
                <option value="false">Inactive</option>
              </Select>
            </Field>
          )}
        </FormGrid>
        <Field label="Measurement method">
          <Input value={method} onChange={(event) => setMethod(event.target.value)} placeholder="e.g. Electronic moisture meter" />
        </Field>
        <Field label="Description">
          <Textarea rows={2} value={description} onChange={(event) => setDescription(event.target.value)} />
        </Field>
      </div>
    </Sheet>
  );
}
