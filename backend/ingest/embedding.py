"""Turn text into embeddings with gte-small, on this computer, for free.

An embedding is a list of 384 numbers that captures what a piece of text is
about. Texts with similar meaning get similar numbers, so "pipe burst" and
"water leak" end up close together even though they share no words. Phase 3's
search compares the question's numbers with every chunk's numbers.

The model (about 70 MB) downloads from Hugging Face the first time and is
cached after that. It runs on the CPU; no GPU or API key needed.

The same model must embed both the chunks (here) and the questions (phase 3),
or the numbers aren't comparable.
"""

from functools import cached_property

MODEL_NAME = "thenlper/gte-small"
DIMENSIONS = 384


class Embedder:
    def __init__(self, model_name: str = MODEL_NAME) -> None:
        self.model_name = model_name

    @cached_property
    def model(self):
        # Imported here because loading PyTorch takes a few seconds; commands
        # like --help or --dry-run without embeddings stay quick.
        from sentence_transformers import SentenceTransformer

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
