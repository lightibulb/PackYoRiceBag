import * as TabsPrimitive from "@radix-ui/react-tabs";
import { motion } from "motion/react";
import { ChevronLeft, type LucideIcon } from "lucide-react";
import {
  useRef,
  type HTMLAttributes,
  type MouseEvent,
  type ReactNode,
} from "react";
import { Link } from "react-router-dom";

import { cn } from "@/lib/cn";

export function PageHeader({
  title,
  eyebrow,
  description,
  actions,
  backTo,
  backLabel,
  icon: Icon,
  className,
}: {
  title: ReactNode;
  eyebrow?: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  backTo?: string;
  backLabel?: string;
  icon?: LucideIcon;
  className?: string;
}) {
  return (
    <header className={cn("mb-5 sm:mb-6", className)}>
      {backTo ? (
        <Link
          to={backTo}
          className="mb-3 inline-flex items-center gap-1 text-[0.78rem] font-semibold text-[var(--muted)] transition-colors hover:text-[var(--primary)]"
        >
          <ChevronLeft className="size-3.5" />
          {backLabel ?? "Back"}
        </Link>
      ) : null}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="flex min-w-0 items-start gap-3.5">
          {Icon ? (
            <div className="mt-0.5 hidden size-11 shrink-0 items-center justify-center rounded-2xl border border-[var(--line)] bg-[var(--panel)] text-[var(--primary)] shadow-[var(--shadow-soft)] sm:flex">
              <Icon className="size-5" />
            </div>
          ) : null}
          <div className="min-w-0">
            {eyebrow ? (
              <p className="mb-1 text-[0.68rem] font-bold uppercase tracking-[0.18em] text-[var(--primary)]">
                {eyebrow}
              </p>
            ) : null}
            <h1 className="font-display text-[1.7rem] font-semibold leading-[1.12] text-[var(--ink)] sm:text-[2.05rem]">
              {title}
            </h1>
            {description ? (
              <p className="mt-1.5 max-w-2xl text-[0.86rem] leading-relaxed text-[var(--muted)]">{description}</p>
            ) : null}
          </div>
        </div>
        {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
      </div>
    </header>
  );
}

export function SpotlightCard({
  children,
  className,
  ...rest
}: HTMLAttributes<HTMLDivElement>) {
  const ref = useRef<HTMLDivElement>(null);
  const onPointerMove = (event: MouseEvent<HTMLDivElement>) => {
    const el = ref.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    el.style.setProperty("--spot-x", `${event.clientX - rect.left}px`);
    el.style.setProperty("--spot-y", `${event.clientY - rect.top}px`);
  };
  return (
    <div
      ref={ref}
      onMouseMove={onPointerMove}
      className={cn("panel spotlight", className)}
      {...rest}
    >
      <div className="relative z-[1]">{children}</div>
    </div>
  );
}

export function Card({
  children,
  className,
  ...rest
}: HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn("panel", className)} {...rest}>
      {children}
    </div>
  );
}

