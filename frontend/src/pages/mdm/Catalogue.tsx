import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  Ban,
  CheckCircle2,
  FolderTree,
  GitBranch,
  Plus,
  Save,
  Shapes,
  SlidersHorizontal,
  Tags,
  Trash2,
} from "lucide-react";
import { useMemo, useState } from "react";
import { toast } from "sonner";

import { StatusPill } from "@/components/common";
import { Button, IconButton } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Checkbox, Field, FormGrid, FormSection, Input, Select } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, TabPanel, Tabs } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { usePermissions } from "@/app/providers";
import { api } from "@/lib/api";
import { ATTRIBUTE_VALUE_TYPES } from "@/lib/constants";
import { fmtDateTime, fmtDecimal } from "@/lib/format";

type TabKey = "categories" | "attributes";

export function CataloguePage() {
  const [tab, setTab] = useState<TabKey>("categories");
  const { can } = usePermissions();

  if (!can("mdm:products.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view the product catalogue." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Master data"
        title="Catalogue"
        description="The vocabulary of what the mill handles: a governed category hierarchy and typed attributes that define product variants."
        icon={Tags}
      />
      <Tabs
        value={tab}
        onValueChange={(next) => setTab(next as TabKey)}
        tabs={[
          { value: "categories", label: "Categories", icon: FolderTree },
          { value: "attributes", label: "Attributes", icon: SlidersHorizontal },
        ]}
      >
        <TabPanel value="categories">
          <CategoriesTab />
        </TabPanel>
        <TabPanel value="attributes">
          <AttributesTab />
        </TabPanel>
      </Tabs>
    </div>
  );
}

/* ========================================================================== */
/*  Categories                                                                 */
/* ========================================================================== */

function CategoriesTab() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);

  const list = useQuery({
    queryKey: ["product-categories", status],
    queryFn: () =>
      api.get<any[]>("/mdm/product-categories", {
        query: { status: status || undefined, limit: 200 },
      }),
  });

  const rows = list.data ?? [];
  const map = useMemo(() => new Map(rows.map((c) => [c.id, c])), [rows]);
  const roots = rows.filter((c) => !c.parent_id);

  const depthOf = (cat: any): number => {
    let depth = 0;
    let current = cat;
    const seen = new Set<string>();
    while (current?.parent_id && !seen.has(current.parent_id)) {
      seen.add(current.parent_id);
      current = map.get(current.parent_id);
      if (!current) break;
      depth += 1;
    }
    return depth;
  };

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Category",
        accessorKey: "name",
        cell: ({ row }) => (
          <div className="flex items-center gap-2" style={{ paddingLeft: `${depthOf(row.original) * 1.1}rem` }}>
            {depthOf(row.original) > 0 ? <span className="text-[var(--muted)]">↳</span> : null}
            <span className="flex size-8 shrink-0 items-center justify-center rounded-xl bg-[var(--info-soft)] text-[var(--info)]">
              <FolderTree className="size-3.5" />
            </span>
            <div className="min-w-0">
              <p className="truncate text-[0.86rem] font-semibold text-[var(--ink)]">{row.original.name}</p>
              <p className="mono truncate text-[0.72rem] text-[var(--muted)]">{row.original.code}</p>
            </div>
          </div>
        ),
      },
      {
        header: "Parent",
        accessorKey: "parent_id",
        cell: ({ row }) => (
          <span className="text-[0.82rem] text-[var(--ink-soft)]">
            {row.original.parent_id ? map.get(row.original.parent_id)?.name ?? row.original.parent_id.slice(0, 8) : "Top level"}
          </span>
        ),
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      { header: "Updated", accessorKey: "updated_at", cell: ({ row }) => <span className="text-[0.78rem] text-[var(--muted)]">{fmtDateTime(row.original.updated_at)}</span> },
    ],
    [map],
  );

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["product-categories"] });
    void queryClient.invalidateQueries({ queryKey: ["category"] });
  };

  return (
    <div>
      <DataTable
        data={rows}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => setDetailId(row.id)}
        getRowId={(row) => row.id}
        emptyTitle="No categories yet"
        emptyDescription="Categories group products into a navigable tree — for example Paddy → Basmati, Packaging → Bags."
        emptyAction={
          can("mdm:product_categories.manage") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New category
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            <Select compact value={status} onChange={(event) => setStatus(event.target.value)} className="!w-auto">
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </Select>
            {can("mdm:product_categories.manage") ? (
              <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                New category
              </Button>
            ) : null}
          </>
        }
      />

      {createOpen ? (
        <CategorySheet
          categories={rows}
          onClose={() => setCreateOpen(false)}
          onSaved={(id) => {
            setCreateOpen(false);
            refresh();
            setDetailId(id);
          }}
        />
      ) : null}

      {detailId ? (
        <CategoryDetailSheet
          categoryId={detailId}
          onClose={() => {
            setDetailId(null);
            refresh();
          }}
        />
      ) : null}
      {/* roots count is shown in the detail sheet summary */}
      <span className="sr-only">{roots.length} top-level categories</span>
    </div>
  );
}

