import hashlib,hmac,secrets,threading,time
from collections import defaultdict,deque
from fastapi import HTTPException,Request
from .db import user_session
from . import config as c

def hash_password(p,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.scrypt(p.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1,dklen=32).hex()
def verify(p,s):
    try:return hmac.compare_digest(hash_password(p,s.split(':')[0]),s)
    except (ValueError,IndexError):return False
def current(request:Request):
    u=user_session(request.cookies.get('cm_session'))
    if not u: raise HTTPException(401,'Sign in first')
    return u
def admin(request:Request):
    u=current(request)
    if not c.ADMIN_EMAIL or u['email']!=c.ADMIN_EMAIL:raise HTTPException(403,'Administrator required')
    return u
_lock=threading.Lock(); _buckets=defaultdict(deque)
def rate(key,limit=12,window=60):
    now=time.monotonic()
    with _lock:
        if len(_buckets)>10000:
            for k in list(_buckets):
                if not _buckets[k] or now-_buckets[k][-1]>window:del _buckets[k]
            if len(_buckets)>10000:raise HTTPException(503,'Rate limiter busy')
        q=_buckets[key]
        while q and now-q[0]>window:q.popleft()
        if len(q)>=limit:raise HTTPException(429,'Too many requests. Try again shortly.')
        q.append(now)
