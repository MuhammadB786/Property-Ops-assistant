Backend code.

- `ingest/` (phase 2): turns PDF, Word, Markdown and text files into
  section-based chunks with page numbers and gte-small embeddings, and saves
  them to Supabase. Run it with `scripts/ingest.py`. Design: `docs/ingestion.md`.
- `search/` (phase 3): embeds a question and calls the `match_chunks`
  database function (hybrid search with filters and a score floor). Try it
  with `scripts/search.py`. Design and test results: `docs/search.md`.
- FastAPI endpoints for upload and intake come in phases 6 and 8.
