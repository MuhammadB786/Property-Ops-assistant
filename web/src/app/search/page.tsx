"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, ArrowUpRight, Building2, Plus, Search as SearchIcon, TriangleAlert } from "lucide-react";
import AppShell, { useMe } from "@/components/AppShell";
import { api, openDocument, type Hit, type SearchResponse } from "@/lib/api";
import { matchLabel, pickQuotes, type Quote } from "@/lib/answer";
import { StatusText } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { Footnote } from "@/components/ask/Footnote";
import { SheetPlaceholder, Sources } from "@/components/ask/Sources";
import { reduceMotion, sourceLabel } from "@/components/ask/parts";

const SUGGESTIONS: { topic: string; questions: string[] }[] = [
  { topic: "Rent and fees", questions: ["When is rent late and what is the late fee?", "Can a manager waive a late fee?"] },
  { topic: "Maintenance", questions: ["A tenant clogged the kitchen drain with grease. Who pays?", "What counts as a maintenance emergency?"] },
  { topic: "Pets and leases", questions: ["How many pets can a tenant have?", "How early must a tenant give notice to move out?"] },
];

type Turn = {
  id: string;
  question: string;
  propertyName: string | null;
  propertyId: string;
  state: "loading" | "done" | "error";
  result?: SearchResponse;
  quotes?: Quote[];
  error?: string;
};


