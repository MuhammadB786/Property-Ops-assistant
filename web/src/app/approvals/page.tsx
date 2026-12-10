"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, Check, ChevronRight, ClipboardCheck, Clock, Eye, Mail, Phone, Siren, X } from "lucide-react";
import AppShell, { Page, PageTitle } from "@/components/AppShell";
import { api, type WorkOrder, type WorkOrderQueue, type WorkOrderStatus } from "@/lib/api";
import { cn } from "@/lib/cn";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { fieldClass, Label } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState, Notice } from "@/components/ui/states";

const TABS: { key: string; label: string }[] = [
  { key: "pending_review", label: "Pending review" },
  { key: "approved", label: "Approved" },
  { key: "assigned", label: "Assigned" },
  { key: "completed", label: "Completed" },
  { key: "rejected", label: "Rejected" },
  { key: "all", label: "All" },
];

const URGENCY = {
  emergency: { label: "Emergency", tone: "emergency", edge: "bg-emergency-edge", icon: Siren, note: "Respond within 1 hour, on site within 4" },
  urgent: { label: "Urgent", tone: "urgent", edge: "bg-urgent-edge", icon: AlertTriangle, note: "Respond within 4 hours, on site within 24" },
  routine: { label: "Routine", tone: "neutral", edge: "bg-routine-edge", icon: Clock, note: "Respond within 1 business day, on site within 5" },
} as const;

const STATUS_LABEL: Record<WorkOrderStatus, string> = {
  new: "New",
  pending_review: "Pending review",
  approved: "Approved",
  assigned: "Assigned",
  completed: "Completed",
  rejected: "Rejected",
};

const SOURCE_LABEL: Record<WorkOrder["source"], string> = {
  web_form: "Tenant web form",
  email: "Email",
  phone: "Phone",
  claude: "Claude Desktop",
  staff: "Staff",
};

// What a manager can do next, as in the Work order lifecycle document.
const NEXT: Partial<Record<WorkOrderStatus, { to: WorkOrderStatus; label: string; primary?: boolean }[]>> = {
  pending_review: [
    { to: "approved", label: "Approve", primary: true },
    { to: "rejected", label: "Reject" },
  ],
  approved: [
    { to: "assigned", label: "Mark assigned", primary: true },
    { to: "rejected", label: "Reject" },
  ],
  assigned: [{ to: "completed", label: "Mark completed", primary: true }],
};

const CONFIRM: Record<string, { title: string; body: string; button: string }> = {
  approved: { title: "Approve", body: "The work order moves to Approved and can be assigned to a technician or vendor.", button: "Approve" },
  rejected: { title: "Reject", body: "The tenant is told the reason you give here.", button: "Reject" },
  assigned: { title: "Mark assigned", body: "Someone has been sent to do the work.", button: "Mark assigned" },
  completed: { title: "Mark completed", body: "The work is done and the work order closes.", button: "Mark completed" },
};

