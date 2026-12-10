import { BRAND } from "@/lib/brand";
import { cn } from "@/lib/cn";

/** The Corbel mark: a stepped bracket, each course reaching further out than the one below. */
export function CorbelMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 20 20" aria-hidden className={className} fill="currentColor">
      <path d="M3 3h14v3.25h-3.5v3.25H10v3.25H6.5V16H3z" />
    </svg>
  );
}

/** Mark in an ink tile plus the name. */
export function Logo({ className, size = "md" }: { className?: string; size?: "md" | "lg" }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <span className={cn("grid place-items-center rounded-[7px] bg-primary text-primary-ink", size === "lg" ? "h-8 w-8" : "h-6 w-6")}>
        <CorbelMark className={size === "lg" ? "h-[18px] w-[18px]" : "h-3.5 w-3.5"} />
      </span>
      <span className={cn("font-medium tracking-[-0.01em] text-ink", size === "lg" ? "text-lg" : "text-md")}>{BRAND.name}</span>
    </span>
  );
}
