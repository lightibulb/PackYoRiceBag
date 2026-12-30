import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Ban,
  Building2,
  CheckCircle2,
  Copy,
  Globe2,
  KeyRound,
  Power,
  ShieldAlert,
  UserCheck,
  UserX,
  Users,
} from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { CopyButton, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormGrid, Input, Select } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard } from "@/components/ui/Layout";
import { ActionDialog } from "@/components/ui/Overlay";
import { useAuth, usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { fmtDateTime, fmtPermission } from "@/lib/format";

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function isForbidden(error: unknown): boolean {
  return !!error && typeof error === "object" && "status" in error && (error as { status?: number }).status === 403;
}

export function PlatformPage() {
  const { can } = usePermissions();
  const [provisioned, setProvisioned] = useState<any | null>(null);

  const canProvision = can("iam:platform.organizations.create");
  const canActivate = can("iam:platform.users.activate");
  const canDeactivate = can("iam:platform.users.deactivate");

  return (
    <div>
      <PageHeader
        eyebrow="Platform"
        title="Platform operations"
        description="Global controls that sit above any single organization. Platform authority is granted only by platform-marked roles and is enforced by the API independently of organization membership."
        icon={Globe2}
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        <SpotlightCard className="p-4">
          <div className="flex items-center gap-2">
            <Building2 className="size-4 text-[var(--primary)]" />
            <SectionLabel>Organization provisioning</SectionLabel>
          </div>
          <p className="mt-2 text-[0.82rem] leading-relaxed text-[var(--ink-soft)]">
            Creates a tenant with its first administrator and a standard account bootstrap in one atomic operation.
          </p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <div className="flex items-center gap-2">
            <Power className="size-4 text-[var(--info)]" />
            <SectionLabel>Global account kill switch</SectionLabel>
          </div>
          <p className="mt-2 text-[0.82rem] leading-relaxed text-[var(--ink-soft)]">
            Activating or deactivating an account applies across every organization and revokes all live sessions.
          </p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <div className="flex items-center gap-2">
            <ShieldAlert className="size-4 text-[var(--amber)]" />
            <SectionLabel>Continuity guard</SectionLabel>
          </div>
          <p className="mt-2 text-[0.82rem] leading-relaxed text-[var(--ink-soft)]">
            The last active platform administrator cannot be deactivated, and operators cannot lock themselves out.
          </p>
        </SpotlightCard>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.1fr_0.9fr]">
        <ProvisionOrganizationCard
          canProvision={canProvision}
          provisioned={provisioned}
          onProvisioned={(org) => setProvisioned(org)}
        />
        <GlobalUserAccessCard
          canActivate={canActivate}
          canDeactivate={canDeactivate}
          canListOrgUsers={can("iam:users.read")}
        />
      </div>
    </div>
  );
}

