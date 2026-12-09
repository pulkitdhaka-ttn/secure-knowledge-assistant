from __future__ import annotations

import httpx
import numpy as np

from app.config import get_settings
from app.ingest.loader import ChunkRecord, load_markdown_corpus

# nomic-embed-text expects these task prefixes for best retrieval quality
_DOC_PREFIX = "search_document: "
_QUERY_PREFIX = "search_query: "
_BATCH_SIZE = 32


class OllamaEmbeddingIndex:
  """In-memory semantic index using a local Ollama embedding model.

  Built from the docs folder on startup; nothing is persisted to disk.
  """

  def __init__(self) -> None:
    self._chunks: list[ChunkRecord] = []
    self._vectors: np.ndarray | None = None
    self.build_from_docs()

  def _embed(self, texts: list[str]) -> np.ndarray:
    settings = get_settings()
    vectors: list[list[float]] = []
    with httpx.Client(timeout=120.0) as client:
      for start in range(0, len(texts), _BATCH_SIZE):
        response = client.post(
          f"{settings.ollama_base_url}/api/embed",
          json={"model": settings.embed_model, "input": texts[start : start + _BATCH_SIZE]},
        )
        response.raise_for_status()
        vectors.extend(response.json()["embeddings"])
    matrix = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.clip(norms, 1e-12, None)

  def build_from_docs(self) -> int:
    settings = get_settings()
    self._chunks = load_markdown_corpus(settings.docs_dir, chunk_mode=settings.chunk_mode)
    if not self._chunks:
      self._vectors = None
      return 0
    self._vectors = self._embed([_DOC_PREFIX + c.text for c in self._chunks])
    return len(self._chunks)

  def is_ready(self) -> bool:
    return bool(self._chunks) and self._vectors is not None

  def query_team(self, team_filter: set[str], query: str, *, top_k: int = 10) -> list[tuple[ChunkRecord, float]]:
    if not self.is_ready():
      return []
    assert self._vectors is not None
    query_vec = self._embed([_QUERY_PREFIX + query])[0]
    scores = self._vectors @ query_vec
    out: list[tuple[ChunkRecord, float]] = []
    for idx in np.argsort(scores)[::-1]:
      chunk = self._chunks[int(idx)]
      if chunk.meta.team not in team_filter:
        continue
      out.append((chunk, float(scores[int(idx)])))
      if len(out) >= top_k:
        break
    return out

  def all_chunks_for_team(self, team_filter: set[str]) -> list[ChunkRecord]:
    return [c for c in self._chunks if c.meta.team in team_filter]

  def get_by_doc_and_slug(self, doc_id: str, section_slug: str) -> str | None:
    slug = section_slug.lower().strip()
    for chunk in self._chunks:
      if chunk.meta.doc_id == doc_id and chunk.section_slug == slug:
        return chunk.text
    return None

  def doc_team(self, doc_id: str) -> str | None:
    for chunk in self._chunks:
      if chunk.meta.doc_id == doc_id:
        return chunk.meta.team
    return None

  @property
  def chunk_count(self) -> int:
    return len(self._chunks)
