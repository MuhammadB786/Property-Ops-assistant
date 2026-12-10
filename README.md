<div align="center">

# Corbel

**Every answer, backed by the page it came from.**

An AI operations assistant for property management teams. Staff ask about any
policy, procedure or lease and get the exact rule from the current document,
with the page it came from. Tenant maintenance requests become work orders
that a manager approves.

[**Try the live demo**](https://corbel-property-ops.vercel.app/?demo=admin) ·
[How it works](#how-it-works) ·
[Accuracy](#accuracy) ·
[Run it yourself](#run-it-yourself)

[![Retrieval score](https://github.com/MuhammadB786/property-ops-assistant/actions/workflows/retrieval.yml/badge.svg)](https://github.com/MuhammadB786/property-ops-assistant/actions/workflows/retrieval.yml)
![Accuracy 93%](https://img.shields.io/badge/accuracy-51%2F55%20(93%25)-2e7d32)
![Hosting: free tiers](https://img.shields.io/badge/hosting-free%20tiers-555)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776ab)
![Next.js](https://img.shields.io/badge/Next.js-static-000)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/ask-dark.png">
  <img alt="Corbel answering a late-fee question, with the highlighted source page beside the answer" src="docs/images/ask-light.png" width="100%">
</picture>

</div>

> The live demo opens straight into an admin account with fictional data
> ("Northstar Property Management"). Every company, tenant and document in
> this repo is made up.

## What it means for a property team

- **Fewer wrong answers to tenants.** Staff quote the current rule, not a memory of last year's.
- **Every answer can be checked.** One click shows the source page.
- **Nothing reaches a technician without a manager's approval.**

## Why Corbel

Property teams run on dozens of policies: late fees, pets, deposits, parking,
emergencies, vendor contracts. Each one has versions, property-specific
exceptions and rules about who may read it. When someone asks "what do we
charge?", a guess is worse than no answer.

Corbel answers only from your own documents, always shows its source, and
says "not covered" when the documents don't say.

## Features

| | |
|---|---|
| **Cited answers** | Every sentence links to the document, section and page it came from. Click a citation to see the source page with the quoted lines highlighted. |
| **Says when it doesn't know** | A score floor and a coverage check return "no strong match" instead of a made-up answer. |
| **Current versions only** | Upload a new version and the old one retires. Retired versions stay in the library for the record but never appear in answers. |
| **Property-aware** | Asks about Maple Court get Maple Court's rules, plus the company-wide ones. |
| **Role-based access** | Staff, managers and admins see only what they're allowed to, enforced by row-level security in the database, not by the app. |
| **PDF and Word upload** | Files are split by section with page numbers kept, embedded, and searchable seconds later. Scanned PDFs are flagged for OCR. |
| **Work-order approvals** | Tenant requests are triaged by the urgency rules in the emergency procedure, then wait for a manager to approve or reject, from the app or from an email. |
| **Morning digest** | Every weekday at 7 a.m., an automated email lists open emergencies and overdue work orders. |
| **Also works inside Claude Desktop** | Claude gets the same search through a connector (an MCP server), plus a check that every cited number really appears in its source. |

<table>
  <tr>
    <td width="50%"><img src="docs/images/documents.png" alt="Document library with versions, properties and who can read each document"><br><sub><b>Document library.</b> Versions, properties and access in one place.</sub></td>
    <td width="50%"><img src="docs/images/work-orders.png" alt="Work order detail in dark mode showing an emergency water leak and the rule that made it an emergency"><br><sub><b>Work orders.</b> Each one shows the rule that set its urgency.</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/images/no-match.png" alt="Corbel saying no strong match for a question the documents don't cover"><br><sub><b>No guessing.</b> Questions the documents don't cover get a clear "not covered".</sub></td>
    <td width="50%"><img src="docs/images/sign-in.png" alt="Corbel sign-in page"><br><sub><b>Sign in.</b> Staff accounts only; public sign-up is off.</sub></td>
  </tr>
</table>

## How it works

```mermaid
flowchart LR
    subgraph People
        Staff["Staff and managers"]
        Tenant["Tenant"]
    end

    subgraph Vercel["Vercel (free)"]
        Web["Web app<br/>Next.js static site"]
        API["API<br/>FastAPI function"]
    end

    subgraph Supabase["Supabase (free)"]
        DB[("Postgres + pgvector<br/>row-level security")]
        Files[("Storage<br/>original PDFs and Word files")]
        Embed["Edge Function<br/>gte-small embeddings"]
    end

    subgraph Laptop["On the user's computer"]
        Claude["Claude Desktop"]
        MCP["MCP server"]
        N8N["n8n<br/>request form, approvals, digest"]
    end

    Staff --> Web --> API
    Staff --> Claude --> MCP
    API -- "acts as the signed-in user" --> DB
    MCP -- "signs in as a staff login" --> DB
    API --> Embed
    MCP --> Embed
    API --> Files
    Tenant --> N8N -- "intake" --> API
    N8N -- "approval email" --> Staff
```

1. **Ingest.** A PDF or Word file is split by section (not by character
   count). Each chunk keeps its heading path and page numbers and is embedded
   with gte-small in a Supabase Edge Function.
2. **Search.** `match_chunks` runs a meaning search (pgvector) and a keyword
   search (Postgres full text, rare words weighted higher) over the current
   documents the asker may read, and merges them with reciprocal rank fusion.
   Weak matches are dropped, so the assistant can say "not covered".
3. **Answer.** The web app quotes the matching sentences directly. In Claude
   Desktop, Claude writes the answer from the retrieved sections and
   `verify_answer` checks it before it's sent: every cited source must have
   been retrieved, and every number must appear in the text it cites.
4. **Act.** Work orders are created only as *pending review*. Logins can
   change them only through two database functions that check the role, the
   property and the lifecycle.

Security is in the database, not the app: the API and the MCP server act as
the signed-in person with the publishable key, so row-level security decides
what every page and every answer can contain. Uploads are checked as the
person first, then saved by the server. If you can't read a document,
no piece of it can turn up in your results.

| Role | Reads | Writes |
|---|---|---|
| Staff | company-wide documents and their own properties' documents marked for staff | work-order drafts, always pending review |
| Manager | the same, plus manager-only documents | documents for their own properties; approve, reject and assign work orders |
| Admin | everything | everything, including roles and property assignments |

## Accuracy

A 55-question test set in [`evals/questions.yaml`](evals/questions.yaml)
covers direct lookups, answers that need two documents, property-specific
rules, traps where a retired policy must not leak in, questions the
documents don't cover, and role checks. GitHub Actions runs it on every push
against a throwaway Supabase built from this repo, and fails below 90%.

**Score: 51 of 55 (93%). No outdated policy and no restricted document
leaked into any result.**

- The right section is in the top 5 for 43 of 44 answerable questions.
- Every outdated-version trap and every role check passes.
- All 8 questions the documents don't cover are flagged: the search catches 6, and a coverage warning catches the other 2.
- `verify_answer` accepts 38 of 38 correct drafts and rejects 38 of 38 with a changed number.

| Search mode | Score | Right section in top 5 | Right section first |
|---|---|---|---|
| Meaning only (vector) | 52/55 (95%) | 44/44 | 38/44 |
| Keywords only | 50/55 (91%) | 42/44 | 33/44 |
| **Hybrid (default)** | **51/55 (93%)** | **43/44** | **38/44** |

Meaning-only scores one question higher on these short sample documents.
Hybrid is still the default because its keyword half lets exact names, unit
numbers and vendor names through the "not covered" floor (for example,
"When do we call ClearDry?" scores only 0.79 on meaning alone). Details and
the misses: [docs/search.md](docs/search.md#phase-4-test-set-results).

## Run it yourself

**Just looking?** Open the [live demo](https://corbel-property-ops.vercel.app/?demo=admin).
Swap `admin` for `manager` or `staff` to see how access changes.

**Your own copy** (Windows, about 20 minutes, all free tiers):

1. [Set up Supabase and load the sample documents](docs/setup.md)
2. [Run the web app on your laptop](web/README.md)
3. [Connect Claude Desktop](docs/mcp.md)
4. [Turn on work orders and n8n](docs/work-orders.md)
5. [Host it free on Vercel and Supabase](deploy/README.md)

Secrets live in `.env` (see [`.env.example`](.env.example)), which is never
committed. The web app only ever receives the Supabase address and the
publishable key.

## For engineers

### Tech stack

| Layer | Technology |
|---|---|
| Web app | Next.js (static export), TypeScript |
| API | FastAPI on Vercel Python functions |
| Database | Supabase Postgres, pgvector, full-text search, row-level security |
| Embeddings | gte-small in a Supabase Edge Function |
| Files | Supabase Storage (private bucket) |
| AI answers | Claude Desktop through an MCP server (official Python `mcp` SDK) |
| Automation | n8n (tenant request form, approval emails, morning digest) |
| Testing | pytest, pgTAP (row-level security and search), retrieval eval in GitHub Actions |
| Hosting | Vercel Hobby and Supabase free plans; no server to maintain and no per-question AI cost (answers run in Claude Desktop) |

### Project layout

```
web/            Next.js web app: ask, documents, upload, work orders
backend/        ingestion, search, the FastAPI API, work-order intake
mcp_server/     MCP server for Claude Desktop
supabase/       migrations, seed data, row-level security and search tests
n8n/            exported workflows: tenant request form, morning digest
evals/          55-question accuracy test set and answer checks
seed/           the fictional Northstar documents (source text, PDF and Word)
scripts/        setup, ingestion, evaluation and Claude Desktop installer
deploy/         free hosting on Vercel and Supabase
docs/           setup guides and design notes
tests/          Python tests (uv run pytest)
```

### Build log

Built in nine phases, each a reviewed pull request.

| Phase | What | State |
|---|---|---|
| 1 | Schema, logins and roles, row-level security | Done |
| 2 | PDF and Word ingestion, page-aware chunking, versions | Done |
| 3 | Hybrid search with a "not covered" floor | Done |
| 4 | 55-question accuracy test set in CI | Done |
| 5 | MCP server and cited answers in Claude Desktop | Done |
| 6 | Web app | Done |
| 7 | Free hosting on Vercel and Supabase | Live |
| 8 | Work orders, n8n approvals and digest | Built |
| 9 | Hardening and write-up | Next |

Design notes: [ingestion](docs/ingestion.md) · [search](docs/search.md) ·
[MCP server](docs/mcp.md) · [work orders](docs/work-orders.md) ·
[hosting](deploy/README.md) · [demo script](docs/demo-script.md)
