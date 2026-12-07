Fictional Northstar Property Management documents. Not a real company; not legal advice.

- `source/`: the text of each document, in Markdown. Edit these.
- `documents/`: the files that get uploaded (PDF, Word, Markdown, text), built
  from `source/` by `uv run scripts/make_seed_docs.py`, plus `manifest.yaml`
  with each file's title, type, audience, property and date.

Load them with `uv run scripts/ingest_seed.py`.
