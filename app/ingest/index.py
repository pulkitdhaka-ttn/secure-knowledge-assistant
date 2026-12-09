from __future__ import annotations

import json
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer

from app.config import get_settings
from app.ingest.loader import ChunkRecord, load_markdown_corpus


class KnowledgeIndex:
    def __init__(self) -> None:
        settings = get_settings()
        settings.chroma_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(settings.chroma_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name="knowledge_chunks",
            metadata={"hnsw:space": "cosine"},
        )
        self._embedder: SentenceTransformer | None = None
        self._embedding_model_name = settings.embedding_model

    @property
    def embedder(self) -> SentenceTransformer:
        if self._embedder is None:
            self._embedder = SentenceTransformer(self._embedding_model_name)
        return self._embedder

    def clear(self) -> None:
        name = self._collection.name
        self._client.delete_collection(name)
        self._collection = self._client.get_or_create_collection(
            name=name,
            metadata={"hnsw:space": "cosine"},
        )

    def build_from_docs(self) -> int:
        settings = get_settings()
        self.clear()
        chunks = load_markdown_corpus(settings.docs_dir, chunk_mode=settings.chunk_mode)
        if not chunks:
            return 0

        texts = [c.text for c in chunks]
        ids = [c.chunk_id for c in chunks]
        metadatas = [_chunk_metadata(c) for c in chunks]
        embeddings = self.embedder.encode(texts, show_progress_bar=False).tolist()

        batch = 64
        for i in range(0, len(ids), batch):
            self._collection.add(
                ids=ids[i : i + batch],
                documents=texts[i : i + batch],
                metadatas=metadatas[i : i + batch],
                embeddings=embeddings[i : i + batch],
            )

        manifest = settings.chroma_dir / "manifest.json"
        manifest.write_text(
            json.dumps({"chunk_count": len(chunks), "chunk_mode": settings.chunk_mode}, indent=2),
            encoding="utf-8",
        )
        return len(chunks)

    def is_ready(self) -> bool:
        return self._collection.count() > 0


def _chunk_metadata(chunk: ChunkRecord) -> dict:
    return {
        "title": chunk.meta.title,
        "doc_id": chunk.meta.doc_id,
        "team": chunk.meta.team,
        "date": chunk.meta.date,
        "version": chunk.meta.version,
        "section_title": chunk.section_title,
        "section_slug": chunk.section_slug,
        "section_path": chunk.section_path,
    }


_index: KnowledgeIndex | None = None
_tfidf_index = None
_ollama_index = None


def get_index():
    global _index, _tfidf_index, _ollama_index
    settings = get_settings()
    if settings.retrieval_backend == "ollama":
        if _ollama_index is None:
            from app.ingest.embed_index import OllamaEmbeddingIndex

            _ollama_index = OllamaEmbeddingIndex()
        return _ollama_index
    if settings.retrieval_backend == "tfidf":
        if _tfidf_index is None:
            from app.ingest.tfidf_index import TfidfKnowledgeIndex

            _tfidf_index = TfidfKnowledgeIndex()
        return _tfidf_index

    if _index is None:
        _index = KnowledgeIndex()
    return _index