import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  Activity,
  ArrowRight,
  Ban,
  CheckCircle2,
  Clock3,
  FilePlus2,
  Gauge,
  Plus,
  RefreshCcw,
  Save,
  Scale,
  Ticket as TicketIcon,
  Warehouse,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";

import { IdChip, StatusPill } from "@/components/common";
import { Button, IconButton } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormError, FormGrid, Input, Select, Textarea } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard, TabPanel, Tabs } from "@/components/ui/Layout";
import { ActionDialog, Modal, Sheet } from "@/components/ui/Overlay";
import { useBranch, usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { fmtDateTime, fmtDecimal, fmtRelative, nowLocalInput, localInputToIso, toNumber } from "@/lib/format";
import { useLookups } from "@/lib/hooks";
import { STATUS_OPTIONS } from "@/lib/status";

export function WeighbridgePage() {
  const { branchId } = useBranch();
  const { can } = usePermissions();
  const lookups = useLookups();
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState("tickets");
  const [status, setStatus] = useState("");
  const [ticketId, setTicketId] = useState<string | null>(params.get("ticket"));
  const [createOpen, setCreateOpen] = useState(false);

  useEffect(() => {
    const fromUrl = params.get("ticket");
    if (fromUrl) {
      setTicketId(fromUrl);
      setTab("tickets");
    }
  }, [params]);

  const openTicket = (id: string | null) => {
    setTicketId(id);
    const next = new URLSearchParams(params);
    if (id) next.set("ticket", id);
    else next.delete("ticket");
    setParams(next, { replace: true });
  };

  const tickets = useQuery({
    queryKey: ["tickets", branchId, status],
    queryFn: () =>
      api.get<any[]>("/procurement/tickets", {
        query: { branch_id: branchId ?? undefined, status: status || undefined, limit: 200 },
      }),
    enabled: can("procurement:weighbridge_tickets.read"),
  });

  const stations = useQuery({
    queryKey: ["stations-list", branchId],
    queryFn: () => api.get<any[]>("/procurement/weighbridge-stations", { query: { branch_id: branchId ?? undefined, limit: 200 } }),
    enabled: can("procurement:weighbridge_stations.read"),
  });

  const stationMap = useMemo(() => new Map((stations.data ?? []).map((s) => [s.id, s])), [stations.data]);

  const columns = useMemo<ColumnDef<any>[]>(
    () => [
      {
        header: "Ticket",
        accessorKey: "ticket_number",
        cell: ({ row }) => (
          <div>
            <p className="mono text-[0.82rem] font-semibold text-[var(--ink)]">{row.original.ticket_number}</p>
            <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">
              {stationMap.get(row.original.station_id)?.code ?? row.original.station_id.slice(0, 8)} · opened {fmtRelative(row.original.created_at)}
            </p>
          </div>
        ),
      },
      {
        header: "Gate entry",
        accessorKey: "gate_entry_id",
        cell: ({ row }) => <IdChip id={row.original.gate_entry_id} />,
      },
      {
        header: "Gross",
        accessorKey: "loaded_weight_canonical",
        cell: ({ row }) => <WeightCell value={row.original.loaded_weight_canonical} unit={row.original.net_load_unit_code} muted />,
      },
      {
        header: "Tare",
        accessorKey: "empty_weight_canonical",
        cell: ({ row }) => <WeightCell value={row.original.empty_weight_canonical} unit={row.original.net_load_unit_code} muted />,
      },
      {
        header: "Net load",
        accessorKey: "net_load_weight",
        cell: ({ row }) => <WeightCell value={row.original.net_load_weight} unit={row.original.net_load_unit_code} bold />,
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      {
        header: "Finalized",
        accessorKey: "finalized_at",
        cell: ({ row }) => (
          <span className="whitespace-nowrap text-[0.78rem] text-[var(--muted)]">
            {row.original.finalized_at ? fmtDateTime(row.original.finalized_at) : "—"}
          </span>
        ),
      },
      { header: "", id: "open", cell: () => <ArrowRight className="size-4 text-[var(--muted)]" /> },
    ],
    [stationMap],
  );

  const stationColumns = useMemo<ColumnDef<any>[]>(
    () => [
      {
        header: "Station",
        accessorKey: "name",
        cell: ({ row }) => (
          <div>
            <p className="font-semibold text-[var(--ink)]">{row.original.name}</p>
            <p className="mono mt-0.5 text-[0.72rem] text-[var(--muted)]">{row.original.code}</p>
          </div>
        ),
      },
      { header: "Branch", id: "branch", cell: ({ row }) => lookups.maps.branch.get(row.original.branch_id)?.name ?? row.original.branch_id.slice(0, 8) },
      {
        header: "Status",
        id: "active",
        cell: ({ row }) => (
          <span className="inline-flex items-center gap-1.5 text-[0.8rem] font-semibold">
            <span className={cn("size-1.5 rounded-full", row.original.is_active ? "bg-[var(--pine)]" : "bg-[var(--muted)]")} />
            {row.original.is_active ? "Active" : "Inactive"}
          </span>
        ),
      },
      { header: "Updated", accessorKey: "updated_at", cell: ({ row }) => <span className="text-[0.78rem] text-[var(--muted)]">{fmtDateTime(row.original.updated_at)}</span> },
    ],
    [lookups],
  );

  const [stationOpen, setStationOpen] = useState(false);
  const [stationEdit, setStationEdit] = useState<any | null>(null);

  return (
    <div>
      <PageHeader
        eyebrow="Procure to pay"
        title="Weighbridge"
        description="Stations, tickets and every weight event — loaded and empty weighments, reweighs with reasons, and finalized net loads."
        icon={Scale}
        actions={
          tab === "tickets" ? (
            can("procurement:weighbridge_tickets.create") ? (
              <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => setCreateOpen(true)}>
                New ticket
              </Button>
            ) : null
          ) : can("procurement:weighbridge_stations.manage") ? (
            <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => setStationOpen(true)}>
              New station
            </Button>
          ) : null
        }
      />

      <Tabs
        value={tab}
        onValueChange={setTab}
        tabs={[
          { value: "tickets", label: "Tickets", icon: TicketIcon, count: tickets.data?.length },
          { value: "stations", label: "Stations", icon: Gauge, count: stations.data?.length },
        ]}
      >
        <TabPanel value="tickets">
          <div className="mb-4 grid gap-3 sm:grid-cols-3">
            {(["open", "first_weighment_recorded", "ready_for_finalization"] as const).map((statusKey) => {
              const list = (tickets.data ?? []).filter((t) => t.status === statusKey);
              return (
                <button
                  key={statusKey}
                  type="button"
                  onClick={() => setStatus((current) => (current === statusKey ? "" : statusKey))}
                  className={cn(
                    "panel flex items-center justify-between gap-3 p-4 text-left transition-all hover:-translate-y-0.5",
                    status === statusKey && "border-[var(--primary)] ring-2 ring-[color-mix(in_srgb,var(--primary)_18%,transparent)]",
                  )}
                >
                  <div>
                    <p className="text-[0.68rem] font-bold uppercase tracking-[0.13em] text-[var(--muted)]">
                      {statusKey === "open" ? "Open · first weight due" : statusKey === "first_weighment_recorded" ? "First weighment recorded" : "Ready to finalize"}
                    </p>
                    <p className="mt-1.5 font-display-clean text-[1.6rem] font-semibold leading-none text-[var(--ink)]">{list.length}</p>
                  </div>
                  <StatusBadge status={statusKey} />
                </button>
              );
            })}
          </div>
          <DataTable
            data={tickets.data ?? []}
            columns={columns}
            loading={tickets.isLoading}
            error={tickets.error}
            onRetry={() => void tickets.refetch()}
            onRowClick={(row) => openTicket(row.id)}
            getRowId={(row) => row.id}
            emptyTitle="No weighbridge tickets"
            emptyDescription="Open a ticket for a vehicle that has registered at the gate."
            emptyAction={
              can("procurement:weighbridge_tickets.create") ? (
                <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                  New ticket
                </Button>
              ) : undefined
            }
            toolbar={
              <Select compact value={status} onChange={(event) => setStatus(event.target.value)} className="!w-auto !min-w-[11rem]">
                <option value="">All statuses</option>
                {STATUS_OPTIONS.ticket.map((item) => (
                  <option key={item} value={item}>
                    {item.replace(/_/g, " ")}
                  </option>
                ))}
              </Select>
            }
          />
        </TabPanel>
        <TabPanel value="stations">
          <DataTable
            data={stations.data ?? []}
            columns={stationColumns}
            loading={stations.isLoading}
            error={stations.error}
            onRetry={() => void stations.refetch()}
            getRowId={(row) => row.id}
            searchable={false}
            emptyTitle="No weighbridge stations"
            emptyDescription="Create a station for each physical weighbridge so tickets are traceable to equipment."
            emptyAction={
              can("procurement:weighbridge_stations.manage") ? (
                <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setStationOpen(true)}>
                  New station
                </Button>
              ) : undefined
            }
            toolbar={
              <span className="text-[0.76rem] text-[var(--muted)]">Stations are scoped to a branch</span>
            }
          />
        </TabPanel>
      </Tabs>

      {ticketId ? <TicketDetailSheet ticketId={ticketId} onClose={() => openTicket(null)} /> : null}

      {createOpen ? (
        <CreateTicketSheet
          onClose={() => setCreateOpen(false)}
          onCreated={(ticket) => {
            setCreateOpen(false);
            void tickets.refetch();
            openTicket(ticket.id);
          }}
        />
      ) : null}

      {stationOpen ? <StationSheet onClose={() => setStationOpen(false)} onSaved={() => { setStationOpen(false); void stations.refetch(); }} /> : null}
      {stationEdit ? <StationSheet existing={stationEdit} onClose={() => setStationEdit(null)} onSaved={() => { setStationEdit(null); void stations.refetch(); }} /> : null}
    </div>
  );
}

