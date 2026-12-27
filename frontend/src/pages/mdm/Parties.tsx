import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  Ban,
  Building2,
  CheckCircle2,
  Mail,
  MapPin,
  Phone,
  Plus,
  Save,
  Trash2,
  UserRound,
  UsersRound,
} from "lucide-react";
import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";

import { StatusPill } from "@/components/common";
import { Button, IconButton } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Checkbox, Field, FormGrid, FormSection, Input, Select, Textarea } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, TabPanel, Tabs } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { ADDRESS_PURPOSES, CONTACT_PURPOSES, PARTY_ROLES } from "@/lib/constants";
import { fmtDateTime } from "@/lib/format";
import { roleLabel, STATUS_OPTIONS } from "@/lib/status";

export function PartiesPage() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [params, setParams] = useSearchParams();
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const [role, setRole] = useState("");
  const [createOpen, setCreateOpen] = useState(params.get("new") === "1");
  const [detailId, setDetailId] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["parties", type, status, role],
    queryFn: () =>
      api.get<any[]>("/mdm/parties", {
        query: {
          party_type: type || undefined,
          status: status || undefined,
          role_code: role || undefined,
          sort_by: "display_name",
          order: "asc",
          limit: 200,
        },
      }),
    enabled: can("mdm:parties.read"),
  });

  const openCreate = (next: boolean) => {
    setCreateOpen(next);
    if (!next && params.get("new")) {
      params.delete("new");
      setParams(params, { replace: true });
    }
  };

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Party",
        accessorKey: "display_name",
        cell: ({ row }) => (
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-[var(--primary-soft)] text-[var(--primary)]">
              {row.original.party_type === "organization" ? <Building2 className="size-4" /> : <UserRound className="size-4" />}
            </span>
            <div className="min-w-0">
              <p className="truncate text-[0.86rem] font-semibold text-[var(--ink)]">{row.original.display_name}</p>
              <p className="truncate text-[0.72rem] text-[var(--muted)]">
                {row.original.legal_name && row.original.legal_name !== row.original.display_name ? row.original.legal_name : row.original.party_type.replace(/_/g, " ")}
                {row.original.external_ref ? ` · ${row.original.external_ref}` : ""}
              </p>
            </div>
          </div>
        ),
      },
      { header: "Type", accessorKey: "party_type", cell: ({ row }) => <StatusPill status={row.original.party_type} /> },
      {
        header: "Registration / ref",
        id: "ref",
        cell: ({ row }) => (
          <span className="mono text-[0.76rem] text-[var(--ink-soft)]">{row.original.registration_number || row.original.external_ref || "—"}</span>
        ),
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      { header: "Updated", accessorKey: "updated_at", cell: ({ row }) => <span className="whitespace-nowrap text-[0.78rem] text-[var(--muted)]">{fmtDateTime(row.original.updated_at)}</span> },
    ],
    [],
  );

  if (!can("mdm:parties.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view parties." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Master data"
        title="Parties"
        description="Suppliers, farmers, brokers, transporters and service providers — one identity with governed roles, contacts and addresses."
        icon={UsersRound}
        actions={
          can("mdm:parties.create") ? (
            <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => openCreate(true)}>
              New party
            </Button>
          ) : null
        }
      />

      <DataTable
        data={list.data ?? []}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => setDetailId(row.id)}
        getRowId={(row) => row.id}
        emptyTitle="No parties registered"
        emptyDescription="Register suppliers, farmers, brokers and transporters so procurement documents can reference them."
        emptyAction={
          can("mdm:parties.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => openCreate(true)}>
              Register first party
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            <Select compact value={type} onChange={(event) => setType(event.target.value)} className="!w-auto">
              <option value="">All types</option>
              <option value="individual">Individual</option>
              <option value="organization">Organization</option>
            </Select>
            <Select compact value={role} onChange={(event) => setRole(event.target.value)} className="!w-auto">
              <option value="">All roles</option>
              {PARTY_ROLES.map((r) => (
                <option key={r} value={r}>
                  {roleLabel(r)}
                </option>
              ))}
            </Select>
            <Select compact value={status} onChange={(event) => setStatus(event.target.value)} className="!w-auto">
              <option value="">All statuses</option>
              {STATUS_OPTIONS.yesNo.map((item) => (
                <option key={item} value={item}>
                  {item === "true" ? "Active" : "Inactive"}
                </option>
              ))}
            </Select>
          </>
        }
      />

      {createOpen ? (
        <PartyCreateSheet
          onClose={() => openCreate(false)}
          onCreated={(party) => {
            openCreate(false);
            void queryClient.invalidateQueries({ queryKey: ["parties"] });
            void queryClient.invalidateQueries({ queryKey: ["lookup", "parties"] });
            setDetailId(party.id);
          }}
        />
      ) : null}

      {detailId ? (
        <PartyDetailSheet
          partyId={detailId}
          onClose={() => {
            setDetailId(null);
            void queryClient.invalidateQueries({ queryKey: ["parties"] });
            void queryClient.invalidateQueries({ queryKey: ["lookup", "parties"] });
          }}
        />
      ) : null}
    </div>
  );
}

