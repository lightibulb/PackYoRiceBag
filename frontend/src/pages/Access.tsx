import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  Ban,
  Check,
  CheckCircle2,
  KeyRound,
  Lock,
  Plus,
  Save,
  Search,
  Shield,
  ShieldCheck,
  UserMinus,
  UserPlus,
  Users,
} from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Checkbox, Field, FormGrid, FormSection, Input, Select, Textarea } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard, TabPanel, Tabs } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { useAuth, usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { fmtPermission, fmtPermissionModule } from "@/lib/format";

type TabKey = "users" | "roles" | "permissions";

export function AccessPage() {
  const { can } = usePermissions();
  const [tab, setTab] = useState<TabKey>("users");

  const canUsers = can("iam:users.read");
  const canRoles = can("iam:roles.read");
  const canPerms = can("iam:permissions.read");

  if (!canUsers && !canRoles && !canPerms) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view users, roles or permissions." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Governance"
        title="Access control"
        description="Who can enter this organization and what they may do. Roles bundle fine-grained capabilities; memberships bind accounts to the organization and role grants bestow permissions."
        icon={ShieldCheck}
      />
      <Tabs
        value={tab}
        onValueChange={(next) => setTab(next as TabKey)}
        tabs={[
          ...(canUsers ? [{ value: "users" as TabKey, label: "Members & users", icon: Users }] : []),
          ...(canRoles ? [{ value: "roles" as TabKey, label: "Roles", icon: Shield }] : []),
          ...(canPerms ? [{ value: "permissions" as TabKey, label: "Permission catalogue", icon: KeyRound }] : []),
        ]}
      >
        <TabPanel value="users">
          <UsersTab />
        </TabPanel>
        <TabPanel value="roles">
          <RolesTab />
        </TabPanel>
        <TabPanel value="permissions">
          <PermissionsTab />
        </TabPanel>
      </Tabs>
    </div>
  );
}

/* ========================================================================== */
/*  Users                                                                     */
/* ========================================================================== */

