import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  ArrowLeftRight,
  Ban,
  Calculator,
  CheckCircle2,
  Gauge,
  Pencil,
  Plus,
  Ruler,
  Save,
  Sparkles,
} from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Button, IconButton } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { Field, FormGrid, Input, Select } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { DIMENSIONS } from "@/lib/constants";
import { fmtDateTime, fmtDecimal } from "@/lib/format";

const DIMENSION_META: Record<string, { label: string; canonical: string; note: string }> = {
  mass: { label: "Mass", canonical: "kg", note: "Paddy, rice, bags and by-products" },
  length: { label: "Length", canonical: "m", note: "Rolls, twine and fabric" },
  area: { label: "Area", canonical: "m²", note: "Godown and floor measures" },
  volume: { label: "Volume", canonical: "l", note: "Oil, liquids and capacity" },
  count: { label: "Count", canonical: "pcs", note: "Pieces, bales and units" },
  time: { label: "Time", canonical: "h", note: "Milling, drying and labour hours" },
};

export function UnitsPage() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [dimension, setDimension] = useState("");
  const [activeFilter, setActiveFilter] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [editUnit, setEditUnit] = useState<any | null>(null);
  const [toggleUnit, setToggleUnit] = useState<any | null>(null);
  const [provisionOpen, setProvisionOpen] = useState(false);

  const canRead = can("mdm:units.read");

  const dimensions = useQuery({
    queryKey: ["mdm-dimensions"],
    queryFn: () => api.get<any[]>("/mdm/dimensions"),
    enabled: canRead,
  });

  const units = useQuery({
    queryKey: ["mdm-units", dimension, activeFilter],
    queryFn: () =>
      api.get<any[]>("/mdm/units", {
        query: {
          dimension_code: dimension || undefined,
          is_active: activeFilter === "" ? undefined : activeFilter === "true",
          limit: 200,
        },
      }),
    enabled: canRead,
  });

  const rows = units.data ?? [];

  const stats = useMemo(() => {
    const active = rows.filter((u) => u.is_active);
    const custom = rows.filter((u) => !u.is_system_defined);
    const canonical = rows.filter((u) => u.is_canonical);
    return { total: rows.length, active: active.length, custom: custom.length, canonical: canonical.length };
  }, [rows]);

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["mdm-units"] });
    void queryClient.invalidateQueries({ queryKey: ["lookup", "units"] });
    void queryClient.invalidateQueries({ queryKey: ["units-count"] });
  };

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Unit",
        accessorKey: "name",
        cell: ({ row }) => (
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-[var(--pine-soft)] text-[var(--pine)]">
              <Ruler className="size-4" />
            </span>
            <div className="min-w-0">
              <p className="truncate text-[0.86rem] font-semibold text-[var(--ink)]">
                {row.original.name}
                {row.original.symbol ? <span className="ml-1.5 text-[0.74rem] font-normal text-[var(--muted)]">({row.original.symbol})</span> : null}
              </p>
              <p className="mono truncate text-[0.72rem] text-[var(--muted)]">{row.original.code}</p>
            </div>
          </div>
        ),
      },
      {
        header: "Dimension",
        accessorKey: "dimension_code",
        cell: ({ row }) => (
          <span className="inline-flex items-center rounded-full bg-[var(--info-soft)] px-2 py-0.5 text-[0.7rem] font-bold uppercase tracking-wide text-[var(--info)]">
            {row.original.dimension_code}
          </span>
        ),
      },
      {
        header: "Factor to canonical",
        accessorKey: "factor_to_canonical",
        cell: ({ row }) => (
          <div className="tabular text-[0.82rem] text-[var(--ink)]">
            <span className="mono">{fmtDecimal(row.original.factor_to_canonical, 6)}</span>
            {row.original.is_canonical ? (
              <span className="ml-2 rounded-full bg-[var(--pine-soft)] px-1.5 py-0.5 text-[0.62rem] font-bold uppercase tracking-wide text-[var(--pine)]">
                Canonical
              </span>
            ) : null}
          </div>
        ),
      },
      {
        header: "Origin",
        id: "origin",
        cell: ({ row }) => (
          <span className="text-[0.78rem] text-[var(--ink-soft)]">{row.original.is_system_defined ? "System" : "Custom"}</span>
        ),
      },
      { header: "Status", id: "status", cell: ({ row }) => <StatusBadge status={row.original.is_active ? "active" : "inactive"} /> },
      {
        header: "Updated",
        accessorKey: "updated_at",
        cell: ({ row }) => <span className="whitespace-nowrap text-[0.78rem] text-[var(--muted)]">{fmtDateTime(row.original.updated_at)}</span>,
      },
    ],
    [],
  );

  const toggle = async () => {
    if (!toggleUnit) return;
    const wasActive = toggleUnit.is_active;
    await api.post(`/mdm/units/${toggleUnit.id}/${wasActive ? "deactivate" : "activate"}`);
    toast.success(wasActive ? "Unit deactivated" : "Unit activated");
    setToggleUnit(null);
    refresh();
  };

  if (!canRead) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view units of measure." }} />;
  }

  const manage = can("mdm:units.manage");

  return (
    <div>
      <PageHeader
        eyebrow="Master data"
        title="Units & measures"
        description="One canonical unit per dimension anchors every conversion. Standard units are provisioned once; custom units declare their exact factor against the canonical."
        icon={Ruler}
        actions={
          manage ? (
            <>
              <Button variant="secondary" leftIcon={<Sparkles className="size-4" />} onClick={() => setProvisionOpen(true)}>
                Provision standard units
              </Button>
              <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => setCreateOpen(true)}>
                New unit
              </Button>
            </>
          ) : null
        }
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SpotlightCard className="p-4">
          <SectionLabel>Total units</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--ink)]">{stats.total}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">{stats.active} active</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Canonical anchors</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--pine)]">{stats.canonical}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">One per dimension</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>System standard</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--info)]">
            {rows.filter((u) => u.is_system_defined).length}
          </p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Factors locked by the catalogue</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Custom units</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--plum)]">{stats.custom}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Defined for this mill</p>
        </SpotlightCard>
      </div>

      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {(dimensions.data ?? DIMENSIONS.map((code) => ({ code, canonical_unit_code: DIMENSION_META[code]?.canonical ?? "—" }))).map(
          (dim: any) => {
            const meta = DIMENSION_META[dim.code] ?? { label: dim.code, canonical: dim.canonical_unit_code, note: "" };
            const count = rows.filter((u) => u.dimension_code === dim.code && u.is_active).length;
            return (
              <button
                key={dim.code}
                type="button"
                onClick={() => setDimension(dimension === dim.code ? "" : dim.code)}
                className={`flex items-center justify-between gap-3 rounded-2xl border p-3.5 text-left transition-colors ${
                  dimension === dim.code
                    ? "border-[var(--primary)] bg-[var(--primary-soft)]"
                    : "border-[var(--line)] bg-[var(--panel)] hover:border-[var(--line-strong)]"
                }`}
              >
                <div>
                  <p className="text-[0.84rem] font-semibold text-[var(--ink)]">{meta.label}</p>
                  <p className="mt-0.5 text-[0.72rem] text-[var(--muted)]">
                    anchor <span className="mono">{dim.canonical_unit_code}</span> · {meta.note}
                  </p>
                </div>
                <span className="tabular shrink-0 rounded-full bg-[var(--surface)] px-2.5 py-1 text-[0.72rem] font-semibold text-[var(--ink-soft)]">
                  {count}
                </span>
              </button>
            );
          },
        )}
      </div>

      <div className="mb-5 grid gap-4 xl:grid-cols-[1.2fr_1fr]">
        <ConversionCalculator units={rows.filter((u) => u.is_active)} />
        <SpotlightCard className="p-5">
          <div className="flex items-center gap-2">
            <Gauge className="size-4 text-[var(--primary)]" />
            <SectionLabel>How conversion works</SectionLabel>
          </div>
          <ul className="mt-3 space-y-2.5 text-[0.82rem] leading-relaxed text-[var(--ink-soft)]">
            <li>
              <span className="font-semibold text-[var(--ink)]">Same dimension:</span> quantity × source factor ÷ target factor. No custom rule needed.
            </li>
            <li>
              <span className="font-semibold text-[var(--ink)]">Cross dimension:</span> add a product-specific conversion on the product record (e.g. 1 bag = 50 kg).
            </li>
            <li>
              <span className="font-semibold text-[var(--ink)]">Product base unit:</span> each product marks one assigned unit as its base; documents default to it.
            </li>
            <li>
              <span className="font-semibold text-[var(--ink)]">System units:</span> factor and canonical flag are immutable; only name and symbol can be adjusted.
            </li>
          </ul>
        </SpotlightCard>
      </div>

      <DataTable
        data={rows}
        columns={columns}
        loading={units.isLoading}
        error={units.error}
        onRetry={() => void units.refetch()}
        onRowClick={(row) => (manage ? setEditUnit(row) : undefined)}
        getRowId={(row) => row.id}
        searchPlaceholder="Search unit code, name or symbol…"
        emptyTitle="No units in this dimension"
        emptyDescription="Provision the standard unit library or define a custom unit with its factor to the canonical."
        emptyAction={
          manage ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New unit
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            <Select compact value={dimension} onChange={(event) => setDimension(event.target.value)} className="!w-auto">
              <option value="">All dimensions</option>
              {DIMENSIONS.map((code) => (
                <option key={code} value={code}>
                  {DIMENSION_META[code]?.label ?? code}
                </option>
              ))}
            </Select>
            <Select compact value={activeFilter} onChange={(event) => setActiveFilter(event.target.value)} className="!w-auto">
              <option value="">All</option>
              <option value="true">Active</option>
              <option value="false">Inactive</option>
            </Select>
            {manage ? (
              <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                New unit
              </Button>
            ) : null}
          </>
        }
      />

      {createOpen ? (
        <UnitSheet
          canManageFactor={false}
          onClose={() => setCreateOpen(false)}
          onSaved={() => {
            setCreateOpen(false);
            refresh();
          }}
        />
      ) : null}

      {editUnit ? (
        <UnitSheet
          existing={editUnit}
          onClose={() => setEditUnit(null)}
          onSaved={() => {
            setEditUnit(null);
            refresh();
          }}
          onToggle={() => {
            setToggleUnit(editUnit);
            setEditUnit(null);
          }}
        />
      ) : null}

      {provisionOpen ? (
        <ActionDialog
          open
          onOpenChange={(next) => !next && setProvisionOpen(false)}
          title="Provision standard unit library?"
          description="Creates any missing canonical units and standard conversions for all six dimensions. Existing units are left untouched."
          confirmLabel="Provision units"
          onConfirm={async () => {
            try {
              const result = await api.post<any>("/mdm/units/provision-standard");
              toast.success(
                result.created_count > 0 ? `${result.created_count} standard units created` : "Standard units were already complete",
              );
              refresh();
            } catch (err) {
              toast.error(errorMessage(err));
              throw err;
            }
          }}
        />
      ) : null}

      <ActionDialog
        open={!!toggleUnit}
        onOpenChange={(next) => !next && setToggleUnit(null)}
        title={toggleUnit?.is_active ? `Deactivate ${toggleUnit?.name}?` : `Activate ${toggleUnit?.name}?`}
        description={
          toggleUnit?.is_active
            ? "Inactive units cannot be assigned to new products or chosen on new documents. Existing records keep their unit."
            : "The unit becomes selectable for products and documents again."
        }
        confirmLabel={toggleUnit?.is_active ? "Deactivate unit" : "Activate unit"}
        tone={toggleUnit?.is_active ? "danger" : "primary"}
        onConfirm={toggle}
      />
    </div>
  );
}

