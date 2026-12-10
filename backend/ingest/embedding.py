"""Turn text into embeddings with gte-small, for free.

An embedding is a list of 384 numbers that captures what a piece of text is
about. Texts with similar meaning get similar numbers, so "pipe burst" and
"water leak" end up close together even though they share no words. Phase 3's
search compares the question's numbers with every chunk's numbers.

The same model must embed both the chunks and the questions, or the numbers
aren't comparable. Two ways to run gte-small, giving the same numbers:

  EMBEDDER=edge   (default, phase 7) Supabase runs gte-small for us in the
                  Edge Function supabase/functions/embed. Nothing big to
                  install, so the API fits on Vercel and the MCP server needs
                  no PyTorch.
  EMBEDDER=local  sentence-transformers + PyTorch on this computer (phases
                  2-6). Needs `uv sync --group local` (about 1-5 GB).

CI checks that both give the same vectors (scripts/check_embedding_parity.py).

Chunking counts gte-small tokens (max 450 per chunk). The edge setup uses
the model's own tokenizer file (about 700 KB, downloaded once from Hugging
Face) through the small `tokenizers` package, so chunks come out the same.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from functools import cached_property

import httpx

MODEL_NAME = "thenlper/gte-small"
DIMENSIONS = 384


# ---------------------------------------------------------------------------
# Local: sentence-transformers (PyTorch)
# ---------------------------------------------------------------------------
class Embedder:
    """gte-small on this computer's CPU. Needs `uv sync --group local`."""

    def __init__(self, model_name: str = MODEL_NAME) -> None:
        self.model_name = model_name

    @cached_property
    def model(self):
        # Imported here because loading PyTorch takes a few seconds; commands
        # like --help or --dry-run without embeddings stay quick.
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise RuntimeError(
                "EMBEDDER=local needs PyTorch: run `uv sync --group local`, "
                "or leave EMBEDDER unset to use the Supabase edge function."
            ) from exc

        return SentenceTransformer(self.model_name, device="cpu")

    def count_tokens(self, text: str) -> int:
        return len(self.model.tokenizer(text, add_special_tokens=True, verbose=False)["input_ids"])

    def embed(self, texts: list[str]) -> list[list[float]]:
        # normalize_embeddings=True scales every vector to length 1, so cosine
        # similarity (what the database index uses) is just a dot product.
        vectors = self.model.encode(
            texts, batch_size=16, normalize_embeddings=True, show_progress_bar=False
        )
        assert vectors.shape[1] == DIMENSIONS, f"expected {DIMENSIONS} numbers, got {vectors.shape[1]}"
        return [[round(float(x), 6) for x in v] for v in vectors]


# ---------------------------------------------------------------------------
# Token counting without PyTorch
# ---------------------------------------------------------------------------
class GteTokenizer:
    """gte-small's tokenizer (the same file sentence-transformers uses)."""

    _lock = threading.Lock()
    _tokenizer = None

    @classmethod
    def get(cls):
        with cls._lock:
            if cls._tokenizer is None:
                from huggingface_hub import hf_hub_download
                from tokenizers import Tokenizer

                if os.environ.get("VERCEL"):  # only /tmp is writable there
                    os.environ.setdefault("HF_HOME", "/tmp/huggingface")
                try:
                    tok = Tokenizer.from_file(hf_hub_download(MODEL_NAME, "tokenizer.json"))
                except Exception:  # older model repos only ship vocab.txt
                    from tokenizers.implementations import BertWordPieceTokenizer

                    tok = BertWordPieceTokenizer(hf_hub_download(MODEL_NAME, "vocab.txt"), lowercase=True)
                tok.no_truncation()  # count every token, like the chunker expects
                tok.no_padding()
                cls._tokenizer = tok
            return cls._tokenizer

    @classmethod
    def count_tokens(cls, text: str) -> int:
        return len(cls.get().encode(text, add_special_tokens=True).ids)


# ---------------------------------------------------------------------------
# Edge: the Supabase Edge Function "embed"
# ---------------------------------------------------------------------------
class EmbeddingError(RuntimeError):
    pass


