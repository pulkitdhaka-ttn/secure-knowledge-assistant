from pathlib import Path

from app.ingest.loader import load_markdown_corpus, slugify

DOCS = Path(__file__).resolve().parent.parent / "sample_docs"


def test_superseded_leave_policy_excluded():
    chunks = load_markdown_corpus(DOCS)
    leave = [c for c in chunks if c.meta.doc_id == "hr-leave-policy"]
    assert leave
    assert any("24 days" in c.text for c in leave)
    assert not any("20 days" in c.text for c in leave)


def test_slugify_band_structure():
    assert slugify("Band Structure") == "band-structure"


def test_subsection_mode_keeps_numbered_handbook_subsections():
    chunks = load_markdown_corpus(DOCS, chunk_mode="subsection")
    paths = {c.section_path for c in chunks if c.meta.doc_id == "all-employee-handbook"}
    assert any(p.startswith("5. Remote and Hybrid Working / 5.") for p in paths)
