"""Ask the document library a question and see what the search finds.

    uv run scripts/search.py "A tenant clogged the drain with grease. Who pays?"
    uv run scripts/search.py "How big can a dog be?" --property "Maple Court"
    uv run scripts/search.py "plumber rates" --as staff.maple@example.com
    uv run scripts/search.py "pool hours" --no-floor     (show weak matches too)

Logs in as one of the demo users (default: admin@example.com) with
DEMO_USER_PASSWORD from .env, so the results are exactly what that person
is allowed to see.
"""

import argparse
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # scripts/ (settings.py)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # repo root (backend/)

from supabase import create_client  # noqa: E402

from backend.ingest.embedding import get_embedder  # noqa: E402
from backend.search import find_property_id, search  # noqa: E402
from settings import require  # noqa: E402


def login(email: str):
    client = create_client(require("SUPABASE_URL"), require("SUPABASE_PUBLISHABLE_KEY"))
    client.auth.sign_in_with_password({"email": email, "password": require("DEMO_USER_PASSWORD")})
    return client


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("question")
    parser.add_argument("--as", dest="email", default="admin@example.com", help="demo login to search as")
    parser.add_argument("--property", help="limit to one property (plus company-wide documents)")
    parser.add_argument("--top", type=int, default=5, help="how many results (default 5)")
    parser.add_argument("--no-floor", action="store_true", help="turn off the 'no strong match' floor")
    args = parser.parse_args()

    client = login(args.email)
    property_id = None
    if args.property:
        property_id = find_property_id(client, args.property)
        if property_id is None:
            sys.exit(f"No single property matching '{args.property}' that {args.email} can see.")

    result = search(
        client, args.question, get_embedder(), property_id=property_id,
        match_count=args.top, min_similarity=0 if args.no_floor else None,
    )
    print(f"Q: {args.question}   (as {args.email}{', ' + args.property if args.property else ''})\n")
    if not result.strong:
        print("No strong match: the documents don't seem to cover this.")
        return
    for i, h in enumerate(result.hits, 1):
        kw = f"#{h.keyword_rank}" if h.keyword_rank else "-"
        print(f"{i}. {h.citation}   (version {h.document_version})")
        print(f"   meaning {h.similarity:.3f} (#{h.vector_rank})   keywords {kw}   fused {h.rrf_score:.4f}")
        print(textwrap.indent(textwrap.shorten(h.content, 240), "   "))
        print()


if __name__ == "__main__":
    main()
