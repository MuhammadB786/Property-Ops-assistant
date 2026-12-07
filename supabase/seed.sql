-- Fictional seed data: Northstar Property Management (not a real company).
-- Logins are created separately by scripts/seed_users.py, because Supabase
-- Auth should create users, not raw SQL. That script also assigns people to
-- properties.
--
-- Fixed ids make the RLS tests and scripts easy to read.

insert into public.properties (id, name, address, city, unit_count) values
  ('11111111-1111-1111-1111-111111111111', 'Maple Court Apartments', '2400 Maple Ave',      'Minneapolis', 48),
  ('22222222-2222-2222-2222-222222222222', 'Riverside Townhomes',    '815 Shepard Rd',      'St. Paul',    24),
  ('33333333-3333-3333-3333-333333333333', 'Cedar Ridge Duplexes',   '9100 Cedar Ridge Dr', 'Bloomington', 16)
on conflict (id) do nothing;

-- Documents are no longer seeded here. Phase 2 loads real (fictional)
-- Northstar files from seed/documents/ with:  uv run scripts/ingest_seed.py