function ProvisionOrganizationCard({
  canProvision,
  provisioned,
  onProvisioned,
}: {
  canProvision: boolean;
  provisioned: any | null;
  onProvisioned: (org: any) => void;
}) {
  const queryClient = useQueryClient();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [adminName, setAdminName] = useState("");
  const [adminIdentity, setAdminIdentity] = useState("");
  const [adminPassword, setAdminPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [validation, setValidation] = useState<Record<string, string>>({});

  const forbidden = isForbidden(error);

  const validate = () => {
    const next: Record<string, string> = {};
    if (!code.trim()) next.code = "Organization code is required.";
    else if (code.trim().length > 50) next.code = "Maximum 50 characters.";
    if (!name.trim()) next.name = "Organization name is required.";
    if (!adminName.trim()) next.adminName = "Administrator display name is required.";
    if (!adminIdentity.trim()) next.adminIdentity = "Administrator login identity is required.";
    else if (adminIdentity.trim().length < 3) next.adminIdentity = "At least 3 characters.";
    if (!adminPassword) next.adminPassword = "An initial password is required.";
    else if (adminPassword.length < 8) next.adminPassword = "Use at least 8 characters.";
    setValidation(next);
    return Object.keys(next).length === 0;
  };

  const submit = async () => {
    setError(null);
    if (!validate()) return;
    setBusy(true);
    try {
      const org = await api.post<any>("/org/platform/organizations", {
        org: false,
        body: {
          code: code.trim().toUpperCase(),
          name: name.trim(),
          admin_login_identity: adminIdentity.trim(),
          admin_password: adminPassword,
          admin_display_name: adminName.trim(),
        },
      });
      toast.success("Organization provisioned", { description: `${org.code} · ${org.name}` });
      onProvisioned(org);
      setCode("");
      setName("");
      setAdminName("");
      setAdminIdentity("");
      setAdminPassword("");
      void queryClient.invalidateQueries({ queryKey: ["audit-platform-events"] });
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const reset = () => {
    setCode("");
    setName("");
    setAdminName("");
    setAdminIdentity("");
    setAdminPassword("");
    setValidation({});
    setError(null);
  };

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <SectionLabel>Provision organization</SectionLabel>
          <p className="mt-1 max-w-md text-[0.82rem] leading-relaxed text-[var(--muted)]">
            Create a new tenant and its first administrator. The administrator signs in with the credentials you set and
            selects this organization at the workspace gate.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--primary-soft)] px-2.5 py-1 text-[0.75rem] font-bold uppercase tracking-wide text-[var(--primary)]">
          <Globe2 className="size-3" /> Global scope
        </span>
      </div>

      {forbidden ? (
        <div className="mt-4">
          <ProblemAlert
            error={{
              title: "Platform authority required",
              detail: `Your account does not hold the platform capability ${fmtPermission("iam:platform.organizations.create")}. Platform capabilities come only from platform roles, not organization roles.`,
            }}
          />
        </div>
      ) : null}

      {error && !forbidden ? (
        <div className="mt-4">
          <ProblemAlert error={error} />
        </div>
      ) : null}

      {provisioned ? (
        <div className="mt-4 rounded-2xl border border-[color-mix(in_srgb,var(--pine)_30%,var(--line))] bg-[var(--pine-soft)] p-4">
          <div className="flex items-center gap-2 text-[var(--pine)]">
            <CheckCircle2 className="size-4" />
            <p className="text-[0.84rem] font-semibold">Organization provisioned</p>
          </div>
          <KeyValue
            className="mt-3 rounded-xl border border-[var(--line)] bg-[var(--panel)] p-3"
            columns={2}
            items={[
              { label: "Name", value: provisioned.name },
              { label: "Code", value: <span className="mono">{provisioned.code}</span> },
              { label: "Status", value: <StatusPill status={provisioned.status} /> },
              {
                label: "Organization ID",
                value: (
                  <span className="flex items-center gap-1.5">
                    <span className="mono break-all text-[0.72rem]">{provisioned.id}</span>
                    <CopyButton value={provisioned.id} label="Copy" className="!size-6 !p-0" />
                  </span>
                ),
              },
            ]}
          />
          <InlineNote tone="primary" className="mt-3">
            Share the organization ID with users so they can enter the workspace. The administrator can manage branches,
            users and roles once signed in.
          </InlineNote>
        </div>
      ) : null}

      <form
        className="mt-5 space-y-4"
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        <FormGrid cols={2}>
          <Field label="Organization code" required error={validation.code} hint="Uppercase key, e.g. PKR.">
            <Input
              value={code}
              onChange={(event) => setCode(event.target.value.toUpperCase())}
              className="mono"
              placeholder="e.g. PKR"
              maxLength={50}
              invalid={!!validation.code}
              disabled={!canProvision}
            />
          </Field>
          <Field label="Organization name" required error={validation.name}>
            <Input
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="e.g. PackYo Rice Bag Mills"
              invalid={!!validation.name}
              disabled={!canProvision}
            />
          </Field>
        </FormGrid>

        <div className="rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <div className="flex items-center gap-2">
            <KeyRound className="size-4 text-[var(--primary)]" />
            <SectionLabel>First administrator</SectionLabel>
          </div>
          <FormGrid cols={2} className="mt-3">
            <Field label="Display name" required error={validation.adminName}>
              <Input
                value={adminName}
                onChange={(event) => setAdminName(event.target.value)}
                placeholder="e.g. Imran Sheikh"
                invalid={!!validation.adminName}
                disabled={!canProvision}
              />
            </Field>
            <Field label="Login identity" required error={validation.adminIdentity}>
              <Input
                value={adminIdentity}
                onChange={(event) => setAdminIdentity(event.target.value)}
                autoComplete="off"
                placeholder="e.g. imran@packyorficebag.pk"
                invalid={!!validation.adminIdentity}
                disabled={!canProvision}
              />
            </Field>
            <Field
              label="Initial password"
              required
              error={validation.adminPassword}
              hint="At least 8 characters. Share through a secure channel."
              className="sm:col-span-2"
            >
              <Input
                type="password"
                value={adminPassword}
                onChange={(event) => setAdminPassword(event.target.value)}
                autoComplete="new-password"
                invalid={!!validation.adminPassword}
                disabled={!canProvision}
              />
            </Field>
          </FormGrid>
        </div>

        <div className="flex flex-wrap items-center justify-end gap-2">
          <Button variant="ghost" onClick={reset} disabled={busy || !canProvision}>
            Clear
          </Button>
          <Button
            type="submit"
            variant="primary"
            loading={busy}
            disabled={!canProvision}
            leftIcon={<Building2 className="size-4" />}
          >
            Provision organization
          </Button>
        </div>
      </form>
    </Card>
  );
}

