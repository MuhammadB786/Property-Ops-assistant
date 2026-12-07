"use client";

import { useEffect, useState } from "react";
import AppShell, { PageTitle } from "@/components/AppShell";
import { api } from "@/lib/api";

type Queue = { available: boolean; status: string; work_orders: unknown[] };

const STEPS = [
  ["Tenant request", "A web form or email arrives through n8n."],
  ["Urgency check", "Matched against the emergency procedure's rules: water leak, no heat, gas smell."],
  ["Draft work order", "Saved as pending review, with its urgency and the rule it matched."],
  ["Staff decision", "Approve or reject it here, or from the approval email."],
];

function ApprovalsInner() {
  const [queue, setQueue] = useState<Queue | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Queue>("/api/work-orders").then(setQueue).catch((e) => setError(e.message));
  }, []);

  return (
    <>
      <PageTitle title="Approval queue" subtitle="Work orders drafted from tenant requests wait here for a person to approve them. The AI never acts alone." />
      {error && <p className="rounded-lg bg-rose-50 p-4 text-sm text-rose-700">{error}</p>}
      {queue && (
        <div className="rounded-xl border border-slate-200 bg-white shadow-sm">
          <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
            <p className="font-medium text-slate-900">Pending review</p>
            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">{queue.work_orders.length}</span>
          </div>
          <div className="px-5 py-10 text-center">
            <p className="font-medium text-slate-700">Nothing waiting</p>
            <p className="mx-auto mt-1 max-w-md text-sm text-slate-500">
              {queue.available
                ? "All work orders have been reviewed."
                : "Work orders arrive in the next stage of the build, when tenant requests start flowing in through n8n."}
            </p>
          </div>
        </div>
      )}
      <div className="mt-8">
        <p className="text-xs font-medium uppercase tracking-wide text-slate-400">How a request gets here</p>
        <ol className="mt-4 grid gap-4 sm:grid-cols-4">
          {STEPS.map(([title, text], i) => (
            <li key={title} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <p className="text-xs font-semibold text-teal-700">Step {i + 1}</p>
              <p className="mt-1 text-sm font-medium text-slate-900">{title}</p>
              <p className="mt-1 text-xs leading-relaxed text-slate-500">{text}</p>
            </li>
          ))}
        </ol>
      </div>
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