function WeightCell({ value, unit, bold, muted }: { value: string | null; unit?: string | null; bold?: boolean; muted?: boolean }) {
  if (value === null || value === undefined) return <span className="text-[var(--muted)]">—</span>;
  return (
    <span className={cn("tabular whitespace-nowrap", bold && "font-semibold text-[var(--ink)]", muted && "text-[var(--ink-soft)]")}>
      {fmtDecimal(value, 3)} <span className="text-[0.7rem] font-semibold text-[var(--muted)]">{unit ?? "kg"}</span>
    </span>
  );
}

/* ------------------------------ Stations sheet ----------------------------- */

function StationSheet({ existing, onClose, onSaved }: { existing?: any; onClose: () => void; onSaved: () => void }) {
  const { branchId } = useBranch();
  const lookups = useLookups();
  const [branch, setBranch] = useState(existing?.branch_id ?? branchId ?? "");
  const [code, setCode] = useState(existing?.code ?? "");
  const [name, setName] = useState(existing?.name ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      if (existing) {
        await api.patch(`/procurement/weighbridge-stations/${existing.id}`, { body: { name } });
        toast.success("Station updated");
      } else {
        await api.post("/procurement/weighbridge-stations", { body: { branch_id: branch, code, name } });
        toast.success("Station created");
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
      title={existing ? "Rename station" : "Create weighbridge station"}
      description={existing ? "The station code is immutable; the display name can be corrected." : "Use a short code that operators recognise at the bridge."}
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!name || (!existing && (!code || !branch))} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            {existing ? "Save" : "Create station"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {!existing ? (
          <Field label="Branch" required>
            <Select value={branch} onChange={(event) => setBranch(event.target.value)}>
              <option value="">Select branch…</option>
              {lookups.branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.code} · {b.name}
                </option>
              ))}
            </Select>
          </Field>
        ) : null}
        {!existing ? (
          <Field label="Station code" required hint="e.g. WB-01">
            <Input value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} className="mono" />
          </Field>
        ) : null}
        <Field label="Station name" required>
          <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Main Weighbridge" />
        </Field>
      </div>
    </Sheet>
  );
}

