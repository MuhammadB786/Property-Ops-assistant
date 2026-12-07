# Search (phase 3)

One database function, `public.match_chunks`, finds the pieces of the
document library that best answer a question. Everything that searches (the
scripts now, the MCP server in phase 5, the web app in phase 6) calls it.

Code: [`supabase/migrations/20261207000200_hybrid_search.sql`](../supabase/migrations/20261207000200_hybrid_search.sql)
(the function), [`backend/search/`](../backend/search/__init__.py) (Python
wrapper that embeds the question and adds citation labels).

## What it does, step by step

1. **Filters first.** Only chunks of the *current* version of each document
   (the 2024 late fee policy never comes back), only documents the person
   asking may read, and, when a property is named, only that property's
   documents plus company-wide ones.

   The "may read" part is row-level security from phase 1. The function runs
   with the caller's rights (`security invoker`), so a staff member's search
   simply can't see a manager-only document. Nothing in the search code has
   to remember to check roles.

2. **Two searches.**
   - *Meaning*: pgvector compares the question's gte-small embedding with
     every chunk's (cosine similarity, 1 = same meaning). Finds "pipe burst"
     when the document says "water leak".
   - *Keywords*: Postgres full-text search looks for the question's words,
     stemmed ("clogged" matches "clog"). Rare words count more than common
     ones (the IDF part of BM25), so "grease" outweighs "tenant". Finds exact
     names and terms like "Prairie Pest", "W-9" or "fob".

3. **Merge with reciprocal rank fusion (RRF).** Each chunk gets
   `weight / (60 + position)` from each list it's in, and the two are added.
   Only positions count, so the two searches don't need comparable scores,
   and a chunk near the top of both lists beats one that tops only one.
   Keywords get weight 0.5, meaning 1.0 (see tuning below).

4. **Score floor.** If no chunk is a strong match, the function returns no
   rows and the caller says "our documents don't cover this". A strong match
   is a chunk with meaning similarity of at least 0.84, or a chunk that
   contains every word of the question.

Each row comes back with its document title, version, section path, pages,
the text, both scores and both positions. `Hit.citation` in the Python
wrapper turns that into a label like
`S26: Rent and late fee policy > Late fees, p. 1` for Claude to cite.

## Try it

From the repo folder, with `.env` pointing at your Supabase project and the
demo users created:

```powershell
uv run scripts/search.py "A tenant clogged the kitchen drain with grease. Who pays?"
uv run scripts/search.py "How big can a dog be?" --property "Maple Court" --as staff.maple@example.com
uv run scripts/search.py "What is the plumber's hourly rate?" --as staff.maple@example.com
uv run scripts/search.py "What are the swimming pool hours?" --no-floor
uv run scripts/hand_test.py
```

## Hand test results

`scripts/hand_test.py` runs the 39 questions in
[`evals/hand_tests.yaml`](../evals/hand_tests.yaml) against the 17 Northstar
documents (real gte-small embeddings, logged in as the demo users):

- **29 of 30** answerable questions have the right section in the top 5.
  The miss: "Tenant locked out late at night" (the handbook says
  "lockouts" and "let you in"; neither search connects them).
- **All 9** role, property and version checks pass: the current late fee
  (8%) wins over the retired one ($10/day), staff never see vendor rates or
  the Riverside lockbox procedure, and a Maple Court search never returns
  Riverside parking rules.
- **5 of 6** questions the documents don't answer get "no strong match"
  (pool hours, 401k, Wi-Fi, a football score, dress code). The miss:
  "Does Northstar pay tenants a referral bonus?" scores 0.903 against "Who
  pays for repairs", because it's about tenants and money. A similarity
  floor alone can't catch near-topic questions like this; phase 5's
  instructions (answer only from the returned text, say "not covered"
  otherwise) and the `verify_answer` tool are the next line of defence.

### Meaning vs keywords vs hybrid, same 30 questions, floor off

| Search | Right section in top 5 | Right section first |
|---|---|---|
| Meaning only | 29 (97%) | 28 (93%) |
| Keywords only | 26 (87%) | 22 (73%) |
| Hybrid (keyword weight 0.5) | 29 (97%) | 26 (87%) |
| Hybrid (keyword weight 1.0) | 28 (93%) | 25 (83%) |

Honest reading: on these 17 short, cleanly written documents, gte-small
alone is already very good, and keywords mostly add noise from everyday
words ("tenant", "how many"). That's why keywords get half weight. Hybrid
is kept because real company files have unit numbers, vendor names, form
codes and jargon that small embedding models blur, and the phase 4 test set
(about 50 questions, with more exact-term questions) decides the final
weights with a proper score.

### How the floor was chosen

Best meaning similarity per question, floor off:

- answerable questions: lowest 0.850, most above 0.86
- off-topic questions: 0.757 to 0.837 (plus the 0.903 near-topic miss)

0.84 sits between the two groups. gte-small squeezes all similarities into
roughly 0.75 to 0.95, so the gap is narrow; re-check it whenever the
documents or the model change (`hand_test.py --floor 0.85` tries another
value without changing the database).

## Knobs (all optional parameters of `match_chunks`)

| Parameter | Default | What it does |
|---|---|---|
| `match_count` | 8 | rows returned (max 50) |
| `filter_property_id` | none | that property + company-wide documents only |
| `min_similarity` | 0.84 | score floor; 0 turns it off |
| `keyword_weight` | 0.5 | keyword list's say in the merge |
| `semantic_weight` | 1.0 | meaning list's say in the merge |
| `rrf_k` | 60 | RRF smoothing; standard value from the RRF paper |
| `candidate_count` | 40 | how far down each list counts |

## Size limits

The meaning search compares against every allowed chunk exactly instead of
using the HNSW index. With a few thousand chunks that takes milliseconds and
never drops results because of the filters (an approximate index searched
before filtering can). Past roughly 100,000 chunks, switch to HNSW with
pgvector's iterative scans.
