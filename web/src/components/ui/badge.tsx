import { cn } from "@/lib/cn";

type Tone = "neutral" | "ok" | "urgent" | "emergency" | "brass" | "outline";

const TONE: Record<Tone, string> = {
  neutral: "bg-routine-soft text-routine",
  ok: "bg-ok-soft text-ok",
  urgent: "bg-urgent-soft text-urgent",
  emergency: "bg-emergency-soft text-emergency",
  brass: "bg-brass-soft text-brass",
  outline: "text-muted shadow-[inset_0_0_0_1px_var(--line)]",
};

const DOT: Record<Tone, string> = {
  neutral: "bg-routine-edge",
  ok: "bg-ok-edge",
  urgent: "bg-urgent-edge",
  emergency: "bg-emergency-edge",
  brass: "bg-brass",
  outline: "bg-line-strong",
};

/** A small label. With `dot`, a status dot leads the text (colour is never the only signal). */
export function Badge({ tone = "neutral", dot = false, className, children }: { tone?: Tone; dot?: boolean; className?: string; children: React.ReactNode }) {
  return (
    <span className={cn("inline-flex h-[1.375rem] items-center gap-1.5 whitespace-nowrap rounded-[6px] px-1.5 text-xs font-medium", TONE[tone], className)}>
      {dot && <span aria-hidden className={cn("h-1.5 w-1.5 shrink-0 rounded-full", DOT[tone])} />}
      {children}
    </span>
  );
}

/** Status dot plus plain text, for dense rows. */
export function StatusText({ tone, children, className }: { tone: Tone; children: React.ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 whitespace-nowrap text-sm text-muted", className)}>
      <span aria-hidden className={cn("h-1.5 w-1.5 shrink-0 rounded-full", DOT[tone])} />
      {children}
    </span>
  );
}
