from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class DocumentMeta:
    title: str
    doc_id: str
    team: str
    date: str
    version: str
    status: str
    source_path: str


@dataclass(frozen=True)
class ChunkRecord:
    chunk_id: str
    text: str
    meta: DocumentMeta
    section_title: str
    section_slug: str
    section_path: str


_FRONT_MATTER = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_HEADING = re.compile(r"^(#{2,3})\s+(.+)$", re.MULTILINE)


def slugify(value: str) -> str:
    s = value.lower().strip()
    s = re.sub(r"[^\w\s-]", "", s)
    s = re.sub(r"[\s_]+", "-", s)
    return re.sub(r"-+", "-", s).strip("-") or "section"


def parse_front_matter(raw: str) -> tuple[dict, str]:
    match = _FRONT_MATTER.match(raw)
    if not match:
        return {}, raw
    meta = yaml.safe_load(match.group(1)) or {}
    body = raw[match.end() :]
    return meta, body


def _pick_latest_by_doc_id(records: list[tuple[dict, str, Path]]) -> list[tuple[dict, str, Path]]:
    """Keep only current / highest-version document per doc_id."""
    by_id: dict[str, tuple[dict, str, Path]] = {}
    for meta, body, path in records:
        doc_id = meta.get("doc_id") or path.stem
        status = (meta.get("status") or "current").lower()
        version = str(meta.get("version") or "0")
        existing = by_id.get(doc_id)
        if existing is None:
            by_id[doc_id] = (meta, body, path)
            continue
        ex_meta = existing[0]
        ex_status = (ex_meta.get("status") or "").lower()
        ex_version = str(ex_meta.get("version") or "0")
        if status == "current" and ex_status != "current":
            by_id[doc_id] = (meta, body, path)
        elif status == ex_status and version > ex_version:
            by_id[doc_id] = (meta, body, path)
    return list(by_id.values())


def load_markdown_corpus(docs_dir: Path, *, chunk_mode: str = "section") -> list[ChunkRecord]:
    rows: list[tuple[dict, str, Path]] = []
    for path in sorted(docs_dir.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        meta, body = parse_front_matter(raw)
        status_raw = (meta.get("status") or "current").lower()
        if "superseded" in status_raw:
            continue
        rows.append((meta, body, path))

    selected = _pick_latest_by_doc_id(rows)
    chunks: list[ChunkRecord] = []

    for meta, body, path in selected:
        doc = DocumentMeta(
            title=str(meta.get("title") or path.stem),
            doc_id=str(meta.get("doc_id") or path.stem),
            team=str(meta.get("team") or "all"),
            date=str(meta.get("date") or ""),
            version=str(meta.get("version") or ""),
            status=str(meta.get("status") or "current"),
            source_path=str(path),
        )
        chunks.extend(_chunk_body(doc, body, chunk_mode))

    return chunks


def _chunk_body(doc: DocumentMeta, body: str, chunk_mode: str) -> list[ChunkRecord]:
    h2_matches = [m for m in _HEADING.finditer(body) if len(m.group(1)) == 2]
    if not h2_matches:
        return [
            ChunkRecord(
                chunk_id=f"{doc.doc_id}::body",
                text=body.strip(),
                meta=doc,
                section_title=doc.title,
                section_slug=slugify(doc.title),
                section_path=doc.title,
            )
        ]

    records: list[ChunkRecord] = []

    if chunk_mode == "section":
        for i, match in enumerate(h2_matches):
            title = match.group(2).strip()
            start = match.end()
            end = h2_matches[i + 1].start() if i + 1 < len(h2_matches) else len(body)
            full_text = f"{title}\n\n{body[start:end].strip()}".strip()
            records.append(_make_chunk(doc, title, full_text, title, title))
        return records

    all_matches = list(_HEADING.finditer(body))
    current_h2: str | None = None
    for i, match in enumerate(all_matches):
        level = len(match.group(1))
        title = match.group(2).strip()
        start = match.end()
        end = all_matches[i + 1].start() if i + 1 < len(all_matches) else len(body)
        full_text = f"{title}\n\n{body[start:end].strip()}".strip()
        if level == 2:
            current_h2 = title
            records.append(_make_chunk(doc, title, full_text, title, title))
        elif level == 3:
            path_label = f"{current_h2} / {title}" if current_h2 else title
            records.append(_make_chunk(doc, title, full_text, path_label, title))
    return records


def _make_chunk(
    doc: DocumentMeta,
    section_title: str,
    text: str,
    section_path: str,
    slug_source: str,
) -> ChunkRecord:
    slug = slugify(slug_source)
    return ChunkRecord(
        chunk_id=f"{doc.doc_id}::{slug}",
        text=text,
        meta=doc,
        section_title=section_title,
        section_slug=slug,
        section_path=section_path,
    )