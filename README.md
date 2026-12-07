# Property ops assistant

An AI operations assistant for a property management company. Staff upload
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
| 4 | Accuracy test set and CI | Not started |
| 5 | MCP server and cited answers in Claude Desktop | Not started |
| 6 | Web app | Not started |
| 7 | Deployment | Not started |
| 8 | Work orders and n8n | Not started |
| 9 | Hardening and write-up | Not started |

## Layout

```
supabase/       migrations, seed data, row-level security tests
scripts/        demo-user setup and the RLS check against a real project
backend/        ingestion (phase 2) and search (phase 3); FastAPI endpoints (phases 6, 8)
mcp_server/     MCP server for Claude Desktop (phase 5)
web/            web app (phase 6)
n8n/            exported workflows (phase 8)
seed/           fictional Northstar documents: source text and generated PDF/Word files
evals/          hand-tested search questions (phase 3); accuracy test set (phase 4)
deploy/         Docker Compose and Caddy (phase 7)
docs/           setup guides and design notes
tests/          extraction, chunking and ingestion tests (uv run pytest)
```

## Documents (phase 2)

Staff add PDFs, Word files, Markdown or text. Each file is split into chunks
by section (not by character count), each chunk keeps its heading path and
page numbers, and a new file with the same title becomes the next version and
retires the old one. Scanned PDFs are flagged "needs OCR". Embeddings come
from gte-small running on your own computer, so ingestion is free.

How and why: [docs/ingestion.md](docs/ingestion.md).

## Search (phase 3)

`match_chunks` runs a meaning search (pgvector) and a keyword search
(Postgres full text, rare words weighted higher) over the current versions
of the documents the asker may read, merges them with reciprocal rank
fusion, and returns nothing when there's no strong match, so the assistant
can say "not covered" instead of guessing. On 30 hand-tested questions the
right section is in the top 5 for 29.

How, why, and the numbers: [docs/search.md](docs/search.md).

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
