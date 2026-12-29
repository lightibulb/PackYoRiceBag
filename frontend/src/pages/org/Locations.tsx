import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowRightLeft,
  Ban,
  Building2,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CornerDownRight,
  Layers,
  MapPin,
  Plus,
  Save,
  Warehouse,
} from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { BranchLabel, StatusPill } from "@/components/common";
import { Button } from "@/components/ui/Button";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Field, FormGrid, Input, Select } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { LOCATION_PURPOSES, LOCATION_TYPES } from "@/lib/constants";
import { fmtDateTime } from "@/lib/format";
import { useLookups } from "@/lib/hooks";

function titleize(value: string): string {
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function LocationsPage() {
  const { can } = usePermissions();
  const lookups = useLookups();
  const queryClient = useQueryClient();
  const [warehouseId, setWarehouseId] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [createState, setCreateState] = useState<{ parentId?: string } | null>(null);
  const [detailId, setDetailId] = useState<string | null>(null);
  const [editTarget, setEditTarget] = useState<any | null>(null);
  const [reparentTarget, setReparentTarget] = useState<any | null>(null);
  const [toggleTarget, setToggleTarget] = useState<any | null>(null);

  const warehouses = lookups.warehouses;
  const activeWarehouseId = warehouseId || warehouses[0]?.id || "";

  const list = useQuery({
    queryKey: ["warehouse-locations", activeWarehouseId, statusFilter, typeFilter],
    queryFn: () =>
      api.get<any[]>(`/org/warehouses/${activeWarehouseId}/locations`, {
        query: {
          status: statusFilter || undefined,
          location_type: typeFilter || undefined,
          sort_by: "name",
          order: "asc",
          limit: 200,
        },
      }),
    enabled: can("org:locations.read") && !!activeWarehouseId,
  });

  const rows: any[] = list.data ?? [];

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return rows;
    const matchingIds = new Set(
      rows.filter((r) => r.code.toLowerCase().includes(q) || r.name.toLowerCase().includes(q)).map((r) => r.id),
    );
    // keep ancestors of matching nodes so tree stays navigable
    const keep = new Set(matchingIds);
    let changed = true;
    while (changed) {
      changed = false;
      for (const item of rows) {
        if (keep.has(item.id) && item.parent_id && !keep.has(item.parent_id)) {
          keep.add(item.parent_id);
          changed = true;
        }
      }
    }
    return rows.filter((r) => keep.has(r.id));
  }, [rows, search]);

  const childrenOf = useMemo(() => {
    const map = new Map<string | null, any[]>();
    for (const item of filtered) {
      const key = item.parent_id ?? null;
      const bucket = map.get(key) ?? [];
      bucket.push(item);
      map.set(key, bucket);
    }
    return map;
  }, [filtered]);

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["warehouse-locations", activeWarehouseId] });
    void queryClient.invalidateQueries({ queryKey: ["location-ancestors"] });
    void queryClient.invalidateQueries({ queryKey: ["location-subtree"] });
  };

  const toggle = async () => {
    if (!toggleTarget) return;
    const wasActive = toggleTarget.status === "active";
    await api.post(`/org/locations/${toggleTarget.id}/${wasActive ? "deactivate" : "activate"}`);
    toast.success(wasActive ? "Location deactivated" : "Location activated");
    setToggleTarget(null);
    refresh();
  };

  if (!can("org:locations.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view storage locations." }} />;
  }

  const activeCount = rows.filter((r) => r.status === "active").length;

  return (
    <div>
      <PageHeader
        eyebrow="Organization"
        title="Storage locations"
        description="Zones, areas, racks, shelves and bins inside each warehouse. Receipts and inventory movements place stock at leaf locations; lineage is preserved for traceability."
        icon={MapPin}
        actions={
          can("org:locations.create") && activeWarehouseId ? (
            <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => setCreateState({})}>
              New location
            </Button>
          ) : null
        }
      />

      {warehouses.length === 0 ? (
        <EmptyState
          icon={Warehouse}
          title="No warehouses available"
          description="Create a warehouse under Organization → Network & warehouses first. Locations always belong to a warehouse."
          className="!border-[var(--line)] !bg-[var(--panel)]"
        />
      ) : (
        <>
          <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <SpotlightCard className="p-4 sm:col-span-2">
              <SectionLabel>Warehouse</SectionLabel>
              <Select
                value={activeWarehouseId}
                onChange={(event) => {
                  setWarehouseId(event.target.value);
                  setExpanded({});
                }}
                className="mt-2"
              >
                {warehouses.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.code} · {w.name}
                    {w.status !== "active" ? " (inactive)" : ""}
                  </option>
                ))}
              </Select>
              <p className="mt-2 text-[0.74rem] text-[var(--muted)]">
                {(() => {
                  const selected = warehouses.find((w) => w.id === activeWarehouseId);
                  return selected ? (
                    <>
                      Branch: <BranchLabel branchId={selected.branch_id} lookups={lookups} /> · {rows.length} locations
                    </>
                  ) : null;
                })()}
              </p>
            </SpotlightCard>
            <SpotlightCard className="p-4">
              <SectionLabel>Active locations</SectionLabel>
              <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--pine)]">{activeCount}</p>
              <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Selectable when receiving stock</p>
            </SpotlightCard>
            <SpotlightCard className="p-4">
              <SectionLabel>Root nodes</SectionLabel>
              <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--ink)]">
                {rows.filter((r) => !r.parent_id).length}
              </p>
              <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Top-level containers</p>
            </SpotlightCard>
          </div>

          <div className="mb-4 flex flex-wrap items-center gap-2">
            <Input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Filter by code or name…"
              className="!w-56"
            />
            <Select compact value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)} className="!w-auto">
              <option value="">All types</option>
              {LOCATION_TYPES.map((type) => (
                <option key={type} value={type}>
                  {titleize(type)}
                </option>
              ))}
            </Select>
            <Select compact value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)} className="!w-auto">
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </Select>
            <Button size="sm" variant="ghost" onClick={() => setExpanded({})}>
              Collapse all
            </Button>
            <span className="ml-auto text-[0.76rem] text-[var(--muted)]">{filtered.length} shown</span>
          </div>

          <Card className="overflow-hidden">
            {list.isLoading ? (
              <div className="space-y-2 p-5">
                {Array.from({ length: 5 }).map((_, i) => (
                  <div key={i} className="skeleton h-11 rounded-xl" />
                ))}
              </div>
            ) : list.error ? (
              <div className="p-5">
                <ProblemAlert error={list.error} onRetry={() => void list.refetch()} />
              </div>
            ) : filtered.length === 0 ? (
              <div className="p-5">
                <EmptyState
                  compact
                  icon={MapPin}
                  title={rows.length === 0 ? "No locations in this warehouse" : "No locations match the filters"}
                  description={
                    rows.length === 0
                      ? "Start with a root zone such as Main Godown, then add areas, racks and bins beneath it."
                      : "Clear the search or filters to see the full tree."
                  }
                  action={
                    rows.length === 0 && can("org:locations.create") ? (
                      <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateState({})}>
                        New root location
                      </Button>
                    ) : undefined
                  }
                />
              </div>
            ) : (
              <div className="divide-y divide-[var(--line)]">
                <TreeRows
                  parentId={null}
                  depth={0}
                  childrenOf={childrenOf}
                  expanded={expanded}
                  onToggleExpand={(id) => setExpanded((prev) => ({ ...prev, [id]: !prev[id] }))}
                  onOpen={(loc) => setDetailId(loc.id)}
                  onAddChild={(loc) => setCreateState({ parentId: loc.id })}
                  canAdd={can("org:locations.create")}
                />
              </div>
            )}
          </Card>
        </>
      )}

      {createState ? (
        <LocationSheet
          warehouseId={activeWarehouseId}
          parentId={createState.parentId}
          allLocations={rows}
          onClose={() => setCreateState(null)}
          onSaved={(created) => {
            setCreateState(null);
            refresh();
            setDetailId(created.id);
          }}
        />
      ) : null}

      {detailId ? (
        <LocationDetailSheet
          locationId={detailId}
          warehouseId={activeWarehouseId}
          onClose={() => setDetailId(null)}
          onEdit={(loc) => {
            setDetailId(null);
            setEditTarget(loc);
          }}
          onReparent={(loc) => {
            setDetailId(null);
            setReparentTarget(loc);
          }}
          onToggle={(loc) => {
            setDetailId(null);
            setToggleTarget(loc);
          }}
          onAddChild={(loc) => {
            setDetailId(null);
            setCreateState({ parentId: loc.id });
          }}
          onOpenLocation={(id) => setDetailId(id)}
        />
      ) : null}

      {editTarget ? (
        <LocationSheet
          warehouseId={activeWarehouseId}
          existing={editTarget}
          allLocations={rows}
          onClose={() => setEditTarget(null)}
          onSaved={() => {
            setEditTarget(null);
            refresh();
          }}
        />
      ) : null}

      {reparentTarget ? (
        <ReparentSheet
          location={reparentTarget}
          allLocations={rows}
          onClose={() => setReparentTarget(null)}
          onSaved={() => {
            setReparentTarget(null);
            refresh();
          }}
        />
      ) : null}

      <ActionDialog
        open={!!toggleTarget}
        onOpenChange={(next) => !next && setToggleTarget(null)}
        title={toggleTarget?.status === "active" ? `Deactivate ${toggleTarget?.name}?` : `Activate ${toggleTarget?.name}?`}
        description={
          toggleTarget?.status === "active"
            ? "Inactive locations cannot receive new stock or be chosen on new receipts. Existing inventory stays recorded at this location."
            : "The location becomes selectable for receiving and inventory operations again."
        }
        confirmLabel={toggleTarget?.status === "active" ? "Deactivate location" : "Activate location"}
        tone={toggleTarget?.status === "active" ? "danger" : "primary"}
        onConfirm={toggle}
      />
    </div>
  );
}

