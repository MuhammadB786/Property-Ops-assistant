# Setup (Windows, free tiers)

About 20 minutes the first time.

## 1. Install tools

| Tool | Why | Install |
|---|---|---|
| Git | the repo | <https://git-scm.com/download/win> |
| Node.js 20+ | runs the Supabase CLI through `npx` | <https://nodejs.org> (LTS) |
| uv | runs the Python scripts with the right packages | PowerShell: `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 \| iex"` |
| Docker Desktop (optional) | only for a fully local Supabase | <https://www.docker.com/products/docker-desktop/> |

uv installs Python for you if needed. Check with `git --version`, `node --version`, `uv --version`.

## 2. Create the free Supabase project

1. Sign up at <https://supabase.com> and create a **new project** on the free plan.
   Name it `property-ops-assistant`, pick the region closest to you (US East or
   US Central), and save the database password somewhere safe.
2. **Turn off public sign-up:** Authentication > Sign In / Providers > uncheck
   *Allow new users to sign up*. Staff logins are created by an admin only.
   (Even if this were left on, new logins start inactive and see nothing.)
3. Copy the **project ref** from the dashboard URL
   (`https://supabase.com/dashboard/project/<project-ref>`).

## 3. Put the schema and seed data in the project

From inside the repo folder (the one with `README.md`). If PowerShell says
"running scripts is disabled", run this once first:
`Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`

```powershell
npx supabase login
npx supabase link --project-ref <project-ref>
npx supabase db push --remote --include-seed
```

`--remote` matters: Supabase CLI 3 targets a local Docker copy unless told
otherwise. `db push` runs the two migrations in `supabase/migrations/` in order, then
`supabase/seed.sql` (three fictional properties and seven placeholder
documents). It asks for the database password from step 2.

## 4. Fill in `.env`

```powershell
copy .env.example .env
```

From Project Settings > API Keys, paste the project URL, the **publishable**
key and the **secret** key, and choose a long `DEMO_USER_PASSWORD`. `.env` is
git-ignored; never commit it.

## 5. Create the demo logins and run the phase 1 check

```powershell
uv run scripts/seed_users.py
uv run scripts/check_rls.py
```

`seed_users.py` creates four fictional logins (admin, a Maple Court manager,
a Maple Court staff member, a Riverside staff member), activates them and
assigns them to properties. `check_rls.py` then logs in as each one through
the public API and checks what they can see and change.

Phase 1 is done when every line says `PASS`:

```
PASS  manager.maple@example.com      (manager)
PASS  staff.maple@example.com        (staff)
PASS  staff.riverside@example.com    (staff)
PASS  admin@example.com              (admin)
PASS  (not logged in)                sees 0 documents
```

## 6. Phase 2: load the documents

From the repo folder. The first command applies the phase 2 migration (skip it
if the Supabase GitHub integration already applied it when the pull request
was merged; running it again is harmless).

```powershell
npx supabase db push --remote
uv sync
uv run scripts/ingest_seed.py
uv run scripts/check_rls.py
```

- `uv sync` installs the new packages, including PyTorch for the embedding
  model (about 1 GB on Windows, once).
- `ingest_seed.py` loads the 17 fictional Northstar files from
  `seed/documents/`. The first file also downloads the gte-small model (about
  70 MB, cached afterwards). Expect "Done: 17 of 17 files OK." Running it
  again just says each file was already uploaded.
- `check_rls.py` should print five `PASS` lines again. It now also checks
  that each login can download the original files of the documents it may
  read, and no others.

In the Supabase dashboard you should now see 17 files under Storage >
documents, and rows in the `documents` and `chunks` tables.

### Adding your own files

See how a file will be cut up, without saving anything (no `.env` needed):

```powershell
uv run scripts/ingest.py "C:\path\to\file.pdf" --type policy --audience staff --dry-run
```

Then add it for real. Leave out `--property` for company-wide documents:

```powershell
uv run scripts/ingest.py "C:\path\to\file.pdf" --type policy --audience tenant --title "Maple Court pool rules" --property "Maple Court Apartments" --effective-date 2026-03-01
```

A file with the same title (and property) as an existing document becomes its
next version. Accepted: text PDFs, `.docx`, `.md`, `.txt`. See
[ingestion.md](ingestion.md) for how files are split.

### Tests

```powershell
uv run pytest
```

The extraction and chunking tests run offline. The database tests in
`tests/test_ingest_db.py` are skipped unless `RUN_DB_TESTS=1` is set; point
them at a local Supabase (they write and delete test documents).

### Retrieval score (phase 4)

```powershell
uv run scripts/eval_retrieval.py
```

Scores the search against the 55 questions in `evals/questions.yaml`, logged
in as the demo users. Read-only, so it is safe against the hosted project.
GitHub Actions runs the same script on every push (repo > Actions >
"Retrieval score" > a run > Summary shows the score).

## 7. Phase 5: Claude Desktop

See [mcp.md](mcp.md): six steps, about 10 minutes.

## Optional: fully local Supabase (needs Docker Desktop running)

```powershell
npx supabase start      # first run downloads several GB of images
npx supabase db reset   # migrations + seed
npx supabase test db    # the 45 pgTAP tests (row-level security and search)
npx supabase status     # local URL and keys for a local .env
npx supabase stop
```

## Adding a real staff member later

Supabase dashboard > Authentication > Add user (with "Auto confirm"), then in
the SQL editor:

```sql
update profiles set is_active = true, role = 'staff' where email = 'name@company.com';
insert into property_staff (property_id, user_id)
select p.id, pr.id from properties p, profiles pr
where p.name = 'Maple Court Apartments' and pr.email = 'name@company.com';
```

Phase 6's web app gives admins a screen for this.
