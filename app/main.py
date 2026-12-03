from contextlib import asynccontextmanager
import io,json,re,secrets,logging,time
from urllib.parse import urlsplit
from fastapi import FastAPI,Request,Response,HTTPException,Depends,UploadFile,File
from fastapi.responses import FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from pypdf import PdfReader
from . import config as c,db,auth
from .schemas import *
from .retrieval import search
from .agent import respond
from .evaluation import evaluate
log=logging.getLogger(__name__)
@asynccontextmanager
async def lifespan(app):
    if c.ADMIN_EMAIL and not c.DATABASE_URL:log.warning('Admin email configured; protect registration before exposing app.')
    db.init()
    try:yield
    finally:db.close_pool()
app=FastAPI(title='CareerMatch AI',version='1.0.0',lifespan=lifespan)
@app.middleware('http')
async def protect(request,call_next):
    if request.method in {'POST','PUT','PATCH','DELETE'}:
        origin=request.headers.get('origin');host=request.headers.get('host','');expected=c.PUBLIC_ORIGIN or f'{request.url.scheme}://{host}'
        if origin and origin.rstrip('/')!=expected and not (not c.PUBLIC_ORIGIN and urlsplit(origin).netloc==host):return JSONResponse({'detail':'Cross-origin request denied'},403)
        if request.headers.get('sec-fetch-site')=='cross-site':return JSONResponse({'detail':'Cross-site request denied'},403)
        try: size=int(request.headers.get('content-length','0') or 0)
        except ValueError:return JSONResponse({'detail':'Invalid Content-Length'},400)
        if size>5_500_000:return JSONResponse({'detail':'Request too large'},413)
    response=await call_next(request);response.headers['X-Content-Type-Options']='nosniff';response.headers['Referrer-Policy']='no-referrer';response.headers['X-Frame-Options']='DENY';response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'";response.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=()'
    if request.url.path in ['/docs','/redoc']:
        response.headers['Content-Security-Policy']="default-src 'self'; script-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; img-src 'self' data: https://fastapi.tiangolo.com; connect-src 'self'; frame-ancestors 'none'"
    if request.url.path.startswith('/api/'):response.headers['Cache-Control']='no-store'
    return response
@app.exception_handler(Exception)
async def internal(request,exc):
    log.error('Unhandled error on %s: %s',request.url.path,type(exc).__name__);return JSONResponse({'detail':'Service temporarily unavailable. Please retry.'},500)
def cookie(response,uid):response.set_cookie('cm_session',db.new_session(uid),httponly=True,samesite='strict',secure=c.SECURE_COOKIE,max_age=604800,path='/')
def ip(req):return req.client.host if req.client else 'unknown'
@app.get('/api/health')
def health():
    with db.db() as conn:db.one(conn,'SELECT 1 AS ok')
    return {'status':'ok','database':'postgresql' if c.DATABASE_URL else 'sqlite','llm_configured':bool(c.LLM_KEY),'embedding_mode':c.EMBED_MODE,'reranker_configured':c.RERANK,'job_count':len(db.jobs()),'note':'Configured does not mean externally verified.'}
@app.post('/api/register',status_code=201)
def register(x:Register,request:Request,response:Response):
    auth.rate('register:'+ip(request),8,3600)
    if c.ADMIN_EMAIL and x.email==c.ADMIN_EMAIL:raise HTTPException(403,'Reserved administrator account. Provision via CLI.')
    uid=secrets.token_hex(16)
    with db.db() as conn:
        if db.one(conn,'SELECT id FROM users WHERE email=?',(x.email,)):raise HTTPException(409,'Email already registered')
        db.run(conn,'INSERT INTO users VALUES (?,?,?,?,?)',(uid,x.email,x.name,auth.hash_password(x.password),db.pack(Profile().model_dump())))
    cookie(response,uid);return {'name':x.name,'email':x.email}
@app.post('/api/login')
def login(x:Login,request:Request,response:Response):
    auth.rate('login:'+ip(request),12,60)
    with db.db() as conn:u=db.one(conn,'SELECT * FROM users WHERE email=?',(x.email.lower(),))
    if not u or not auth.verify(x.password,u['password']):raise HTTPException(401,'Invalid email or password')
    cookie(response,u['id']);return {'name':u['name'],'email':u['email']}
@app.post('/api/demo')
def demo(request:Request,response:Response):
    auth.rate('demo:'+ip(request),15,3600);uid=secrets.token_hex(16);email=uid+'@demo.invalid';p=Profile(skills=['Python','SQL','FastAPI'],goal='AI engineer internship').model_dump()
    with db.db() as conn:db.run(conn,'INSERT INTO users VALUES (?,?,?,?,?)',(uid,email,'Demo explorer',auth.hash_password(secrets.token_urlsafe(32)),db.pack(p)))
    cookie(response,uid);return {'name':'Demo explorer','email':email}
@app.post('/api/logout')
def logout(request:Request,response:Response):
    token=request.cookies.get('cm_session')
    if token:
        with db.db() as conn:db.run(conn,'DELETE FROM sessions WHERE token=?',(db.digest(token),))
    response.delete_cookie('cm_session',path='/');return {'ok':True}
