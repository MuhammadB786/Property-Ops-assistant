-- Phase 1: Row-level security
--
-- The rules, in plain words:
--   staff    read the properties they are assigned to, company-wide documents,
--            and documents for their properties, as long as the document's
--            min_role is 'staff'. They can't change anything.
--   manager  everything staff can read, plus 'manager' documents, and can add
--            or edit documents for the properties they are assigned to.
--   admin    reads and edits everything, manages people, roles and properties.
--   chunks   follow their document: if you can't see the document you can't
--            see any piece of it. That is what keeps search results safe.
--   inactive a login an admin hasn't activated yet sees nothing but its own
--            profile.
--   anon     (not logged in) sees nothing.
--
-- The ingestion backend (phase 2) writes chunks with the secret / service_role
-- key, which bypasses RLS. That key never leaves the server.

-- ---------------------------------------------------------------------------
-- 1. Table privileges
-- ---------------------------------------------------------------------------
-- Since 2026 Supabase no longer grants new tables to the API roles
-- automatically, so we grant exactly what the policies below need.
-- The grant opens the door; the RLS policy decides which rows come through.
revoke all on public.profiles, public.properties, public.property_staff,
              public.documents, public.chunks
  from anon, authenticated;

grant select, update                 on public.profiles       to authenticated;
grant select, insert, update, delete on public.properties     to authenticated;
grant select, insert, delete         on public.property_staff to authenticated;
grant select, insert, update, delete on public.documents      to authenticated;
grant select                         on public.chunks         to authenticated;

grant all on public.profiles, public.properties, public.property_staff,
             public.documents, public.chunks
  to service_role;

-- ---------------------------------------------------------------------------
-- 2. Helper functions
-- ---------------------------------------------------------------------------
-- They live in a "private" schema that the API doesn't expose, so nobody can
-- call them as endpoints. SECURITY DEFINER lets them read profiles and
-- property_staff without tripping over those tables' own policies (which
-- would otherwise call these functions again, forever).
create schema if not exists private;
revoke all on schema private from public, anon;
grant usage on schema private to authenticated, service_role;

-- The logged-in person's role, or null if not logged in, no profile, or not
-- yet activated by an admin. Null fails every rule below, so inactive users
-- see nothing.
create function private.current_app_role()
returns public.app_role
language sql
stable
security definer
set search_path = ''
as $$
  select p.role from public.profiles p
  where p.id = (select auth.uid()) and p.is_active;
$$;

create function private.is_admin()
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(private.current_app_role() = 'admin', false);
$$;

-- True when the logged-in person is assigned to the property (admins always).
create function private.has_property_access(target_property uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select private.is_admin()
      or (private.current_app_role() is not null and exists (
           select 1 from public.property_staff ps
           where ps.property_id = target_property
             and ps.user_id = (select auth.uid())
         ));
$$;

-- Read rule for one document, shared by the documents and chunks policies.
create function private.can_read_document(doc_min_role public.app_role,
                                          doc_property uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select coalesce(private.current_app_role() >= doc_min_role, false)
     and (doc_property is null or private.has_property_access(doc_property));
$$;

-- Write rule: managers on their own properties, admins anywhere.
-- Company-wide documents (no property) are admin-only to change.
create function private.can_write_document(doc_min_role public.app_role,
                                           doc_property uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
  select private.is_admin()
      or (    private.current_app_role() = 'manager'
          and doc_property is not null
          and private.has_property_access(doc_property)
          and doc_min_role <= 'manager');
$$;

revoke execute on all functions in schema private from public, anon;
grant execute on all functions in schema private to authenticated, service_role;

-- ---------------------------------------------------------------------------
-- 3. Turn RLS on. With RLS on and no matching policy, a query returns nothing.
-- ---------------------------------------------------------------------------
alter table public.profiles       enable row level security;
alter table public.properties     enable row level security;
alter table public.property_staff enable row level security;
alter table public.documents      enable row level security;
alter table public.chunks         enable row level security;

-- ---------------------------------------------------------------------------
-- 4. Policies
-- ---------------------------------------------------------------------------
-- Note: "(select auth.uid())" instead of "auth.uid()" is Supabase's
-- recommended form: Postgres runs it once per query instead of once per row.

-- profiles: see yourself; admins see and edit everyone (including roles).
create policy "profiles: read own"
  on public.profiles for select to authenticated
  using (id = (select auth.uid()));

create policy "profiles: admin reads all"
  on public.profiles for select to authenticated
  using ((select private.is_admin()));

create policy "profiles: admin updates"
  on public.profiles for update to authenticated
  using ((select private.is_admin()))
  with check ((select private.is_admin()));

-- properties: see the ones you're assigned to; admins manage all.
create policy "properties: read assigned"
  on public.properties for select to authenticated
  using (private.has_property_access(id));

create policy "properties: admin inserts"
  on public.properties for insert to authenticated
  with check ((select private.is_admin()));

create policy "properties: admin updates"
  on public.properties for update to authenticated
  using ((select private.is_admin()))
  with check ((select private.is_admin()));

create policy "properties: admin deletes"
  on public.properties for delete to authenticated
  using ((select private.is_admin()));

-- property_staff: see your own assignments; admins manage all.
create policy "property_staff: read own"
  on public.property_staff for select to authenticated
  using (user_id = (select auth.uid()) or (select private.is_admin()));

create policy "property_staff: admin inserts"
  on public.property_staff for insert to authenticated
  with check ((select private.is_admin()));

create policy "property_staff: admin deletes"
  on public.property_staff for delete to authenticated
  using ((select private.is_admin()));

-- documents
create policy "documents: read allowed"
  on public.documents for select to authenticated
  using (private.can_read_document(min_role, property_id));

create policy "documents: managers and admins insert"
  on public.documents for insert to authenticated
  with check (private.can_write_document(min_role, property_id)
              and uploaded_by = (select auth.uid()));

-- USING checks the row before the edit, WITH CHECK the row after it, so a
-- manager can't move a document to a property they aren't on.
create policy "documents: managers and admins update"
  on public.documents for update to authenticated
  using (private.can_write_document(min_role, property_id))
  with check (private.can_write_document(min_role, property_id));

create policy "documents: admin deletes"
  on public.documents for delete to authenticated
  using ((select private.is_admin()));

-- chunks: readable only when the parent document is. The subquery on
-- documents runs with the caller's own rights, so the documents policy
-- above applies inside it too.
create policy "chunks: read when document is readable"
  on public.chunks for select to authenticated
  using (exists (select 1 from public.documents d where d.id = document_id));