function when(iso: string) {
  return new Date(iso).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function relative(iso: string) {
  const mins = Math.round((new Date(iso).getTime() - Date.now()) / 60000);
  const abs = Math.abs(mins);
  const text = abs < 60 ? `${abs} min` : abs < 48 * 60 ? `${Math.round(abs / 60)} h` : `${Math.round(abs / 1440)} days`;
  return mins >= 0 ? `in ${text}` : `${text} ago`;
}

function ConfirmDialog({ wo, to, onClose, onDone }: { wo: WorkOrder; to: WorkOrderStatus | null; onClose: () => void; onDone: () => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const reject = to === "rejected";
  const tooShort = reject && note.trim().length < 3;
  const c = to ? CONFIRM[to] : null;

  async function confirm(e: React.FormEvent) {
    e.preventDefault();
    if (!to || tooShort) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/api/work-orders/${wo.id}/status`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: to, note: note.trim() || null }),
      });
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={to !== null} onClose={onClose} title={c ? `${c.title} ${wo.label}?` : ""} description={c?.body}>
      <form onSubmit={confirm}>
        <p className="rounded-control bg-paper px-3 py-2 text-sm text-muted">
          <span className="font-medium text-ink">{wo.category ?? "Work order"}</span>, {wo.property_name}
          {wo.unit_number ? `, unit ${wo.unit_number}` : ""}
        </p>
        <label className="mt-4 block">
          <Label hint={reject ? "(required, at least 3 characters)" : "(optional)"}>{reject ? "Reason for rejecting" : "Note"}</Label>
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            rows={3}
            maxLength={1000}
            required={reject}
            aria-invalid={reject && note.length > 0 && tooShort}
            aria-describedby={reject ? "reason-help" : undefined}
            className={cn(fieldClass, "w-full py-2")}
            placeholder={reject ? "e.g. Duplicate of WO-1038, already scheduled" : "Anything the team should know"}
          />
          {reject && (
            <span id="reason-help" className="mt-1.5 block text-sm text-muted">
              The tenant is told this reason.
            </span>
          )}
        </label>
        {error && (
          <p role="alert" className="mt-3 text-base text-emergency">
            {error}
          </p>
        )}
        <div className="mt-6 flex justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" variant={reject ? "danger" : "primary"} disabled={busy || tooShort}>
            {c?.button}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

function WorkOrderCard({ wo, canDecide, onChanged, onDialog }: { wo: WorkOrder; canDecide: boolean; onChanged: () => void; onDialog: (open: boolean) => void }) {
  const [confirming, setConfirming] = useState<WorkOrderStatus | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const u = URGENCY[wo.urgency];
  const waiting = ["new", "pending_review"].includes(wo.status);

  const ask = (to: WorkOrderStatus | null) => {
    setConfirming(to);
    onDialog(to !== null);
  };

  return (
    <li className="relative overflow-hidden rounded-panel border border-line bg-surface shadow-raised">
      <span aria-hidden className={cn("absolute inset-y-0 left-0 w-1", u.edge)} />
      <div className="p-5 pl-6 md:p-6 md:pl-7">
        <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={u.tone}>
                <u.icon className="h-3.5 w-3.5" aria-hidden />
                {u.label}
              </Badge>
              <span className="text-sm font-medium text-muted">{wo.label}</span>
              {wo.status !== "pending_review" && <Badge tone="outline">{STATUS_LABEL[wo.status]}</Badge>}
            </div>
            <h2 className="mt-2 font-serif text-xl leading-tight text-ink">{wo.category ?? "Maintenance request"}</h2>
            <p className="mt-1 text-base text-muted">
              {wo.property_name}
              {wo.unit_number ? `, unit ${wo.unit_number}` : ""}. {wo.tenant_name ?? "Tenant not known"}
            </p>
            <p className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-sm">
              {wo.contact_phone && (
                <a href={`tel:${wo.contact_phone}`} className="inline-flex items-center gap-1.5 text-ink underline decoration-line-strong underline-offset-4 hover:decoration-ink">
                  <Phone className="h-3.5 w-3.5" aria-hidden />
                  {wo.contact_phone}
                </a>
              )}
              {wo.contact_email && (
                <a href={`mailto:${wo.contact_email}`} className="inline-flex items-center gap-1.5 text-ink underline decoration-line-strong underline-offset-4 hover:decoration-ink">
                  <Mail className="h-3.5 w-3.5" aria-hidden />
                  {wo.contact_email}
                </a>
              )}
            </p>
          </div>
          <div className="text-left text-sm sm:text-right">
            {wo.overdue_reason ? (
              <p className="font-semibold text-emergency">Overdue: {wo.overdue_reason}</p>
            ) : (
              waiting && (
                <p className={cn("font-semibold", wo.urgency === "emergency" ? "text-emergency" : "text-ink")}>
                  Respond {relative(wo.respond_by)}
                  <span className="block font-normal text-muted">by {when(wo.respond_by)}</span>
                </p>
              )
            )}
            <p className="mt-1 text-muted">
              {SOURCE_LABEL[wo.source]}, {when(wo.created_at)}
            </p>
          </div>
        </div>

        <p className="mt-4 max-w-3xl text-md leading-relaxed text-ink">{wo.description}</p>

        <figure className="mt-4 max-w-3xl border-l-2 border-brass/60 pl-4">
          <figcaption className="text-sm font-medium text-muted">Why it&apos;s {u.label.toLowerCase()}</figcaption>
          <blockquote className="mt-1 font-serif text-[1.02rem] leading-snug text-ink">{wo.matched_rule ?? "Set by hand: no urgency rule matched."}</blockquote>
          <p className="mt-1 text-sm text-muted">
            {wo.rule_section && <>{wo.rule_section.replace(" > ", ", ")}</>}
            {wo.rule_source_id && <span>. Ref {wo.rule_source_id}</span>}. {u.note}.
          </p>
        </figure>

        {wo.decision_note && (
          <p className="mt-4 text-base text-ink">
            <span className="font-semibold">{wo.status === "rejected" ? "Reason" : "Note"}:</span> {wo.decision_note}
          </p>
        )}

        <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-line pt-4">
          {canDecide &&
            NEXT[wo.status]?.map((n) => (
              <Button key={n.to} size="sm" variant={n.primary ? "primary" : "secondary"} onClick={() => ask(n.to)}>
                {n.to === "approved" && <Check className="h-4 w-4" aria-hidden />}
                {n.to === "rejected" && <X className="h-4 w-4" aria-hidden />}
                {n.label}
              </Button>
            ))}
          {wo.events.length > 0 && (
            <Button variant="ghost" size="sm" onClick={() => setShowHistory(!showHistory)} aria-expanded={showHistory} aria-controls={`events-${wo.id}`} className="ml-auto">
              History ({wo.events.length})
              <ChevronRight className={cn("h-3.5 w-3.5 transition-transform duration-150", showHistory && "rotate-90")} aria-hidden />
            </Button>
          )}
        </div>
        {showHistory && (
          <ol id={`events-${wo.id}`} className="mt-3 space-y-1.5 border-l border-line-strong/40 pl-4 text-sm text-muted">
            {wo.events.map((e, i) => (
              <li key={i}>
                <span className="text-ink">{STATUS_LABEL[e.to_status]}</span> by {e.actor_label}, {when(e.created_at)}
                {e.note ? `: ${e.note}` : ""}
              </li>
            ))}
          </ol>
        )}
      </div>
      <ConfirmDialog
        wo={wo}
        to={confirming}
        onClose={() => ask(null)}
        onDone={() => {
          ask(null);
          onChanged();
        }}
      />
    </li>
  );
}

function CardSkeleton() {
  return (
    <li className="rounded-panel border border-line bg-surface p-6">
      <div className="flex gap-2">
        <Skeleton className="h-5 w-24 rounded-full" />
        <Skeleton className="h-5 w-16" />
      </div>
      <Skeleton className="mt-3 h-6 w-48" />
      <Skeleton className="mt-2 h-4 w-72 max-w-full" />
      <Skeleton className="mt-5 h-4 w-full" />
      <Skeleton className="mt-2 h-4 w-3/4" />
    </li>
  );
}

function ApprovalsInner() {
  const [tab, setTab] = useState("pending_review");
  const [queue, setQueue] = useState<WorkOrderQueue | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const dialogs = useRef(0);
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const load = useCallback(() => {
    api<WorkOrderQueue>(`/api/work-orders?status=${tab}`)
      .then((q) => {
        setQueue(q);
        setError(null);
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, [tab]);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setLoading(true);
    load();
    // New tenant requests arrive through n8n; check every 30 seconds, but not
    // while a confirm dialog is open (so a typed reason is never lost) or the
    // tab is in the background.
    const timer = setInterval(() => {
      if (dialogs.current === 0 && document.visibilityState === "visible") load();
    }, 30000);
    return () => clearInterval(timer);
  }, [load]);

  const total = (key: string) =>
    !queue ? null : key === "all" ? Object.values(queue.counts).reduce((a, b) => a + b, 0) : queue.counts[key as WorkOrderStatus];

  const onTabKey = (e: React.KeyboardEvent, i: number) => {
    const next = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? TABS.length - 1 : null;
    if (next === null) return;
    e.preventDefault();
    const j = (next + TABS.length) % TABS.length;
    setTab(TABS[j].key);
    tabRefs.current[j]?.focus();
  };

  const orders = queue?.work_orders ?? [];
  const byUrgency = (u: WorkOrder["urgency"]) => orders.filter((w) => w.urgency === u).length;

  return (
    <Page>
      <PageTitle
        title="Work orders"
        subtitle="Drafted from tenant requests and Claude Desktop. Nothing goes to a technician until a manager approves it."
      />
      <div role="tablist" aria-label="Work order status" className="-mx-1 mt-4 flex gap-1 overflow-x-auto border-b border-line px-1">
        {TABS.map((t, i) => {
          const on = tab === t.key;
          return (
            <button
              key={t.key}
              ref={(el) => {
                tabRefs.current[i] = el;
              }}
              role="tab"
              id={`tab-${t.key}`}
              aria-selected={on}
              aria-controls="work-orders-panel"
              tabIndex={on ? 0 : -1}
              onClick={() => setTab(t.key)}
              onKeyDown={(e) => onTabKey(e, i)}
              className={cn(
                "-mb-px flex shrink-0 items-center gap-2 border-b-2 px-3 py-2.5 text-base font-medium transition-colors duration-150",
                on ? "border-brass text-ink" : "border-transparent text-muted hover:text-ink",
              )}
            >
              {t.label}
              {total(t.key) !== null && (
                <span className={cn("rounded-full px-2 py-0.5 text-xs", on ? "bg-brass-soft text-brass" : "bg-ink/5 text-muted")}>{total(t.key)}</span>
              )}
            </button>
          );
        })}
      </div>

      <div id="work-orders-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="mt-6" aria-busy={loading}>
        {queue && !queue.can_decide && (
          <Notice icon={<Eye className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />} className="mb-5">
            You can see the queue. Managers and admins approve and reject.
          </Notice>
        )}
        {tab === "pending_review" && orders.length > 0 && !loading && (
          <p className="mb-5 text-base text-muted">
            <span className="font-semibold text-ink">{orders.length} waiting for review:</span> {byUrgency("emergency")} emergency, {byUrgency("urgent")} urgent,{" "}
            {byUrgency("routine")} routine. Most urgent first.
          </p>
        )}

        {error && <ErrorState message={error} onRetry={load} />}
        {loading && !error && (
          <ul className="space-y-4" aria-label="Loading work orders">
            <CardSkeleton />
            <CardSkeleton />
          </ul>
        )}
        {!loading && !error && queue && !queue.available && (
          <EmptyState icon={<ClipboardCheck className="h-5 w-5" aria-hidden />} title="Work orders aren't set up yet" body="The approval queue turns on once the work-order tables exist (phase 8 of the build plan)." />
        )}
        {!loading && !error && queue?.available && orders.length === 0 && (
          <EmptyState
            icon={<ClipboardCheck className="h-5 w-5" aria-hidden />}
            title={tab === "pending_review" ? "All caught up" : "Nothing here"}
            body={tab === "pending_review" ? "Every work order has been reviewed. New tenant requests appear here within 30 seconds." : "No work orders have this status."}
          />
        )}
        {!loading && !error && orders.length > 0 && (
          <ul className="space-y-4">
            {orders.map((wo) => (
              <WorkOrderCard
                key={wo.id}
                wo={wo}
                canDecide={queue!.can_decide}
                onChanged={load}
                onDialog={(open) => {
                  dialogs.current = Math.max(0, dialogs.current + (open ? 1 : -1));
                }}
              />
            ))}
          </ul>
        )}
      </div>
    </Page>
  );
}

export default function ApprovalsPage() {
  return (
    <AppShell>
      <ApprovalsInner />
    </AppShell>
  );
}