function GlobalUserAccessCard({
  canActivate,
  canDeactivate,
  canListOrgUsers,
}: {
  canActivate: boolean;
  canDeactivate: boolean;
  canListOrgUsers: boolean;
}) {
  const { user: myUser } = useAuth();
  const myUserId = myUser?.user_id;
  const queryClient = useQueryClient();
  const [userId, setUserId] = useState("");
  const [action, setAction] = useState<"activate" | "deactivate">("deactivate");
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [result, setResult] = useState<any | null>(null);
  const [error, setError] = useState<unknown>(null);

  const orgUsers = useQuery({
    queryKey: ["iam-users", "platform-picker"],
    queryFn: () => api.get<any[]>("/iam/users"),
    enabled: canListOrgUsers,
    retry: false,
  });

  const pickerOptions = useMemo(() => orgUsers.data ?? [], [orgUsers.data]);
  const canRun = action === "activate" ? canActivate : canDeactivate;
  const validUuid = UUID_PATTERN.test(userId.trim());
  const selectedFromOrg = pickerOptions.find((u) => u.user_id === userId.trim());
  const isSelf = myUserId === userId.trim();
  const forbidden = isForbidden(error);

  const openConfirm = () => {
    setError(null);
    if (!validUuid) return;
    setConfirmOpen(true);
  };

  const runAction = async () => {
    setError(null);
    const targetId = userId.trim();
    try {
      const updated = await api.post<any>(`/iam/platform/users/${targetId}/${action}`, { org: false });
      setResult(updated);
      toast.success(action === "activate" ? "Account activated globally" : "Account deactivated globally", {
        description: updated.display_name ?? updated.login_identity,
      });
      setConfirmOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["iam-users"] });
      void queryClient.invalidateQueries({ queryKey: ["audit-platform-events"] });
    } catch (err) {
      setError(err);
      toast.error(errorMessage(err));
      setConfirmOpen(false);
      throw err;
    }
  };

  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <SectionLabel>Global account access</SectionLabel>
          <p className="mt-1 max-w-md text-[0.82rem] leading-relaxed text-[var(--muted)]">
            Activate or deactivate an account platform-wide. Deactivation revokes every active session immediately and
            blocks sign-in to every organization.
          </p>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--info-soft)] px-2.5 py-1 text-[0.75rem] font-bold uppercase tracking-wide text-[var(--info)]">
          <Users className="size-3" /> All tenants
        </span>
      </div>

      {forbidden ? (
        <div className="mt-4">
          <ProblemAlert
            error={{
              title: "Platform authority required",
              detail:
                "Your account does not hold the platform capability for this action. Platform capabilities come only from platform roles.",
            }}
          />
        </div>
      ) : null}

      {error && !forbidden ? (
        <div className="mt-4">
          <ProblemAlert error={error} />
        </div>
      ) : null}

      {result ? (
        <div className="mt-4 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              {result.is_active ? (
                <UserCheck className="size-4 text-[var(--pine)]" />
              ) : (
                <UserX className="size-4 text-[var(--danger)]" />
              )}
              <p className="text-[0.84rem] font-semibold text-[var(--ink)]">
                {result.is_active ? "Account is active" : "Account is deactivated"}
              </p>
            </div>
            <StatusBadge status={result.is_active ? "active" : "inactive"} />
          </div>
          <KeyValue
            className="mt-3"
            columns={2}
            items={[
              { label: "Display name", value: result.display_name },
              { label: "Login identity", value: <span className="mono">{result.login_identity}</span> },
              { label: "User ID", value: <span className="mono break-all text-[0.72rem]">{result.user_id}</span> },
              { label: "Status", value: <StatusPill status={result.is_active ? "active" : "inactive"} /> },
            ]}
          />
          {!result.is_active ? (
            <InlineNote tone="amber" className="mt-3">
              All sessions for this account were revoked. Reactivate it to allow sign-in again; organization
              memberships and role grants are preserved.
            </InlineNote>
          ) : null}
        </div>
      ) : null}

      <div className="mt-5 space-y-4">
        {action === "deactivate" ? (
          <InlineNote tone="amber">
            <span className="inline-flex items-start gap-1.5">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
              <span>
                Deactivation is disruptive: the user is signed out everywhere. The last active platform administrator
                and your own account cannot be deactivated.
              </span>
            </span>
          </InlineNote>
        ) : null}

        {canListOrgUsers && pickerOptions.length > 0 ? (
          <Field
            label="Pick a member from the current organization"
            hint="Only for convenience — any account UUID across any organization can be targeted below."
          >
            <Select
              value={pickerOptions.some((u) => u.user_id === userId.trim()) ? userId.trim() : ""}
              onChange={(event) => {
                setUserId(event.target.value);
                setError(null);
              }}
            >
              <option value="">Choose a member…</option>
              {pickerOptions.map((user) => (
                <option key={user.user_id} value={user.user_id}>
                  {user.display_name} · {user.login_identity} {user.is_active ? "" : "(inactive)"}
                </option>
              ))}
            </Select>
          </Field>
        ) : null}

        <Field
          label="Account UUID"
          required
          error={userId.trim() && !validUuid ? "Enter a complete UUID." : null}
          hint="Paste the user's account UUID. Account administration is not scoped to an organization."
        >
          <Input
            value={userId}
            onChange={(event) => {
              setUserId(event.target.value);
              setError(null);
            }}
            className="mono"
            placeholder="00000000-0000-0000-0000-000000000000"
            autoComplete="off"
            spellCheck={false}
          />
        </Field>

        {selectedFromOrg ? (
          <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3 py-2 text-[0.78rem] text-[var(--ink-soft)]">
            <span className="font-semibold">{selectedFromOrg.display_name}</span> ·{" "}
            <span className="mono text-[0.72rem] text-[var(--muted)]">{selectedFromOrg.login_identity}</span> · currently{" "}
            {selectedFromOrg.is_active ? "active" : "inactive"}
          </div>
        ) : null}

        <Field label="Action" required>
          <div className="grid grid-cols-2 gap-2">
            {(
              [
                {
                  value: "deactivate" as const,
                  label: "Deactivate",
                  desc: "Blocks sign-in everywhere",
                  icon: UserX,
                  enabled: canDeactivate,
                },
                {
                  value: "activate" as const,
                  label: "Activate",
                  desc: "Restores global sign-in",
                  icon: UserCheck,
                  enabled: canActivate,
                },
              ]
            ).map((item) => {
              const Icon = item.icon;
              const selected = action === item.value;
              return (
                <button
                  key={item.value}
                  type="button"
                  disabled={!item.enabled}
                  onClick={() => {
                    setAction(item.value);
                    setError(null);
                  }}
                  className={`flex items-start gap-2.5 rounded-2xl border p-3 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-45 ${
                    selected
                      ? item.value === "deactivate"
                        ? "border-[var(--danger)] bg-[color-mix(in_srgb,#9b1c2c_8%,var(--panel))]"
                        : "border-[var(--pine)] bg-[var(--pine-soft)]"
                      : "border-[var(--line)] bg-[var(--surface)] hover:border-[var(--line-strong)]"
                  }`}
                >
                  <Icon
                    className={`mt-0.5 size-4 shrink-0 ${
                      item.value === "deactivate" ? "text-[var(--danger)]" : "text-[var(--pine)]"
                    }`}
                  />
                  <span>
                    <span className="block text-[0.84rem] font-semibold text-[var(--ink)]">{item.label}</span>
                    <span className="mt-0.5 block text-[0.72rem] leading-snug text-[var(--muted)]">{item.desc}</span>
                  </span>
                </button>
              );
            })}
          </div>
        </Field>

        {isSelf && action === "deactivate" ? (
          <InlineNote tone="amber">
            You are targeting your own account. The server refuses self-deactivation to prevent lockout.
          </InlineNote>
        ) : null}

        <div className="flex justify-end">
          <Button
            variant={action === "deactivate" ? "danger" : "primary"}
            disabled={!validUuid || !canRun}
            leftIcon={action === "deactivate" ? <Ban className="size-4" /> : <CheckCircle2 className="size-4" />}
            onClick={openConfirm}
          >
            {action === "deactivate" ? "Deactivate account" : "Activate account"}
          </Button>
        </div>
      </div>

      <ActionDialog
        open={confirmOpen}
        onOpenChange={setConfirmOpen}
        title={
          action === "deactivate"
            ? "Deactivate this account across every organization?"
            : "Activate this account globally?"
        }
        description={
          action === "deactivate"
            ? "The account is blocked from signing in everywhere and all live sessions are revoked immediately. Memberships and role grants are kept."
            : "The account regains sign-in ability. It will still only see organizations where it holds an active membership and role grants."
        }
        confirmLabel={action === "deactivate" ? "Deactivate globally" : "Activate globally"}
        tone={action === "deactivate" ? "danger" : "primary"}
        onConfirm={runAction}
      >
        <div className="rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3 py-2.5 text-[0.8rem] text-[var(--ink-soft)]">
          <p className="font-semibold text-[var(--ink)]">
            {selectedFromOrg ? selectedFromOrg.display_name : "Target account"}
          </p>
          <p className="mono mt-0.5 break-all text-[0.72rem] text-[var(--muted)]">{userId.trim()}</p>
          {result?.user_id === userId.trim() ? (
            <p className="mt-1 text-[0.74rem] text-[var(--muted)]">
              Last updated {fmtDateTime(new Date().toISOString())}
            </p>
          ) : null}
        </div>
      </ActionDialog>
    </Card>
  );
}