class EdgeEmbedder:
    """Sends text to supabase/functions/embed and gets gte-small vectors back.

    apikey: the publishable key (or the secret key).
    bearer: a login's access token, or the secret key, or a function that
            returns one (for logins whose token refreshes every hour).
    """

    # Texts per call. The free plan allows 2 s of CPU per call; a full
    # 450-token chunk takes up to ~250 ms. A call that still runs out is split.
    batch_size = 4
    attempts = 3
    retry_wait = 1.5  # seconds

    def __init__(
        self,
        url: str,
        apikey: str,
        bearer: str | Callable[[], str],
        timeout: float = 60,
        transport: httpx.BaseTransport | None = None,  # tests pass a fake one
    ) -> None:
        if not url or not apikey or not bearer:
            raise EmbeddingError("EdgeEmbedder needs SUPABASE_URL, an API key and a token.")
        self.endpoint = url.rstrip("/") + "/functions/v1/embed"
        self.apikey = apikey
        self._bearer = bearer
        self.timeout = timeout
        self.transport = transport

    def bearer(self) -> str:
        return self._bearer() if callable(self._bearer) else self._bearer

    def count_tokens(self, text: str) -> int:
        return GteTokenizer.count_tokens(text)

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        with httpx.Client(timeout=self.timeout, transport=self.transport) as http:
            for i in range(0, len(texts), self.batch_size):
                out.extend(self._embed_batch(http, texts[i : i + self.batch_size]))
        return out

    def _embed_batch(self, http: httpx.Client, texts: list[str]) -> list[list[float]]:
        last = ""
        for attempt in range(self.attempts):
            try:
                res = http.post(
                    self.endpoint,
                    json={"texts": texts},
                    headers={"apikey": self.apikey, "Authorization": f"Bearer {self.bearer()}"},
                )
            except httpx.HTTPError as exc:
                last = f"can't reach the embed function: {exc}"
            else:
                if res.status_code == 200:
                    vectors = res.json()["embeddings"]
                    if len(vectors) != len(texts) or any(len(v) != DIMENSIONS for v in vectors):
                        raise EmbeddingError("the embed function returned the wrong shape")
                    return vectors
                if res.status_code in (401, 403):
                    raise EmbeddingError("the embed function refused the login (401). Log in again.")
                if res.status_code == 404:
                    raise EmbeddingError(
                        "the embed function isn't deployed on this Supabase project (404). "
                        "See deploy/README.md."
                    )
                last = f"embed function answered {res.status_code}: {res.text[:200]}"
                # 546 = the call ran out of CPU or memory: send fewer texts per call.
                if len(texts) > 1 and res.status_code in (500, 502, 503, 504, 546):
                    half = len(texts) // 2
                    return self._embed_batch(http, texts[:half]) + self._embed_batch(http, texts[half:])
            time.sleep(self.retry_wait * (attempt + 1))
        raise EmbeddingError(last)


# ---------------------------------------------------------------------------
# Pick one from the settings
# ---------------------------------------------------------------------------
def embedder_kind() -> str:
    kind = os.environ.get("EMBEDDER", "edge").strip().lower() or "edge"
    if kind not in ("edge", "local"):
        raise EmbeddingError("EMBEDDER must be edge or local")
    return kind


def get_embedder(
    bearer: str | Callable[[], str] | None = None, apikey: str | None = None
) -> Embedder | EdgeEmbedder:
    """The embedder chosen by EMBEDDER (default edge).

    For edge, scripts that have the secret key in .env need no arguments.
    Code acting as a login passes that login's token (or a function giving
    it) and the publishable key.
    """
    if embedder_kind() == "local":
        return Embedder()
    url = os.environ.get("SUPABASE_URL", "").strip()
    secret = os.environ.get("SUPABASE_SECRET_KEY", "").strip()
    publishable = os.environ.get("SUPABASE_PUBLISHABLE_KEY", "").strip()
    if bearer is None:
        if not secret:
            raise EmbeddingError("Missing SUPABASE_SECRET_KEY in .env (needed to call the embed function).")
        return EdgeEmbedder(url, apikey or secret, secret)
    return EdgeEmbedder(url, apikey or publishable, bearer)
