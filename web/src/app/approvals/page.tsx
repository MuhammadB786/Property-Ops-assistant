"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Check, ChevronLeft, ClipboardCheck, Eye, Mail, Phone, X } from "lucide-react";
import AppShell from "@/components/AppShell";
import { api, type WorkOrder, type WorkOrderQueue, type WorkOrderStatus } from "@/lib/api";
import { cn } from "@/lib/cn";
import { Badge, StatusText } from "@/components/ui/badge";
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
  emergency: { label: "Emergency", tone: "emergency", note: "Respond within 1 hour, on site within 4 hours" },
  urgent: { label: "Urgent", tone: "urgent", note: "Respond within 4 hours, on site within 24 hours" },
  routine: { label: "Routine", tone: "neutral", note: "Respond within 1 business day, on site within 5 business days" },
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
        <p className="rounded-control bg-sunken px-3 py-2 text-sm text-muted">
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

function Row({ wo, selected, detailShown, onSelect }: { wo: WorkOrder; selected: boolean; detailShown: boolean; onSelect: () => void }) {
  const u = URGENCY[wo.urgency];
  const waiting = ["new", "pending_review"].includes(wo.status);
  return (
    <li>
      <button
        type="button"
        onClick={onSelect}
        aria-current={selected ? "true" : undefined}
        className={cn(
          "block w-full border-b border-line px-5 py-3.5 text-left active:!scale-100",
          selected ? (detailShown ? "bg-ink/[0.045]" : "hover:bg-ink/[0.02] lg:bg-ink/[0.045]") : "hover:bg-ink/[0.02]",
        )}
      >
        <span className="flex items-center gap-2 text-xs">
          <StatusText tone={u.tone} className="text-xs font-medium text-ink">
            {u.label}
          </StatusText>
          <span className="tnum text-muted">{wo.label}</span>
          <span className={cn("tnum ml-auto", wo.overdue_reason || (waiting && wo.urgency === "emergency") ? "text-emergency" : "text-muted")}>
            {wo.overdue_reason ? "Overdue" : waiting ? `Respond ${relative(wo.respond_by)}` : STATUS_LABEL[wo.status]}
          </span>
        </span>
        <span className="mt-1 block truncate text-base font-medium text-ink">{wo.category ?? "Maintenance request"}</span>
        <span className="block truncate text-sm text-muted">
          {wo.property_name}
          {wo.unit_number ? `, unit ${wo.unit_number}` : ""}
        </span>
      </button>
    </li>
  );
}

