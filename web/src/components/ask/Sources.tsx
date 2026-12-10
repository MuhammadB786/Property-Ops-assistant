"use client";

import { ExternalLink } from "lucide-react";
import type { Hit } from "@/lib/api";
import type { Quote } from "@/lib/answer";
import { cn } from "@/lib/cn";
import { Button } from "@/components/ui/button";
import { firstPage, sectionName } from "./parts";
import { CorbelMark } from "@/components/Logo";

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

function shortDate(d: string) {
  return new Date(d + "T00:00:00").toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" });
}

/**
 * The source, set as the printed page it came from: running head, section
 * heading, the passage with the quoted sentences marked, and the version line.
 * This is the one rich surface in the app; everything around it stays quiet.
 */
export function SourceSheet({ hit, quotes, onOpen, className }: { hit: Hit; quotes: string[]; onOpen: (hit: Hit) => void; className?: string }) {
  const page = firstPage(hit);
  return (
    <div className={className}>
      <article key={hit.chunk_id} className="animate-rise rounded-[3px] bg-sheet px-6 pb-5 pt-4 text-ink shadow-sheet sm:px-8">
        <header className="flex items-baseline justify-between gap-4 border-b border-line pb-2.5 text-xs text-muted">
          <span className="truncate">{hit.document_title}</span>
          <span className="tnum shrink-0">{hit.pages || "No page"}</span>
        </header>
        <h3 className="mt-5 font-serif text-lg font-medium leading-snug tracking-[-0.005em]">{sectionName(hit)}</h3>
        <blockquote className="mt-2.5 space-y-3 font-serif text-[0.96875rem] leading-[1.7] text-ink/90">
          {hit.content
            .split(/\n\s*\n/)
            .filter((p) => p.trim())
            .map((p, i) => (
              <p key={i} className="whitespace-pre-line">
                {highlight(p.trim(), quotes)}
              </p>
            ))}
        </blockquote>
        <footer className="mt-6 flex items-baseline justify-between gap-4 border-t border-line pt-2.5 text-xs text-muted">
          <span>
            Version {hit.document_version}
            {hit.effective_date && <>, effective <time dateTime={hit.effective_date}>{shortDate(hit.effective_date)}</time></>}
          </span>
          <span className="tnum">Ref {hit.source_id}</span>
        </footer>
      </article>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <span className="text-sm text-muted">{hit.property_name ?? "Company-wide"}</span>
        <Button variant="secondary" size="sm" onClick={() => onOpen(hit)}>
          <ExternalLink className="h-3.5 w-3.5" aria-hidden />
          {page ? `Open the file at page ${page}` : "Open the file"}
        </Button>
      </div>
    </div>
  );
}

/** The numbered sources behind one answer, with the selected one set as a page. */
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
  const hit = selected ? hits[selected - 1] : null;
  return (
    <section aria-label="Sources" className={className}>
      <h2 className="text-sm font-medium text-ink">
        Sources <span className="tnum font-normal text-muted">{hits.length}</span>
      </h2>
      <ol className="mt-2.5 space-y-0.5">
        {hits.map((h, i) => {
          const n = i + 1;
          const on = selected === n;
          return (
            <li key={h.chunk_id} id={`source-${turnId}-${n}`} className="scroll-mt-6">
              <button
                type="button"
                onClick={() => onSelect(n)}
                aria-expanded={on}
                className={cn(
                  "flex w-full items-start gap-3 rounded-control px-2 py-2 text-left active:!scale-[0.99]",
                  on ? "bg-raised shadow-raised" : "hover:bg-ink/[0.035]",
                )}
              >
                <span
                  className={cn(
                    "tnum mt-px grid h-[1.125rem] min-w-[1.125rem] place-items-center rounded-[5px] text-[0.6875rem] font-medium",
                    on ? "bg-brass text-raised" : "bg-ink/[0.06] text-muted",
                  )}
                >
                  {n}
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-sm font-medium text-ink">{h.document_title}</span>
                  <span className="block truncate text-xs text-muted">
                    {sectionName(h)}
                    {h.pages && `, ${h.pages}`}
                  </span>
                </span>
              </button>
            </li>
          );
        })}
      </ol>
      {hit && selected && (
        <SourceSheet
          hit={hit}
          quotes={quotes.filter((q) => q.source === selected).map((q) => q.text)}
          onOpen={onOpen}
          className="mt-5"
        />
      )}
    </section>
  );
}

/** What the source column shows before an answer: a blank page, waiting. */
export function SheetPlaceholder({ noMatch = false }: { noMatch?: boolean }) {
  return (
    <div>
      <h2 className="text-sm font-medium text-ink">Sources</h2>
      <div aria-hidden className="mt-4 grid aspect-[4/3] place-items-center rounded-[3px] bg-sheet shadow-sheet">
        <CorbelMark className="h-8 w-8 text-ink/[0.06]" />
      </div>
      <p className="mt-4 text-sm leading-relaxed text-muted">
        {noMatch
          ? "No page could be quoted for the last question, so nothing is shown here."
          : "The page behind each answer opens here, with the quoted lines marked. Select a number in the answer to switch pages."}
      </p>
    </div>
  );
}
