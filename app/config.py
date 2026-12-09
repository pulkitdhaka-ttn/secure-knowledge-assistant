from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    project_root: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent)
    docs_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent / "sample_docs")
    chroma_dir: Path = Field(default_factory=lambda: Path(__file__).resolve().parent.parent / "data" / "chroma")
    audit_log_path: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parent.parent / "data" / "audit.jsonl"
    )

    api_key_hr: str = "hr_key"
    api_key_finance: str = "finance_key"
    api_key_general: str = "general_key"
    revoked_api_keys: str = ""

    openai_api_key: str | None = None
    # OpenAI-compatible server, e.g. local Ollama: http://localhost:11434/v1
    openai_base_url: str | None = None
    openai_model: str = "gpt-4o-mini"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    rerank_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"

    chunk_mode: str = "subsection"
    # sentence_transformers needs Hugging Face downloads; tfidf works fully offline
    # "ollama" = semantic search with a local embedding model; "tfidf" = keyword fallback
    retrieval_backend: str = "tfidf"
    ollama_base_url: str = "http://localhost:11434"
    embed_model: str = "nomic-embed-text"
    # Semantic matches below this cosine score are dropped (out-of-scope -> "not found").
    # Calibrated: on-topic top hits scored 0.80-0.90, off-topic 0.59-0.65.
    min_relevance_score: float = 0.7
    host: str = "0.0.0.0"
    port: int = 8000
    mcp_port: int = 8001

    @property
    def llm_enabled(self) -> bool:
        return bool(self.openai_api_key or self.openai_base_url)

    @property
    def revoked_keys_set(self) -> set[str]:
        return {k.strip() for k in self.revoked_api_keys.split(",") if k.strip()}


@lru_cache
def get_settings() -> Settings:
    return Settings()
