import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  Braces,
  Building2,
  CheckCircle2,
  Eye,
  EyeOff,
  Globe2,
  KeyRound,
  Layers,
  Pencil,
  RotateCcw,
  Save,
  Search,
  Settings2,
  SlidersHorizontal,
  Store,
} from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormGrid, FormSection, Input, Select, Textarea } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard, TabPanel, Tabs } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { useBranch, usePermissions } from "@/app/providers";
import { api, ApiError, errorMessage } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useLookups } from "@/lib/hooks";

type TabKey = "effective" | "overrides" | "system";

const SOURCE_META: Record<string, { label: string; tone: "primary" | "pine" | "info" | "neutral" }> = {
  default: { label: "Built-in default", tone: "neutral" },
  system: { label: "System override", tone: "info" },
  organization: { label: "Organization override", tone: "primary" },
  branch: { label: "Branch override", tone: "pine" },
};

function formatValue(value: unknown): string {
  if (value === null || value === undefined) return "null";
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

function sourceMeta(source: string) {
  return SOURCE_META[source] ?? { label: source, tone: "neutral" as const };
}

/** Parses a JSON editor value; plain text falls back to a string. */
function parseValueInput(raw: string): { ok: true; value: unknown } | { ok: false; error: string } {
  const trimmed = raw.trim();
  if (trimmed === "") return { ok: true, value: "" };
  try {
    return { ok: true, value: JSON.parse(trimmed) };
  } catch {
    // Treat bare, unquoted text as a JSON string only when it doesn't look like malformed JSON.
    if (/^[{["]/.test(trimmed) || /^-?\d/.test(trimmed) || /^(true|false|null)$/.test(trimmed)) {
      return { ok: false, error: "This looks like JSON but is not valid. Fix the syntax or wrap plain text in quotes." };
    }
    return { ok: true, value: raw };
  }
}

function valueStringForEditor(value: unknown): string {
  if (typeof value === "string") {
    // Quote strings in the editor so JSON primitives stay unambiguous.
    return JSON.stringify(value);
  }
  return JSON.stringify(value, null, 2) ?? "null";
}

export function ConfigPage() {
  const { can } = usePermissions();
  const [tab, setTab] = useState<TabKey>("effective");

  const canOrgRead = can("config:organization.read") || can("config:branch.read");
  const canOrgWrite = can("config:organization.update") || can("config:branch.update");
  const canSystemRead = can("iam:platform.system_config.read");
  const canSystemWrite = can("iam:platform.system_config.update");

  if (!canOrgRead && !canSystemRead) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view configuration settings." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Organization"
        title="Settings & configuration"
        description="Layered configuration with a clear precedence: branch override → organization override → system default → built-in default. Every change is versioned and audited."
        icon={Settings2}
      />
      <Tabs
        value={tab}
        onValueChange={(next) => setTab(next as TabKey)}
        tabs={[
          { value: "effective", label: "Effective settings", icon: SlidersHorizontal },
          ...(canOrgRead ? [{ value: "overrides" as TabKey, label: "Org & branch overrides", icon: Layers }] : []),
          ...(canSystemRead ? [{ value: "system" as TabKey, label: "System defaults", icon: Globe2 }] : []),
        ]}
      >
        <TabPanel value="effective">
          <EffectiveTab canRead={canOrgRead || canSystemRead} />
        </TabPanel>
        <TabPanel value="overrides">
          {canOrgRead ? <OverridesTab canWrite={canOrgWrite} /> : <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view organization settings." }} />}
        </TabPanel>
        <TabPanel value="system">
          {canSystemRead ? <SystemTab canWrite={canSystemWrite} /> : <ProblemAlert error={{ title: "Access restricted", detail: "Platform configuration permission required." }} />}
        </TabPanel>
      </Tabs>
    </div>
  );
}

/* ========================================================================== */
/*  Effective settings                                                        */
/* ========================================================================== */

function EffectiveTab({ canRead }: { canRead: boolean }) {
  const { branchId: scopeBranchId } = useBranch();
  const lookups = useLookups();
  const [branchFilter, setBranchFilter] = useState<string>(scopeBranchId ?? "");
  const [search, setSearch] = useState("");
  const [resolveKey, setResolveKey] = useState("");
  const [resolveBranch, setResolveBranch] = useState<string>(scopeBranchId ?? "");

  const keys = useQuery({
    queryKey: ["config-keys"],
    queryFn: () => api.get<string[]>("/config/keys"),
  });

  const effective = useQuery({
    queryKey: ["config-effective", branchFilter],
    queryFn: () =>
      api.get<any[]>("/config/effective", { query: { branch_id: branchFilter || undefined } }),
    enabled: canRead,
  });

  const resolved = useQuery({
    queryKey: ["config-resolve", resolveKey, resolveBranch],
    queryFn: () =>
      api.get<any>("/config/resolve", {
        query: { key: resolveKey, branch_id: resolveBranch || undefined },
      }),
    enabled: canRead && !!resolveKey,
    retry: false,
  });

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    return (effective.data ?? []).filter((row) => !q || row.key.toLowerCase().includes(q));
  }, [effective.data, search]);

  const stats = useMemo(() => {
    const all = effective.data ?? [];
    return {
      total: all.length,
      overridden: all.filter((r) => r.source !== "default").length,
      branch: all.filter((r) => r.source === "branch").length,
      sensitive: all.filter((r) => r.sensitive).length,
    };
  }, [effective.data]);

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Key",
        accessorKey: "key",
        cell: ({ row }) => (
          <div className="flex items-center gap-2.5">
            <span className="flex size-8 shrink-0 items-center justify-center rounded-xl bg-[var(--surface)] text-[var(--ink-soft)]">
              <KeyRound className="size-3.5" />
            </span>
            <div>
              <p className="mono text-[0.8rem] font-semibold text-[var(--ink)]">{row.original.key}</p>
              <p className="text-[0.68rem] text-[var(--muted)]">{row.original.sensitive ? "Sensitive value" : "Standard key"}</p>
            </div>
          </div>
        ),
      },
      {
        header: "Effective value",
        accessorKey: "value",
        cell: ({ row }) => (
          <code className="mono block max-w-[22rem] truncate rounded-lg bg-[var(--surface)] px-2 py-1 text-[0.76rem] text-[var(--ink-soft)]">
            {row.original.sensitive ? "•••••••• (redacted)" : formatValue(row.original.value)}
          </code>
        ),
      },
      {
        header: "Source",
        accessorKey: "source",
        cell: ({ row }) => {
          const meta = sourceMeta(row.original.source);
          return (
            <span
              className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[0.7rem] font-semibold ${
                meta.tone === "primary"
                  ? "bg-[var(--primary-soft)] text-[var(--primary)]"
                  : meta.tone === "pine"
                    ? "bg-[var(--pine-soft)] text-[var(--pine)]"
                    : meta.tone === "info"
                      ? "bg-[var(--info-soft)] text-[var(--info)]"
                      : "bg-[var(--surface)] text-[var(--muted)]"
              }`}
            >
              {meta.label}
            </span>
          );
        },
      },
      {
        header: "Version",
        accessorKey: "version",
        cell: ({ row }) => (
          <span className="tabular text-[0.78rem] text-[var(--muted)]">
            {row.original.version !== null && row.original.version !== undefined ? `v${row.original.version}` : "—"}
          </span>
        ),
      },
    ],
    [],
  );

  return (
    <div>
      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SpotlightCard className="p-4">
          <SectionLabel>Registered keys</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--ink)]">{effective.data?.length ?? "—"}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">{(keys.data ?? []).length} in catalogue</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Overridden</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--primary)]">{stats.overridden}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Differ from built-in defaults</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Branch-scoped</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--pine)]">{stats.branch}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">{branchFilter ? "For the selected branch" : "Select a branch to include overrides"}</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Sensitive keys</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--info)]">{stats.sensitive}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Values are redacted in listings</p>
        </SpotlightCard>
      </div>

      <div className="mb-4 grid gap-4 xl:grid-cols-[1fr_22rem]">
        <Card className="p-5">
          <div className="flex items-center gap-2">
            <Search className="size-4 text-[var(--primary)]" />
            <SectionLabel>Resolve a single key</SectionLabel>
          </div>
          <p className="mt-1.5 text-[0.8rem] leading-relaxed text-[var(--muted)]">
            Trace exactly where one effective value comes from, including the winning layer and version.
          </p>
          <FormGrid cols={2} className="mt-3">
            <Field label="Key">
              <Select value={resolveKey} onChange={(event) => setResolveKey(event.target.value)}>
                <option value="">Select key…</option>
                {(keys.data ?? []).map((key) => (
                  <option key={key} value={key}>
                    {key}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Branch context">
              <Select value={resolveBranch} onChange={(event) => setResolveBranch(event.target.value)}>
                <option value="">Organization only</option>
                {lookups.branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.code} · {b.name}
                  </option>
                ))}
              </Select>
            </Field>
          </FormGrid>
          {resolved.isLoading ? (
            <p className="mt-3 text-[0.78rem] text-[var(--muted)]">Resolving…</p>
          ) : resolved.isError ? (
            <div className="mt-3">
              {resolved.error instanceof ApiError && resolved.error.status === 404 ? (
                <InlineNote tone="amber">No value is defined for this key in the selected context.</InlineNote>
              ) : (
                <ProblemAlert error={resolved.error} />
              )}
            </div>
          ) : resolved.data ? (
            <div className="mt-3 rounded-2xl border border-[color-mix(in_srgb,var(--primary)_25%,var(--line))] bg-[var(--primary-soft)] p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="mono text-[0.78rem] font-semibold text-[var(--ink)]">{resolved.data.key}</span>
                <span className="text-[0.72rem] font-semibold text-[var(--primary)]">{sourceMeta(resolved.data.source).label}</span>
              </div>
              <pre className="mono mt-2 overflow-x-auto whitespace-pre-wrap break-all rounded-xl border border-[var(--line)] bg-[var(--panel)] px-3 py-2 text-[0.78rem] text-[var(--ink)]">
                {resolved.data.sensitive ? "•••••••• (sensitive — redacted)" : formatValue(resolved.data.value)}
              </pre>
              <p className="mt-1.5 text-[0.72rem] text-[var(--muted)]">
                {resolved.data.version !== null && resolved.data.version !== undefined
                  ? `Stored version v${resolved.data.version}`
                  : "No stored override — resolved from default"}
              </p>
            </div>
          ) : null}
        </Card>

        <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5">
          <div className="flex items-center gap-2">
            <Braces className="size-4 text-[var(--info)]" />
            <SectionLabel>Precedence order</SectionLabel>
          </div>
          <ol className="mt-3 space-y-2 text-[0.8rem]">
            {[
              { label: "Branch override", desc: "Highest — applies only to one branch", tone: "pine" },
              { label: "Organization override", desc: "Applies to every branch in this organization", tone: "primary" },
              { label: "System default", desc: "Platform-wide default set by operators", tone: "info" },
              { label: "Built-in default", desc: "Ships with the application", tone: "neutral" },
            ].map((item, index) => (
              <li key={item.label} className="flex items-start gap-2.5 rounded-xl border border-[var(--line)] bg-[var(--surface)] p-2.5">
                <span className="mono mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-lg bg-[var(--panel)] text-[0.68rem] font-bold text-[var(--muted)]">
                  {index + 1}
                </span>
                <span>
                  <span className="block font-semibold text-[var(--ink)]">{item.label}</span>
                  <span className="block text-[0.72rem] leading-snug text-[var(--muted)]">{item.desc}</span>
                </span>
              </li>
            ))}
          </ol>
        </div>
      </div>

      <DataTable
        data={rows}
        columns={columns}
        loading={effective.isLoading}
        error={effective.error}
        onRetry={() => void effective.refetch()}
        getRowId={(row) => row.key}
        searchable={false}
        emptyTitle="No effective keys"
        emptyDescription="No configuration keys are registered or visible in this context."
        toolbar={
          <>
            <Input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Filter keys…"
              className="!h-9 !w-52 !text-[0.8rem]"
            />
            <Select compact value={branchFilter} onChange={(event) => setBranchFilter(event.target.value)} className="!w-auto">
              <option value="">Organization context</option>
              {lookups.branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.code} · {b.name}
                </option>
              ))}
            </Select>
          </>
        }
      />
    </div>
  );
}

/* ========================================================================== */
/*  Organization & branch overrides                                           */
/* ========================================================================== */

function OverridesTab({ canWrite }: { canWrite: boolean }) {
  const lookups = useLookups();
  const queryClient = useQueryClient();
  const [scope, setScope] = useState<"organization" | "branch">("organization");
  const [branchId, setBranchId] = useState("");
  const [editTarget, setEditTarget] = useState<{ key?: string; existing?: any } | null>(null);
  const [resetTarget, setResetTarget] = useState<any | null>(null);

  const values = useQuery({
    queryKey: ["config-values", scope, branchId],
    queryFn: () =>
      api.get<any[]>("/config/values", {
        query: {
          scope,
          branch_id: scope === "branch" ? branchId : undefined,
        },
      }),
    enabled: scope === "organization" || !!branchId,
  });

  const keys = useQuery({
    queryKey: ["config-keys"],
    queryFn: () => api.get<string[]>("/config/keys"),
  });

  const rows = values.data ?? [];

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["config-values"] });
    void queryClient.invalidateQueries({ queryKey: ["config-effective"] });
    void queryClient.invalidateQueries({ queryKey: ["config-resolve"] });
  };

  const reset = async (reason: string) => {
    if (!resetTarget) return;
    try {
      await api.delete("/config/values", {
        body: {
          key: resetTarget.key,
          scope,
          branch_id: scope === "branch" ? branchId : null,
          expected_version: resetTarget.version,
          reason: reason || null,
        },
      });
      toast.success("Override reset", { description: `${resetTarget.key} now falls back to the next layer.` });
      setResetTarget(null);
      refresh();
    } catch (err) {
      toast.error(errorMessage(err));
      throw err;
    }
  };

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Key",
        accessorKey: "key",
        cell: ({ row }) => <span className="mono text-[0.8rem] font-semibold text-[var(--ink)]">{row.original.key}</span>,
      },
      {
        header: "Stored value",
        accessorKey: "value",
        cell: ({ row }) => (
          <code className="mono block max-w-[22rem] truncate rounded-lg bg-[var(--surface)] px-2 py-1 text-[0.76rem] text-[var(--ink-soft)]">
            {formatValue(row.original.value)}
          </code>
        ),
      },
      { header: "Version", accessorKey: "version", cell: ({ row }) => <span className="tabular text-[0.78rem] text-[var(--muted)]">v{row.original.version}</span> },
      {
        header: "Updated",
        accessorKey: "updated_at",
        cell: ({ row }) => (
          <div className="text-[0.76rem] text-[var(--muted)]">
            <p>{fmtDateTime(row.original.updated_at)}</p>
            {row.original.updated_by_id ? <p className="mono text-[0.68rem]">by {row.original.updated_by_id.slice(0, 8)}</p> : null}
          </div>
        ),
      },
      {
        header: "",
        id: "actions",
        cell: ({ row }) => (
          <div className="flex justify-end gap-1">
            {canWrite ? (
              <>
                <Button size="sm" variant="ghost" leftIcon={<Pencil className="size-3.5" />} onClick={(event) => { event.stopPropagation(); setEditTarget({ key: row.original.key, existing: row.original }); }}>
                  Edit
                </Button>
                <Button size="sm" variant="ghost" leftIcon={<RotateCcw className="size-3.5" />} onClick={(event) => { event.stopPropagation(); setResetTarget(row.original); }}>
                  Reset
                </Button>
              </>
            ) : null}
          </div>
        ),
      },
    ],
    [canWrite],
  );

  const branchContextMissing = scope === "branch" && !branchId;

  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end gap-3 rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-4">
        <div className="inline-flex rounded-xl border border-[var(--line)] bg-[var(--surface)] p-1">
          {(
            [
              { value: "organization", label: "Organization scope", icon: Building2 },
              { value: "branch", label: "Branch scope", icon: Store },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.value}
                type="button"
                onClick={() => setScope(item.value)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-[0.8rem] font-semibold transition-colors ${
                  scope === item.value
                    ? "bg-[var(--primary)] text-[var(--primary-ink)]"
                    : "text-[var(--ink-soft)] hover:text-[var(--ink)]"
                }`}
              >
                <Icon className="size-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>
        {scope === "branch" ? (
          <Field label="Branch" className="min-w-[14rem]">
            <Select value={branchId} onChange={(event) => setBranchId(event.target.value)}>
              <option value="">Select branch…</option>
              {lookups.branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.code} · {b.name}
                </option>
              ))}
            </Select>
          </Field>
        ) : null}
        <div className="ml-auto flex flex-wrap gap-2">
          {canWrite ? (
            <Button variant="primary" leftIcon={<Pencil className="size-4" />} disabled={branchContextMissing} onClick={() => setEditTarget({})}>
              Set override
            </Button>
          ) : (
            <span className="text-[0.76rem] text-[var(--muted)]">Read-only access</span>
          )}
        </div>
      </div>

      {branchContextMissing ? (
        <InlineNote tone="primary">Select a branch to view or change branch-level overrides. Branch overrides win over organization and system settings.</InlineNote>
      ) : (
        <DataTable
          data={rows}
          columns={columns}
          loading={values.isLoading}
          error={values.error}
          onRetry={() => void values.refetch()}
          getRowId={(row) => row.key}
          searchPlaceholder="Search override key or value…"
          emptyTitle={scope === "organization" ? "No organization overrides" : "No branch overrides"}
          emptyDescription="Unset keys fall back to the next layer in the precedence chain (organization → system → built-in default)."
          emptyAction={
            canWrite ? (
              <Button variant="primary" size="sm" leftIcon={<Pencil className="size-3.5" />} onClick={() => setEditTarget({})}>
                Set override
              </Button>
            ) : undefined
          }
          toolbar={
            <span className="inline-flex items-center gap-2 text-[0.78rem] text-[var(--muted)]">
              <StatusBadge status={scope === "organization" ? "organization" : "branch"} />
              {scope === "organization"
                ? "Applies to all branches in this organization"
                : lookups.maps.branch.get(branchId)?.name ?? ""}
            </span>
          }
        />
      )}

      {editTarget ? (
        <ValueSheet
          scope={scope}
          branchId={branchId}
          initialKey={editTarget.key}
          existing={editTarget.existing}
          keys={keys.data ?? []}
          allowedKeys={rows.map((r) => r.key)}
          onClose={() => setEditTarget(null)}
          onSaved={() => {
            setEditTarget(null);
            refresh();
          }}
        />
      ) : null}

      <ActionDialog
        open={!!resetTarget}
        onOpenChange={(next) => !next && setResetTarget(null)}
        title={`Reset ${resetTarget?.key ?? ""}?`}
        description={`Removes the ${scope} override at version v${resetTarget?.version ?? ""}. Effective resolution falls back to the next layer. The reset is recorded in the audit trail.`}
        confirmLabel="Reset override"
        tone="danger"
        onConfirm={reset}
        reasonLabel="Reason (optional)"
        reasonPlaceholder="Why is this override being removed?"
      />
    </div>
  );
}

