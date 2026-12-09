from app.rag.graph import _attach_citation, _fact_numbers, _range_notes, _unsupported_entitlement
from app.rag.retrieval import RetrievedChunk

CHUNK = RetrievedChunk(
    doc_id="all-employee-handbook",
    title="Employee Handbook 2026",
    team="all",
    section_title="Laptop Refresh",
    section_slug="laptop-refresh",
    section_path="9. Equipment and Workspace / 9.2 Laptop Refresh",
    text="Laptops are replaced every 36 months.",
    score=0.9,
)


def test_citation_uses_exact_section_of_cited_excerpt():
    out = _attach_citation("Laptops are replaced every 36 months [1].\nSource: [1]", [CHUNK])
    assert out == (
        "Laptops are replaced every 36 months.\n"
        "Citation: Employee Handbook 2026, 9. Equipment and Workspace / 9.2 Laptop Refresh"
    )


def test_inline_source_word_is_removed_from_answer():
    plain = RetrievedChunk(
        doc_id="d", title="Audit", team="finance", section_title="Retention",
        section_slug="retention", section_path="Record Retention",
        text="Financial records must be kept for seven years.", score=0.9,
    )
    out = _attach_citation("Financial records must be kept for 7 years. Source:", [plain])
    assert out.startswith("Financial records must be kept for 7 years.\nCitation:")


def test_section_numbers_are_not_treated_as_facts():
    assert _fact_numbers("5.4 Home Office Support") == []
    assert "30" in _fact_numbers("up to 30 USD per month")
    assert "2" in _fact_numbers("more than 2 hours outside")


def test_range_note_places_7500_inside_department_band():
    notes = _range_notes(
        "Who must approve a 7,500 USD purchase?",
        "Purchases from 1,000 to 10,000 USD need department head approval.",
    )
    assert notes == ["7,500 falls in the range 1,000 to 10,000."]


def test_annual_leave_without_entitlement_is_unsupported():
    chunk = RetrievedChunk(
        doc_id="h", title="Handbook", team="all", section_title="Learning",
        section_slug="learning", section_path="7.2", text="You get 5 learning days. They do not count as annual leave.",
        score=0.8,
    )
    assert _unsupported_entitlement("How many days of annual leave do employees get?", [chunk]) is True


def test_model_written_citation_is_replaced_with_top_excerpt_when_no_tag():
    out = _attach_citation("Answer text.\nCitation: made up, nothing", [CHUNK])
    assert "made up" not in out
    assert out.endswith("Citation: Employee Handbook 2026, 9. Equipment and Workspace / 9.2 Laptop Refresh")
