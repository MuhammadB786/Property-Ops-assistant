"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowUp, Building2, CircleHelp, Search as SearchIcon, ShieldCheck, TriangleAlert } from "lucide-react";
import AppShell, { useMe } from "@/components/AppShell";
import { api, openDocument, type Hit, type SearchResponse } from "@/lib/api";
import { matchLabel, pickQuotes, type Quote } from "@/lib/answer";
import { cn } from "@/lib/cn";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { Footnote } from "@/components/ask/Footnote";
import { Sources } from "@/components/ask/Sources";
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

function greeting(name: string | null) {
  const h = new Date().getHours();
  const part = h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
  return name ? `${part}, ${name.split(" ")[0]}.` : `${part}.`;
}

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
  const [hello, setHello] = useState("");

  useEffect(() => {
    // Time of day is only known in the browser, not during the static build.
    setHello(greeting(me.full_name));
  }, [me.full_name]);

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

  return (
    <div className="flex min-h-[calc(100dvh-56px)] flex-col lg:grid lg:min-h-screen lg:grid-cols-[minmax(0,1fr)_22.5rem]">
      <div className="flex min-w-0 flex-col px-5 md:px-12">
        <header className="flex flex-wrap items-end gap-x-6 gap-y-3 border-b border-line pb-5 pt-8 md:pt-10">
          <h1 className="font-serif text-[1.75rem] leading-tight tracking-tight md:text-2xl">Ask</h1>
          {me.properties.length > 0 && (
            <label className="ml-auto flex items-center gap-2 text-base text-muted">
              <Building2 className="h-4 w-4" aria-hidden />
              <span>Answering for</span>
              <select
                value={propertyId}
                onChange={(e) => setPropertyId(e.target.value)}
                aria-label="Property"
                className="field-sizing-content rounded-control border-0 bg-transparent py-1 pl-1 pr-1 font-semibold text-ink hover:bg-ink/5"
              >
                <option value="">all properties</option>
                {me.properties.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
          )}
        </header>

        <div className="flex-1 py-8" aria-live="polite" aria-busy={busy}>
          {turns.length === 0 && (
            <div className="max-w-2xl">
              <p className="font-serif text-xl leading-snug text-ink" suppressHydrationWarning>
                {hello || " "}
              </p>
              <p className="mt-2 max-w-xl text-md leading-relaxed text-muted">
                Ask about a policy, procedure or lease. The answer quotes the current documents you can read, with a numbered source for every sentence.
              </p>
              <div className="mt-9 grid gap-6 sm:grid-cols-3">
                {SUGGESTIONS.map((g) => (
                  <div key={g.topic}>
                    <h2 className="text-sm font-semibold text-muted">{g.topic}</h2>
                    <ul className="mt-2 space-y-1">
                      {g.questions.map((s) => (
                        <li key={s}>
                          <button
                            onClick={() => ask(s)}
                            className="w-full rounded-control py-1.5 text-left text-base leading-snug text-ink underline decoration-line underline-offset-4 transition-colors duration-150 hover:decoration-brass"
                          >
                            {s}
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="max-w-[42rem] space-y-12">
            {turns.map((t) => (
              <article key={t.id} className="animate-rise" aria-label={`Question: ${t.question}`}>
                <p className="text-sm text-muted">
                  You asked{t.propertyName ? ` about ${t.propertyName}` : ""}
                </p>
                <h2 className="mt-1.5 font-serif text-xl italic leading-snug text-ink">{t.question}</h2>

                {t.state === "loading" && (
                  <div className="mt-6 space-y-3" aria-label="Searching the documents">
                    <Skeleton className="h-3.5 w-40" />
                    <Skeleton className="h-4 w-full" />
                    <Skeleton className="h-4 w-[92%]" />
                    <Skeleton className="h-4 w-[70%]" />
                  </div>
                )}

                {t.state === "error" && (
                  <div role="alert" className="mt-5 rounded-panel border border-emergency/30 bg-emergency-soft px-4 py-3 text-base text-emergency">
                    <p className="font-semibold">The search didn&apos;t run</p>
                    <p className="mt-0.5">{t.error}</p>
                    <button onClick={() => ask(t.question, t.propertyId)} className="mt-2 font-semibold underline underline-offset-4">
                      Try again
                    </button>
                  </div>
                )}

                {t.state === "done" && t.result && !t.result.strong && (
                  <div className="mt-6 rounded-panel border border-urgent-edge/40 bg-urgent-soft px-5 py-4">
                    <p className="flex items-center gap-2 font-semibold text-urgent">
                      <CircleHelp className="h-4 w-4" aria-hidden />
                      No strong match
                    </p>
                    <p className="mt-1.5 text-base text-ink">
                      None of the documents you can read covers this well enough to quote. It may be missing from the library, or worded very differently. Rather than guess, nothing is shown.
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Button size="sm" variant="secondary" onClick={() => input.current?.focus()}>
                        <SearchIcon className="h-4 w-4" aria-hidden />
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

        <div className="sticky bottom-0 -mx-5 bg-gradient-to-t from-paper from-70% to-transparent px-5 pb-6 pt-6 md:-mx-12 md:px-12">
          {fileError && (
            <p role="alert" className="mb-3 flex max-w-[42rem] items-center gap-2 text-base text-emergency">
              <TriangleAlert className="h-4 w-4 shrink-0" aria-hidden />
              {fileError}
            </p>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              ask(q);
            }}
            className="flex max-w-[42rem] items-center gap-3 border-b-[1.5px] border-ink pb-2 focus-within:border-brass"
          >
            <input
              ref={input}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Ask about a policy, procedure or lease"
              aria-label="Question"
              maxLength={500}
              className="min-w-0 flex-1 bg-transparent py-2 font-serif text-lg italic text-ink placeholder:text-muted focus-visible:outline-none"
            />
            <button
              type="submit"
              disabled={busy || q.trim().length < 2}
              aria-label="Ask"
              className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-primary text-primary-ink transition-opacity duration-150 hover:bg-primary-hover disabled:opacity-40"
            >
              <ArrowUp className="h-5 w-5" aria-hidden />
            </button>
          </form>
          <p className="mt-2 max-w-[42rem] text-xs text-muted">Answers are quoted from your documents, never made up. Check the source before acting on it.</p>
        </div>
      </div>

      <aside className="hidden border-l border-line bg-surface lg:block">
        <div className="sticky top-0 max-h-screen overflow-y-auto px-7 py-10">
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
            <div className="text-base text-muted">
              <h2 className="text-sm font-semibold">Sources</h2>
              <p className="mt-4 leading-relaxed">The sections behind each answer appear here. Select a number in the answer to read the full section and open the file.</p>
            </div>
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
    <div className="mt-6">
      <p className={cn("flex items-center gap-2 text-sm font-semibold", label === "strong" ? "text-ok" : "text-urgent")}>
        {label === "strong" ? <ShieldCheck className="h-4 w-4" aria-hidden /> : <CircleHelp className="h-4 w-4" aria-hidden />}
        {label === "strong" ? "Strong match" : "Partial match: read the sources"}
        <span className="font-normal text-muted">
          quoted from {docs} current {docs === 1 ? "document" : "documents"}
        </span>
      </p>
      <div className="mt-4 space-y-4">
        {paragraphs.map((p, i) => (
          <p key={i} className="font-serif text-lg leading-[1.65] text-ink">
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
