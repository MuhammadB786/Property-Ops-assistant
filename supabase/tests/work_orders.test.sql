-- Work orders (phase 8): who sees and changes what (pgTAP).
-- Run with:  supabase test db
--
-- One transaction, rolled back at the end. Makes its own users, properties,
-- units, tenants and work orders (names start with "T:").

begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;

select plan(24);

-- ---------------------------------------------------------------------------
-- Test data (as the database owner)
-- ---------------------------------------------------------------------------
insert into auth.users (id, email, raw_user_meta_data) values
  ('aaaaaaaa-0000-0000-0000-0000000000a1', 'wo.admin@example.com',   '{}'),
  ('aaaaaaaa-0000-0000-0000-0000000000a2', 'wo.manager@example.com', '{}'),
  ('aaaaaaaa-0000-0000-0000-0000000000a3', 'wo.staff.a@example.com', '{}'),
  ('aaaaaaaa-0000-0000-0000-0000000000a4', 'wo.staff.b@example.com', '{}'),
  ('aaaaaaaa-0000-0000-0000-0000000000a5', 'wo.pending@example.com', '{}');
update public.profiles set is_active = true
  where email like 'wo.%' and email <> 'wo.pending@example.com';
update public.profiles set role = 'admin'   where email = 'wo.admin@example.com';
update public.profiles set role = 'manager' where email = 'wo.manager@example.com';

insert into public.properties (id, name) values
  ('bbbbbbbb-0000-0000-0000-0000000000a0', 'T: WO Property A'),
  ('bbbbbbbb-0000-0000-0000-0000000000b0', 'T: WO Property B');
insert into public.property_staff (property_id, user_id) values
  ('bbbbbbbb-0000-0000-0000-0000000000a0', 'aaaaaaaa-0000-0000-0000-0000000000a2'),
  ('bbbbbbbb-0000-0000-0000-0000000000a0', 'aaaaaaaa-0000-0000-0000-0000000000a3'),
  ('bbbbbbbb-0000-0000-0000-0000000000a0', 'aaaaaaaa-0000-0000-0000-0000000000a5'),
  ('bbbbbbbb-0000-0000-0000-0000000000b0', 'aaaaaaaa-0000-0000-0000-0000000000a4');

insert into public.units (id, property_id, unit_number) values
  ('dddddddd-0000-0000-0000-0000000000a1', 'bbbbbbbb-0000-0000-0000-0000000000a0', 'T1'),
  ('dddddddd-0000-0000-0000-0000000000b1', 'bbbbbbbb-0000-0000-0000-0000000000b0', 'T9');
insert into public.tenants (id, unit_id, full_name) values
  ('eeeeeeee-0000-0000-0000-0000000000a1', 'dddddddd-0000-0000-0000-0000000000a1', 'T: Tenant A'),
  ('eeeeeeee-0000-0000-0000-0000000000b1', 'dddddddd-0000-0000-0000-0000000000b1', 'T: Tenant B');

insert into public.work_orders (id, property_id, unit_id, source, description, urgency, respond_by, on_site_by) values
  ('ffffffff-0000-0000-0000-0000000000a1', 'bbbbbbbb-0000-0000-0000-0000000000a0',
   'dddddddd-0000-0000-0000-0000000000a1', 'web_form', 'T: leak in A', 'emergency', now(), now()),
  ('ffffffff-0000-0000-0000-0000000000b1', 'bbbbbbbb-0000-0000-0000-0000000000b0',
   'dddddddd-0000-0000-0000-0000000000b1', 'web_form', 'T: blinds in B', 'routine', now(), now());

create temp view t_wo with (security_invoker = true) as
  select description, status::text from public.work_orders where description like 'T:%';
create temp view t_tenants with (security_invoker = true) as
  select full_name from public.tenants where full_name like 'T:%';
grant select on t_wo, t_tenants to authenticated, anon;

-- ---------------------------------------------------------------------------
-- Response targets follow the procedure's table
-- ---------------------------------------------------------------------------
select is((select respond_by - '2026-12-07 15:00+00'::timestamptz
             from public.response_targets('emergency', '2026-12-07 15:00+00')),
          interval '1 hour', 'emergency: respond within 1 hour');
select is((select on_site_by - '2026-12-07 15:00+00'::timestamptz
             from public.response_targets('urgent', '2026-12-07 15:00+00')),
          interval '24 hours', 'urgent: on site within 24 hours');
-- Friday 9 AM Minneapolis -> next business day is Monday.
select is((select respond_by from public.response_targets('routine', '2026-12-11 15:00+00')),
          '2026-12-14 15:00+00'::timestamptz, 'routine: 1 business day skips the weekend');

-- ---------------------------------------------------------------------------
-- Staff A: sees property A only, can draft there, can't decide
-- ---------------------------------------------------------------------------
set local role authenticated;
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-0000000000a3","role":"authenticated"}', true);

