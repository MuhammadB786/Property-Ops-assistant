import { cn } from "@/lib/cn";

/** A grey placeholder bar shown while something loads. */
export function Skeleton({ className }: { className?: string }) {
  return <span aria-hidden className={cn("block animate-shimmer rounded bg-ink/[0.07]", className)} />;
}