function TreeRows({
  parentId,
  depth,
  childrenOf,
  expanded,
  onToggleExpand,
  onOpen,
  onAddChild,
  canAdd,
}: {
  parentId: string | null;
  depth: number;
  childrenOf: Map<string | null, any[]>;
  expanded: Record<string, boolean>;
  onToggleExpand: (id: string) => void;
  onOpen: (loc: any) => void;
  onAddChild: (loc: any) => void;
  canAdd: boolean;
}) {
  const items = childrenOf.get(parentId) ?? [];
  return (
    <>
      {items.map((loc) => {
        const children = childrenOf.get(loc.id) ?? [];
        const isExpanded = expanded[loc.id] ?? depth < 1;
        return (
          <div key={loc.id}>
            <div
              className="group flex items-center gap-2 px-4 py-2.5 transition-colors hover:bg-[var(--surface)] sm:px-5"
              style={{ paddingLeft: `${1 + depth * 1.35}rem` }}
            >
              <button
                type="button"
                aria-label={children.length ? (isExpanded ? "Collapse" : "Expand") : "No children"}
                disabled={children.length === 0}
                onClick={() => onToggleExpand(loc.id)}
                className="flex size-6 shrink-0 items-center justify-center rounded-lg text-[var(--muted)] transition-colors hover:bg-[var(--surface)] hover:text-[var(--ink)] disabled:opacity-0"
              >
                {isExpanded ? <ChevronDown className="size-3.5" /> : <ChevronRight className="size-3.5" />}
              </button>
              <button
                type="button"
                onClick={() => onOpen(loc)}
                className="flex min-w-0 flex-1 items-center gap-3 text-left"
              >
                <span
                  className={`flex size-8 shrink-0 items-center justify-center rounded-xl ${
                    depth === 0 ? "bg-[var(--primary-soft)] text-[var(--primary)]" : "bg-[var(--surface)] text-[var(--ink-soft)]"
                  }`}
                >
                  {depth === 0 ? <Layers className="size-3.5" /> : <CornerDownRight className="size-3.5" />}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-[0.85rem] font-semibold text-[var(--ink)]">
                    {loc.name}
                    <span className="mono ml-2 text-[0.7rem] font-normal text-[var(--muted)]">{loc.code}</span>
                  </p>
                  <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[0.72rem] text-[var(--muted)]">
                    <span className="capitalize">{titleize(loc.location_type)}</span>
                    <span>·</span>
                    <span>{titleize(loc.purpose)}</span>
                    {loc.floor_level !== null && loc.floor_level !== undefined ? (
                      <>
                        <span>·</span>
                        <span>Floor {loc.floor_level}</span>
                      </>
                    ) : null}
                    {children.length > 0 ? (
                      <>
                        <span>·</span>
                        <span>{children.length} child{children.length === 1 ? "" : "ren"}</span>
                      </>
                    ) : null}
                  </p>
                </div>
                <StatusBadge status={loc.status === "active" ? (loc.effective_status ?? "active") : "inactive"} />
              </button>
              {canAdd ? (
                <Button
                  size="sm"
                  variant="ghost"
                  className="opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100"
                  leftIcon={<Plus className="size-3.5" />}
                  onClick={() => onAddChild(loc)}
                >
                  Child
                </Button>
              ) : null}
            </div>
            {children.length > 0 && isExpanded ? (
              <TreeRows
                parentId={loc.id}
                depth={depth + 1}
                childrenOf={childrenOf}
                expanded={expanded}
                onToggleExpand={onToggleExpand}
                onOpen={onOpen}
                onAddChild={onAddChild}
                canAdd={canAdd}
              />
            ) : null}
          </div>
        );
      })}
    </>
  );
}

