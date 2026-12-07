"""Phase 3: find the chunks that best answer a question.

The heavy lifting happens in the database function public.match_chunks
(supabase/migrations/20261207000200_hybrid_search.sql). This module embeds the
question with the same gte-small model used at ingestion, calls the function,
and wraps each row with a ready-made citation label.

Pass a Supabase client that is logged in AS THE PERSON ASKING (publishable
key + their login). Row-level security then limits the search to documents
that person may read. A client made with the secret key sees everything.
"""

from dataclasses import dataclass

from backend.ingest.embedding import Embedder


@dataclass
class Hit:
    chunk_id: int
    document_id: str
    document_title: str
    document_version: int
    effective_date: str | None
    property_name: str | None
    section_path: str
    page_start: int | None
    page_end: int | None
    content: str
    similarity: float
    keyword_score: float | None
    all_words_match: bool
    vector_rank: int | None
    keyword_rank: int | None
    rrf_score: float

    @property
    def pages(self) -> str:
        if self.page_start is None:
            return ""
        if self.page_end in (None, self.page_start):
            return f"p. {self.page_start}"
        return f"pp. {self.page_start}-{self.page_end}"

    @property
    def citation(self) -> str:
        """e.g. 'S26: Rent and late fee policy > Late fees, p. 1'.

        section_path already starts with the document title."""
        label = f"S{self.chunk_id}: {self.section_path}"
        return f"{label}, {self.pages}" if self.pages else label


@dataclass
class SearchResult:
    question: str
    hits: list[Hit]

    @property
    def strong(self) -> bool:
        """False means "no strong match": the documents don't cover this."""
        return bool(self.hits)


def to_vector_text(vector: list[float]) -> str:
    # pgvector reads '[0.1,0.2,...]'. Sending text avoids any doubt about how
    # the API converts a JSON list.
    return "[" + ",".join(str(x) for x in vector) + "]"


def find_property_id(client, name: str) -> str | None:
    """Property id by name (case-insensitive), among properties the caller can see."""
    rows = client.table("properties").select("id, name").ilike("name", name.strip()).execute().data
    if not rows:
        rows = client.table("properties").select("id, name").ilike("name", f"%{name.strip()}%").execute().data
    return rows[0]["id"] if len(rows) == 1 else None


def search(
    client,
    question: str,
    embedder: Embedder,
    *,
    property_id: str | None = None,
    match_count: int = 8,
    min_similarity: float | None = None,
    vector: list[float] | None = None,
    tuning: dict | None = None,
) -> SearchResult:
    """Hybrid search. min_similarity=None uses the database's tuned default;
    0 turns the score floor off (useful for tuning)."""
    if vector is None:
        vector = embedder.embed([question])[0]
    params = {
        "query_embedding": to_vector_text(vector),
        "query_text": question,
        "match_count": match_count,
        "filter_property_id": property_id,
    }
    if min_similarity is not None:
        params["min_similarity"] = min_similarity
    # Optional overrides of match_chunks' other knobs, e.g.
    # {"keyword_weight": 0.5, "rrf_k": 60}. Used when tuning.
    params.update(tuning or {})
    rows = client.rpc("match_chunks", params).execute().data or []
    hits = [
        Hit(
            chunk_id=r["chunk_id"],
            document_id=r["document_id"],
            document_title=r["document_title"],
            document_version=r["document_version"],
            effective_date=r["effective_date"],
            property_name=r["property_name"],
            section_path=r["section_path"],
            page_start=r["page_start"],
            page_end=r["page_end"],
            content=r["content"],
            similarity=r["similarity"],
            keyword_score=r["keyword_score"],
            all_words_match=r["all_words_match"],
            vector_rank=r["vector_rank"],
            keyword_rank=r["keyword_rank"],
            rrf_score=r["rrf_score"],
        )
        for r in rows
    ]
    return SearchResult(question=question, hits=hits)


__all__ = ["Hit", "SearchResult", "find_property_id", "search", "to_vector_text"]