/* ------------------------------ Create ticket ----------------------------- */

function CreateTicketSheet({ onClose, onCreated }: { onClose: () => void; onCreated: (ticket: any) => void }) {
  const { branchId } = useBranch();
  const [gateEntryId, setGateEntryId] = useState("");
  const [stationId, setStationId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const gates = useQuery({
    queryKey: ["gate-entries-for-ticket", branchId],
    queryFn: () => api.get<any[]>("/procurement/gate-entries", { query: { branch_id: branchId ?? undefined, limit: 200 } }),
  });
  const stations = useQuery({
    queryKey: ["stations", branchId],
    queryFn: () => api.get<any[]>("/procurement/weighbridge-stations", { query: { branch_id: branchId ?? undefined, is_active: true, limit: 200 } }),
  });
  const activeGates = (gates.data ?? []).filter((g) => ["registered", "weighing"].includes(g.status));
  const activeStations = stations.data ?? [];

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const ticket = await api.post<any>("/procurement/tickets", { body: { gate_entry_id: gateEntryId, station_id: stationId } });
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
      title="Open a weighbridge ticket"
      description="Choose the gate entry on site and the station that will weigh it. One active ticket per visit."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!gateEntryId || !stationId} onClick={() => void submit()}>
            Open ticket
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <Field label="Gate entry" required hint="Active visits in the selected branch.">
          <Select value={gateEntryId} onChange={(event) => setGateEntryId(event.target.value)}>
            <option value="">Select gate entry…</option>
            {activeGates.map((g) => (
              <option key={g.id} value={g.id}>
                {g.gate_entry_number} · {g.vehicle_registration_display} · {g.status.replace(/_/g, " ")}
              </option>
            ))}
          </Select>
        </Field>
        {gates.isSuccess && activeGates.length === 0 ? (
          <InlineNote tone="amber">No registered or weighing gate entries are available. Register the vehicle at the gate first.</InlineNote>
        ) : null}
        <Field label="Weighbridge station" required>
          <Select value={stationId} onChange={(event) => setStationId(event.target.value)}>
            <option value="">Select station…</option>
            {activeStations.map((s) => (
              <option key={s.id} value={s.id}>
                {s.code} · {s.name}
              </option>
            ))}
          </Select>
        </Field>
        {stations.isSuccess && activeStations.length === 0 ? (
          <InlineNote tone="amber">No active stations. Create one on the Stations tab.</InlineNote>
        ) : null}
      </div>
    </Sheet>
  );
}