function UnitSheet({
  existing,
  canManageFactor,
  onClose,
  onSaved,
  onToggle,
}: {
  existing?: any;
  canManageFactor?: boolean;
  onClose: () => void;
  onSaved: () => void;
  onToggle?: () => void;
}) {
  const [code, setCode] = useState(existing?.code ?? "");
  const [name, setName] = useState(existing?.name ?? "");
  const [symbol, setSymbol] = useState(existing?.symbol ?? "");
  const [dimension, setDimension] = useState(existing?.dimension_code ?? "mass");
  const [factor, setFactor] = useState(existing?.factor_to_canonical ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const factorLocked = !!existing;
  const dimensions = useQuery({
    queryKey: ["mdm-dimensions"],
    queryFn: () => api.get<any[]>("/mdm/dimensions"),
  });
  const canonical = dimensions.data?.find((d) => d.code === dimension)?.canonical_unit_code;

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      if (existing) {
        await api.patch(`/mdm/units/${existing.id}`, {
          body: { name: name.trim() || null, symbol: symbol.trim() || null },
        });
        toast.success("Unit updated");
      } else {
        await api.post("/mdm/units", {
          body: {
            code: code.trim().toUpperCase(),
            name: name.trim(),
            symbol: symbol.trim() || null,
            dimension_code: dimension,
            factor_to_canonical: factor.trim(),
          },
        });
        toast.success("Unit created");
      }
      onSaved();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const canSubmit = !!name.trim() && (!!existing || (!!code.trim() && !!factor.trim()));

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={existing ? `Edit ${existing.code}` : "New unit of measure"}
      description={
        existing
          ? "Code, dimension and conversion factor are immutable once created. Only name and symbol can be adjusted."
          : "State exactly how many canonical units one of this unit equals. For example 1 tonne = 1000 kg."
      }
      size="md"
      footer={
        <>
          {existing && onToggle ? (
            <Button
              variant="ghost"
              size="sm"
              className="mr-auto"
              leftIcon={existing.is_active ? <Ban className="size-3.5" /> : <CheckCircle2 className="size-3.5" />}
              onClick={onToggle}
            >
              {existing.is_active ? "Deactivate" : "Activate"}
            </Button>
          ) : null}
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!canSubmit} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            {existing ? "Save changes" : "Create unit"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {existing && (existing.is_canonical || existing.is_system_defined) ? (
          <InlineNote tone={existing.is_canonical ? "pine" : "neutral"}>
            {existing.is_canonical
              ? "This is the canonical anchor for its dimension. Its factor is fixed at 1."
              : "This is a system standard unit. Its factor is governed by the catalogue."}
          </InlineNote>
        ) : null}
        <FormGrid cols={2}>
          <Field label="Unit code" required hint={existing ? "Immutable." : "Short uppercase key, e.g. TON."}>
            <Input
              value={code}
              onChange={(event) => setCode(event.target.value.toUpperCase())}
              disabled={!!existing}
              className="mono"
              placeholder="e.g. BAG50"
            />
          </Field>
          <Field label="Display name" required>
            <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. 50 kg bag" />
          </Field>
          <Field label="Symbol">
            <Input value={symbol} onChange={(event) => setSymbol(event.target.value)} placeholder="e.g. bag" />
          </Field>
          <Field label="Dimension" required hint={existing ? "Immutable." : undefined}>
            <Select value={dimension} onChange={(event) => setDimension(event.target.value)} disabled={factorLocked}>
              {DIMENSIONS.map((code) => (
                <option key={code} value={code}>
                  {DIMENSION_META[code]?.label ?? code}
                </option>
              ))}
            </Select>
          </Field>
        </FormGrid>
        <Field
          label={existing ? "Factor to canonical" : `Factor to canonical (${canonical ?? "anchor"})`}
          required
          hint={
            factorLocked
              ? "Conversion factors are immutable. Create a new unit if a different factor is required."
              : `How many ${canonical ?? "canonical units"} equal one ${code || name || "unit"}?`
          }
        >
          <Input
            type="number"
            step="any"
            min="0"
            value={factor}
            onChange={(event) => setFactor(event.target.value)}
            disabled={factorLocked}
            className="mono"
            placeholder="e.g. 50"
          />
        </Field>
      </div>
    </Sheet>
  );
}

function ConversionCalculator({ units }: { units: any[] }) {
  const [sourceId, setSourceId] = useState("");
  const [targetId, setTargetId] = useState("");
  const [quantity, setQuantity] = useState("1");
  const [enabled, setEnabled] = useState(false);

  const converted = useQuery({
    queryKey: ["mdm-conversion", sourceId, targetId, quantity],
    queryFn: () =>
      api.get<any>("/mdm/conversions", {
        query: { source_unit_id: sourceId, target_unit_id: targetId, quantity },
      }),
    enabled: enabled && !!sourceId && !!targetId && quantity !== "",
    retry: false,
  });

  const sameDimension = useMemo(() => {
    const s = units.find((u) => u.id === sourceId);
    const t = units.find((u) => u.id === targetId);
    return s && t && s.dimension_code === t.dimension_code;
  }, [units, sourceId, targetId]);

  return (
    <SpotlightCard className="p-5">
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Calculator className="size-4 text-[var(--primary)]" />
          <SectionLabel>Live conversion calculator</SectionLabel>
        </div>
        <span className="rounded-full bg-[var(--surface)] px-2.5 py-1 text-[0.68rem] font-semibold text-[var(--muted)]">
          Same dimension
        </span>
      </div>
      <FormGrid cols={3} className="mt-4">
        <Field label="Quantity">
          <Input type="number" step="any" min="0" value={quantity} onChange={(event) => setQuantity(event.target.value)} className="mono" />
        </Field>
        <Field label="From">
          <Select
            value={sourceId}
            onChange={(event) => {
              setSourceId(event.target.value);
              setEnabled(false);
            }}
          >
            <option value="">Select unit…</option>
            {units.map((u) => (
              <option key={u.id} value={u.id}>
                {u.code} · {u.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="To">
          <Select
            value={targetId}
            onChange={(event) => {
              setTargetId(event.target.value);
              setEnabled(false);
            }}
          >
            <option value="">Select unit…</option>
            {units.map((u) => (
              <option key={u.id} value={u.id}>
                {u.code} · {u.name}
              </option>
            ))}
          </Select>
        </Field>
      </FormGrid>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Button
          variant="primary"
          size="sm"
          leftIcon={<ArrowLeftRight className="size-3.5" />}
          disabled={!sourceId || !targetId || !quantity}
          onClick={() => setEnabled(true)}
        >
          Convert
        </Button>
        {sameDimension === false ? (
          <span className="text-[0.76rem] text-[var(--amber)]">
            Cross-dimension conversion requires a product-specific factor on the product record.
          </span>
        ) : null}
      </div>

      {enabled && converted.isError ? (
        <div className="mt-4">
          <ProblemAlert error={converted.error} />
        </div>
      ) : null}

      {enabled && converted.data ? (
        <div className="mt-4 rounded-2xl border border-[color-mix(in_srgb,var(--primary)_25%,var(--line))] bg-[var(--primary-soft)] p-4">
          <p className="text-[0.74rem] font-semibold uppercase tracking-[0.12em] text-[var(--primary)]">Result</p>
          <p className="mt-1 font-display-clean text-[1.8rem] font-semibold leading-tight text-[var(--ink)]">
            <span className="mono">{fmtDecimal(converted.data.quantity, 6)}</span> {converted.data.source_unit_code}
            <span className="mx-2 text-[var(--muted)]">=</span>
            <span className="mono text-[var(--primary)]">{fmtDecimal(converted.data.result, 6)}</span> {converted.data.target_unit_code}
          </p>
          <div className="mt-3">
            <KeyValue
              columns={3}
              items={[
                { label: "Dimension", value: converted.data.dimension_code },
                { label: "Source factor", value: <span className="mono">{fmtDecimal(converted.data.factor_source, 6)}</span> },
                { label: "Target factor", value: <span className="mono">{fmtDecimal(converted.data.factor_target, 6)}</span> },
                { label: "Canonical result", value: <span className="mono">{fmtDecimal(converted.data.canonical_result, 6)}</span> },
                { label: "Scale / mode", value: `${converted.data.scale} dp · ${converted.data.rounding_mode}` },
                {
                  label: "Rounded",
                  value: converted.data.result_rounded || converted.data.canonical_rounded ? "Yes" : "Exact",
                },
              ]}
            />
          </div>
        </div>
      ) : null}
    </SpotlightCard>
  );
}
