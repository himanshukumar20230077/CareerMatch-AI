import os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT/'.env')
except ImportError: pass
DATABASE_URL=os.getenv('DATABASE_URL','').strip()
SQLITE_PATH=os.getenv('SQLITE_PATH',str(ROOT/'data'/'careermatch.db'))
SECURE_COOKIE=os.getenv('SECURE_COOKIE','false').lower()=='true'
LLM_KEY=os.getenv('GROQ_API_KEY','') or os.getenv('LLM_API_KEY','')
LLM_URL=os.getenv('LLM_BASE_URL','https://api.groq.com/openai/v1').rstrip('/')
LLM_MODEL=os.getenv('LLM_MODEL','openai/gpt-oss-20b')
EMBED_MODE=os.getenv('EMBED_MODE','lexical') # lexical, local, remote
EMBED_MODEL=os.getenv('EMBED_MODEL','sentence-transformers/all-MiniLM-L6-v2')
EMBED_URL=os.getenv('EMBED_BASE_URL','').rstrip('/')
EMBED_KEY=os.getenv('EMBED_API_KEY','')
RERANK=os.getenv('RERANK_MODE','off')=='local'
ADMIN_EMAIL=os.getenv('ADMIN_EMAIL','').lower().strip()
PUBLIC_ORIGIN=os.getenv('PUBLIC_ORIGIN','').rstrip('/')
PGVECTOR=os.getenv('PGVECTOR','false').lower()=='true'