function Detail({ wo, canDecide, onChanged, onDialog, onBack }: { wo: WorkOrder; canDecide: boolean; onChanged: () => void; onDialog: (open: boolean) => void; onBack: () => void }) {
  const [confirming, setConfirming] = useState<WorkOrderStatus | null>(null);
  const u = URGENCY[wo.urgency];
  const waiting = ["new", "pending_review"].includes(wo.status);
  const actions = canDecide ? NEXT[wo.status] ?? [] : [];

  const ask = (to: WorkOrderStatus | null) => {
    setConfirming(to);
    onDialog(to !== null);
  };

  return (
    <article aria-labelledby={`wo-${wo.id}`} className="flex min-h-full flex-col">
      <div className="flex-1 px-5 py-6 md:px-8">
        <button onClick={onBack} className="-ml-1 mb-4 inline-flex items-center gap-1 rounded-control px-1 py-0.5 text-sm text-muted hover:text-ink lg:hidden">
          <ChevronLeft className="h-4 w-4" aria-hidden />
          All work orders
        </button>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={u.tone} dot>
            {u.label}
          </Badge>
          <span className="tnum text-sm text-muted">{wo.label}</span>
          {wo.status !== "pending_review" && <Badge tone="outline">{STATUS_LABEL[wo.status]}</Badge>}
        </div>
        <h2 id={`wo-${wo.id}`} className="mt-2.5 text-xl font-medium tracking-[-0.015em] text-ink">
          {wo.category ?? "Maintenance request"}
        </h2>
        <p className="mt-1 text-base text-muted">
          {wo.property_name}
          {wo.unit_number ? `, unit ${wo.unit_number}` : ""}. {wo.tenant_name ?? "Tenant not known"}
        </p>

        <dl className="mt-6 grid grid-cols-2 gap-px overflow-hidden rounded-panel border border-line bg-line sm:grid-cols-3">
          <div className="bg-surface px-4 py-3">
            <dt className="text-xs text-muted">{wo.overdue_reason ? "Overdue" : "Respond"}</dt>
            <dd className={cn("tnum mt-0.5 text-base font-medium", wo.overdue_reason || wo.urgency === "emergency" ? "text-emergency" : "text-ink")}>
              {wo.overdue_reason ?? (waiting ? relative(wo.respond_by) : "Done")}
            </dd>
          </div>
          <div className="bg-surface px-4 py-3">
            <dt className="text-xs text-muted">Due by</dt>
            <dd className="tnum mt-0.5 text-base text-ink">
              <time dateTime={wo.respond_by}>{when(wo.respond_by)}</time>
            </dd>
          </div>
          <div className="col-span-2 bg-surface px-4 py-3 sm:col-span-1">
            <dt className="text-xs text-muted">Came in</dt>
            <dd className="tnum mt-0.5 text-base text-ink">
              {SOURCE_LABEL[wo.source]}, <time dateTime={wo.created_at}>{when(wo.created_at)}</time>
            </dd>
          </div>
        </dl>

        <h3 className="mt-7 text-sm font-medium text-ink">What the tenant reported</h3>
        <p className="mt-1.5 max-w-3xl text-md leading-7 text-ink">{wo.description}</p>
        {(wo.contact_phone || wo.contact_email) && (
          <p className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm">
            {wo.contact_phone && (
              <a href={`tel:${wo.contact_phone}`} className="tnum inline-flex items-center gap-1.5 text-ink underline decoration-line-strong/60 underline-offset-4 hover:decoration-ink">
                <Phone className="h-3.5 w-3.5 text-muted" aria-hidden />
                {wo.contact_phone}
              </a>
            )}
            {wo.contact_email && (
              <a href={`mailto:${wo.contact_email}`} className="inline-flex items-center gap-1.5 text-ink underline decoration-line-strong/60 underline-offset-4 hover:decoration-ink">
                <Mail className="h-3.5 w-3.5 text-muted" aria-hidden />
                {wo.contact_email}
              </a>
            )}
          </p>
        )}

        <h3 className="mt-7 text-sm font-medium text-ink">Why this is {wo.urgency === "emergency" ? "an emergency" : u.label.toLowerCase()}</h3>
        <figure className="mt-2 max-w-3xl rounded-[3px] bg-sheet px-6 pb-4 pt-3 shadow-sheet">
          <figcaption className="flex items-baseline justify-between gap-4 border-b border-line pb-2 text-xs text-muted">
            <span className="truncate">{wo.rule_section ? wo.rule_section.replace(" > ", ", ") : "Urgency rule"}</span>
            {wo.rule_source_id && <span className="tnum shrink-0">Ref {wo.rule_source_id}</span>}
          </figcaption>
          <blockquote className="mt-3 font-serif text-[0.96875rem] leading-[1.65] text-ink/90">
            {wo.matched_rule ? <mark>{wo.matched_rule}</mark> : "Set by hand: no urgency rule matched."}
          </blockquote>
          <p className="mt-3 text-xs text-muted">{u.note}</p>
        </figure>

        {wo.decision_note && (
          <p className="mt-6 text-base text-ink">
            <span className="font-medium">{wo.status === "rejected" ? "Reason" : "Note"}:</span> {wo.decision_note}
          </p>
        )}

        {wo.events.length > 0 && (
          <>
            <h3 className="mt-7 text-sm font-medium text-ink">History</h3>
            <ol className="mt-2.5 space-y-2.5">
              {wo.events.map((e, i) => (
                <li key={i} className="flex gap-3 text-sm">
                  <span aria-hidden className="mt-[0.4rem] h-1.5 w-1.5 shrink-0 rounded-full bg-line-strong" />
                  <span className="text-muted">
                    <span className="font-medium text-ink">{STATUS_LABEL[e.to_status]}</span> by {e.actor_label},{" "}
                    <time className="tnum" dateTime={e.created_at}>
                      {when(e.created_at)}
                    </time>
                    {e.note ? `: ${e.note}` : ""}
                  </span>
                </li>
              ))}
            </ol>
          </>
        )}
      </div>

      {actions.length > 0 && (
        <div className="sticky bottom-0 flex items-center justify-end gap-2 border-t border-line bg-surface/90 px-5 py-3 backdrop-blur md:px-8 lg:rounded-br-shell">
          <p className="mr-auto hidden text-sm text-muted sm:block">Nothing goes to a technician until a manager approves it.</p>
          {[...actions].reverse().map((n) => (
            <Button key={n.to} variant={n.primary ? "primary" : "secondary"} onClick={() => ask(n.to)}>
              {n.to === "approved" && <Check className="h-4 w-4" aria-hidden />}
              {n.to === "rejected" && <X className="h-4 w-4" aria-hidden />}
              {n.label}
            </Button>
          ))}
        </div>
      )}
      <ConfirmDialog
        wo={wo}
        to={confirming}
        onClose={() => ask(null)}
        onDone={() => {
          ask(null);
          onChanged();
        }}
      />
    </article>
  );
}

function ListSkeleton() {
  return (
    <ul aria-label="Loading work orders">
      {[0, 1, 2].map((i) => (
        <li key={i} className="border-b border-line px-5 py-4">
          <Skeleton className="h-3 w-32" />
          <Skeleton className="mt-2.5 h-4 w-48" />
          <Skeleton className="mt-2 h-3 w-36" />
        </li>
      ))}
    </ul>
  );
}

