-- Search tests (pgTAP) for public.match_chunks.
-- Run with:  npx supabase test db                (local Supabase, needs Docker)
--      or:   scripts/local_pg/run_db_tests.sh    (plain Postgres, no Docker)
--
-- Uses tiny made-up embeddings instead of gte-small: vec(n) is a vector with
-- a 1 in position n and 0 everywhere else, so two chunks with the same n
-- have similarity 1 and different n have similarity 0. That makes the
-- expected results exact. Everything is rolled back at the end, and only
-- test rows (titles starting "T:") are counted, so real documents in the
-- database don't affect the results.

begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;

select plan(16);

create function pg_temp.vec(n integer) returns extensions.vector
language sql immutable as $$
  select (array_fill(0::real, array[n - 1]) || 1::real
          || array_fill(0::real, array[384 - n]))::extensions.vector;
$$;

-- What a caller sees: the test chunks match_chunks returns, best first.
-- Runs as the current role, like the API does.
create function pg_temp.found(q extensions.vector, words text,
                              prop uuid default null, floor float8 default null)
returns setof text language sql as $$
  select m.section_path
  from public.match_chunks(q, words, 50, prop, coalesce(floor, 0.84)) m
  where m.section_path like 'T:%'
  order by m.rrf_score desc;
$$;
grant execute on function pg_temp.vec(integer) to authenticated, anon;
grant execute on function pg_temp.found(extensions.vector, text, uuid, float8) to authenticated, anon;

-- ---------------------------------------------------------------------------
-- Test data (as the database owner)
-- ---------------------------------------------------------------------------
insert into auth.users (id, email) values
  ('aaaaaaaa-0000-0000-0000-000000000011', 't.s.admin@example.com'),
  ('aaaaaaaa-0000-0000-0000-000000000012', 't.s.manager@example.com'),
  ('aaaaaaaa-0000-0000-0000-000000000013', 't.s.staff@example.com'),
  ('aaaaaaaa-0000-0000-0000-000000000014', 't.s.pending@example.com');
update public.profiles set is_active = true
  where email like 't.s.%' and email <> 't.s.pending@example.com';
update public.profiles set role = 'admin'   where email = 't.s.admin@example.com';
update public.profiles set role = 'manager' where email = 't.s.manager@example.com';

insert into public.properties (id, name) values
  ('bbbbbbbb-0000-0000-0000-0000000000aa', 'T: Search A'),
  ('bbbbbbbb-0000-0000-0000-0000000000bb', 'T: Search B');
insert into public.property_staff (property_id, user_id) values
  ('bbbbbbbb-0000-0000-0000-0000000000aa', 'aaaaaaaa-0000-0000-0000-000000000012'),
  ('bbbbbbbb-0000-0000-0000-0000000000aa', 'aaaaaaaa-0000-0000-0000-000000000013'),
  ('bbbbbbbb-0000-0000-0000-0000000000aa', 'aaaaaaaa-0000-0000-0000-000000000014');

insert into public.documents (id, title, doc_type, audience, property_id, min_role, version, is_current, status) values
  ('cccccccc-0000-0000-0000-000000000011', 'T: Fees', 'policy', 'tenant', null, 'staff', 1, false, 'ready'),
  ('cccccccc-0000-0000-0000-000000000012', 'T: Fees', 'policy', 'tenant', null, 'staff', 2, true,  'ready'),
  ('cccccccc-0000-0000-0000-000000000013', 'T: Rates', 'policy', 'staff', null, 'manager', 1, true, 'ready'),
  ('cccccccc-0000-0000-0000-000000000014', 'T: A pets', 'policy', 'tenant', 'bbbbbbbb-0000-0000-0000-0000000000aa', 'staff', 1, true, 'ready'),
  ('cccccccc-0000-0000-0000-000000000015', 'T: B pets', 'policy', 'tenant', 'bbbbbbbb-0000-0000-0000-0000000000bb', 'staff', 1, true, 'ready'),
  ('cccccccc-0000-0000-0000-000000000016', 'T: Company pets', 'policy', 'tenant', null, 'staff', 1, true, 'ready');

insert into public.chunks (document_id, chunk_index, section_path, content, embedding) values
  ('cccccccc-0000-0000-0000-000000000011', 0, 'T: Fees v1',      'The late fee is ten dollars a day.',      pg_temp.vec(1)),
  ('cccccccc-0000-0000-0000-000000000012', 0, 'T: Fees v2',      'The late fee is eight percent.',          pg_temp.vec(1)),
  ('cccccccc-0000-0000-0000-000000000013', 0, 'T: Rates',        'Plumber hourly rate is 125 dollars.',     pg_temp.vec(2)),
  ('cccccccc-0000-0000-0000-000000000014', 0, 'T: A pets',       'One small dog allowed at A.',             pg_temp.vec(3)),
  ('cccccccc-0000-0000-0000-000000000015', 0, 'T: B pets',       'Two dogs allowed at B.',                  pg_temp.vec(3)),
  ('cccccccc-0000-0000-0000-000000000016', 0, 'T: Company pets', 'Register every pet with the office.',     pg_temp.vec(4)),
  -- Keyword-only test: a chunk whose meaning vector is unrelated (vec 10)
  -- but which contains the exact words "zebra crossing".
  ('cccccccc-0000-0000-0000-000000000016', 1, 'T: Company pets > Walking', 'Use the zebra crossing when walking dogs.', pg_temp.vec(10));