function ValueSheet({
  scope,
  branchId,
  initialKey,
  existing,
  keys,
  allowedKeys,
  onClose,
  onSaved,
}: {
  scope: "organization" | "branch";
  branchId: string;
  initialKey?: string;
  existing?: any;
  keys: string[];
  allowedKeys: string[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [key, setKey] = useState(existing?.key ?? initialKey ?? "");
  const [raw, setRaw] = useState(existing ? valueStringForEditor(existing.value) : "");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [editorError, setEditorError] = useState<string | null>(null);

  const knownKey = keys.includes(key) || allowedKeys.includes(key);
  const optionKeys = useMemo(() => {
    const set = new Set<string>([...keys, ...allowedKeys]);
    return [...set].sort();
  }, [keys, allowedKeys]);

  const parsedPreview = useMemo(() => parseValueInput(raw), [raw]);

  const submit = async () => {
    if (!knownKey) {
      setEditorError("Choose a registered configuration key.");
      return;
    }
    const parsed = parseValueInput(raw);
    if (!parsed.ok) {
      setEditorError(parsed.error);
      return;
    }
    setEditorError(null);
    setBusy(true);
    setError(null);
    try {
      await api.put("/config/values", {
        body: {
          key,
          scope,
          value: parsed.value,
          branch_id: scope === "branch" ? branchId : null,
          expected_version: existing?.version ?? null,
          reason: reason.trim() || null,
        },
      });
      toast.success(existing ? "Override updated" : "Override saved", {
        description: `${key} at ${scope} scope`,
      });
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
      title={existing ? `Edit ${existing.key}` : "Set configuration override"}
      description={
        scope === "organization"
          ? "Organization overrides apply to every branch unless a branch-level override exists."
          : "Branch overrides take precedence over organization, system and built-in defaults for this branch only."
      }
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!key || raw.trim() === ""} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            {existing ? "Save override" : "Save override"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {existing ? (
          <InlineNote tone="neutral">
            Editing version <span className="font-semibold">v{existing.version}</span>. The save uses the current version as an optimistic lock; if another operator changed it first, the save fails and you can reload.
          </InlineNote>
        ) : null}
        <Field label="Key" required hint="Only registered keys can be set.">
          <Select value={key} onChange={(event) => setKey(event.target.value)} disabled={!!existing}>
            <option value="">Select key…</option>
            {optionKeys.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </Select>
        </Field>
        <Field
          label="Value"
          required
          error={editorError}
          hint='Enter JSON: numbers, true/false, quoted strings, arrays or objects. Bare plain text without JSON punctuation is stored as a string.'
        >
          <Textarea
            rows={5}
            value={raw}
            onChange={(event) => setRaw(event.target.value)}
            className="mono !text-[0.8rem]"
            placeholder='e.g. 14 or true or "Asia/Karachi" or {"days": 7}'
            invalid={!!editorError}
          />
        </Field>
        {raw.trim() !== "" && parsedPreview.ok ? (
          <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3 py-2">
            <span className="text-[0.7rem] font-bold uppercase tracking-[0.12em] text-[var(--muted)]">Will store</span>
            <span className="mono ml-2 text-[0.78rem] text-[var(--ink)]">
              {typeof parsedPreview.value} · {formatValue(parsedPreview.value)}
            </span>
          </div>
        ) : null}
        <FormSection title="Audit note">
          <Field label="Reason" hint="Optional context shown in the audit trail.">
            <Input value={reason} onChange={(event) => setReason(event.target.value)} placeholder="e.g. Align weighbridge tolerance with SOP-14" />
          </Field>
        </FormSection>
      </div>
    </Sheet>
  );
}

/* ========================================================================== */
/*  System defaults (platform)                                                */
/* ========================================================================== */

function SystemTab({ canWrite }: { canWrite: boolean }) {
  const queryClient = useQueryClient();
  const [editTarget, setEditTarget] = useState<{ key?: string; existing?: any } | null>(null);

  const system = useQuery({
    queryKey: ["config-system-values"],
    queryFn: () => api.get<any[]>("/config/system/values", { org: false }),
  });

  const keys = useQuery({
    queryKey: ["config-keys"],
    queryFn: () => api.get<string[]>("/config/keys"),
  });

  const rows = system.data ?? [];

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["config-system-values"] });
    void queryClient.invalidateQueries({ queryKey: ["config-effective"] });
    void queryClient.invalidateQueries({ queryKey: ["config-resolve"] });
  };

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Key",
        accessorKey: "key",
        cell: ({ row }) => <span className="mono text-[0.8rem] font-semibold text-[var(--ink)]">{row.original.key}</span>,
      },
      {
        header: "System value",
        accessorKey: "value",
        cell: ({ row }) => (
          <code className="mono block max-w-[22rem] truncate rounded-lg bg-[var(--surface)] px-2 py-1 text-[0.76rem] text-[var(--ink-soft)]">
            {formatValue(row.original.value)}
          </code>
        ),
      },
      { header: "Version", accessorKey: "version", cell: ({ row }) => <span className="tabular text-[0.78rem] text-[var(--muted)]">v{row.original.version}</span> },
      {
        header: "Updated",
        accessorKey: "updated_at",
        cell: ({ row }) => <span className="text-[0.76rem] text-[var(--muted)]">{fmtDateTime(row.original.updated_at)}</span>,
      },
      {
        header: "",
        id: "actions",
        cell: ({ row }) =>
          canWrite ? (
            <div className="flex justify-end">
              <Button size="sm" variant="ghost" leftIcon={<Pencil className="size-3.5" />} onClick={(event) => { event.stopPropagation(); setEditTarget({ key: row.original.key, existing: row.original }); }}>
                Edit
              </Button>
            </div>
          ) : null,
      },
    ],
    [canWrite],
  );

  return (
    <div>
      <div className="mb-4">
        <InlineNote tone="primary">
          System defaults apply platform-wide to every organization that has not set an organization or branch override. Changes here are exceptionally powerful — review before saving.
        </InlineNote>
      </div>
      <DataTable
        data={rows}
        columns={columns}
        loading={system.isLoading}
        error={system.error}
        onRetry={() => void system.refetch()}
        getRowId={(row) => row.key}
        searchPlaceholder="Search system value key or value…"
        emptyTitle="No system overrides"
        emptyDescription="Every key currently resolves from built-in defaults unless an organization or branch overrides it."
        emptyAction={
          canWrite ? (
            <Button variant="primary" size="sm" leftIcon={<Pencil className="size-3.5" />} onClick={() => setEditTarget({})}>
              Set system value
            </Button>
          ) : undefined
        }
        toolbar={
          canWrite ? (
            <Button variant="primary" size="sm" leftIcon={<Pencil className="size-3.5" />} onClick={() => setEditTarget({})}>
              Set system value
            </Button>
          ) : null
        }
      />

      {editTarget ? (
        <SystemValueSheet
          initialKey={editTarget.key}
          existing={editTarget.existing}
          keys={keys.data ?? []}
          existingKeys={rows.map((r) => r.key)}
          onClose={() => setEditTarget(null)}
          onSaved={() => {
            setEditTarget(null);
            refresh();
          }}
        />
      ) : null}
    </div>
  );
}

