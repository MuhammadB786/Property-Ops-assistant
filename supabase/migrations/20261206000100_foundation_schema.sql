-- Phase 1: Foundation schema
--
-- Who can log in: staff of the property management company only. Tenants and
-- vendors never log in; "audience" on a document says who the document is FOR.
--
-- Tables
--   profiles        one row per login, holds the person's role
--   properties      buildings the company manages
--   property_staff  which staff member works on which property
--   documents       one row per uploaded file version (policies, leases, ...)
--   chunks          searchable pieces of a document, with an embedding
--
-- Row-level security is in the next migration, so this file is only structure.

-- ---------------------------------------------------------------------------
-- Extensions
-- ---------------------------------------------------------------------------
-- pgvector stores embeddings. Supabase keeps extensions in their own schema
-- so they don't clutter "public" (which is exposed through the API).
create schema if not exists extensions;
create extension if not exists vector with schema extensions;

-- ---------------------------------------------------------------------------
-- Enums
-- ---------------------------------------------------------------------------
-- Order matters: Postgres compares enum values in the order they are declared,
-- so 'staff' < 'manager' < 'admin'. The security rules rely on that to say
-- "this document needs at least a manager".
create type public.app_role as enum ('staff', 'manager', 'admin');

create type public.doc_type as enum ('policy', 'procedure', 'form', 'lease', 'other');
create type public.doc_audience as enum ('tenant', 'staff', 'vendor');
-- Phase 2's ingestion pipeline moves a document through these states.
create type public.doc_status as enum ('processing', 'ready', 'needs_ocr', 'failed');

-- ---------------------------------------------------------------------------
-- profiles
-- ---------------------------------------------------------------------------
-- Supabase Auth keeps logins in auth.users, which the API can't read. Each
-- login gets a matching profile here (created by the trigger at the bottom).
-- New people start as inactive 'staff': they can log in but see nothing until
-- an admin sets is_active. So even if public sign-up were left switched on by
-- mistake, a stranger who signs up gets no data.
create table public.profiles (
  id          uuid primary key references auth.users (id) on delete cascade,
  email       text not null,
  full_name   text,
  role        public.app_role not null default 'staff',
  is_active   boolean not null default false,
  created_at  timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- properties and who works on them
-- ---------------------------------------------------------------------------
create table public.properties (
  id          uuid primary key default gen_random_uuid(),
  name        text not null unique,
  address     text,
  city        text,
  unit_count  integer check (unit_count >= 0),
  created_at  timestamptz not null default now()
);

create table public.property_staff (
  property_id uuid not null references public.properties (id) on delete cascade,
  user_id     uuid not null references public.profiles (id) on delete cascade,
  created_at  timestamptz not null default now(),
  primary key (property_id, user_id)
);
-- The primary key already indexes property_id first; this covers
-- "which properties is this user on?", which every security check asks.
create index property_staff_user_id_idx on public.property_staff (user_id);

-- ---------------------------------------------------------------------------
-- documents
-- ---------------------------------------------------------------------------
-- One row per VERSION of a file. Uploading a new "Late fee policy" adds a row
-- with version + 1 and flips the old row's is_current to false, so answers
-- only come from current rules but history is kept.
create table public.documents (
  id              uuid primary key default gen_random_uuid(),
  title           text not null,
  doc_type        public.doc_type not null,
  audience        public.doc_audience not null,
  -- null means company-wide; otherwise the rule applies to one property only
  -- (for example a property with its own pet rule).
  property_id     uuid references public.properties (id) on delete restrict,
  -- Lowest role allowed to read it. Most documents are 'staff'; things like
  -- vendor contract rates can be 'manager'.
  min_role        public.app_role not null default 'staff',
  version         integer not null default 1 check (version > 0),
  is_current      boolean not null default true,
  effective_date  date,
  -- Filled in by phase 2.
  storage_path    text,
  file_hash       text,          -- sha256 of the file, catches re-uploads
  mime_type       text,
  page_count      integer check (page_count >= 0),
  status          public.doc_status not null default 'processing',
  uploaded_by     uuid references public.profiles (id) on delete set null,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

-- The same file can't be uploaded twice.
create unique index documents_file_hash_key
  on public.documents (file_hash) where file_hash is not null;

-- Version numbers are unique per title within a scope. NULLS NOT DISTINCT
-- makes two company-wide documents (property_id null) count as the same scope.
create unique index documents_title_scope_version_key
  on public.documents (lower(title), property_id, version) nulls not distinct;

-- Only one current version per title within a scope.
create unique index documents_one_current_version_key
  on public.documents (lower(title), property_id) nulls not distinct
  where is_current;

create index documents_property_id_idx on public.documents (property_id);

-- ---------------------------------------------------------------------------
-- chunks
-- ---------------------------------------------------------------------------
-- A chunk is one section of a document, roughly 300-500 tokens. Its id is the
-- "source id" Claude cites in answers.
create table public.chunks (
  id            bigint generated always as identity primary key,
  document_id   uuid not null references public.documents (id) on delete cascade,
  chunk_index   integer not null check (chunk_index >= 0),
  -- e.g. 'Maintenance procedure > Emergencies > Water leaks'
  section_path  text not null,
  page_start    integer check (page_start > 0),
  page_end      integer check (page_end >= page_start),
  content       text not null,
  token_count   integer check (token_count >= 0),
  -- gte-small produces 384 numbers per piece of text.
  embedding     extensions.vector(384),
  -- Keyword search column, kept up to date by Postgres automatically.
  -- The section path is included so a search for "water leak" matches the
  -- heading as well as the body.
  fts           tsvector generated always as (
                  to_tsvector('english', section_path || ' ' || content)
                ) stored,
  created_at    timestamptz not null default now(),
  unique (document_id, chunk_index)
);

-- HNSW is pgvector's fast approximate nearest-neighbour index. Cosine distance
-- matches how gte-small embeddings are meant to be compared.
create index chunks_embedding_idx
  on public.chunks using hnsw (embedding extensions.vector_cosine_ops);
create index chunks_fts_idx on public.chunks using gin (fts);

-- ---------------------------------------------------------------------------
-- Housekeeping triggers
-- ---------------------------------------------------------------------------
create function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

create trigger documents_set_updated_at
  before update on public.documents
  for each row execute function public.set_updated_at();

-- When someone signs up (or an admin creates their login), give them a
-- profile with the default 'staff' role. SECURITY DEFINER lets this run with
-- the function owner's rights, because the new user can't insert profiles.
-- The empty search_path stops anyone from hijacking table names.
create function public.handle_new_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id, email, full_name)
  values (
    new.id,
    new.email,
    new.raw_user_meta_data ->> 'full_name'
  );
  return new;
end;
$$;

create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- These two are trigger functions, not API endpoints.
revoke execute on function public.set_updated_at() from public, anon, authenticated;
revoke execute on function public.handle_new_user() from public, anon, authenticated;
