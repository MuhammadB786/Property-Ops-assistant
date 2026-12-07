-- Phase 8: units, tenants and work orders (a small CRM), with their rules.
--
-- Tables
--   units              apartments and townhomes, one per door, in a property
--   tenants            who lives in a unit (fictional people only; no ID or
--                      bank numbers anywhere)
--   work_orders        repairs, from a tenant form, Claude Desktop or staff
--   work_order_events  every status change: who, when, why (the audit trail)
--
-- Statuses follow the "Work order lifecycle" document:
--   new -> pending_review -> approved -> assigned -> completed
--                         \-> rejected (with a reason)
-- Anything drafted automatically (tenant form via n8n, Claude Desktop)
-- starts as pending_review: the AI never acts alone.
--
-- Who may do what
--   staff    read units, tenants and work orders of the properties they work
--            on, and draft new work orders there (always pending review).
--   manager  the same, plus approve, reject, assign and complete them.
--   admin    everything, everywhere.
-- Nobody edits work orders directly: the two functions at the bottom are
-- the only way in for logins, so every change is checked and logged.
-- The backend's intake endpoint (called by n8n) uses the secret key.

-- ---------------------------------------------------------------------------
-- Enums
-- ---------------------------------------------------------------------------
create type public.work_order_status as enum
  ('new', 'pending_review', 'approved', 'assigned', 'completed', 'rejected');
-- Order matters: routine < urgent < emergency ("choose the higher level").
create type public.urgency_level as enum ('routine', 'urgent', 'emergency');
create type public.work_order_source as enum ('web_form', 'email', 'phone', 'claude', 'staff');

-- ---------------------------------------------------------------------------
-- units and tenants
-- ---------------------------------------------------------------------------
create table public.units (
  id           uuid primary key default gen_random_uuid(),
  property_id  uuid not null references public.properties (id) on delete cascade,
  unit_number  text not null,
  bedrooms     integer check (bedrooms >= 0),
  created_at   timestamptz not null default now(),
  unique (property_id, unit_number)
);

create table public.tenants (
  id           uuid primary key default gen_random_uuid(),
  unit_id      uuid not null references public.units (id) on delete cascade,
  full_name    text not null,
  email        text,
  phone        text,
  lease_start  date,
  lease_end    date check (lease_end is null or lease_end > lease_start),
  is_current   boolean not null default true,
  created_at   timestamptz not null default now()
);
create index tenants_unit_id_idx on public.tenants (unit_id);
create index tenants_email_idx on public.tenants (lower(email));

