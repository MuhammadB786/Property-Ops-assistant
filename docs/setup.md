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

## Optional: fully local Supabase (needs Docker Desktop running)

```powershell
npx supabase start      # first run downloads several GB of images
npx supabase db reset   # migrations + seed
npx supabase test db    # the 29 pgTAP row-level security tests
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
