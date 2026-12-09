from fastapi import APIRouter, Depends

from app.acl import Team
from app.api.schemas import AskRequest, AskResponse
from app.audit import log_call
from app.auth import api_key_header, resolve_team
from app.rag.graph import run_agent

router = APIRouter()


@router.post("/ask", response_model=AskResponse)
def ask(
    body: AskRequest,
    api_key: str | None = Depends(api_key_header),
) -> AskResponse:
    team: Team = resolve_team(api_key)
    answer = run_agent(team, body.question.strip())
    log_call(
        team=team.value,
        tool="ask",
        query=body.question,
        outcome="answered" if answer else "empty",
        api_key=api_key,
    )
    return AskResponse(answer=answer)