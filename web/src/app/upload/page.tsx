"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import AppShell, { PageTitle, useMe } from "@/components/AppShell";
import { api, type UploadResult } from "@/lib/api";

const DOC_TYPES = ["policy", "procedure", "form", "lease", "other"];
const AUDIENCES = ["staff", "tenant", "vendor"];
const ACCEPT = ".pdf,.docx,.md,.txt";

const field =
  "mt-1.5 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm outline-none focus:border-teal-500 focus:ring-2 focus:ring-teal-500/20";

function UploadInner() {
  const me = useMe();
  const fileInput = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [docType, setDocType] = useState("policy");
  const [audience, setAudience] = useState("staff");
  const [propertyId, setPropertyId] = useState(me.can_upload_company_wide ? "" : me.properties[0]?.id ?? "");
  const [effective, setEffective] = useState("");
  const [minRole, setMinRole] = useState("staff");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<UploadResult | null>(null);

  if (!me.can_upload) {
    return (
      <>
        <PageTitle title="Upload a document" />
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600 shadow-sm">
          Staff logins can search and read documents. To add or update one, ask a manager for your property.
        </div>
      </>
    );
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) {
      setError("Choose a file first.");
      return;
    }
    setBusy(true);
    setError(null);
    setResult(null);
    const form = new FormData();
    form.append("file", file);
    form.append("doc_type", docType);
    form.append("audience", audience);
    form.append("property_id", propertyId);
    form.append("effective_date", effective);
    form.append("min_role", minRole);
    form.append("title", title);
    try {
      setResult(await api<UploadResult>("/api/documents", { method: "POST", body: form }));
      setFile(null);
      setTitle("");
      if (fileInput.current) fileInput.current.value = "";
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageTitle
        title="Upload a document"
        subtitle="PDF, Word, Markdown or text. It is split into sections and searchable as soon as it's saved. A file with the same title and scope becomes the next version."
      />

      {result && <UploadOutcome result={result} />}

      <form onSubmit={submit} className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <label
          className={`flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-10 text-center transition ${
            file ? "border-teal-400 bg-teal-50/40" : "border-slate-300 hover:border-slate-400"
          }`}
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            const f = e.dataTransfer.files[0];
            if (f) setFile(f);
          }}
        >
          <input ref={fileInput} type="file" accept={ACCEPT} className="sr-only" aria-label="File" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          {file ? (
            <>
              <span className="font-medium text-slate-900">{file.name}</span>
              <span className="mt-1 text-xs text-slate-500">{file.size < 1024 ? "under 1 KB" : `${Math.round(file.size / 1024)} KB`} · click to change</span>
            </>
          ) : (
            <>
              <span className="font-medium text-slate-700">Drop a file here, or click to choose</span>
              <span className="mt-1 text-xs text-slate-500">PDF, .docx, .md or .txt, up to 20 MB</span>
            </>
          )}
        </label>

        <div className="mt-6 grid gap-5 sm:grid-cols-2">
          <label className="block text-sm font-medium text-slate-700 sm:col-span-2">
            Title <span className="font-normal text-slate-400">(optional: taken from the file if left empty)</span>
            <input value={title} onChange={(e) => setTitle(e.target.value)} className={field} placeholder="e.g. Pet policy" />
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Document type
            <select value={docType} onChange={(e) => setDocType(e.target.value)} className={`${field} capitalize`}>
              {DOC_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t[0].toUpperCase() + t.slice(1)}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Audience <span className="font-normal text-slate-400">(who it&apos;s written for)</span>
            <select value={audience} onChange={(e) => setAudience(e.target.value)} className={field}>
              {AUDIENCES.map((a) => (
                <option key={a} value={a}>
                  {a[0].toUpperCase() + a.slice(1)}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Property
            <select value={propertyId} onChange={(e) => setPropertyId(e.target.value)} className={field}>
              {me.can_upload_company_wide && <option value="">Company-wide (all properties)</option>}
              {me.properties.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Effective date
            <input type="date" value={effective} onChange={(e) => setEffective(e.target.value)} className={field} />
          </label>
          <label className="block text-sm font-medium text-slate-700">
            Who can read it
            <select value={minRole} onChange={(e) => setMinRole(e.target.value)} className={field}>
              <option value="staff">Everyone (staff and up)</option>
              <option value="manager">Managers and admins</option>
              {me.role === "admin" && <option value="admin">Admins only</option>}
            </select>
          </label>
        </div>

        {error && <p className="mt-5 rounded-lg bg-rose-50 p-3 text-sm text-rose-700">{error}</p>}

        <div className="mt-6 flex items-center gap-4">
          <button type="submit" disabled={busy} className="rounded-lg bg-slate-900 px-5 py-2.5 text-sm font-medium text-white shadow-sm hover:bg-slate-800 disabled:opacity-60">
            {busy ? "Reading and indexing…" : "Upload"}
          </button>
          {busy && <span className="text-sm text-slate-500">This takes a few seconds.</span>}
        </div>
      </form>
    </>
  );
}

function UploadOutcome({ result }: { result: UploadResult }) {
  if (result.status === "duplicate") {
    return (
      <div className="mb-6 rounded-xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
        <p className="font-medium">Already in the library</p>
        <p className="mt-1">
          This exact file was uploaded before as &ldquo;{result.title}&rdquo; v{result.version}. Nothing was changed.
        </p>
      </div>
    );
  }
  if (result.status === "needs_ocr") {
    return (
      <div className="mb-6 rounded-xl border border-amber-200 bg-amber-50 p-5 text-sm text-amber-900">
        <p className="font-medium">Saved, but it needs OCR</p>
        <p className="mt-1">
          &ldquo;{result.title}&rdquo; looks like a scan with no text, so it can&apos;t be searched yet. The current version (if any) stays in use.
        </p>
      </div>
    );
  }
  return (
    <div className="mb-6 rounded-xl border border-emerald-200 bg-emerald-50 p-5 text-sm text-emerald-900">
      <p className="font-medium">
        Added &ldquo;{result.title}&rdquo; v{result.version}
      </p>
      <p className="mt-1">
        {result.chunks} {result.chunks === 1 ? "section" : "sections"}
        {result.pages ? ` from ${result.pages} ${result.pages === 1 ? "page" : "pages"}` : ""}, searchable now.
        {result.replaced && " The previous version is retired and no longer used in answers."}
      </p>
      {result.warnings.length > 0 && <p className="mt-2 text-amber-800">{result.warnings.join(" ")}</p>}
      <div className="mt-3 flex gap-4">
        <Link href="/search/" className="font-medium underline">
          Search for it
        </Link>
        <Link href="/library/" className="font-medium underline">
          See the library
        </Link>
      </div>
    </div>
  );
}

export default function UploadPage() {
  return (
    <AppShell>
      <UploadInner />
    </AppShell>
  );
}
