import { forwardRef } from "react";
import { cn } from "@/lib/cn";

export const fieldClass =
  "block rounded-control border border-line-strong/80 bg-raised px-3 text-base text-ink placeholder:text-faint transition-[border-color,box-shadow] duration-150 hover:border-line-strong focus-visible:border-focus focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-focus/20";

export const Input = forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(function Input(
  { className, ...props },
  ref,
) {
  return <input ref={ref} className={cn(fieldClass, "h-9", !className?.match(/(^|\s)w-/) && "w-full", className)} {...props} />;
});

export const Select = forwardRef<HTMLSelectElement, React.SelectHTMLAttributes<HTMLSelectElement>>(function Select(
  { className, ...props },
  ref,
) {
  return <select ref={ref} className={cn(fieldClass, "h-9 appearance-none bg-[image:var(--chevron)] bg-[length:16px] bg-[position:right_0.625rem_center] bg-no-repeat pr-9", !className?.match(/(^|\s)w-/) && "w-full", className)} {...props} />;
});

export function Label({ children, hint, className }: { children: React.ReactNode; hint?: string; className?: string }) {
  return (
    <span className={cn("mb-1.5 block text-sm font-medium text-ink", className)}>
      {children}
      {hint && <span className="ml-1 font-normal text-muted">{hint}</span>}
    </span>
  );
}
