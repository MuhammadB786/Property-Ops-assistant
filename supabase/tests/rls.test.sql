-- Row-level security tests (pgTAP).
-- Run with:  supabase test db        (local Supabase, needs Docker)
--      or:   scripts/local_pg/run_db_tests.sh   (plain Postgres, no Docker)
--
-- Everything happens inside one transaction that is rolled back, so the
-- test leaves no data behind. It makes its own users, properties and
-- documents (titles start with "T:") and only counts those, so it doesn't
-- care whether seed.sql was loaded.

begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;

select plan(29);

-- ---------------------------------------------------------------------------
-- Test data (as the database owner, which bypasses RLS)
-- ---------------------------------------------------------------------------
-- The on_auth_user_created trigger makes a 'staff' profile for each user.
insert into auth.users (id, email, raw_user_meta_data) values
  ('aaaaaaaa-0000-0000-0000-000000000001', 't.admin@example.com',   '{"full_name":"Test Admin"}'),
  ('aaaaaaaa-0000-0000-0000-000000000002', 't.manager@example.com', '{"full_name":"Test Manager"}'),
  ('aaaaaaaa-0000-0000-0000-000000000003', 't.staff.a@example.com', '{"full_name":"Test Staff A"}'),
  ('aaaaaaaa-0000-0000-0000-000000000004', 't.staff.b@example.com', '{"full_name":"Test Staff B"}'),
  ('aaaaaaaa-0000-0000-0000-000000000005', 't.pending@example.com', '{"full_name":"Test Pending"}');

-- Everyone but "pending" has been activated by an admin.
update public.profiles set is_active = true
  where id <> 'aaaaaaaa-0000-0000-0000-000000000005' and email like 't.%';
update public.profiles set role = 'admin'   where id = 'aaaaaaaa-0000-0000-0000-000000000001';
update public.profiles set role = 'manager' where id = 'aaaaaaaa-0000-0000-0000-000000000002';

insert into public.properties (id, name) values
  ('bbbbbbbb-0000-0000-0000-00000000000a', 'T: Property A'),
  ('bbbbbbbb-0000-0000-0000-00000000000b', 'T: Property B'),
  ('bbbbbbbb-0000-0000-0000-00000000000c', 'T: Property C');

-- Manager and Staff A work on A, Staff B works on B, nobody on C.
-- Pending is also assigned to A, to prove the assignment alone isn't enough.
insert into public.property_staff (property_id, user_id) values
  ('bbbbbbbb-0000-0000-0000-00000000000a', 'aaaaaaaa-0000-0000-0000-000000000005'),
  ('bbbbbbbb-0000-0000-0000-00000000000a', 'aaaaaaaa-0000-0000-0000-000000000002'),
  ('bbbbbbbb-0000-0000-0000-00000000000a', 'aaaaaaaa-0000-0000-0000-000000000003'),
  ('bbbbbbbb-0000-0000-0000-00000000000b', 'aaaaaaaa-0000-0000-0000-000000000004');

insert into public.documents (id, title, doc_type, audience, property_id, min_role) values
  ('cccccccc-0000-0000-0000-000000000001', 'T: Company handbook',     'policy', 'tenant', null,                                   'staff'),
  ('cccccccc-0000-0000-0000-000000000002', 'T: Company vendor rates', 'policy', 'staff',  null,                                   'manager'),
  ('cccccccc-0000-0000-0000-000000000003', 'T: A pet rules',          'policy', 'tenant', 'bbbbbbbb-0000-0000-0000-00000000000a', 'staff'),
  ('cccccccc-0000-0000-0000-000000000004', 'T: B parking rules',      'policy', 'tenant', 'bbbbbbbb-0000-0000-0000-00000000000b', 'staff'),
  ('cccccccc-0000-0000-0000-000000000005', 'T: C laundry rules',      'policy', 'tenant', 'bbbbbbbb-0000-0000-0000-00000000000c', 'staff'),
  ('cccccccc-0000-0000-0000-000000000006', 'T: A key access',         'procedure', 'vendor', 'bbbbbbbb-0000-0000-0000-00000000000a', 'manager');

insert into public.chunks (document_id, chunk_index, section_path, content)
select id, 0, title, 'chunk of ' || title from public.documents where title like 'T:%';

-- Views that only count this test's rows, so seed data doesn't matter.
-- security_invoker makes them run as the person querying, so RLS applies;
-- a normal view would run as its owner and skip RLS entirely.
create temp view t_props with (security_invoker = true) as select name  from public.properties where name  like 'T:%';
create temp view t_docs with (security_invoker = true) as select title from public.documents  where title like 'T:%';
create temp view t_chunks with (security_invoker = true) as
  select c.section_path as title from public.chunks c where c.section_path like 'T:%';
grant select on t_props, t_docs, t_chunks to authenticated, anon;

-- ---------------------------------------------------------------------------
-- Staff A: property A only, staff-level documents only
-- ---------------------------------------------------------------------------
set local role authenticated;
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-000000000003","role":"authenticated"}', true);

select results_eq('select name from t_props order by 1',
  $$values ('T: Property A'::text)$$,
  'staff A sees only property A');

select results_eq('select title from t_docs order by 1',
  $$values ('T: A pet rules'::text), ('T: Company handbook')$$,
  'staff A sees company-wide staff docs and property A docs only');

select results_eq('select title from t_chunks order by 1',
  $$values ('T: A pet rules'::text), ('T: Company handbook')$$,
  'staff A sees chunks only from documents it can read');