function LocationSheet({
  warehouseId,
  parentId,
  existing,
  allLocations,
  onClose,
  onSaved,
}: {
  warehouseId: string;
  parentId?: string;
  existing?: any;
  allLocations: any[];
  onClose: () => void;
  onSaved: (loc: any) => void;
}) {
  const [code, setCode] = useState(existing?.code ?? "");
  const [name, setName] = useState(existing?.name ?? "");
  const [type, setType] = useState(existing?.location_type ?? "zone");
  const [purpose, setPurpose] = useState(existing?.purpose ?? "storage");
  const [parent, setParent] = useState(existing?.parent_id ?? parentId ?? "");
  const [floorLevel, setFloorLevel] = useState(
    existing?.floor_level !== null && existing?.floor_level !== undefined ? String(existing.floor_level) : "",
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const floorLevelInvalid = floorLevel.trim() !== "" && !/^-?\d+$/.test(floorLevel.trim());

  const parentLocation = allLocations.find((l) => l.id === parent);
  const eligibleParents = allLocations.filter((l) => l.id !== existing?.id && l.status === "active");

  const submit = async () => {
    if (floorLevelInvalid) return;
    const floorLevelValue = floorLevel.trim() === "" ? null : Number.parseInt(floorLevel.trim(), 10);
    setBusy(true);
    setError(null);
    try {
      if (existing) {
        await api.patch(`/org/locations/${existing.id}`, {
          body: {
            code: code.trim() || null,
            name: name.trim() || null,
            purpose: purpose || null,
            floor_level: floorLevelValue,
          },
        });
        toast.success("Location updated");
        onSaved(existing);
      } else {
        const created = await api.post<any>(`/org/warehouses/${warehouseId}/locations`, {
          body: {
            code: code.trim().toUpperCase(),
            name: name.trim(),
            location_type: type,
            purpose,
            parent_id: parent || null,
            floor_level: floorLevelValue,
          },
        });
        toast.success("Location created");
        onSaved(created);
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
      title={existing ? `Edit ${existing.name}` : parentLocation ? `New location under ${parentLocation.name}` : "New root location"}
      description={
        existing
          ? "Code, name, purpose and floor level can be edited. Location type is immutable; use Reparent to change the hierarchy."
          : "Locations form a tree. The type describes the kind of node — for example a zone at the root with bins beneath it."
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
            disabled={!code.trim() || !name.trim() || floorLevelInvalid}
            leftIcon={<Save className="size-4" />}
            onClick={() => void submit()}
          >
            {existing ? "Save changes" : "Create location"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Location code" required>
            <Input value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} className="mono" placeholder="e.g. ZONE-A" />
          </Field>
          <Field label="Location name" required>
            <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. North Godown" />
          </Field>
          <Field label="Location type" required hint={existing ? "Immutable once created." : undefined}>
            <Select value={type} onChange={(event) => setType(event.target.value)} disabled={!!existing}>
              {LOCATION_TYPES.map((item) => (
                <option key={item} value={item}>
                  {titleize(item)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Purpose" required>
            <Select value={purpose} onChange={(event) => setPurpose(event.target.value)}>
              {LOCATION_PURPOSES.map((item) => (
                <option key={item} value={item}>
                  {titleize(item)}
                </option>
              ))}
            </Select>
          </Field>
          {!existing ? (
            <Field label="Parent location" hint="Leave empty to create a root node in this warehouse.">
              <Select value={parent} onChange={(event) => setParent(event.target.value)}>
                <option value="">Root (top level)</option>
                {eligibleParents.map((loc) => (
                  <option key={loc.id} value={loc.id}>
                    {loc.code} · {loc.name}
                  </option>
                ))}
              </Select>
            </Field>
          ) : null}
          <Field
            label="Floor level"
            error={floorLevelInvalid ? "Enter a whole number (0 = ground floor)." : null}
            hint="Optional numeric floor index, e.g. 0 for ground, 1 for first floor."
          >
            <Input
              type="number"
              step={1}
              value={floorLevel}
              onChange={(event) => setFloorLevel(event.target.value)}
              placeholder="e.g. 0"
              invalid={floorLevelInvalid}
            />
          </Field>
        </FormGrid>
        {!existing && parentLocation ? (
          <InlineNote tone="primary">
            The new location inherits the warehouse of <span className="font-semibold">{parentLocation.name}</span>. Its full path becomes parent path / {name || "this location"}.
          </InlineNote>
        ) : null}
      </div>
    </Sheet>
  );
}

function ReparentSheet({
  location,
  allLocations,
  onClose,
  onSaved,
}: {
  location: any;
  allLocations: any[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const subtree = useQuery({
    queryKey: ["location-subtree", location.id],
    queryFn: () => api.get<any[]>(`/org/locations/${location.id}/subtree`),
  });

  const [parentId, setParentId] = useState(location.parent_id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const excluded = useMemo(() => {
    const set = new Set<string>([location.id]);
    for (const node of subtree.data ?? []) {
      const id = node.location?.id;
      if (id) set.add(id);
    }
    return set;
  }, [subtree.data, location.id]);

  const options = allLocations.filter((l) => !excluded.has(l.id) && l.status === "active");

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/org/locations/${location.id}/reparent`, {
        body: { parent_id: parentId || null },
      });
      toast.success("Location moved", {
        description: parentId ? "The node and its descendants moved under the new parent." : "The node is now a root location.",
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
      title={`Reparent ${location.name}`}
      description="Move this location and its entire subtree under a different parent in the same warehouse, or promote it to a root node."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            loading={busy}
            disabled={subtree.isLoading || (parentId === (location.parent_id ?? "") && parentId === "")}
            leftIcon={<ArrowRightLeft className="size-4" />}
            onClick={() => void submit()}
          >
            Move location
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {subtree.error ? <ProblemAlert error={subtree.error} /> : null}
        <InlineNote tone="amber">
          A location cannot be moved beneath itself or any of its own descendants. The server rejects cycles even if two operators act at once.
        </InlineNote>
        <Field label="New parent" hint="Only active locations from this warehouse that are not part of this subtree are listed.">
          <Select value={parentId} onChange={(event) => setParentId(event.target.value)}>
            <option value="">Root (top level)</option>
            {options.map((loc) => (
              <option key={loc.id} value={loc.id}>
                {loc.code} · {loc.name}
              </option>
            ))}
          </Select>
        </Field>
        {subtree.data && subtree.data.length > 0 ? (
          <div className="rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-3.5">
            <SectionLabel>Subtree moving with this node ({subtree.data.length})</SectionLabel>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {subtree.data.slice(0, 12).map((node: any) => (
                <span key={node.location.id} className="rounded-lg border border-[var(--line)] bg-[var(--panel)] px-2 py-1 text-[0.72rem] text-[var(--ink-soft)]">
                  <span className="mono text-[0.75rem] text-[var(--muted)]">{node.location.code}</span> {node.location.name}
                </span>
              ))}
              {subtree.data.length > 12 ? (
                <span className="text-[0.72rem] text-[var(--muted)]">+{subtree.data.length - 12} more</span>
              ) : null}
            </div>
          </div>
        ) : null}
      </div>
    </Sheet>
  );
}

function LocationDetailSheet({
  locationId,
  warehouseId,
  onClose,
  onEdit,
  onReparent,
  onToggle,
  onAddChild,
  onOpenLocation,
}: {
  locationId: string;
  warehouseId: string;
  onClose: () => void;
  onEdit: (loc: any) => void;
  onReparent: (loc: any) => void;
  onToggle: (loc: any) => void;
  onAddChild: (loc: any) => void;
  onOpenLocation: (id: string) => void;
}) {
  const { can } = usePermissions();

  const detail = useQuery({
    queryKey: ["location", locationId],
    queryFn: () => api.get<any>(`/org/locations/${locationId}`),
  });
  const ancestors = useQuery({
    queryKey: ["location-ancestors", locationId],
    queryFn: () => api.get<any[]>(`/org/locations/${locationId}/ancestors`),
  });
  const subtree = useQuery({
    queryKey: ["location-subtree", locationId],
    queryFn: () => api.get<any[]>(`/org/locations/${locationId}/subtree`),
  });

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Location" size="lg">
        <div className="skeleton h-52 rounded-2xl" />
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Location" size="lg">
        <ProblemAlert error={detail.error ?? new Error("Location not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const loc = detail.data;
  const lineage: any[] = ancestors.data ?? [];
  const descendants: any[] = subtree.data ?? [];

  const canEdit = can("org:locations.update");
  const canReparent = can("org:locations.reparent");
  const canToggle = can(loc.status === "active" ? "org:locations.deactivate" : "org:locations.update");
  const canAdd = can("org:locations.create");

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          {loc.name} <StatusBadge status={loc.status} />
        </span>
      }
      description={`${loc.code} · ${titleize(loc.location_type)} · ${titleize(loc.purpose)}`}
      size="lg"
    >
      <div className="space-y-5">
        {loc.status === "inactive" ? (
          <InlineNote tone="amber">
            Deactivated {fmtDateTime(loc.deactivated_at)}. Its descendants may remain active but inherit an inactive chain.
          </InlineNote>
        ) : loc.effective_status && loc.effective_status !== loc.status ? (
          <InlineNote tone="amber">
            This location is active but its effective status is <span className="font-semibold">{titleize(loc.effective_status)}</span> because an ancestor is inactive.
          </InlineNote>
        ) : null}

        {lineage.length > 0 ? (
          <div className="rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-3.5">
            <SectionLabel>Path</SectionLabel>
            <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[0.78rem]">
              {lineage.map((item) => (
                <span key={item.id} className="inline-flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => onOpenLocation(item.id)}
                    className="rounded-lg bg-[var(--panel)] px-2 py-1 font-medium text-[var(--ink-soft)] hover:text-[var(--primary)]"
                  >
                    {item.name}
                  </button>
                  <span className="text-[var(--muted)]">/</span>
                </span>
              ))}
              <span className="rounded-lg bg-[var(--primary-soft)] px-2 py-1 font-semibold text-[var(--primary)]">{loc.name}</span>
            </div>
          </div>
        ) : (
          <div className="rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-3.5">
            <SectionLabel>Path</SectionLabel>
            <p className="mt-1.5 text-[0.8rem] text-[var(--ink-soft)]">Root location — this node is at the top of its hierarchy.</p>
          </div>
        )}

        <div className="flex flex-wrap gap-2">
          {canEdit ? (
            <Button size="sm" variant="secondary" onClick={() => onEdit(loc)}>
              Edit details
            </Button>
          ) : null}
          {canReparent ? (
            <Button size="sm" variant="secondary" leftIcon={<ArrowRightLeft className="size-3.5" />} onClick={() => onReparent(loc)}>
              Reparent
            </Button>
          ) : null}
          {canAdd && loc.status === "active" ? (
            <Button size="sm" variant="secondary" leftIcon={<Plus className="size-3.5" />} onClick={() => onAddChild(loc)}>
              Add child
            </Button>
          ) : null}
          {canToggle ? (
            <Button
              size="sm"
              variant={loc.status === "active" ? "ghost" : "primary"}
              leftIcon={loc.status === "active" ? <Ban className="size-3.5" /> : <CheckCircle2 className="size-3.5" />}
              onClick={() => onToggle(loc)}
            >
              {loc.status === "active" ? "Deactivate" : "Activate"}
            </Button>
          ) : null}
        </div>

        <Card className="p-5">
          <SectionLabel>Location record</SectionLabel>
          <KeyValue
            className="mt-4"
            columns={2}
            items={[
              { label: "Code", value: <span className="mono">{loc.code}</span> },
              { label: "Name", value: loc.name },
              { label: "Type", value: titleize(loc.location_type) },
              { label: "Purpose", value: titleize(loc.purpose) },
              {
                label: "Floor level",
                value: loc.floor_level !== null && loc.floor_level !== undefined ? String(loc.floor_level) : "—",
              },
              { label: "Status", value: <StatusPill status={loc.status} /> },
              { label: "Effective status", value: <StatusPill status={loc.effective_status ?? loc.status} /> },
              { label: "Warehouse", value: <span className="mono text-[0.72rem]">{warehouseId.slice(0, 8)}</span> },
            ]}
          />
        </Card>

        <div>
          <SectionLabel>Descendants ({descendants.length})</SectionLabel>
          {subtree.isLoading ? (
            <div className="skeleton mt-3 h-20 rounded-2xl" />
          ) : descendants.length === 0 ? (
            <p className="mt-2 text-[0.82rem] text-[var(--muted)]">Leaf location — stock may be placed directly here.</p>
          ) : (
            <div className="mt-3 space-y-1.5">
              {descendants.map((node: any) => (
                <button
                  key={node.location.id}
                  type="button"
                  onClick={() => onOpenLocation(node.location.id)}
                  className="flex w-full items-center justify-between gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3 py-2 text-left transition-colors hover:border-[var(--line-strong)]"
                  style={{ marginLeft: `${Math.min(node.depth, 5) * 1.1}rem` }}
                >
                  <span className="min-w-0">
                    <span className="mono text-[0.7rem] text-[var(--muted)]">{node.location.code}</span>{" "}
                    <span className="text-[0.82rem] font-medium text-[var(--ink)]">{node.location.name}</span>
                  </span>
                  <span className="text-[0.7rem] text-[var(--muted)]">{titleize(node.location.location_type)}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </Sheet>
  );
}
