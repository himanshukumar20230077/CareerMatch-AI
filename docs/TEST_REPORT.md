# Verification report

Environment: Python 3.13.5, FastAPI 0.128.2, Pydantic 2.13.5, Chromium installed, SQLite. `python -m pytest -q` — 15 tests passed. `node --check frontend/app.js` — passed. `python -m compileall -q app` — passed. Uvicorn startup and shutdown — passed. Browser navigation blocked by environment (`ERR_BLOCKED_BY_ADMINISTRATOR`); no browser end-to-end results or screenshots asserted.

Test coverage: registration/login/logout; demo account isolation; search filtering/validation; persistent profile; saved jobs and feedback; local fallback chat/history deletion; mocked LLM tool loop; invalid LLM job ID; mocked preference write; mocked dense embeddings; retrieval evaluation; origin protection, admin denial, bad PDF and account deletion; valid PDF skill extraction; admin import/dedup/delete; static asset and health API serving.

BM25 synthetic benchmark: 40 jobs, 12 queries, K=5. Precision 0.4333; Recall 0.9167; MRR 0.9444; NDCG 0.9167. Latency varies with machine. No external LLM/embedding service, pretrained inference, actual pgvector connection, cross-encoder, Docker runtime, Render hosting, security audit or load test executed. This report does not certify the frontend or production environment as error-free.
