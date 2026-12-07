"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import AppShell, { PageTitle, useMe } from "@/components/AppShell";
import { api, openDocument, type DocumentRow } from "@/lib/api";

const STATUS: Record<DocumentRow["status"], { label: string; cls: string }> = {
  ready: { label: "Searchable", cls: "bg-emerald-50 text-emerald-700" },
  processing: { label: "Processing", cls: "bg-slate-100 text-slate-600" },
  needs_ocr: { label: "Needs OCR", cls: "bg-amber-50 text-amber-700" },
  failed: { label: "Failed", cls: "bg-rose-50 text-rose-700" },
};

function fileKind(mime: string | null) {
  if (!mime) return "";
  if (mime.includes("pdf")) return "PDF";
  if (mime.includes("word")) return "Word";
  if (mime.includes("markdown")) return "Markdown";
  return "Text";
}

function LibraryInner() {
  const me = useMe();
  const [docs, setDocs] = useState<DocumentRow[] | null>(null);
  const [includeOld, setIncludeOld] = useState(false);
  const [scope, setScope] = useState("");
  const [filter, setFilter] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams();
    if (includeOld) params.set("include_old", "true");
    if (scope) params.set("property_id", scope);
    api<{ documents: DocumentRow[] }>(`/api/documents?${params}`)
      .then((r) => setDocs(r.documents))
      .catch((e) => setError(e.message));
  }, [includeOld, scope]);

  const shown = useMemo(() => {
    const f = filter.trim().toLowerCase();
    return (docs ?? []).filter((d) => !f || d.title.toLowerCase().includes(f) || d.doc_type.includes(f));
  }, [docs, filter]);

  return (
    <>
      <PageTitle title="Document library" subtitle="Every document you may read. Old versions are kept but never used in answers.">
        {me.can_upload && (
          <Link href="/upload/" className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white shadow-sm hover:bg-slate-800">
            Upload a document
          </Link>
        )}
      </PageTitle>

      <div className="mb-4 flex flex-wrap items-center gap-3">
        <input
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          placeholder="Filter by title or type"
          aria-label="Filter"
          className="w-64 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm outline-none focus:border-teal-500"
        />
        <select value={scope} onChange={(e) => setScope(e.target.value)} aria-label="Scope" className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm">
          <option value="">All scopes</option>
          <option value="company">Company-wide</option>
          {me.properties.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={includeOld} onChange={(e) => setIncludeOld(e.target.checked)} className="h-4 w-4 accent-teal-600" />
          Show old versions
        </label>
      </div>

      {error && <p className="rounded-lg bg-rose-50 p-4 text-sm text-rose-700">{error}</p>}
      {!docs && !error && <p className="text-sm text-slate-400">Loading…</p>}

      {docs && (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-4 py-3 font-medium">Title</th>
                <th className="px-4 py-3 font-medium">Type</th>
                <th className="px-4 py-3 font-medium">Audience</th>
                <th className="px-4 py-3 font-medium">Scope</th>
                <th className="px-4 py-3 font-medium">Effective</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {shown.map((d) => (
                <tr key={d.id} className={d.is_current ? "" : "text-slate-400"}>
                  <td className="px-4 py-3">
                    <p className={`font-medium ${d.is_current ? "text-slate-900" : ""}`}>{d.title}</p>
                    <p className="mt-0.5 text-xs text-slate-500">
                      v{d.version}
                      {!d.is_current && " · retired"} · {fileKind(d.mime_type)}
                      {d.page_count ? ` · ${d.page_count} ${d.page_count === 1 ? "page" : "pages"}` : ""} · {d.chunk_count} sections
                      {d.min_role !== "staff" && ` · ${d.min_role}s only`}
                    </p>
                  </td>
                  <td className="px-4 py-3 capitalize">{d.doc_type}</td>
                  <td className="px-4 py-3 capitalize">{d.audience}</td>
                  <td className="px-4 py-3">{d.property_name ?? "Company-wide"}</td>
                  <td className="whitespace-nowrap px-4 py-3">{d.effective_date ?? "—"}</td>
                  <td className="px-4 py-3">
                    <span className={`whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${STATUS[d.status].cls}`}>{STATUS[d.status].label}</span>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button onClick={() => openDocument(d.id).catch((e) => setError(e.message))} className="text-xs font-medium text-teal-700 hover:underline">
                      Open
                    </button>
                  </td>
                </tr>
              ))}
              {shown.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-4 py-10 text-center text-slate-400">
                    No documents match.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}

export default function LibraryPage() {
  return (
    <AppShell>
      <LibraryInner />
    </AppShell>
  );
}
