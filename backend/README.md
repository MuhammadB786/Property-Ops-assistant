Backend code.

- `ingest/` (phase 2): turns PDF, Word, Markdown and text files into
  section-based chunks with page numbers and gte-small embeddings, and saves
  them to Supabase. Run it with `scripts/ingest.py`. Design: `docs/ingestion.md`.
- FastAPI endpoints for search, upload and intake come in phases 3, 6 and 8.
