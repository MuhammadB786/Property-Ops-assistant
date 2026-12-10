"""Phase 7: does the Supabase edge function give the same gte-small vectors
as the stored ones?

The 17 seed documents were embedded on a laptop with sentence-transformers
(PyTorch). From phase 7 on, questions and new uploads are embedded by the
edge function supabase/functions/embed (Supabase's built-in gte-small).
Search compares the two, so they must agree. This script re-embeds stored
chunks with the edge function and compares:

  * cosine similarity with the stored vector (1.0 = identical)
  * gte-small token counts from the tokenizer file vs. the stored counts
    (the chunker uses these to keep chunks under 450 tokens)

    uv run scripts/check_embedding_parity.py              all chunks
    uv run scripts/check_embedding_parity.py --limit 20   a quick look

Uses SUPABASE_URL and SUPABASE_SECRET_KEY from .env. Read-only.
Exits with an error if any chunk is below --min-cosine (CI runs it).
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # scripts/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root

from settings import require  # noqa: E402
from supabase import create_client  # noqa: E402

from backend.ingest.chunking import embed_text  # noqa: E402
from backend.ingest.embedding import EdgeEmbedder, GteTokenizer  # noqa: E402


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = sum(x * x for x in a) ** 0.5
    nb = sum(y * y for y in b) ** 0.5
    return dot / (na * nb)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--limit", type=int, default=0, help="only the first N chunks")
    parser.add_argument("--min-cosine", type=float, default=0.98)
    parser.add_argument("--summary", help="append a Markdown table to this file (GitHub step summary)")
    args = parser.parse_args()

    url, secret = require("SUPABASE_URL"), require("SUPABASE_SECRET_KEY")
    client = create_client(url, secret)
    query = client.table("chunks").select("id, section_path, content, embedding, token_count").order("id")
    rows = (query.limit(args.limit) if args.limit else query).execute().data
    if not rows:
        sys.exit("No chunks found. Run scripts/ingest_seed.py first.")

    edge = EdgeEmbedder(url, secret, secret)
    texts = [embed_text(r["section_path"], r["content"]) for r in rows]
    vectors = edge.embed(texts)

    sims, token_diffs = [], []
    for r, text, v in zip(rows, texts, vectors):
        stored = r["embedding"]
        stored = json.loads(stored) if isinstance(stored, str) else stored
        sims.append((cosine(v, stored), r["id"], r["section_path"]))
        if r.get("token_count") is not None:
            token_diffs.append(GteTokenizer.count_tokens(text) - r["token_count"])

    values = sorted(s for s, *_ in sims)
    worst = sorted(sims)[:5]
    token_mismatches = sum(1 for d in token_diffs if d != 0)
    lines = [
        f"Chunks compared: {len(values)}",
        f"Cosine with stored vector: min {values[0]:.5f}, 5th pct {values[len(values) // 20]:.5f}, "
        f"mean {statistics.mean(values):.5f}",
        f"Token counts that differ from the stored ones: {token_mismatches} of {len(token_diffs)}"
        + (f" (largest difference {max(token_diffs, key=abs):+d})" if token_mismatches else ""),
        "Lowest:",
        *[f"  {s:.5f}  S{cid}  {path[:70]}" for s, cid, path in worst],
    ]
    print("\n".join(lines))
    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as fh:
            fh.write("### Edge embeddings vs stored vectors\n\n```\n" + "\n".join(lines) + "\n```\n")
    if values[0] < args.min_cosine:
        sys.exit(f"FAIL: lowest cosine {values[0]:.5f} is below {args.min_cosine}")
    if token_mismatches:
        sys.exit("FAIL: the tokenizer file counts tokens differently from sentence-transformers")
    print("PASS")


if __name__ == "__main__":
    main()
