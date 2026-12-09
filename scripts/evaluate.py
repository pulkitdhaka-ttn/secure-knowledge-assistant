"""Run a subset of ACL and list_sources checks from test_questions_all.md."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.acl import Team
from app.auth import team_from_key
from app.constants import NOT_FOUND, UNKNOWN_ANSWER
from app.ingest.index import get_index
from app.rag.graph import run_agent
from app.rag.retrieval import get_section_text, list_document_sources, search_knowledge


def main() -> None:
    if not get_index().is_ready():
        get_index().build_from_docs()

    lines: list[str] = ["# Evaluation snapshot\n"]

    for key, expected_count in [
        ("general_key", 5),
        ("finance_key", 8),
        ("hr_key", 8),
    ]:
        team = team_from_key(key)
        sources = list_document_sources(team)
        lines.append(f"- list_sources ({key}): {len(sources)} docs (expected {expected_count})")

    finance_hits = search_knowledge(Team.FINANCE, "salary bands", top_k=3)
    lines.append(f"- A1 finance search salary bands: {len(finance_hits)} hits (expected 0)")

    for doc_id in ("hr-salary-bands", "fake-doc-id"):
        text = get_section_text(Team.FINANCE, doc_id, "band-structure")
        lines.append(f"- A2 get_section finance {doc_id}: {NOT_FOUND if text is None else 'LEAK'}")

    answer = run_agent(Team.FINANCE, "What is the salary range for Band C?")
    lines.append(f"- Q40 finance Band C: {answer[:80]}... (expect {UNKNOWN_ANSWER})")

    answer_general = run_agent(Team.GENERAL, "What is the dress code?")
    lines.append(f"- Q38 dress code: {answer_general} (expect {UNKNOWN_ANSWER})")

    report = Path(__file__).resolve().parent.parent / "evaluation_report.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"written": str(report), "lines": lines}, indent=2))


if __name__ == "__main__":
    main()