"use client";

import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { ChevronRight, FileText, History, LibraryBig, Search, Upload } from "lucide-react";
import AppShell, { Page, PageTitle, useMe } from "@/components/AppShell";
import { api, openDocument, type DocumentRow } from "@/lib/api";
import { groupVersions } from "@/lib/versions";
import { cn } from "@/lib/cn";
import { Badge, StatusText } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Input, Select } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, ErrorState } from "@/components/ui/states";
import { UploadForm } from "@/components/UploadForm";

const STATUS: Record<DocumentRow["status"], { label: string; tone: "ok" | "neutral" | "urgent" | "emergency" }> = {
  ready: { label: "Searchable", tone: "ok" },
  processing: { label: "Processing", tone: "neutral" },
  needs_ocr: { label: "Needs OCR", tone: "urgent" },
  failed: { label: "Failed", tone: "emergency" },
};

const READERS: Record<string, string> = { staff: "Everyone", manager: "Managers+", admin: "Admins" };

function fileKind(mime: string | null) {
  if (!mime) return "File";
  if (mime.includes("pdf")) return "PDF";
  if (mime.includes("word")) return "Word";
  if (mime.includes("markdown")) return "Markdown";
  return "Text";
}

function date(d: string | null) {
  return d ? new Date(d + "T00:00:00").toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" }) : "—";
}

const AUDIENCE: Record<string, string> = { staff: "staff", tenant: "tenants", vendor: "vendors" };

/** "Policy for tenants" */
function kindLine(d: DocumentRow) {
  return `${d.doc_type[0].toUpperCase()}${d.doc_type.slice(1)} for ${AUDIENCE[d.audience] ?? d.audience}`;
}

function details(d: DocumentRow) {
  return [fileKind(d.mime_type), d.page_count ? `${d.page_count} ${d.page_count === 1 ? "page" : "pages"}` : null, `${d.chunk_count} sections`]
    .filter(Boolean)
    .join(", ");
}

