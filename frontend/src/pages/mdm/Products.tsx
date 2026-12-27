import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import {
  ArrowLeftRight,
  Ban,
  Boxes,
  CheckCircle2,
  Layers,
  Package,
  Plus,
  Ruler,
  Save,
  Scale,
  Shapes,
  Star,
  Trash2,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";

import { StatusPill } from "@/components/common";
import { Button, IconButton } from "@/components/ui/Button";
import { DataTable } from "@/components/ui/DataTable";
import { EmptyState, InlineNote, ProblemAlert, StatusBadge } from "@/components/ui/Feedback";
import { Checkbox, Field, FormGrid, FormSection, Input, Select, Textarea } from "@/components/ui/Form";
import { Card, KeyValue, PageHeader, SectionLabel, SpotlightCard, TabPanel, Tabs } from "@/components/ui/Layout";
import { ActionDialog, Sheet } from "@/components/ui/Overlay";
import { usePermissions } from "@/app/providers";
import { api, errorMessage } from "@/lib/api";
import { fmtDateTime, fmtDecimal, fmtRelative } from "@/lib/format";
import { useLookups } from "@/lib/hooks";
import { STATUS_OPTIONS } from "@/lib/status";

export function ProductsPage() {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const [type, setType] = useState("");
  const [status, setStatus] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [detailId, setDetailId] = useState<string | null>(null);

  const categories = useQuery({
    queryKey: ["product-categories", "active"],
    queryFn: () => api.get<any[]>("/mdm/product-categories", { query: { status: "active", limit: 200 } }),
    enabled: can("mdm:products.read"),
  });
  const unitCount = useQuery({
    queryKey: ["units-count"],
    queryFn: () => api.get<any[]>("/mdm/units", { query: { limit: 200 } }),
    enabled: can("mdm:units.read"),
  });

  const list = useQuery({
    queryKey: ["products", type, status, categoryId],
    queryFn: () =>
      api.get<any[]>("/mdm/products", {
        query: {
          product_type: type || undefined,
          status: status || undefined,
          category_id: categoryId || undefined,
          sort_by: "name",
          order: "asc",
          limit: 200,
        },
      }),
    enabled: can("mdm:products.read"),
  });

  const rows = list.data ?? [];
  const categoryMap = useMemo(() => new Map((categories.data ?? []).map((c) => [c.id, c])), [categories.data]);
  const stats = useMemo(
    () => ({
      active: rows.filter((r) => r.status === "active").length,
      goods: rows.filter((r) => r.product_type === "goods").length,
      service: rows.filter((r) => r.product_type === "service").length,
    }),
    [rows],
  );

  const refreshList = () => {
    void queryClient.invalidateQueries({ queryKey: ["products"] });
    void queryClient.invalidateQueries({ queryKey: ["lookup", "products"] });
    void queryClient.invalidateQueries({ queryKey: ["dashboard-parties"] });
  };

  const columns = useMemo<ColumnDef<any>[]> (
    () => [
      {
        header: "Product",
        accessorKey: "name",
        cell: ({ row }) => (
          <div className="flex items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-[var(--primary-soft)] text-[var(--primary)]">
              <Package className="size-4" />
            </span>
            <div className="min-w-0">
              <p className="truncate text-[0.86rem] font-semibold text-[var(--ink)]">{row.original.name}</p>
              <p className="mono truncate text-[0.72rem] text-[var(--muted)]">{row.original.code}</p>
            </div>
          </div>
        ),
      },
      { header: "Type", accessorKey: "product_type", cell: ({ row }) => <StatusPill status={row.original.product_type} /> },
      {
        header: "Category",
        accessorKey: "category_id",
        cell: ({ row }) => (
          <span className="text-[0.82rem] text-[var(--ink-soft)]">
            {row.original.category_id ? categoryMap.get(row.original.category_id)?.name ?? row.original.category_id.slice(0, 8) : "—"}
          </span>
        ),
      },
      {
        header: "Brand / barcode",
        id: "brand",
        cell: ({ row }) => (
          <div className="text-[0.78rem] text-[var(--ink-soft)]">
            <p>{row.original.brand_name || "—"}</p>
            <p className="mono text-[0.7rem] text-[var(--muted)]">{row.original.barcode || ""}</p>
          </div>
        ),
      },
      { header: "Status", accessorKey: "status", cell: ({ row }) => <StatusPill status={row.original.status} /> },
      { header: "Updated", accessorKey: "updated_at", cell: ({ row }) => <span className="whitespace-nowrap text-[0.78rem] text-[var(--muted)]">{fmtRelative(row.original.updated_at)}</span> },
    ],
    [categoryMap],
  );

  if (!can("mdm:products.read")) {
    return <ProblemAlert error={{ title: "Access restricted", detail: "Your role cannot view products." }} />;
  }

  return (
    <div>
      <PageHeader
        eyebrow="Master data"
        title="Products"
        description="Goods and services the mill trades — with variant-defining attributes, assigned units of measure and product-specific conversion factors."
        icon={Package}
        actions={
          can("mdm:products.create") ? (
            <Button variant="primary" leftIcon={<Plus className="size-4" />} onClick={() => setCreateOpen(true)}>
              New product
            </Button>
          ) : null
        }
      />

      <div className="mb-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <SpotlightCard className="p-4">
          <SectionLabel>Active products</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--pine)]">{stats.active}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Available on documents</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Goods</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--ink)]">{stats.goods}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Physical commodities & packaging</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Services</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--plum)]">{stats.service}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">Milling, labour, transport</p>
        </SpotlightCard>
        <SpotlightCard className="p-4">
          <SectionLabel>Active categories</SectionLabel>
          <p className="font-display-clean mt-2 text-[1.6rem] font-semibold leading-none text-[var(--info)]">{categories.data?.length ?? "—"}</p>
          <p className="mt-1.5 text-[0.74rem] text-[var(--muted)]">{can("mdm:units.read") ? `${unitCount.data?.length ?? "—"} units defined` : "Catalogue hierarchy"}</p>
        </SpotlightCard>
      </div>

      <DataTable
        data={rows}
        columns={columns}
        loading={list.isLoading}
        error={list.error}
        onRetry={() => void list.refetch()}
        onRowClick={(row) => setDetailId(row.id)}
        getRowId={(row) => row.id}
        searchable
        searchPlaceholder="Search code, name, barcode…"
        emptyTitle="No products found"
        emptyDescription="Create the goods and services your mill buys and sells. Products power contracts, purchase orders, quality specifications and receipts."
        emptyAction={
          can("mdm:products.create") ? (
            <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
              New product
            </Button>
          ) : undefined
        }
        toolbar={
          <>
            <Select compact value={type} onChange={(event) => setType(event.target.value)} className="!w-auto">
              <option value="">All types</option>
              <option value="goods">Goods</option>
              <option value="service">Service</option>
            </Select>
            <Select compact value={status} onChange={(event) => setStatus(event.target.value)} className="!w-auto">
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </Select>
            <Select compact value={categoryId} onChange={(event) => setCategoryId(event.target.value)} className="!w-auto !max-w-[12rem]">
              <option value="">All categories</option>
              {categories.data?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code} · {c.name}
                </option>
              ))}
            </Select>
            {can("mdm:products.create") ? (
              <Button variant="primary" size="sm" leftIcon={<Plus className="size-3.5" />} onClick={() => setCreateOpen(true)}>
                New product
              </Button>
            ) : null}
          </>
        }
      />

      {createOpen ? (
        <ProductCreateSheet
          categories={categories.data ?? []}
          onClose={() => setCreateOpen(false)}
          onCreated={(product) => {
            setCreateOpen(false);
            refreshList();
            setDetailId(product.id);
          }}
        />
      ) : null}

      {detailId ? (
        <ProductDetailSheet
          productId={detailId}
          onClose={() => {
            setDetailId(null);
            refreshList();
          }}
        />
      ) : null}
    </div>
  );
}