@app.get('/api/me')
def me(u=Depends(auth.current)):return {**u,'profile':db.profile(u['id']),'admin':bool(c.ADMIN_EMAIL and u['email']==c.ADMIN_EMAIL)}
@app.put('/api/profile')
def update_profile(x:Profile,u=Depends(auth.current)):db.save_profile(u['id'],x.model_dump());return x
@app.post('/api/resume')
def resume(file:UploadFile=File(...),u=Depends(auth.current)):
    auth.rate('resume:'+u['id'],8,60);raw=file.file.read(5_000_001)
    if len(raw)>5_000_000 or not raw.startswith(b'%PDF-'):raise HTTPException(400,'Upload a valid PDF up to 5 MB')
    try:
        reader=PdfReader(io.BytesIO(raw));
        if reader.is_encrypted or len(reader.pages)>20:raise ValueError('Unsupported PDF')
        text='\n'.join(page.extract_text() or '' for page in reader.pages)[:30000]
    except Exception:raise HTTPException(400,'PDF could not be read; use an unlocked text PDF with up to 20 pages')
    if not text.strip():raise HTTPException(422,'No extractable text. Scanned PDFs are not supported.')
    vocab=sorted({s for j in db.jobs() for s in j['skills']}|{'C','C++','Git','Machine Learning','Deep Learning','Flask','NumPy','Pandas','JavaScript','Docker Compose','DBMS','Operating Systems'})
    skills=[s for s in vocab if re.search(r'(?<![\w+#])'+re.escape(s)+r'(?![\w+#])',text,re.I)]
    return {'skills':skills,'characters':len(text),'method':'Dictionary-based extraction; review and save skills manually. PDF text is not sent to the LLM or retained.'}
@app.post('/api/search')
def find(x:Search,u=Depends(auth.current)):
    auth.rate('search:'+u['id'],40,60)
    with db.db() as conn:fb={r['job_id']:r['rating'] for r in db.rows(conn,'SELECT job_id,rating FROM feedback WHERE user_id=?',(u['id'],))}
    return search(db.jobs(),profile=db.profile(u['id']),feedback=fb,**x.model_dump())
@app.get('/api/history')
def get_history(u=Depends(auth.current)):return db.history(u['id'])
@app.delete('/api/history')
def clear_history(u=Depends(auth.current)):
    with db.db() as conn:db.run(conn,'DELETE FROM messages WHERE user_id=?',(u['id'],))
    return {'ok':True}
@app.post('/api/chat')
def chat(x:Chat,u=Depends(auth.current)):
    auth.rate('chat:'+u['id'],8,60);auth.rate('chat-global',40,60);return respond(u['id'],x.message)
@app.get('/api/saved')
def get_saved(u=Depends(auth.current)):
    with db.db() as conn:return [{**db.unpack(r['data']),'status':r['status']} for r in db.rows(conn,'SELECT j.data,s.status FROM saved s JOIN jobs j ON j.id=s.job_id WHERE s.user_id=?',(u['id'],))]
@app.put('/api/saved/{jid}')
def save(jid:str,x:Save,u=Depends(auth.current)):
    with db.db() as conn:
        if not db.one(conn,'SELECT id FROM jobs WHERE id=?',(jid,)):raise HTTPException(404,'Job not found')
        db.run(conn,'INSERT INTO saved VALUES (?,?,?) ON CONFLICT(user_id,job_id) DO UPDATE SET status=excluded.status',(u['id'],jid,x.status))
    return {'ok':True}
@app.delete('/api/saved/{jid}')
def unsave(jid:str,u=Depends(auth.current)):
    with db.db() as conn:db.run(conn,'DELETE FROM saved WHERE user_id=? AND job_id=?',(u['id'],jid))
    return {'ok':True}
@app.put('/api/feedback/{jid}')
def feedback(jid:str,x:Feedback,u=Depends(auth.current)):
    with db.db() as conn:
        if not db.one(conn,'SELECT id FROM jobs WHERE id=?',(jid,)):raise HTTPException(404,'Job not found')
        db.run(conn,'INSERT INTO feedback VALUES (?,?,?) ON CONFLICT(user_id,job_id) DO UPDATE SET rating=excluded.rating',(u['id'],jid,x.rating))
    return {'ok':True}
@app.get('/api/evaluation')
def evaluation(u=Depends(auth.current)):
    auth.rate('eval:'+u['id'],4,60);return evaluate()
@app.post('/api/admin/import')
def import_jobs(x:ImportJobs,u=Depends(auth.admin)):
    with db.db() as conn:
        for j in x.jobs:db.run(conn,'INSERT INTO jobs VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(j.id,db.pack(j.model_dump())))
    return {'upserted':len(x.jobs),'note':'Deduplicated by stable job ID; verify source permission before import.'}
@app.delete('/api/admin/jobs/{jid}')
def delete_job(jid:str,u=Depends(auth.admin)):
    with db.db() as conn:db.run(conn,'DELETE FROM jobs WHERE id=?',(jid,))
    return {'ok':True}
@app.delete('/api/account')
def delete_account(response:Response,u=Depends(auth.current)):
    with db.db() as conn:db.run(conn,'DELETE FROM users WHERE id=?',(u['id'],))
    response.delete_cookie('cm_session',path='/');return {'ok':True}
app.mount('/static',StaticFiles(directory=c.ROOT/'frontend'),name='static')
@app.get('/',include_in_schema=False)
def index():return FileResponse(c.ROOT/'frontend'/'index.html')