-- ---------------------------------------------------------------------------
-- Function settings
-- ---------------------------------------------------------------------------
select is(
  (select prosecdef from pg_proc where oid = 'public.match_chunks'::regproc),
  false,
  'match_chunks runs with the caller''s rights (so row-level security applies)');

select ok(
  not has_function_privilege('anon', 'public.match_chunks'::regproc, 'execute'),
  'not-logged-in visitors cannot call match_chunks');

-- ---------------------------------------------------------------------------
-- Staff on property A
-- ---------------------------------------------------------------------------
set local role authenticated;
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-000000000013","role":"authenticated"}', true);

select is(
  (select array_agg(f) from pg_temp.found(pg_temp.vec(1), 'late fee', null, 0) f where f like 'T: Fees%'),
  array['T: Fees v2'],
  'only the current version of a document is searched');

select is(
  (select count(*)::int from pg_temp.found(pg_temp.vec(2), 'plumber rate', null, 0) f where f = 'T: Rates'),
  0,
  'staff never get chunks from a manager-only document');

select is(
  (select array_agg(f order by f) from pg_temp.found(pg_temp.vec(3), 'dogs', null, 0) f where f like 'T: _ pets'),
  array['T: A pets'],
  'staff get their own property''s documents, not other properties''');

select is(
  (select count(*)::int from pg_temp.found(pg_temp.vec(2), 'xylophone', null, null)),
  0,
  'a question only a hidden document matches gets "no strong match"');

-- ---------------------------------------------------------------------------
-- Manager on property A
-- ---------------------------------------------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-000000000012","role":"authenticated"}', true);

select is(
  (select f from pg_temp.found(pg_temp.vec(2), 'plumber rate') f limit 1),
  'T: Rates',
  'managers find manager-only documents');

-- ---------------------------------------------------------------------------
-- Admin: sees everything, so the property filter is what narrows it
-- ---------------------------------------------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-000000000011","role":"authenticated"}', true);

select is(
  (select array_agg(f order by f) from pg_temp.found(pg_temp.vec(3), 'dogs', null, 0) f where f like 'T: _ pets'),
  array['T: A pets', 'T: B pets'],
  'with no property named, every property''s documents are searched');

select is(
  (select array_agg(distinct split_part(f, ' >', 1) order by split_part(f, ' >', 1))
   from pg_temp.found(pg_temp.vec(3), 'dogs', 'bbbbbbbb-0000-0000-0000-0000000000aa', 0) f
   where f like 'T: %pets%'),
  array['T: A pets', 'T: Company pets'],
  'naming a property keeps that property plus company-wide documents');

select is(
  (select f from pg_temp.found(pg_temp.vec(1), 'late fee') f limit 1),
  'T: Fees v2',
  'a strong meaning match comes first');

select ok(
  (select m.keyword_rank is not null and m.similarity > 0.99
   from public.match_chunks(pg_temp.vec(1), 'late fee', 50, null, 0) m
   where m.section_path = 'T: Fees v2'),
  'results carry both the meaning score and the keyword rank');

-- The score floor
select is(
  (select count(*)::int from pg_temp.found(pg_temp.vec(20), 'xylophone recital')),
  0,
  'nothing close in meaning and no matching words: "no strong match" (no rows)');

select ok(
  (select count(*) > 0 from public.match_chunks(pg_temp.vec(20), 'xylophone recital', 50, null, 0)),
  'with the floor turned off, the same question returns weak rows');

select is(
  (select f from pg_temp.found(pg_temp.vec(20), 'zebra crossing') f limit 1),
  'T: Company pets > Walking',
  'keyword search finds an exact phrase even when meaning search misses it');

-- Tie-breaking with fusion: vec(1) is shared by nothing else visible, and
-- "dogs" only appears in pet chunks, so fusion ranks the fee chunk first
-- for meaning and pet chunks get only keyword credit.
select ok(
  (select m.rrf_score > 0 from public.match_chunks(pg_temp.vec(1), 'dogs', 50, null, 0) m
   where m.section_path = 'T: A pets'),
  'a chunk found only by keywords still gets a fused score');

-- ---------------------------------------------------------------------------
-- Not activated yet
-- ---------------------------------------------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-000000000014","role":"authenticated"}', true);

select is(
  (select count(*)::int from pg_temp.found(pg_temp.vec(3), 'dogs', null, 0)),
  0,
  'an inactive login finds nothing');

select * from finish();
rollback;
