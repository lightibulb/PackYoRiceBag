import {
  AlertTriangle,
  Check,
  Copy,
  Inbox,
  RefreshCw,
  ShieldAlert,
  WifiOff,
  type LucideIcon,
} from "lucide-react";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/Button";
import { cn } from "@/lib/cn";
import { ApiError } from "@/lib/api";
import { statusMeta, type Tone } from "@/lib/status";

const TONE_CLASSES: Record<Tone, string> = {
  neutral:
    "bg-[color-mix(in_srgb,var(--ink)_7%,transparent)] text-[var(--ink-soft)] border-[var(--line)]",
  primary:
    "bg-[var(--primary-soft)] text-[var(--primary)] border-[color-mix(in_srgb,var(--primary)_28%,transparent)]",
  pine: "bg-[var(--pine-soft)] text-[var(--pine)] border-[color-mix(in_srgb,var(--pine)_28%,transparent)]",
  amber:
    "bg-[var(--amber-soft)] text-[var(--amber)] border-[color-mix(in_srgb,var(--amber)_30%,transparent)]",
  plum: "bg-[var(--plum-soft)] text-[var(--plum)] border-[color-mix(in_srgb,var(--plum)_28%,transparent)]",
  info: "bg-[var(--info-soft)] text-[var(--info)] border-[color-mix(in_srgb,var(--info)_28%,transparent)]",
  danger:
    "bg-[color-mix(in_srgb,#9b1c2c_11%,transparent)] text-[#9b1c2c] border-[color-mix(in_srgb,#9b1c2c_28%,transparent)] dark:bg-[color-mix(in_srgb,#ff8b96_14%,transparent)] dark:text-[#ff9aa4]",
};

export function Badge({
  children,
  tone = "neutral",
  dot = false,
  className,
  pulse = false,
}: {
  children: ReactNode;
  tone?: Tone;
  dot?: boolean;
  className?: string;
  pulse?: boolean;
}) {
  return (
    <span
      className={cn(
        "inline-flex max-w-full items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-[0.7rem] font-semibold leading-5 tracking-[0.01em]",
        TONE_CLASSES[tone],
        className,
      )}
    >
      {dot ? (
        <span
          className={cn(
            "size-1.5 shrink-0 rounded-full bg-current",
            pulse && "pulse-dot",
          )}
        />
      ) : null}
      <span className="truncate">{children}</span>
    </span>
  );
}

export function StatusBadge({
  status,
  className,
  pulse,
}: {
  status: string | null | undefined;
  className?: string;
  pulse?: boolean;
}) {
  const meta = statusMeta(status);
  return (
    <Badge tone={meta.tone} dot pulse={pulse} className={className}>
      {meta.label}
    </Badge>
  );
}

export function Mono({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span className={cn("mono text-[0.78rem] text-[var(--ink-soft)]", className)}>{children}</span>
  );
}

export function ProblemAlert({
  error,
  onRetry,
  className,
}: {
  error: unknown;
  onRetry?: () => void;
  className?: string;
}) {
  const apiError = error instanceof ApiError ? error : null;
  const forbidden = apiError?.status === 403;
  const offline = apiError?.status === 0;
  const Icon: LucideIcon = forbidden ? ShieldAlert : offline ? WifiOff : AlertTriangle;
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col gap-3 rounded-2xl border border-[color-mix(in_srgb,var(--primary)_30%,var(--line))] bg-[var(--panel)] p-4 sm:flex-row sm:items-start",
        className,
      )}
    >
      <div className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-[var(--primary-soft)] text-[var(--primary)]">
        <Icon className="size-4.5" />
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-[0.9rem] font-semibold text-[var(--ink)]">
          {forbidden
            ? "You do not have access to this view"
            : offline
              ? "Backend unreachable"
              : apiError?.title || "Something went wrong"}
        </p>
        <p className="mt-1 text-[0.82rem] leading-relaxed text-[var(--muted)]">
          {forbidden
            ? apiError?.detail ||
              "Your role does not include the capability required for this action. Ask an organization administrator for access."
            : apiError?.detail ||
              (error instanceof Error ? error.message : "An unexpected error occurred.")}
        </p>
        {apiError?.code ? (
          <p className="mono mt-2 text-[0.7rem] text-[var(--muted)]">
            {apiError.code}
            {apiError.requestId ? ` · ref ${apiError.requestId}` : ""}
          </p>
        ) : null}
        {apiError && apiError.errors.length > 0 ? (
          <ul className="mt-2 space-y-1 text-[0.78rem] text-[var(--ink-soft)]">
            {apiError.errors.slice(0, 6).map((item, index) => (
              <li key={index}>
                {item.loc?.filter((p) => p !== "body").join(".")} — {item.msg}
              </li>
            ))}
          </ul>
        ) : null}
      </div>
      {onRetry ? (
        <Button size="sm" variant="secondary" leftIcon={<RefreshCw className="size-3.5" />} onClick={onRetry}>
          Retry
        </Button>
      ) : null}
    </div>
  );
}

