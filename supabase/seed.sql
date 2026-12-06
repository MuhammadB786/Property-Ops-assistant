-- Fictional seed data: Northstar Property Management (not a real company).
-- Logins are created separately by scripts/seed_users.py, because Supabase
-- Auth should create users, not raw SQL. That script also assigns people to
-- properties.
--
-- Fixed ids make the RLS tests and scripts easy to read.
-- Phase 2 replaces the placeholder documents and chunks with real files.

insert into public.properties (id, name, address, city, unit_count) values
  ('11111111-1111-1111-1111-111111111111', 'Maple Court Apartments', '2400 Maple Ave',      'Minneapolis', 48),
  ('22222222-2222-2222-2222-222222222222', 'Riverside Townhomes',    '815 Shepard Rd',      'St. Paul',    24),
  ('33333333-3333-3333-3333-333333333333', 'Cedar Ridge Duplexes',   '9100 Cedar Ridge Dr', 'Bloomington', 16)
on conflict (id) do nothing;

insert into public.documents
  (id, title, doc_type, audience, property_id, min_role, version, is_current, effective_date, status)
values
  -- Company-wide, every staff member can read
  ('d0000000-0000-0000-0000-000000000001', 'Tenant handbook',               'policy',    'tenant', null, 'staff',   1, true,  '2026-01-01', 'ready'),
  -- Two versions of the same policy: v1 is retired, v2 is current
  ('d0000000-0000-0000-0000-000000000002', 'Rent and late fee policy',      'policy',    'tenant', null, 'staff',   1, false, '2024-01-01', 'ready'),
  ('d0000000-0000-0000-0000-000000000003', 'Rent and late fee policy',      'policy',    'tenant', null, 'staff',   2, true,  '2026-01-01', 'ready'),
  -- Company-wide, managers only
  ('d0000000-0000-0000-0000-000000000004', 'Vendor rates and contracts',    'policy',    'staff',  null, 'manager', 1, true,  '2026-03-01', 'ready'),
  -- Property-specific
  ('d0000000-0000-0000-0000-000000000005', 'Maple Court pet rules',         'policy',    'tenant', '11111111-1111-1111-1111-111111111111', 'staff',   1, true, '2026-02-01', 'ready'),
  ('d0000000-0000-0000-0000-000000000006', 'Riverside parking rules',       'policy',    'tenant', '22222222-2222-2222-2222-222222222222', 'staff',   1, true, '2026-02-01', 'ready'),
  ('d0000000-0000-0000-0000-000000000007', 'Riverside vendor key access',   'procedure', 'vendor', '22222222-2222-2222-2222-222222222222', 'manager', 1, true, '2026-02-01', 'ready')
on conflict (id) do nothing;

-- One placeholder chunk per document (no embeddings yet; phase 2 adds them).
insert into public.chunks (document_id, chunk_index, section_path, page_start, page_end, content)
select d.id, 0, d.title || ' > Overview', 1, 1, 'Placeholder text for ' || d.title || '.'
from public.documents d
where d.id::text like 'd0000000-%'
on conflict (document_id, chunk_index) do nothing;
