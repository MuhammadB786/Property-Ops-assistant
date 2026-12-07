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
   Keywords get weight 0.25, meaning 1.0 (settled by the phase 4 test set,
   see below).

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
words ("tenant", "how many"). Phase 3 gave keywords half weight and left
the final value to the phase 4 test set (next section), which lowered it
to 0.25. With 0.25 the hand test reads 29 top 5, 27 first.

### How the floor was chosen

Best meaning similarity per question, floor off:

- answerable questions: lowest 0.850, most above 0.86
- off-topic questions: 0.757 to 0.837 (plus the 0.903 near-topic miss)

0.84 sits between the two groups. gte-small squeezes all similarities into
roughly 0.75 to 0.95, so the gap is narrow; re-check it whenever the
documents or the model change (`hand_test.py --floor 0.85` tries another
value without changing the database).

## Phase 4 test set results

[`evals/questions.yaml`](../evals/questions.yaml) holds 55 new questions
(not the phase 3 ones, so the score isn't measured on the questions the
search was tuned on):

| Type | Questions | What passing means |
|---|---|---|
| Direct lookups | 25 | the right section is in the top 5 (5 of these use exact names: CenterPoint, ClearDry, Northwind, Capitol City Towing, "Rejected") |
| Two-document answers | 8 | a section from EACH of two documents is in the top 5 |
| Property-specific rules | 7 | the property's own rule comes back (Maple Court pets, Riverside parking), or the other property's rules stay out |
| Outdated-version traps | 5 | the 2026 rent policy answers, and no 2024 text ("$10 per day", "$35 fee", "personal check") is in the top 5 |
| Not covered | 8 | "no strong match" |
| Role checks | 2 | staff never see a manager-only document |

Each question also lists `key_facts` (for example "$116" for a $1,450 late
rent). The score script checks they appear in the top 5 chunks' text
(59 of 61 do); phase 7 checks Claude's written answers against the same
facts.

Run it:

```powershell
uv run scripts/eval_retrieval.py             # the score, failures listed
uv run scripts/eval_retrieval.py -v          # every question
uv run scripts/eval_retrieval.py --compare   # the table below
```

### Score with the database defaults: 51 of 55 (93%)

| Type | Pass |
|---|---|
| Direct lookups | 24/25 |
| Two-document answers | 7/8 |
| Property-specific rules | 7/7 |
| Outdated-version traps | 5/5 |
| Not covered | 6/8 |
| Role checks | 2/2 |

The four misses:

- **"Can a tenant list their apartment on Airbnb?"** The meaning search puts
  the lease's subletting clause first, but that clause shares no words with
  the question ("home-sharing", not "Airbnb"), while many chunks share
  "tenant" and "list". Any keyword weight pushes it out of the top 5.
  Meaning-only gets it.
- **"Locked out after hours: what do we charge, and what does the locksmith
  charge us?"** The handbook's $75 fee comes first; the vendor rate table
  ($85 per lockout) doesn't make the top 5 in meaning or hybrid search, only
  keywords-only. Phase 5 can ask the search twice for two-part questions.
- **"How many vacation days do maintenance techs get?"** (0.855) and **"Can
  tenants pay rent in Bitcoin?"** (0.874) are near-topic: they sound like
  maintenance and rent questions. Same lesson as phase 3's referral bonus:
  a similarity floor can't catch these, the phase 5 instructions and
  `verify_answer` must.

### Settling the keyword weight

Same 55 questions, same floor, only the merge changes:

| Search | Score (all questions) | Right section in top 5 | Right section first | MRR |
|---|---|---|---|---|
| Meaning only (vector) | 52/55 (95%) | 44/44 (100%) | 38/44 (86%) | 0.93 |
| Keywords only | 50/55 (91%) | 42/44 (95%) | 33/44 (75%) | 0.84 |
| Hybrid, keyword weight 0.25 | 51/55 (93%) | 43/44 (98%) | 38/44 (86%) | 0.92 |
| Hybrid, keyword weight 0.5 | 51/55 (93%) | 43/44 (98%) | 38/44 (86%) | 0.92 |
| Hybrid, keyword weight 0.75 | 51/55 (93%) | 43/44 (98%) | 38/44 (86%) | 0.92 |
| Hybrid, keyword weight 1.0 | 51/55 (93%) | 43/44 (98%) | 36/44 (82%) | 0.89 |

MRR (mean reciprocal rank) scores 1 for first place, 1/2 for second and so
on, averaged; 1.0 would mean the right section is always first.

On the phase 3 hand tests, 0.25 gets 27 first places, 0.5 gets 26 and 1.0
gets 25. Decision: **keyword weight 0.25**
(migration `20261208000100_keyword_weight.sql`). Why not 0, since meaning
only scores a question higher?

- The keyword search also powers the floor's "every word matches" rule.
  "When do we call ClearDry?" has a meaning score of just 0.791, below the
  0.84 floor; it passes only because a chunk contains every word. Without
  keyword search, the assistant would say "not covered" for exact names
  gte-small doesn't know.
- Hybrid helps where words are specific: "new HVAC vendor at Riverside"
  and "a dog and a cat at Maple Court" move from second to first place with
  keywords on (and "Is no hot water urgent?" too, at weight 0.5).
- The one-question gap is the Airbnb case above, and real files (unit
  numbers, vendor names, form codes) lean toward keywords more than these
  clean fictional ones.

Also tried, and rejected as overfitting: shrinking `candidate_count` to 5
lifts the test set to 40 first places but drops the hand tests to 25. The
floor stays at 0.84: 0.85 changes nothing, 0.86 catches the vacation-day
question but loses two answerable ones.

### Continuous integration

`.github/workflows/retrieval.yml` runs on every push. It starts a local
Supabase inside the GitHub runner from the repo's migrations and seed, runs
the unit and database tests, creates the demo logins, loads the 17 seed
documents with the real gte-small model (cached between runs), and runs
`eval_retrieval.py --compare`. The score and the comparison table appear on
the run's Summary page; the run fails if the score drops below 90%. No
secrets: it never touches the hosted project.

## Knobs (all optional parameters of `match_chunks`)

| Parameter | Default | What it does |
|---|---|---|
| `match_count` | 8 | rows returned (max 50) |
| `filter_property_id` | none | that property + company-wide documents only |
| `min_similarity` | 0.84 | score floor; 0 turns it off |
| `keyword_weight` | 0.25 | keyword list's say in the merge (was 0.5 in phase 3) |
| `semantic_weight` | 1.0 | meaning list's say in the merge |
| `rrf_k` | 60 | RRF smoothing; standard value from the RRF paper |
| `candidate_count` | 40 | how far down each list counts |

## Size limits

The meaning search compares against every allowed chunk exactly instead of
using the HNSW index. With a few thousand chunks that takes milliseconds and
never drops results because of the filters (an approximate index searched
before filtering can). Past roughly 100,000 chunks, switch to HNSW with
pgvector's iterative scans.
