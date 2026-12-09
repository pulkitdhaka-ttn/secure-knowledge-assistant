from __future__ import annotations

import json
from typing import Any

from mcp.server.fastmcp import FastMCP

from app.acl import Team
from app.audit import log_call
from app.auth import not_found_response, team_from_key
from app.constants import NOT_FOUND
from app.rag.retrieval import get_section_text, list_document_sources, search_knowledge

mcp = FastMCP("secure-knowledge", host="0.0.0.0", port=8001)


def _require_team(api_key: str | None) -> Team:
    return team_from_key(api_key)


@mcp.tool(name="search_knowledge")
def search_knowledge_tool(query: str, api_key: str) -> str:
    """Search policy documents visible to the caller's team. Team is taken from api_key only."""
    team = _require_team(api_key)
    hits = search_knowledge(team, query, top_k=5)
    log_call(team=team.value, tool="search_knowledge", query=query, outcome=f"hits={len(hits)}", api_key=api_key)
    if not hits:
        return json.dumps({"results": [], "message": NOT_FOUND})
    payload = {
        "results": [
            {
                "doc_id": h.doc_id,
                "title": h.title,
                "section": h.section_title,
                "section_slug": h.section_slug,
                "snippet": h.text[:300],
            }
            for h in hits
        ]
    }
    return json.dumps(payload)


@mcp.tool(name="get_document_section")
def get_document_section_tool(doc_id: str, section_slug: str, api_key: str) -> str:
    """Fetch one section by doc_id and section_slug. Restricted docs return the same not-found response."""
    team = _require_team(api_key)
    text = get_section_text(team, doc_id, section_slug)
    log_call(
        team=team.value,
        tool="get_document_section",
        query=f"{doc_id}/{section_slug}",
        outcome="found" if text else NOT_FOUND,
        api_key=api_key,
    )
    if text is None:
        return json.dumps(not_found_response())
    return json.dumps(
        {
            "doc_id": doc_id,
            "section_slug": section_slug,
            "content": text,
        }
    )


@mcp.tool(name="list_sources")
def list_sources_tool(api_key: str) -> str:
    """List document titles the caller is allowed to see."""
    team = _require_team(api_key)
    sources = list_document_sources(team)
    log_call(
        team=team.value,
        tool="list_sources",
        query="",
        outcome=f"count={len(sources)}",
        api_key=api_key,
    )
    return json.dumps({"sources": sources})


if __name__ == "__main__":
    from app.ingest.index import get_index

    if not get_index().is_ready():
        get_index().build_from_docs()
    mcp.run()