function ProductCreateSheet({
  categories,
  onClose,
  onCreated,
}: {
  categories: any[];
  onClose: () => void;
  onCreated: (product: any) => void;
}) {
  const [type, setType] = useState<"goods" | "service">("goods");
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [brandName, setBrandName] = useState("");
  const [barcode, setBarcode] = useState("");
  const [externalRef, setExternalRef] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [warnings, setWarnings] = useState<any[]>([]);

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await api.post<any>("/mdm/products", {
        body: {
          product_type: type,
          code: code.trim(),
          name: name.trim(),
          description: description || null,
          category_id: categoryId || null,
          brand_name: brandName || null,
          barcode: barcode || null,
          external_ref: externalRef || null,
        },
      });
      const product = result.product ?? result;
      if (result.duplicate_warnings?.length) {
        setWarnings(result.duplicate_warnings);
        toast.warning("Product created with duplicate warnings", {
          description: result.duplicate_warnings[0]?.name,
        });
      } else {
        toast.success("Product created", { description: product.code });
      }
      onCreated(product);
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
      title="Create product"
      description="Codes must be unique per organization. Duplicate checks run on code, name and barcode."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!code.trim() || !name.trim()} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Create product
          </Button>
        </>
      }
    >
      <div className="space-y-5">
        {error ? <ProblemAlert error={error} /> : null}
        {warnings.length > 0 ? (
          <InlineNote tone="amber">
            <span className="font-semibold">Possible duplicates:</span>{" "}
            {warnings.map((w) => `${w.name} (${String(w.matched_on).replace(/_/g, " ")})`).join(" · ")}
          </InlineNote>
        ) : null}
        <FormSection title="Identity">
          <div className="grid grid-cols-2 gap-2.5">
            {(["goods", "service"] as const).map((item) => (
              <button
                key={item}
                type="button"
                onClick={() => setType(item)}
                className={`flex items-center gap-3 rounded-2xl border p-3.5 text-left transition-colors ${
                  type === item ? "border-[var(--primary)] bg-[var(--primary-soft)]" : "border-[var(--line)] bg-[var(--surface)] hover:border-[var(--line-strong)]"
                }`}
              >
                {item === "goods" ? <Boxes className="size-5 text-[var(--primary)]" /> : <Layers className="size-5 text-[var(--primary)]" />}
                <span>
                  <span className="block text-[0.84rem] font-semibold text-[var(--ink)]">{item === "goods" ? "Goods" : "Service"}</span>
                  <span className="block text-[0.72rem] text-[var(--muted)]">{item === "goods" ? "Paddy, rice, bags, by-products" : "Milling, transport, labour"}</span>
                </span>
              </button>
            ))}
          </div>
          <FormGrid cols={2}>
            <Field label="Product code" required>
              <Input value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} className="mono" placeholder="e.g. PADDY-BASMATI" />
            </Field>
            <Field label="Product name" required>
              <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Basmati Paddy" />
            </Field>
            <Field label="Category">
              <Select value={categoryId} onChange={(event) => setCategoryId(event.target.value)}>
                <option value="">Uncategorised</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.code} · {c.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field label="Brand name">
              <Input value={brandName} onChange={(event) => setBrandName(event.target.value)} />
            </Field>
            <Field label="Barcode">
              <Input value={barcode} onChange={(event) => setBarcode(event.target.value)} className="mono" />
            </Field>
            <Field label="External reference">
              <Input value={externalRef} onChange={(event) => setExternalRef(event.target.value)} />
            </Field>
          </FormGrid>
          <Field label="Description">
            <Textarea rows={2} value={description} onChange={(event) => setDescription(event.target.value)} />
          </Field>
        </FormSection>
        <InlineNote tone="primary">
          Variants, units of measure and conversion factors are managed from the product record after creation.
        </InlineNote>
      </div>
    </Sheet>
  );
}