export function InlineNote({
  children,
  tone = "neutral",
  icon,
  className,
}: {
  children: ReactNode;
  tone?: "neutral" | "primary" | "pine" | "amber";
  icon?: ReactNode;
  className?: string;
}) {
  const cls = {
    neutral: "border-[var(--line)] bg-[var(--surface)] text-[var(--ink-soft)]",
    primary: "border-[color-mix(in_srgb,var(--primary)_25%,transparent)] bg-[var(--primary-soft)] text-[var(--ink)]",
    pine: "border-[color-mix(in_srgb,var(--pine)_25%,transparent)] bg-[var(--pine-soft)] text-[var(--ink)]",
    amber: "border-[color-mix(in_srgb,var(--amber)_28%,transparent)] bg-[var(--amber-soft)] text-[var(--ink)]",
  }[tone];
  return (
    <div className={cn("flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-[0.8rem] leading-relaxed", cls, className)}>
      {icon ? <span className="mt-0.5 shrink-0">{icon}</span> : null}
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export function EmptyState({
  icon: Icon = Inbox,
  title,
  description,
  action,
  className,
  compact = false,
}: {
  icon?: LucideIcon;
  title: string;
  description?: string;
  action?: ReactNode;
  className?: string;
  compact?: boolean;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center text-center",
        compact ? "gap-2 px-4 py-8" : "gap-3 px-6 py-14",
        className,
      )}
    >
      <div className="relative">
        <div className="absolute inset-0 rounded-2xl bg-[var(--primary)]/15 blur-xl" aria-hidden />
        <div className="relative flex size-12 items-center justify-center rounded-2xl border border-[var(--line)] bg-[var(--panel-strong)] text-[var(--primary)] shadow-sm">
          <Icon className="size-5" />
        </div>
      </div>
      <div className="max-w-sm space-y-1">
        <p className="font-display text-[1.15rem] font-semibold leading-tight text-[var(--ink)]">{title}</p>
        {description ? <p className="text-[0.83rem] leading-relaxed text-[var(--muted)]">{description}</p> : null}
      </div>
      {action ? <div className="mt-1.5 flex flex-wrap justify-center gap-2">{action}</div> : null}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("skeleton h-4 w-full", className)} />;
}

export function LoadingBlock({ rows = 5, className }: { rows?: number; className?: string }) {
  return (
    <div className={cn("space-y-2.5 p-4", className)} aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="flex items-center gap-3">
          <Skeleton className="size-9 shrink-0 rounded-xl" />
          <div className="min-w-0 flex-1 space-y-1.5">
            <Skeleton className={cn("h-3.5", index % 2 ? "w-2/5" : "w-1/2")} />
            <Skeleton className="h-3 w-1/4" />
          </div>
          <Skeleton className="h-6 w-16 rounded-full" />
        </div>
      ))}
    </div>
  );
}

export function CopyButton({ value, label = "Copy", className }: { value: string; label?: string; className?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className={cn(
        "inline-flex items-center gap-1 rounded-lg px-1.5 py-1 text-[0.7rem] font-semibold text-[var(--muted)] transition-colors hover:bg-[color-mix(in_srgb,var(--ink)_7%,transparent)] hover:text-[var(--ink)]",
        className,
      )}
      onClick={async (event) => {
        event.stopPropagation();
        try {
          await navigator.clipboard.writeText(value);
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1400);
        } catch {
          /* clipboard may be blocked on http origins */
        }
      }}
      aria-label={copied ? "Copied" : label}
    >
      {copied ? <Check className="size-3.5 text-[var(--pine)]" /> : <Copy className="size-3.5" />}
      <span>{copied ? "Copied" : label}</span>
    </button>
  );
}
