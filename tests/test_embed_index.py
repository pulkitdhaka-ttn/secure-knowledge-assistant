import zlib

import numpy as np
import pytest

from app.acl import Team, allowed_doc_teams
from app.ingest.embed_index import OllamaEmbeddingIndex

DIM = 64


def _fake_embed(self, texts):
    # Deterministic bag-of-words hashing stands in for Ollama in unit tests
    vectors = np.zeros((len(texts), DIM), dtype=np.float32)
    for row, text in enumerate(texts):
        for word in text.lower().split():
            vectors[row, zlib.crc32(word.encode()) % DIM] += 1.0
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.clip(norms, 1e-12, None)


@pytest.fixture
def index(monkeypatch):
    monkeypatch.setattr(OllamaEmbeddingIndex, "_embed", _fake_embed)
    return OllamaEmbeddingIndex()


def test_index_builds_chunks(index):
    assert index.is_ready()
    assert index.chunk_count > 0


def test_query_respects_team_filter(index):
    results = index.query_team(allowed_doc_teams(Team.FINANCE), "salary bands Band C", top_k=10)
    assert results
    assert all(chunk.meta.team in {"finance", "all"} for chunk, _ in results)


def test_query_scores_are_sorted_descending(index):
    results = index.query_team(allowed_doc_teams(Team.GENERAL), "office hours", top_k=5)
    scores = [score for _, score in results]
    assert scores == sorted(scores, reverse=True)
