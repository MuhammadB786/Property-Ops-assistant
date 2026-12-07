-- Phase 4: keyword weight lowered from 0.5 to 0.25
--
-- The phase 4 test set (55 questions in evals/questions.yaml, scored by
-- scripts/eval_retrieval.py) settled the question phase 3 left open. Results
-- and reasoning are in docs/search.md. In short: on these documents a
-- keyword weight of 0.25 does as well as 0.5 on the new questions and better
-- on the phase 3 hand tests (27 vs 26 right section first), and 1.0 is worse
-- on both. Keyword search stays: the "every word matches" part of the score
-- floor is what finds exact names like "ClearDry" that the meaning search
-- scores too low.
--
-- Only the default of keyword_weight changes. The function body is the same
-- as in 20261207000200_hybrid_search.sql, repeated because Postgres replaces
-- a function as a whole. Grants carry over with "create or replace".

create or replace function public.match_chunks(
  query_embedding    extensions.vector(384),
  query_text         text,
  match_count        integer          default 8,
  filter_property_id uuid             default null,
  -- Tuned on the Northstar documents with gte-small; see docs/search.md.
  min_similarity     double precision default 0.84,
  rrf_k              integer          default 60,
  candidate_count    integer          default 40,
  -- How much each list counts in the merge. Keywords get a quarter of the
  -- say: the phase 4 test set (evals/questions.yaml) showed everyday words
  -- ("tenant", "list") pulling in chunks that share words but not meaning.
  -- See docs/search.md.
  semantic_weight    double precision default 1.0,
  keyword_weight     double precision default 0.25
)
returns table (
  chunk_id          bigint,
  document_id       uuid,
  document_title    text,
  document_version  integer,
  effective_date    date,
  property_id       uuid,
  property_name     text,
  section_path      text,
  page_start        integer,
  page_end          integer,
  content           text,
  similarity        double precision,  -- meaning match, 0 to 1
  keyword_score     double precision,  -- null when no question word appears
  all_words_match   boolean,           -- every question word appears
  vector_rank       integer,           -- position in the meaning list
  keyword_rank      integer,           -- position in the keyword list, or null
  rrf_score         double precision   -- the merged score results are sorted by
)
language sql
stable
-- Runs with the CALLER's rights, so row-level security decides which
-- documents are searched. Never change this to security definer.
security invoker
set search_path = ''
as $$
  with
  -- 1. Filters. RLS on chunks and documents already hides what the caller
  -- can't read; this adds current versions and the property.
  allowed as materialized (
    select c.id, c.embedding, c.fts
    from public.chunks c
    join public.documents d on d.id = c.document_id
    where d.is_current
      and d.status = 'ready'
      and (filter_property_id is null
           or d.property_id is null
           or d.property_id = filter_property_id)
  ),

  -- The question's words, stemmed the same way as the chunks ("clogged" ->
  -- "clog"), with common words like "the" and "can" dropped.
  question_words as (
    select distinct w.word, quote_literal(w.word)::tsquery as word_query
    from unnest(tsvector_to_array(to_tsvector('english', coalesce(query_text, '')))) as w(word)
  ),

  -- How rare each word is. A word found in a few chunks ("grease") says a
  -- lot; a word found in most of them ("tenant") says little. This is the
  -- IDF part of BM25, the classic keyword ranking; Postgres's own ts_rank
  -- doesn't do it, so a question with "tenant" in it would otherwise favour
  -- every chunk that mentions tenants.
  word_weights as (
    select qw.word_query,
           ln(1 + (n.total - df.hits + 0.5) / (df.hits + 0.5)) as weight
    from question_words qw
    cross join (select count(*)::double precision as total from allowed) n
    cross join lateral (
      select count(*)::double precision as hits from allowed a where a.fts @@ qw.word_query
    ) df
  ),

  -- 2. Score every allowed chunk both ways.
  scored as (
    select
      a.id,
      1 - (a.embedding operator(extensions.<=>) query_embedding) as similarity,
      kw.score as keyword_score,
      coalesce(kw.matched = (select count(*) from question_words) and kw.matched > 0, false)
        as all_words_match
    from allowed a
    left join lateral (
      -- Sum of the weights of the question words this chunk contains;
      -- ts_rank_cd (how often and how close together) only breaks ties.
      select sum(ww.weight) + 0.01 * max(ts_rank_cd(a.fts, ww.word_query, 1)) as score,
             count(*) as matched
      from word_weights ww
      where a.fts @@ ww.word_query
      having count(*) > 0
    ) kw on true
  ),

  ranked as (
    select
      s.*,
      case when s.similarity is not null then
        row_number() over (order by s.similarity desc nulls last, s.id)
      end::integer as vector_rank,
      case when s.keyword_score is not null then
        row_number() over (order by s.keyword_score desc nulls last, s.id)
      end::integer as keyword_rank
    from scored s
  ),

  -- 3. Reciprocal rank fusion over the top candidates of each list.
  fused as (
    select
      r.*,
      coalesce(case when r.vector_rank  <= candidate_count
                    then semantic_weight / (rrf_k + r.vector_rank) end, 0)
    + coalesce(case when r.keyword_rank <= candidate_count
                    then keyword_weight / (rrf_k + r.keyword_rank) end, 0) as rrf_score
    from ranked r
    where r.vector_rank <= candidate_count or r.keyword_rank <= candidate_count
  )

  select
    f.id, d.id, d.title, d.version, d.effective_date, d.property_id, p.name,
    c.section_path, c.page_start, c.page_end, c.content,
    f.similarity, f.keyword_score, f.all_words_match,
    f.vector_rank, f.keyword_rank, f.rrf_score::double precision
  from fused f
  join public.chunks c on c.id = f.id
  join public.documents d on d.id = c.document_id
  left join public.properties p on p.id = d.property_id
  -- 4. The score floor: no strong match anywhere means no rows.
  where exists (
    select 1 from fused s
    where s.similarity >= min_similarity or s.all_words_match
  )
  order by f.rrf_score desc, f.id
  limit greatest(1, least(coalesce(match_count, 8), 50));
$$;
