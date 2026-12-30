import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Archive,
  CheckCircle2,
  DatabaseZap,
  Globe2,
  HeartPulse,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  TimerReset,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";

import { Badge } from "@/components/ui/Feedback";
import { Button } from "@/components/ui/Button";
import { Field, Input } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard } from "@/components/ui/Layout";
import { ActionDialog } from "@/components/ui/Overlay";
import { usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { fmtDateTime, fmtRelative } from "@/lib/format";

interface OperationsCheck {
  key: string;
  label: string;
  state: string;
  fresh_for_hours: number;
  policy: Record<string, unknown>;
  last_action: string | null;
  last_outcome: string | null;
  last_occurred_at: string | null;
  age_hours: number | null;
  last_actor: string | null;
  detail: string | null;
  metadata: Record<string, unknown> | null;
}

interface OperationsStatus {
  generated_at: string;
  environment: string;
  app_version: string;
  database: string;
  pg_stat_statements: boolean;
  shared_preload_libraries: string;
  retention: OperationsCheck;
  backup: OperationsCheck;
  restore_drill: OperationsCheck;
  ingress: OperationsCheck;
  branch_authorization: {
    active_branch_count: number;
    mode: string;
    warning: boolean;
    note: string;
  };
}

const CHECK_META: Record<
  string,
  {
    tone: "neutral" | "pine" | "amber" | "danger";
    label: string;
  }
> = {
  fresh: { label: "Fresh", tone: "pine" },
  stale: { label: "Stale", tone: "amber" },
  failed: { label: "Failed", tone: "danger" },
  never: { label: "Never recorded", tone: "neutral" },
};

function CheckBadge({ state }: { state: string }) {
  const meta = CHECK_META[state] ?? { label: state, tone: "neutral" as const };
  return (
    <Badge tone={meta.tone} dot pulse={state === "failed"}>
      {meta.label}
    </Badge>
  );
}

function policySummary(check: OperationsCheck): string {
  switch (check.key) {
    case "retention":
      return "D1 retryable rows 30 days · D10 abandoned uploads 90 days · daily off-peak";
    case "backup":
      return "RPO ≤ 24 h · RTO ≤ 4 h · nightly encrypted backup + offsite copy";
    case "restore_drill":
      return "Scratch restore rehearsal required at least every 90 days";
    case "ingress":
      return "Caddy 1 MiB boundary · public HTTPS probe must exit 0 with INGRESS_VERIFIED";
    default:
      return String(check.policy?.expected_schedule ?? "");
  }
}

function CheckCard({
  check,
  icon: Icon,
  action,
}: {
  check: OperationsCheck;
  icon: LucideIcon;
  action?: ReactNode;
}) {
  return (
    <Card className="flex h-full flex-col p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="flex size-10 shrink-0 items-center justify-center rounded-2xl bg-[var(--primary-soft)] text-[var(--primary)]">
            <Icon className="size-5" />
          </span>
          <div>
            <SectionLabel>{check.label}</SectionLabel>
            <p className="mt-1 text-[0.78rem] leading-snug text-[var(--muted)]">
              {policySummary(check)}
            </p>
          </div>
        </div>
        <CheckBadge state={check.state} />
      </div>

      <div className="mt-4 flex-1">
        {check.last_occurred_at ? (
          <>
            <p className="text-[0.9rem] font-semibold text-[var(--ink)]">
              Last recorded {fmtRelative(check.last_occurred_at)}
            </p>
            <p className="mt-1 text-[0.78rem] text-[var(--muted)]">
              {fmtDateTime(check.last_occurred_at)}
              {check.age_hours !== null ? ` · ${check.age_hours.toFixed(1)} h old` : ""}
            </p>
            {check.detail ? (
              <p className="mt-2 rounded-xl bg-[var(--surface)] px-3 py-2 text-[0.78rem] leading-relaxed text-[var(--ink-soft)]">
                {check.detail}
              </p>
            ) : null}
            <p className="mono mt-2 text-[0.7rem] text-[var(--muted)]">
              {check.last_action}
              {check.last_outcome ? ` · ${check.last_outcome}` : ""}
            </p>
          </>
        ) : (
          <p className="text-[0.84rem] leading-relaxed text-[var(--muted)]">
            No assurance heartbeat has been recorded yet. The check stays visible here without
            inventing evidence.
          </p>
        )}
      </div>

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-[var(--line)] pt-3">
        <span className="text-[0.75rem] text-[var(--muted)]">
          Fresh for {check.fresh_for_hours} h after a successful run
        </span>
        {action}
      </div>
    </Card>
  );
}

export function OperationsPage() {
  const queryClient = useQueryClient();
  const { can } = usePermissions();
  const [retentionOpen, setRetentionOpen] = useState(false);
  const [olderThanDays, setOlderThanDays] = useState("30");
  const [retentionLimit, setRetentionLimit] = useState("1000");

  const status = useQuery({
    queryKey: ["operations-status"],
    queryFn: () => api.get<OperationsStatus>("/operations/status"),
    refetchInterval: 60_000,
  });

  const data = status.data;
  const canRunRetention = can("mdm:imports.retention.manage");

  const runRetention = async () => {
    const result = await api.post<{
      purged_count: number;
      abandoned_jobs_expired: number;
      abandoned_rows_cleared: number;
      older_than_days: number;
      abandonment_window_days: number;
    }>("/mdm/imports/purge-payloads", {
      query: {
        older_than_days: Number(olderThanDays),
        limit: retentionLimit ? Number(retentionLimit) : undefined,
      },
    });
    toast.success(
      `Retention complete: ${result.purged_count} payload${result.purged_count === 1 ? "" : "s"} purged`,
      {
        description: `${result.abandoned_jobs_expired} abandoned jobs expired · ${result.abandoned_rows_cleared} rows cleared · D10 window ${result.abandonment_window_days}d`,
      },
    );
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["operations-status"] }),
      queryClient.invalidateQueries({ queryKey: ["mdm-imports"] }),
    ]);
  };

  return (
    <div>
      <PageHeader
        eyebrow="Governance"
        title="Operations & assurance"
        description="Operational evidence for retention, encrypted backups, restore drills, and D11 ingress verification. Statuses come from append-only audit heartbeats and live database checks — never from assumptions."
        icon={Activity}
        actions={
          <Button
            variant="secondary"
            leftIcon={<RefreshCw className="size-4" />}
            loading={status.isFetching}
            onClick={() => void status.refetch()}
          >
            Refresh
          </Button>
        }
      />

      {status.error ? (
        <Card className="p-5 text-sm text-[var(--ink-soft)]">
          <p className="font-semibold text-[var(--ink)]">Operations status unavailable</p>
          <p className="mt-1 text-[var(--muted)]">{errorMessage(status.error)}</p>
        </Card>
      ) : !data ? (
        <Card className="p-8 text-center text-sm text-[var(--muted)]">Loading operations status…</Card>
      ) : (
        <div className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <SpotlightCard className="p-4">
              <div className="flex items-center gap-2">
                <DatabaseZap className="size-4 text-[var(--pine)]" />
                <SectionLabel>Database & API</SectionLabel>
              </div>
              <p className="mt-2 flex items-center gap-2 text-[1.1rem] font-semibold text-[var(--ink)]">
                <Badge tone={data.database === "ok" ? "pine" : "danger"} dot>
                  {data.database === "ok" ? "Ready" : data.database}
                </Badge>
              </p>
              <p className="mt-2 text-[0.76rem] text-[var(--muted)]">
                {data.environment} · v{data.app_version}
              </p>
            </SpotlightCard>
            <SpotlightCard className="p-4">
              <div className="flex items-center gap-2">
                <TimerReset className="size-4 text-[var(--info)]" />
                <SectionLabel>Query observability</SectionLabel>
              </div>
              <p className="mt-2">
                <Badge tone={data.pg_stat_statements ? "pine" : "amber"} dot>
                  {data.pg_stat_statements ? "pg_stat_statements enabled" : "Not enabled"}
                </Badge>
              </p>
              <p className="mono mt-2 truncate text-[0.7rem] text-[var(--muted)]">
                preload: {data.shared_preload_libraries || "not reported by runtime role"}
              </p>
            </SpotlightCard>
            <SpotlightCard className="p-4">
              <div className="flex items-center gap-2">
                <ShieldCheck className="size-4 text-[var(--primary)]" />
                <SectionLabel>Authorization posture</SectionLabel>
              </div>
              <p className="mt-2">
                <Badge tone={data.branch_authorization.warning ? "amber" : "pine"} dot>
                  {data.branch_authorization.active_branch_count} active branch
                  {data.branch_authorization.active_branch_count === 1 ? "" : "es"}
                </Badge>
              </p>
              <p className="mt-2 text-[0.74rem] leading-snug text-[var(--muted)]">
                Organization-scoped deferral recorded; branch grants pending ADR-029 adoption.
              </p>
            </SpotlightCard>
            <SpotlightCard className="p-4">
              <div className="flex items-center gap-2">
                <HeartPulse className="size-4 text-[var(--plum)]" />
                <SectionLabel>Assurance checks</SectionLabel>
              </div>
              <p className="mt-2 text-[1.1rem] font-semibold text-[var(--ink)]">
                {[data.retention, data.backup, data.restore_drill, data.ingress].filter(
                  (item) => CHECK_META[item.state]?.tone === "pine",
                ).length}
                /4 fresh
              </p>
              <p className="mt-2 text-[0.76rem] text-[var(--muted)]">
                Retention, backup, restore drill, and D11 ingress evidence.
              </p>
            </SpotlightCard>
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            <CheckCard
              check={data.retention}
              icon={Archive}
              action={
                canRunRetention ? (
                  <Button
                    size="sm"
                    variant="secondary"
                    leftIcon={<TimerReset className="size-3.5" />}
                    onClick={() => setRetentionOpen(true)}
                  >
                    Run retention now
                  </Button>
                ) : (
                  <span className="text-[0.75rem] text-[var(--muted)]">
                    Requires import retention permission
                  </span>
                )
              }
            />
            <CheckCard check={data.backup} icon={Archive} />
            <CheckCard check={data.restore_drill} icon={RotateCcw} />
            <CheckCard check={data.ingress} icon={Globe2} />
          </div>

          <div className="grid gap-4 lg:grid-cols-[1.15fr_0.85fr]">
            <Card className="p-5">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <SectionLabel>Branch authorization posture</SectionLabel>
                  <p className="mt-1 text-[0.82rem] leading-relaxed text-[var(--muted)]">
                    Owner-approved practical Phase 3 posture: single-branch operation with
                    organization-scoped procurement/inventory permissions. Expand to multiple
                    branches only after ADR-029 branch-scoped grants are implemented.
                  </p>
                </div>
                <Badge tone={data.branch_authorization.warning ? "amber" : "pine"} dot>
                  {data.branch_authorization.warning ? "Review required" : "Restricted posture"}
                </Badge>
              </div>
              <div className="mt-3 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-3 text-[0.8rem] leading-relaxed text-[var(--ink-soft)]">
                {data.branch_authorization.warning ? (
                  <span className="flex items-start gap-2">
                    <TriangleAlert className="mt-0.5 size-4 shrink-0 text-[var(--amber)]" />
                    {data.branch_authorization.note}
                  </span>
                ) : (
                  data.branch_authorization.note
                )}
              </div>
              <p className="mt-3 text-[0.76rem] text-[var(--muted)]">
                Mode: <span className="mono">{data.branch_authorization.mode}</span>
              </p>
              <div className="mt-3 flex flex-wrap gap-3 text-sm">
                <Link to="/access" className="font-semibold text-[var(--primary)] hover:underline">
                  Review access control
                </Link>
                <Link to="/org/network" className="font-semibold text-[var(--primary)] hover:underline">
                  Manage branches
                </Link>
              </div>
            </Card>

            <Card className="p-5">
              <div className="flex items-center gap-2">
                <CheckCircle2 className="size-4 text-[var(--pine)]" />
                <SectionLabel>How status evidence is produced</SectionLabel>
              </div>
              <ul className="mt-3 space-y-2 text-[0.8rem] leading-relaxed text-[var(--ink-soft)]">
                <li>
                  <span className="font-semibold">Retention:</span> systemd timer runs the purge CLI
                  and records a service heartbeat; manual runs appear in audit when data changes.
                </li>
                <li>
                  <span className="font-semibold">Backup:</span> nightly encrypted backup script
                  records success/failure after offsite upload.
                </li>
                <li>
                  <span className="font-semibold">Restore drill:</span> record an operator heartbeat
                  after a scratch restore and smoke-check evidence is captured.
                </li>
                <li>
                  <span className="font-semibold">D11 ingress:</span> scheduled probe records
                  INGRESS_VERIFIED or failure output from the public HTTPS endpoint.
                </li>
              </ul>
              <div className="mt-3 border-t border-[var(--line)] pt-3">
                <KeyValue
                  columns={2}
                  items={[
                    { label: "Generated", value: fmtDateTime(data.generated_at) },
                    {
                      label: "Runbooks",
                      value: (
                        <span className="text-[0.78rem] text-[var(--muted)]">
                          `docs/guides/backup-recovery.md`, `docs/guides/deployment.md`
                        </span>
                      ),
                    },
                  ]}
                />
              </div>
            </Card>
          </div>
        </div>
      )}

      <ActionDialog
        open={retentionOpen}
        onOpenChange={setRetentionOpen}
        title="Run retention now"
        description="Purge retryable payloads older than the chosen window and expire abandoned uploads past the fixed 90-day D10 window."
        confirmLabel="Run retention"
        tone="danger"
        disabled={!olderThanDays || Number(olderThanDays) < 1}
        onConfirm={runRetention}
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="D1 older than (days)" required hint="Retryable rows in terminal jobs">
            <Input
              type="number"
              min="1"
              value={olderThanDays}
              onChange={(event) => setOlderThanDays(event.target.value)}
              className="mono"
            />
          </Field>
          <Field label="Batch limit" hint="Maximum parent jobs examined per run">
            <Input
              type="number"
              min="1"
              max="5000"
              value={retentionLimit}
              onChange={(event) => setRetentionLimit(event.target.value)}
              className="mono"
            />
          </Field>
        </div>
        <p className="rounded-xl border border-[color-mix(in_srgb,var(--amber)_28%,transparent)] bg-[var(--amber-soft)] px-3.5 py-2.5 text-[0.78rem] leading-relaxed text-[var(--ink-soft)]">
          Irreversible for matched raw CSV payloads. Job metadata, row outcomes, and audit history
          are retained. Scheduled timers record a heartbeat even when no rows change; a manual run
          records audit history when it purges or expires data.
        </p>
      </ActionDialog>
    </div>
  );
}
