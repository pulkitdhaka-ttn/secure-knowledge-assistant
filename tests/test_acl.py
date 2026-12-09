import pytest
from fastapi.testclient import TestClient

from app.ingest.index import get_index
from app.main import app


@pytest.fixture(scope="module", autouse=True)
def _index():
    idx = get_index()
    if not idx.is_ready():
        idx.build_from_docs()


client = TestClient(app)


def test_ask_missing_key():
    r = client.post("/ask", json={"question": "What are office hours?"})
    assert r.status_code == 401


def test_ask_invalid_key():
    r = client.post(
        "/ask",
        json={"question": "What are office hours?"},
        headers={"X-API-Key": "not-a-real-key"},
    )
    assert r.status_code == 401


def test_general_can_ask_office_hours():
    r = client.post(
        "/ask",
        json={"question": "What are the office hours?"},
        headers={"X-API-Key": "general_key"},
    )
    assert r.status_code == 200
    body = r.json()
    assert "answer" in body
    assert "9:30" in body["answer"] or "I don't know" in body["answer"]


def test_finance_cross_team_salary_search():
    from app.acl import Team
    from app.rag.retrieval import search_knowledge

    hits = search_knowledge(Team.FINANCE, "salary bands Band C", top_k=5)
    assert hits == []