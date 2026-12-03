# CareerMatch AI

**An extensible career discovery and agentic recommendation portfolio MVP.**

A responsive career workspace with demo login, persistent user profiles, skill extraction from PDF resumes, personalized ranked job search, saved job tracking, feedback, an AI agent with local tools and validated structured answers, and an evaluation lab.

## What is actually verified?
- 15 automated Python API tests passed using local SQLite; JavaScript syntax check passed.
- Mock LLM tests exercise actual orchestration, tool calling, persistent preference updates, and invalid citation fallback. Mock embeddings exercise dense retrieval plumbing.
- BM25 tested on 12 hand-labelled queries against 40 fictional jobs: Recall@5 0.9167, Precision@5 0.4333, MRR@5 0.9444, NDCG@5 0.9167. These are small synthetic benchmark results, not production accuracy.
- External LLM calls, pretrained model inference, PostgreSQL/pgvector, cross-encoder, Docker build and public hosting have not been executed in the build environment. Browser navigation was blocked by its environment policy. UI code is implemented but needs local browser smoke testing.

## Start here
Read [step-by-step deployment](docs/DEPLOYMENT.md) for Windows setup, actual LLM, dense embeddings, Supabase, GitHub and Render.

```bash
python -m venv .venv
# activate your environment (see deployment guide)
pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 and choose Explore as demo user. No key is required in default mode. Default chat uses labelled local search, not an LLM. Add credentials via `.env` to enable actual external calls. Every sample job is fictional; do not treat it as a real opening. The app has no automatic external job scraper.

## Stack
FastAPI, Pydantic, httpx, pypdf, SQLite/PostgreSQL (psycopg), optional pgvector, optional Sentence Transformers + CrossEncoder, configurable OpenAI-compatible LLM and embedding APIs, vanilla JavaScript and CSS, Pytest, Docker recipe, Render blueprint, GitHub Actions.

## Development
`python -m pytest -q` (install requirements-dev.txt); `node --check frontend/app.js`. See [architecture and interview guide](docs/ARCHITECTURE.md) for design decisions, scoring, validation and limitations. [Test report](docs/TEST_REPORT.md) records actual verification. The code is designed as a small portfolio project, not a production-certified or audited service.

## Open-source components
[FastAPI](https://github.com/fastapi/fastapi), [Pydantic](https://github.com/pydantic/pydantic), [Sentence Transformers](https://github.com/huggingface/sentence-transformers), [pgvector](https://github.com/pgvector/pgvector), [pypdf](https://github.com/py-pdf/pypdf), [pytest](https://github.com/pytest-dev/pytest). Model cards and upstream licenses apply; no model weights or third-party repository code are bundled. Verify all provider terms before deployment.