function ProductDetailSheet({ productId, onClose }: { productId: string; onClose: () => void }) {
  const { can } = usePermissions();
  const queryClient = useQueryClient();
  const lookups = useLookups();
  const [tab, setTab] = useState("overview");
  const [editOpen, setEditOpen] = useState(false);
  const [confirm, setConfirm] = useState<null | "activate" | "deactivate">(null);

  const detail = useQuery({
    queryKey: ["product", productId],
    queryFn: () => api.get<any>(`/mdm/products/${productId}`),
    enabled: !!productId,
  });
  const variants = useQuery({
    queryKey: ["product-variants", productId],
    queryFn: () => api.get<any[]>(`/mdm/products/${productId}/variants`, { query: { limit: 200 } }),
    enabled: !!productId && can("mdm:products.read"),
  });
  const productUnits = useQuery({
    queryKey: ["product-units", productId],
    queryFn: () => api.get<any[]>(`/mdm/products/${productId}/units`, { query: { limit: 200 } }),
    enabled: !!productId && can("mdm:products.read"),
  });
  const conversions = useQuery({
    queryKey: ["product-conversions", productId],
    queryFn: () => api.get<any[]>(`/mdm/products/${productId}/conversions`, { query: { limit: 200 } }),
    enabled: !!productId && can("mdm:products.read"),
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["product", productId] });
    void queryClient.invalidateQueries({ queryKey: ["products"] });
    void queryClient.invalidateQueries({ queryKey: ["lookup", "products"] });
  };

  const [variantSheet, setVariantSheet] = useState<{ variantId?: string } | null>(null);
  const [variantToggle, setVariantToggle] = useState<any | null>(null);
  const [assignOpen, setAssignOpen] = useState(false);
  const [conversionOpen, setConversionOpen] = useState(false);
  const [unitToggle, setUnitToggle] = useState<any | null>(null);
  const [conversionToggle, setConversionToggle] = useState<any | null>(null);

  if (detail.isLoading) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Product" size="xl">
        <div className="skeleton h-64 rounded-2xl" />
      </Sheet>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <Sheet open onOpenChange={(next) => !next && onClose()} title="Product" size="xl">
        <ProblemAlert error={detail.error ?? new Error("Product not found")} onRetry={() => void detail.refetch()} />
      </Sheet>
    );
  }

  const product = detail.data.product ?? detail.data;
  const category = detail.data.category ?? null;
  const activeVariants = (variants.data ?? []).filter((v) => v.is_active);
  const activeUnits = (productUnits.data ?? []).filter((u) => u.is_active);
  const activeConversions = (conversions.data ?? []).filter((c) => c.is_active);
  const baseUnit = (productUnits.data ?? []).find((u) => u.is_base && u.is_active);

  const toggleProduct = async () => {
    await api.post(`/mdm/products/${productId}/${product.status === "active" ? "deactivate" : "activate"}`);
    toast.success(product.status === "active" ? "Product deactivated" : "Product activated");
    refresh();
  };

  const toggleVariant = async () => {
    if (!variantToggle) return;
    await api.post(`/mdm/products/${productId}/variants/${variantToggle.id}/${variantToggle.is_active ? "deactivate" : "activate"}`);
    toast.success(variantToggle.is_active ? "Variant deactivated" : "Variant activated");
    setVariantToggle(null);
    void queryClient.invalidateQueries({ queryKey: ["product-variants", productId] });
  };

  const toggleUnit = async () => {
    if (!unitToggle) return;
    await api.post(`/mdm/products/${productId}/units/${unitToggle.id}/${unitToggle.is_active ? "deactivate" : "activate"}`);
    toast.success(unitToggle.is_active ? "Unit unassigned" : "Unit reactivated");
    setUnitToggle(null);
    void queryClient.invalidateQueries({ queryKey: ["product-units", productId] });
  };

  const toggleConversion = async () => {
    if (!conversionToggle) return;
    await api.post(`/mdm/products/${productId}/conversions/${conversionToggle.id}/${conversionToggle.is_active ? "deactivate" : "activate"}`);
    toast.success(conversionToggle.is_active ? "Conversion deactivated" : "Conversion activated");
    setConversionToggle(null);
    void queryClient.invalidateQueries({ queryKey: ["product-conversions", productId] });
  };

  const setBase = async (assignment: any) => {
    try {
      await api.post(`/mdm/products/${productId}/units/${assignment.id}/set-base`);
      toast.success(`${assignment.unit_code} is now the base unit`);
      void queryClient.invalidateQueries({ queryKey: ["product-units", productId] });
    } catch (err) {
      toast.error(errorMessage(err));
    }
  };

  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title={
        <span className="flex flex-wrap items-center gap-2.5">
          {product.name}
          <StatusBadge status={product.status} />
        </span>
      }
      description={`${product.code} · ${product.product_type === "goods" ? "Goods" : "Service"}${category ? ` · ${category.name}` : ""} · created ${fmtDateTime(product.created_at)}`}
      size="xl"
    >
      <div className="space-y-5">
        {product.status === "inactive" ? (
          <InlineNote tone="amber">Deactivated {fmtDateTime(product.deactivated_at)}. Inactive products cannot be selected on new documents.</InlineNote>
        ) : null}

        <div className="flex flex-wrap gap-2">
          {can("mdm:products.update") ? (
            <Button size="sm" variant="secondary" onClick={() => setEditOpen(true)}>
              Edit details
            </Button>
          ) : null}
          {can(product.status === "active" ? "mdm:products.deactivate" : "mdm:products.update") ? (
            <Button
              size="sm"
              variant={product.status === "active" ? "ghost" : "primary"}
              leftIcon={product.status === "active" ? <Ban className="size-3.5" /> : <CheckCircle2 className="size-3.5" />}
              onClick={() => setConfirm(product.status === "active" ? "deactivate" : "activate")}
            >
              {product.status === "active" ? "Deactivate" : "Activate"}
            </Button>
          ) : null}
          {baseUnit ? (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[var(--line)] bg-[var(--surface)] px-3 py-1.5 text-[0.74rem] font-semibold text-[var(--ink-soft)]">
              <Scale className="size-3.5 text-[var(--primary)]" /> Base unit: {baseUnit.unit_code}
            </span>
          ) : null}
        </div>

        <Tabs
          value={tab}
          onValueChange={setTab}
          tabs={[
            { value: "overview", label: "Overview" },
            { value: "variants", label: "Variants", count: variants.data?.length ?? 0 },
            { value: "units", label: "Units", count: productUnits.data?.length ?? 0 },
            { value: "conversions", label: "Conversions", count: conversions.data?.length ?? 0 },
          ]}
        >
          <TabPanel value="overview">
            <Card className="p-5">
              <SectionLabel>Product record</SectionLabel>
              <KeyValue
                className="mt-4"
                columns={3}
                items={[
                  { label: "Code", value: <span className="mono">{product.code}</span> },
                  { label: "Name", value: product.name },
                  { label: "Type", value: <StatusPill status={product.product_type} /> },
                  { label: "Category", value: category ? `${category.code} · ${category.name}` : "Uncategorised" },
                  { label: "Brand", value: product.brand_name || "—" },
                  { label: "Barcode", value: <span className="mono">{product.barcode || "—"}</span> },
                  { label: "External reference", value: product.external_ref || "—" },
                  { label: "Status", value: <StatusPill status={product.status} /> },
                  { label: "Variants", value: `${activeVariants.length} active of ${variants.data?.length ?? 0}` },
                ]}
              />
              {product.description ? (
                <div className="mt-5 rounded-2xl border border-[var(--line)] bg-[var(--surface)] p-4">
                  <SectionLabel>Description</SectionLabel>
                  <p className="mt-1.5 whitespace-pre-wrap text-[0.86rem] leading-relaxed text-[var(--ink-soft)]">{product.description}</p>
                </div>
              ) : null}
            </Card>
          </TabPanel>

          <TabPanel value="variants">
            <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
              <p className="max-w-xl text-[0.8rem] leading-relaxed text-[var(--muted)]">
                A variant is a unique combination of variant-defining attributes — for example <em>Basmati · Steam · 25 kg</em>. Every combination is enforced unique per product.
              </p>
              {can("mdm:product_variants.manage") && product.status === "active" ? (
                <Button size="sm" variant="primary" leftIcon={<Plus className="size-3.5" />} onClick={() => setVariantSheet({})}>
                  New variant
                </Button>
              ) : null}
            </div>
            {variants.isLoading ? (
              <div className="skeleton h-32 rounded-2xl" />
            ) : variants.error ? (
              <ProblemAlert error={variants.error} onRetry={() => void variants.refetch()} />
            ) : !variants.data?.length ? (
              <EmptyState
                compact
                icon={Shapes}
                title="No variants yet"
                description="Define variant attributes in the catalogue first, then combine them here. A product without variants is still usable on documents."
              />
            ) : (
              <div className="space-y-2.5">
                {variants.data.map((variant) => (
                  <div
                    key={variant.id}
                    className={`flex flex-wrap items-start justify-between gap-3 rounded-2xl border p-4 ${
                      variant.is_active ? "border-[var(--line)] bg-[var(--surface)]" : "border-dashed border-[var(--line)] opacity-60"
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="text-[0.88rem] font-semibold text-[var(--ink)]">
                        {variant.name || variant.code}
                        <span className="mono ml-2 text-[0.72rem] font-normal text-[var(--muted)]">{variant.code}</span>
                        {!variant.is_active ? <span className="ml-2 text-[0.68rem] text-[var(--muted)]">Inactive</span> : null}
                      </p>
                      <p className="mono mt-1.5 break-all text-[0.72rem] leading-relaxed text-[var(--muted)]">{variant.combination_key}</p>
                    </div>
                    {can("mdm:product_variants.manage") ? (
                      <div className="flex flex-wrap gap-1">
                        {variant.is_active ? (
                          <Button size="sm" variant="ghost" onClick={() => setVariantSheet({ variantId: variant.id })}>
                            Edit
                          </Button>
                        ) : null}
                        <Button size="sm" variant="ghost" onClick={() => setVariantToggle(variant)}>
                          {variant.is_active ? "Deactivate" : "Activate"}
                        </Button>
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </TabPanel>

          <TabPanel value="units">
            <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
              <p className="max-w-xl text-[0.8rem] leading-relaxed text-[var(--muted)]">
                Assign the units this product can be stocked, weighed or priced in. Exactly one active unit serves as the base unit.
              </p>
              {can("mdm:product_units.manage") && product.status === "active" ? (
                <Button size="sm" variant="primary" leftIcon={<Plus className="size-3.5" />} onClick={() => setAssignOpen(true)}>
                  Assign unit
                </Button>
              ) : null}
            </div>
            {productUnits.isLoading ? (
              <div className="skeleton h-32 rounded-2xl" />
            ) : productUnits.error ? (
              <ProblemAlert error={productUnits.error} onRetry={() => void productUnits.refetch()} />
            ) : !productUnits.data?.length ? (
              <EmptyState compact icon={Ruler} title="No units assigned" description="Assign at least one unit and mark it as base before using this product in procurement documents." />
            ) : (
              <div className="space-y-2.5">
                {productUnits.data.map((assignment) => (
                  <div
                    key={assignment.id}
                    className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-4 ${
                      assignment.is_active ? "border-[var(--line)] bg-[var(--surface)]" : "border-dashed border-[var(--line)] opacity-60"
                    }`}
                  >
                    <div>
                      <p className="flex flex-wrap items-center gap-2 text-[0.88rem] font-semibold text-[var(--ink)]">
                        <span className="mono">{assignment.unit_code}</span> {assignment.unit_name}
                        {assignment.is_base ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-[var(--primary)] px-2 py-0.5 text-[0.62rem] font-bold uppercase tracking-wide text-[var(--primary-ink)]">
                            <Star className="size-2.5" /> Base
                          </span>
                        ) : null}
                        {!assignment.is_active ? <span className="text-[0.68rem] font-normal text-[var(--muted)]">Inactive</span> : null}
                      </p>
                      <p className="mt-1 text-[0.74rem] text-[var(--muted)]">
                        {assignment.dimension_code} · 1 {assignment.unit_code} = {fmtDecimal(assignment.factor_to_canonical, 6)} canonical units
                      </p>
                    </div>
                    {can("mdm:product_units.manage") ? (
                      <div className="flex flex-wrap gap-1">
                        {assignment.is_active && !assignment.is_base ? (
                          <Button size="sm" variant="ghost" onClick={() => void setBase(assignment)}>
                            Set as base
                          </Button>
                        ) : null}
                        <Button size="sm" variant="ghost" onClick={() => setUnitToggle(assignment)}>
                          {assignment.is_active ? "Unassign" : "Reactivate"}
                        </Button>
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </TabPanel>

          <TabPanel value="conversions">
            <div className="mb-3 flex flex-wrap items-start justify-between gap-3">
              <p className="max-w-xl text-[0.8rem] leading-relaxed text-[var(--muted)]">
                Product-specific conversion factors override the cross-dimension rules and are used by quality evaluation and commercial reconciliation.
              </p>
              {can("mdm:product_conversions.manage") && product.status === "active" ? (
                <Button size="sm" variant="primary" leftIcon={<Plus className="size-3.5" />} onClick={() => setConversionOpen(true)}>
                  New conversion
                </Button>
              ) : null}
            </div>
            {conversions.isLoading ? (
              <div className="skeleton h-32 rounded-2xl" />
            ) : conversions.error ? (
              <ProblemAlert error={conversions.error} onRetry={() => void conversions.refetch()} />
            ) : !conversions.data?.length ? (
              <EmptyState
                compact
                icon={ArrowLeftRight}
                title="No custom conversions"
                description="Standard same-dimension unit maths applies automatically. Add a product conversion when units cross dimensions (e.g. bags to kg)."
              />
            ) : (
              <div className="space-y-2.5">
                {conversions.data.map((conv) => (
                  <div
                    key={conv.id}
                    className={`flex flex-wrap items-center justify-between gap-3 rounded-2xl border p-4 ${
                      conv.is_active ? "border-[var(--line)] bg-[var(--surface)]" : "border-dashed border-[var(--line)] opacity-60"
                    }`}
                  >
                    <div>
                      <p className="text-[0.9rem] font-semibold text-[var(--ink)]">
                        <span className="mono">{fmtDecimal(conv.factor, 6)}</span> {conv.to_unit_code} per 1 <span className="mono">{conv.from_unit_code}</span>
                      </p>
                      <p className="mt-0.5 text-[0.74rem] text-[var(--muted)]">
                        {conv.from_unit_code} → {conv.to_unit_code} · updated {fmtDateTime(conv.updated_at)}
                        {!conv.is_active ? " · inactive" : ""}
                      </p>
                    </div>
                    {can("mdm:product_conversions.manage") ? (
                      <Button size="sm" variant="ghost" onClick={() => setConversionToggle(conv)}>
                        {conv.is_active ? "Deactivate" : "Activate"}
                      </Button>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </TabPanel>
        </Tabs>
      </div>

      {editOpen ? (
        <ProductEditSheet
          product={product}
          onClose={() => setEditOpen(false)}
          onSaved={() => {
            setEditOpen(false);
            refresh();
          }}
        />
      ) : null}

      {variantSheet ? (
        <VariantSheet
          productId={productId}
          variantId={variantSheet.variantId}
          onClose={() => setVariantSheet(null)}
          onSaved={() => {
            setVariantSheet(null);
            void queryClient.invalidateQueries({ queryKey: ["product-variants", productId] });
          }}
        />
      ) : null}

      {assignOpen ? (
        <AssignUnitSheet
          productId={productId}
          assignedUnitIds={activeUnits.map((u) => u.unit_id)}
          units={lookups.units}
          onClose={() => setAssignOpen(false)}
          onSaved={() => {
            setAssignOpen(false);
            void queryClient.invalidateQueries({ queryKey: ["product-units", productId] });
          }}
        />
      ) : null}

      {conversionOpen ? (
        <ConversionSheet
          productId={productId}
          productUnits={productUnits.data ?? []}
          allUnits={lookups.units}
          onClose={() => setConversionOpen(false)}
          onSaved={() => {
            setConversionOpen(false);
            void queryClient.invalidateQueries({ queryKey: ["product-conversions", productId] });
          }}
        />
      ) : null}

      <ActionDialog
        open={!!variantToggle}
        onOpenChange={(next) => !next && setVariantToggle(null)}
        title={variantToggle?.is_active ? "Deactivate variant?" : "Activate variant?"}
        description={
          variantToggle?.is_active
            ? "Inactive variants cannot be chosen on new documents but remain on historical records."
            : "The variant becomes selectable on new documents again."
        }
        confirmLabel={variantToggle?.is_active ? "Deactivate" : "Activate"}
        tone={variantToggle?.is_active ? "danger" : "primary"}
        onConfirm={toggleVariant}
      />
      <ActionDialog
        open={!!unitToggle}
        onOpenChange={(next) => !next && setUnitToggle(null)}
        title={unitToggle?.is_active ? `Unassign ${unitToggle?.unit_code}?` : `Reactivate ${unitToggle?.unit_code}?`}
        description={
          unitToggle?.is_active
            ? "The unit stops being available for this product. If it is the base unit, assign another base unit first."
            : "The unit becomes available for this product again."
        }
        confirmLabel={unitToggle?.is_active ? "Unassign unit" : "Reactivate"}
        tone={unitToggle?.is_active ? "danger" : "primary"}
        onConfirm={toggleUnit}
      />
      <ActionDialog
        open={!!conversionToggle}
        onOpenChange={(next) => !next && setConversionToggle(null)}
        title={conversionToggle?.is_active ? "Deactivate conversion?" : "Activate conversion?"}
        description={
          conversionToggle?.is_active
            ? "The conversion no longer applies to new calculations. Historical calculations keep their snapshot."
            : "The conversion applies to new calculations again."
        }
        confirmLabel={conversionToggle?.is_active ? "Deactivate" : "Activate"}
        tone={conversionToggle?.is_active ? "danger" : "primary"}
        onConfirm={toggleConversion}
      />
      <ActionDialog
        open={!!confirm}
        onOpenChange={(next) => !next && setConfirm(null)}
        title={confirm === "deactivate" ? `Deactivate ${product.name}?` : `Activate ${product.name}?`}
        description={
          confirm === "deactivate"
            ? "Inactive products cannot be selected on new contracts, purchase orders, specifications or receiving documents. Existing records are untouched."
            : "The product becomes selectable on new documents again."
        }
        confirmLabel={confirm === "deactivate" ? "Deactivate product" : "Activate product"}
        tone={confirm === "deactivate" ? "danger" : "primary"}
        onConfirm={toggleProduct}
      />
    </Sheet>
  );
}

function ProductEditSheet({ product, onClose, onSaved }: { product: any; onClose: () => void; onSaved: () => void }) {
  const lookups = useLookups();
  const [name, setName] = useState(product.name);
  const [description, setDescription] = useState(product.description ?? "");
  const [categoryId, setCategoryId] = useState(product.category_id ?? "");
  const [brandName, setBrandName] = useState(product.brand_name ?? "");
  const [barcode, setBarcode] = useState(product.barcode ?? "");
  const [externalRef, setExternalRef] = useState(product.external_ref ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const categories = useQuery({
    queryKey: ["product-categories", "active"],
    queryFn: () => api.get<any[]>("/mdm/product-categories", { query: { status: "active", limit: 200 } }),
  });

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.patch(`/mdm/products/${product.id}`, {
        body: {
          name: name.trim(),
          description: description || null,
          category_id: categoryId || null,
          brand_name: brandName || null,
          barcode: barcode || null,
          external_ref: externalRef || null,
        },
      });
      toast.success("Product updated");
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
      title={`Edit ${product.code}`}
      description="Product type and code are immutable once created."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!name.trim()} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Save changes
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="Product name" required>
            <Input value={name} onChange={(event) => setName(event.target.value)} />
          </Field>
          <Field label="Category">
            <Select value={categoryId} onChange={(event) => setCategoryId(event.target.value)}>
              <option value="">Uncategorised</option>
              {categories.data?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.code} · {c.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Brand name">
            <Input value={brandName} onChange={(event) => setBrandName(event.target.value)} />
          </Field>
          <Field label="Barcode">
            <Input value={barcode} onChange={(event) => setBarcode(event.target.value)} className="mono" />
          </Field>
          <Field label="External reference" className="sm:col-span-2">
            <Input value={externalRef} onChange={(event) => setExternalRef(event.target.value)} />
          </Field>
        </FormGrid>
        <Field label="Description">
          <Textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} />
        </Field>
        <p className="text-[0.74rem] text-[var(--muted)]">Branch: — · Org units available: {lookups.units.length}</p>
      </div>
    </Sheet>
  );
}

function VariantSheet({
  productId,
  variantId,
  onClose,
  onSaved,
}: {
  productId: string;
  variantId?: string;
  onClose: () => void;
  onSaved: () => void;
}) {
  const attributes = useQuery({
    queryKey: ["product-attributes", "active"],
    queryFn: () => api.get<any[]>("/mdm/product-attributes", { query: { is_active: true, limit: 200 } }),
  });
  const existing = useQuery({
    queryKey: ["product-variant", productId, variantId],
    queryFn: () => api.get<any>(`/mdm/products/${productId}/variants/${variantId}`),
    enabled: !!variantId,
  });
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [hydrated, setHydrated] = useState(!variantId);

  useEffect(() => {
    if (existing.data && !hydrated) {
      const variant = existing.data.variant;
      setCode(variant.code ?? "");
      setName(variant.name ?? "");
      const next: Record<string, string> = {};
      for (const attr of existing.data.attributes ?? []) {
        if (attr.value_type === "boolean") next[attr.attribute_id] = String(attr.value_boolean);
        else if (attr.value_type === "integer") next[attr.attribute_id] = attr.value_integer !== null ? String(attr.value_integer) : "";
        else if (attr.value_type === "decimal") next[attr.attribute_id] = attr.value_decimal ?? "";
        else if (attr.value_type === "enum") next[attr.attribute_id] = attr.value_enum ?? "";
        else next[attr.attribute_id] = attr.value_text ?? "";
      }
      setValues(next);
      setHydrated(true);
    }
  }, [existing.data, hydrated]);

  const defs = (attributes.data ?? []).filter((a) => a.is_variant_defining || (existing.data?.attributes ?? []).some((x: any) => x.attribute_id === a.id));

  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      const payload = defs
        .filter((attr) => values[attr.id] !== undefined && values[attr.id] !== "")
        .map((attr) => {
          const raw = values[attr.id];
          let value: unknown = raw;
          if (attr.value_type === "boolean") value = raw === "true";
          else if (attr.value_type === "integer") value = Number.parseInt(raw, 10);
          return { attribute_id: attr.id, value };
        });
      if (payload.length === 0) throw new Error("Enter a value for at least one attribute.");
      const body = { code: code.trim(), name: name.trim() || null, attributes: payload };
      if (variantId) {
        await api.patch(`/mdm/products/${productId}/variants/${variantId}`, { body });
        toast.success("Variant updated");
      } else {
        await api.post(`/mdm/products/${productId}/variants`, { body });
        toast.success("Variant created");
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
      title={variantId ? "Edit variant" : "New variant"}
      description="Choose one value per attribute that defines this variant. Every attribute used creates a unique combination key."
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!code.trim() || !hydrated} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            {variantId ? "Save variant" : "Create variant"}
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {existing.error ? <ProblemAlert error={existing.error} /> : null}
        <FormGrid cols={2}>
          <Field label="Variant code" required>
            <Input value={code} onChange={(event) => setCode(event.target.value.toUpperCase())} className="mono" placeholder="e.g. BAS-STEAM-25" />
          </Field>
          <Field label="Variant name">
            <Input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Steam Basmati 25kg" />
          </Field>
        </FormGrid>
        <FormSection title="Attribute values" description="Only attributes marked as variant-defining are offered for new variants.">
          {attributes.isLoading ? (
            <div className="skeleton h-24 rounded-2xl" />
          ) : defs.length === 0 ? (
            <InlineNote tone="amber">
              No variant-defining attributes exist yet. Create one in <span className="font-semibold">Catalogue → Attributes</span> first.
            </InlineNote>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {defs.map((attr) => {
                const raw = values[attr.id] ?? "";
                return (
                  <Field key={attr.id} label={`${attr.name} (${attr.code})`} hint={`${attr.value_type} attribute`}>
                    {attr.value_type === "enum" ? (
                      <Select value={raw} onChange={(event) => setValues((prev) => ({ ...prev, [attr.id]: event.target.value }))}>
                        <option value="">Not set</option>
                        {(attr.options ?? []).map((opt: any) => (
                          <option key={opt.code} value={opt.code}>
                            {opt.label || opt.code}
                          </option>
                        ))}
                      </Select>
                    ) : attr.value_type === "boolean" ? (
                      <Select value={raw} onChange={(event) => setValues((prev) => ({ ...prev, [attr.id]: event.target.value }))}>
                        <option value="">Not set</option>
                        <option value="true">Yes</option>
                        <option value="false">No</option>
                      </Select>
                    ) : (
                      <Input
                        type={attr.value_type === "text" ? "text" : "number"}
                        step={attr.value_type === "decimal" ? "any" : undefined}
                        value={raw}
                        onChange={(event) => setValues((prev) => ({ ...prev, [attr.id]: event.target.value }))}
                        placeholder={attr.value_type === "text" ? "Text value" : `e.g. ${attr.min_value ?? 0}`}
                      />
                    )}
                  </Field>
                );
              })}
            </div>
          )}
        </FormSection>
      </div>
    </Sheet>
  );
}

function AssignUnitSheet({
  productId,
  assignedUnitIds,
  units,
  onClose,
  onSaved,
}: {
  productId: string;
  assignedUnitIds: string[];
  units: any[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const available = units.filter((u) => !assignedUnitIds.includes(u.id));
  const [unitId, setUnitId] = useState(available[0]?.id ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/mdm/products/${productId}/units`, { body: { unit_id: unitId } });
      toast.success("Unit assigned to product");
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
      title="Assign unit of measure"
      description="The first unit assigned to a product becomes its base unit automatically."
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!unitId} onClick={() => void submit()}>
            Assign unit
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {available.length === 0 ? (
          <InlineNote tone="amber">
            All active units are already assigned. Create or reactivate a unit in <span className="font-semibold">Units &amp; measures</span>.
          </InlineNote>
        ) : (
          <Field label="Unit" required>
            <Select value={unitId} onChange={(event) => setUnitId(event.target.value)}>
              {available.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.code} · {u.name} ({u.dimension_code})
                </option>
              ))}
            </Select>
          </Field>
        )}
      </div>
    </Sheet>
  );
}

function ConversionSheet({
  productId,
  productUnits,
  allUnits,
  onClose,
  onSaved,
}: {
  productId: string;
  productUnits: any[];
  allUnits: any[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const active = productUnits.filter((u) => u.is_active);
  const source = active.length > 0 ? active.map((u) => ({ id: u.unit_id, code: u.unit_code, name: u.unit_name })) : allUnits.map((u) => ({ id: u.id, code: u.code, name: u.name }));
  const [fromId, setFromId] = useState(source[0]?.id ?? "");
  const [toId, setToId] = useState(source[1]?.id ?? "");
  const [factor, setFactor] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const submit = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.post(`/mdm/products/${productId}/conversions`, {
        body: { from_unit_id: fromId, to_unit_id: toId, factor },
      });
      toast.success("Product conversion added");
      onSaved();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  const from = source.find((u) => u.id === fromId);
  const to = source.find((u) => u.id === toId);
  return (
    <Sheet
      open
      onOpenChange={(next) => !next && onClose()}
      title="Add product conversion"
      description="States how many target units equal one source unit for this product only."
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" loading={busy} disabled={!fromId || !toId || fromId === toId || !factor.trim()} leftIcon={<Save className="size-4" />} onClick={() => void submit()}>
            Add conversion
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        <FormGrid cols={2}>
          <Field label="From unit" required>
            <Select value={fromId} onChange={(event) => setFromId(event.target.value)}>
              {source.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.code} · {u.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="To unit" required>
            <Select value={toId} onChange={(event) => setToId(event.target.value)}>
              {source.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.code} · {u.name}
                </option>
              ))}
            </Select>
          </Field>
        </FormGrid>
        <Field label="Factor" required hint={`How many ${to?.code ?? "target units"} equal one ${from?.code ?? "source unit"}?`}>
          <Input type="number" step="any" min="0" value={factor} onChange={(event) => setFactor(event.target.value)} className="mono" placeholder="e.g. 50" />
        </Field>
        {fromId === toId && fromId ? <InlineNote tone="amber">Source and target units must differ.</InlineNote> : null}
        {active.length === 0 ? (
          <InlineNote tone="amber">This product has no assigned units yet. Assign units first so the conversion is available where it matters.</InlineNote>
        ) : null}
      </div>
    </Sheet>
  );
}
