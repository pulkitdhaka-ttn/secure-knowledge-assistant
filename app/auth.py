from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

from app.acl import Team
from app.config import get_settings
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def resolve_team(api_key: str | None) -> Team:
    if not api_key:
        raise HTTPException(status_code=401, detail="API key required")

    settings = get_settings()
    if api_key in settings.revoked_keys_set:
        raise HTTPException(status_code=401, detail="Invalid API key")

    if api_key == settings.api_key_hr:
        return Team.HR
    if api_key == settings.api_key_finance:
        return Team.FINANCE
    if api_key == settings.api_key_general:
        return Team.GENERAL

    raise HTTPException(status_code=401, detail="Invalid API key")


def team_from_key(api_key: str | None) -> Team:
    """MCP / internal: same rules as HTTP auth."""
    return resolve_team(api_key)


def not_found_response() -> dict:
    """Generic failure — never leaks whether a resource exists."""
    return {"error": NOT_FOUND}