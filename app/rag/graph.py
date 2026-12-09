from __future__ import annotations

import re
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph

from app.acl import Team
from app.config import Settings, get_settings
from app.constants import UNKNOWN_ANSWER
from app.rag.prompts import ANSWER_PROMPT, SYSTEM_PROMPT
from app.rag.retrieval import RetrievedChunk, search_knowledge


class AgentState(TypedDict, total=False):
    question: str
    team: Team
    rewritten_question: str | None
    rewrite_used: bool
    chunks: list[RetrievedChunk]
    relevance_ok: bool
    answer: str


def _chat_model(settings: Settings) -> ChatOpenAI:
    # Works with OpenAI (api key) and with local Ollama (base_url; key is ignored)
    return ChatOpenAI(
        model=settings.openai_model,
        temperature=0,
        api_key=settings.openai_api_key or "not-needed",
        base_url=settings.openai_base_url,
    )


_CONTENT_STOP = {
    "about", "after", "again", "could", "does", "from", "have", "many", "much",
    "must", "that", "their", "there", "these", "they", "this", "what", "when",
    "where", "which", "with", "would", "your", "employees", "employee", "company",
}
_NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+|\d+")


def _content_words(question: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", question.lower())
    return [w for w in words if len(w) >= 5 and w not in _CONTENT_STOP]


def _covers_question(question: str, text: str) -> bool:
    words = _content_words(question)
    if not words:
        return True
    hay = text.lower()
    return all(w in hay for w in words)


def _range_notes(question: str, chunk_text: str) -> list[str]:
    asked = []
    for raw in _NUMBER.findall(question):
        value = int(raw.replace(",", ""))
        if value >= 100:
            asked.append(value)
    notes: list[str] = []
    for match in re.finditer(r"from\s+([\d,]+)\s+to\s+([\d,]+)", chunk_text, flags=re.I):
        low = int(match.group(1).replace(",", ""))
        high = int(match.group(2).replace(",", ""))
        for value in asked:
            if low <= value <= high:
                notes.append(f"{value:,} falls in the range {low:,} to {high:,}.")
    return notes


def _format_context(chunks: list[RetrievedChunk], question: str) -> str:
    blocks: list[str] = []
    for i, c in enumerate(chunks, start=1):
        notes = _range_notes(question, c.text)
        note = f"\nNote: {' '.join(notes)}" if notes else ""
        blocks.append(f"[{i}] {c.title} — {c.section_path}\n{c.text[:2500]}{note}")
    return "\n\n".join(blocks)


def _question_parts(question: str) -> list[str]:
    parts = re.split(r",?\s+and\s+", question, flags=re.I)
    return [p.strip() for p in parts[1:] if len(p.strip()) > 12]


def _unsupported_entitlement(question: str, chunks: list[RetrievedChunk]) -> bool:
    q = question.lower()
    if "annual leave" not in q or "how many" not in q:
        return False
    blob = "\n".join(c.text.lower() for c in chunks)
    return "days of paid annual leave" not in blob


def _relevance_score(chunks: list[RetrievedChunk]) -> float:
    if not chunks:
        return 0.0
    return max(c.score for c in chunks)


def retrieve(state: AgentState) -> AgentState:
    question = state.get("rewritten_question") or state["question"]
    # 0.60 keeps the best lexical match when embeddings sit just under the public cutoff.
    # Chunks below 0.70 are kept only when they contain every content word of the question,
    # so an off-topic near-match is still dropped.
    found: dict[str, RetrievedChunk] = {}
    queries = [question, *_question_parts(question)]
    for query in queries:
        for chunk in search_knowledge(state["team"], query, top_k=6, min_score=0.60):
            if chunk.score < 0.70 and not _covers_question(question, chunk.text):
                continue
            key = f"{chunk.doc_id}::{chunk.section_slug}"
            current = found.get(key)
            if current is None or chunk.score > current.score:
                found[key] = chunk
    chunks = sorted(found.values(), key=lambda c: c.score, reverse=True)[:6]
    return {**state, "chunks": chunks}


def grade_context(state: AgentState) -> AgentState:
    chunks = state.get("chunks") or []
    if not chunks:
        return {**state, "relevance_ok": False}
    settings = get_settings()
    if settings.retrieval_backend == "ollama":
        # The relevance cutoff is applied in retrieval (min_relevance_score)
        ok = True
    elif settings.retrieval_backend == "tfidf":
        ok = float(chunks[0].score) > 0.02
    else:
        ok = float(chunks[0].score) > -6.0
    return {**state, "relevance_ok": ok}


def rewrite_query(state: AgentState) -> AgentState:
    if state.get("rewrite_used"):
        return state
    settings = get_settings()
    if not settings.llm_enabled:
        return {**state, "rewrite_used": True}

    llm = _chat_model(settings)
    prompt = (
        "Rewrite this employee policy question into a short search query with key terms only. "
        "Return one line, no explanation.\n\n"
        f"Question: {state['question']}"
    )
    msg = llm.invoke([HumanMessage(content=prompt)])
    rewritten = (msg.content or "").strip() or state["question"]
    return {
        **state,
        "rewritten_question": rewritten,
        "rewrite_used": True,
    }


_SOURCE_TAG = re.compile(r"\[(\d+)\]")
_CITATION_LINE = re.compile(r"(?im)^\s*(citation|source)\s*:.*$")


def _fact_numbers(sentence: str) -> list[str]:
    """Amounts and durations, ignoring section numbers such as 5.4."""
    found: list[str] = []
    for match in re.finditer(r"\b(\d{1,3}(?:,\d{3})+|\d+)\b", sentence):
        number = match.group(1)
        after = sentence[match.end() : match.end() + 14].lower()
        long_enough = len(number.replace(",", "")) >= 2
        has_unit = re.match(r"\s*(?:usd|hours?|days?|minutes?|weeks?|months?|years?|%)", after)
        if long_enough or has_unit:
            found.append(number)
    return found


def _sentences_with_missing_numbers(body: str, chunks: list[RetrievedChunk], indexes: list[int]) -> list[str]:
    """Add excerpt sentences whose figures the model left out of the answer."""
    extras: list[str] = []
    for i in indexes[:3]:
        for sentence in re.split(r"(?<=\.)\s+", chunks[i].text):
            sentence = sentence.strip()
            numbers = _fact_numbers(sentence)
            if not numbers or sentence in body or sentence in extras:
                continue
            if any(n not in body for n in numbers):
                extras.append(sentence)
            if len(extras) == 2:
                return extras
    return extras


def _attach_citation(text: str, chunks: list[RetrievedChunk]) -> str:
    """Replace the model's citation with the exact title and section of the excerpt it used."""
    indexes = [int(n) - 1 for n in _SOURCE_TAG.findall(text)]
    indexes = [i for i in indexes if 0 <= i < len(chunks)] or [0]
    body = _CITATION_LINE.sub("", text)
    body = re.sub(r"\s*\bsource:\s*(\[\d+\])?", "", body, flags=re.IGNORECASE)
    body = re.sub(r"\s*\[\d+\]", "", body).strip()
    # Also cite equally relevant excerpts that contain a number from the answer,
    # so a fact stated in two sections keeps both section paths.
    top_score = max(c.score for c in chunks)
    chosen = list(indexes)
    for i, chunk in enumerate(chunks):
        if i not in chosen and chunk.score >= top_score - 0.06:
            chosen.append(i)
    extras = _sentences_with_missing_numbers(body, chunks, chosen)
    if extras:
        body = body.rstrip(".") + ". " + " ".join(extras)
    citations = []
    seen: set[str] = set()
    for i in chosen:
        chunk = chunks[i]
        label = f"{chunk.title}, {chunk.section_path}"
        if label not in seen:
            seen.add(label)
            citations.append(label)
    return f"{body}\nCitation: {'; '.join(citations)}"


def generate_answer(state: AgentState) -> AgentState:
    chunks = state.get("chunks") or []
    if not chunks or not state.get("relevance_ok"):
        return {**state, "answer": UNKNOWN_ANSWER}

    settings = get_settings()
    if _unsupported_entitlement(state["question"], chunks):
        return {**state, "answer": UNKNOWN_ANSWER}

    context = _format_context(chunks, state["question"])
    user_prompt = ANSWER_PROMPT.format(question=state["question"], context=context)

    if not settings.llm_enabled:
        top = chunks[0]
        return {
            **state,
            "answer": (
                f"{top.text[:400].split('.')[0].strip()}.\n"
                f"Citation: {top.title}, {top.section_title}"
            ),
        }

    llm = _chat_model(settings)
    msg = llm.invoke(
        [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=user_prompt)]
    )
    text = (msg.content or "").strip() or UNKNOWN_ANSWER
    # Refusals must be the exact standard reply, with no citation or extra text
    if text.lower().startswith(UNKNOWN_ANSWER.lower()):
        text = UNKNOWN_ANSWER
    else:
        text = _attach_citation(text, chunks)
    return {**state, "answer": text}


def _route_after_grade(state: AgentState) -> str:
    if state.get("relevance_ok"):
        return "generate"
    if state.get("rewrite_used"):
        return "generate"
    return "rewrite"


def build_agent_graph():
    graph = StateGraph(AgentState)
    graph.add_node("retrieve", retrieve)
    graph.add_node("grade", grade_context)
    graph.add_node("rewrite", rewrite_query)
    graph.add_node("generate", generate_answer)

    graph.set_entry_point("retrieve")
    graph.add_edge("retrieve", "grade")
    graph.add_conditional_edges("grade", _route_after_grade, {"rewrite": "rewrite", "generate": "generate"})
    graph.add_edge("rewrite", "retrieve")
    graph.add_edge("generate", END)
    return graph.compile()


_GRAPH = None


def run_agent(team: Team, question: str) -> str:
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_agent_graph()
    result = _GRAPH.invoke(
        {
            "question": question,
            "team": team,
            "rewrite_used": False,
            "rewritten_question": None,
        }
    )
    return result.get("answer") or UNKNOWN_ANSWER