function CategorySheet({
  category,
  categories,
  onClose,
  onSaved,
}: {
  category?: any;
  categories: any[];
  onClose: () => void;
  onSaved: (id: string) => void;
}) {
  const [code, setCode] = useState(category?.code ?? "");
  const [name, setName] = useState(category?.name ?? "");
  const [parentId, setParentId] = useState(category?.parent_id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const descendants = useMemo(() => {
    if (!category) return new Set<string>();
    const set = new Set<string>();
    const walk = (id: string) => {
      for (const item of categories) {
        if (item.parent_id === id && !set.has(item.id)) {
          set.add(item.id);
          walk(item.id);
        }
      }
    };
    walk(category.id);
    return set;
  }, [category, categories]);

  const options = categories.filter((c) => c.id !== category?.id && !descendants.has(c.id) && (c.status === "active" || c.id === category?.parent_id));
  const sorted = [...options].sort((a, b) => a.name.localeCompare(b.name));

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      if (category) {
        await api.patch(`/mdm/product-categories/${category.id}`, {
          body: {
            code: code.trim() || null,
            name: name.trim() || null,
            parent_id: parentId || null,
          },
        });
        toast.success("Category updated");
        onSaved(category.id);
      } else {
        const created = await api.post<any>("/mdm/product-categories", {
          body: { code: code.trim(), name: name.trim(), parent_id: parentId || null },
        });
        toast.success("Category created");
        onSaved(created.id);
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
      title={category ? `Edit ${category.name}` : "New category"}
      description="Categories form a tree. A category cannot be moved under one of its own descendants."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!code.trim() || !name.trim()} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            {category ? "Save changes" : "Create category"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Code" required hint="Immutable once created.">
            <Input value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} disabled={!!category} className="mono" placeholder="e.g. PADDY" />
          </Field>
          <Field label="Name" required>
            <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Paddy" />
          </Field>
        </FormGrid>
        <Field label="Parent category" hint="Leave empty for a top-level category.">
          <Select value={parentId} onChange={(event) => setParentId(event.target.value)}>
            <option value="">Top level</option>
            {sorted.map((c) => (
              <option key={c.id} value={c.id}>
                {c.code} · {c.name}
              </option>
            ))}
          </Select>
        </Field>
      </div>
    </Sheet>
  );
}