function DuplicateWarnings({ warnings }: { warnings?: any[] | null }) {
  if (!warnings || warnings.length === 0) return null;
  return (
    <InlineNote tone="amber">
      <span className="font-semibold">Possible duplicates:</span>{" "}
      {warnings
        .map((w) => (typeof w === "string" ? w : w.message ?? w.display_name ?? w.name ?? JSON.stringify(w)))
        .join(" · ")}
    </InlineNote>
  );
}

function PartyCreateSheet({ onClose, onCreated }: { onClose: () => void; onCreated: (party: any) => void }) {
  const [partyType, setPartyType] = useState<"individual" | "organization">("organization");
  const [displayName, setDisplayName] = useState("");
  const [legalName, setLegalName] = useState("");
  const [tradingName, setTradingName] = useState("");
  const [registrationNumber, setRegistrationNumber] = useState("");
  const [externalRef, setExternalRef] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [warnings, setWarnings] = useState<any[] | null>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<any>("/mdm/parties", {
        body: {
          party_type: partyType,
          display_name: displayName.trim(),
          legal_name: legalName.trim() || null,
          trading_name: tradingName.trim() || null,
          registration_number: registrationNumber.trim() || null,
          external_ref: externalRef.trim() || null,
        },
      });
      const created = result.party ?? result;
      if (result.duplicate_warnings?.length) {
        setWarnings(result.duplicate_warnings);
        toast.warning("Party created with duplicate warnings", { description: "Review the warnings on the record." });
      } else {
        toast.success("Party registered", { description: created.display_name });
      }
      onCreated(created);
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
      title="Register a party"
      description="The display name is what appears on documents. Legal and trading names are optional detail."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!displayName.trim()} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Register party
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        {error ? <ProblemAlert error={error} /> : null}
        <DuplicateWarnings warnings={warnings} />
        <FormSection title="Identity">
          <Field label="Party type" required>
            <div className="grid grid-cols-2 gap-2.5">
              {(["organization", "individual"] as const).map((item) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => setPartyType(item)}
                  className={`flex items-center gap-3 rounded-2xl border p-3.5 text-left transition-colors ${
                    partyType === item
                      ? "border-[var(--primary)] bg-[var(--primary-soft)]"
                      : "border-[var(--line)] bg-[var(--surface)] hover:border-[var(--line-strong)]"
                  }`}
                >
                  {item === "organization" ? <Building2 className="size-5 text-[var(--primary)]" /> : <UserRound className="size-5 text-[var(--primary)]" />}
                  <span>
                    <span className="block text-[0.84rem] font-semibold text-[var(--ink)]">{item === "organization" ? "Organization" : "Individual"}</span>
                    <span className="block text-[0.72rem] text-[var(--muted)]">{item === "organization" ? "Company, mill, firm, trader" : "Farmer, individual broker"}</span>
                  </span>
                </button>
              ))}
            </div>
          </Field>
          <FormGrid cols={2}>
            <Field label="Display name" required>
              <Input value={displayName} onChange={(event) => setDisplayName(event.target.value)} placeholder="e.g. Al-Noor Traders" autoFocus />
            </Field>
            <Field label="Legal name">
              <Input value={legalName} onChange={(event) => setLegalName(event.target.value)} />
            </Field>
            <Field label="Trading name">
              <Input value={tradingName} onChange={(event) => setTradingName(event.target.value)} />
            </Field>
            <Field label="Registration number" hint="NTN, SECP, CNIC or equivalent identifier.">
              <Input value={registrationNumber} onChange={(event) => setRegistrationNumber(event.target.value)} className="mono" />
            </Field>
            <Field label="External reference" className="sm:col-span-2">
              <Input value={externalRef} onChange={(event) => setExternalRef(event.target.value)} placeholder="Legacy ERP code or file number" />
            </Field>
          </FormGrid>
        </FormSection>
      </div>
    </Sheet>
  );
}