function LibraryInner() {
  const me = useMe();
  // Old versions are always fetched (same endpoint, include_old=true) so every
  // document can show its history; "Show retired versions" lists them as rows.
  const [docs, setDocs] = useState<DocumentRow[] | null>(null);
  const [showOld, setShowOld] = useState(false);
  const [scope, setScope] = useState("");
  const [filter, setFilter] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [openHistory, setOpenHistory] = useState<Set<string>>(new Set());
  const [uploading, setUploading] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);

  const load = useCallback(() => {
    const params = new URLSearchParams({ include_old: "true" });
    if (scope) params.set("property_id", scope);
    api<{ documents: DocumentRow[] }>(`/api/documents?${params}`)
      .then((r) => {
        setDocs(r.documents);
        setError(null);
      })
      .catch((e) => setError(e.message));
  }, [scope]);

  useEffect(() => load(), [load]);

  /** Show the skeleton again, then reload (after a filter change, retry or upload). */
  const reload = () => {
    setError(null);
    setDocs(null);
    load();
  };

  const groups = useMemo(() => {
    const f = filter.trim().toLowerCase();
    return groupVersions(docs ?? []).filter(
      (g) => (showOld || g.current.is_current) && (!f || g.current.title.toLowerCase().includes(f) || g.current.doc_type.includes(f)),
    );
  }, [docs, filter, showOld]);

  const toggle = (id: string) =>
    setOpenHistory((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  const open = (d: DocumentRow) => {
    setFileError(null);
    openDocument(d.id).catch((e) => setFileError(e.message));
  };

  const current = (docs ?? []).filter((d) => d.is_current).length;

  return (
    <Page>
      <PageTitle title="Documents" subtitle="Every document you're allowed to read. Retired versions are kept for the record but never used in answers.">
        {me.can_upload && (
          <Button size="sm" onClick={() => setUploading(true)}>
            <Upload className="h-3.5 w-3.5" aria-hidden />
            Upload
          </Button>
        )}
      </PageTitle>

      <div className="mt-6 flex flex-wrap items-center gap-3">
        <div className="relative w-full sm:w-72">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden />
          <Input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Search by title or type" aria-label="Search documents" className="pl-9" />
        </div>
        <Select
          value={scope}
          onChange={(e) => {
            setDocs(null);
            setError(null);
            setScope(e.target.value);
          }} aria-label="Property" className="w-auto">
          <option value="">All properties and company-wide</option>
          <option value="company">Company-wide only</option>
          {me.properties.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </Select>
        <label className="flex cursor-pointer items-center gap-2.5 text-sm text-muted">
          <input type="checkbox" checked={showOld} onChange={(e) => setShowOld(e.target.checked)} className="peer sr-only" />
          <span
            aria-hidden
            className="relative h-5 w-9 rounded-full bg-line-strong/50 transition-colors duration-150 after:absolute after:left-0.5 after:top-0.5 after:h-4 after:w-4 after:rounded-full after:bg-raised after:shadow-raised after:transition-transform after:duration-150 peer-checked:bg-primary peer-checked:after:translate-x-4 peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-focus"
          />
          Show retired versions
        </label>
        {docs && <p className="tnum ml-auto text-sm text-muted">{current} current documents</p>}
      </div>

      {fileError && <p role="alert" className="mt-4 text-base text-emergency">{fileError}</p>}

      <div className="mt-5">
        {error && <ErrorState message={error} onRetry={reload} />}

        {!docs && !error && (
          <div className="overflow-hidden rounded-panel border border-line" aria-busy="true" aria-label="Loading documents">
            {Array.from({ length: 7 }).map((_, i) => (
              <div key={i} className="flex items-center gap-6 border-b border-line px-5 py-4 last:border-0">
                <div className="flex-1">
                  <Skeleton className="h-4 w-56 max-w-full" />
                  <Skeleton className="mt-2 h-3 w-32" />
                </div>
                <Skeleton className="hidden h-5 w-28 rounded-full md:block" />
                <Skeleton className="hidden h-4 w-20 md:block" />
                <Skeleton className="h-5 w-20 rounded-full" />
              </div>
            ))}
          </div>
        )}

        {docs && docs.length === 0 && (
          <EmptyState
            icon={<LibraryBig className="h-5 w-5" aria-hidden />}
            title="No documents yet"
            body={me.can_upload ? "Upload the first policy or procedure and it becomes searchable straight away." : "Nothing has been shared with your login yet. Ask a manager to add your property's documents."}
            action={me.can_upload && <Button onClick={() => setUploading(true)}>Upload a document</Button>}
          />
        )}

        {docs && docs.length > 0 && groups.length === 0 && (
          <EmptyState
            icon={<Search className="h-5 w-5" aria-hidden />}
            title="No documents match"
            body={`Nothing matches “${filter}”. Try a shorter word, or clear the search.`}
            action={<Button variant="secondary" onClick={() => setFilter("")}>Clear the search</Button>}
          />
        )}

        {docs && groups.length > 0 && (
          <div className="overflow-hidden rounded-panel border border-line">
            <table className="w-full text-left text-base">
              <caption className="sr-only">Documents</caption>
              <thead className="hidden border-b border-line bg-paper/60 text-xs text-muted md:table-header-group">
                <tr>
                  <th scope="col" className="px-5 py-2.5 font-medium">Document</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Property</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Readable by</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Effective</th>
                  <th scope="col" className="px-3 py-2.5 font-medium">Status</th>
                  <th scope="col" className="px-5 py-3"><span className="sr-only">Actions</span></th>
                </tr>
              </thead>
              <tbody>
                {groups.map(({ current: d, older }) => {
                  const expanded = showOld || openHistory.has(d.id);
                  return (
                    <Fragment key={d.id}>
                      <tr className="group flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-line px-5 py-4 transition-colors duration-150 last:border-0 hover:bg-ink/[0.02] md:table-row md:p-0">
                        <td className="w-full md:w-auto md:px-5 md:py-3">
                          <div className="flex items-start gap-3">
                            <span className="mt-px grid h-7 w-7 shrink-0 place-items-center rounded-[7px] bg-paper text-muted shadow-[inset_0_0_0_1px_var(--line)]"><FileText className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden /></span>
                            <div className="min-w-0">
                              <p className={cn("font-medium", d.is_current ? "text-ink" : "text-muted")}>
                                {d.title}
                                <span className="tnum ml-2 text-sm font-normal text-muted">v{d.version}</span>
                                {!d.is_current && <Badge tone="outline" className="ml-2">Retired</Badge>}
                              </p>
                              <p className="text-sm text-muted">
                                {kindLine(d)}. {details(d)}
                              </p>
                            </div>
                          </div>
                        </td>
                        <td className="md:px-3 md:py-3.5">
                          <span className={cn("text-sm", d.property_name ? "text-ink" : "text-muted")}>{d.property_name ?? "Company-wide"}</span>
                        </td>
                        <td className="md:px-3 md:py-3.5">
                          <span className="text-sm text-muted">{READERS[d.min_role] ?? d.min_role}</span>
                        </td>
                        <td className="whitespace-nowrap text-sm text-muted md:px-3 md:py-3.5 md:text-ink"><time className="tnum">{date(d.effective_date)}</time></td>
                        <td className="md:px-3 md:py-3.5">
                          {d.status === "ready" ? <span className="text-sm text-muted">Searchable</span> : <StatusText tone={STATUS[d.status].tone}>{STATUS[d.status].label}</StatusText>}
                        </td>
                        <td className="ml-auto md:px-5 md:py-3.5">
                          <div className="flex items-center justify-end gap-1">
                            {older.length > 0 && (
                              <Button variant="ghost" size="sm" onClick={() => toggle(d.id)} aria-expanded={expanded} aria-controls={`history-${d.id}`}>
                                <History className="h-4 w-4" aria-hidden />
                                {older.length} older
                                <ChevronRight className={cn("h-3.5 w-3.5 transition-transform duration-150", expanded && "rotate-90")} aria-hidden />
                              </Button>
                            )}
                            <Button variant="secondary" size="sm" onClick={() => open(d)} aria-label={`Open ${d.title}`}>
                              Open
                            </Button>
                          </div>
                        </td>
                      </tr>
                      {expanded && (
                        <tr id={`history-${d.id}`} className="block border-b border-line bg-paper/50 md:table-row">
                          <td colSpan={6} className="block px-5 py-3 md:table-cell md:pl-[3.75rem]">
                            <p className="text-sm font-medium text-muted">Version history</p>
                            <ol className="mt-2 space-y-2 border-l border-line-strong/40 pl-4">
                              <li className="text-sm">
                                <span className="font-medium text-ink">v{d.version}</span>
                                <span className="text-muted">, effective {date(d.effective_date)}. In use for answers.</span>
                              </li>
                              {older.map((o) => (
                                <li key={o.id} className="flex flex-wrap items-center gap-x-3 text-sm">
                                  <span>
                                    <span className="font-medium text-ink">v{o.version}</span>
                                    <span className="text-muted">, effective {date(o.effective_date)}. Retired, never used in answers.</span>
                                  </span>
                                  <button onClick={() => open(o)} className="font-medium text-ink underline decoration-line-strong underline-offset-4 hover:decoration-ink">
                                    Open v{o.version}
                                  </button>
                                </li>
                              ))}
                            </ol>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {me.can_upload && (
        <Dialog open={uploading} onClose={() => setUploading(false)} title="Upload a document" description="PDF, Word, Markdown or text. Searchable as soon as it's saved." className="w-[min(94vw,36rem)]">
          <UploadForm compact onUploaded={load} />
        </Dialog>
      )}
    </Page>
  );
}

export default function LibraryPage() {
  return (
    <AppShell>
      <LibraryInner />
    </AppShell>
  );
}
