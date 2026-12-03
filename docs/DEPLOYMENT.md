# Deployment guide — deadline-first

## 1. Local Windows quick start (PowerShell)
Extract the ZIP. Open the extracted `CareerMatchAI` folder in VS Code. In its terminal:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

If you already have Python 3.11 or 3.13, substitute `py -3.11` or `py -3.13`. Verify `py -0p` first. Use http://127.0.0.1:8000 and click **Explore as demo user**. No account or key required. Do not expose the local development server to the internet.

## 2. Enable actual LLM tool calling
Create a key in your Groq account at https://console.groq.com/keys. Never paste it into chat, GitHub or screenshots. In local `.env` set `GROQ_API_KEY` to your secret. Use an enabled tool-capable model listed at https://console.groq.com/docs/models and set `LLM_MODEL` if the default is unavailable. Restart Uvicorn. Open AI Agent and ask “Find Python AI internships”; verify response mode **llm**, tool trace **search_jobs** and actual retrieved job IDs. If mode is fallback, do not claim live LLM operation. The configured provider receives relevant chat history, profile and job content. The initial sample jobs are fictional.

## 3. Enable actual embeddings
Option A — local pretrained MiniLM with optional cross encoder (requires more RAM, disk, network for model download):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt
```
Set `EMBED_MODE=local`, `EMBED_MODEL=sentence-transformers/all-MiniLM-L6-v2`, `RERANK_MODE=local`. Restart. First query downloads models, potentially several hundred MB of dependencies/model weights. Use Explore jobs, choose hybrid. Confirm UI says HYBRID and cross-encoder reranked. Run Evaluation. Do not assume the result will be better than keyword on this small benchmark.

Option B — lightweight hosted deployment: use an OpenAI-compatible embeddings provider you have access to. Set `EMBED_MODE=remote`, `EMBED_BASE_URL` to its documented API base (including `/v1` or equivalent, not `/embeddings`), `EMBED_API_KEY` to its key, and `EMBED_MODEL` to its actual model identifier. This keeps Torch off the web server. Reranking stays off unless you have a sufficiently sized instance with optional ML dependencies. Remote model calls were not verified in the build environment. Embeddings receive job content and query text; use permitted data only.

## 4. Persistent Supabase PostgreSQL
Create a **new** project in https://supabase.com/dashboard (not your rental app DB). Connect → Session pooler (IPv4). Copy the connection URI; replace `[YOUR-PASSWORD]` with the URL-encoded database password. Set `DATABASE_URL` in `.env`; include `?sslmode=require` (for stronger identity verification use `verify-full` and the provider CA certificate). Do not use the REST anon/service key as a DB URI. Enable `vector` in Database Extensions, then set `PGVECTOR=true`. The application bootstraps tables under `careermatch_private` (do not expose this schema in Supabase Data API). It uses parameterized SQL and exact vector distance, not HNSW. Confirm `/api/health` reports PostgreSQL, and test a saved job and profile after a restart. The existing local database is not automatically migrated. See https://supabase.com/docs/guides/database/connecting-to-postgres.

## 5. GitHub and Render
Create a new empty public GitHub repository `CareerMatchAI` after reviewing the code and excluding `.env`, database files, personal resumes and secrets. In project folder:

```powershell
git init
git add .
git commit -m "Build CareerMatch AI portfolio MVP"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/CareerMatchAI.git
git push -u origin main
```

In https://dashboard.render.com choose New → Web Service → connect this repository. Runtime Python; Build `pip install -r requirements.txt`; Start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`; health path `/api/health`. Configure environment variables through Render (never commit secrets): `DATABASE_URL`, `GROQ_API_KEY`, `LLM_MODEL`, `SECURE_COOKIE=true`, `EMBED_MODE`, optional remote embedding config, `PGVECTOR=true` if enabled. Use `PUBLIC_ORIGIN=https://YOUR-SERVICE.onrender.com` after URL assigned. Use Python 3.12.10 or an available patched 3.12. Free services sleep and lose local disk data, so external PostgreSQL is needed for durable profiles. The included render.yaml is a minimal blueprint alternative; set the same optional variables manually. Verify HTTPS, demo login, resume extraction, search, agent, memory, saved jobs, evaluation, logout, mobile width, and restart persistence. Do not enter paid plan without checking price.

## 6. Admin and data
Set `ADMIN_EMAIL` to your own verified address before starting the app. Run `python -m app.admin` in the environment connected to the correct database; the CLI securely prompts for a password. For remote services without shell access, run locally pointing to the remote database. Public registration refuses the reserved email. Do not expose an existing account as admin without confirming ownership. Import authorized jobs with `python -m app.ingest jobs.json` or use admin UI JSON import. CSV headers follow Job schema; skills separated by `|`, salary monthly INR, zero = unknown, `demo` true/false. Source and URL must be verified independently; no external scraping included. The default 40 entries are explicitly fictional and have no apply links.

## 7. Resume gate
Only claim features verified in the live deployment. Do not write “deployed”, “production”, “live jobs”, or dense model evaluation if not demonstrated. A demo using sample data is valid if clearly described.
