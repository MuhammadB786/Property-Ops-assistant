# How documents are organized and ingested (phase 2)

This is the "how did you organize the documents" part of the build.

## The pipeline

```
file ─► hash ─► already uploaded? ─► extract text with pages ─► cut into sections
     ─► embed each chunk (gte-small, on this computer) ─► upload original to Storage
     ─► save document + chunks in one transaction (retires the old version)
```

| Step | Code |
|---|---|
| Extract: PDF, Word, Markdown, plain text | `backend/ingest/extract/` |
| Chunk by section | `backend/ingest/chunking.py` |
| Embed | `backend/ingest/embedding.py` |
| Hash, upload, save | `backend/ingest/pipeline.py` |
| Save + versioning in SQL | `supabase/migrations/20261207000100_document_ingestion.sql` |
| Command line | `scripts/ingest.py`, `scripts/ingest_seed.py` |

## Metadata on every file

| Field | Values | Why |
|---|---|---|
| title | free text | versions are matched on title + property |
| type | policy, procedure, form, lease, other | filter, and shown in citations |
| audience | tenant, staff, vendor | who the document is written for |
| property | one property, or blank for company-wide | property-specific rules beat company rules |
| min role | staff, manager, admin | who may read it (enforced by row-level security) |
| effective date | date | which rule applied when |
| version, is current | set automatically | answers come only from current versions |

## Extraction

Each format becomes the same list of blocks (heading, paragraph, list, table),
each with its page number.

- **PDF** (pdfplumber): headings are lines in a larger font, or short all-bold
  lines. Running headers, footers and page numbers are removed. Tables with
  ruled lines are kept whole. Paragraphs that run over a page break are joined.
- **Scanned PDFs**: if fewer than half the pages have any text, the file is
  saved with status `needs_ocr` and no chunks. It does not replace the current
  version, since it has nothing to search. OCR is a later add-on.
- **Word** (python-docx): Heading styles, list styles and tables. Short
  all-bold paragraphs also count as headings. Page numbers come from the
  page markers Word saves in the file; files not saved by Word fall back to
  explicit page breaks.
- **Markdown and text**: headings from `#`, underlines, CAPITALS or numbering.
  These formats have no pages, so citations give the section only.
- Old `.doc` files are refused with a message to re-save as `.docx`.

## Chunking: by section, not by character count

A fixed-size cut can split "tenants pay for drain clogs" from "caused by
grease", and search then finds half an answer. So:

1. Each heading starts a section. Its path is the chain of headings, starting
   with the document title: `Tenant handbook > Damage and charge-backs > Drain clogs`.
2. A section up to 450 tokens is one chunk. (gte-small reads at most 512
   tokens and silently ignores the rest.)
3. A longer section is split between paragraphs, lists and tables. A list or
   table is only split if it is too big on its own: lists between items,
   tables between rows with the header row repeated, paragraphs between
   sentences.
4. Each chunk is embedded as "path, blank line, text", so a chunk that only
   says "call within 15 minutes" still carries the words of its headings.

Every chunk keeps its section path and page range. Its database id is the
source id Claude cites in phase 5, for example
`[source 42] Tenant handbook > Damage and charge-backs > Drain clogs, p. 2`.

## Versions and duplicates

- Same bytes uploaded again (same SHA-256 hash): skipped, nothing saved.
- Same title and property as an existing document: saved as the next
  version; the old version stays in the database but is no longer current.
- A lock in `ingest_document()` stops two uploads of the same title at once
  from both becoming "version 3".

## Seed data: the fictional Northstar library

`seed/documents/` holds 17 files in all four formats, generated from the text
in `seed/source/` by `scripts/make_seed_docs.py`. It includes the traps the
test set (phase 4) needs:

- **An outdated policy**: the 2024 rent and late fee policy ($50 plus $10 a
  day) is retired by the 2026 one (8% of overdue rent, no daily fee).
- **A property rule that beats a company rule**: Maple Court allows one pet,
  dogs up to 35 lb; the company Pet policy allows two pets, dogs up to 60 lb.
- **Manager-only documents**: vendor rates, and Riverside's key procedure.
- **Answers spread over two documents**: the grease clog question needs the
  Tenant handbook (tenant pays the invoice plus $25) and the Maintenance
  procedure (how staff mark it tenant-caused).
