import json,pytest
from fastapi.testclient import TestClient
from app import config as c,auth,db,agent,retrieval
from app.main import app
from app.evaluation import metrics
@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(c,'SQLITE_PATH',str(tmp_path/'test.db'));monkeypatch.setattr(c,'DATABASE_URL','');monkeypatch.setattr(c,'LLM_KEY','');monkeypatch.setattr(c,'EMBED_MODE','lexical');monkeypatch.setattr(c,'RERANK',False);monkeypatch.setattr(c,'SECURE_COOKIE',False);monkeypatch.setattr(c,'ADMIN_EMAIL','');auth._buckets.clear()
    with TestClient(app) as cl:yield cl
def register(cl,email='one@example.com'):
    return cl.post('/api/register',json={'name':'Test','email':email,'password':'long-password'} )
def test_auth(client):
    assert client.get('/api/me').status_code==401
    assert register(client).status_code==201
    assert client.get('/api/me').json()['email']=='one@example.com'
    assert register(client).status_code==409
    assert client.post('/api/logout').status_code==200
    assert client.get('/api/me').status_code==401
    assert client.post('/api/login',json={'email':'one@example.com','password':'wrong'}).status_code==401
    assert client.post('/api/login',json={'email':'one@example.com','password':'long-password'}).status_code==200

def test_demo_isolation(client):
    assert client.post('/api/demo').status_code==200
    first=client.get('/api/me').json()['id']
    assert client.put('/api/saved/ai-1',json={'status':'Applied'}).status_code==200
    assert client.get('/api/saved').json()[0]['status']=='Applied'
    assert client.post('/api/demo').status_code==200
    assert client.get('/api/me').json()['id']!=first
    assert client.get('/api/saved').json()==[]

def test_search(client):
    register(client)
    r=client.post('/api/search',json={'query':'Python LLM RAG','work':'Remote','kind':'Internship','min_salary':20000,'personalize':False}).json()
    assert r['results'] and r['method']=='keyword' and r['warning']
    assert all(j['work']=='Remote' and j['kind']=='Internship' and j['salary']>=20000 for j in r['results'])
    assert client.post('/api/search',json={'limit':999}).status_code==422

def test_profile(client):
    register(client);p={'skills':['Python','Python','SQL'],'goal':'backend','work':'Remote','min_salary':30000,'kind':'Internship','location':''}
    assert client.put('/api/profile',json=p).json()['skills']==['Python','SQL']
    r=client.post('/api/search',json={}).json();assert all(j['work']=='Remote' and j['salary']>=30000 for j in r['results'])
    assert client.get('/api/me').json()['profile']['goal']=='backend'

def test_saved_feedback(client):
    register(client);assert client.put('/api/feedback/ai-1',json={'rating':1}).status_code==200
    assert client.put('/api/saved/missing',json={}).status_code==404
    assert client.put('/api/saved/ai-1',json={}).status_code==200
    assert client.delete('/api/saved/ai-1').status_code==200
    assert client.get('/api/saved').json()==[]

def test_chat_fallback(client):
    register(client);r=client.post('/api/chat',json={'message':'Python AI internship'}).json();assert r['mode']=='fallback' and r['jobs'] and r['trace'];assert len(client.get('/api/history').json())==2
    assert client.delete('/api/history').status_code==200;assert client.get('/api/history').json()==[]

def test_mock_llm(client,monkeypatch):
    register(client);monkeypatch.setattr(c,'LLM_KEY','fake');calls=iter([{'content':None,'tool_calls':[{'id':'call1','type':'function','function':{'name':'search_jobs','arguments':'{"query":"Python LLM","limit":5}'}}]},{'content':'{"answer":"AI role is indexed","job_ids":["ai-1"]}'}]);monkeypatch.setattr(agent,'chat_api',lambda *a,**k:next(calls));r=client.post('/api/chat',json={'message':'Find AI roles'}).json();assert r['mode']=='tool-grounded' and r['trace'][0]['tool']=='search_jobs' and any(j['id']=='ai-1' for j in r['jobs'])

def test_invalid_llm_citation(client,monkeypatch):
    register(client);monkeypatch.setattr(c,'LLM_KEY','fake');calls=iter([{'content':'answer'},{'content':'{"answer":"fake","job_ids":["nonexistent"]}'}]);monkeypatch.setattr(agent,'chat_api',lambda *a,**k:next(calls));assert client.post('/api/chat',json={'message':'Find jobs'}).json()['mode']=='fallback'

def test_memory_tool(client,monkeypatch):
    register(client);monkeypatch.setattr(c,'LLM_KEY','fake');calls=iter([{'tool_calls':[{'id':'c','type':'function','function':{'name':'update_preferences','arguments':'{"work":"Remote"}'}}]},{'content':'ok'},{'content':'{"answer":"Saved","job_ids":[]}'}]);monkeypatch.setattr(agent,'chat_api',lambda *a,**k:next(calls));assert client.post('/api/chat',json={'message':'Remember I prefer remote work'}).json()['mode']=='tool-confirmed';assert client.get('/api/me').json()['profile']['work']=='Remote'

def test_dense_mock(client,monkeypatch):
    register(client);monkeypatch.setattr(c,'EMBED_MODE','remote');monkeypatch.setattr(retrieval,'embed',lambda texts:[[1.,0.] if 'AI' in t else [0.,1.] for t in texts]);r=client.post('/api/search',json={'query':'AI','method':'semantic','personalize':False}).json();assert r['method']=='semantic' and r['results'][0]['semantic_score']==1

