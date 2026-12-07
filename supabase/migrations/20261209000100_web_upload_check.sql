-- Phase 6: "may this login upload here?" for the web app.
--
-- The upload rule already exists from phase 1 (private.can_write_document):
--   admins may add any document; managers may add documents for a property
--   they work on, readable by staff or managers; staff may not add documents.
-- The private schema isn't reachable through the API, so this thin wrapper
-- lets the backend ask the database the same question as the logged-in
-- person, before it saves the file with the secret key. One rule, one place.

create function public.can_upload_document(p_min_role public.app_role,
                                           p_property_id uuid)
returns boolean
language sql
stable
security invoker
set search_path = ''
as $$
  select private.can_write_document(p_min_role, p_property_id);
$$;

revoke execute on function public.can_upload_document(public.app_role, uuid) from public, anon;
grant execute on function public.can_upload_document(public.app_role, uuid) to authenticated, service_role;
