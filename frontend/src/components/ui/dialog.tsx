/**
 * Modal built on the native <dialog> element: focus trapping, Esc to close, and the
 * backdrop come from the browser. `variant="sheet"` slides up from the bottom on phones.
 */

import { X } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";

import { cn } from "@/lib/utils";

interface DialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  footer?: ReactNode;
  variant?: "center" | "sheet";
  className?: string;
}

export function Dialog({ open, onClose, title, children, footer, variant = "center", className }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === ref.current) onClose(); // backdrop click
      }}
      className={cn(
        "m-0 max-h-[90dvh] w-full max-w-none overflow-hidden bg-card p-0 text-card-foreground shadow-xl backdrop:backdrop-blur-[1px]",
        variant === "sheet"
          ? "mt-auto rounded-t-2xl sm:m-auto sm:max-w-lg sm:rounded-2xl"
          : "m-auto max-w-md rounded-2xl",
        className,
      )}
    >
      {open && (
        <div className="flex max-h-[90dvh] flex-col">
          <div className="flex items-center justify-between border-b px-5 py-3">
            <h2 className="text-base font-semibold">{title}</h2>
            <button type="button" onClick={onClose} className="rounded-md p-1 hover:bg-muted" aria-label="Close">
              <X className="size-5" />
            </button>
          </div>
          <div className="overflow-y-auto px-5 py-4">{children}</div>
          {footer && <div className="safe-bottom flex justify-end gap-2 border-t px-5 py-3">{footer}</div>}
        </div>
      )}
    </dialog>
  );
}