function AskInner() {
  const me = useMe();
  const [q, setQ] = useState("");
  const [propertyId, setPropertyId] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [active, setActive] = useState<{ turn: string; n: number } | null>(null);
  const [announce, setAnnounce] = useState("");
  const [fileError, setFileError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const bottom = useRef<HTMLDivElement>(null);


  const busy = turns.some((t) => t.state === "loading");
  const propertyName = (id: string) => me.properties.find((p) => p.id === id)?.name ?? null;

  async function ask(question: string, pid = propertyId) {
    const text = question.trim();
    if (text.length < 2 || busy) return;
    const id = String(Date.now());
    setQ("");
    setFileError(null);
    setTurns((t) => [...t, { id, question: text, propertyId: pid, propertyName: propertyName(pid), state: "loading" }]);
    try {
      const params = new URLSearchParams({ q: text });
      if (pid) params.set("property_id", pid);
      const result = await api<SearchResponse>(`/api/search?${params}`);
      const quotes = result.strong ? pickQuotes(text, result.hits) : [];
      setTurns((t) => t.map((x) => (x.id === id ? { ...x, state: "done", result, quotes } : x)));
      if (result.strong && result.hits.length) setActive({ turn: id, n: 1 });
    } catch (e) {
      setTurns((t) => t.map((x) => (x.id === id ? { ...x, state: "error", error: e instanceof Error ? e.message : String(e) } : x)));
    }
  }

  const lastState = turns.at(-1)?.state;
  useEffect(() => {
    if (turns.length) bottom.current?.scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "end" });
  }, [turns.length, lastState]);

  function select(turn: Turn, n: number) {
    setActive({ turn: turn.id, n });
    const hit = turn.result?.hits[n - 1];
    if (hit) setAnnounce(`Showing ${sourceLabel(n, hit)}`);
    requestAnimationFrame(() => {
      // The margin (wide screens) or the list under the answer (phones), whichever shows.
      const el = [`source-${turn.id}-${n}`, `source-${turn.id}-m-${n}`]
        .map((id) => document.getElementById(id))
        .find((e) => e && e.offsetParent !== null);
      el?.scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "nearest" });
    });
  }

  function open(hit: Hit) {
    setFileError(null);
    const page = hit.pages.match(/\d+/);
    openDocument(hit.document_id, page ? Number(page[0]) : null).catch((e) => setFileError(e instanceof Error ? e.message : String(e)));
  }

  const activeTurn = useMemo(() => turns.find((t) => t.id === active?.turn && t.state === "done" && t.result?.strong), [turns, active]);

  const lastDone = turns.at(-1);
  const suggestions = SUGGESTIONS.flatMap((g) => g.questions.map((q) => ({ topic: g.topic, q })));

  return (
    <div className="flex flex-1 flex-col lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(24rem,30rem)]">
      <div className="flex min-w-0 flex-col">
        <header className="flex h-14 items-center gap-3 border-b border-line px-5 md:px-8">
          <h1 className="text-md font-medium text-ink">Ask</h1>
          {turns.length > 0 && (
            <span className="tnum text-sm text-muted">
              {turns.length} {turns.length === 1 ? "question" : "questions"}
            </span>
          )}
          {turns.length > 0 && (
            <Button
              variant="ghost"
              size="sm"
              className="ml-auto"
              disabled={busy}
              onClick={() => {
                setTurns([]);
                setActive(null);
                input.current?.focus();
              }}
            >
              <Plus className="h-4 w-4" aria-hidden />
              New question
            </Button>
          )}
        </header>

        <div className="flex-1 px-5 py-8 md:px-8" aria-live="polite" aria-busy={busy}>
          {turns.length === 0 && (
            <div className="mx-auto max-w-[42rem] pt-[6vh] lg:mx-0 xl:mx-auto">
              <h2 className="text-2xl font-medium leading-tight tracking-[-0.02em] text-ink">What do you need to check?</h2>
              <p className="mt-3 max-w-xl text-md leading-relaxed text-muted">
                Answers quote the current documents you can read, and every sentence links to the page it came from.
              </p>
              <ul className="mt-8 divide-y divide-line overflow-hidden rounded-panel border border-line">
                {suggestions.map(({ topic, q: s }) => (
                  <li key={s}>
                    <button
                      onClick={() => ask(s)}
                      className="group flex w-full items-center gap-4 px-4 py-3 text-left hover:bg-ink/[0.025] active:!scale-100"
                    >
                      <span className="hidden w-28 shrink-0 text-sm text-muted sm:block">{topic}</span>
                      <span className="min-w-0 flex-1 text-base text-ink">{s}</span>
                      <ArrowUpRight
                        className="h-4 w-4 shrink-0 text-faint transition-transform duration-150 group-hover:-translate-y-px group-hover:translate-x-px group-hover:text-ink"
                        aria-hidden
                      />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="mx-auto max-w-[42rem] space-y-12 lg:mx-0 xl:mx-auto">
            {turns.map((t) => (
              <article key={t.id} className="animate-rise" aria-label={`Question: ${t.question}`}>
                {t.propertyName && <p className="mb-1 text-sm text-muted">About {t.propertyName}</p>}
                <h2 className="text-lg font-medium leading-snug tracking-[-0.01em] text-ink">{t.question}</h2>

                {t.state === "loading" && (
                  <div className="mt-5 space-y-3" aria-label="Searching the documents">
                    <p className="flex items-center gap-2 text-sm text-muted">
                      <span aria-hidden className="h-1.5 w-1.5 animate-shimmer rounded-full bg-brass" />
                      Reading the documents
                    </p>
                    <Skeleton className="h-4 w-full" />
                    <Skeleton className="h-4 w-[92%]" />
                    <Skeleton className="h-4 w-[70%]" />
                  </div>
                )}

                {t.state === "error" && (
                  <div role="alert" className="mt-5 rounded-control bg-emergency-soft px-4 py-3 text-base text-emergency">
                    <p className="font-medium">The search didn&apos;t run</p>
                    <p className="mt-0.5">{t.error}</p>
                    <button onClick={() => ask(t.question, t.propertyId)} className="mt-2 font-medium underline underline-offset-4">
                      Try again
                    </button>
                  </div>
                )}

                {t.state === "done" && t.result && !t.result.strong && (
                  <div className="mt-5 rounded-panel border border-line px-5 py-4">
                    <StatusText tone="urgent">No strong match</StatusText>
                    <p className="mt-2 text-md leading-relaxed text-ink">
                      None of the documents you can read covers this well enough to quote. It may be missing from the library, or worded very differently. Rather than
                      guess, nothing is shown.
                    </p>
                    <div className="mt-4 flex flex-wrap gap-2">
                      <Button size="sm" variant="secondary" onClick={() => input.current?.focus()}>
                        <SearchIcon className="h-3.5 w-3.5" aria-hidden />
                        Ask it another way
                      </Button>
                      {t.propertyId && (
                        <Button size="sm" variant="ghost" onClick={() => ask(t.question, "")}>
                          Search all properties
                        </Button>
                      )}
                    </div>
                  </div>
                )}

                {t.state === "done" && t.result?.strong && t.quotes && (
                  <Answer turn={t} active={active?.turn === t.id ? active.n : null} onSelect={(n) => select(t, n)} />
                )}

                {t.state === "done" && t.result?.strong && (
                  <Sources
                    turnId={t.id + "-m"}
                    hits={t.result.hits}
                    quotes={t.quotes ?? []}
                    selected={active?.turn === t.id ? active.n : null}
                    onSelect={(n) => select(t, n)}
                    onOpen={open}
                    className="mt-8 border-t border-line pt-6 lg:hidden"
                  />
                )}
              </article>
            ))}
          </div>
          <div ref={bottom} />
        </div>

        <div className="sticky bottom-0 bg-gradient-to-t from-surface from-75% to-transparent px-5 pb-5 pt-8 md:px-8">
          <div className="mx-auto max-w-[42rem] lg:mx-0 xl:mx-auto">
            {fileError && (
              <p role="alert" className="mb-3 flex items-center gap-2 text-base text-emergency">
                <TriangleAlert className="h-4 w-4 shrink-0" aria-hidden />
                {fileError}
              </p>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                ask(q);
              }}
              className="rounded-panel border border-line-strong/50 bg-raised shadow-[0_1px_2px_rgb(0_0_0/0.04),0_8px_24px_-12px_rgb(0_0_0/0.12)] transition-[border-color,box-shadow] duration-150 focus-within:border-focus focus-within:ring-[3px] focus-within:ring-focus/15"
            >
              <input
                ref={input}
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Ask about a policy, procedure or lease"
                aria-label="Question"
                maxLength={500}
                className="block w-full bg-transparent px-4 pb-2 pt-3.5 text-md text-ink placeholder:text-faint focus-visible:outline-none"
              />
              <div className="flex items-center gap-2 px-2 pb-2">
                {me.properties.length > 0 ? (
                  <label className="flex min-w-0 items-center gap-1.5 rounded-control px-2 py-1 text-sm text-muted hover:bg-ink/[0.04]">
                    <Building2 className="h-3.5 w-3.5 shrink-0" aria-hidden />
                    <span className="sr-only">Answering for</span>
                    <select
                      value={propertyId}
                      onChange={(e) => setPropertyId(e.target.value)}
                      aria-label="Property"
                      className="field-sizing-content min-w-0 cursor-pointer truncate bg-transparent text-ink focus-visible:outline-none"
                    >
                      <option value="">All properties</option>
                      {me.properties.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : (
                  <span />
                )}
                <span className="ml-auto hidden items-center gap-1.5 text-xs text-muted sm:flex" aria-hidden>
                  <kbd className="rounded-[4px] border border-line bg-surface px-1.5 py-px font-sans text-[0.6875rem] text-muted">Enter</kbd>
                  to ask
                </span>
                <button
                  type="submit"
                  disabled={busy || q.trim().length < 2}
                  aria-label="Ask"
                  className="ml-auto grid h-8 w-8 shrink-0 place-items-center rounded-control bg-primary text-primary-ink hover:bg-primary-hover disabled:opacity-30 sm:ml-0"
                >
                  <ArrowUp className="h-4 w-4" aria-hidden />
                </button>
              </div>
            </form>
            <p className="mt-2 text-center text-xs text-muted">Quoted from your documents, never made up. Check the source before acting on it.</p>
          </div>
        </div>
      </div>

      <aside className="hidden border-l border-line bg-paper/60 lg:block lg:rounded-r-shell">
        <div className="sticky top-0 max-h-screen overflow-y-auto px-6 py-6">
          {activeTurn?.result ? (
            <Sources
              turnId={activeTurn.id}
              hits={activeTurn.result.hits}
              quotes={activeTurn.quotes ?? []}
              selected={active?.n ?? null}
              onSelect={(n) => select(activeTurn, n)}
              onOpen={open}
            />
          ) : (
            <SheetPlaceholder noMatch={lastDone?.state === "done" && !lastDone.result?.strong} />
          )}
        </div>
      </aside>
      <p className="sr-only" aria-live="polite">
        {announce}
      </p>
    </div>
  );
}

function Answer({ turn, active, onSelect }: { turn: Turn; active: number | null; onSelect: (n: number) => void }) {
  const hits = turn.result!.hits;
  const quotes = turn.quotes!;
  const label = matchLabel(hits);
  const docs = new Set(quotes.map((q) => hits[q.source - 1]?.document_id)).size;
  // Consecutive quotes from the same source read as one paragraph.
  const paragraphs: Quote[][] = [];
  for (const q of quotes) {
    const last = paragraphs.at(-1);
    if (last && last[0].source === q.source) last.push(q);
    else paragraphs.push([q]);
  }
  return (
    <div className="mt-4">
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <StatusText tone={label === "strong" ? "ok" : "urgent"} className="font-medium text-ink">
          {label === "strong" ? "Strong match" : "Partial match, read the sources"}
        </StatusText>
        <span className="text-sm text-muted">
          Quoted from {docs} current {docs === 1 ? "document" : "documents"}
        </span>
      </p>
      <div className="mt-3.5 space-y-3.5">
        {paragraphs.map((p, i) => (
          <p key={i} className="text-md leading-7 text-ink">
            {p.map((q, j) => (
              <span key={j}>
                {j > 0 && " "}
                {q.text}
                <Footnote
                  n={q.source}
                  label={sourceLabel(q.source, hits[q.source - 1])}
                  selected={active === q.source}
                  controls={`source-${turn.id}-${q.source}`}
                  onSelect={() => onSelect(q.source)}
                />
              </span>
            ))}
          </p>
        ))}
      </div>
    </div>
  );
}

export default function SearchPage() {
  return (
    <AppShell>
      <AskInner />
    </AppShell>
  );
}
