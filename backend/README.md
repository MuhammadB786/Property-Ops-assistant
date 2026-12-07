Backend code.

- `ingest/` (phase 2): turns PDF, Word, Markdown and text files into
  section-based chunks with page numbers and gte-small embeddings, and saves
  them to Supabase. Run it with `scripts/ingest.py`. Design: `docs/ingestion.md`.
- `search/` (phase 3): embeds a question and calls the `match_chunks`
  database function (hybrid search with filters and a score floor). Try it
  with `scripts/search.py`. Design and test results: `docs/search.md`.
- `api/` (phase 6): the web app's FastAPI backend. Login check, document
  library, upload (runs the ingest pipeline), search, approval queue. Run it
  with `uv run uvicorn backend.api.app:app --port 8000`. Design and run
  steps: `web/README.md`.
- `intake/` (phase 8): urgency rules from the emergency procedure, tenant
  request intake, approval and digest emails, signed approval links. Used by
  `api/work_orders.py` and the MCP server. Design: `docs/work-orders.md`.