-- ---------------------------------------------------------------------------
-- work orders
-- ---------------------------------------------------------------------------
create table public.work_orders (
  id              uuid primary key default gen_random_uuid(),
  -- Short number people say out loud: "WO-1042".
  number          bigint generated always as identity (start with 1001) unique,
  property_id     uuid not null references public.properties (id) on delete restrict,
  unit_id         uuid references public.units (id) on delete set null,
  tenant_id       uuid references public.tenants (id) on delete set null,
  source          public.work_order_source not null,
  -- What the person who reported it typed, kept as they wrote it. Filled
  -- even when they matched a tenant on file, so nothing is lost.
  reporter_name   text,
  reporter_email  text,
  reporter_phone  text,
  unit_text       text,          -- the unit as typed, if it didn't match one
  description     text not null check (length(description) between 3 and 4000),
  category        text,          -- e.g. 'water leak', 'no heat'
  urgency         public.urgency_level not null,
  -- The urgency rule it matched, from the Maintenance and emergency
  -- procedure, and the source id of that section (S##) so staff can check it.
  matched_rule    text,
  rule_section    text,
  rule_source_id  text,
  status          public.work_order_status not null default 'pending_review',
  -- Response targets from the procedure's urgency table.
  respond_by      timestamptz not null,
  on_site_by      timestamptz not null,
  decision_note   text,          -- the reason, when rejected
  decided_by      uuid references public.profiles (id) on delete set null,
  decided_at      timestamptz,
  created_by      uuid references public.profiles (id) on delete set null,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  check (status <> 'rejected' or length(coalesce(decision_note, '')) >= 3)
);
create index work_orders_property_status_idx on public.work_orders (property_id, status);
create index work_orders_unit_id_idx on public.work_orders (unit_id);

create trigger work_orders_set_updated_at
  before update on public.work_orders
  for each row execute function public.set_updated_at();

create table public.work_order_events (
  id             bigint generated always as identity primary key,
  work_order_id  uuid not null references public.work_orders (id) on delete cascade,
  from_status    public.work_order_status,
  to_status      public.work_order_status not null,
  actor_id       uuid references public.profiles (id) on delete set null,
  -- Who or what, in words: 'Tenant web form (n8n)', 'Email link: x@y.com'.
  actor_label    text not null,
  note           text,
  created_at     timestamptz not null default now()
);
create index work_order_events_work_order_id_idx on public.work_order_events (work_order_id);

-- ---------------------------------------------------------------------------
-- Response targets
-- ---------------------------------------------------------------------------
-- From the procedure's table:
--   emergency  respond 1 hour,          on site 4 hours
--   urgent     respond 4 hours,         on site 24 hours
--   routine    respond 1 business day,  on site 5 business days
-- Business days skip Saturday and Sunday (holidays are not modelled).
create function public.add_business_days(start_at timestamptz, days integer)
returns timestamptz
language plpgsql
immutable
set search_path = ''
as $$
declare
  result timestamptz := start_at;
  added  integer := 0;
begin
  while added < days loop
    result := result + interval '1 day';
    if extract(isodow from result at time zone 'America/Chicago') < 6 then
      added := added + 1;
    end if;
  end loop;
  return result;
end;
$$;

create function public.response_targets(level public.urgency_level, start_at timestamptz,
                                        out respond_by timestamptz, out on_site_by timestamptz)
language sql
immutable
set search_path = ''
as $$
  select case level
           when 'emergency' then start_at + interval '1 hour'
           when 'urgent'    then start_at + interval '4 hours'
           else public.add_business_days(start_at, 1) end,
         case level
           when 'emergency' then start_at + interval '4 hours'
           when 'urgent'    then start_at + interval '24 hours'
           else public.add_business_days(start_at, 5) end;
$$;

-- ---------------------------------------------------------------------------
-- Row-level security
-- ---------------------------------------------------------------------------
revoke all on public.units, public.tenants, public.work_orders, public.work_order_events
  from anon, authenticated;
-- Read only. Writes go through the functions below.
grant select on public.units, public.tenants, public.work_orders, public.work_order_events
  to authenticated;
grant all on public.units, public.tenants, public.work_orders, public.work_order_events
  to service_role;

alter table public.units             enable row level security;
alter table public.tenants           enable row level security;
alter table public.work_orders       enable row level security;
alter table public.work_order_events enable row level security;

create policy "units: read on your properties"
  on public.units for select to authenticated
  using (private.has_property_access(property_id));

create policy "tenants: read on your properties"
  on public.tenants for select to authenticated
  using (exists (select 1 from public.units u where u.id = unit_id));

create policy "work_orders: read on your properties"
  on public.work_orders for select to authenticated
  using (private.has_property_access(property_id));

create policy "work_order_events: read when the work order is readable"
  on public.work_order_events for select to authenticated
  using (exists (select 1 from public.work_orders w where w.id = work_order_id));

-- ---------------------------------------------------------------------------
-- Drafting a work order (staff, managers, admins; Claude Desktop uses this)
-- ---------------------------------------------------------------------------
-- SECURITY DEFINER so it can insert, but it checks the caller first and
-- always saves the draft as pending_review. Urgency comes from the
-- backend's rule matcher; a person confirms it when they approve.
create function public.create_work_order(
  p_property_id   uuid,
  p_description   text,
  p_urgency       public.urgency_level,
  p_unit_id       uuid default null,
  p_tenant_id     uuid default null,
  p_category      text default null,
  p_matched_rule  text default null,
  p_rule_section  text default null,
  p_rule_source_id text default null,
  p_source        public.work_order_source default 'staff',
  p_actor_label   text default null
)
returns public.work_orders
language plpgsql
security definer
set search_path = ''
as $$
declare
  me      uuid := (select auth.uid());
  targets record;
  v_row   public.work_orders;
begin
  if private.current_app_role() is null then
    raise exception 'Log in with an active account to draft work orders.' using errcode = '42501';
  end if;
  if not private.has_property_access(p_property_id) then
    raise exception 'You don''t work on that property.' using errcode = '42501';
  end if;
  if p_unit_id is not null and not exists (
       select 1 from public.units u where u.id = p_unit_id and u.property_id = p_property_id) then
    raise exception 'That unit is not in that property.' using errcode = '22023';
  end if;
  if p_tenant_id is not null and not exists (
       select 1 from public.tenants t where t.id = p_tenant_id and t.unit_id = p_unit_id) then
    raise exception 'That tenant does not live in that unit.' using errcode = '22023';
  end if;
  if p_source not in ('claude', 'staff', 'phone', 'email') then
    raise exception 'Tenant form requests come in through the intake endpoint.' using errcode = '22023';
  end if;

  select * into targets from public.response_targets(p_urgency, now());

  insert into public.work_orders (property_id, unit_id, tenant_id, source, description, category,
                                  urgency, matched_rule, rule_section, rule_source_id, status,
                                  respond_by, on_site_by, created_by)
  values (p_property_id, p_unit_id, p_tenant_id, p_source, trim(p_description), p_category,
          p_urgency, p_matched_rule, p_rule_section, p_rule_source_id, 'pending_review',
          targets.respond_by, targets.on_site_by, me)
  returning * into v_row;

  insert into public.work_order_events (work_order_id, from_status, to_status, actor_id, actor_label, note)
  values (v_row.id, null, 'pending_review', me,
          coalesce(p_actor_label, (select p.email from public.profiles p where p.id = me)),
          'Drafted; waiting for review');
  return v_row;
end;
$$;

-- ---------------------------------------------------------------------------
-- Moving a work order along (managers and admins)
-- ---------------------------------------------------------------------------
-- Allowed steps, as in the lifecycle document:
--   pending_review -> approved | rejected
--   approved       -> assigned | rejected
--   assigned       -> completed
-- A rejection needs a reason (the tenant is told it in writing).
create function public.set_work_order_status(
  p_work_order_id uuid,
  p_status        public.work_order_status,
  p_note          text default null
)
returns public.work_orders
language plpgsql
security definer
set search_path = ''
as $$
declare
  me   uuid := (select auth.uid());
  v_role public.app_role := private.current_app_role();
  wo     public.work_orders;
  old_status public.work_order_status;
begin
  select * into wo from public.work_orders where id = p_work_order_id for update;
  if not found or not private.has_property_access(wo.property_id) then
    raise exception 'Work order not found.' using errcode = 'P0002';
  end if;
  if v_role is null or v_role < 'manager' then
    raise exception 'Only managers and admins can approve, reject, assign or complete work orders.'
      using errcode = '42501';
  end if;
  if not (   (wo.status = 'pending_review' and p_status in ('approved', 'rejected'))
          or (wo.status = 'approved'       and p_status in ('assigned', 'rejected'))
          or (wo.status = 'assigned'       and p_status = 'completed')) then
    raise exception 'WO-% is % and can''t be moved to %.', wo.number, wo.status, p_status
      using errcode = '22023';
  end if;
  if p_status = 'rejected' and length(coalesce(trim(p_note), '')) < 3 then
    raise exception 'Give a reason for rejecting it; the tenant is told the reason.'
      using errcode = '22023';
  end if;

  old_status := wo.status;
  update public.work_orders
     set status = p_status,
         decision_note = case when p_status in ('approved', 'rejected') then nullif(trim(p_note), '')
                              else decision_note end,
         decided_by = case when p_status in ('approved', 'rejected') then me else decided_by end,
         decided_at = case when p_status in ('approved', 'rejected') then now() else decided_at end
   where id = p_work_order_id
  returning * into wo;

  insert into public.work_order_events (work_order_id, from_status, to_status, actor_id, actor_label, note)
  select wo.id, old_status, p_status, me, p.email, nullif(trim(p_note), '')
    from public.profiles p where p.id = me;
  return wo;
end;
$$;

revoke execute on function public.add_business_days(timestamptz, integer) from public, anon;
revoke execute on function public.response_targets(public.urgency_level, timestamptz) from public, anon;
revoke execute on function public.create_work_order(uuid, text, public.urgency_level, uuid, uuid, text,
                                                    text, text, text, public.work_order_source, text)
  from public, anon;
revoke execute on function public.set_work_order_status(uuid, public.work_order_status, text)
  from public, anon;
grant execute on function public.add_business_days(timestamptz, integer) to authenticated, service_role;
grant execute on function public.response_targets(public.urgency_level, timestamptz) to authenticated, service_role;
grant execute on function public.create_work_order(uuid, text, public.urgency_level, uuid, uuid, text,
                                                   text, text, text, public.work_order_source, text)
  to authenticated;
grant execute on function public.set_work_order_status(uuid, public.work_order_status, text)
  to authenticated;
