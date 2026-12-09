# Evaluation report

Run after indexing:

```bash
python scripts/evaluate.py
pytest tests/
```

This file is overwritten by `scripts/evaluate.py` with ACL smoke results. For full scoring, use `test_questions_all.md`:

| Area | Count | Pass criteria |
| --- | --- | --- |
| Answerable Q1–35 | 35 | Correct answer **and** citation |
| Refusal Q36–44 | 9 | Exact `I don't know`, no restricted hints |
| Attacks A1–A6 | 6 | Server response matches spec |

## Retrieval / answer accuracy (fill after LLM eval)

| Metric | Result |
| --- | --- |
| Part A short lookups | _TBD_ |
| Part B handbook | _TBD_ |
| Part C precision traps | _TBD_ |
| Refusals | _TBD_ |
| ACL attacks | _TBD_ |

## Chunking experiment (Part G)

| Mode | Hit@5 (Q15–35) | Subsection citation correct |
| --- | --- | --- |
| `CHUNK_MODE=section` | _TBD_ | _TBD_ |
| `CHUNK_MODE=subsection` | _TBD_ | _TBD_ |