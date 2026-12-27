import NumberFlow from "@number-flow/react";
import { motion } from "motion/react";
import { ArrowUpRight, ShieldAlert, type LucideIcon } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";
import { Link } from "react-router-dom";

import { Badge, CopyButton, StatusBadge } from "@/components/ui/Feedback";
import { Button } from "@/components/ui/Button";
import { usePermissions } from "@/app/providers";
import { cn } from "@/lib/cn";
import { fmtDecimal, fmtMoney, shortId } from "@/lib/format";
import type { Lookups } from "@/lib/hooks";
import type { Tone } from "@/lib/status";

export function AnimatedNumber({
  value,
  className,
  format,
  prefix,
  suffix,
  locales = "en-US",
}: {
  value: number;
  className?: string;
  format?: ComponentProps<typeof NumberFlow>["format"];
  prefix?: string;
  suffix?: string;
  locales?: string;
}) {
  return (
    <NumberFlow
      value={value}
      locales={locales}
      format={format}
      prefix={prefix}
      suffix={suffix}
      className={cn("tabular", className)}
    />
  );
}

export function MoneyFlow({
  value,
  currency = "PKR",
  className,
}: {
  value: number;
  currency?: string;
  className?: string;
}) {
  const safe = /^[A-Za-z]{3}$/.test(currency) ? currency.toUpperCase() : "PKR";
  return (
    <AnimatedNumber
      value={value}
      className={className}
      format={{
        style: "currency",
        currency: safe,
        currencyDisplay: "narrowSymbol",
        maximumFractionDigits: 0,
      }}
    />
  );
}

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = "primary",
  to,
  delay = 0,
  raw,
}: {
  label: string;
  value?: string | number;
  hint?: string;
  icon?: LucideIcon;
  tone?: Tone;
  to?: string;
  delay?: number;
  raw?: ReactNode;
}) {
  const TONE_BG: Record<Tone, string> = {
    neutral: "bg-[color-mix(in_srgb,var(--ink)_7%,transparent)] text-[var(--ink-soft)]",
    primary: "bg-[var(--primary-soft)] text-[var(--primary)]",
    pine: "bg-[var(--pine-soft)] text-[var(--pine)]",
    amber: "bg-[var(--amber-soft)] text-[var(--amber)]",
    plum: "bg-[var(--plum-soft)] text-[var(--plum)]",
    info: "bg-[var(--info-soft)] text-[var(--info)]",
    danger: "bg-[color-mix(in_srgb,#9b1c2c_10%,transparent)] text-[#9b1c2c] dark:text-[#ff9aa4]",
  };
  const inner = (
    <>
      <div className="flex items-start justify-between gap-3">
        <p className="text-[0.7rem] font-bold uppercase tracking-[0.14em] text-[var(--muted)]">{label}</p>
        {Icon ? (
          <span className={cn("flex size-9 shrink-0 items-center justify-center rounded-xl", TONE_BG[tone])}>
            <Icon className="size-4" />
          </span>
        ) : null}
      </div>
      <div className="mt-3 min-w-0">
        {raw ?? (
          <p className="font-display-clean tabular text-[1.65rem] font-semibold leading-none tracking-[-0.03em] text-[var(--ink)]">
            {value}
          </p>
        )}
      </div>
      {hint ? <p className="mt-2 text-[0.76rem] leading-snug text-[var(--muted)]">{hint}</p> : null}
      {to ? (
        <ArrowUpRight className="absolute right-4 bottom-4 size-4 text-[var(--muted)] opacity-0 transition-all duration-200 group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:opacity-100" />
      ) : null}
    </>
  );
  const cls = cn(
    "panel spotlight group relative block p-4 transition-all duration-300 hover:-translate-y-0.5 hover:shadow-[var(--shadow-pop)] sm:p-5",
  );
  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, delay, ease: [0.22, 1, 0.36, 1] }}
    >
      {to ? (
        <Link to={to} className={cn(cls, "link-quiet")}>
          <div className="relative z-[1]">{inner}</div>
        </Link>
      ) : (
        <div className={cls}>
          <div className="relative z-[1]">{inner}</div>
        </div>
      )}
    </motion.div>
  );
}

export function IdChip({ id, label }: { id: string | null | undefined; label?: string }) {
  if (!id) return <span className="text-[var(--muted)]">—</span>;
  const shown = label ?? shortId(id);
  return (
    <span className="group/id inline-flex items-center gap-1">
      <span className="mono rounded-md bg-[color-mix(in_srgb,var(--ink)_6%,transparent)] px-1.5 py-0.5 text-[0.72rem] text-[var(--ink-soft)]" title={id}>
        {shown}
      </span>
      <CopyButton value={id} label="" className="px-1 opacity-0 transition-opacity group-hover/id:opacity-100" />
    </span>
  );
}

export function PartyLabel({
  partyId,
  lookups,
}: {
  partyId: string | null | undefined;
  lookups: Pick<Lookups, "maps">;
}) {
  if (!partyId) return <span className="text-[var(--muted)]">—</span>;
  const party = lookups.maps.party.get(partyId);
  return (
    <span className="font-medium" title={partyId}>
      {party?.display_name ?? shortId(partyId)}
    </span>
  );
}

