import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Banknote,
  CalendarClock,
  CheckCircle2,
  ClipboardList,
  DoorOpen,
  FlaskConical,
  History,
  PackageCheck,
  Plus,
  Scale,
  ScrollText,
  ShieldCheck,
  Sparkles,
  Truck,
  UsersRound,
  Warehouse,
} from "lucide-react";
import { motion } from "motion/react";
import { useMemo } from "react";
import { Link } from "react-router-dom";

import { MoneyFlow, StatCard, AnimatedNumber } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { EmptyState, ProblemAlert, Skeleton, StatusBadge } from "@/components/ui/Feedback";
import { SectionLabel, SpotlightCard } from "@/components/ui/Layout";
import { useAuth, useBranch, usePermissions } from "@/app/providers";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { fmtDateTime, fmtDecimal, fmtMoney, fmtRelative, sum, toNumber } from "@/lib/format";
import { useLookups } from "@/lib/hooks";

const PIPELINE = [
  { key: "gate", label: "Gate arrivals", icon: DoorOpen, to: "/procurement/gate", stage: "01" },
  { key: "weigh", label: "Tickets weighed", icon: Scale, to: "/procurement/weighbridge", stage: "02" },
  { key: "lab", label: "Awaiting evaluation", icon: FlaskConical, to: "/procurement/quality", stage: "03" },
  { key: "receive", label: "Posted receipts", icon: PackageCheck, to: "/procurement/receipts", stage: "04" },
  { key: "recon", label: "Reconciliations", icon: ClipboardList, to: "/procurement/reconciliations", stage: "05" },
  { key: "settle", label: "Settlements", icon: Banknote, to: "/procurement/settlements", stage: "06" },
] as const;

