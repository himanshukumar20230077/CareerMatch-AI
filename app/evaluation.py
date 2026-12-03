import math,json
from . import config as c
from .retrieval import search

def metrics(ids,relevant,k=5):
    ids=ids[:k];rel=set(relevant); hits=[int(x in rel) for x in ids]; ideal=sum(1/math.log2(i+2) for i in range(min(k,len(rel))))
    return {'precision':sum(hits)/k,'recall':sum(hits)/max(len(rel),1),'mrr':next((1/(i+1) for i,v in enumerate(hits) if v),0),'ndcg':sum(v/math.log2(i+2) for i,v in enumerate(hits))/max(ideal,1e-12)}
def evaluate():
    # fixed benchmark; imported jobs do not change denominator
    jobs=json.loads((c.ROOT/'data/jobs.json').read_text());cases=json.loads((c.ROOT/'data/eval.json').read_text());out=[]
    for method in ['keyword','semantic','hybrid']:
        if method!='keyword' and c.EMBED_MODE=='lexical':continue
        scores=[];lat=[];reranked=False
        for case in cases:
            r=search(jobs,case['query'],method=method,limit=5,personalize=False)
            if r['method']!=method:break
            scores.append(metrics([j['id'] for j in r['results']],case['relevant']));lat.append(r['latency_ms']);reranked=r['reranked']
        if len(scores)==len(cases):out.append({'method':method,'reranked':reranked,**{k:round(sum(s[k] for s in scores)/len(scores),4) for k in scores[0]},'latency_ms':round(sum(lat)/len(lat),2)})
    return {'cases':len(cases),'jobs':len(jobs),'k':5,'results':out,'note':'Synthetic benchmark, hand-labelled queries; not production accuracy. Dense methods omitted if provider is unavailable.'}