function CategoryDetailSheet({ categoryId, onClose }: { categoryId: string; onClose: () => void }) {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [editOpen, setEditOpen] = useState(false);
  const [confirm, setConfirm] = useState(false);

  const detail = useQuery({
    queryKey: ["category", categoryId],
    queryFn: () => api.get<any>(`/mdm/product-categories/${categoryId}`),
    enabled: !!categoryId,
  });
  const all = useQuery({
    queryKey: ["product-categories", ""],
    queryFn: () => api.get<any[]>("/mdm/product-categories", { query: { limit: 200 } }),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["category", categoryId] });
    void queryClient.invalidateQueries({ queryKey: ["product-categories"] });
  };

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Category" size="lg">
        <div className="skeleton h-48 rounded-2xl" />
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Category" size="lg">
        <ProblemAlert error={detail.error ?? new Error("Category not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const category = detail.data.category;
  const ancestors: any[] = detail.data.ancestors ?? [];
  const children = (all.data ?? []).filter((c) => c.parent_id === categoryId);

  const toggle = async () => {
    await api.post(`/mdm/product-categories/${categoryId}/${category.status === "active" ? "deactivate" : "activate"}`);
    toast.success(category.status === "active" ? "Category deactivated" : "Category activated");
    refresh();
  };

  const manage = can("mdm:product_categories.manage");

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          {category.name} <StatusBadge status={category.status} />
        </span>
      }
      description={`${category.code} · created ${fmtDateTime(category.created_at)}`}
      size="lg"
    >
      <div className="space-y-5">
        {category.status === "inactive" ? (
          <InlineNote tone="amber">
            Deactivated {fmtDateTime(category.deactivated_at)}. Inactive categories stay on existing products but cannot be chosen for new ones.
          </InlineNote>
        ) : null}

        {ancestors.length > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5 text-[0.78rem]">
            {ancestors.map((a) => (
              <span key={a.id} className="inline-flex items-center gap-1.5">
                <button
                  type="button"
                  className="rounded-lg bg-[var(--surface)] px-2 py-1 font-medium text-[var(--ink-soft)] hover:text-[var(--primary)]"
                  onClick={() => {
                    onClose();
                  }}
                >
                  {a.name}
                </button>
                <span className="text-[var(--muted)]">/</span>
              </span>
            ))}
            <span className="rounded-lg bg-[var(--primary-soft)] px-2 py-1 font-semibold text-[var(--primary)]">{category.name}</span>
          </div>
        ) : null}

        {manage ? (
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" onClick={() => setEditOpen(true)}>
              Edit category
            </Button>
            <Button
              size="sm"
              variant={category.status === "active" ? "ghost" : "primary"}
              leftIcon={category.status === "active" ? <Ban className="size-3.5" /> : <CheckCircle2 className="size-3.5" />}
              onClick={() => (category.status === "active" ? setConfirm(true) : void toggle())}
            >
              {category.status === "active" ? "Deactivate" : "Activate"}
            </Button>
          </div>
        ) : null}

        <Card className="p-5">
          <SectionLabel>Category record</SectionLabel>
          <KeyValue
            className="mt-4"
            columns={2}
            items={[
              { label: "Code", value: <span className="mono">{category.code}</span> },
              { label: "Name", value: category.name },
              { label: "Parent", value: ancestors.length > 0 ? ancestors[ancestors.length - 1].name : "Top level" },
              { label: "Direct children", value: `${children.length}` },
              { label: "Status", value: <StatusPill status={category.status} /> },
              { label: "Updated", value: fmtDateTime(category.updated_at) },
            ]}
          />
        </Card>

        <div>
          <SectionLabel>Direct subcategories ({children.length})</SectionLabel>
          {children.length === 0 ? (
            <p className="mt-2 text-[0.82rem] text-[var(--muted)]">No subcategories. Products can be assigned directly to this category.</p>
          ) : (
            <div className="mt-3 flex flex-wrap gap-2">
              {children.map((child) => (
                <span key={child.id} className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--line)] bg-[var(--surface)] px-3 py-1.5 text-[0.8rem]">
                  <span className="mono text-[0.7rem] text-[var(--muted)]">{child.code}</span>
                  <span className="font-medium text-[var(--ink)]">{child.name}</span>
                  {child.status !== "active" ? <span className="text-[0.75rem] text-[var(--muted)]">(inactive)</span> : null}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>

      {editOpen ? (
        <CategorySheet
          category={category}
          categories={all.data ?? []}
          onClose={() => setEditOpen(false)}
          onSaved={() => {
            setEditOpen(false);
            refresh();
          }}
        />
      ) : null}

      <ActionDialog
        open={confirm}
        onOpenChange={setConfirm}
        title={`Deactivate ${category.name}?`}
        description="Inactive categories cannot be assigned to new products. Existing products and history keep their category."
        confirmLabel="Deactivate category"
        tone="danger"
        onConfirm={toggle}
      />
    </Sheet>
  );
}

/* ========================================================================== */
/*  Attributes                                                                 */
/* ========================================================================== */

interface OptionDraft {
  code: string;
  label: string;
}

function AttributesTab() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [activeFilter, setActiveFilter] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [edit, setEdit] = useState<any | null>(null);
  const [toggleTarget, setToggleTarget] = useState<any | null>(null);

  const list = useQuery({
    queryKey: ["product-attributes", activeFilter],
    queryFn: () =>
      api.get<any[]>("/mdm/product-attributes", {
        query: { is_active: activeFilter === "" ? undefined : activeFilter === "true", limit: 200 },
      }),
  });

  const rows = list.data ?? [];
  const manage = can("mdm:product_attributes.manage");

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Attribute",
        accessorKey: "name",
        cell: ({ row }) => (
          <div className="flex items-center gap-3">
            <span className="flex size-8 shrink-0 items-center justify-center rounded-xl bg-[var(--plum-soft)] text-[var(--plum)]">
              <Shapes className="size-3.5" />
            </span>
            <div>
              <p className="text-[0.86rem] font-semibold text-[var(--ink)]">{row.original.name}</p>
              <p className="mono text-[0.72rem] text-[var(--muted)]">{row.original.code}</p>
            </div>
          </div>
        ),
      },
      {
        header: "Type",
        accessorKey: "value_type",
        cell: ({ row }) => (
          <span className="inline-flex items-center rounded-full bg-[var(--info-soft)] px-2 py-0.5 text-[0.7rem] font-bold uppercase tracking-wide text-[var(--info)]">
            {row.original.value_type}
          </span>
        ),
      },
      {
        header: "Definition",
        id: "definition",
        cell: ({ row }) => (
          <span className="text-[0.8rem] text-[var(--ink-soft)]">
            {row.original.value_type === "enum"
              ? `${row.original.options?.length ?? 0} options`
              : row.original.min_value !== null || row.original.max_value !== null
                ? `Range ${row.original.min_value ?? "−∞"} … ${row.original.max_value ?? "∞"}`
                : "Any value"}
          </span>
        ),
      },
      {
        header: "Variant defining",
        accessorKey: "is_variant_defining",
        cell: ({ row }) =>
          row.original.is_variant_defining ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-[var(--primary-soft)] px-2 py-0.5 text-[0.7rem] font-bold uppercase tracking-wide text-[var(--primary)]">
              <GitBranch className="size-3" /> Variant
            </span>
          ) : (
            <span className="text-[0.78rem] text-[var(--muted)]">Descriptive</span>
          ),
      },
      { header: "Status", id: "status", cell: ({ row }) => <StatusPill status={row.original.is_active ? "active" : "inactive"} /> },
    ],
    [],
  );

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["product-attributes"] });
  };

  return (
    <div>
      <DataTable
        data={rows}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => manage && setEdit(row)}
        getRowId={(row) => row.id}
        emptyTitle="No attributes defined"
        emptyDescription="Attributes describe products — e.g. Rice variety (enum), Steam level (enum), Grain length (decimal). Mark attributes that distinguish variants."
        emptyAction={
          manage ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New attribute
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            <Select compact value={activeFilter} onChange={(event) => setActiveFilter(event.target.value)} className="!w-auto">
              <option value="">All</option>
              <option value="true">Active</option>
              <option value="false">Inactive</option>
            </Select>
            {manage ? (
              <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                New attribute
              </Button>
            ) : null}
          </>
        }
      />

      {createOpen ? (
        <AttributeSheet
          onClose={() => setCreateOpen(false)}
          onSaved={() => {
            setCreateOpen(false);
            refresh();
          }}
        />
      ) : null}
      {edit ? (
        <AttributeSheet
          existing={edit}
          onClose={() => setEdit(null)}
          onSaved={() => {
            setEdit(null);
            refresh();
          }}
          onToggle={() => {
            setToggleTarget(edit);
            setEdit(null);
          }}
        />
      ) : null}

      <ActionDialog
        open={!!toggleTarget}
        onOpenChange={(next) => !next && setToggleTarget(null)}
        title={toggleTarget?.is_active ? `Deactivate ${toggleTarget?.name}?` : `Activate ${toggleTarget?.name}?`}
        description={
          toggleTarget?.is_active
            ? "Inactive attributes cannot be used on new variants or products. Existing variants keep their recorded values."
            : "The attribute becomes available for new variants and product descriptions again."
        }
        confirmLabel={toggleTarget?.is_active ? "Deactivate attribute" : "Activate attribute"}
        tone={toggleTarget?.is_active ? "danger" : "primary"}
        onConfirm={async () => {
          await api.post(`/mdm/product-attributes/${toggleTarget.id}/${toggleTarget.is_active ? "deactivate" : "activate"}`);
          toast.success(toggleTarget.is_active ? "Attribute deactivated" : "Attribute activated");
          refresh();
        }}
      />
    </div>
  );
}

