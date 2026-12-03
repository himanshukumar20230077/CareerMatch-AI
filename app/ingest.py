"""Import a local JSON array or CSV of licensed/authorized jobs. No scraping."""
import argparse,csv,json,hashlib
from pathlib import Path
from . import db
from .schemas import Job

def load(path):
    p=Path(path)
    if p.suffix.lower()=='.csv':
        with p.open(encoding='utf-8-sig',newline='') as f:items=list(csv.DictReader(f))
        for j in items:
            j['skills']=[s.strip() for s in j.get('skills','').split('|') if s.strip()];j['salary']=int(j.get('salary') or 0);j['demo']=str(j.get('demo','false')).lower()=='true'
    else:items=json.loads(p.read_text(encoding='utf8'))
    if not isinstance(items,list):raise ValueError('Expected an array of jobs')
    out={}
    for j in items:
        if not j.get('id'):
            key=j.get('url') or '|'.join(str(j.get(k,'')) for k in ('company','title','location','kind'))
            j['id']=hashlib.sha256(key.lower().strip().encode()).hexdigest()[:24]
        x=Job.model_validate(j);out[x.id]=x.model_dump()
    return list(out.values())
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('file');a=p.parse_args();jobs=load(a.file);db.init()
    with db.db() as conn:
        for j in jobs:db.run(conn,'INSERT INTO jobs VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(j['id'],db.pack(j)))
    print(f'Upserted {len(jobs)} unique job IDs')
