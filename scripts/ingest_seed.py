"""Load the fictional Northstar document library into Supabase.

    uv run scripts/ingest_seed.py

Reads seed/documents/manifest.yaml and adds each file in order. Safe to run
again: files already uploaded are recognised by their hash and skipped.
"""

import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))  # scripts/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root (backend/)

from supabase import create_client  # noqa: E402

from backend.ingest import DocumentMeta, ingest_file  # noqa: E402
from backend.ingest.embedding import get_embedder  # noqa: E402
from ingest import print_result  # noqa: E402
from settings import require  # noqa: E402

SEED_DIR = Path(__file__).resolve().parent.parent / "seed" / "documents"


def main() -> None:
    client = create_client(require("SUPABASE_URL"), require("SUPABASE_SECRET_KEY"))
    manifest = yaml.safe_load((SEED_DIR / "manifest.yaml").read_text(encoding="utf-8"))
    embedder = get_embedder()
    print("The first file also loads the embedding model (about 70 MB to download the first time).")

    failed = 0
    for entry in manifest["documents"]:
        print(entry["file"])
        meta = DocumentMeta(
            doc_type=entry["type"],
            audience=entry["audience"],
            title=entry["title"],
            property=entry.get("property"),
            min_role=entry.get("min_role", "staff"),
            effective_date=entry.get("effective_date"),
        )
        try:
            print_result(ingest_file(client, SEED_DIR / entry["file"], meta, embedder))
        except Exception as exc:
            print(f"  error: {exc}")
            failed += 1

    print(f"\nDone: {len(manifest['documents']) - failed} of {len(manifest['documents'])} files OK.")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
