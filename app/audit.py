import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_settings


def _redact_key(api_key: str | None) -> str | None:
    if not api_key:
        return None
    if len(api_key) <= 4:
        return "****"
    return f"{api_key[:2]}…{api_key[-2:]}"


def log_call(
    *,
    team: str,
    tool: str,
    query: str,
    outcome: str,
    api_key: str | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    settings = get_settings()
    path: Path = settings.audit_log_path
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "time": datetime.now(timezone.utc).isoformat(),
        "team": team,
        "tool": tool,
        "query": query[:500],
        "outcome": outcome,
        "key_hint": _redact_key(api_key),
    }
    if extra:
        entry["meta"] = {k: v for k, v in extra.items() if k not in ("content", "chunk_text")}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")