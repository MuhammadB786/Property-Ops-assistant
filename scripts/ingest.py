"""Add one or more files to the document library.

    uv run scripts/ingest.py FILE [FILE ...] --type policy --audience tenant
        [--title "Pet policy"] [--property "Maple Court Apartments"]
        [--min-role staff] [--effective-date 2026-01-01] [--dry-run]

--dry-run reads and chunks the files and prints the chunks without saving
anything, and doesn't need .env. Use it to see how a document will be split.

A file whose title (and property) matches an existing document becomes its
next version, and the old version stops being current. Uploading exactly the
same file twice is caught and skipped.
"""

import argparse
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # scripts/ (settings.py)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root (backend/)

from backend.ingest import DocumentMeta, ingest_file, prepare  # noqa: E402
from backend.ingest.embedding import get_embedder  # noqa: E402
from backend.ingest.pipeline import AUDIENCES, DOC_TYPES, ROLES  # noqa: E402


def print_result(result) -> None:
    if result.status == "duplicate":
        print(f"  skipped: same file already uploaded as '{result.title}' v{result.version}")
        return
    if result.status == "needs_ocr":
        print(f"  saved as NEEDS OCR (scanned, no text): '{result.title}' v{result.version}")
    else:
        plural = "" if result.pages == 1 else "s"
        pages = f", {result.pages} page{plural}" if result.pages else ""
        print(f"  added '{result.title}' v{result.version}: {result.chunks} chunks{pages}")
        if result.replaced:
            print("  the previous version is no longer current")
    for warning in result.warnings:
        print(f"  warning: {warning}")


def print_preview(prepared) -> None:
    ex = prepared.extracted
    print(f"  title: {prepared.title}   pages: {ex.page_count or '-'}   chunks: {len(prepared.chunks)}")
    if ex.needs_ocr:
        print("  NEEDS OCR: no text layer (scanned file)")
    for warning in ex.warnings:
        print(f"  warning: {warning}")
    for c in prepared.chunks:
        if c.page_start is None:
            pages = "-"
        elif c.page_start == c.page_end:
            pages = f"p.{c.page_start}"
        else:
            pages = f"pp.{c.page_start}-{c.page_end}"
        print(f"\n  [{c.chunk_index}] {c.section_path}  ({pages}, {c.token_count} tokens)")
        for line in c.content.splitlines():
            print(f"      {line}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--type", required=True, choices=DOC_TYPES, dest="doc_type")
    parser.add_argument("--audience", required=True, choices=AUDIENCES)
    parser.add_argument("--title", help="defaults to the title inside the file, then the file name")
    parser.add_argument("--property", help="property name; leave out for company-wide documents")
    parser.add_argument("--min-role", default="staff", choices=ROLES)
    parser.add_argument("--effective-date", type=date.fromisoformat, help="YYYY-MM-DD")
    parser.add_argument("--dry-run", action="store_true", help="show the chunks, save nothing")
    args = parser.parse_args()

    if args.title and len(args.files) > 1:
        parser.error("--title only makes sense with one file")
    meta = DocumentMeta(
        doc_type=args.doc_type,
        audience=args.audience,
        title=args.title,
        property=args.property,
        min_role=args.min_role,
        effective_date=args.effective_date,
    )
    embedder = get_embedder()

    client = None
    if not args.dry_run:
        from supabase import create_client

        from settings import require

        client = create_client(require("SUPABASE_URL"), require("SUPABASE_SECRET_KEY"))

    failed = False
    for path in args.files:
        print(f"{path.name}")
        if not path.is_file():
            print("  error: file not found")
            failed = True
            continue
        try:
            if args.dry_run:
                print_preview(prepare(path, meta, embedder, with_embeddings=False))
            else:
                print_result(ingest_file(client, path, meta, embedder))
        except Exception as exc:  # keep going with the other files
            print(f"  error: {exc}")
            failed = True
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