select results_eq('select count(*)::int from public.profiles',
  $$values (1)$$,
  'staff A sees only its own profile');

select results_eq('select count(*)::int from public.property_staff',
  $$values (1)$$,
  'staff A sees only its own property assignment');

select throws_ok(
  $$insert into public.documents (title, doc_type, audience, property_id, uploaded_by)
    values ('T: sneaky', 'policy', 'tenant', 'bbbbbbbb-0000-0000-0000-00000000000a',
            'aaaaaaaa-0000-0000-0000-000000000003')$$,
  '42501', null,
  'staff cannot add documents');

-- An UPDATE that no policy allows silently changes 0 rows.
select is_empty(
  $$update public.profiles set role = 'admin'
    where id = 'aaaaaaaa-0000-0000-0000-000000000003' returning id$$,
  'staff cannot promote itself to admin');

select is_empty(
  $$update public.documents set title = 'T: hacked' returning id$$,
  'staff cannot edit documents');

select is_empty(
  $$delete from public.documents returning id$$,
  'staff cannot delete documents');

select throws_ok(
  $$insert into public.chunks (document_id, chunk_index, section_path, content)
    values ('cccccccc-0000-0000-0000-000000000003', 9, 'T: x', 'x')$$,
  '42501', null,
  'staff cannot write chunks directly');

-- ---------------------------------------------------------------------------
-- Staff B: property B only
-- ---------------------------------------------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-000000000004","role":"authenticated"}', true);

select results_eq('select name from t_props order by 1',
  $$values ('T: Property B'::text)$$,
  'staff B sees only property B');

select results_eq('select title from t_docs order by 1',
  $$values ('T: B parking rules'::text), ('T: Company handbook')$$,
  'staff B cannot see property A documents');

-- ---------------------------------------------------------------------------
-- Pending: logged in and assigned to A, but not activated yet
-- ---------------------------------------------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-000000000005","role":"authenticated"}', true);

select is_empty('select * from t_props', 'inactive user sees no properties');
select is_empty('select * from t_docs',  'inactive user sees no documents');
select is_empty('select * from t_chunks','inactive user sees no chunks');

-- ---------------------------------------------------------------------------
-- Manager on A: adds manager-only docs, can write on A but not B or company-wide
-- ---------------------------------------------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-000000000002","role":"authenticated"}', true);

select results_eq('select title from t_docs order by 1',
  $$values ('T: A key access'::text), ('T: A pet rules'),
           ('T: Company handbook'), ('T: Company vendor rates')$$,
  'manager sees staff and manager docs for its property and company-wide');

select lives_ok(
  $$insert into public.documents (title, doc_type, audience, property_id, uploaded_by)
    values ('T: A new rule', 'policy', 'tenant', 'bbbbbbbb-0000-0000-0000-00000000000a',
            'aaaaaaaa-0000-0000-0000-000000000002')$$,
  'manager can add a document to its own property');

select throws_ok(
  $$insert into public.documents (title, doc_type, audience, property_id, uploaded_by)
    values ('T: B new rule', 'policy', 'tenant', 'bbbbbbbb-0000-0000-0000-00000000000b',
            'aaaaaaaa-0000-0000-0000-000000000002')$$,
  '42501', null,
  'manager cannot add a document to another property');

select throws_ok(
  $$insert into public.documents (title, doc_type, audience, property_id, uploaded_by)
    values ('T: Company new', 'policy', 'tenant', null,
            'aaaaaaaa-0000-0000-0000-000000000002')$$,
  '42501', null,
  'manager cannot add company-wide documents');

select throws_ok(
  $$update public.documents set property_id = 'bbbbbbbb-0000-0000-0000-00000000000b'
    where id = 'cccccccc-0000-0000-0000-000000000003'$$,
  '42501', null,
  'manager cannot move a document to another property');

select is_empty(
  $$update public.documents set title = 'T: hacked'
    where id = 'cccccccc-0000-0000-0000-000000000004' returning id$$,
  'manager cannot edit another property''s document');

select is_empty(
  $$update public.profiles set role = 'admin'
    where id = 'aaaaaaaa-0000-0000-0000-000000000002' returning id$$,
  'manager cannot promote itself');

-- ---------------------------------------------------------------------------
-- Admin: everything
-- ---------------------------------------------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-000000000001","role":"authenticated"}', true);

select results_eq('select count(*)::int from t_props',  $$values (3)$$, 'admin sees all properties');
select results_eq('select count(*)::int from t_docs',   $$values (7)$$, 'admin sees all documents');
select results_eq('select count(*)::int from t_chunks', $$values (6)$$, 'admin sees all chunks');

select isnt_empty(
  $$update public.profiles set role = 'manager'
    where id = 'aaaaaaaa-0000-0000-0000-000000000004' returning id$$,
  'admin can change roles');

select lives_ok(
  $$insert into public.documents (title, doc_type, audience, uploaded_by)
    values ('T: Company winter procedure', 'procedure', 'staff',
            'aaaaaaaa-0000-0000-0000-000000000001')$$,
  'admin can add company-wide documents');

-- ---------------------------------------------------------------------------
-- Not logged in
-- ---------------------------------------------------------------------------
reset role;
set local role anon;
select set_config('request.jwt.claims', '{"role":"anon"}', true);

select throws_ok('select * from public.documents', '42501', null,
  'anonymous visitors cannot read documents');
select throws_ok('select * from public.chunks', '42501', null,
  'anonymous visitors cannot read chunks');

select * from finish();
rollback;