select results_eq('select description from t_wo order by 1',
  $$values ('T: leak in A'::text)$$, 'staff A sees only property A work orders');
select results_eq('select full_name from t_tenants',
  $$values ('T: Tenant A'::text)$$, 'staff A sees only property A tenants');

select throws_ok(
  $$insert into public.work_orders (property_id, source, description, urgency, respond_by, on_site_by)
    values ('bbbbbbbb-0000-0000-0000-0000000000a0', 'staff', 'T: direct', 'routine', now(), now())$$,
  '42501', null, 'staff cannot insert work orders directly');
select throws_ok($$update public.work_orders set status = 'approved'$$,
  '42501', null, 'staff cannot update work orders directly');

select is((select status::text from public.create_work_order(
            'bbbbbbbb-0000-0000-0000-0000000000a0', 'T: fan noise in A', 'routine',
            'dddddddd-0000-0000-0000-0000000000a1', 'eeeeeeee-0000-0000-0000-0000000000a1',
            p_source => 'claude')),
          'pending_review', 'staff drafts a work order on its property: pending review');
select is((select count(*)::int from public.work_order_events e
             join public.work_orders w on w.id = e.work_order_id
            where w.description = 'T: fan noise in A'),
          1, 'the draft is logged');
select throws_ok(
  $$select public.create_work_order('bbbbbbbb-0000-0000-0000-0000000000b0', 'T: sneaky in B', 'routine')$$,
  '42501', null, 'staff cannot draft on a property it does not work on');
select throws_ok(
  $$select public.create_work_order('bbbbbbbb-0000-0000-0000-0000000000a0', 'T: wrong unit', 'routine',
                                    'dddddddd-0000-0000-0000-0000000000b1')$$,
  '22023', null, 'a unit from another property is refused');
select throws_ok(
  $$select public.create_work_order('bbbbbbbb-0000-0000-0000-0000000000a0', 'T: form', 'routine',
                                    p_source => 'web_form')$$,
  '22023', null, 'logins cannot pretend to be the tenant form');
select throws_ok(
  $$select public.set_work_order_status('ffffffff-0000-0000-0000-0000000000a1', 'approved')$$,
  '42501', null, 'staff cannot approve');

-- ---------------------------------------------------------------------------
-- Staff B and the inactive login
-- ---------------------------------------------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-0000000000a4","role":"authenticated"}', true);
select results_eq('select description from t_wo order by 1',
  $$values ('T: blinds in B'::text)$$, 'staff B sees only property B work orders');

select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-0000000000a5","role":"authenticated"}', true);
select is_empty('select * from t_wo', 'an inactive login sees no work orders');
select throws_ok(
  $$select public.create_work_order('bbbbbbbb-0000-0000-0000-0000000000a0', 'T: inactive', 'routine')$$,
  '42501', null, 'an inactive login cannot draft');

-- ---------------------------------------------------------------------------
-- Manager on A: approves, rejects with a reason, follows the lifecycle
-- ---------------------------------------------------------------------------
select set_config('request.jwt.claims',
  '{"sub":"aaaaaaaa-0000-0000-0000-0000000000a2","role":"authenticated"}', true);

select throws_ok(
  $$select public.set_work_order_status('ffffffff-0000-0000-0000-0000000000a1', 'completed')$$,
  '22023', null, 'pending review cannot jump to completed');
select is((select status::text from public.set_work_order_status(
            'ffffffff-0000-0000-0000-0000000000a1', 'approved', 'Sent the on-call tech')),
          'approved', 'manager approves a work order on its property');
select is((select decided_by from public.work_orders where id = 'ffffffff-0000-0000-0000-0000000000a1'),
          'aaaaaaaa-0000-0000-0000-0000000000a2'::uuid, 'the approver is recorded');
select is((select status::text from public.set_work_order_status(
            'ffffffff-0000-0000-0000-0000000000a1', 'assigned')),
          'assigned', 'approved -> assigned');
select throws_ok(
  $$select public.set_work_order_status(
      (select id from public.work_orders where description = 'T: fan noise in A'), 'rejected', '')$$,
  '22023', null, 'rejecting needs a reason');
select is((select status::text from public.set_work_order_status(
            (select id from public.work_orders where description = 'T: fan noise in A'),
            'rejected', 'Duplicate of an open work order')),
          'rejected', 'manager rejects with a reason');
select throws_ok(
  $$select public.set_work_order_status('ffffffff-0000-0000-0000-0000000000b1', 'approved')$$,
  'P0002', null, 'manager cannot touch another property''s work order (looks like it does not exist)');

-- ---------------------------------------------------------------------------
-- Not logged in
-- ---------------------------------------------------------------------------
reset role;
set local role anon;
select throws_ok('select * from public.work_orders', '42501', null, 'anon cannot read work orders');

select * from finish();
rollback;
