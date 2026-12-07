"use client";

import { useState } from "react";
import AppShell, { Icon, PageTitle, useMe } from "@/components/AppShell";
import { api, openDocument, type SearchResponse } from "@/lib/api";

const EXAMPLES = [
  "A tenant clogged the kitchen drain with grease. Who pays?",
  "When is rent late and what is the late fee?",
  "How many pets can a tenant have?",
];

function SearchInner() {
  const me = useMe();
  const [q, setQ] = useState("");
  const [propertyId, setPropertyId] = useState("");
  const [result, setResult] = useState<SearchResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(question: string) {
    if (question.trim().length < 2) return;
    setQ(question);
    setBusy(true);
    setError(null);
    try {
      const params = new URLSearchParams({ q: question.trim() });
      if (propertyId) params.set("property_id", propertyId);
      setResult(await api<SearchResponse>(`/api/search?${params}`));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageTitle
        title="Search policies"
        subtitle="Ask in plain words. Results show the document, section and page, from current versions you may read."
      />
      <form
        onSubmit={(e) => {
          e.preventDefault();
          run(q);
        }}
        className="flex flex-col gap-3 sm:flex-row"
      >
        <div className="relative flex-1">
          <Icon d="M21 21l-4.3-4.3M10.5 18a7.5 7.5 0 1 1 0-15 7.5 7.5 0 0 1 0 15Z" className="pointer-events-none absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-400" />
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="e.g. Who pays for a clogged drain?"
            aria-label="Question"
            className="w-full rounded-lg border border-slate-300 bg-white py-2.5 pl-10 pr-3 text-sm shadow-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-500/20"
          />
        </div>
        {me.properties.length > 0 && (
          <select
            value={propertyId}
            onChange={(e) => setPropertyId(e.target.value)}
            aria-label="Property"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm shadow-sm"
          >
            <option value="">Any property</option>
            {me.properties.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        )}
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-slate-800 disabled:opacity-60"
        >
          {busy ? "Searching…" : "Search"}
        </button>
      </form>

      {!result && !error && (
        <div className="mt-8">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Try</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => (
              <button
                key={ex}
                onClick={() => run(ex)}
                className="rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-sm text-slate-600 hover:border-slate-300 hover:text-slate-900"
              >
                {ex}
              </button>
            ))}
          </div>
        </div>
      )}

      {error && <p className="mt-6 rounded-lg bg-rose-50 p-4 text-sm text-rose-700">{error}</p>}

      {result && !result.strong && (
        <div className="mt-8 rounded-xl border border-amber-200 bg-amber-50 p-5">
          <p className="font-medium text-amber-900">No strong match</p>
          <p className="mt-1 text-sm text-amber-800">
            None of the documents you can read covers this well enough. It may be missing from the library, or worded
            very differently.
          </p>
        </div>
      )}

      {result && result.strong && (
        <div className="mt-8 space-y-4">
          <p className="text-sm text-slate-500">
            {result.hits.length} {result.hits.length === 1 ? "section" : "sections"}, best match first
          </p>
          {result.hits.map((h, i) => (
            <article key={h.chunk_id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-xs font-medium text-teal-700">
                    {i === 0 ? "Best match · " : ""}
                    {h.source_id}
                  </p>
                  <h2 className="mt-1 font-semibold text-slate-900">{h.section_path}</h2>
                  <p className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-500">
                    <span>{h.document_title} · v{h.document_version}</span>
                    {h.pages && <span>{h.pages}</span>}
                    <span>{h.property_name ?? "Company-wide"}</span>
                    {h.effective_date && <span>Effective {h.effective_date}</span>}
                  </p>
                </div>
                <button
                  onClick={() => openDocument(h.document_id).catch((e) => setError(String(e.message ?? e)))}
                  className="shrink-0 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Open file
                </button>
              </div>
              <p className="mt-3 line-clamp-6 whitespace-pre-line text-sm leading-relaxed text-slate-700">{h.content}</p>
            </article>
          ))}
        </div>
      )}
    </>
  );
}

export default function SearchPage() {
  return (
    <AppShell>
      <SearchInner />
    </AppShell>
  );
}
