"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { CheckCircle2, CircleAlert, FileUp, Loader2, ScanText } from "lucide-react";
import { useMe } from "@/components/AppShell";
import { type UploadResult } from "@/lib/api";
import { uploadDocument } from "@/lib/upload";
import { cn } from "@/lib/cn";
import { Button, buttonClass } from "@/components/ui/button";
import { Input, Label, Select } from "@/components/ui/field";
import { Notice } from "@/components/ui/states";

const DOC_TYPES = ["policy", "procedure", "form", "lease", "other"];
const AUDIENCES = ["staff", "tenant", "vendor"];
const ACCEPT = ".pdf,.docx,.md,.txt";
const cap = (s: string) => s[0].toUpperCase() + s.slice(1);

function size(bytes: number) {
  if (bytes < 1024) return "under 1 KB";
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** The upload form (same fields and endpoint as before), used on /upload/ and in the Documents dialog. */
export function UploadForm({ onUploaded, compact = false }: { onUploaded?: (r: UploadResult) => void; compact?: boolean }) {
  const me = useMe();
  const fileInput = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [title, setTitle] = useState("");
  const [docType, setDocType] = useState("policy");
  const [audience, setAudience] = useState("staff");
  const [propertyId, setPropertyId] = useState(me.can_upload_company_wide ? "" : me.properties[0]?.id ?? "");
  const [effective, setEffective] = useState("");
  const [minRole, setMinRole] = useState("staff");
  const [progress, setProgress] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<UploadResult | null>(null);
  const busy = progress !== null;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) {
      setError("Choose a file first.");
      return;
    }
    setProgress(0);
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
      const r = await uploadDocument(form, setProgress);
      setResult(r);
      onUploaded?.(r);
      setFile(null);
      setTitle("");
      if (fileInput.current) fileInput.current.value = "";
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setProgress(null);
    }
  }

  return (
    <div>
      {result && <UploadOutcome result={result} />}
      <form onSubmit={submit} aria-busy={busy}>
        <label
          className={cn(
            "flex cursor-pointer flex-col items-center justify-center rounded-panel border-[1.5px] border-dashed px-6 text-center transition-colors duration-200",
            compact ? "py-7" : "py-12",
            dragging ? "border-brass bg-brass-soft" : file ? "border-ok-edge/60 bg-ok-soft/40" : "border-line-strong/50 bg-paper/50 hover:border-line-strong hover:bg-paper",
          )}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            const f = e.dataTransfer.files[0];
            if (f) setFile(f);
          }}
        >
          <input ref={fileInput} type="file" accept={ACCEPT} className="sr-only" aria-label="File" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <span className={cn("grid h-10 w-10 place-items-center rounded-[10px] bg-raised shadow-raised", file ? "text-ok" : "text-muted")}>
            {file ? <CheckCircle2 className="h-5 w-5" aria-hidden /> : <FileUp className="h-5 w-5" aria-hidden />}
          </span>
          {file ? (
            <>
              <span className="mt-3 font-medium text-ink">{file.name}</span>
              <span className="mt-1 text-sm text-muted">{size(file.size)}. Click to choose a different file.</span>
            </>
          ) : (
            <>
              <span className="mt-3 font-medium text-ink">{dragging ? "Drop it here" : "Drop a file here, or click to choose"}</span>
              <span className="mt-1 text-sm text-muted">PDF, Word (.docx), Markdown or text, up to 20 MB</span>
            </>
          )}
        </label>

        <div className={cn("mt-6 grid gap-5", !compact && "sm:grid-cols-2")}>
          <label className={cn("block", !compact && "sm:col-span-2")}>
            <Label hint="(optional: taken from the file if left empty)">Title</Label>
            <Input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Pet policy" />
          </label>
          <label className="block">
            <Label>Document type</Label>
            <Select value={docType} onChange={(e) => setDocType(e.target.value)}>
              {DOC_TYPES.map((t) => (
                <option key={t} value={t}>
                  {cap(t)}
                </option>
              ))}
            </Select>
          </label>
          <label className="block">
            <Label hint="(who it's written for)">Audience</Label>
            <Select value={audience} onChange={(e) => setAudience(e.target.value)}>
              {AUDIENCES.map((a) => (
                <option key={a} value={a}>
                  {cap(a)}
                </option>
              ))}
            </Select>
          </label>
          <label className="block">
            <Label>Property</Label>
            <Select value={propertyId} onChange={(e) => setPropertyId(e.target.value)}>
              {me.can_upload_company_wide && <option value="">Company-wide (all properties)</option>}
              {me.properties.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </label>
          <label className="block">
            <Label>Effective date</Label>
            <Input type="date" value={effective} onChange={(e) => setEffective(e.target.value)} />
          </label>
          <label className={cn("block", !compact && "sm:col-span-2")}>
            <Label>Who can read it</Label>
            <Select value={minRole} onChange={(e) => setMinRole(e.target.value)}>
              <option value="staff">Everyone (staff and up)</option>
              <option value="manager">Managers and admins</option>
              {me.role === "admin" && <option value="admin">Admins only</option>}
            </Select>
          </label>
        </div>

        {error && (
          <Notice tone="emergency" icon={<CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />} className="mt-5">
            <span role="alert">{error}</span>
          </Notice>
        )}

        {busy && (
          <div className="mt-6" role="status">
            <div className="flex justify-between text-sm">
              <span className="font-medium text-ink">{progress! < 100 ? "Uploading" : "Reading and indexing"}</span>
              <span className="text-muted">{progress! < 100 ? `${progress}%` : "a few seconds"}</span>
            </div>
            <progress
              value={progress! < 100 ? progress! : undefined}
              max={100}
              aria-label={progress! < 100 ? "Upload progress" : "Reading and indexing"}
              className="mt-2 h-1.5 w-full appearance-none overflow-hidden rounded-full bg-ink/10 [&::-moz-progress-bar]:bg-primary [&::-webkit-progress-bar]:bg-transparent [&::-webkit-progress-value]:bg-primary [&::-webkit-progress-value]:transition-[width] [&::-webkit-progress-value]:duration-200"
            />
          </div>
        )}

        <div className="mt-6 flex items-center gap-3">
          <Button type="submit" disabled={busy}>
            {busy && <Loader2 className="h-4 w-4 animate-spin motion-reduce:animate-none" aria-hidden />}
            {busy ? "Uploading…" : "Upload"}
          </Button>
          <span className="text-sm text-muted">A file with the same title and property becomes the next version.</span>
        </div>
      </form>
    </div>
  );
}