function UsersTab() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [addMemberOpen, setAddMemberOpen] = useState(false);
  const [detailTarget, setDetailTarget] = useState<any | null>(null);

  const users = useQuery({
    queryKey: ["iam-users"],
    queryFn: () => api.get<any[]>("/iam/users"),
  });

  const roles = useQuery({
    queryKey: ["iam-roles"],
    queryFn: () => api.get<any[]>("/iam/roles"),
    enabled: can("iam:roles.read"),
  });

  const rows = users.data ?? [];

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Member",
        accessorKey: "display_name",
        cell: ({ row }) => (
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-[var(--primary-soft)] font-display-clean text-[0.86rem] font-semibold text-[var(--primary)]">
              {(row.original.display_name ?? "?").slice(0, 1).toUpperCase()}
            </span>
            <div className="min-w-0">
              <p className="truncate text-[0.86rem] font-semibold text-[var(--ink)]">{row.original.display_name}</p>
              <p className="mono truncate text-[0.72rem] text-[var(--muted)]">{row.original.login_identity}</p>
            </div>
          </div>
        ),
      },
      {
        header: "Account",
        accessorKey: "is_active",
        cell: ({ row }) => <StatusPill status={row.original.is_active ? "active" : "inactive"} />,
      },
      {
        header: "User ID",
        accessorKey: "user_id",
        cell: ({ row }) => <span className="mono text-[0.7rem] text-[var(--muted)]">{row.original.user_id}</span>,
      },
      {
        header: "",
        id: "open",
        cell: ({ row }) => (
          <Button size="sm" variant="ghost" onClick={(event) => { event.stopPropagation(); setDetailTarget(row.original); }}>
            Manage
          </Button>
        ),
      },
    ],
    [],
  );

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["iam-users"] });
    void queryClient.invalidateQueries({ queryKey: ["iam-effective"] });
  };

  const activeCount = rows.filter((u) => u.is_active).length;

  return (
    <div>
      <div className="mb-5 grid gap-3 sm:grid-cols-3">
        <SpotlightCard className="p-4">
          <SectionLabel>Organization members</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--ink)]">{rows.length}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Accounts visible in this organization</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Active accounts</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--pine)]">{activeCount}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Able to authenticate right now</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Roles available</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--plum)]">{roles.data?.filter((r) => r.is_active).length ?? "—"}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Active roles that can be granted</p>
        </SpotlightCard>
      </div>

      <DataTable
        data={rows}
        columns={columns}
        loading={users.isLoading}
        error={users.error}
        onRetry={() => void users.refetch()}
        onRowClick={(row) => setDetailTarget(row)}
        getRowId={(row) => row.user_id}
        searchPlaceholder="Search name or login identity…"
        emptyTitle="No members yet"
        emptyDescription="Create a user account and add it to this organization. Then grant a role so the user receives permissions."
        emptyAction={
          can("iam:users.create") ? (
            <Button variant="primary" size="sm" leftIcon={<UserPlus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              Create user
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            {can("iam:memberships.grant") ? (
              <Button variant="secondary" size="sm" leftIcon={<UserPlus className="size-3.5" />} onClick={() => setAddMemberOpen(true)}>
                Add existing account
              </Button>
            ) : null}
            {can("iam:users.create") ? (
              <Button variant="primary" size="sm" leftIcon={<UserPlus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                Create user
              </Button>
            ) : null}
          </>
        }
      />

      {createOpen ? (
        <CreateUserSheet
          onClose={() => setCreateOpen(false)}
          onCreated={(user, membershipNote) => {
            setCreateOpen(false);
            refresh();
            if (membershipNote) toast.warning("User created, but membership was not added", { description: membershipNote });
            setDetailTarget(user);
          }}
        />
      ) : null}

      {addMemberOpen ? (
        <AddMemberSheet
          onClose={() => setAddMemberOpen(false)}
          onAdded={() => {
            setAddMemberOpen(false);
            refresh();
          }}
        />
      ) : null}

      {detailTarget ? (
        <UserDetailSheet
          user={detailTarget}
          roles={roles.data ?? []}
          onClose={() => setDetailTarget(null)}
          onChanged={() => {
            refresh();
            setDetailTarget(null);
          }}
        />
      ) : null}
    </div>
  );
}

function CreateUserSheet({
  onClose,
  onCreated,
}: {
  onClose: () => void;
  onCreated: (user: any, membershipNote?: string) => void;
}) {
  const [displayName, setDisplayName] = useState("");
  const [identity, setIdentity] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const user = await api.post<any>("/iam/users", {
        body: {
          login_identity: identity.trim(),
          password,
          display_name: displayName.trim(),
        },
      });
      let membershipNote: string | undefined;
      try {
        await api.post("/iam/memberships", { body: { user_id: user.user_id } });
        toast.success("User created and added to organization", { description: user.login_identity });
      } catch (membershipError) {
        membershipNote = errorMessage(membershipError);
      }
      onCreated(user, membershipNote);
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
      title="Create user account"
      description="Accounts are global identities. Creating a user here also adds the account as a member of the active organization so a role can be granted."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            loading={busy}
            disabled={!displayName.trim() || !identity.trim() || !password}
            leftIcon={<UserPlus className="size-4" />}
            onClick={() => void submit()}
          >
            Create user
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Display name" required>
          <Input value={displayName} onChange={(event) => setDisplayName(event.target.value)} placeholder="e.g. Ayesha Khan" />
        </Field>
        <Field label="Login identity" required hint="Email address or username used to sign in. Must be globally unique.">
          <Input value={identity} onChange={(event) => setIdentity(event.target.value)} autoComplete="off" placeholder="e.g. ayesha@packyorficebag.pk" />
        </Field>
        <Field label="Initial password" required hint="Choose a strong password and share it through a secure channel; the user can change it after signing in.">
          <Input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="new-password" />
        </Field>
        <InlineNote tone="primary">
          After creation, grant an appropriate role from the user record. Users without roles can sign in but cannot see any module.
        </InlineNote>
      </div>
    </Sheet>
  );
}

function AddMemberSheet({ onClose, onAdded }: { onClose: () => void; onAdded: () => void }) {
  const [userId, setUserId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const validUuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(userId.trim());

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post("/iam/memberships", { body: { user_id: userId.trim() } });
      toast.success("Membership granted", { description: "The account can now be granted roles in this organization." });
      onAdded();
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
      title="Add existing account to organization"
      description="Use this when an account already exists on another organization or the platform. Grants a membership without creating a new account."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!validUuid} leftIcon={<UserPlus className="size-4" />} onClick={() => void submit()}>
            Grant membership
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="User ID" required hint="Paste the account's UUID. It must be a valid UUID of an existing user." error={userId && !validUuid ? "Enter a complete UUID." : null}>
          <Input value={userId} onChange={(event) => setUserId(event.target.value)} className="mono" placeholder="00000000-0000-0000-0000-000000000000" />
        </Field>
        <InlineNote tone="amber">
          Granting a membership does not give permissions by itself. Open the member afterwards and grant one or more roles.
        </InlineNote>
      </div>
    </Sheet>
  );
}

