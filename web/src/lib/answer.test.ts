import { test } from "node:test";
import assert from "node:assert/strict";
import { matchLabel, pickQuotes, splitSentences } from "./answer.ts";

const LATE_FEES =
  "If rent is late, one late fee of 8% of the overdue rent is charged on the 6th day of the month. For example, if $1,450 of rent is overdue, the late fee is $116. There are no daily late fees, and no more than one late fee is charged for any month.\n\nLate fees are never charged on unpaid fees, utilities or charge-backs: only on overdue rent.";
const DUE = "Rent is due in full on the 1st day of each month. Rent is late if it has not been received by 11:59 p.m. on the 5th day of the month.";
const WAIVE = "A property manager may waive one late fee per tenant in any 12-month period, for example after a bank error or a documented emergency.";

const hits = [
  { content: LATE_FEES, similarity: 0.912, all_words_match: false },
  { content: DUE, similarity: 0.893, all_words_match: false },
  { content: WAIVE, similarity: 0.871, all_words_match: false },
];
const Q = "Rent came in on the 7th. What late fee do we charge on $1,450?";

test("splitSentences keeps abbreviations like p.m. inside a sentence", () => {
  assert.deepEqual(splitSentences(DUE), [
    "Rent is due in full on the 1st day of each month.",
    "Rent is late if it has not been received by 11:59 p.m. on the 5th day of the month.",
  ]);
});

test("pickQuotes quotes the $116 example and cites source 1", () => {
  const quotes = pickQuotes(Q, hits);
  const example = quotes.find((q) => q.text.includes("$116"));
  assert.ok(example, "the $116 sentence is quoted");
  assert.equal(example.source, 1);
});

test("pickQuotes returns at most 3 quotes, at most 2 per source, no duplicates", () => {
  const quotes = pickQuotes(Q, hits);
  assert.ok(quotes.length <= 3 && quotes.length > 0);
  assert.ok(quotes.filter((q) => q.source === 1).length <= 2);
  assert.equal(new Set(quotes.map((q) => q.text)).size, quotes.length);
});

test("pickQuotes keeps quotes in source order (best source first)", () => {
  const sources = pickQuotes(Q, hits).map((q) => q.source);
  assert.deepEqual(sources, [...sources].sort((a, b) => a - b));
});

test("pickQuotes falls back to the first sentence of the best hit when no words overlap", () => {
  const quotes = pickQuotes("zzz qqq", hits);
  assert.deepEqual(quotes, [{ text: "If rent is late, one late fee of 8% of the overdue rent is charged on the 6th day of the month.", source: 1 }]);
});

test("pickQuotes returns nothing for no hits", () => {
  assert.deepEqual(pickQuotes(Q, []), []);
});

test("matchLabel: strong from similarity 0.88 or an all-words match, otherwise partial", () => {
  assert.equal(matchLabel(hits), "strong");
  assert.equal(matchLabel([{ content: "x", similarity: 0.85, all_words_match: false }]), "partial");
  assert.equal(matchLabel([{ content: "x", similarity: 0.8, all_words_match: true }]), "strong");
});