function UploadOutcome({ result }: { result: UploadResult }) {
  if (result.status === "duplicate") {
    return (
      <Notice tone="urgent" icon={<CircleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />} className="mb-6">
        <p className="font-medium">Already in the library</p>
        <p className="mt-0.5 text-ink">
          This exact file was uploaded before as &ldquo;{result.title}&rdquo; v{result.version}. Nothing was changed.
        </p>
      </Notice>
    );
  }
  if (result.status === "needs_ocr") {
    return (
      <Notice tone="urgent" icon={<ScanText className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />} className="mb-6">
        <p className="font-medium">Saved, but it needs OCR</p>
        <p className="mt-0.5 text-ink">
          &ldquo;{result.title}&rdquo; looks like a scan with no text, so it can&apos;t be searched yet. The current version (if any) stays in use.
        </p>
      </Notice>
    );
  }
  return (
    <Notice tone="ok" icon={<CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />} className="mb-6">
      <p className="font-medium">
        Added &ldquo;{result.title}&rdquo; v{result.version}
      </p>
      <p className="mt-0.5 text-ink">
        {result.chunks} {result.chunks === 1 ? "section" : "sections"}
        {result.pages ? ` from ${result.pages} ${result.pages === 1 ? "page" : "pages"}` : ""}, searchable now.
        {result.replaced && " The previous version is retired and no longer used in answers."}
      </p>
      {result.warnings.length > 0 && <p className="mt-1 text-urgent">{result.warnings.join(" ")}</p>}
      <div className="mt-2 flex gap-2">
        <Link href="/search/" className={buttonClass("secondary", "sm")}>
          Ask about it
        </Link>
        <Link href="/library/" className={buttonClass("ghost", "sm")}>
          See all documents
        </Link>
      </div>
    </Notice>
  );
}
