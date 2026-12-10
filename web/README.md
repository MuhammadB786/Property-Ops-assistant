# Web app (phase 6)

Staff log in, search the policies, browse the document library, upload new
documents with their details, and (from phase 8) approve work orders.

Two parts run side by side:

| Part | What | Where |
|---|---|---|
| Web app | Next.js pages: login, search, library, upload, approval queue | `web/` (this folder), http://localhost:3000 |
| API | FastAPI: the web app's only door to the data | `backend/api/app.py`, http://localhost:8000 |

## How it fits together

```
browser ──login──▶ Supabase Auth (publishable key)
   │
   └─ every request, with the person's login token ─▶ FastAPI (backend/api)
                                                       │
         reads, search, downloads: AS THAT PERSON ─────┤──▶ Supabase (row-level security decides)
         uploads: database checks the person may add ──┘    then saved with the secret key
         it, then gte-small + the phase 2 pipeline
```

- **Login** is Supabase Auth in the browser. The API checks the token on
  every request and acts as that person, so row-level security from phase 1
  decides what they see. Nothing in the API re-implements those rules.
- **Upload** asks the database `can_upload_document` as the person (the
  phase 1 rule: admins anywhere, managers for their own properties, staff
  not at all), then runs the phase 2 pipeline: extract with pages, chunk by
  section, embed with gte-small, save, retire the old version. It is
  searchable as soon as the page says "Added".
- **Search** is phase 3's `match_chunks`, the same one Claude Desktop uses,
  shown with the source id, section, page and property.
- **Approval queue** (phase 8) lists work orders by status, most urgent
  first, with the urgency rule each one matched and its history. Managers
  and admins approve, reject (with a reason), assign and complete; staff
  see the queue. It refreshes every 30 seconds. See docs/work-orders.md.
- The web app is a **static site** (`npm run build` writes plain files to
  `web/out/`), so Vercel serves it as plain files with no Node server.

The web app reads `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` from the
repo's main `.env`. It never sees the secret key; only the API does.

## Run it on your laptop (Windows PowerShell)

You need Node.js once. If `node --version` already prints v20 or higher,
skip this box. Otherwise install it, then close and reopen PowerShell:

```powershell
winget install OpenJS.NodeJS.LTS
```

**Window 1: the API.** Open PowerShell in the repo folder and run:

```powershell
cd "$env:USERPROFILE\OneDrive\Desktop\property-ops-assistant"
uv sync
uv run uvicorn backend.api.app:app --port 8000
```

Leave it running. It takes about 10 seconds to load gte-small, then prints
`Application startup complete`.

**Window 2: the web app.** Open a second PowerShell window and run:

```powershell
cd "$env:USERPROFILE\OneDrive\Desktop\property-ops-assistant\web"
npm install
npm run dev
```

Then open http://localhost:3000 and log in with a demo login, for example
`manager.maple@example.com`, with the `DEMO_USER_PASSWORD` from your `.env`.

| Login | Can do |
|---|---|
| `admin@example.com` | everything, including company-wide uploads |
| `manager.maple@example.com` | upload for Maple Court; read and search |
| `staff.maple@example.com` | read and search Maple Court and company-wide |
| `staff.riverside@example.com` | read and search Riverside and company-wide |

To stop either window, click in it and press Ctrl+C.

## Try the "done" test

1. Log in as `manager.maple@example.com`, go to **Upload**, pick any PDF,
   Word, Markdown or text file, choose Maple Court Apartments, and press
   Upload. Wait for "Added ... searchable now".
2. Log out, log in as `staff.maple@example.com`, and search for something
   the file says. It should be the first result.
3. Log in as `staff.riverside@example.com` and run the same search. It must
   not appear: the file belongs to Maple Court.

## Tests

The API tests log in as the demo logins, upload a file, find it by search
and check who may do what. They write to the database, so point them at a
local Supabase, not the hosted one. GitHub Actions runs them on every push.

```bash
RUN_DB_TESTS=1 uv run pytest tests/test_api_db.py
```

The web app is checked with:

```powershell
cd web
npm run lint
npm test
npm run build
```

## Files

```
backend/api/app.py           the API: /api/me, /api/documents (list, upload, file),
                             /api/search, /api/work-orders
web/src/lib/supabase.ts      login (Supabase Auth in the browser)
web/src/lib/api.ts           calls the API with the login token
web/src/components/AppShell  sidebar, login check, who-am-I
web/src/app/login|search|library|upload|approvals   the pages
supabase/migrations/20261209000100_web_upload_check.sql   can_upload_document
tests/test_api_db.py         API tests against a real (local) Supabase
```

## Design system and screenshots

- Colours, type, spacing, radius, shadows and motion are CSS variables in `src/app/globals.css` (light in `:root`, dark in `.dark`), used through Tailwind classes such as `bg-surface` or `text-brass`. Small components live in `src/components/ui/`. The product name (Corbel) is set once in `src/lib/brand.ts`.
- Dark mode follows the computer's setting until someone picks Light or Dark in the user menu.
- `node scripts/screenshots.mjs <folder>` takes screenshots of every screen (desktop and phone, light and dark) from the built site in `out/`, with made-up data from `scripts/demo-fixtures.mjs`, so it needs no backend. It uses Playwright.
- The design and its review are in `docs/superpowers/specs/2026-12-10-web-redesign-*.md`; the CEO demo steps are in `docs/demo-script.md`.

## One-click demo logins

Set `WEB_DEMO_PASSWORD` (the shared password of the demo accounts) when building, for example as an environment variable on the Vercel web project. The login page then shows "Enter as Admin / Manager / Staff" buttons, and `/?demo=admin` (or `manager`, `staff`) signs in straight away. The password ends up in the public site, so use it only on a demo deployment with demo data. Leave it unset for a real deployment.
