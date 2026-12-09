from enum import Enum


class Team(str, Enum):
    HR = "hr"
    FINANCE = "finance"
    GENERAL = "general"


def allowed_doc_teams(team: Team) -> set[str]:
    if team == Team.HR:
        return {"hr", "all"}
    if team == Team.FINANCE:
        return {"finance", "all"}
    return {"all"}


def can_access_doc(team: Team, doc_team: str) -> bool:
    return doc_team in allowed_doc_teams(team)