function UserDetailSheet({
  user,
  roles,
  onClose,
  onChanged,
}: {
  user: any;
  roles: any[];
  onClose: () => void;
  onChanged: () => void;
}) {
  const { can } = usePermissions();
  const { user: myUser } = useAuth();
  const myUserId = myUser?.user_id;
  const queryClient = useQueryClient();
  const [roleToGrant, setRoleToGrant] = useState("");
  const [roleToRevoke, setRoleToRevoke] = useState("");
  const [revokeMembershipOpen, setRevokeMembershipOpen] = useState(false);
  const [busyGrant, setBusyGrant] = useState(false);
  const [busyRevoke, setBusyRevoke] = useState(false);

  const effective = useQuery({
    queryKey: ["iam-effective", user.user_id],
    queryFn: () => api.get<any>(`/iam/users/${user.user_id}/permissions`),
    retry: false,
  });

  const activeRoles = roles.filter((r) => r.is_active);
  const grouped = useMemo(() => {
    const map = new Map<string, string[]>();
    for (const code of (effective.data?.permissions ?? []) as string[]) {
      const module = code.split(":")[0] ?? "other";
      const bucket = map.get(module) ?? [];
      bucket.push(code);
      map.set(module, bucket);
    }
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [effective.data]);

  const grantRole = async () => {
    if (!roleToGrant) return;
    setBusyGrant(true);
    try {
      await api.post(`/iam/users/${user.user_id}/roles`, { body: { role_id: roleToGrant } });
      toast.success("Role granted", { description: roles.find((r) => r.role_id === roleToGrant)?.name });
      setRoleToGrant("");
      void queryClient.invalidateQueries({ queryKey: ["iam-effective", user.user_id] });
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusyGrant(false);
    }
  };

  const revokeRole = async () => {
    if (!roleToRevoke) return;
    setBusyRevoke(true);
    try {
      await api.delete(`/iam/users/${user.user_id}/roles/${roleToRevoke}`);
      toast.success("Role revoked", { description: roles.find((r) => r.role_id === roleToRevoke)?.name });
      setRoleToRevoke("");
      void queryClient.invalidateQueries({ queryKey: ["iam-effective", user.user_id] });
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setBusyRevoke(false);
    }
  };

  const revokeMembership = async () => {
    try {
      await api.delete(`/iam/memberships/${user.user_id}`);
      toast.success("Membership revoked", { description: `${user.display_name} no longer belongs to this organization.` });
      onChanged();
    } catch (err) {
      toast.error(errorMessage(err));
      throw err;
    }
  };

  const isSelf = myUserId === user.user_id;

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          {user.display_name} <StatusBadge status={user.is_active ? "active" : "inactive"} />
        </span>
      }
      description={`${user.login_identity} · user ${user.user_id}`}
      size="lg"
    >
      <div className="space-y-5">
        {isSelf ? <InlineNote tone="amber">This is your own account. Removing your own membership or last admin role can lock you out.</InlineNote> : null}

        <Card className="p-5">
          <SectionLabel>Account</SectionLabel>
          <KeyValue
            className="mt-4"
            columns={2}
            items={[
              { label: "Display name", value: user.display_name },
              { label: "Login identity", value: <span className="mono">{user.login_identity}</span> },
              { label: "Account status", value: <StatusPill status={user.is_active ? "active" : "inactive"} /> },
              { label: "User ID", value: <span className="mono text-[0.72rem]">{user.user_id}</span> },
            ]}
          />
        </Card>

        <div>
          <div className="flex items-center justify-between gap-2">
            <SectionLabel>Effective permissions ({effective.data?.permissions?.length ?? "…"})</SectionLabel>
            <Button size="sm" variant="ghost" onClick={() => void effective.refetch()}>
              Refresh
            </Button>
          </div>
          {effective.isLoading ? (
            <div className="skeleton mt-2.5 h-24 rounded-2xl" />
          ) : effective.isError ? (
            <div className="mt-2.5">
              <ProblemAlert error={effective.error} />
            </div>
          ) : grouped.length === 0 ? (
            <div className="mt-2.5">
              <InlineNote tone="amber">No permissions yet — this member has no active role grants in this organization.</InlineNote>
            </div>
          ) : (
            <div className="mt-2.5 space-y-2.5">
              {grouped.map(([module, codes]) => (
                <div key={module} className="rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-3.5">
                  <p className="text-[0.7rem] font-bold text-[var(--primary)]">{fmtPermissionModule(module)}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {codes.map((code) => (
                      <span key={code} className="rounded-lg border border-[var(--line)] bg-[var(--panel)] px-2 py-0.5 text-[0.7rem] text-[var(--ink-soft)]">
                        {fmtPermission(code)}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {can("iam:users.roles.grant") ? (
          <FormSection title="Grant role" description="Role grants apply within this organization only. The effective permissions above update immediately.">
            <div className="flex flex-wrap items-end gap-2.5">
              <Field label="Role" className="min-w-[15rem] flex-1">
                <Select value={roleToGrant} onChange={(event) => setRoleToGrant(event.target.value)}>
                  <option value="">Select active role…</option>
                  {activeRoles.map((role) => (
                    <option key={role.role_id} value={role.role_id}>
                      {role.name}
                      {role.is_system ? " (system)" : ""}
                    </option>
                  ))}
                </Select>
              </Field>
              <Button variant="primary" loading={busyGrant} disabled={!roleToGrant} leftIcon={<Plus className="size-4" />} onClick={() => void grantRole()}>
                Grant
              </Button>
            </div>
          </FormSection>
        ) : null}

        {can("iam:users.roles.revoke") ? (
          <FormSection title="Revoke role" description="Removes the role grant by matching role. Use effective permissions above to confirm the outcome.">
            <div className="flex flex-wrap items-end gap-2.5">
              <Field label="Role" className="min-w-[15rem] flex-1">
                <Select value={roleToRevoke} onChange={(event) => setRoleToRevoke(event.target.value)}>
                  <option value="">Select role to revoke…</option>
                  {roles.map((role) => (
                    <option key={role.role_id} value={role.role_id}>
                      {role.name}
                      {role.is_system ? " (system)" : ""}
                    </option>
                  ))}
                </Select>
              </Field>
              <Button variant="ghost" loading={busyRevoke} disabled={!roleToRevoke} leftIcon={<UserMinus className="size-4" />} onClick={() => void revokeRole()}>
                Revoke
              </Button>
            </div>
          </FormSection>
        ) : null}

        {can("iam:memberships.revoke") ? (
          <div className="rounded-2xl border border-[color-mix(in_srgb,#9b1c2c_25%,var(--line))] bg-[color-mix(in_srgb,#9b1c2c_6%,var(--panel))] p-4">
            <p className="text-[0.84rem] font-semibold text-[var(--ink)]">Remove from organization</p>
            <p className="mt-1 text-[0.78rem] leading-relaxed text-[var(--muted)]">
              Revokes this account&apos;s membership and cascades all organization role grants. The global account and other organizations are untouched.
            </p>
            <Button
              size="sm"
              variant="danger"
              className="mt-3"
              leftIcon={<UserMinus className="size-3.5" />}
              disabled={isSelf}
              onClick={() => setRevokeMembershipOpen(true)}
            >
              Revoke membership
            </Button>
          </div>
        ) : null}
      </div>

      <ActionDialog
        open={revokeMembershipOpen}
        onOpenChange={setRevokeMembershipOpen}
        title={`Remove ${user.display_name} from this organization?`}
        description="All role grants for this membership are revoked immediately. The account itself remains active globally."
        confirmLabel="Revoke membership"
        tone="danger"
        onConfirm={revokeMembership}
      />
    </Sheet>
  );
}

/* ========================================================================== */
/*  Roles                                                                     */
/* ========================================================================== */

function RolesTab() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [createOpen, setCreateOpen] = useState(false);
  const [detailTarget, setDetailTarget] = useState<any | null>(null);
  const [deactivateTarget, setDeactivateTarget] = useState<any | null>(null);

  const roles = useQuery({
    queryKey: ["iam-roles"],
    queryFn: () => api.get<any[]>("/iam/roles"),
  });

  const rows = roles.data ?? [];

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Role",
        accessorKey: "name",
        cell: ({ row }) => (
          <div className="flex items-center gap-3">
            <span
              className={cn(
                "flex size-9 shrink-0 items-center justify-center rounded-xl",
                row.original.is_system ? "bg-[var(--info-soft)] text-[var(--info)]" : "bg-[var(--plum-soft)] text-[var(--plum)]",
              )}
            >
              {row.original.is_system ? <Lock className="size-4" /> : <Shield className="size-4" />}
            </span>
            <div className="min-w-0">
              <p className="flex flex-wrap items-center gap-2 text-[0.86rem] font-semibold text-[var(--ink)]">
                {row.original.name}
                {row.original.is_system ? (
                  <span className="rounded-full bg-[var(--info-soft)] px-2 py-0.5 text-[0.75rem] font-bold uppercase tracking-wide text-[var(--info)]">
                    System
                  </span>
                ) : null}
              </p>
              <p className="truncate text-[0.74rem] text-[var(--muted)]">{row.original.description || "No description"}</p>
            </div>
          </div>
        ),
      },
      { header: "Status", id: "status", cell: ({ row }) => <StatusBadge status={row.original.is_active ? "active" : "inactive"} /> },
      {
        header: "Scope",
        id: "scope",
        cell: ({ row }) => (
          <span className="text-[0.78rem] text-[var(--ink-soft)]">{row.original.org_id ? "Organization role" : "Global template"}</span>
        ),
      },
      {
        header: "",
        id: "actions",
        cell: ({ row }) => (
          <div className="flex justify-end gap-1">
            <Button size="sm" variant="ghost" onClick={(event) => { event.stopPropagation(); setDetailTarget(row.original); }}>
              {can("iam:roles.permissions.assign") || can("iam:roles.update") ? "Manage" : "View"}
            </Button>
          </div>
        ),
      },
    ],
    [can],
  );

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["iam-roles"] });
    void queryClient.invalidateQueries({ queryKey: ["iam-effective"] });
  };

  const deactivate = async () => {
    if (!deactivateTarget) return;
    try {
      await api.post(`/iam/roles/${deactivateTarget.role_id}/deactivate`);
      toast.success("Role deactivated");
      setDeactivateTarget(null);
      refresh();
    } catch (err) {
      toast.error(errorMessage(err));
      throw err;
    }
  };

  return (
    <div>
      <div className="mb-4">
        <InlineNote tone="primary">
          System roles are seeded platform templates and are read-only. Create organization roles to match the mill&apos;s duties — for example Gate Clerk, Lab Analyst, Procurement Manager.
        </InlineNote>
      </div>
      <DataTable
        data={rows}
        columns={columns}
        loading={roles.isLoading}
        error={roles.error}
        onRetry={() => void roles.refetch()}
        onRowClick={(row) => setDetailTarget(row)}
        getRowId={(row) => row.role_id}
        searchPlaceholder="Search role name or description…"
        emptyTitle="No roles"
        emptyDescription="Create a role and pick the permissions it bundles."
        emptyAction={
          can("iam:roles.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New role
            </Button>
          ) : undefined
        }
        toolbar={
          can("iam:roles.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New role
            </Button>
          ) : undefined
        }
      />

      {createOpen ? (
        <RoleSheet
          onClose={() => setCreateOpen(false)}
          onSaved={() => {
            setCreateOpen(false);
            refresh();
          }}
        />
      ) : null}

      {detailTarget ? (
        <RoleSheet
          existing={detailTarget}
          onClose={() => setDetailTarget(null)}
          onSaved={() => {
            setDetailTarget(null);
            refresh();
          }}
          onDeactivate={() => {
            setDeactivateTarget(detailTarget);
            setDetailTarget(null);
          }}
        />
      ) : null}

      <ActionDialog
        open={!!deactivateTarget}
        onOpenChange={(next) => !next && setDeactivateTarget(null)}
        title={`Deactivate ${deactivateTarget?.name ?? ""}?`}
        description="Inactive roles can no longer be granted. Existing grants continue to resolve unless revoked explicitly — review affected members."
        confirmLabel="Deactivate role"
        tone="danger"
        onConfirm={deactivate}
      />
    </div>
  );
}

