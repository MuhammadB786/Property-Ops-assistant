"use client";

import { useCallback, useEffect, useState } from "react";
import AppShell, { PageTitle } from "@/components/AppShell";
import { api, type WorkOrder, type WorkOrderQueue, type WorkOrderStatus } from "@/lib/api";

const TABS: { key: string; label: string }[] = [
  { key: "pending_review", label: "Pending review" },
  { key: "approved", label: "Approved" },
  { key: "assigned", label: "Assigned" },
  { key: "completed", label: "Completed" },
  { key: "rejected", label: "Rejected" },
  { key: "all", label: "All" },
];

const URGENCY = {
  emergency: { label: "Emergency", cls: "bg-rose-50 text-rose-700 ring-rose-200", note: "Respond within 1 hour, on site within 4" },
  urgent: { label: "Urgent", cls: "bg-amber-50 text-amber-700 ring-amber-200", note: "Respond within 4 hours, on site within 24" },
  routine: { label: "Routine", cls: "bg-slate-100 text-slate-600 ring-slate-200", note: "Respond within 1 business day, on site within 5" },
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

function when(iso: string) {
  return new Date(iso).toLocaleString([], { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

function WorkOrderCard({ wo, canDecide, onChanged }: { wo: WorkOrder; canDecide: boolean; onChanged: () => void }) {
  const [rejecting, setRejecting] = useState(false);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const u = URGENCY[wo.urgency];

  async function move(to: WorkOrderStatus) {
    if (to === "rejected" && !rejecting) {
      setRejecting(true);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api(`/api/work-orders/${wo.id}/status`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: to, note: note.trim() || null }),
      });
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  }

  return (
    <li className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-slate-900">{wo.label}</span>
            <span className={`rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${u.cls}`}>{u.label}</span>
            {wo.category && <span className="text-sm text-slate-600">{wo.category}</span>}
            <span className="rounded-full bg-slate-50 px-2 py-0.5 text-xs text-slate-500">{STATUS_LABEL[wo.status]}</span>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {wo.property_name}
            {wo.unit_number ? `, unit ${wo.unit_number}` : ""} · {wo.tenant_name ?? "unknown tenant"}
            {wo.contact_phone ? ` · ${wo.contact_phone}` : ""}
          </p>
        </div>
        <div className="text-right text-xs text-slate-500">
          <p>{SOURCE_LABEL[wo.source]} · {when(wo.created_at)}</p>
          {wo.overdue_reason ? (
            <p className="mt-1 font-medium text-rose-700">Overdue: {wo.overdue_reason}</p>
          ) : (
            ["new", "pending_review"].includes(wo.status) && <p className="mt-1">Respond by {when(wo.respond_by)}</p>
          )}
        </div>
      </div>

      <p className="mt-3 text-sm leading-relaxed text-slate-800">{wo.description}</p>

      <div className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">
        <span className="font-medium text-slate-700">Urgency rule:</span> {wo.matched_rule ?? "set by hand"}
        {wo.rule_section && (
          <>
            {" · "}
            {wo.rule_section}
            {wo.rule_source_id && <span className="ml-1 rounded bg-white px-1 font-mono text-[11px] text-teal-700 ring-1 ring-slate-200">{wo.rule_source_id}</span>}
          </>
        )}
        <span className="block text-slate-400">{u.note}</span>
      </div>

      {wo.decision_note && (
        <p className="mt-2 text-sm text-slate-600">
          <span className="font-medium">{wo.status === "rejected" ? "Reason" : "Note"}:</span> {wo.decision_note}
        </p>
      )}

      {canDecide && NEXT[wo.status] && (
        <div className="mt-4">
          {rejecting && (
            <textarea
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Reason for rejecting (the tenant is told it)"
              className="mb-2 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              rows={2}
              autoFocus
            />
          )}
          <div className="flex flex-wrap gap-2">
            {(rejecting ? [{ to: "rejected" as WorkOrderStatus, label: "Reject", primary: true }] : NEXT[wo.status]!).map((n) => (
              <button
                key={n.to}
                disabled={busy || (rejecting && note.trim().length < 3)}
                onClick={() => move(n.to)}
                className={
                  n.to === "rejected" && rejecting
                    ? "rounded-lg bg-rose-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
                    : n.primary
                      ? "rounded-lg bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-800 disabled:opacity-50"
                      : "rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                }
              >
                {n.label}
              </button>
            ))}
            {rejecting && (
              <button onClick={() => setRejecting(false)} className="px-2 text-sm text-slate-500 underline">
                Cancel
              </button>
            )}
          </div>
          {error && <p className="mt-2 text-sm text-rose-700">{error}</p>}
        </div>
      )}

      {wo.events.length > 0 && (
        <div className="mt-3">
          <button onClick={() => setShowHistory(!showHistory)} className="text-xs font-medium text-slate-500 hover:text-slate-700">
            {showHistory ? "Hide history" : `History (${wo.events.length})`}
          </button>
          {showHistory && (
            <ol className="mt-2 space-y-1 border-l border-slate-200 pl-3 text-xs text-slate-600">
              {wo.events.map((e, i) => (
                <li key={i}>
                  <span className="text-slate-400">{when(e.created_at)}</span> · {STATUS_LABEL[e.to_status]} · {e.actor_label}
                  {e.note ? ` · ${e.note}` : ""}
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </li>
  );
}

function ApprovalsInner() {
  const [tab, setTab] = useState("pending_review");
  const [queue, setQueue] = useState<WorkOrderQueue | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    api<WorkOrderQueue>(`/api/work-orders?status=${tab}`)
      .then((q) => {
        setQueue(q);
        setError(null);
      })
      .catch((e) => setError(e.message));
  }, [tab]);

  useEffect(() => {
    load();
    // New tenant requests arrive through n8n; check every 30 seconds.
    const timer = setInterval(load, 30000);
    return () => clearInterval(timer);
  }, [load]);

  const total = (key: string) =>
    !queue ? null : key === "all" ? Object.values(queue.counts).reduce((a, b) => a + b, 0) : queue.counts[key as WorkOrderStatus];

  return (
    <>
      <PageTitle
        title="Approval queue"
        subtitle="Work orders drafted from tenant requests and Claude Desktop wait here for a person. The AI never acts alone."
      />
      <div className="mb-5 flex flex-wrap gap-1 border-b border-slate-200">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-medium ${
              tab === t.key ? "border-teal-700 text-teal-800" : "border-transparent text-slate-500 hover:text-slate-700"
            }`}
          >
            {t.label}
            {total(t.key) !== null && <span className="ml-1.5 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{total(t.key)}</span>}
          </button>
        ))}
      </div>
      {error && <p className="mb-4 rounded-lg bg-rose-50 p-4 text-sm text-rose-700">{error}</p>}
      {queue && !queue.can_decide && (
        <p className="mb-4 rounded-lg bg-slate-50 p-3 text-sm text-slate-600">Staff can see the queue. Managers and admins approve and reject.</p>
      )}
      {queue && queue.work_orders.length === 0 && (
        <div className="rounded-xl border border-slate-200 bg-white px-5 py-10 text-center shadow-sm">
          <p className="font-medium text-slate-700">Nothing here</p>
          <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">
            {tab === "pending_review" ? "All work orders have been reviewed." : "No work orders with this status."}
          </p>
        </div>
      )}
      {queue && queue.work_orders.length > 0 && (
        <ul className="space-y-4">
          {queue.work_orders.map((wo) => (
            <WorkOrderCard key={wo.id} wo={wo} canDecide={queue.can_decide} onChanged={load} />
          ))}
        </ul>
      )}
    </>
  );
}

export default function ApprovalsPage() {
  return (
    <AppShell>
      <ApprovalsInner />
    </AppShell>
  );
}