export function CardHeader({
  title,
  description,
  actions,
  className,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-3 border-b border-[var(--line)] px-5 py-4", className)}>
      <div className="min-w-0">
        <h2 className="font-display-clean text-[1.08rem] font-semibold leading-tight text-[var(--ink)]">{title}</h2>
        {description ? <p className="mt-1 text-[0.8rem] leading-relaxed text-[var(--muted)]">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function SectionLabel({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <p className={cn("text-[0.66rem] font-bold uppercase tracking-[0.16em] text-[var(--muted)]", className)}>
      {children}
    </p>
  );
}

export function Tabs({
  value,
  onValueChange,
  tabs,
  children,
  className,
  listClassName,
}: {
  value: string;
  onValueChange: (value: string) => void;
  tabs: Array<{ value: string; label: ReactNode; icon?: LucideIcon; count?: number }>;
  children?: ReactNode;
  className?: string;
  listClassName?: string;
}) {
  return (
    <TabsPrimitive.Root value={value} onValueChange={onValueChange} className={cn("min-w-0", className)}>
      <TabsPrimitive.List
        className={cn(
          "mb-4 flex w-full items-center gap-1 overflow-x-auto rounded-2xl border border-[var(--line)] bg-[var(--panel)]/80 p-1 backdrop-blur-sm",
          listClassName,
        )}
      >
        {tabs.map((tab) => {
          const Icon = tab.icon;
          const active = value === tab.value;
          return (
            <TabsPrimitive.Trigger
              key={tab.value}
              value={tab.value}
              className={cn(
                "relative inline-flex shrink-0 items-center gap-1.5 rounded-xl px-3 py-2 text-[0.82rem] font-semibold transition-colors duration-200",
                active
                  ? "text-[var(--primary-ink)]"
                  : "text-[var(--muted)] hover:bg-[color-mix(in_srgb,var(--ink)_6%,transparent)] hover:text-[var(--ink)]",
              )}
            >
              {active ? (
                <motion.span
                  layoutId="tab-active-pill"
                  className="absolute inset-0 rounded-xl bg-[var(--primary)] shadow-[0_8px_18px_-10px_color-mix(in_srgb,var(--primary)_80%,transparent)]"
                  transition={{ type: "spring", stiffness: 520, damping: 38 }}
                />
              ) : null}
              <span className="relative z-[1] inline-flex items-center gap-1.5">
                {Icon ? <Icon className="size-3.5" /> : null}
                {tab.label}
                {typeof tab.count === "number" ? (
                  <span
                    className={cn(
                      "ml-0.5 rounded-full px-1.5 py-0.5 text-[0.66rem] leading-none",
                      active
                        ? "bg-[color-mix(in_srgb,var(--primary-ink)_22%,transparent)] text-[var(--primary-ink)]"
                        : "bg-[color-mix(in_srgb,var(--ink)_8%,transparent)] text-[var(--muted)]",
                    )}
                  >
                    {tab.count}
                  </span>
                ) : null}
              </span>
            </TabsPrimitive.Trigger>
          );
        })}
      </TabsPrimitive.List>
      {children}
    </TabsPrimitive.Root>
  );
}

export function TabPanel({
  value,
  children,
  className,
}: {
  value: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <TabsPrimitive.Content value={value} className={cn("min-w-0 outline-none", className)}>
      {children}
    </TabsPrimitive.Content>
  );
}

export function KeyValue({
  items,
  columns = 2,
  className,
}: {
  items: Array<{ label: ReactNode; value: ReactNode; hint?: ReactNode }>;
  columns?: 1 | 2 | 3 | 4;
  className?: string;
}) {
  const cols = {
    1: "grid-cols-1",
    2: "grid-cols-1 sm:grid-cols-2",
    3: "grid-cols-1 sm:grid-cols-2 lg:grid-cols-3",
    4: "grid-cols-2 lg:grid-cols-4",
  }[columns];
  return (
    <dl className={cn("grid gap-x-5 gap-y-3.5", cols, className)}>
      {items.map((item, index) => (
        <div key={index} className="min-w-0">
          <dt className="text-[0.68rem] font-bold uppercase tracking-[0.12em] text-[var(--muted)]">{item.label}</dt>
          <dd className="mt-1 break-words text-[0.87rem] font-medium leading-snug text-[var(--ink)]">
            {item.value}
            {item.hint ? <span className="mt-0.5 block text-[0.74rem] font-normal text-[var(--muted)]">{item.hint}</span> : null}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function NoticeDot({ tone = "primary" }: { tone?: "primary" | "pine" | "amber" | "info" }) {
  const color = {
    primary: "var(--primary)",
    pine: "var(--pine)",
    amber: "var(--amber)",
    info: "var(--info)",
  }[tone];
  return (
    <span
      className="pulse-dot inline-block size-2 shrink-0 rounded-full"
      style={{ backgroundColor: color, color }}
      aria-hidden
    />
  );
}
