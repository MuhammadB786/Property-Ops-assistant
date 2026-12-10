# Corbel: property ops assistant

[![Retrieval score](https://github.com/MuhammadB786/property-ops-assistant/actions/workflows/retrieval.yml/badge.svg)](https://github.com/MuhammadB786/property-ops-assistant/actions/workflows/retrieval.yml)

Corbel is an AI operations assistant for a property management company. Staff upload
their real policies and procedures, ask questions in Claude Desktop, and get
answers that cite the exact document, section and page. Tenant maintenance
requests become work orders that a person approves.

Everything runs on free tiers. Answers come from Claude Desktop calling this
project's MCP server, so nothing calls the Claude API.

All data in this repo is fictional ("Northstar Property Management").

## Status

| Phase | What | State |
|---|---|---|
| 1 | Foundation: schema, logins and roles, row-level security, local setup | Done |
| 2 | Ingestion: PDF and Word upload, page-aware chunking, embeddings, versions | Done |
| 3 | Hybrid search (`match_chunks`): meaning + keywords, filters, score floor | Done |
| 4 | Accuracy test set and CI | Done |
| 5 | MCP server and cited answers in Claude Desktop | Done |
| 6 | Web app: login, upload, document library, search, approval queue | Done |
| 7 | Hosting, free: web app and API on Vercel, embeddings in a Supabase Edge Function | Built, waiting on secret keys in Vercel |
| 8 | Work orders and n8n: tenant form, urgency rules, approval email and queue, morning digest | Built, testing on laptop |
| 9 | Hardening and write-up | Not started |

## Layout

```
supabase/       migrations, seed data, row-level security tests
scripts/        demo-user setup and the RLS check against a real project
backend/        ingestion (phase 2), search (phase 3), the web app's FastAPI API (phase 6), work-order intake (phase 8)
mcp_server/     MCP server for Claude Desktop: search, whole documents, answer checks (phase 5)
web/            Next.js web app: login, search, library, upload, approvals (phase 6)
n8n/            exported workflows: tenant request form, morning digest (phase 8)
seed/           fictional Northstar documents: source text and generated PDF/Word files
evals/          hand-tested search questions (phase 3); 55-question accuracy test set (phase 4); answer check (phase 5)
deploy/         how the app is hosted for free on Vercel + Supabase (phase 7)
docs/           setup guides and design notes
tests/          extraction, chunking and ingestion tests (uv run pytest)
.github/        GitHub Actions: the retrieval score on every push
```

## Documents (phase 2)

Staff add PDFs, Word files, Markdown or text. Each file is split into chunks
by section (not by character count), each chunk keeps its heading path and
page numbers, and a new file with the same title becomes the next version and
retires the old one. Scanned PDFs are flagged "needs OCR". Embeddings come
from gte-small, which Supabase runs for free in an Edge Function (phase 7;
before that it ran on your own computer with PyTorch, giving identical
vectors).

How and why: [docs/ingestion.md](docs/ingestion.md).

## Hosting (phase 7)

The web app and its API run on Vercel's free plan, and gte-small runs in a
Supabase Edge Function, so there's no server to look after and no PyTorch
anywhere in production. How, limits, and settings: [deploy/README.md](deploy/README.md).

## Search (phase 3)

`match_chunks` runs a meaning search (pgvector) and a keyword search
(Postgres full text, rare words weighted higher) over the current versions
of the documents the asker may read, merges them with reciprocal rank
fusion, and returns nothing when there's no strong match, so the assistant
can say "not covered" instead of guessing. On 30 hand-tested questions the
right section is in the top 5 for 29.

How, why, and the numbers: [docs/search.md](docs/search.md).

## Accuracy (phase 4)

55 questions in [`evals/questions.yaml`](evals/questions.yaml), each with
the section that answers it and the key facts a correct answer must contain:
direct lookups, answers that need two documents, property-specific rules,
traps where a retired policy version must not leak in, questions the
documents don't cover (the search must say "no strong match") and role
checks. [`scripts/eval_retrieval.py`](scripts/eval_retrieval.py) scores the
search against them with no AI involved, and GitHub Actions runs it on every
push against a throwaway Supabase built from this repo.

**Current score: 51 of 55 (93%).** The right section is in the top 5 for 43
of 44 answerable questions, every outdated-version trap and role check
passes, and 6 of 8 uncovered questions get "no strong match".

Meaning-only vs keywords-only vs hybrid, same 55 questions, same floor:

| Search | Score (all questions) | Right section in top 5 | Right section first | MRR |
|---|---|---|---|---|
| Meaning only (vector) | 52/55 (95%) | 44/44 (100%) | 38/44 (86%) | 0.93 |
| Keywords only | 50/55 (91%) | 42/44 (95%) | 33/44 (75%) | 0.84 |
| **Hybrid, keyword weight 0.25 (default)** | 51/55 (93%) | 43/44 (98%) | 38/44 (86%) | 0.92 |
| Hybrid, keyword weight 0.5 | 51/55 (93%) | 43/44 (98%) | 38/44 (86%) | 0.92 |
| Hybrid, keyword weight 1.0 | 51/55 (93%) | 43/44 (98%) | 36/44 (82%) | 0.89 |

Plain reading: on these clean, short documents the meaning search alone is
already as good as hybrid, and slightly better. Hybrid stays because its
keyword half is what lets exact names through the "no strong match" floor
("When do we call ClearDry?" scores only 0.79 on meaning), and real company
files are full of unit numbers, vendor names and form codes. Details and
the misses: [docs/search.md](docs/search.md#phase-4-test-set-results).

## Cited answers in Claude Desktop (phase 5)

Claude Desktop calls this project's MCP server (`mcp_server/`, official
Python `mcp` SDK) with three read-only tools: `search_policies` returns the
best sections, each with a source id like `[S26]`, its document, section and
page; `get_document` reads a whole document; `verify_answer` checks Claude's
draft before it's sent: every cited id must really have been retrieved, and
every number must appear in the text it cites. The server signs in as a
staff login, never with the secret key, so Claude sees only what that
person may read.

On the 55 test questions: all 8 that the documents don't cover are caught
(the search's "no strong match", plus a warning when a question word like
"Bitcoin" appears in no document at all), and verify_answer accepts 38 of
38 correct drafts and rejects 38 of 38 with a changed number.

Setup in 6 steps and how it works: [docs/mcp.md](docs/mcp.md). By-hand
answer check: [evals/answer_check.md](evals/answer_check.md).

## Web app (phase 6)

Staff log in, search the policies (each result shows its source id, section,
page and property), browse the document library with old versions kept, and
managers upload PDFs and Word files with their details: document type,
audience, property, effective date and who may read it. A new upload is
searchable a few seconds later. Managers approve or reject work orders in
the approval queue (phase 8).

It is a Next.js static site plus a FastAPI backend. The backend acts as the
logged-in person, so row-level security decides what each page shows, and
uploads go through the same phase 1 rule (managers for their own properties,
admins anywhere).

Run it, and how it works: [web/README.md](web/README.md).

## Work orders and n8n (phase 8)

A tenant fills in a maintenance form (n8n). The API matches the request
against the urgency rules in the emergency procedure (gas smell, water leak,
no heat in winter, ...), saves a work order as **pending review** with the
rule it matched and that rule's source id, and n8n emails the approver.
They approve or reject from the email or the approval queue; a rejection
needs a reason. Every weekday at 7:00 a.m. n8n emails a digest of open
emergencies and overdue work orders. In Claude Desktop, staff can look up a
unit, list work orders and draft new ones, always pending review.

Units, tenants and work orders are a small CRM in Supabase with the same
row-level security as documents. Logins can only change work orders through
two database functions that check the role, the property and the lifecycle.

How it works and how to run it: [docs/work-orders.md](docs/work-orders.md).

## Who can see what (phase 1)

Only company staff log in. Every login has one role:

| Role | Reads | Writes |
|---|---|---|
| staff | properties they're assigned to; company-wide documents and their properties' documents marked for staff | nothing |
| manager | the same, plus documents marked manager-only | documents for their own properties |
| admin | everything | everything, including roles and property assignments |

Search chunks follow their document: if you can't read a document, no piece of
it can turn up in your search results. Logged-out visitors see nothing.

Rules: [`supabase/migrations/20261206000200_row_level_security.sql`](supabase/migrations/20261206000200_row_level_security.sql).
Tests: [`supabase/tests/rls.test.sql`](supabase/tests/rls.test.sql) (29 checks) and [`supabase/tests/search.test.sql`](supabase/tests/search.test.sql) (16 search checks).

## Getting started

See [docs/setup.md](docs/setup.md).