function PartyDetailSheet({ partyId, onClose }: { partyId: string; onClose: () => void }) {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState("overview");
  const [editOpen, setEditOpen] = useState(false);
  const [roleOpen, setRoleOpen] = useState(false);
  const [contactOpen, setContactOpen] = useState<any | null>(null);
  const [addressOpen, setAddressOpen] = useState<any | null>(null);
  const [confirm, setConfirm] = useState<null | "deactivate" | "activate">(null);

  const detail = useQuery({
    queryKey: ["party", partyId],
    queryFn: () => api.get<any>(`/mdm/parties/${partyId}`),
    enabled: !!partyId && can("mdm:parties.read"),
  });
  const contacts = useQuery({
    queryKey: ["party-contacts", partyId],
    queryFn: () => api.get<any[]>(`/mdm/parties/${partyId}/contacts`, { query: { limit: 200 } }),
    enabled: !!partyId && can("mdm:parties.read"),
  });
  const addresses = useQuery({
    queryKey: ["party-addresses", partyId],
    queryFn: () => api.get<any[]>(`/mdm/parties/${partyId}/addresses`, { query: { limit: 200 } }),
    enabled: !!partyId && can("mdm:parties.read"),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["party", partyId] });
    void queryClient.invalidateQueries({ queryKey: ["party-contacts", partyId] });
    void queryClient.invalidateQueries({ queryKey: ["party-addresses", partyId] });
    void queryClient.invalidateQueries({ queryKey: ["parties"] });
    void queryClient.invalidateQueries({ queryKey: ["lookup", "parties"] });
  };

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Party" size="xl">
        <div className="skeleton h-64 rounded-2xl" />
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Party" size="xl">
        <ProblemAlert error={detail.error ?? new Error("Party not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const { party, roles } = detail.data;
  const activeRoles = roles.filter((r: any) => r.is_active);

  const toggleParty = async () => {
    await api.post(`/mdm/parties/${partyId}/${party.status === "active" ? "deactivate" : "activate"}`);
    toast.success(party.status === "active" ? "Party deactivated" : "Party activated");
    refresh();
  };

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          {party.display_name}
          <StatusBadge status={party.status} />
        </span>
      }
      description={`${party.party_type === "organization" ? "Organization" : "Individual"} · ${activeRoles.length} active role${activeRoles.length === 1 ? "" : "s"} · registered ${fmtDateTime(party.created_at)}`}
      size="xl"
    >
      <div className="space-y-5">
        {party.status === "inactive" ? (
          <InlineNote tone="amber">Deactivated {fmtDateTime(party.deactivated_at)}. Inactive parties cannot be selected on new documents.</InlineNote>
        ) : null}

        <div className="flex flex-wrap gap-2">
          {can("mdm:parties.update") ? (
            <Button size="sm" variant="secondary" onClick={() => setEditOpen(true)}>
              Edit details
            </Button>
          ) : null}
          {can("mdm:parties.update") ? (
            <Button size="sm" variant={party.status === "active" ? "ghost" : "primary"} leftIcon={party.status === "active" ? <Ban className="size-3.5" /> : <CheckCircle2 className="size-3.5" />} onClick={() => setConfirm(party.status === "active" ? "deactivate" : "activate")}>
              {party.status === "active" ? "Deactivate" : "Activate"}
            </Button>
          ) : null}
        </div>

        <Tabs
          value={tab}
          onValueChange={setTab}
          tabs={[
            { value: "overview", label: "Overview" },
            { value: "roles", label: "Roles", count: roles.length },
            { value: "contacts", label: "Contacts", count: contacts.data?.length ?? 0 },
            { value: "addresses", label: "Addresses", count: addresses.data?.length ?? 0 },
          ]}
        >
          <TabPanel value="overview">
            <Card className="p-5">
              <SectionLabel>Party record</SectionLabel>
              <KeyValue
                className="mt-4"
                columns={3}
                items={[
                  { label: "Display name", value: party.display_name },
                  { label: "Legal name", value: party.legal_name || "—" },
                  { label: "Trading name", value: party.trading_name || "—" },
                  { label: "Registration number", value: <span className="mono">{party.registration_number || "—"}</span> },
                  { label: "External reference", value: party.external_ref || "—" },
                  { label: "Type", value: <StatusPill status={party.party_type} /> },
                  { label: "Status", value: <StatusPill status={party.status} /> },
                  { label: "Created", value: fmtDateTime(party.created_at) },
                  { label: "Last updated", value: fmtDateTime(party.updated_at) },
                ]}
              />
            </Card>
          </TabPanel>
          <TabPanel value="roles">
            <div className="mb-3 flex items-center justify-between">
              <p className="text-[0.8rem] text-[var(--muted)]">Roles determine where this party can be selected — as a supplier on contracts, transporter on gate entries, and so on.</p>
              {can("mdm:parties.update") ? (
                <Button size="sm" variant="primary" leftIcon={<Plus className="size-3.5" />} onClick={() => setRoleOpen(true)}>
                  Assign role
                </Button>
              ) : null}
            </div>
            {roles.length === 0 ? (
              <EmptyState compact icon={UsersRound} title="No roles assigned" description="Assign at least one role so this party can participate in procurement documents." />
            ) : (
              <div className="space-y-2">
                {roles.map((role: any) => (
                  <div key={role.id} className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-3.5 ${role.is_active ? "border-[var(--line)] bg-[var(--surface)]" : "border-dashed border-[var(--line)] opacity-60"}`}>
                    <div>
                      <p className="text-[0.86rem] font-semibold text-[var(--ink)]">{roleLabel(role.role_code)}</p>
                      <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">
                        {role.is_active ? `Active since ${fmtDateTime(role.created_at)}` : `Deactivated ${fmtDateTime(role.deactivated_at ?? role.created_at)}`}
                      </p>
                    </div>
                    {role.is_active && can("mdm:parties.update") ? (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={async () => {
                          try {
                            await api.post(`/mdm/parties/${partyId}/roles/${role.id}/deactivate`);
                            toast.success("Role removed");
                            refresh();
                          } catch (err) {
                            toast.error(errorMessage(err));
                          }
                        }}
                      >
                        Remove
                      </Button>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </TabPanel>
          <TabPanel value="contacts">
            <div className="mb-3 flex items-center justify-between">
              <p className="text-[0.8rem] text-[var(--muted)]">Phone numbers and emails for procurement, billing and logistics coordination.</p>
              {can("mdm:party_contacts.manage") ? (
                <Button size="sm" variant="primary" leftIcon={<Plus className="size-3.5" />} onClick={() => setContactOpen({})}>
                  Add contact
                </Button>
              ) : null}
            </div>
            {contacts.isLoading ? (
              <div className="skeleton h-28 rounded-2xl" />
            ) : contacts.error ? (
              <ProblemAlert error={contacts.error} onRetry={() => void contacts.refetch()} />
            ) : !contacts.data?.length ? (
              <EmptyState compact icon={Phone} title="No contacts" description="Add a contact so buyers and weighbridge staff can reach this party." />
            ) : (
              <div className="space-y-2">
                {contacts.data.map((contact) => (
                  <div key={contact.id} className={`flex flex-wrap items-start justify-between gap-3 rounded-2xl border p-3.5 ${contact.is_active ? "border-[var(--line)] bg-[var(--surface)]" : "border-dashed border-[var(--line)] opacity-60"}`}>
                    <div>
                      <p className="text-[0.86rem] font-semibold text-[var(--ink)]">
                        {contact.contact_name || "Unnamed contact"}
                        <span className="ml-2 rounded-full bg-[var(--info-soft)] px-2 py-0.5 text-[0.64rem] font-bold uppercase tracking-wide text-[var(--info)]">{contact.purpose}</span>
                        {contact.is_primary ? <span className="ml-1.5 rounded-full bg-[var(--primary-soft)] px-2 py-0.5 text-[0.64rem] font-bold uppercase tracking-wide text-[var(--primary)]">Primary</span> : null}
                        {!contact.is_active ? <span className="ml-1.5 text-[0.68rem] text-[var(--muted)]">Inactive</span> : null}
                      </p>
                      <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-[0.78rem] text-[var(--muted)]">
                        {contact.phone ? <span className="inline-flex items-center gap-1"><Phone className="size-3.5" /> {contact.phone}</span> : null}
                        {contact.email ? <span className="inline-flex items-center gap-1"><Mail className="size-3.5" /> {contact.email}</span> : null}
                      </p>
                    </div>
                    {can("mdm:party_contacts.manage") ? (
                      <div className="flex gap-1">
                        <Button size="sm" variant="ghost" onClick={() => setContactOpen(contact)}>
                          Edit
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={async () => {
                            try {
                              await api.post(`/mdm/parties/${partyId}/contacts/${contact.id}/${contact.is_active ? "deactivate" : "activate"}`);
                              toast.success(contact.is_active ? "Contact deactivated" : "Contact activated");
                              refresh();
                            } catch (err) {
                              toast.error(errorMessage(err));
                            }
                          }}
                        >
                          {contact.is_active ? "Deactivate" : "Activate"}
                        </Button>
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </TabPanel>
          <TabPanel value="addresses">
            <div className="mb-3 flex items-center justify-between">
              <p className="text-[0.8rem] text-[var(--muted)]">Registered, delivery and mailing addresses with country codes.</p>
              {can("mdm:party_addresses.manage") ? (
                <Button size="sm" variant="primary" leftIcon={<Plus className="size-3.5" />} onClick={() => setAddressOpen({})}>
                  Add address
                </Button>
              ) : null}
            </div>
            {addresses.isLoading ? (
              <div className="skeleton h-28 rounded-2xl" />
            ) : addresses.error ? (
              <ProblemAlert error={addresses.error} onRetry={() => void addresses.refetch()} />
            ) : !addresses.data?.length ? (
              <EmptyState compact icon={MapPin} title="No addresses" description="Add a registered or delivery address for this party." />
            ) : (
              <div className="space-y-2">
                {addresses.data.map((addr) => (
                  <div key={addr.id} className={`flex flex-wrap items-start justify-between gap-3 rounded-2xl border p-3.5 ${addr.is_active ? "border-[var(--line)] bg-[var(--surface)]" : "border-dashed border-[var(--line)] opacity-60"}`}>
                    <div>
                      <p className="text-[0.86rem] font-semibold text-[var(--ink)]">
                        <span className="rounded-full bg-[var(--info-soft)] px-2 py-0.5 text-[0.64rem] font-bold uppercase tracking-wide text-[var(--info)]">{addr.purpose}</span>
                        {addr.is_primary ? <span className="ml-1.5 rounded-full bg-[var(--primary-soft)] px-2 py-0.5 text-[0.64rem] font-bold uppercase tracking-wide text-[var(--primary)]">Primary</span> : null}
                        {!addr.is_active ? <span className="ml-1.5 text-[0.68rem] text-[var(--muted)]">Inactive</span> : null}
                      </p>
                      <p className="mt-1.5 text-[0.82rem] leading-relaxed text-[var(--ink-soft)]">
                        {[addr.address_line1, addr.address_line2, addr.locality, addr.district, addr.region, addr.postal_code, addr.country_code].filter(Boolean).join(", ")}
                      </p>
                    </div>
                    {can("mdm:party_addresses.manage") ? (
                      <div className="flex gap-1">
                        <Button size="sm" variant="ghost" onClick={() => setAddressOpen(addr)}>
                          Edit
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={async () => {
                            try {
                              await api.post(`/mdm/parties/${partyId}/addresses/${addr.id}/${addr.is_active ? "deactivate" : "activate"}`);
                              toast.success(addr.is_active ? "Address deactivated" : "Address activated");
                              refresh();
                            } catch (err) {
                              toast.error(errorMessage(err));
                            }
                          }}
                        >
                          {addr.is_active ? "Deactivate" : "Activate"}
                        </Button>
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </TabPanel>
        </Tabs>
      </div>

      {editOpen ? (
        <PartyEditSheet
          party={party}
          onClose={() => setEditOpen(false)}
          onSaved={() => {
            setEditOpen(false);
            refresh();
          }}
        />
      ) : null}

      {roleOpen ? (
        <RoleAssignSheet
          partyId={partyId}
          existingCodes={activeRoles.map((r: any) => r.role_code)}
          onClose={() => setRoleOpen(false)}
          onSaved={() => {
            setRoleOpen(false);
            refresh();
          }}
        />
      ) : null}

      {contactOpen ? (
        <ContactSheet
          partyId={partyId}
          existing={contactOpen.id ? contactOpen : undefined}
          onClose={() => setContactOpen(null)}
          onSaved={() => {
            setContactOpen(null);
            refresh();
          }}
        />
      ) : null}

      {addressOpen ? (
        <AddressSheet
          partyId={partyId}
          existing={addressOpen.id ? addressOpen : undefined}
          onClose={() => setAddressOpen(null)}
          onSaved={() => {
            setAddressOpen(null);
            refresh();
          }}
        />
      ) : null}

      <ActionDialog
        open={!!confirm}
        onOpenChange={(next) => !next && setConfirm(null)}
        title={confirm === "deactivate" ? `Deactivate ${party.display_name}?` : `Activate ${party.display_name}?`}
        description={
          confirm === "deactivate"
            ? "Inactive parties cannot be chosen on new contracts, purchase orders or gate entries. Existing documents and history are unaffected."
            : "The party becomes selectable on new documents again. Its roles remain as configured."
        }
        confirmLabel={confirm === "deactivate" ? "Deactivate party" : "Activate party"}
        tone={confirm === "deactivate" ? "danger" : "primary"}
        onConfirm={toggleParty}
      />
    </Sheet>
  );
}

function PartyEditSheet({ party, onClose, onSaved }: { party: any; onClose: () => void; onSaved: () => void }) {
  const [displayName, setDisplayName] = useState(party.display_name);
  const [legalName, setLegalName] = useState(party.legal_name ?? "");
  const [tradingName, setTradingName] = useState(party.trading_name ?? "");
  const [registrationNumber, setRegistrationNumber] = useState(party.registration_number ?? "");
  const [externalRef, setExternalRef] = useState(party.external_ref ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.patch(`/mdm/parties/${party.id}`, {
        body: {
          display_name: displayName,
          legal_name: legalName || null,
          trading_name: tradingName || null,
          registration_number: registrationNumber || null,
          external_ref: externalRef || null,
        },
      });
      toast.success("Party updated");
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
      title={`Edit ${party.display_name}`}
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" loading={busy} disabled={!displayName.trim()} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Save changes
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Display name" required>
            <Input value={displayName} onChange={(event) => setDisplayName(event.target.value)} />
          </Field>
          <Field label="Legal name">
            <Input value={legalName} onChange={(event) => setLegalName(event.target.value)} />
          </Field>
          <Field label="Trading name">
            <Input value={tradingName} onChange={(event) => setTradingName(event.target.value)} />
          </Field>
          <Field label="Registration number">
            <Input value={registrationNumber} onChange={(event) => setRegistrationNumber(event.target.value)} />
          </Field>
          <Field label="External reference" className="sm:col-span-2">
            <Input value={externalRef} onChange={(event) => setExternalRef(event.target.value)} />
          </Field>
        </FormGrid>
      </div>
    </Sheet>
  );
}

function RoleAssignSheet({ partyId, existingCodes, onClose, onSaved }: { partyId: string; existingCodes: string[]; onClose: () => void; onSaved: () => void }) {
  const available = PARTY_ROLES.filter((r) => !existingCodes.includes(r));
  const [role, setRole] = useState<string>(available[0] ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/mdm/parties/${partyId}/roles`, { body: { role_code: role } });
      toast.success(`${roleLabel(role)} role assigned`);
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
      title="Assign party role"
      description="A party may hold several roles — for example a transporter that also supplies packaging material."
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" loading={busy} disabled={!role} onClick={() => void submit()}>Assign role</Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {available.length === 0 ? (
          <InlineNote tone="pine">All party roles are already assigned.</InlineNote>
        ) : (
          <Field label="Role" required>
            <Select value={role} onChange={(event) => setRole(event.target.value)}>
              {available.map((r) => (
                <option key={r} value={r}>
                  {roleLabel(r)}
                </option>
              ))}
            </Select>
          </Field>
        )}
      </div>
    </Sheet>
  );
}

function ContactSheet({ partyId, existing, onClose, onSaved }: { partyId: string; existing?: any; onClose: () => void; onSaved: () => void }) {
  const [purpose, setPurpose] = useState(existing?.purpose ?? "general");
  const [name, setName] = useState(existing?.contact_name ?? "");
  const [phone, setPhone] = useState(existing?.phone ?? "");
  const [email, setEmail] = useState(existing?.email ?? "");
  const [primary, setPrimary] = useState(existing?.is_primary ?? false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [warnings, setWarnings] = useState<any[] | null>(null);
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const body = {
        purpose,
        contact_name: name || null,
        phone: phone || null,
        email: email || null,
        is_primary: primary,
      };
      if (existing) {
        await api.patch(`/mdm/parties/${partyId}/contacts/${existing.id}`, { body });
        toast.success("Contact updated");
      } else {
        const result = await api.post<any>(`/mdm/parties/${partyId}/contacts`, { body });
        setWarnings(result.duplicate_warnings ?? null);
        if (result.duplicate_warnings?.length) toast.warning("Contact added with duplicate warnings");
        else toast.success("Contact added");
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
      title={existing ? "Edit contact" : "Add contact"}
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" loading={busy} disabled={!phone && !email} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            {existing ? "Save contact" : "Add contact"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <DuplicateWarnings warnings={warnings} />
        <FormGrid cols={2}>
          <Field label="Purpose" required>
            <Select value={purpose} onChange={(event) => setPurpose(event.target.value)}>
              {CONTACT_PURPOSES.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Contact name">
            <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Imran Sahib" />
          </Field>
          <Field label="Phone">
            <Input value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="+92 300 0000000" />
          </Field>
          <Field label="Email">
            <Input type="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="ops@example.com" />
          </Field>
        </FormGrid>
        <Checkbox checked={primary} onChange={(event) => setPrimary(event.target.checked)} label="Primary contact for this purpose" />
      </div>
    </Sheet>
  );
}

function AddressSheet({ partyId, existing, onClose, onSaved }: { partyId: string; existing?: any; onClose: () => void; onSaved: () => void }) {
  const [purpose, setPurpose] = useState(existing?.purpose ?? "registered");
  const [line1, setLine1] = useState(existing?.address_line1 ?? "");
  const [line2, setLine2] = useState(existing?.address_line2 ?? "");
  const [locality, setLocality] = useState(existing?.locality ?? "");
  const [district, setDistrict] = useState(existing?.district ?? "");
  const [region, setRegion] = useState(existing?.region ?? "");
  const [postal, setPostal] = useState(existing?.postal_code ?? "");
  const [country, setCountry] = useState(existing?.country_code ?? "PK");
  const [primary, setPrimary] = useState(existing?.is_primary ?? false);
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  void notes;
  void setNotes;
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const body = {
        purpose,
        address_line1: line1,
        address_line2: line2 || null,
        locality: locality || null,
        district: district || null,
        region: region || null,
        postal_code: postal || null,
        country_code: country.toUpperCase(),
        is_primary: primary,
      };
      if (existing) {
        await api.patch(`/mdm/parties/${partyId}/addresses/${existing.id}`, { body });
        toast.success("Address updated");
      } else {
        await api.post(`/mdm/parties/${partyId}/addresses`, { body });
        toast.success("Address added");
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
      title={existing ? "Edit address" : "Add address"}
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" loading={busy} disabled={!line1.trim() || country.length !== 2} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            {existing ? "Save address" : "Add address"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Purpose" required>
            <Select value={purpose} onChange={(event) => setPurpose(event.target.value)}>
              {ADDRESS_PURPOSES.map((item) => (
                <option key={item} value={item}>
                  {item}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Country code" required hint="ISO 3166-1 alpha-2, e.g. PK.">
            <Input value={country} maxLength={2} onChange={(event) => setCountry(event.target.value.toUpperCase())} className="mono uppercase" />
          </Field>
          <Field label="Address line 1" required className="sm:col-span-2">
            <Input value={line1} onChange={(event) => setLine1(event.target.value)} />
          </Field>
          <Field label="Address line 2" className="sm:col-span-2">
            <Input value={line2} onChange={(event) => setLine2(event.target.value)} />
          </Field>
          <Field label="Locality / town">
            <Input value={locality} onChange={(event) => setLocality(event.target.value)} />
          </Field>
          <Field label="District">
            <Input value={district} onChange={(event) => setDistrict(event.target.value)} />
          </Field>
          <Field label="Region / province">
            <Input value={region} onChange={(event) => setRegion(event.target.value)} />
          </Field>
          <Field label="Postal code">
            <Input value={postal} onChange={(event) => setPostal(event.target.value)} className="mono" />
          </Field>
        </FormGrid>
        <Checkbox checked={primary} onChange={(event) => setPrimary(event.target.checked)} label="Primary address for this purpose" />
      </div>
    </Sheet>
  );
}
