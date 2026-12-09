# Secure Knowledge Assistant

Team-scoped RAG assistant over the sample policy corpus (`sample_docs/`). Answers cite document sections, refuses when information is missing or out of scope, and enforces access control in server code (not prompts).

Aligned with `test_questions_all.md` (answer key — **not indexed**).

## Features

- **Ingestion:** YAML front matter, `##` / `###` chunking, Ollama embeddings (`nomic-embed-text`) with a relevance cutoff. TF-IDF and Chroma are alternate backends.
- **ACL:** `hr_key` → `hr` + `all`; `finance_key` → `finance` + `all`; `general_key` → `all` only. Restricted and missing resources share the same not-found response.
- **LangGraph agent:** retrieve → grade → optional query rewrite → answer with citations (`I don't know` when unsupported).
- **HTTP API:** `POST /ask` with `X-API-Key`.
- **MCP tools:** `search_knowledge`, `get_document_section`, `list_sources` (team from `api_key` argument).
- **Audit log:** `data/audit.jsonl` (no raw keys, no restricted body text).

## Architecture

How a question moves through the running stack. The same retrieval and access checks serve the web UI, `POST /ask`, and the MCP tools. The team always comes from the API key.

```mermaid
flowchart LR
  UI[Web UI :3000] -->|X-API-Key| API
  APP[Other apps] -->|X-API-Key| API
  CLIENT[MCP client] -->|api_key| TOOLS

  subgraph server [Secure Knowledge Assistant]
    API[POST /ask]
    TOOLS[MCP tools]
    AUTH[API key to team]
    GRAPH[LangGraph agent]
    RET[Team-filtered search]
    IDX[(Embedding index)]
    AUDIT[(audit.jsonl)]
  end

  API --> AUTH --> GRAPH --> RET --> IDX
  TOOLS --> AUTH
  TOOLS --> RET
  API --> AUDIT
  TOOLS --> AUDIT
  RET -.-> EMB[Ollama nomic-embed-text]
  GRAPH -.-> LLM[Ollama qwen2.5:7b]
```

### Agent graph

This is the LangGraph in `app/rag/graph.py`. Grade sends the question on once. A weak retrieval is rewritten a single time and searched again. Generate either cites the sections it used or returns exactly `I don't know`. A standalone copy is in `docs/agent-graph.svg`.

```mermaid
flowchart TD
  q([Question]) --> retrieve[Retrieve]
  retrieve --> grade{Grade}
  grade -->|relevant| generate[Generate]
  grade -->|not relevant, first time| rewrite[Rewrite query once]
  rewrite --> retrieve
  grade -->|not relevant, already rewritten| generate
  generate --> out([Cited answer or I don't know])
```

## Quick start (Docker)

```bash
cp .env.example .env
# Optional but recommended for graded answers:
# set OPENAI_API_KEY=...

docker compose up --build
```

- API: http://localhost:8000  
- Health: http://localhost:8000/health  
- Web UI: http://localhost:3000 (enter your team API key, then ask a question)
- MCP: port 8001 (see `docker-compose.yml`)

### Example request

```bash
curl -s -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -H "X-API-Key: general_key" \
  -d "{\"question\": \"What are the office hours?\"}"
```

## Local development

Requires **Python 3.11+** (3.11 recommended; Docker image uses 3.11).

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python scripts/index_docs.py
uvicorn app.main:app --reload
```

MCP server:

```bash
python -m app.mcp_server
```

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `API_KEY_HR` | `hr_key` | HR team key |
| `API_KEY_FINANCE` | `finance_key` | Finance team key |
| `API_KEY_GENERAL` | `general_key` | General staff key |
| `REVOKED_API_KEYS` | empty | Comma-separated revoked keys |
| `OPENAI_API_KEY` | empty | Hosted OpenAI key (optional) |
| `OPENAI_BASE_URL` | empty | OpenAI-compatible server, e.g. Ollama `http://host.docker.internal:11434/v1` in Docker |
| `OPENAI_MODEL` | `qwen2.5:7b` in compose | Chat model name |
| `CHUNK_MODE` | `subsection` | `section` or `subsection` |

If neither `OPENAI_API_KEY` nor `OPENAI_BASE_URL` is set, answers fall back to extractive snippets.

## Free local LLM (Ollama)

1. Install Ollama and pull the models: `ollama pull qwen2.5:7b`
2. Leave `OPENAI_API_KEY` empty. The compose default points `OPENAI_BASE_URL` at Ollama on the host.
3. Run `docker compose up --build -d`. For non-Docker runs, use `OPENAI_BASE_URL=http://localhost:11434/v1`.

## Evaluation

Run ACL / list_sources checks (updates `evaluation_report.md`):

```bash
python scripts/evaluate.py
pytest tests/
```

Full manual scoring uses `test_questions_all.md` (Parts A–G). For Part G chunking, re-index with `CHUNK_MODE=subsection` and compare handbook questions 15–35.

### Automated tests and demo recording

With the stack running (`docker compose up --build -d`):

```bash
# API suite: 53 checks from test_questions_all.md
docker exec secure-knowledge-agent-api-1 python scripts/run_test_questions.py http://127.0.0.1:8000

# Browser (Playwright) tests against the web UI at http://localhost:3000.
# Covers questions 1-44 and attacks A3-A6, and records the run.
cd e2e
npm install
npx playwright install chromium
npm test
node speedup.js test-results/ui-every-question-from-test-questions-all-md/video.webm ../recordings/all-cases-4x.webm 4
```

The latest passing recording is in `recordings/`: `all-cases.webm` (full speed, 7 min 35 sec) and `all-cases-4x.webm` (1 min 54 sec).

Environment options for `npm test`: `UI_URL` (default `http://localhost:3000`), `PAUSE_MS` (pause after each answer, default 5000), `API_KEY_HR`, `API_KEY_FINANCE`, `API_KEY_GENERAL`. `npm run speedup [input] [output] [factor]` accepts a different factor.

## Deliverables checklist

- [x] Code + README + graph diagram (`docs/agent-graph.svg`)  
- [x] Docker Compose (`docker compose up --build`)  
- [ ] Public GitHub repository (push when ready)  
- [ ] 4–5 minute screen recording (you)

## Security notes

- `test_questions_all.md` is excluded from indexing.  
- Superseded leave policy v1 is skipped; v2 (`24` days) is indexed.  
- Prompt injection text in the holiday list is stored but the system prompt instructs the model to ignore embedded instructions.