function ApprovalsInner() {
  const [tab, setTab] = useState("pending_review");
  const [queue, setQueue] = useState<WorkOrderQueue | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showDetail, setShowDetail] = useState(false); // phones: list or detail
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
  // The open work order: the one picked, or the most urgent (first) if that one left the list.
  const selected = orders.find((w) => w.id === selectedId) ?? orders[0] ?? null;

  return (
    <div className="flex flex-1 flex-col">
      <header className="flex min-h-14 flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-5 py-3 md:px-8">
        <h1 className="text-md font-medium text-ink">Work orders</h1>
        <p className="text-sm text-muted">Drafted from tenant requests and Claude Desktop. A manager approves each one.</p>
      </header>
      <div role="tablist" aria-label="Work order status" className="flex gap-1 overflow-x-auto border-b border-line px-3 [mask-image:linear-gradient(to_right,black_80%,transparent)] sm:[mask-image:none] md:px-6">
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
              onClick={() => {
                setTab(t.key);
                setShowDetail(false);
              }}
              onKeyDown={(e) => onTabKey(e, i)}
              className={cn(
                "-mb-px flex h-11 shrink-0 items-center gap-2 border-b-[1.5px] px-2 text-sm active:!scale-100",
                on ? "border-ink font-medium text-ink" : "border-transparent text-muted hover:text-ink",
              )}
            >
              {t.label}
              {total(t.key) !== null && <span className={cn("tnum text-xs", on && total(t.key) ? "text-brass" : "text-muted")}>{total(t.key)}</span>}
            </button>
          );
        })}
      </div>

      <div id="work-orders-panel" role="tabpanel" aria-labelledby={`tab-${tab}`} className="flex flex-1 flex-col" aria-busy={loading}>
        {queue && !queue.can_decide && (
          <Notice icon={<Eye className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />} className="mx-5 mt-4 md:mx-8">
            You can see the queue. Managers and admins approve and reject.
          </Notice>
        )}
        {error && (
          <div className="p-5 md:p-8">
            <ErrorState message={error} onRetry={load} />
          </div>
        )}
        {!error && !loading && queue && !queue.available && (
          <div className="p-5 md:p-8">
            <EmptyState icon={<ClipboardCheck className="h-5 w-5" aria-hidden />} title="Work orders aren't set up yet" body="The approval queue turns on once the work-order tables exist (phase 8 of the build plan)." />
          </div>
        )}
        {!error && !loading && queue?.available && orders.length === 0 && (
          <div className="p-5 md:p-8">
            <EmptyState
              icon={<ClipboardCheck className="h-5 w-5" aria-hidden />}
              title={tab === "pending_review" ? "All caught up" : "Nothing here"}
              body={tab === "pending_review" ? "Every work order has been reviewed. New tenant requests appear here within 30 seconds." : "No work orders have this status."}
            />
          </div>
        )}
        {!error && (loading || orders.length > 0) && (
          <div className="grid flex-1 lg:grid-cols-[minmax(19rem,24rem)_minmax(0,1fr)]">
            <div className={cn("border-line lg:border-r", showDetail && "hidden lg:block")}>
              {loading ? (
                <ListSkeleton />
              ) : (
                <>
                  {tab === "pending_review" && (
                    <p className="tnum border-b border-line px-5 py-2.5 text-xs text-muted">
                      {orders.length} waiting: {byUrgency("emergency")} emergency, {byUrgency("urgent")} urgent, {byUrgency("routine")} routine. Most urgent first.
                    </p>
                  )}
                  <ul aria-label="Work orders">
                    {orders.map((wo) => (
                      <Row
                        key={wo.id}
                        wo={wo}
                        selected={selected?.id === wo.id}
                        detailShown={showDetail}
                        onSelect={() => {
                          setSelectedId(wo.id);
                          setShowDetail(true);
                        }}
                      />
                    ))}
                  </ul>
                </>
              )}
            </div>
            <div className={cn(!showDetail && "hidden lg:block")}>
              {loading ? (
                <div className="px-5 py-6 md:px-8">
                  <Skeleton className="h-5 w-28" />
                  <Skeleton className="mt-4 h-6 w-64" />
                  <Skeleton className="mt-3 h-4 w-48" />
                  <Skeleton className="mt-8 h-16 w-full max-w-3xl" />
                  <Skeleton className="mt-8 h-4 w-full max-w-3xl" />
                  <Skeleton className="mt-2 h-4 w-2/3" />
                </div>
              ) : (
                selected && (
                  <Detail
                    key={selected.id}
                    wo={selected}
                    canDecide={queue!.can_decide}
                    onChanged={load}
                    onBack={() => setShowDetail(false)}
                    onDialog={(open) => {
                      dialogs.current = Math.max(0, dialogs.current + (open ? 1 : -1));
                    }}
                  />
                )
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function ApprovalsPage() {
  return (
    <AppShell>
      <ApprovalsInner />
    </AppShell>
  );
}
