import { useQuery } from "@tanstack/react-query";
import { Plus, Warehouse } from "lucide-react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/Button";
import { EmptyState, ProblemAlert } from "@/components/ui/Feedback";
import { useBranch, usePermissions } from "@/app/providers";
import { api } from "@/lib/api";
import { fmtDateTime, fmtMoney, fmtRelative, sum } from "@/lib/format";

const LIMIT = 200;
type Query = { data?: any[]; error: unknown; isLoading: boolean; refetch: () => unknown };

// A count is only shown once its list has loaded. A full page means there may be more.
function count(query: Query, match: (row: any) => boolean = () => true) {
  if (!query.data) return query.error ? "Error" : query.isLoading ? "…" : "–";
  const n = query.data.filter(match).length;
  return query.data.length >= LIMIT ? `${n}+` : String(n);
}

export function DashboardPage() {
  const { branchId, branch, branches, loading: branchesLoading, error: branchesError } = useBranch();
  const { can } = usePermissions();
  const branchQuery = { branch_id: branchId ?? undefined, limit: 200 };

  const contracts = useQuery({
    queryKey: ["dashboard-contracts", branchId],
    queryFn: () => api.get<any[]>("/procurement/contracts", { query: branchQuery }),
    enabled: can("procurement:contracts.read"),
  });
  const orders = useQuery({
    queryKey: ["dashboard-pos", branchId],
    queryFn: () => api.get<any[]>("/procurement/purchase-orders", { query: branchQuery }),
    enabled: can("procurement:purchase_orders.read"),
  });
  const incomplete = useQuery({
    queryKey: ["dashboard-gate-incomplete", branchId],
    queryFn: () => api.get<any[]>("/procurement/gate-entries/incomplete", { query: branchQuery }),
    enabled: can("procurement:gate_entries.read"),
  });
  const tickets = useQuery({
    queryKey: ["dashboard-tickets", branchId],
    queryFn: () => api.get<any[]>("/procurement/tickets", { query: branchQuery }),
    enabled: can("procurement:weighbridge_tickets.read"),
  });
  const labQueue = useQuery({
    queryKey: ["dashboard-lab", branchId],
    queryFn: () =>
      api.get<any[]>("/procurement/quality-operations/inspections", {
        query: { view: "awaiting_evaluation", branch_id: branchId ?? undefined, limit: 200 },
      }),
    enabled: can("procurement:quality_inspections.read"),
  });
  const reviewQueue = useQuery({
    queryKey: ["dashboard-review", branchId],
    queryFn: () =>
      api.get<any[]>("/procurement/quality-operations/inspections", {
        query: { view: "requires_review", branch_id: branchId ?? undefined, limit: 200 },
      }),
    enabled: can("procurement:quality_inspections.read"),
  });
  const receipts = useQuery({
    queryKey: ["dashboard-receipts", branchId],
    queryFn: () => api.get<any[]>("/procurement/purchase-receipts", { query: { ...branchQuery, status: "posted" } }),
    enabled: can("procurement:purchase_receipts.read"),
  });
  const reconciliations = useQuery({
    queryKey: ["dashboard-recons", branchId],
    queryFn: () => api.get<any[]>("/procurement/reconciliations", { query: branchQuery }),
    enabled: can("procurement:reconciliations.read"),
  });
  const settlements = useQuery({
    queryKey: ["dashboard-settlements", branchId],
    queryFn: () => api.get<any[]>("/procurement/settlement-preparations", { query: branchQuery }),
    enabled: can("procurement:settlement_preparations.read"),
  });
  const audit = useQuery({
    queryKey: ["dashboard-audit", branchId],
    queryFn: () => api.get<any[]>("/audit/events", { query: { branch_id: branchId ?? undefined, limit: 7 } }),
    enabled: can("audit:events.read"),
  });
  const parties = useQuery({
    queryKey: ["dashboard-parties"],
    queryFn: () => api.get<any[]>("/mdm/parties", { query: { limit: 200 } }),
    enabled: can("mdm:parties.read"),
  });

  const isOpen = (t: any) => !["finalized", "voided"].includes(t.status);
  const isReady = (t: any) => t.status === "ready_for_finalization";
  const isDraftRecon = (r: any) => ["draft", "calculated"].includes(r.status);
  const isPrepared = (s: any) => s.status === "prepared";
  const isActive = (o: any) => ["approved", "issued"].includes(o.status);
  const isPending = (d: any) => d.status === "pending_approval";

  const stages = [
    { label: "Gate", to: "/procurement/gate", query: incomplete, value: count(incomplete), note: "vehicles with incomplete visits", perm: "procurement:gate_entries.read" },
    { label: "Weighbridge", to: "/procurement/weighbridge", query: tickets, value: count(tickets, isOpen), note: `open tickets, ${count(tickets, isReady)} ready to finalize`, perm: "procurement:weighbridge_tickets.read" },
    { label: "Lab evaluation", to: "/procurement/quality", query: labQueue, value: count(labQueue), note: "inspections awaiting evaluation", perm: "procurement:quality_inspections.read" },
    { label: "Quality review", to: "/procurement/quality", query: reviewQueue, value: count(reviewQueue), note: "inspections needing review", perm: "procurement:quality_inspections.read" },
    { label: "Receipts", to: "/procurement/receipts", query: receipts, value: count(receipts), note: "posted receipts", perm: "procurement:purchase_receipts.read" },
    { label: "Reconciliation", to: "/procurement/reconciliations", query: reconciliations, value: count(reconciliations, isDraftRecon), note: "draft or calculated", perm: "procurement:reconciliations.read" },
    { label: "Settlement", to: "/procurement/settlements", query: settlements, value: count(settlements, isPrepared), note: "prepared", perm: "procurement:settlement_preparations.read" },
    { label: "Contract approvals", to: "/procurement/contracts", query: contracts, value: count(contracts, isPending), note: "contracts pending approval", perm: "procurement:contracts.read" },
    { label: "Order approvals", to: "/procurement/purchase-orders", query: orders, value: count(orders, isPending), note: "purchase orders pending approval", perm: "procurement:purchase_orders.read" },
  ].filter((stage) => can(stage.perm));

  const failed = stages.find((stage) => stage.query.error);
  const money = (query: Query, match: (row: any) => boolean, field: string) => {
    if (!query.data) return query.error ? "Error" : "…";
    const total = fmtMoney(sum(query.data.filter(match).map((row) => row[field])), "PKR", { compact: true });
    return query.data.length >= LIMIT ? `${total}+` : total;
  };

  const shortcuts = [
    { label: "New contract", to: "/procurement/contracts?new=1", perm: "procurement:contracts.create" },
    { label: "New purchase order", to: "/procurement/purchase-orders?new=1", perm: "procurement:purchase_orders.create" },
    { label: "Register party", to: "/mdm/parties?new=1", perm: "mdm:parties.create" },
    { label: "Add product", to: "/mdm/products?new=1", perm: "mdm:products.create" },
    { label: "CSV import", to: "/mdm/imports", perm: "mdm:imports.create" },
    { label: "Fiscal calendar", to: "/org/fiscal", perm: "fiscal:years.read" },
  ].filter((item) => can(item.perm));

  if (branches.length === 0 && !branchesLoading && !branchesError) {
    return (
      <div className="panel mx-auto mt-8 max-w-2xl">
        <EmptyState
          icon={Warehouse}
          title="Add your first branch"
          description="Gate entries, weighbridge tickets and procurement documents all belong to a branch."
          action={<Link to="/org/network"><Button variant="primary">Set up branches</Button></Link>}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-[var(--ink)]">Overview</h1>
          <p className="text-sm text-[var(--muted)]">{branch ? `${branch.name} branch` : "All branches"}</p>
        </div>
        {can("procurement:gate_entries.register") ? (
          <Link to="/procurement/gate?new=1">
            <Button variant="primary" leftIcon={<Plus className="size-4" />}>Register gate entry</Button>
          </Link>
        ) : null}
      </header>

      {failed ? <ProblemAlert error={failed.query.error} onRetry={() => stages.forEach((s) => void s.query.refetch())} /> : null}

      {parties.data?.length === 0 && can("mdm:parties.create") ? (
        <p className="panel p-4 text-sm text-[var(--ink)]">
          No suppliers or farmers yet.{" "}
          <Link to="/mdm/parties?new=1" className="font-semibold text-[var(--primary)] underline">Add one</Link>
        </p>
      ) : null}

      <ul className="panel divide-y divide-[var(--line)] overflow-hidden">
        {stages.map((stage) => (
          <li key={stage.label}>
            <Link to={stage.to} className="flex items-center justify-between gap-4 px-4 py-3 hover:bg-[var(--surface)]">
              <span>
                <span className="block font-semibold text-[var(--ink)]">{stage.label}</span>
                <span className="block text-sm text-[var(--muted)]">{stage.note}</span>
              </span>
              <span className="tabular text-xl font-semibold text-[var(--ink)]">{stage.value}</span>
            </Link>
          </li>
        ))}
      </ul>

      <dl className="grid grid-cols-2 gap-4">
        {can("procurement:purchase_orders.read") ? (
          <div>
            <dt className="text-sm text-[var(--muted)]">Approved and issued orders</dt>
            <dd className="tabular text-xl font-semibold text-[var(--ink)]">{money(orders, isActive, "total_amount")}</dd>
          </div>
        ) : null}
        {can("procurement:settlement_preparations.read") ? (
          <div>
            <dt className="text-sm text-[var(--muted)]">Prepared to settle</dt>
            <dd className="tabular text-xl font-semibold text-[var(--ink)]">{money(settlements, isPrepared, "proposed_payable_amount")}</dd>
          </div>
        ) : null}
      </dl>

      {shortcuts.length > 0 ? (
        <nav aria-label="Shortcuts" className="flex flex-wrap gap-x-5 gap-y-2 text-sm">
          {shortcuts.map((item) => (
            <Link key={item.to} to={item.to} className="font-semibold text-[var(--primary)] hover:underline">{item.label}</Link>
          ))}
        </nav>
      ) : null}

      {can("audit:events.read") ? (
        <section>
          <div className="mb-2 flex justify-between">
            <h2 className="font-semibold text-[var(--ink)]">Recent activity</h2>
            <Link to="/audit" className="text-sm font-semibold text-[var(--primary)]">View all</Link>
          </div>
          {audit.error ? (
            <ProblemAlert error={audit.error} onRetry={() => void audit.refetch()} />
          ) : !audit.data ? (
            <p className="text-sm text-[var(--muted)]">Loading…</p>
          ) : audit.data.length === 0 ? (
            <p className="text-sm text-[var(--muted)]">No activity yet.</p>
          ) : (
            <ul className="panel divide-y divide-[var(--line)]">
              {audit.data.map((event) => (
                <li key={event.id} className="flex justify-between gap-3 px-4 py-3 text-sm">
                  <span className="text-[var(--ink)]">
                    {event.action.replace(/[._]/g, " ")}
                    {event.outcome !== "success" ? ` (${event.outcome})` : ""}
                  </span>
                  <time className="shrink-0 text-[var(--muted)]" title={fmtDateTime(event.occurred_at)}>{fmtRelative(event.occurred_at)}</time>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}
    </div>
  );
}
