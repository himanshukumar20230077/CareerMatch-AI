import math,re,hashlib,time,threading,logging
from collections import Counter
import httpx
from . import config as c,db
import os
import tempfile

ML_RUNTIME = os.getenv("ML_RUNTIME", "torch")
MODEL_CACHE = os.path.join(tempfile.gettempdir(), "fastembed_cache")

log=logging.getLogger(__name__)
_lock=threading.RLock(); _model=None; _cross=None
SYN={'developer':'engineer programmer software','llm':'large language model generative ai','rag':'retrieval augmented generation','nlp':'natural language processing','frontend':'front end ui interface','backend':'back end api server','ml':'machine learning','postgres':'postgresql sql database','remote':'work from home','intern':'internship trainee','analytics':'analysis data insights','devops':'deployment infrastructure cloud','js':'javascript','ai':'artificial intelligence'}
def tokens(t): return re.findall(r'[a-z0-9+#.]+',t.lower())
def expanded(t):
    ts=tokens(t);return ts+[w for t in ts for w in tokens(SYN.get(t,''))]
def text(j):return ' '.join([j['title']]*2+[j['company'],j['description'],' '.join(j['skills']),j['work'],j['kind'],j['location']])
def bm25(query,docs):
    terms=expanded(query); ds=[Counter(tokens(d)) for d in docs]; avg=sum(map(lambda d:sum(d.values()),ds))/max(len(ds),1) or 1
    df=Counter(w for d in ds for w in d); out=[]
    for d in ds:
        score=0
        for w in set(terms):
            f=d[w]; score+=math.log(1+(len(ds)-df[w]+.5)/(df[w]+.5))*f*2.5/(f+1.5*(.25+.75*sum(d.values())/avg)) if f else 0
        out.append(score)
    return normalize(out)
def normalize(a):
    m=max(a,default=0);return [x/m if m>0 else 0 for x in a]
def cosine(a,b):
    if len(a)!=len(b):raise ValueError('Embedding dimension mismatch')
    return sum(x*y for x,y in zip(a,b))/(math.sqrt(sum(x*x for x in a)*sum(y*y for y in b)) or 1)
def embed(texts):
    global _model
    if c.EMBED_MODE=='local':
        with _lock:
            if ML_RUNTIME == "onnx":
                if _model is None:
                    from fastembed import TextEmbedding
                    _model = TextEmbedding(
                        model_name=c.EMBED_MODEL,
                        cache_dir=MODEL_CACHE,
                        threads=1
                    )
                return [v.tolist() for v in _model.embed(texts, batch_size=16)]
            if _model is None:
                from sentence_transformers import SentenceTransformer
                _model=SentenceTransformer(c.EMBED_MODEL,device='cpu')
            return _model.encode(texts,normalize_embeddings=True,show_progress_bar=False).tolist()
    if c.EMBED_MODE=='remote':
        if not c.EMBED_URL:raise RuntimeError('EMBED_BASE_URL missing')
        allv=[]
        for start in range(0,len(texts),32):
            r=httpx.post(c.EMBED_URL+'/embeddings',headers={'Authorization':'Bearer '+c.EMBED_KEY},json={'model':c.EMBED_MODEL,'input':texts[start:start+32]},timeout=30);r.raise_for_status()
            allv.extend([x['embedding'] for x in sorted(r.json()['data'],key=lambda x:x['index'])])
        if len(allv)!=len(texts) or not all(v and all(math.isfinite(x) for x in v) for v in allv):raise ValueError('Invalid embeddings')
        return allv
    raise RuntimeError('Dense embedding provider disabled')
def vectors(query,jobs):
    # model-specific content-hash cache. Exact cosine over small candidate set.
    docs=[text(j) for j in jobs]; model=c.EMBED_MODE+':'+c.EMBED_MODEL
    if c.EMBED_MODE=='remote':model+=':'+c.EMBED_URL
    if c.EMBED_MODE=='local' and ML_RUNTIME=='onnx':model+=':onnx'
    hashes=[hashlib.sha256(d.encode()).hexdigest() for d in docs]
    if c.DATABASE_URL and c.PGVECTOR:
        return pg_vectors(query,jobs,docs,model,hashes)
    with db.db() as conn: cached={r['job_id']:r for r in db.rows(conn,'SELECT * FROM vectors WHERE model=?',(model,))}
    missing=[i for i,j in enumerate(jobs) if j['id'] not in cached or cached[j['id']]['content_hash']!=hashes[i]]
    new=embed([query]+[docs[i] for i in missing]); q=new[0]
    with db.db() as conn:
        for i,v in zip(missing,new[1:]):
            jid=jobs[i]['id']; db.run(conn,'INSERT INTO vectors VALUES (?,?,?,?) ON CONFLICT(job_id,model) DO UPDATE SET content_hash=excluded.content_hash,value=excluded.value',(jid,model,hashes[i],db.pack(v)));cached[jid]={'value':db.pack(v)}
    return [max(0,cosine(q,db.unpack(cached[j['id']]['value']))) for j in jobs]
