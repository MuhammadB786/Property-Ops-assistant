-- Phase 2: document ingestion
--
--   1. A private Storage bucket that keeps the original uploaded files.
--   2. A Storage rule: you can download a file only if you can read its
--      documents row (same rules as phase 1).
--   3. public.ingest_document(): saves a new document version and its chunks
--      in ONE transaction, numbering the version and retiring the old one.
--   4. Removes the phase 1 placeholder documents; real files replace them.

-- ---------------------------------------------------------------------------
-- 1. Storage bucket for original files
-- ---------------------------------------------------------------------------
-- Private: there are no public links. 50 MB is the free plan's per-file cap.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'documents', 'documents', false, 52428800,
  array[
    'application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'text/markdown',
    'text/plain'
  ]
)
on conflict (id) do nothing;

-- ---------------------------------------------------------------------------
-- 2. Who can download a file
-- ---------------------------------------------------------------------------
-- The subquery on documents runs with the caller's rights, so the phase 1
-- "documents: read allowed" policy applies inside it: if you can't read the
-- documents row, you can't download its file either.
-- Uploads go through the ingest script (secret key, server side) for now, so
-- there is no insert policy for logged-in users. Phase 6 adds the upload page.
create policy "documents bucket: read when document is readable"
  on storage.objects for select to authenticated
  using (
    bucket_id = 'documents'
    and exists (
      select 1 from public.documents d where d.storage_path = storage.objects.name
    )
  );

-- ---------------------------------------------------------------------------
-- 3. Save one document version and its chunks
-- ---------------------------------------------------------------------------
-- Called by backend/ingest/pipeline.py through the API with the secret key.
-- Doing it in SQL means it all happens in one transaction: if any chunk fails
-- to save, the new version isn't half-saved and the old version stays current.
--
-- Versions: a document is identified by its title (ignoring case) plus its
-- scope (one property, or company-wide). A new upload with the same title and
-- scope gets version = highest + 1 and becomes the current version; the old
-- current version is kept but marked is_current = false.
--
-- A scanned PDF with no text arrives with status 'needs_ocr' and no chunks.
-- It is recorded (so it shows up as needing work) but does NOT replace the
-- current version, because it has nothing to search.
create function public.ingest_document(p_document jsonb, p_chunks jsonb)
returns jsonb
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_title     text := btrim(p_document ->> 'title');
  v_property  uuid := nullif(p_document ->> 'property_id', '')::uuid;
  v_status    public.doc_status := coalesce(p_document ->> 'status', 'ready')::public.doc_status;
  v_hash      text := p_document ->> 'file_hash';
  v_existing  public.documents;
  v_version   integer;
  v_replaced  uuid;
  v_id        uuid;
  v_chunks    integer := coalesce(jsonb_array_length(p_chunks), 0);
begin
  if v_title is null or v_title = '' then
    raise exception 'ingest_document: title is required';
  end if;
  if v_status = 'ready' and v_chunks = 0 then
    raise exception 'ingest_document: a ready document needs at least one chunk';
  end if;

  -- Two uploads of the same title at the same moment must not both become
  -- "version 3". This lock makes the second one wait for the first.
  perform pg_advisory_xact_lock(
    hashtextextended(lower(v_title) || '|' || coalesce(v_property::text, 'company'), 0)
  );

  -- Same bytes uploaded before: report it instead of saving a copy.
  select * into v_existing from public.documents where file_hash = v_hash;
  if found then
    return jsonb_build_object(
      'duplicate_of', v_existing.id,
      'title', v_existing.title,
      'version', v_existing.version
    );
  end if;

  select coalesce(max(version), 0) + 1 into v_version
  from public.documents
  where lower(title) = lower(v_title) and property_id is not distinct from v_property;

  if v_status = 'ready' then
    update public.documents
    set is_current = false
    where lower(title) = lower(v_title)
      and property_id is not distinct from v_property
      and is_current
    returning id into v_replaced;
  end if;

  insert into public.documents (
    title, doc_type, audience, property_id, min_role, version, is_current,
    effective_date, storage_path, file_hash, mime_type, page_count, status, uploaded_by
  ) values (
    v_title,
    (p_document ->> 'doc_type')::public.doc_type,
    (p_document ->> 'audience')::public.doc_audience,
    v_property,
    coalesce(p_document ->> 'min_role', 'staff')::public.app_role,
    v_version,
    v_status = 'ready',
    nullif(p_document ->> 'effective_date', '')::date,
    p_document ->> 'storage_path',
    v_hash,
    p_document ->> 'mime_type',
    nullif(p_document ->> 'page_count', '')::integer,
    v_status,
    nullif(p_document ->> 'uploaded_by', '')::uuid
  )
  returning id into v_id;

  -- Each chunk's embedding arrives as a JSON list of 384 numbers, which is
  -- also valid text input for pgvector's vector type.
  insert into public.chunks (
    document_id, chunk_index, section_path, page_start, page_end,
    content, token_count, embedding
  )
  select v_id, c.chunk_index, c.section_path, c.page_start, c.page_end,
         c.content, c.token_count, c.embedding::extensions.vector
  from jsonb_to_recordset(coalesce(p_chunks, '[]'::jsonb)) as c(
    chunk_index integer, section_path text, page_start integer, page_end integer,
    content text, token_count integer, embedding text
  );

  return jsonb_build_object(
    'document_id', v_id,
    'version', v_version,
    'replaced', v_replaced,
    'chunks', v_chunks
  );
end;
$$;

-- Only server-side code holding the secret key may call it. Logged-in users
-- will upload through the backend in phase 6, which checks their role first.
revoke execute on function public.ingest_document(jsonb, jsonb) from public, anon, authenticated;
grant execute on function public.ingest_document(jsonb, jsonb) to service_role;

-- ---------------------------------------------------------------------------
-- 4. Remove the phase 1 placeholder documents
-- ---------------------------------------------------------------------------
-- Phase 1's seed added seven fake documents (fixed ids starting d0000000) so
-- the security rules had something to test. scripts/ingest_seed.py now loads
-- real files with the same titles. Their placeholder chunks go with them
-- (on delete cascade). Only rows with no stored file are touched.
delete from public.documents
where id::text like 'd0000000-0000-0000-0000-%' and storage_path is null;
