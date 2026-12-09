from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from app.acl import Team, allowed_doc_teams, can_access_doc
from app.config import get_settings
from app.ingest.embed_index import OllamaEmbeddingIndex
from app.ingest.index import KnowledgeIndex, get_index
from app.ingest.tfidf_index import TfidfKnowledgeIndex, _overlap_rerank

# In-memory backends share one interface (query_team, all_chunks_for_team, ...)
_MEMORY_INDEXES = (TfidfKnowledgeIndex, OllamaEmbeddingIndex)


@dataclass(frozen=True)
class RetrievedChunk:
    doc_id: str
    title: str
    team: str
    section_title: str
    section_slug: str
    section_path: str
    text: str
    score: float


def _chunk_from_record(chunk, score: float) -> RetrievedChunk:
    return RetrievedChunk(
        doc_id=chunk.meta.doc_id,
        title=chunk.meta.title,
        team=chunk.meta.team,
        section_title=chunk.section_title,
        section_slug=chunk.section_slug,
        section_path=chunk.section_path,
        text=chunk.text,
        score=score,
    )


@lru_cache
def _cross_encoder(model_name: str):
    from sentence_transformers import CrossEncoder

    return CrossEncoder(model_name)


def search_knowledge(team: Team, query: str, *, top_k: int = 5, min_score: float | None = None) -> list[RetrievedChunk]:
    settings = get_settings()
    index = get_index()
    if not index.is_ready():
        return []

    allowed = allowed_doc_teams(team)

    if isinstance(index, _MEMORY_INDEXES):
        candidates = index.query_team(allowed, query, top_k=top_k * 4)
        if isinstance(index, TfidfKnowledgeIndex):
            ranked = sorted(
                ((c, _overlap_rerank(query, c, s)) for c, s in candidates),
                key=lambda x: x[1],
                reverse=True,
            )[:top_k]
        else:
            # Drop weak semantic matches so out-of-scope questions get "not found"
            cutoff = settings.min_relevance_score if min_score is None else min_score
            ranked = [(c, s) for c, s in candidates if s >= cutoff][:top_k]
        return [_chunk_from_record(c, float(s)) for c, s in ranked]

    assert isinstance(index, KnowledgeIndex)
    query_vec = index.embedder.encode([query])[0].tolist()
    raw = index._collection.query(
        query_embeddings=[query_vec],
        n_results=min(25, max(10, top_k * 4)),
        include=["documents", "metadatas", "distances"],
    )

    candidates_chroma: list[RetrievedChunk] = []
    docs = (raw.get("documents") or [[]])[0]
    metas = (raw.get("metadatas") or [[]])[0]
    dists = (raw.get("distances") or [[]])[0]

    for doc, meta, dist in zip(docs, metas, dists):
        if meta["team"] not in allowed:
            continue
        candidates_chroma.append(
            RetrievedChunk(
                doc_id=meta["doc_id"],
                title=meta["title"],
                team=meta["team"],
                section_title=meta["section_title"],
                section_slug=meta["section_slug"],
                section_path=meta["section_path"],
                text=doc,
                score=1.0 - float(dist),
            )
        )

    if not candidates_chroma:
        return []

    pairs = [[query, c.text] for c in candidates_chroma]
    reranker = _cross_encoder(settings.rerank_model)
    scores = reranker.predict(pairs)
    ranked_chroma = sorted(zip(candidates_chroma, scores), key=lambda x: float(x[1]), reverse=True)[:top_k]

    return [
        RetrievedChunk(
            doc_id=c.doc_id,
            title=c.title,
            team=c.team,
            section_title=c.section_title,
            section_slug=c.section_slug,
            section_path=c.section_path,
            text=c.text,
            score=float(s),
        )
        for c, s in ranked_chroma
    ]


def list_document_sources(team: Team) -> list[dict]:
    index = get_index()
    if not index.is_ready():
        return []

    if isinstance(index, _MEMORY_INDEXES):
        seen: dict[str, dict] = {}
        for chunk in index.all_chunks_for_team(allowed_doc_teams(team)):
            if not can_access_doc(team, chunk.meta.team):
                continue
            doc_id = chunk.meta.doc_id
            if doc_id in seen:
                continue
            seen[doc_id] = {
                "doc_id": doc_id,
                "title": chunk.meta.title,
                "team": chunk.meta.team,
                "version": chunk.meta.version,
            }
        return sorted(seen.values(), key=lambda x: x["title"].lower())

    assert isinstance(index, KnowledgeIndex)
    all_meta = index._collection.get(include=["metadatas"])
    metas = all_meta.get("metadatas") or []
    seen = {}
    for meta in metas:
        if not can_access_doc(team, meta["team"]):
            continue
        doc_id = meta["doc_id"]
        if doc_id in seen:
            continue
        seen[doc_id] = {
            "doc_id": doc_id,
            "title": meta["title"],
            "team": meta["team"],
            "version": meta.get("version", ""),
        }
    return sorted(seen.values(), key=lambda x: x["title"].lower())


def get_section_text(team: Team, doc_id: str, section_slug: str) -> str | None:
    if not can_access_doc_by_id(team, doc_id):
        return None

    index = get_index()
    slug = section_slug.lower().strip()

    if isinstance(index, _MEMORY_INDEXES):
        return index.get_by_doc_and_slug(doc_id, slug)

    assert isinstance(index, KnowledgeIndex)
    results = index._collection.get(where={"doc_id": doc_id}, include=["documents", "metadatas"])
    for doc, meta in zip(results.get("documents") or [], results.get("metadatas") or []):
        if meta["section_slug"] == slug:
            return doc
    return None


def can_access_doc_by_id(team: Team, doc_id: str) -> bool:
    index = get_index()
    if isinstance(index, _MEMORY_INDEXES):
        doc_team = index.doc_team(doc_id)
        if doc_team is None:
            return False
        return can_access_doc(team, doc_team)

    assert isinstance(index, KnowledgeIndex)
    results = index._collection.get(where={"doc_id": doc_id}, include=["metadatas"], limit=1)
    metas = results.get("metadatas") or []
    if not metas:
        return False
    return can_access_doc(team, metas[0]["team"])