def pg_vectors(query,jobs,docs,model,hashes):
    # Unindexed exact pgvector cosine distance for this small pilot; filter IDs before ranking.
    with db.db() as conn:cached={r['job_id']:r['content_hash'] for r in db.rows(conn,'SELECT job_id,content_hash FROM dense_vectors WHERE model=?',(model,))}
    missing=[i for i,j in enumerate(jobs) if cached.get(j['id'])!=hashes[i]]
    v=embed([query]+[docs[i] for i in missing]);q=v[0]
    with db.db() as conn:
        for i,x in zip(missing,v[1:]):
            db.run(conn,'INSERT INTO dense_vectors VALUES (?,?,?,CAST(? AS vector)) ON CONFLICT(job_id,model) DO UPDATE SET content_hash=excluded.content_hash,embedding=excluded.embedding',(jobs[i]['id'],model,hashes[i],db.pack(x)))
        out=db.rows(conn,'SELECT job_id, 1-(embedding <=> CAST(? AS vector)) AS score FROM dense_vectors WHERE model=? AND job_id=ANY(?)',(db.pack(q),model,[j['id'] for j in jobs]))
    scores={r['job_id']:max(0,float(r['score'] or 0)) for r in out}
    return [scores.get(j['id'],0) for j in jobs]
def search(jobs,query='',profile=None,location='',work='',kind='',min_salary=0,method='hybrid',limit=10,personalize=True,feedback=None):
    global _cross
    start=time.perf_counter();p=profile or {};skills={s.lower() for s in p.get('skills',[])} if personalize else set();feedback=feedback or {}
    if personalize:location=location or p.get('location','');work=work or p.get('work','');kind=kind or p.get('kind','');min_salary=max(min_salary,p.get('min_salary',0))
    query=query.strip() or (p.get('goal','')+' '+' '.join(skills)).strip() or 'software engineer'
    cand=[j for j in jobs if (not location or location.lower() in j['location'].lower() or j['work']=='Remote') and (not work or j['work']==work) and (not kind or j['kind']==kind) and (not min_salary or j['salary']>=min_salary)]
    lex=bm25(query,[text(j) for j in cand]);dense=None;warning='';reranked=False
    if method!='keyword' and cand:
        if c.EMBED_MODE=='lexical':warning='Dense embeddings not configured; using BM25 keyword retrieval.'
        else:
            try:dense=vectors(query,cand)
            except Exception as e:log.warning('Dense retrieval failed: %s',type(e).__name__);warning='Dense provider unavailable; using BM25 fallback.'
    effective=method if dense is not None else 'keyword'; ranked=[]
    for i,j in enumerate(cand):
        req={s.lower() for s in j['skills']};matched=sorted(req&skills);missing=sorted(req-skills) if skills else []
        score=lex[i] if dense is None or method=='keyword' else dense[i] if method=='semantic' else .45*lex[i]+.55*dense[i]
        if skills:score=.82*score+.18*len(matched)/max(len(req),1)
        if personalize:score=max(0,min(1,score+.04*feedback.get(j['id'],0)))
        ranked.append({**j,'score':round(score,4),'keyword_score':round(lex[i],4),'semantic_score':round(dense[i],4) if dense is not None else None,'matched_skills':matched,'missing_skills':missing})
    ranked.sort(key=lambda j:(-j['score'],j['id']))
    if c.RERANK and method=='hybrid' and dense is not None and ranked:
        try:
            with _lock:
                top=ranked[:min(30,len(ranked))]
                if ML_RUNTIME == "onnx":
                    if _cross is None:
                        from fastembed.rerank.cross_encoder import TextCrossEncoder
                        _cross = TextCrossEncoder(
                            model_name="Xenova/ms-marco-MiniLM-L-6-v2",
                            cache_dir=MODEL_CACHE,
                            threads=1
                        )
                    sc = list(_cross.rerank(query, [text(j) for j in top]))
                else:
                    if _cross is None:
                        from sentence_transformers import CrossEncoder
                        _cross=CrossEncoder('cross-encoder/ms-marco-MiniLM-L6-v2',device='cpu')
                    sc=_cross.predict([(query,text(j)) for j in top])
            for j,s in zip(top,sc):j['score']=round(.55*j['score']+.45/(1+math.exp(-max(-50,min(50,float(s))))),4)
            ranked=sorted(top,key=lambda j:(-j['score'],j['id']))+ranked[len(top):];reranked=True
        except Exception as e:log.warning('Reranker failed: %s',type(e).__name__);warning+=' Reranker unavailable.'
    return {'results':ranked[:limit],'total':len(cand),'method':effective,'requested_method':method,'reranked':reranked,'warning':warning,'latency_ms':round((time.perf_counter()-start)*1000,1),'query':query}
