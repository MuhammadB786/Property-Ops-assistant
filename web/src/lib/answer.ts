// Builds the Ask screen's answer from search hits. There is no AI writing
// here: the answer is exact sentences quoted from the matching sections, each
// pointing back to its source. Kept free of imports so `node --test` can run it.

export type HitLike = { content: string; similarity: number; all_words_match: boolean };
export type Quote = { text: string; source: number }; // source: 1-based hit number

const STOP = new Set(
  "the and for are but not you all any can had her was one our out has have who what when where which how why with that this from they them then than into your does did our its can may might should would could will about there their whats".split(" "),
);

/** Sentences of a section, keeping "p.m." or "e.g." inside one sentence. */
export function splitSentences(text: string): string[] {
  return text
    .split(/\n+/)
    .flatMap((line) => line.split(/(?<=[.!?])\s+(?=[A-Z0-9"“($])/))
    .map((s) => s.replace(/^[-*•]\s+/, "").trim())
    .filter((s) => s.length > 2);
}

function words(text: string): string[] {
  return (text.toLowerCase().match(/[a-z0-9][a-z0-9,'.]*[a-z0-9]|[a-z0-9]/g) ?? [])
    .map((w) => w.replace(/[,.]$/, ""))
    .filter((w) => w.length >= 3 && !STOP.has(w));
}

/** Same word, ignoring simple endings: "charge" matches "charged". */
function sameWord(a: string, b: string): boolean {
  if (a === b) return true;
  const [short, long] = a.length <= b.length ? [a, b] : [b, a];
  return short.length >= 4 && long.startsWith(short) && long.length - short.length <= 3;
}

/**
 * Up to `max` sentences that share the most words with the question, at most
 * two from any one source, shown in source order (best source first).
 */
export function pickQuotes(question: string, hits: HitLike[], max = 3): Quote[] {
  if (hits.length === 0) return [];
  const qWords = [...new Set(words(question))];
  const scored: { text: string; source: number; pos: number; score: number }[] = [];
  hits.forEach((hit, i) => {
    splitSentences(hit.content).forEach((text, pos) => {
      const sWords = words(text);
      const score = qWords.filter((q) => sWords.some((s) => sameWord(q, s))).length;
      if (score > 0) scored.push({ text, source: i + 1, pos, score });
    });
  });
  if (scored.length === 0) {
    const first = splitSentences(hits[0].content)[0];
    return first ? [{ text: first, source: 1 }] : [];
  }
  scored.sort((a, b) => b.score - a.score || a.source - b.source || a.pos - b.pos);
  const chosen: typeof scored = [];
  const seen = new Set<string>();
  for (const s of scored) {
    if (chosen.length >= max) break;
    if (seen.has(s.text) || chosen.filter((c) => c.source === s.source).length >= 2) continue;
    seen.add(s.text);
    chosen.push(s);
  }
  chosen.sort((a, b) => a.source - b.source || a.pos - b.pos);
  return chosen.map(({ text, source }) => ({ text, source }));
}

/** Display label only. Whether there is a match at all comes from the backend. */
export function matchLabel(hits: HitLike[]): "strong" | "partial" {
  if (hits.some((h) => h.all_words_match)) return "strong";
  return (hits[0]?.similarity ?? 0) >= 0.88 ? "strong" : "partial";
}
