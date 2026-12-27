import { Loader2 } from "lucide-react";
import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";

import { cn } from "@/lib/cn";

export type ButtonVariant = "primary" | "secondary" | "outline" | "ghost" | "danger" | "subtle";
export type ButtonSize = "sm" | "md" | "lg" | "icon" | "icon-sm";

const VARIANTS: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--primary)] text-[var(--primary-ink)] shadow-[0_12px_26px_-14px_color-mix(in_srgb,var(--primary)_80%,transparent)] hover:bg-[var(--primary-hover)] hover:shadow-[0_16px_30px_-14px_color-mix(in_srgb,var(--primary)_80%,transparent)]",
  secondary:
    "border border-[var(--line-strong)] bg-[var(--panel-strong)] text-[var(--ink)] shadow-[0_1px_0_rgba(0,0,0,0.03)] hover:border-[color-mix(in_srgb,var(--ink)_32%,var(--line-strong))] hover:bg-[var(--paper)]",
  outline:
    "border border-[color-mix(in_srgb,var(--primary)_42%,transparent)] bg-transparent text-[var(--primary)] hover:bg-[var(--primary-soft)]",
  ghost: "bg-transparent text-[var(--ink-soft)] hover:bg-[color-mix(in_srgb,var(--ink)_7%,transparent)] hover:text-[var(--ink)]",
  danger:
    "bg-[#9b1c2c] text-white shadow-[0_12px_24px_-14px_rgba(155,28,44,0.7)] hover:bg-[#7f1624] dark:bg-[#ff8b96] dark:text-[#2a0a0f] dark:hover:bg-[#ffa3ac]",
  subtle:
    "bg-[color-mix(in_srgb,var(--ink)_6%,transparent)] text-[var(--ink-soft)] hover:bg-[color-mix(in_srgb,var(--ink)_11%,transparent)] hover:text-[var(--ink)]",
};

const SIZES: Record<ButtonSize, string> = {
  sm: "h-8 gap-1.5 rounded-[0.65rem] px-3 text-[0.8rem]",
  md: "h-10 gap-2 rounded-[0.75rem] px-4 text-[0.875rem]",
  lg: "h-12 gap-2.5 rounded-[0.85rem] px-5 text-[0.95rem]",
  icon: "h-10 w-10 rounded-[0.75rem]",
  "icon-sm": "h-8 w-8 rounded-[0.65rem]",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  leftIcon?: ReactNode;
  rightIcon?: ReactNode;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    className,
    variant = "secondary",
    size = "md",
    loading = false,
    leftIcon,
    rightIcon,
    children,
    disabled,
    type = "button",
    ...rest
  },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || loading}
      className={cn(
        "inline-flex shrink-0 select-none items-center justify-center whitespace-nowrap font-semibold tracking-[-0.01em] transition-all duration-200 active:scale-[0.975] disabled:pointer-events-none disabled:opacity-50",
        VARIANTS[variant],
        SIZES[size],
        className,
      )}
      {...rest}
    >
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : leftIcon}
      {children}
      {!loading ? rightIcon : null}
    </button>
  );
});

export function IconButton({
  label,
  className,
  size = "icon",
  ...rest
}: ButtonProps & { label: string }) {
  return (
    <Button
      aria-label={label}
      title={label}
      size={size}
      variant="ghost"
      className={cn("text-[var(--muted)] hover:text-[var(--ink)]", className)}
      {...rest}
    />
  );
}
