from __future__ import annotations

import json
import re

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from app.config import get_settings
from app.ingest.loader import ChunkRecord, load_markdown_corpus


class TfidfKnowledgeIndex:
  """In-memory TF-IDF index rebuilt from the docs folder on startup.

  Not persisted: rebuilding takes well under a second for this corpus, and it
  avoids loading pickled data (unsafe deserialization).
  """

  def __init__(self) -> None:
    self._chunks: list[ChunkRecord] = []
    self._matrix = None
    self._vectorizer: TfidfVectorizer | None = None
    self.build_from_docs()

  def clear(self) -> None:
    self._chunks = []
    self._matrix = None
    self._vectorizer = None

  def build_from_docs(self) -> int:
    settings = get_settings()
    self.clear()
    chunks = load_markdown_corpus(settings.docs_dir, chunk_mode=settings.chunk_mode)
    if not chunks:
      return 0

    texts = [c.text for c in chunks]
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), max_features=20000)
    matrix = vectorizer.fit_transform(texts)
    self._chunks = chunks
    self._vectorizer = vectorizer
    self._matrix = matrix

    settings.chroma_dir.mkdir(parents=True, exist_ok=True)
    manifest = settings.chroma_dir / "manifest.json"
    manifest.write_text(
      json.dumps(
        {"chunk_count": len(chunks), "chunk_mode": settings.chunk_mode, "backend": "tfidf"},
        indent=2,
      ),
      encoding="utf-8",
    )
    return len(chunks)

  def is_ready(self) -> bool:
    return bool(self._chunks) and self._matrix is not None and self._vectorizer is not None

  def query_team(self, team_filter: set[str], query: str, *, top_k: int = 10) -> list[tuple[ChunkRecord, float]]:
    if not self.is_ready():
      return []
    assert self._vectorizer is not None and self._matrix is not None
    q_vec = self._vectorizer.transform([query])
    scores = linear_kernel(q_vec, self._matrix).flatten()
    ranked_idx = np.argsort(scores)[::-1]
    out: list[tuple[ChunkRecord, float]] = []
    for idx in ranked_idx:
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


def _overlap_rerank(query: str, chunk: ChunkRecord, base: float) -> float:
  tokens = set(re.findall(r"[a-z0-9]+", query.lower()))
  hay = chunk.text.lower()
  hits = sum(1 for t in tokens if t in hay)
  return base + 0.05 * hits