function AttributeSheet({
  existing,
  onClose,
  onSaved,
  onToggle,
}: {
  existing?: any;
  onClose: () => void;
  onSaved: () => void;
  onToggle?: () => void;
}) {
  const [code, setCode] = useState(existing?.code ?? "");
  const [name, setName] = useState(existing?.name ?? "");
  const [valueType, setValueType] = useState(existing?.value_type ?? "text");
  const [variantDefining, setVariantDefining] = useState(existing?.is_variant_defining ?? false);
  const [minValue, setMinValue] = useState(existing?.min_value ?? "");
  const [maxValue, setMaxValue] = useState(existing?.max_value ?? "");
  const [options, setOptions] = useState<OptionDraft[]>(
    (existing?.options ?? []).map((o: any) => ({ code: o.code, label: o.label ?? "" })),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const ranged = valueType === "decimal" || valueType === "integer";
  const isEnum = valueType === "enum";

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      if (existing) {
        await api.patch(`/mdm/product-attributes/${existing.id}`, {
          body: {
            name: name.trim() || null,
            options: isEnum ? options.filter((o) => o.code.trim()).map((o) => ({ code: o.code.trim().toLowerCase(), label: o.label.trim() || null })) : null,
            min_value: ranged && minValue !== "" ? minValue : null,
            max_value: ranged && maxValue !== "" ? maxValue : null,
          },
        });
        toast.success("Attribute updated");
      } else {
        await api.post("/mdm/product-attributes", {
          body: {
            code: code.trim().toUpperCase(),
            name: name.trim(),
            value_type: valueType,
            is_variant_defining: variantDefining,
            options: isEnum ? options.filter((o) => o.code.trim()).map((o) => ({ code: o.code.trim().toLowerCase(), label: o.label.trim() || null })) : null,
            min_value: ranged && minValue !== "" ? minValue : null,
            max_value: ranged && maxValue !== "" ? maxValue : null,
          },
        });
        toast.success("Attribute created");
      }
      onSaved();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  const validOptions = options.filter((o) => o.code.trim()).length;
  const canSubmit = !!name.trim() && (!!existing || !!code.trim()) && (!isEnum || validOptions > 0);

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={existing ? `Edit ${existing.name}` : "New attribute"}
      description={existing ? "Value type, code and variant-defining flag are immutable once created. Name, options and range can be tuned." : "Typed attributes keep product descriptions structured and let variants be defined precisely."}
      size="lg"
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
            {existing ? "Save changes" : "Create attribute"}
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Attribute code" required hint={existing ? "Immutable once created." : "Short uppercase key, e.g. RICE_VARIETY."}>
            <Input value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} disabled={!!existing} className="mono" placeholder="e.g. RICE_VARIETY" />
          </Field>
          <Field label="Display name" required>
            <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Rice variety" />
          </Field>
          <Field label="Value type" required hint={existing ? "Immutable." : undefined}>
            <Select value={valueType} onChange={(event) => setValueType(event.target.value)} disabled={!!existing}>
              {ATTRIBUTE_VALUE_TYPES.map((item) => (
                <option key={item} value={item}>
                  {item.charAt(0).toUpperCase() + item.slice(1)}
                </option>
              ))}
            </Select>
          </Field>
          <div className="flex items-end pb-2">
            <Checkbox
              checked={variantDefining}
              disabled={!!existing}
              onChange={(event) => setVariantDefining(event.target.checked)}
              label="Variant-defining"
              description="Can be used to form variant combinations"
            />
          </div>
        </FormGrid>

        {ranged ? (
          <FormSection title="Value range" description="Optional inclusive bounds applied to every recorded value.">
            <FormGrid cols={2}>
              <Field label="Minimum value">
                <Input type="number" step="any" value={minValue} onChange={(event) => setMinValue(event.target.value)} />
              </Field>
              <Field label="Maximum value">
                <Input type="number" step="any" value={maxValue} onChange={(event) => setMaxValue(event.target.value)} />
              </Field>
            </FormGrid>
          </FormSection>
        ) : null}

        {isEnum ? (
          <FormSection title="Enum options" description="Option codes are stored on variants; labels are shown to users.">
            <div className="space-y-2.5">
              {options.map((opt, index) => (
                <div key={index} className="flex flex-wrap items-end gap-2.5 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-3">
                  <Field label="Code" className="min-w-[9rem] flex-1">
                    <Input
                      value={opt.code}
                      onChange={(event) =>
                        setOptions((prev) => prev.map((item, i) => (i === index ? { ...item, code: event.target.value } : item)))
                      }
                      className="mono"
                      placeholder="e.g. basmati"
                    />
                  </Field>
                  <Field label="Label" className="min-w-[9rem] flex-1">
                    <Input
                      value={opt.label}
                      onChange={(event) =>
                        setOptions((prev) => prev.map((item, i) => (i === index ? { ...item, label: event.target.value } : item)))
                      }
                      placeholder="e.g. Basmati"
                    />
                  </Field>
                  <IconButton label="Remove option" size="icon-sm" onClick={() => setOptions((prev) => prev.filter((_, i) => i !== index))}>
                    <Trash2 className="size-3.5" />
                  </IconButton>
                </div>
              ))}
              <Button size="sm" variant="secondary" leftIcon={<Plus className="size-3.5" />} onClick={() => setOptions((prev) => [...prev, { code: "", label: "" }])}>
                Add option
              </Button>
            </div>
          </FormSection>
        ) : null}
      </div>
    </Sheet>
  );
}