function SystemValueSheet({
  initialKey,
  existing,
  keys,
  existingKeys,
  onClose,
  onSaved,
}: {
  initialKey?: string;
  existing?: any;
  keys: string[];
  existingKeys: string[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [key, setKey] = useState(existing?.key ?? initialKey ?? "");
  const [raw, setRaw] = useState(existing ? valueStringForEditor(existing.value) : "");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [editorError, setEditorError] = useState<string | null>(null);

  const options = useMemo(() => [...new Set([...keys, ...existingKeys])].sort(), [keys, existingKeys]);
  const parsedPreview = useMemo(() => parseValueInput(raw), [raw]);

  const submit = async () => {
    const parsed = parseValueInput(raw);
    if (!parsed.ok) {
      setEditorError(parsed.error);
      return;
    }
    setEditorError(null);
    setBusy(true);
    setError(null);
    try {
      await api.put("/config/system/values", {
        org: false,
        body: {
          key,
          value: parsed.value,
          expected_version: existing?.version ?? null,
          reason: reason.trim() || null,
        },
      });
      toast.success("System value saved", { description: key });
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
      title={existing ? `Edit system value · ${existing.key}` : "Set system default"}
      description="System defaults sit above built-in defaults and beneath organization and branch overrides. They affect every organization on the platform."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!key || raw.trim() === ""} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Save system value
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Key" required>
          <Select value={key} onChange={(event) => setKey(event.target.value)} disabled={!!existing}>
            <option value="">Select key…</option>
            {options.map((item) => (
              <option key={item} value={item}>
                {item}
              </option>
            ))}
          </Select>
        </Field>
        <Field
          label="Value"
          required
          error={editorError}
          hint="JSON typed value. Bare plain text is stored as a string."
        >
          <Textarea
            rows={5}
            value={raw}
            onChange={(event) => setRaw(event.target.value)}
            className="mono !text-[0.8rem]"
            placeholder='e.g. 12 or false or "default"'
            invalid={!!editorError}
          />
        </Field>
        {raw.trim() !== "" && parsedPreview.ok ? (
          <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3 py-2">
            <span className="text-[0.7rem] font-bold uppercase tracking-[0.12em] text-[var(--muted)]">Will store</span>
            <span className="mono ml-2 text-[0.78rem] text-[var(--ink)]">
              {typeof parsedPreview.value} · {formatValue(parsedPreview.value)}
            </span>
          </div>
        ) : null}
        <Field label="Reason" hint="Recorded in the platform audit trail.">
          <Input value={reason} onChange={(event) => setReason(event.target.value)} placeholder="e.g. Raise default weigh tolerance for monsoon season" />
        </Field>
        {existing ? (
          <InlineNote tone="amber">
            Optimistic lock: this edit targets version <span className="font-semibold">v{existing.version}</span>. A concurrent change will reject the save.
          </InlineNote>
        ) : null}
      </div>
    </Sheet>
  );
}