export function DashboardPage() {
  const { user } = useAuth();
  const { branchId, branch, branches, loading: branchesLoading, error: branchesError } = useBranch();
  const { can } = usePermissions();
  const lookups = useLookups();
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
  const gate = useQuery({
    queryKey: ["dashboard-gate", branchId],
    queryFn: () => api.get<any[]>("/procurement/gate-entries", { query: branchQuery }),
    enabled: can("procurement:gate_entries.read"),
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

  const now = new Date();
  const hour = now.getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const firstName = (user?.display_name ?? "there").split(" ")[0];

  const data = {
    contracts: contracts.data ?? [],
    orders: orders.data ?? [],
    gate: gate.data ?? [],
    incomplete: incomplete.data ?? [],
    tickets: tickets.data ?? [],
    lab: labQueue.data ?? [],
    review: reviewQueue.data ?? [],
    receipts: receipts.data ?? [],
    reconciliations: reconciliations.data ?? [],
    settlements: settlements.data ?? [],
    parties: parties.data ?? [],
  };

  const counts = useMemo(() => {
    const finalized = data.tickets.filter((t) => t.status === "finalized").length;
    const ready = data.tickets.filter((t) => t.status === "ready_for_finalization").length;
    const openTickets = data.tickets.filter((t) => !["finalized", "voided"].includes(t.status)).length;
    const postedReceipts = data.receipts.length;
    const approvedRecons = data.reconciliations.filter((r) => r.status === "approved").length;
    const draftRecons = data.reconciliations.filter((r) => ["draft", "calculated"].includes(r.status)).length;
    const preparedSettlements = data.settlements.filter((s) => s.status === "prepared");
    return {
      finalized,
      ready,
      openTickets,
      postedReceipts,
      approvedRecons,
      draftRecons,
      preparedSettlements,
      pipeline: [
        data.gate.length,
        finalized,
        data.lab.length,
        postedReceipts,
        data.reconciliations.length,
        preparedSettlements.length,
      ],
      settlementValue: sum(preparedSettlements.map((s) => s.proposed_payable_amount)),
      orderValue: sum(data.orders.filter((o) => ["approved", "issued"].includes(o.status)).map((o) => o.total_amount)),
      draftCount: data.contracts.filter((c) => c.status === "draft").length + data.orders.filter((o) => o.status === "draft").length,
    };
  }, [data]);

  const activeOrders = data.orders.filter((o) => ["approved", "issued"].includes(o.status));
  const recentGate = data.incomplete.length > 0 ? data.incomplete : data.gate.filter((g) => !["departed", "cancelled"].includes(g.status));
  const activity = audit.data ?? [];
  const maxPipeline = Math.max(1, ...counts.pipeline);

  if (branches.length === 0 && !branchesLoading && !branchesError) {
    return (
      <div className="panel mx-auto mt-8 max-w-2xl">
        <EmptyState
          icon={Warehouse}
          title="Your workspace is ready for its first branch"
          description="Create a branch to start registering gate entries, weighbridge tickets and procurement documents. Every operational record is scoped to a branch."
          action={
            <Link to="/org/network">
              <Button variant="primary" rightIcon={<ArrowRight className="size-4" />}>
                Set up branches
              </Button>
            </Link>
          }
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Hero */}
      <motion.section
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}
        className="relative overflow-hidden rounded-[1.6rem] border border-black/30 bg-[#18120e] px-5 py-6 text-[#f6f0e5] shadow-[0_30px_70px_-40px_rgba(24,18,14,0.8)] sm:px-8 sm:py-8"
      >
        <div aria-hidden className="pointer-events-none absolute inset-0">
          <div className="absolute -right-24 -top-28 size-[26rem] rounded-full bg-[#e2452b]/30 blur-[100px]" />
          <div className="absolute -bottom-36 left-1/3 size-[24rem] rounded-full bg-[#0f5b4c]/45 blur-[110px]" />
          <div
            className="absolute inset-0 opacity-[0.06]"
            style={{
              backgroundImage: "radial-gradient(circle at 1px 1px, #f6f0e5 1px, transparent 1px)",
              backgroundSize: "22px 22px",
            }}
          />
          <svg className="absolute right-0 top-0 h-full w-1/2 opacity-20" viewBox="0 0 500 260" fill="none" preserveAspectRatio="none">
            <path d="M0 200 C 120 120, 200 230, 300 150 S 440 80, 520 110" stroke="#ff8d75" strokeWidth="1.5" />
            <path d="M0 220 C 140 150, 240 250, 340 170 S 460 110, 520 140" stroke="#f6f0e5" strokeWidth="1" strokeDasharray="4 6" />
          </svg>
        </div>

        <div className="relative z-10 grid gap-7 lg:grid-cols-[1.25fr_0.75fr] lg:items-end">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-[0.7rem] font-bold uppercase tracking-[0.16em] text-[#ff9a84]">
              <Sparkles className="size-3.5" />
              {now.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" })}
              <span className="text-[#6f6255]">·</span>
              <span className="text-[#cbbcab]">{branch ? `${branch.name} branch` : "All branches"}</span>
            </div>
            <h1 className="mt-3 font-display text-[2.2rem] font-semibold leading-[1.04] tracking-[-0.04em] sm:text-[3rem]">
              {greeting}, {firstName}.
              <span className="block text-[#cbbcab]">
                Here is what needs your <span className="text-[#ff8d75]">attention</span>.
              </span>
            </h1>
            <p className="mt-3 max-w-xl text-[0.9rem] leading-relaxed text-[#b7a998]">
              {data.incomplete.length > 0 || data.lab.length > 0 || data.review.length > 0
                ? `${recentGate.length} vehicle${recentGate.length === 1 ? "" : "s"} still inside, ${data.lab.length} inspection${data.lab.length === 1 ? "" : "s"} awaiting evaluation and ${data.review.length} requiring review.`
                : "The yard is clear, the lab queue is settled and nothing is waiting on a decision. A good moment to plan the next procurement cycle."}
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              {can("procurement:gate_entries.register") ? (
                <Link to="/procurement/gate?new=1">
                  <Button variant="primary" leftIcon={<Plus className="size-4" />}>
                    Register gate entry
                  </Button>
                </Link>
              ) : null}
              {can("procurement:reconciliations.read") ? (
                <Link to="/procurement/reconciliations">
                  <Button
                    className="!border-white/20 !bg-white/[0.06] !text-[#f6f0e5] hover:!bg-white/[0.12]"
                    rightIcon={<ArrowUpRight className="size-4" />}
                  >
                    Reconciliation desk
                  </Button>
                </Link>
              ) : null}
            </div>
          </div>

          <div className="rounded-2xl border border-white/10 bg-white/[0.055] p-4 backdrop-blur-md">
            <div className="flex items-center justify-between">
              <p className="text-[0.68rem] font-bold uppercase tracking-[0.15em] text-[#a2937f]">
                Committed purchase value
              </p>
              <ScrollText className="size-4 text-[#ff8d75]" />
            </div>
            <p className="mt-2 font-display-clean text-[2.1rem] font-semibold leading-none tracking-[-0.03em] text-white">
              <MoneyFlow value={counts.orderValue} />
            </p>
            <p className="mt-2 text-[0.76rem] text-[#a2937f]">
              across <span className="font-semibold text-[#f6f0e5]">{activeOrders.length}</span> approved or issued orders
            </p>
            <div className="mt-4 grid grid-cols-2 gap-2.5">
              <div className="rounded-xl bg-black/20 px-3 py-2.5">
                <p className="text-[0.64rem] font-bold uppercase tracking-[0.12em] text-[#8f8171]">To settle</p>
                <p className="mt-1 tabular text-[1.05rem] font-semibold text-white">
                  {fmtMoney(counts.settlementValue, "PKR", { compact: true })}
                </p>
              </div>
              <div className="rounded-xl bg-black/20 px-3 py-2.5">
                <p className="text-[0.64rem] font-bold uppercase tracking-[0.12em] text-[#8f8171]">Prepared</p>
                <p className="mt-1 tabular text-[1.05rem] font-semibold text-white">
                  <AnimatedNumber value={counts.preparedSettlements.length} /> packages
                </p>
              </div>
            </div>
          </div>
        </div>
      </motion.section>

      {/* Priority strip */}
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Vehicles on site"
          raw={<AnimatedNumber value={recentGate.length} className="font-display-clean text-[1.75rem] font-semibold text-[var(--ink)]" />}
          hint={data.incomplete.length > 0 ? `${data.incomplete.length} marked incomplete` : "No incomplete gate visits"}
          icon={Truck}
          tone={recentGate.length > 0 ? "amber" : "pine"}
          to="/procurement/gate"
          delay={0.02}
        />
        <StatCard
          label="Awaiting lab evaluation"
          raw={<AnimatedNumber value={data.lab.length} className="font-display-clean text-[1.75rem] font-semibold text-[var(--ink)]" />}
          hint={`${data.review.length} inspection${data.review.length === 1 ? "" : "s"} need review`}
          icon={FlaskConical}
          tone={data.lab.length > 0 ? "plum" : "pine"}
          to="/procurement/quality"
          delay={0.06}
        />
        <StatCard
          label="Tickets open on bridge"
          raw={<AnimatedNumber value={counts.openTickets} className="font-display-clean text-[1.75rem] font-semibold text-[var(--ink)]" />}
          hint={`${counts.ready} ready to finalize · ${counts.finalized} finalized`}
          icon={Scale}
          tone={counts.openTickets > 0 ? "primary" : "pine"}
          to="/procurement/weighbridge"
          delay={0.1}
        />
        <StatCard
          label="Reconciliations in flight"
          raw={<AnimatedNumber value={counts.draftRecons} className="font-display-clean text-[1.75rem] font-semibold text-[var(--ink)]" />}
          hint={`${counts.approvedRecons} approved and ready to settle`}
          icon={ClipboardList}
          tone={counts.draftRecons > 0 ? "info" : "pine"}
          to="/procurement/reconciliations"
          delay={0.14}
        />
      </div>

      {/* Pipeline + attention */}
      <div className="grid gap-4 xl:grid-cols-[1.35fr_0.65fr]">
        <SpotlightCard className="p-5 sm:p-6">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <SectionLabel>The paddy journey</SectionLabel>
              <h2 className="mt-1.5 font-display text-[1.5rem] font-semibold leading-tight text-[var(--ink)]">
                Gate to settlement, in one line of sight
              </h2>
            </div>
            <span className="mono rounded-full border border-[var(--line)] bg-[var(--surface)] px-2.5 py-1 text-[0.68rem] text-[var(--muted)]">
              {branch ? branch.code : "ALL"} · live counts
            </span>
          </div>

          <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
            {PIPELINE.map((step, index) => {
              const value = counts.pipeline[index] ?? 0;
              return (
                <Link
                  key={step.key}
                  to={step.to}
                  className="group relative flex flex-col rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-3.5 transition-all duration-300 hover:-translate-y-0.5 hover:border-[color-mix(in_srgb,var(--primary)_35%,var(--line))] hover:bg-[var(--panel-strong)] hover:shadow-[var(--shadow-soft)]"
                >
                  <div className="flex items-center justify-between">
                    <span className="mono text-[0.64rem] font-semibold text-[var(--muted)]">{step.stage}</span>
                    <step.icon className="size-4 text-[var(--muted)] transition-colors group-hover:text-[var(--primary)]" />
                  </div>
                  <p className="font-display-clean tabular mt-3 text-[1.7rem] font-semibold leading-none text-[var(--ink)]">
                    <AnimatedNumber value={value} />
                  </p>
                  <p className="mt-1.5 text-[0.76rem] font-semibold leading-snug text-[var(--ink-soft)]">{step.label}</p>
                  <div className="mt-3 h-1 overflow-hidden rounded-full bg-[color-mix(in_srgb,var(--ink)_7%,transparent)]">
                    <motion.div
                      initial={{ width: 0 }}
                      animate={{ width: `${Math.max(6, (value / maxPipeline) * 100)}%` }}
                      transition={{ duration: 0.8, delay: 0.1 + index * 0.06, ease: [0.22, 1, 0.36, 1] }}
                      className="h-full rounded-full bg-[var(--primary)]"
                    />
                  </div>
                  {index < PIPELINE.length - 1 ? (
                    <ArrowRight className="absolute -right-2.5 top-1/2 z-10 hidden size-3.5 -translate-y-1/2 text-[var(--line-strong)] xl:block" />
                  ) : null}
                </Link>
              );
            })}
          </div>

          <div className="mt-6 flex flex-wrap items-center gap-x-6 gap-y-2 rounded-2xl bg-[var(--surface)] px-4 py-3 text-[0.78rem]">
            <span className="text-[var(--muted)]">
              Posted inventory: <span className="font-semibold text-[var(--ink)]">{counts.postedReceipts} receipts</span>
            </span>
            <span className="text-[var(--muted)]">
              Quality review queue: <span className="font-semibold text-[var(--ink)]">{data.review.length}</span>
            </span>
            <span className="text-[var(--muted)]">
              Active parties: <span className="font-semibold text-[var(--ink)]">{data.parties.length}</span>
            </span>
            <Link to="/procurement/contracts" className="ml-auto inline-flex items-center gap-1 font-semibold text-[var(--primary)] hover:underline">
              Draft documents ({counts.draftCount}) <ArrowRight className="size-3.5" />
            </Link>
          </div>
        </SpotlightCard>

        <SpotlightCard className="flex flex-col p-5 sm:p-6">
          <div className="flex items-center justify-between">
            <div>
              <SectionLabel>Needs attention</SectionLabel>
              <h2 className="mt-1.5 font-display text-[1.4rem] font-semibold leading-tight text-[var(--ink)]">
                Clear the floor
              </h2>
            </div>
            <CalendarClock className="size-5 text-[var(--primary)]" />
          </div>

          <div className="mt-4 flex-1 space-y-2.5">
            {incomeItems(data, counts).map((item) => (
              <Link
                key={item.label}
                to={item.to}
                className="group flex items-center gap-3 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-3 transition-colors hover:border-[color-mix(in_srgb,var(--primary)_35%,var(--line))] hover:bg-[var(--panel-strong)]"
              >
                <span className={cn("flex size-9 shrink-0 items-center justify-center rounded-xl", item.className)}>
                  <item.icon className="size-4" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-[0.84rem] font-semibold text-[var(--ink)]">{item.label}</span>
                  <span className="block truncate text-[0.74rem] text-[var(--muted)]">{item.hint}</span>
                </span>
                <span className="tabular text-[0.95rem] font-semibold text-[var(--ink)]">{item.count}</span>
                <ArrowRight className="size-3.5 text-[var(--muted)] transition-transform group-hover:translate-x-0.5" />
              </Link>
            ))}
          </div>

          {data.parties.length === 0 && can("mdm:parties.create") ? (
            <div className="mt-4 rounded-2xl border border-dashed border-[var(--line-strong)] p-3.5 text-[0.78rem] text-[var(--muted)]">
              Start by adding a supplier or farmer party in{" "}
              <Link to="/mdm/parties" className="font-semibold text-[var(--primary)] hover:underline">
                Master data
              </Link>
              .
            </div>
          ) : null}
        </SpotlightCard>
      </div>

      {/* Recent activity + shortcuts */}
      <div className="grid gap-4 xl:grid-cols-[1.25fr_0.75fr]">
        <SpotlightCard className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-[var(--line)] px-5 py-4">
            <div>
              <SectionLabel>Audit trail</SectionLabel>
              <h2 className="mt-1 font-display-clean text-[1.1rem] font-semibold text-[var(--ink)]">Latest recorded actions</h2>
            </div>
            <Link to="/audit" className="inline-flex items-center gap-1 text-[0.78rem] font-semibold text-[var(--primary)] hover:underline">
              Full trail <ArrowRight className="size-3.5" />
            </Link>
          </div>
          {audit.isLoading ? (
            <div className="space-y-3 p-5">
              {Array.from({ length: 5 }).map((_, i) => (
                <div key={i} className="flex items-center gap-3">
                  <Skeleton className="size-8 rounded-xl" />
                  <div className="flex-1 space-y-1.5">
                    <Skeleton className="h-3.5 w-2/5" />
                    <Skeleton className="h-3 w-1/4" />
                  </div>
                </div>
              ))}
            </div>
          ) : audit.error ? (
            <div className="p-4">
              <ProblemAlert error={audit.error} onRetry={() => void audit.refetch()} />
            </div>
          ) : activity.length === 0 ? (
            <EmptyState
              compact
              icon={History}
              title="No audit events yet"
              description="Actions taken in this workspace will appear here as immutable evidence."
            />
          ) : (
            <ul className="divide-y divide-[var(--line)]">
              {activity.map((event, index) => (
                <motion.li
                  key={event.id}
                  initial={{ opacity: 0, x: -6 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ delay: index * 0.035, duration: 0.3 }}
                  className="flex items-center gap-3 px-5 py-3"
                >
                  <span
                    className={cn(
                      "flex size-8 shrink-0 items-center justify-center rounded-xl",
                      event.outcome === "failure" || event.outcome === "denied"
                        ? "bg-[color-mix(in_srgb,#9b1c2c_10%,transparent)] text-[#9b1c2c] dark:text-[#ff9aa4]"
                        : "bg-[var(--pine-soft)] text-[var(--pine)]",
                    )}
                  >
                    {event.outcome === "success" ? <CheckCircle2 className="size-3.5" /> : <ShieldCheck className="size-3.5" />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-[0.83rem] font-semibold text-[var(--ink)]">
                      {event.action.replace(/[._]/g, " ")}
                    </p>
                    <p className="truncate text-[0.72rem] text-[var(--muted)]">
                      {event.category} · {event.resource_type ?? "workspace"}
                      {event.resource_id ? ` · ${String(event.resource_id).slice(0, 8)}` : ""}
                    </p>
                  </div>
                  <time className="shrink-0 text-[0.7rem] text-[var(--muted)]" title={fmtDateTime(event.occurred_at)}>
                    {fmtRelative(event.occurred_at)}
                  </time>
                </motion.li>
              ))}
            </ul>
          )}
        </SpotlightCard>

        <div className="space-y-4">
          <SpotlightCard className="p-5">
            <SectionLabel>Shortcuts</SectionLabel>
            <div className="mt-3 grid grid-cols-2 gap-2.5">
              {[
                { label: "New contract", to: "/procurement/contracts?new=1", icon: ScrollText, perm: "procurement:contracts.create" },
                { label: "New purchase order", to: "/procurement/purchase-orders?new=1", icon: ClipboardList, perm: "procurement:purchase_orders.create" },
                { label: "Register party", to: "/mdm/parties?new=1", icon: UsersRound, perm: "mdm:parties.create" },
                { label: "Add product", to: "/mdm/products?new=1", icon: Plus, perm: "mdm:products.create" },
                { label: "CSV import", to: "/mdm/imports", icon: Activity, perm: "mdm:imports.create" },
                { label: "Fiscal calendar", to: "/org/fiscal", icon: CalendarClock, perm: "fiscal:years.read" },
              ]
                .filter((item) => can(item.perm))
                .map((item) => (
                  <Link
                    key={item.to}
                    to={item.to}
                    className="group flex flex-col gap-2 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-3.5 transition-all hover:-translate-y-0.5 hover:border-[color-mix(in_srgb,var(--primary)_35%,var(--line))] hover:bg-[var(--panel-strong)]"
                  >
                    <item.icon className="size-4 text-[var(--primary)]" />
                    <span className="text-[0.8rem] font-semibold leading-snug text-[var(--ink)]">{item.label}</span>
                  </Link>
                ))}
            </div>
          </SpotlightCard>

          <div className="panel flex items-center gap-3.5 p-4">
            <div className="flex size-10 shrink-0 items-center justify-center rounded-2xl bg-[var(--primary-soft)] text-[var(--primary)]">
              <ShieldCheck className="size-5" />
            </div>
            <div className="min-w-0">
              <p className="text-[0.82rem] font-semibold text-[var(--ink)]">Evidence before assumptions</p>
              <p className="text-[0.74rem] leading-snug text-[var(--muted)]">
                Every command is version-checked, idempotent and written to the audit ledger.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function incomeItems(
  data: {
    incomplete: any[];
    lab: any[];
    review: any[];
    reconciliations: any[];
    contracts: any[];
    orders: any[];
    tickets: any[];
  },
  counts: { ready: number; finalized: number },
) {
  const pendingDocs =
    data.contracts.filter((c) => c.status === "pending_approval").length +
    data.orders.filter((o) => o.status === "pending_approval").length;
  const ticketsReady = data.tickets.filter((t) => t.status === "ready_for_finalization").length;
  const draftRecons = data.reconciliations.filter((r) => ["draft", "calculated"].includes(r.status)).length;
  const items = [
    {
      label: "Gate visits incomplete",
      hint: "Vehicles still to weigh, finalize or depart",
      count: data.incomplete.length,
      to: "/procurement/gate",
      icon: Truck,
      className: "bg-[var(--amber-soft)] text-[var(--amber)]",
    },
    {
      label: "Tickets ready to finalize",
      hint: "Both weighments recorded on the bridge",
      count: ticketsReady,
      to: "/procurement/weighbridge",
      icon: Scale,
      className: "bg-[var(--primary-soft)] text-[var(--primary)]",
    },
    {
      label: "Inspections awaiting evaluation",
      hint: "Samples recorded, no quality verdict yet",
      count: data.lab.length,
      to: "/procurement/quality",
      icon: FlaskConical,
      className: "bg-[var(--plum-soft)] text-[var(--plum)]",
    },
    {
      label: "Evaluations requiring review",
      hint: "Escalated to a reviewer before finalization",
      count: data.review.length,
      to: "/procurement/quality",
      icon: ShieldCheck,
      className: "bg-[var(--info-soft)] text-[var(--info)]",
    },
    {
      label: "Documents pending approval",
      hint: "Contracts and purchase orders submitted",
      count: pendingDocs,
      to: "/procurement/contracts",
      icon: ClipboardList,
      className: "bg-[var(--amber-soft)] text-[var(--amber)]",
    },
    {
      label: "Reconciliations to close",
      hint: "Draft or calculated, not yet approved",
      count: draftRecons,
      to: "/procurement/reconciliations",
      icon: Scale,
      className: "bg-[var(--pine-soft)] text-[var(--pine)]",
    },
  ];
  const actionable = items.filter((item) => item.count > 0);
  return actionable.length > 0
    ? actionable
    : [
        {
          label: "Nothing waiting on you",
          hint: "All queues are clear across the selected branch.",
          count: 0,
          to: "/procurement/gate",
          icon: CheckCircle2,
          className: "bg-[var(--pine-soft)] text-[var(--pine)]",
        },
      ];
}