def test_eval(client):
    register(client);r=client.get('/api/evaluation').json();assert r['cases']==12 and len(r['results'])==1 and 0<=r['results'][0]['ndcg']<=1
    assert metrics(['a','b'],['a'],2)['precision']==.5

def test_security(client):
    assert client.post('/api/demo',headers={'origin':'https://evil.example'}).status_code==403
    register(client);assert client.post('/api/admin/import',json={'jobs':[]}).status_code==403 or client.post('/api/admin/import',json={'jobs':[]}).status_code==422
    assert client.post('/api/resume',files={'file':('fake.pdf',b'not a pdf','application/pdf')}).status_code==400
    assert client.delete('/api/account').status_code==200;assert client.get('/api/me').status_code==401

def test_pdf_extract(client):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject,DictionaryObject,NameObject
    import io
    w=PdfWriter();page=w.add_blank_page(width=612,height=792);font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')});page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):w._add_object(font)})});stream=DecodedStreamObject();stream.set_data(b'BT /F1 12 Tf 72 720 Td (Python SQL Docker FastAPI) Tj ET');page[NameObject('/Contents')]=w._add_object(stream);f=io.BytesIO();w.write(f)
    register(client);r=client.post('/api/resume',files={'file':('resume.pdf',f.getvalue(),'application/pdf')});assert r.status_code==200 and {'Python','SQL','Docker','FastAPI'}<=set(r.json()['skills'])

def test_admin_import(client,monkeypatch):
    register(client);job={**db.jobs()[0],'id':'new-role','demo':False,'url':'https://example.com/job'}
    assert client.post('/api/admin/import',json={'jobs':[job]}).status_code==403
    monkeypatch.setattr(c,'ADMIN_EMAIL','one@example.com');assert client.post('/api/admin/import',json={'jobs':[job]}).status_code==200
    assert client.post('/api/admin/import',json={'jobs':[job]}).status_code==200
    assert len([j for j in db.jobs() if j['id']=='new-role'])==1
    assert client.delete('/api/admin/jobs/new-role').status_code==200

def test_static_assets(client):
    assert client.get('/').status_code==200
    assert client.get('/static/app.js').status_code==200
    assert client.get('/static/style.css').status_code==200
    assert client.get('/api/health').json()['job_count']==40
    assert client.get('/openapi.json').status_code==200

def test_memory_confirmation_no_extra_search(client,monkeypatch):
    register(client);monkeypatch.setattr(c,'LLM_KEY','fake');calls=[]
    def fake(messages,tools=False):
        calls.append(tools)
        return {'tool_calls':[{'id':'memory','type':'function','function':{'name':'update_preferences','arguments':'{"work":"Remote","kind":"Internship","min_salary":30000}'}}]}
    monkeypatch.setattr(agent,'chat_api',fake)
    r=client.post('/api/chat',json={'message':'Remember remote internships, confirm preferences'}).json()
    assert r['mode']=='tool-confirmed' and '30,000' in r['answer'] and r['jobs']==[] and calls==[True]
    assert client.get('/api/me').json()['profile']['min_salary']==30000

def test_failed_final_does_not_repeat_search(client,monkeypatch):
    register(client);monkeypatch.setattr(c,'LLM_KEY','fake');calls=[]
    def fake(messages,tools=False):
        calls.append(tools)
        if tools:return {'tool_calls':[{'id':'search','type':'function','function':{'name':'search_jobs','arguments':'{"query":"Python AI","limit":5}'}}]}
        raise RuntimeError('provider failed')
    monkeypatch.setattr(agent,'chat_api',fake)
    r=client.post('/api/chat',json={'message':'Find Python AI roles'}).json()
    assert r['mode']=='tool-grounded' and r['jobs'] and 'Indexed matches' in r['answer']
    assert [t['tool'] for t in r['trace']]==['search_jobs'] and calls==[True]

def test_failed_memory_no_job_search(client,monkeypatch):
    register(client);monkeypatch.setattr(c,'LLM_KEY','fake')
    monkeypatch.setattr(agent,'chat_api',lambda *a,**k: {'content':'No tool call'})
    r=client.post('/api/chat',json={'message':'Remember I prefer remote work'}).json()
    assert r['mode']=='fallback' and 'could not save' in r['answer'] and not r['trace'] and not r['jobs']


def test_grounded_recommendations_no_invented_skills(client,monkeypatch):
    register(client);monkeypatch.setattr(c,'LLM_KEY','fake');calls=[]
    def fake(messages,tools=False):
        calls.append(tools)
        return {'tool_calls':[{'id':'s','type':'function','function':{'name':'search_jobs','arguments':'{"query":"internship","limit":10}'}}]}
    monkeypatch.setattr(agent,'chat_api',fake)
    r=client.post('/api/chat',json={'message':'Find top 3 remote AI and Python internships matching my skills'}).json()
    assert r['mode']=='tool-grounded' and calls==[True] and 0<len(r['jobs'])<=3
    assert all(j['work']=='Remote' and j['kind']=='Internship' and 'Python' in j['skills'] for j in r['jobs'])
    assert all('Frontend' not in j['title'] and 'Product Management' not in j['title'] for j in r['jobs'])
    assert 'No skills are saved' in r['answer'] and 'Fictional sample — not an active vacancy' in r['answer']
