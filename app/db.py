import sqlite3, json, time, secrets, hashlib, threading, atexit
from contextlib import contextmanager
from pathlib import Path
from . import config as c

def pack(x): return json.dumps(x,ensure_ascii=False)
def unpack(x): return json.loads(x)
_pool=None
_pool_url=None
_pool_lock=threading.Lock()
def close_pool():
    global _pool,_pool_url
    with _pool_lock:
        if _pool is not None:_pool.close();_pool=None;_pool_url=None
atexit.register(close_pool)
def get_pool():
    global _pool,_pool_url
    from psycopg_pool import ConnectionPool
    from psycopg.rows import dict_row
    def configure(conn):
        conn.execute("SET search_path TO careermatch_private, public, extensions")
        conn.commit()
    with _pool_lock:
        if _pool is not None and _pool_url!=c.DATABASE_URL:_pool.close();_pool=None
        if _pool is None:
            _pool=ConnectionPool(c.DATABASE_URL,kwargs={'row_factory':dict_row,'connect_timeout':10},configure=configure,min_size=1,max_size=4,timeout=15,open=True)
            _pool_url=c.DATABASE_URL
        return _pool
@contextmanager
def db():
    if c.DATABASE_URL:
        with get_pool().connection() as conn:
            yield conn
        return
    else:
        Path(c.SQLITE_PATH).parent.mkdir(parents=True,exist_ok=True)
        conn=sqlite3.connect(c.SQLITE_PATH,timeout=10); conn.row_factory=sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON'); conn.execute('PRAGMA journal_mode=WAL')
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback(); raise
    finally: conn.close()
def run(conn,sql,args=()): return conn.execute(sql.replace('?', '%s') if c.DATABASE_URL else sql,args)
def rows(conn,sql,args=()): return [dict(r) for r in run(conn,sql,args).fetchall()]
def one(conn,sql,args=()):
    r=run(conn,sql,args).fetchone(); return dict(r) if r else None

def init():
    with db() as conn:
        if c.DATABASE_URL:
            run(conn,"CREATE SCHEMA IF NOT EXISTS careermatch_private")
        for sql in [
        "CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY,value TEXT NOT NULL)",
        'CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,name TEXT NOT NULL,password TEXT NOT NULL,profile TEXT NOT NULL)',
        'CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,expires BIGINT NOT NULL)',
        'CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY,data TEXT NOT NULL)',
        'CREATE TABLE IF NOT EXISTS saved (user_id TEXT REFERENCES users(id) ON DELETE CASCADE,job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE,status TEXT NOT NULL,PRIMARY KEY(user_id,job_id))',
        'CREATE TABLE IF NOT EXISTS messages (id TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id) ON DELETE CASCADE,role TEXT NOT NULL,body TEXT NOT NULL,created DOUBLE PRECISION NOT NULL)',
        'CREATE TABLE IF NOT EXISTS feedback (user_id TEXT REFERENCES users(id) ON DELETE CASCADE,job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE,rating INTEGER NOT NULL,PRIMARY KEY(user_id,job_id))',
        'CREATE TABLE IF NOT EXISTS vectors (job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE,model TEXT NOT NULL,content_hash TEXT NOT NULL,value TEXT NOT NULL,PRIMARY KEY(job_id,model))',
        'CREATE INDEX IF NOT EXISTS idx_messages_user ON messages(user_id,created)',
        'CREATE INDEX IF NOT EXISTS idx_sessions_exp ON sessions(expires)']:
            run(conn,sql)
        if c.DATABASE_URL and c.PGVECTOR:
            run(conn,'CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public')
            run(conn,'CREATE TABLE IF NOT EXISTS dense_vectors (job_id TEXT REFERENCES jobs(id) ON DELETE CASCADE,model TEXT NOT NULL,content_hash TEXT NOT NULL,embedding vector NOT NULL,PRIMARY KEY(job_id,model))')
        if not one(conn,"SELECT value FROM app_meta WHERE key='seeded'"):
            for j in json.loads((c.ROOT/'data'/'jobs.json').read_text(encoding='utf8')):
                run(conn,'INSERT INTO jobs(id,data) VALUES (?,?) ON CONFLICT(id) DO NOTHING',(j['id'],pack(j)))
            run(conn,"INSERT INTO app_meta VALUES ('seeded','yes') ON CONFLICT(key) DO NOTHING")

def jobs():
    with db() as conn: return [unpack(r['data']) for r in rows(conn,'SELECT data FROM jobs ORDER BY id')]
def profile(uid):
    with db() as conn: return unpack(one(conn,'SELECT profile FROM users WHERE id=?',(uid,))['profile'])
def save_profile(uid,p):
    with db() as conn: run(conn,'UPDATE users SET profile=? WHERE id=?',(pack(p),uid))
def digest(s): return hashlib.sha256(s.encode()).hexdigest()
def new_session(uid):
    token=secrets.token_urlsafe(32)
    with db() as conn:
        run(conn,'DELETE FROM sessions WHERE expires<?',(int(time.time()),))
        run(conn,'INSERT INTO sessions VALUES (?,?,?)',(digest(token),uid,int(time.time())+86400*7))
    return token
def user_session(token):
    if not token:return None
    with db() as conn: return one(conn,'SELECT u.id,u.email,u.name FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=? AND s.expires>?',(digest(token),int(time.time())))
def history(uid):
    with db() as conn: return list(reversed(rows(conn,'SELECT role,body FROM messages WHERE user_id=? ORDER BY created DESC LIMIT 16',(uid,))))
def add_message(uid,role,body):
    with db() as conn: run(conn,'INSERT INTO messages VALUES (?,?,?,?,?)',(secrets.token_hex(16),uid,role,body,time.time()))

def add_exchange(uid,message,answer):
    with db() as conn:
        t=time.time()
        run(conn,'INSERT INTO messages VALUES (?,?,?,?,?)',(secrets.token_hex(16),uid,'user',message,t))
        run(conn,'INSERT INTO messages VALUES (?,?,?,?,?)',(secrets.token_hex(16),uid,'assistant',answer,t+0.000001))
