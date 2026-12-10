"use client";

import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/cn";

/**
 * A modal on the native <dialog> element: the browser traps focus, closes it
 * with Escape and makes the page behind it inert. Focus goes back to whatever
 * opened it.
 */
export function Dialog({
  open,
  onClose,
  title,
  description,
  children,
  className,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: React.ReactNode;
  className?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const opener = useRef<Element | null>(null);

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      opener.current = document.activeElement;
      d.showModal();
    } else if (!open && d.open) {
      d.close();
    }
  }, [open]);

  return (
    <dialog
      ref={ref}
      onClose={() => {
        onClose();
        if (opener.current instanceof HTMLElement) opener.current.focus();
      }}
      onClick={(e) => {
        if (e.target === ref.current) onClose(); // click on the backdrop
      }}
      aria-labelledby="dialog-title"
      className={cn(
        "m-auto w-[min(92vw,30rem)] rounded-panel bg-raised p-0 text-ink shadow-overlay",
        className,
      )}
    >
      {open && (
        <div className="p-5">
          <div className="flex items-start gap-4">
            <div className="min-w-0 flex-1">
              <h2 id="dialog-title" className="text-lg font-medium leading-snug tracking-[-0.01em]">
                {title}
              </h2>
              {description && <p className="mt-1 text-base text-muted">{description}</p>}
            </div>
            <button onClick={onClose} aria-label="Close" className="-m-1.5 rounded-control p-1.5 text-faint hover:bg-ink/[0.05] hover:text-ink">
              <X className="h-5 w-5" aria-hidden />
            </button>
          </div>
          <div className="mt-5">{children}</div>
        </div>
      )}
    </dialog>
  );
}
