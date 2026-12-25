"use client";

import { X } from "lucide-react";
import { Dialog as Radix } from "radix-ui";
import { type ReactNode, useState } from "react";
import { cn } from "@/lib/cn";
import { Button } from "./button";

export function Dialog({
  open,
  onOpenChange,
  title,
  description,
  side = false,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  /** Slide-over panel for longer forms. */
  side?: boolean;
  children: ReactNode;
}) {
  return (
    <Radix.Root open={open} onOpenChange={onOpenChange}>
      <Radix.Portal>
        <Radix.Overlay className="fixed inset-0 z-40 bg-[#050d1c]/55" />
        <Radix.Content
          aria-describedby={description ? undefined : ""}
          className={cn(
            "fixed z-50 flex flex-col border bg-surface shadow-xl animate-in outline-none",
            side
              ? "inset-y-0 right-0 w-full max-w-lg border-y-0 border-r-0"
              : "left-1/2 top-1/2 max-h-[90dvh] w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 rounded-lg",
          )}
        >
          <div className="flex items-start gap-4 border-b px-5 py-4">
            <div className="flex-1">
              <Radix.Title className="font-semibold">{title}</Radix.Title>
              {description && <Radix.Description className="mt-1 text-sm text-ink-2">{description}</Radix.Description>}
            </div>
            <Radix.Close className="-mr-1 grid size-7 place-items-center rounded text-ink-2 hover:text-ink" aria-label="Close">
              <X className="size-4" />
            </Radix.Close>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-5">{children}</div>
        </Radix.Content>
      </Radix.Portal>
    </Radix.Root>
  );
}

/** Asks before doing something that is hard to undo. Closes itself when `onConfirm` succeeds. */
export function ConfirmDialog({
  trigger,
  title,
  description,
  confirmLabel,
  danger,
  onConfirm,
  children,
  disabled,
}: {
  trigger: (open: () => void) => ReactNode;
  title: string;
  description: string;
  confirmLabel: string;
  danger?: boolean;
  onConfirm: () => Promise<unknown>;
  children?: ReactNode;
  disabled?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  async function confirm() {
    setBusy(true);
    try {
      await onConfirm();
      setOpen(false);
    } catch {
      // The mutation already showed the reason; keep the dialog open so the person can retry.
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      {trigger(() => setOpen(true))}
      <Dialog open={open} onOpenChange={setOpen} title={title} description={description}>
        {children}
        <div className={cn("flex justify-end gap-2", children && "mt-5")}>
          <Button variant="outline" onClick={() => setOpen(false)}>
            Keep as is
          </Button>
          <Button variant={danger ? "danger" : "primary"} busy={busy} disabled={disabled} onClick={confirm}>
            {confirmLabel}
          </Button>
        </div>
      </Dialog>
    </>
  );
}
