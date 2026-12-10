import { cn } from "@/lib/cn";

type Tone = "neutral" | "ok" | "urgent" | "emergency" | "brass" | "outline";

const TONE: Record<Tone, string> = {
  neutral: "bg-routine-soft text-routine",
  ok: "bg-ok-soft text-ok",
  urgent: "bg-urgent-soft text-urgent",
  emergency: "bg-emergency-soft text-emergency",
  brass: "bg-brass-soft text-brass",
  outline: "border border-line text-muted",
};

export function Badge({ tone = "neutral", className, children }: { tone?: Tone; className?: string; children: React.ReactNode }) {
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium", TONE[tone], className)}>
      {children}
    </span>
  );
}
