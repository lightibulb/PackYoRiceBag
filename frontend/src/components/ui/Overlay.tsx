import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { useEffect, useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/Button";
import { Field, Textarea } from "@/components/ui/Form";
import { ProblemAlert } from "@/components/ui/Feedback";
import { cn } from "@/lib/cn";

const SHEET_SIZES = {
  sm: "sm:max-w-md",
  md: "sm:max-w-xl",
  lg: "sm:max-w-2xl",
  xl: "sm:max-w-4xl",
  "2xl": "sm:max-w-5xl",
} as const;

const MODAL_SIZES = {
  sm: "sm:max-w-md",
  md: "sm:max-w-lg",
  lg: "sm:max-w-2xl",
  xl: "sm:max-w-4xl",
} as const;

export function Sheet({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  size = "md",
  className,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  size?: keyof typeof SHEET_SIZES;
  className?: string;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay-anim fixed inset-0 z-50 bg-[var(--overlay)] backdrop-blur-[3px]" />
        <Dialog.Content
          className={cn(
            "sheet-anim fixed inset-y-0 right-0 z-50 flex h-full w-full flex-col border-l border-[var(--line)] bg-[var(--panel)] shadow-[var(--shadow-pop)] outline-none",
            SHEET_SIZES[size],
            className,
          )}
        >
          <div className="flex items-start justify-between gap-4 border-b border-[var(--line)] px-5 py-4 sm:px-6">
            <div className="min-w-0">
              <Dialog.Title className="font-display text-[1.4rem] font-semibold leading-tight text-[var(--ink)]">
                {title}
              </Dialog.Title>
              <Dialog.Description className={cn("mt-1 text-[0.82rem] leading-relaxed text-[var(--muted)]", !description && "sr-only")}>
                {description ?? String(title)}
              </Dialog.Description>
            </div>
            <Dialog.Close asChild>
              <button
                type="button"
                aria-label="Close panel"
                className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-xl text-[var(--muted)] transition-colors hover:bg-[color-mix(in_srgb,var(--ink)_8%,transparent)] hover:text-[var(--ink)]"
              >
                <X className="size-4" />
              </button>
            </Dialog.Close>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-6">{children}</div>
          {footer ? (
            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[var(--line)] bg-[var(--surface)] px-5 py-3.5 sm:px-6">
              {footer}
            </div>
          ) : null}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function Modal({
  open,
  onOpenChange,
  title,
  description,
  children,
  footer,
  size = "md",
  className,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  size?: keyof typeof MODAL_SIZES;
  className?: string;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="overlay-anim fixed inset-0 z-[70] bg-[var(--overlay)] backdrop-blur-[3px]" />
        <Dialog.Content
          className={cn(
            "modal-anim fixed left-1/2 top-1/2 z-[70] flex max-h-[90dvh] w-[calc(100vw-1.5rem)] -translate-x-1/2 -translate-y-1/2 flex-col overflow-hidden rounded-[1.4rem] border border-[var(--line-strong)] bg-[var(--panel)] shadow-[var(--shadow-pop)] outline-none",
            MODAL_SIZES[size],
            className,
          )}
        >
          <div className="flex items-start justify-between gap-4 border-b border-[var(--line)] px-5 py-4">
            <div className="min-w-0">
              <Dialog.Title className="font-display text-[1.3rem] font-semibold leading-tight text-[var(--ink)]">
                {title}
              </Dialog.Title>
              <Dialog.Description className={cn("mt-1 text-[0.82rem] leading-relaxed text-[var(--muted)]", !description && "sr-only")}>
                {description ?? String(title)}
              </Dialog.Description>
            </div>
            <Dialog.Close asChild>
              <button
                type="button"
                aria-label="Close dialog"
                className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-xl text-[var(--muted)] transition-colors hover:bg-[color-mix(in_srgb,var(--ink)_8%,transparent)] hover:text-[var(--ink)]"
              >
                <X className="size-4" />
              </button>
            </Dialog.Close>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5">{children}</div>
          {footer ? (
            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[var(--line)] bg-[var(--surface)] px-5 py-3.5">
              {footer}
            </div>
          ) : null}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function ActionDialog({
  open,
  onOpenChange,
  title,
  description,
  children,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  tone = "primary",
  requireReason = false,
  reasonLabel = "Reason",
  reasonPlaceholder = "Explain why this action is being taken…",
  reasonHint,
  onConfirm,
  disabled = false,
  size = "md",
  extraFooter,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: ReactNode;
  description?: ReactNode;
  children?: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "primary" | "danger";
  requireReason?: boolean;
  reasonLabel?: string;
  reasonPlaceholder?: string;
  reasonHint?: ReactNode;
  onConfirm: (reason: string) => Promise<unknown> | unknown;
  disabled?: boolean;
  size?: keyof typeof MODAL_SIZES;
  extraFooter?: ReactNode;
}) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (open) {
      setReason("");
      setError(null);
      setBusy(false);
    }
  }, [open]);

  const submit = async (event?: FormEvent) => {
    event?.preventDefault();
    if (requireReason && !reason.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await onConfirm(reason.trim());
      onOpenChange(false);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onOpenChange={(next) => {
        if (!busy) onOpenChange(next);
      }}
      title={title}
      description={description}
      size={size}
      footer={
        <>
          {extraFooter}
          <Button variant="ghost" onClick={() => onOpenChange(false)} disabled={busy}>
            {cancelLabel}
          </Button>
          <Button
            variant={tone === "danger" ? "danger" : "primary"}
            loading={busy}
            disabled={disabled || (requireReason && !reason.trim())}
            onClick={() => void submit()}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        {error ? <ProblemAlert error={error} /> : null}
        {children}
        {requireReason ? (
          <Field label={reasonLabel} htmlFor="action-reason" required hint={reasonHint}>
            <Textarea
              id="action-reason"
              value={reason}
              onChange={(event) => setReason(event.target.value)}
              placeholder={reasonPlaceholder}
              maxLength={2000}
              autoFocus
            />
          </Field>
        ) : null}
        <button type="submit" className="hidden" aria-hidden tabIndex={-1} />
      </form>
    </Modal>
  );
}
