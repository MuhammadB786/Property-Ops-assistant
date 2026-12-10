"""The client for the Supabase edge function "embed" (phase 7), against a
fake function, so it runs without the internet."""

import json

import httpx
import pytest

from backend.ingest.embedding import DIMENSIONS, EdgeEmbedder, EmbeddingError, get_embedder


def fake_function(calls, cpu_limit=None, status=None):
    def handler(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["texts"]
        calls.append((request.headers["apikey"], request.headers["authorization"], len(texts)))
        if status:
            return httpx.Response(status, text="nope")
        if cpu_limit and len(texts) > cpu_limit:
            return httpx.Response(546, text="WORKER_LIMIT")
        return httpx.Response(200, json={"embeddings": [[len(t) / 100] * DIMENSIONS for t in texts]})

    return httpx.MockTransport(handler)


def embedder(calls, **kw):
    e = EdgeEmbedder("https://x.supabase.co/", "sb_publishable_x", lambda: "token-1", transport=fake_function(calls, **kw))
    e.retry_wait = 0
    return e


def test_sends_batches_with_the_login_token_and_keeps_order():
    calls = []
    texts = [f"text {'x' * i}" for i in range(10)]
    vectors = embedder(calls).embed(texts)
    assert [v[0] for v in vectors] == [len(t) / 100 for t in texts]
    assert [n for *_, n in calls] == [4, 4, 2]
    assert calls[0][:2] == ("sb_publishable_x", "Bearer token-1")


def test_a_call_that_runs_out_of_cpu_is_split():
    calls = []
    vectors = embedder(calls, cpu_limit=1).embed(["a", "bb", "ccc", "dddd"])
    assert [v[0] for v in vectors] == [0.01, 0.02, 0.03, 0.04]


def test_refused_login_is_a_clear_error():
    with pytest.raises(EmbeddingError, match="401"):
        embedder([], status=401).embed(["a"])


def test_missing_function_says_how_to_deploy():
    with pytest.raises(EmbeddingError, match="deploy"):
        embedder([], status=404).embed(["a"])


def test_get_embedder_uses_the_secret_key_for_scripts(monkeypatch):
    monkeypatch.setenv("EMBEDDER", "edge")
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_y")
    e = get_embedder()
    assert e.endpoint == "https://x.supabase.co/functions/v1/embed"
    assert (e.apikey, e.bearer()) == ("sb_secret_y", "sb_secret_y")
