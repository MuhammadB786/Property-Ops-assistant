import { forwardRef } from "react";
import { cn } from "@/lib/cn";

export const fieldClass =
  "block rounded-control border border-line-strong/70 bg-raised px-3 text-base text-ink placeholder:text-muted/80 shadow-raised transition-colors duration-150 hover:border-line-strong focus-visible:border-focus focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus/25";

export const Input = forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(function Input(
  { className, ...props },
  ref,
) {
  return <input ref={ref} className={cn(fieldClass, "h-10", !className?.match(/(^|\s)w-/) && "w-full", className)} {...props} />;
});

export const Select = forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(function Select(
  { className, ...props },
  ref,
) {
  return <select ref={ref} className={cn(fieldClass, "h-10 pr-8", !className?.match(/(^|\s)w-/) && "w-full", className)} {...props} />;
});

export function Label({ children, hint, className }: { children: React.ReactNode; hint?: string; className?: string }) {
  return (
    <span className={cn("mb-1.5 block text-sm font-medium text-ink", className)}>
      {children}
      {hint && <span className="ml-1 font-normal text-muted">{hint}</span>}
    </span>
  );
}