export function ProductLabel({
  productId,
  lookups,
}: {
  productId: string | null | undefined;
  lookups: Pick<Lookups, "maps">;
}) {
  if (!productId) return <span className="text-[var(--muted)]">—</span>;
  const product = lookups.maps.product.get(productId);
  return (
    <span className="inline-flex min-w-0 flex-col leading-tight" title={productId}>
      <span className="truncate font-medium">{product?.name ?? shortId(productId)}</span>
      {product ? <span className="mono text-[0.68rem] text-[var(--muted)]">{product.code}</span> : null}
    </span>
  );
}

export function BranchLabel({
  branchId,
  lookups,
}: {
  branchId: string | null | undefined;
  lookups: Pick<Lookups, "maps">;
}) {
  if (!branchId) return <span className="text-[var(--muted)]">—</span>;
  const branch = lookups.maps.branch.get(branchId);
  return <span>{branch ? `${branch.code} · ${branch.name}` : shortId(branchId)}</span>;
}

export function UnitLabel({
  unitId,
  lookups,
}: {
  unitId: string | null | undefined;
  lookups: Pick<Lookups, "maps">;
}) {
  if (!unitId) return <>—</>;
  const unit = lookups.maps.unit.get(unitId);
  return <span className="mono text-[0.78rem]">{unit?.code ?? shortId(unitId)}</span>;
}

export function EntityOptionLabel({ name, code }: { name: string; code?: string | null }) {
  return code ? `${name} (${code})` : name;
}

export function KeyValueGrid({
  items,
  className,
}: {
  items: Array<{ label: string; value: ReactNode; mono?: boolean }>;
  className?: string;
}) {
  return (
    <dl className={cn("grid grid-cols-1 gap-x-5 gap-y-4 sm:grid-cols-2 lg:grid-cols-3", className)}>
      {items.map((item, index) => (
        <div key={index} className="min-w-0">
          <dt className="text-[0.66rem] font-bold uppercase tracking-[0.13em] text-[var(--muted)]">
            {item.label}
          </dt>
          <dd
            className={cn(
              "mt-1 break-words text-[0.86rem] font-medium leading-snug text-[var(--ink)]",
              item.mono && "mono text-[0.8rem]",
            )}
          >
            {item.value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function Guard({
  permission,
  children,
  fallback,
}: {
  permission?: string | string[];
  children: ReactNode;
  fallback?: ReactNode;
}) {
  const { can } = usePermissions();
  if (!can(permission)) return <>{fallback ?? null}</>;
  return <>{children}</>;
}

export function PermissionDenied({ permission }: { permission?: string }) {
  return (
    <div className="panel flex flex-col items-center gap-3 px-6 py-14 text-center">
      <div className="flex size-12 items-center justify-center rounded-2xl bg-[var(--primary-soft)] text-[var(--primary)]">
        <ShieldAlert className="size-5" />
      </div>
      <div className="max-w-md space-y-1">
        <p className="font-display text-lg font-semibold text-[var(--ink)]">Restricted workspace</p>
        <p className="text-sm leading-relaxed text-[var(--muted)]">
          Your role does not include {permission ? <code className="mono text-xs">{permission}</code> : "this capability"}.
          Ask an organization administrator to grant access.
        </p>
      </div>
    </div>
  );
}

export function StatusPill({ status }: { status: string | null | undefined }) {
  return <StatusBadge status={status} />;
}

export function MiniPill({
  children,
  tone = "neutral",
  className,
}: {
  children: ReactNode;
  tone?: Tone;
  className?: string;
}) {
  return (
    <Badge tone={tone} className={className}>
      {children}
    </Badge>
  );
}

export function MoneyText({
  value,
  currency = "PKR",
  className,
  bold,
}: {
  value: string | number | null | undefined;
  currency?: string | null;
  className?: string;
  bold?: boolean;
}) {
  return (
    <span className={cn("tabular whitespace-nowrap", bold && "font-semibold", className)}>
      {fmtMoney(value, currency ?? "PKR")}
    </span>
  );
}

export function QtyText({
  value,
  unit,
  bold,
  className,
}: {
  value: string | number | null | undefined;
  unit?: string | null;
  bold?: boolean;
  className?: string;
}) {
  return (
    <span className={cn("tabular whitespace-nowrap", bold && "font-semibold", className)}>
      {fmtDecimal(value, 3)}
      {unit ? <span className="ml-1 text-[0.72rem] font-semibold text-[var(--muted)]">{unit}</span> : null}
    </span>
  );
}

export function EnterpriseBackdrop() {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
      <div className="absolute -left-24 top-[-10%] size-[28rem] rounded-full bg-[color-mix(in_srgb,var(--primary)_18%,transparent)] blur-[110px]" />
      <div className="absolute -right-24 bottom-[-18%] size-[32rem] rounded-full bg-[color-mix(in_srgb,var(--pine)_15%,transparent)] blur-[120px]" />
      <div className="canvas-dots absolute inset-0 opacity-40 [mask-image:radial-gradient(ellipse_at_center,black,transparent_72%)]" />
    </div>
  );
}

export function RefreshAction({ onClick, loading }: { onClick: () => void; loading?: boolean }) {
  return (
    <Button size="sm" variant="secondary" onClick={onClick} loading={loading}>
      Refresh
    </Button>
  );
}
