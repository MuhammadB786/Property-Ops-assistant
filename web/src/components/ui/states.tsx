import { AlertTriangle, Lock, RotateCw } from "lucide-react";
import { cn } from "@/lib/cn";
import { Button } from "./button";

function Frame({ icon, title, children, tone, className }: { icon: React.ReactNode; title: string; children?: React.ReactNode; tone: string; className?: string }) {
  return (
    <div className={cn("flex flex-col items-center rounded-panel border border-dashed border-line px-6 py-14 text-center", className)}>
      <span className={cn("grid h-10 w-10 place-items-center rounded-[10px] bg-raised shadow-raised", tone)}>{icon}</span>
      <h2 className="mt-4 text-md font-medium text-ink">{title}</h2>
      {children}
    </div>
  );
}

/** Nothing to show yet: say why and what to do next. */
export function EmptyState({ icon, title, body, action, className }: { icon: React.ReactNode; title: string; body?: string; action?: React.ReactNode; className?: string }) {
  return (
    <Frame icon={icon} title={title} tone="text-muted" className={className}>
      {body && <p className="mt-1 max-w-sm text-base text-muted">{body}</p>}
      {action && <div className="mt-5">{action}</div>}
    </Frame>
  );
}

/** Something failed: show the API's own message and a way to try again. */
export function ErrorState({ title = "This didn't load", message, onRetry, className }: { title?: string; message: string; onRetry?: () => void; className?: string }) {
  return (
    <div role="alert">
      <Frame icon={<AlertTriangle className="h-5 w-5" aria-hidden />} title={title} tone="text-emergency" className={className}>
        <p className="mt-1.5 max-w-md text-base text-muted">{message}</p>
        {onRetry && (
          <Button variant="secondary" size="sm" onClick={onRetry} className="mt-5">
            <RotateCw className="h-4 w-4" aria-hidden />
            Try again
          </Button>
        )}
      </Frame>
    </div>
  );
}

/** The person's role can't do this. */
export function DeniedState({ title, body, className }: { title: string; body: string; className?: string }) {
  return (
    <Frame icon={<Lock className="h-5 w-5" aria-hidden />} title={title} tone="text-muted" className={className}>
      <p className="mt-1.5 max-w-md text-base text-muted">{body}</p>
    </Frame>
  );
}

/** A short coloured note inside a page. */
export function Notice({ tone = "neutral", icon, children, className }: { tone?: "neutral" | "ok" | "urgent" | "emergency"; icon?: React.ReactNode; children: React.ReactNode; className?: string }) {
  const t = {
    neutral: "bg-routine-soft text-routine",
    ok: "bg-ok-soft text-ok",
    urgent: "bg-urgent-soft text-urgent",
    emergency: "bg-emergency-soft text-emergency",
  }[tone];
  return <div className={cn("flex gap-2.5 rounded-control px-3.5 py-2.5 text-base", t, className)}>{icon}<div className="min-w-0 flex-1">{children}</div></div>;
}
