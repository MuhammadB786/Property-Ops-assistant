import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SEED = ROOT / "seed" / "documents"


def rough_tokens(text: str) -> int:
    """Stand-in for the gte-small tokenizer: about 1.3 tokens per word."""
    return int(len(text.split()) * 1.3) + 2


class FakeEmbedder:
    """Same interface as backend.ingest.embedding.Embedder, without the
    70 MB model: tests stay fast and work offline. Vectors are made from a
    hash of the text, so they are stable but meaningless."""

    def count_tokens(self, text: str) -> int:
        return rough_tokens(text)

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            digest = hashlib.sha256(text.encode()).digest() * 12  # 384 bytes
            vector = [b / 255 - 0.5 for b in digest[:384]]
            norm = sum(x * x for x in vector) ** 0.5
            out.append([round(x / norm, 6) for x in vector])
        return out


@pytest.fixture
def fake_embedder() -> FakeEmbedder:
    return FakeEmbedder()
