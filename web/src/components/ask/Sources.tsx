"use client";

import { ExternalLink, FileText } from "lucide-react";
import type { Hit } from "@/lib/api";
import type { Quote } from "@/lib/answer";
import { cn } from "@/lib/cn";
import { firstPage, sectionName } from "./parts";

/** Wraps each quoted sentence found in `text` in <mark>. */
function highlight(text: string, quotes: string[]): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  let rest = text;
  let key = 0;
  while (rest) {
    let best = -1;
    let found = "";
    for (const q of quotes) {
      const i = rest.indexOf(q);
      if (i !== -1 && (best === -1 || i < best)) {
        best = i;
        found = q;
      }
    }
    if (best === -1) {
      out.push(rest);
      break;
    }
    if (best > 0) out.push(rest.slice(0, best));
    out.push(<mark key={key++}>{found}</mark>);
    rest = rest.slice(best + found.length);
  }
  return out;
}

export function Sources({
  turnId,
  hits,
  quotes,
  selected,
  onSelect,
  onOpen,
  className,
}: {
  turnId: string;
  hits: Hit[];
  quotes: Quote[];
  selected: number | null;
  onSelect: (n: number) => void;
  onOpen: (hit: Hit) => void;
  className?: string;
}) {
  return (
    <section aria-label="Sources" className={className}>
      <h2 className="text-sm font-semibold text-muted">
        Sources <span className="font-normal">({hits.length})</span>
      </h2>
      <ol className="mt-4">
        {hits.map((h, i) => {
          const n = i + 1;
          const open = selected === n;
          const page = firstPage(h);
          return (
            <li key={h.chunk_id} id={`source-${turnId}-${n}`} className="scroll-mt-6 border-b border-line py-4 first:pt-0 last:border-0">
              <button
                type="button"
                onClick={() => onSelect(n)}
                aria-expanded={open}
                className="group flex w-full gap-3 rounded-control text-left"
              >
                <span className={cn("w-5 shrink-0 font-serif text-xl leading-none", open ? "text-brass" : "text-muted group-hover:text-brass")}>{n}</span>
                <span className="min-w-0">
                  <span className="block font-medium text-ink group-hover:underline group-hover:decoration-line-strong group-hover:underline-offset-4">{h.document_title}</span>
                  <span className="mt-0.5 block text-sm text-muted">
                    {sectionName(h)}
                    {h.pages && `, ${h.pages}`}
                  </span>
                </span>
              </button>
              {open && (
                <div className="ml-8 mt-3 animate-fade-in">
                  <blockquote className="whitespace-pre-line border-l-2 border-brass/60 pl-3.5 font-serif text-[0.97rem] leading-relaxed text-ink">
                    {highlight(
                      h.content,
                      quotes.filter((q) => q.source === n).map((q) => q.text),
                    )}
                  </blockquote>
                  <p className="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted">
                    <span>{h.property_name ?? "Company-wide"}</span>
                    <span>Version {h.document_version}</span>
                    {h.effective_date && <span>Effective {new Date(h.effective_date + "T00:00:00").toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" })}</span>}
                    <span>Ref {h.source_id}</span>
                  </p>
                  <button
                    type="button"
                    onClick={() => onOpen(h)}
                    className="mt-3 inline-flex items-center gap-1.5 rounded-control text-sm font-semibold text-ink underline decoration-line-strong underline-offset-4 hover:decoration-ink"
                  >
                    {page ? <FileText className="h-4 w-4" aria-hidden /> : <ExternalLink className="h-4 w-4" aria-hidden />}
                    {page ? `Open the file at page ${page}` : "Open the file"}
                  </button>
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