function RoleSheet({
  existing,
  onClose,
  onSaved,
  onDeactivate,
}: {
  existing?: any;
  onClose: () => void;
  onSaved: () => void;
  onDeactivate?: () => void;
}) {
  const { can } = usePermissions();
  const isSystem = !!existing?.is_system;
  const queryClient = useQueryClient();

  const [name, setName] = useState(existing?.name ?? "");
  const [description, setDescription] = useState(existing?.description ?? "");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [permissionSearch, setPermissionSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [permsDirty, setPermsDirty] = useState(false);

  const canEdit = can("iam:roles.update") && !isSystem;
  const canEditPerms = (can("iam:roles.permissions.assign") || can("iam:roles.permissions.revoke")) && !isSystem;

  const permissions = useQuery({
    queryKey: ["iam-permissions"],
    queryFn: () => api.get<any[]>("/iam/permissions"),
    enabled: can("iam:permissions.read") && (canEditPerms || can("iam:roles.permissions.assign")),
  });

  const groupedPermissions = useMemo(() => {
    const q = permissionSearch.trim().toLowerCase();
    const map = new Map<string, any[]>();
    for (const perm of permissions.data ?? []) {
      const label = fmtPermission(perm.code);
      const description = String(perm.description ?? "");
      if (
        q &&
        !perm.code.toLowerCase().includes(q) &&
        !label.toLowerCase().includes(q) &&
        !description.toLowerCase().includes(q)
      ) {
        continue;
      }
      const bucket = map.get(perm.module) ?? [];
      bucket.push(perm);
      map.set(perm.module, bucket);
    }
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [permissions.data, permissionSearch]);

  const togglePerm = (code: string) => {
    setPermsDirty(true);
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(code)) next.delete(code);
      else next.add(code);
      return next;
    });
  };

  const toggleModule = (perms: any[]) => {
    setPermsDirty(true);
    setSelected((prev) => {
      const next = new Set(prev);
      const allOn = perms.every((p) => next.has(p.code));
      for (const p of perms) {
        if (allOn) next.delete(p.code);
        else next.add(p.code);
      }
      return next;
    });
  };

  const saveDetails = async () => {
    setBusy(true);
    setError(null);
    try {
      if (existing) {
        await api.patch(`/iam/roles/${existing.role_id}`, {
          body: { name: name.trim(), description: description.trim() },
        });
        toast.success("Role updated");
      } else {
        const created = await api.post<any>("/iam/roles", {
          body: {
            name: name.trim(),
            description: description.trim(),
            permission_codes: [...selected],
          },
        });
        if (permsDirty && selected.size > 0) {
          await api.put(`/iam/roles/${created.role_id}/permissions`, { body: { permission_codes: [...selected] } });
        }
        toast.success("Role created", { description: `${selected.size} permission${selected.size === 1 ? "" : "s"} bundled` });
      }
      onSaved();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const savePermissions = async () => {
    if (!existing) return;
    setBusy(true);
    setError(null);
    try {
      const codes = await api.put<string[]>(`/iam/roles/${existing.role_id}/permissions`, {
        body: { permission_codes: [...selected] },
      });
      toast.success("Role permissions replaced", { description: `${codes.length} permission${codes.length === 1 ? "" : "s"} now in effect` });
      setPermsDirty(false);
      void queryClient.invalidateQueries({ queryKey: ["iam-effective"] });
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
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          {existing ? existing.name : "New role"}
          {isSystem ? <StatusBadge status="system" /> : null}
          {existing && !existing.is_active ? <StatusBadge status="inactive" /> : null}
        </span>
      }
      description={
        isSystem
          ? "System role templates are seeded by the platform and cannot be modified. Duplicate the intent in a new organization role if you need different permissions."
          : existing
            ? "Update the role's name and description, or replace its full permission set."
            : "Bundle capabilities into a named role that can be granted to organization members."
      }
      size="lg"
      footer={
        <>
          {existing && onDeactivate && can("iam:roles.deactivate") && existing.is_active && !isSystem ? (
            <Button
              variant="ghost"
              size="sm"
              className="mr-auto"
              leftIcon={<Ban className="size-3.5" />}
              onClick={onDeactivate}
            >
              Deactivate role
            </Button>
          ) : null}
          <Button variant="ghost" onClick={onClose}>
            Close
          </Button>
          {canEdit && !existing ? (
            <Button
              variant="primary"
              loading={busy}
              disabled={!name.trim()}
              leftIcon={<Save className="size-4" />}
              onClick={() => void saveDetails()}
            >
              Create role
            </Button>
          ) : null}
        </>
      }
    >
      <div className="space-y-5">
        {error ? <ProblemAlert error={error} /> : null}

        <FormGrid cols={1}>
          <Field label="Role name" required>
            <Input value={name} onChange={(event) => setName(event.target.value)} disabled={!canEdit} placeholder="e.g. Procurement Manager" />
          </Field>
          <Field label="Description">
            <Textarea rows={2} value={description} onChange={(event) => setDescription(event.target.value)} disabled={!canEdit} placeholder="What this role is responsible for…" />
          </Field>
        </FormGrid>

        {canEdit && existing ? (
          <div className="flex justify-end">
            <Button size="sm" variant="secondary" loading={busy} disabled={!name.trim()} leftIcon={<Save className="size-3.5" />} onClick={() => void saveDetails()}>
              Save name &amp; description
            </Button>
          </div>
        ) : null}

        {existing ? (
          <KeyValue
            columns={2}
            items={[
              { label: "Role ID", value: <span className="mono text-[0.72rem]">{existing.role_id}</span> },
              { label: "Scope", value: existing.org_id ? "Organization role" : "Global template" },
              { label: "System role", value: existing.is_system ? "Yes — read-only" : "No" },
              { label: "Status", value: <StatusBadge status={existing.is_active ? "active" : "inactive"} /> },
            ]}
          />
        ) : null}

        {canEditPerms ? (
          <FormSection
            title="Permissions"
            description="Permissions are grouped by module. The save replaces the role's entire permission set."
          >
            <InlineNote tone="amber">
              {existing
                ? "The API does not expose a role's current permission set for prefill. This editor starts empty — select every permission the role should end up with before saving."
                : "Select the initial permission set for the new role."}
            </InlineNote>
            <div className="mt-3 flex items-center gap-2">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-[var(--muted)]" />
                <Input
                  value={permissionSearch}
                  onChange={(event) => setPermissionSearch(event.target.value)}
                  placeholder="Filter permissions by name, module or description…"
                  className="!pl-9"
                />
              </div>
              <span className="shrink-0 rounded-full bg-[var(--primary-soft)] px-2.5 py-1 text-[0.74rem] font-semibold text-[var(--primary)]">
                {selected.size} selected
              </span>
            </div>

            {permissions.isLoading ? (
              <div className="skeleton mt-3 h-48 rounded-2xl" />
            ) : permissions.error ? (
              <div className="mt-3">
                <ProblemAlert error={permissions.error} onRetry={() => void permissions.refetch()} />
              </div>
            ) : (
              <div className="mt-3 space-y-2.5">
                {groupedPermissions.map(([module, perms]) => {
                  const allOn = perms.every((p) => selected.has(p.code));
                  const someOn = perms.some((p) => selected.has(p.code));
                  return (
                    <div key={module} className="rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-3.5">
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-[0.72rem] font-bold text-[var(--primary)]">{fmtPermissionModule(module)}</p>
                        <button
                          type="button"
                          onClick={() => toggleModule(perms)}
                          className="text-[0.74rem] font-semibold text-[var(--ink-soft)] hover:text-[var(--primary)]"
                        >
                          {allOn ? "Clear module" : "Select module"}
                        </button>
                      </div>
                      <div className="mt-2.5 grid gap-2 sm:grid-cols-2">
                        {perms.map((perm) => {
                          const on = selected.has(perm.code);
                          return (
                            <button
                              key={perm.code}
                              type="button"
                              onClick={() => togglePerm(perm.code)}
                              className={cn(
                                "flex items-start gap-2.5 rounded-xl border p-2.5 text-left transition-colors",
                                on
                                  ? "border-[var(--primary)] bg-[var(--primary-soft)]"
                                  : "border-[var(--line)] bg-[var(--panel)] hover:border-[var(--line-strong)]",
                              )}
                            >
                              <span
                                className={cn(
                                  "mt-0.5 flex size-4 shrink-0 items-center justify-center rounded border",
                                  on ? "border-[var(--primary)] bg-[var(--primary)] text-[var(--primary-ink)]" : "border-[var(--line-strong)] bg-[var(--panel)]",
                                )}
                              >
                                {on ? <Check className="size-3" /> : null}
                              </span>
                              <span className="min-w-0">
                                <span className="block break-words text-[0.72rem] font-semibold text-[var(--ink)]">{fmtPermission(perm.code)}</span>
                                <span className="mt-0.5 block text-[0.72rem] leading-snug text-[var(--muted)]">{perm.description}</span>
                              </span>
                            </button>
                          );
                        })}
                      </div>
                      {someOn && !allOn ? <p className="mt-2 text-[0.75rem] text-[var(--muted)]">Partially selected</p> : null}
                    </div>
                  );
                })}
                {groupedPermissions.length === 0 ? (
                  <p className="text-[0.8rem] text-[var(--muted)]">No permissions match this filter.</p>
                ) : null}
              </div>
            )}

            {existing ? (
              <div className="mt-3 flex justify-end">
                <Button variant="primary" loading={busy} disabled={!permsDirty} leftIcon={<Save className="size-4" />} onClick={() => void savePermissions()}>
                  Replace permission set ({selected.size})
                </Button>
              </div>
            ) : null}
          </FormSection>
        ) : can("iam:roles.permissions.assign") && isSystem ? (
          <InlineNote tone="neutral">System role permissions are fixed templates and are visible on each member&apos;s effective permission list.</InlineNote>
        ) : null}
      </div>
    </Sheet>
  );
}

/* ========================================================================== */
/*  Permission catalogue                                                      */
/* ========================================================================== */

function PermissionsTab() {
  const [search, setSearch] = useState("");
  const permissions = useQuery({
    queryKey: ["iam-permissions"],
    queryFn: () => api.get<any[]>("/iam/permissions"),
  });

  const grouped = useMemo(() => {
    const q = search.trim().toLowerCase();
    const map = new Map<string, any[]>();
    for (const perm of permissions.data ?? []) {
      const label = fmtPermission(perm.code);
      const description = String(perm.description ?? "");
      if (
        q &&
        !perm.code.toLowerCase().includes(q) &&
        !label.toLowerCase().includes(q) &&
        !description.toLowerCase().includes(q)
      ) {
        continue;
      }
      const bucket = map.get(perm.module) ?? [];
      bucket.push(perm);
      map.set(perm.module, bucket);
    }
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [permissions.data, search]);

  const total = permissions.data?.length ?? 0;

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <SpotlightCard className="p-4">
          <SectionLabel>Catalogue size</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--ink)]">{total || "—"}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Fine-grained capabilities</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Modules</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--info)]">
            {new Set((permissions.data ?? []).map((p) => p.module)).size || "—"}
          </p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Functional namespaces</p>
        </SpotlightCard>
        <SpotlightCard className="p-4 sm:col-span-1">
          <SectionLabel>Search</SectionLabel>
          <div className="relative mt-2">
            <Search className="pointer-events-none absolute left-3 top-1/2 size-3.5 -translate-y-1/2 text-[var(--muted)]" />
            <Input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="e.g. weighbridge" className="!pl-9" />
          </div>
        </SpotlightCard>
      </div>

      {permissions.isLoading ? (
        <div className="skeleton h-64 rounded-2xl" />
      ) : permissions.error ? (
        <ProblemAlert error={permissions.error} onRetry={() => void permissions.refetch()} />
      ) : grouped.length === 0 ? (
        <EmptyState icon={KeyRound} title="No permissions match" description="Try a different search term." className="!border-[var(--line)] !bg-[var(--panel)]" />
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {grouped.map(([module, perms]) => (
            <Card key={module} className="p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[0.72rem] font-bold text-[var(--primary)]">{fmtPermissionModule(module)}</p>
                <span className="tabular rounded-full bg-[var(--surface)] px-2 py-0.5 text-[0.7rem] font-semibold text-[var(--muted)]">{perms.length}</span>
              </div>
              <ul className="mt-2.5 space-y-2">
                {perms.map((perm) => (
                  <li key={perm.code} className="rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3 py-2">
                    <p className="break-words text-[0.74rem] font-semibold text-[var(--ink)]">{fmtPermission(perm.code)}</p>
                    <p className="mt-0.5 text-[0.74rem] leading-snug text-[var(--muted)]">{perm.description}</p>
                  </li>
                ))}
              </ul>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