/* ------------------------------ Ticket detail ----------------------------- */

function TicketDetailSheet({ ticketId, onClose }: { ticketId: string; onClose: () => void }) {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [measureOpen, setMeasureOpen] = useState<null | { role: "loaded" | "empty"; reweigh?: any }>(null);
  const [dialog, setDialog] = useState<null | "finalize" | "void" | "replacement">(null);

  const detail = useQuery({
    queryKey: ["ticket-detail", ticketId],
    queryFn: () => api.get<any>(`/procurement/tickets/${ticketId}/detail`),
    enabled: !!ticketId && can("procurement:weighbridge_tickets.read"),
  });

  const replacement = useQuery({
    queryKey: ["ticket-replacement", ticketId],
    queryFn: () => api.get<any>(`/procurement/tickets/${ticketId}/replacement`),
    enabled: !!ticketId && detail.data?.ticket?.status === "voided",
    retry: false,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["ticket-detail", ticketId] });
    void queryClient.invalidateQueries({ queryKey: ["ticket-replacement", ticketId] });
    void queryClient.invalidateQueries({ queryKey: ["tickets"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard-tickets"] });
  };

  const ticket = detail.data?.ticket;
  const gate = detail.data?.gate_entry;
  const measurements: any[] = detail.data?.measurements ?? [];
  const activeMeasurements = measurements.filter((m) => m.is_active);

  const finalize = async () => {
    await api.post(`/procurement/tickets/${ticketId}/finalize`, { query: { expected_version: ticket.version } });
    refresh();
    toast.success("Ticket finalized", { description: `Net load ${fmtDecimal(ticket.net_load_weight, 3)} is now locked for quality inspection and receiving.` });
  };
  const voidTicket = async (reason: string) => {
    await api.post(`/procurement/tickets/${ticketId}/void`, { body: { reason } });
    refresh();
    toast.success("Ticket voided");
  };
  const createReplacement = async () => {
    const result = await api.post<any>("/procurement/tickets", {
      body: { gate_entry_id: ticket.gate_entry_id, station_id: ticket.station_id, replaces_ticket_id: ticket.id },
    });
    refresh();
    toast.success("Replacement ticket opened", { description: result.ticket_number });
    return result;
  };

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={ticket ? `Ticket ${ticket.ticket_number}` : "Weighbridge ticket"}
      description={gate ? `${gate.vehicle_registration_display} · gate entry ${gate.gate_entry_number}` : "Loading ticket…"}
      size="xl"
    >
      {detail.isLoading ? (
        <div className="space-y-4">
          <div className="skeleton h-48 rounded-2xl" />
          <div className="skeleton h-32 rounded-2xl" />
        </div>
      ) : detail.error || !ticket ? (
        <ProblemAlert error={detail.error ?? new Error("Ticket not found")} onRetry={() => void detail.refetch()} />
      ) : (
        <div className="space-y-5">
          {/* Ticket visual */}
          <div className="ticket-edge inr-tape relative overflow-hidden rounded-2xl border border-[var(--line-strong)] bg-[var(--panel-strong)] px-5 py-5 shadow-[var(--shadow-soft)] sm:px-7">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="text-[0.62rem] font-bold uppercase tracking-[0.22em] text-[var(--muted)]">PackYoRiceBag · Weighbridge ticket</p>
                <p className="mono mt-1.5 text-[1.35rem] font-semibold tracking-[-0.03em] text-[var(--ink)]">{ticket.ticket_number}</p>
                <p className="mt-1 text-[0.8rem] text-[var(--muted)]">
                  {gate?.vehicle_registration_display} · station {ticket.station_id.slice(0, 8)} · opened {fmtDateTime(ticket.created_at)}
                </p>
              </div>
              <StatusBadge status={ticket.status} />
            </div>

            <div className="my-4 divider-dashed" />

            <div className="grid grid-cols-3 gap-3">
              {[
                { label: "Gross / loaded", value: ticket.loaded_weight_canonical, tone: "text-[var(--ink)]" },
                { label: "Tare / empty", value: ticket.empty_weight_canonical, tone: "text-[var(--ink)]" },
                { label: "Net load", value: ticket.net_load_weight, tone: "text-[var(--primary)]" },
              ].map((item) => (
                <div key={item.label} className="min-w-0">
                  <p className="text-[0.62rem] font-bold uppercase tracking-[0.14em] text-[var(--muted)]">{item.label}</p>
                  <p className={cn("font-display-clean tabular mt-1.5 text-[1.35rem] font-semibold leading-none tracking-[-0.03em] sm:text-[1.7rem]", item.tone)}>
                    {item.value !== null && item.value !== undefined ? fmtDecimal(item.value, 3) : "—"}
                  </p>
                  <p className="mt-1 text-[0.7rem] font-semibold text-[var(--muted)]">{ticket.net_load_unit_code ?? (item.label === "Net load" ? "unit" : "canonical")}</p>
                </div>
              ))}
            </div>

            {ticket.status === "finalized" ? (
              <div className="stamp-in pointer-events-none absolute right-4 top-14 hidden select-none rounded-xl border-[3px] border-[var(--pine)] px-3 py-1.5 font-display text-[0.95rem] font-bold uppercase tracking-[0.18em] text-[var(--pine)] opacity-80 sm:block">
                Finalized
                <span className="block text-center text-[0.56rem] tracking-[0.14em]">{fmtDateTime(ticket.finalized_at)}</span>
              </div>
            ) : null}
            {ticket.status === "voided" ? (
              <div className="stamp-in pointer-events-none absolute right-4 top-14 hidden select-none rounded-xl border-[3px] border-[#9b1c2c] px-3 py-1.5 font-display text-[0.95rem] font-bold uppercase tracking-[0.18em] text-[#9b1c2c] opacity-80 sm:block">
                Voided
              </div>
            ) : null}
          </div>

          {ticket.status === "voided" ? (
            <InlineNote tone="amber">
              <span className="font-semibold">Voided {fmtDateTime(ticket.voided_at)}</span> — {ticket.void_reason}
            </InlineNote>
          ) : null}

          {ticket.replaces_ticket_id ? (
            <InlineNote tone="primary">
              This ticket replaces <span className="mono">{ticket.replaces_ticket_id}</span> after a void.
            </InlineNote>
          ) : null}

          {ticket.status === "voided" ? (
            replacement.data ? (
              <div className="flex items-center justify-between gap-3 rounded-2xl border border-[var(--pine)]/30 bg-[var(--pine-soft)] p-4">
                <div>
                  <p className="text-[0.8rem] font-semibold text-[var(--ink)]">Replacement ticket exists</p>
                  <p className="mono mt-0.5 text-[0.8rem] text-[var(--pine)]">{replacement.data.ticket_number}</p>
                </div>
                <Button size="sm" variant="secondary" onClick={() => onClose()}>
                  Close and find in list
                </Button>
              </div>
            ) : can("procurement:weighbridge_tickets.create") ? (
              <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-dashed border-[var(--line-strong)] p-4">
                <div>
                  <p className="text-[0.84rem] font-semibold text-[var(--ink)]">Vehicle still on site?</p>
                  <p className="text-[0.78rem] text-[var(--muted)]">A replacement ticket can be opened for the same gate entry and station.</p>
                </div>
                <Button size="sm" variant="primary" leftIcon={<FilePlus2 className="size-3.5" />} onClick={() => setDialog("replacement")}>
                  Open replacement
                </Button>
              </div>
            ) : null
          ) : null}

          {/* Actions */}
          {!["finalized", "voided"].includes(ticket.status) ? (
            <div className="flex flex-wrap items-center gap-2">
              {can("procurement:weighbridge_tickets.weigh") ? (
                <>
                  <Button
                    variant="primary"
                    size="sm"
                    leftIcon={<Scale className="size-3.5" />}
                    disabled={ticket.loaded_weighment_event_id !== null && ticket.loaded_weighment_event_id !== undefined}
                    onClick={() => setMeasureOpen({ role: ticket.loaded_weighment_event_id ? "empty" : "loaded" })}
                  >
                    {ticket.loaded_weighment_event_id ? "Record empty (tare) weight" : "Record loaded (gross) weight"}
                  </Button>
                  {!ticket.loaded_weighment_event_id ? (
                    <Button variant="secondary" size="sm" leftIcon={<Scale className="size-3.5" />} onClick={() => setMeasureOpen({ role: "empty" })}>
                      Record empty weight first
                    </Button>
                  ) : null}
                </>
              ) : null}
              {ticket.status === "ready_for_finalization" && can("procurement:weighbridge_tickets.finalize") ? (
                <Button variant="primary" size="sm" leftIcon={<CheckCircle2 className="size-3.5" />} onClick={() => setDialog("finalize")}>
                  Finalize ticket
                </Button>
              ) : null}
              {can("procurement:weighbridge_tickets.void") ? (
                <Button variant="ghost" size="sm" leftIcon={<Ban className="size-3.5" />} onClick={() => setDialog("void")}>
                  Void ticket
                </Button>
              ) : null}
            </div>
          ) : null}

          {ticket.status === "open" && !ticket.loaded_weighment_event_id ? (
            <InlineNote tone="primary" icon={<Activity className="size-4" />}>
              Record the loaded weight when the vehicle is on the bridge. The empty (tare) weight follows once the vehicle is offloaded.
            </InlineNote>
          ) : null}
          {ticket.status === "first_weighment_recorded" ? (
            <InlineNote tone="amber" icon={<Clock3 className="size-4" />}>
              First weighment is recorded. Record the remaining weight to make the ticket ready for finalization.
            </InlineNote>
          ) : null}

          {/* Measurements */}
          <div>
            <div className="mb-2.5 flex items-center justify-between">
              <SectionLabel>Weight events</SectionLabel>
              <span className="text-[0.74rem] text-[var(--muted)]">
                {activeMeasurements.length} active · {measurements.length} total
              </span>
            </div>
            {measurements.length === 0 ? (
              <EmptyState compact icon={Scale} title="No weights yet" description="Recorded measurements appear here with their source and supersession history." />
            ) : (
              <ul className="space-y-2">
                {measurements.map((m) => (
                  <li
                    key={m.id}
                    className={cn(
                      "flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-3.5",
                      m.is_active ? "border-[var(--line)] bg-[var(--surface)]" : "border-dashed border-[var(--line)] opacity-60",
                    )}
                  >
                    <div className="flex items-center gap-3">
                      <span
                        className={cn(
                          "flex size-9 items-center justify-center rounded-xl text-[0.7rem] font-bold uppercase",
                          m.measurement_role === "loaded" ? "bg-[var(--amber-soft)] text-[var(--amber)]" : "bg-[var(--info-soft)] text-[var(--info)]",
                        )}
                      >
                        {m.measurement_role === "loaded" ? "G" : "T"}
                      </span>
                      <div>
                        <p className="text-[0.84rem] font-semibold text-[var(--ink)]">
                          {m.measurement_role === "loaded" ? "Loaded / gross" : "Empty / tare"} ·{" "}
                          <span className="mono">{fmtDecimal(m.weight_value, 3)} {m.unit_code_snapshot}</span>
                        </p>
                        <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">
                          Seq {m.sequence_no} · measured {fmtDateTime(m.measured_at)} · {m.entry_source.replace(/_/g, " ")}
                          {m.reweigh_reason ? ` · reason: ${m.reweigh_reason}` : ""}
                        </p>
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      {m.is_active ? (
                        <>
                          {!["finalized", "voided"].includes(ticket.status) && can("procurement:weighbridge_tickets.weigh") ? (
                            <Button
                              size="sm"
                              variant="secondary"
                              leftIcon={<RefreshCcw className="size-3.5" />}
                              onClick={() => setMeasureOpen({ role: m.measurement_role, reweigh: m })}
                            >
                              Reweigh
                            </Button>
                          ) : null}
                        </>
                      ) : (
                        <span className="text-[0.72rem] text-[var(--muted)]">superseded</span>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Metadata */}
          <Card className="p-5">
            <SectionLabel>Ticket record</SectionLabel>
            <KeyValue
              className="mt-4"
              columns={3}
              items={[
                { label: "Ticket number", value: <span className="mono">{ticket.ticket_number}</span> },
                { label: "Status", value: <StatusPill status={ticket.status} /> },
                { label: "Version", value: <span className="mono">v{ticket.version}</span> },
                { label: "Gate entry", value: <span className="mono">{gate?.gate_entry_number ?? ticket.gate_entry_id.slice(0, 8)}</span> },
                { label: "Station", value: <IdChip id={ticket.station_id} /> },
                { label: "Net load", value: ticket.net_load_weight ? `${fmtDecimal(ticket.net_load_weight, 3)} ${ticket.net_load_unit_code ?? ""}` : "—" },
                { label: "Finalized", value: ticket.finalized_at ? fmtDateTime(ticket.finalized_at) : "Not yet" },
                { label: "Finalized by", value: <IdChip id={ticket.finalized_by_id} /> },
                { label: "Voided", value: ticket.voided_at ? fmtDateTime(ticket.voided_at) : "—" },
              ]}
            />
          </Card>
        </div>
      )}

      {measureOpen && ticket ? (
        <MeasurementSheet
          ticketId={ticket.id}
          role={measureOpen.role}
          reweigh={measureOpen.reweigh}
          onClose={() => setMeasureOpen(null)}
          onSaved={() => {
            setMeasureOpen(null);
            refresh();
          }}
        />
      ) : null}

      <ActionDialog
        open={dialog === "finalize"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Finalize weighbridge ticket?"
        description="Finalization locks both weights and establishes the net load used by quality inspections and receipts. It cannot be edited afterwards."
        confirmLabel="Finalize ticket"
        onConfirm={finalize}
      />
      <ActionDialog
        open={dialog === "void"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Void weighbridge ticket"
        description="Voiding invalidates this ticket's weights. If the vehicle is still on site, a replacement ticket can be opened afterwards."
        confirmLabel="Void ticket"
        tone="danger"
        requireReason
        onConfirm={voidTicket}
      />
      <ActionDialog
        open={dialog === "replacement"}
        onOpenChange={(next) => !next && setDialog(null)}
        title="Open replacement ticket?"
        description="A new ticket will be created for the same gate entry and station, linked to this voided ticket."
        confirmLabel="Open replacement"
        onConfirm={createReplacement}
      />
    </Sheet>
  );
}

/* --------------------------- Measurement sheet ---------------------------- */

function MeasurementSheet({
  ticketId,
  role,
  reweigh,
  onClose,
  onSaved,
}: {
  ticketId: string;
  role: "loaded" | "empty";
  reweigh?: any;
  onClose: () => void;
  onSaved: () => void;
}) {
  const lookups = useLookups();
  const [weight, setWeight] = useState(reweigh ? String(reweigh.weight_value) : "");
  const [unitId, setUnitId] = useState(reweigh?.unit_id ?? lookups.units.find((u) => u.dimension_code === "mass")?.id ?? "");
  const [measuredAt, setMeasuredAt] = useState(nowLocalInput());
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const base = {
        measurement_role: role,
        weight_value: weight,
        unit_id: unitId,
        measured_at: localInputToIso(measuredAt),
      };
      if (reweigh) {
        await api.post(`/procurement/tickets/${ticketId}/reweigh`, { body: { ...base, reweigh_reason: reason } });
        toast.success("Reweigh recorded", { description: "The previous measurement is superseded, not deleted." });
      } else {
        await api.post(`/procurement/tickets/${ticketId}/measurements`, { body: base });
        toast.success(`${role === "loaded" ? "Loaded" : "Empty"} weight recorded`);
      }
      onSaved();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open
      onOpenChange={(next) => !next && onClose()}
      title={reweigh ? "Record reweigh" : role === "loaded" ? "Record loaded weight" : "Record empty weight"}
      description="Weights are converted to the canonical unit by the backend; the original reading and unit are preserved on the measurement."
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!weight || !unitId || (!!reweigh && !reason.trim())} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            {reweigh ? "Save reweigh" : "Record weight"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {reweigh ? (
          <InlineNote tone="amber">
            Supersedes the active {reweigh.measurement_role} measurement of{" "}
            <span className="mono">{fmtDecimal(reweigh.weight_value, 3)} {reweigh.unit_code_snapshot}</span>. The original stays in history.
          </InlineNote>
        ) : null}
        <Field label={role === "loaded" ? "Loaded (gross) weight" : "Empty (tare) weight"} required>
          <Input type="number" step="any" min="0" inputMode="decimal" autoFocus placeholder="e.g. 24560" value={weight} onChange={(event) => setWeight(event.target.value)} className="mono !text-[1.1rem]" />
        </Field>
        <FormGrid cols={2}>
          <Field label="Unit" required>
            <Select value={unitId} onChange={(event) => setUnitId(event.target.value)}>
              <option value="">Select unit…</option>
              {lookups.units.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.code} · {u.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Measured at" required>
            <Input type="datetime-local" value={measuredAt} onChange={(event) => setMeasuredAt(event.target.value)} />
          </Field>
        </FormGrid>
        {reweigh ? (
          <Field label="Reweigh reason" required hint="Why is the active reading being replaced?">
            <Textarea value={reason} onChange={(event) => setReason(event.target.value)} rows={3} placeholder="e.g. Vehicle re-positioned on bridge; first reading unstable" />
          </Field>
        ) : null}
        <p className="text-[0.74rem] leading-relaxed text-[var(--muted)]">
          The measurement is timestamped on the server and attributed to your user. Values are validated against the ticket's current state.
        </p>
      </div>
    </Modal>
  );
}
