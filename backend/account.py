"""Supabase Auth over HTTPS. Only opaque short-lived session cookies leave this process."""
import os, re, time, secrets, hashlib, base64, json, http.client, threading
from urllib.parse import urlencode
from http.cookies import SimpleCookie
from . import db

SESSIONS={}
LOCK=threading.Lock()

def enabled():
    return bool(re.fullmatch(r'[a-z0-9-]+\.supabase\.co',os.getenv('SUPABASE_HOST','')) and os.getenv('SUPABASE_PUBLISHABLE_KEY'))

def call(path,method='GET',body=None,token=None):
    if not enabled():
        raise ValueError
    headers={'apikey':os.environ['SUPABASE_PUBLISHABLE_KEY'],'Content-Type':'application/json','Prefer':'resolution=merge-duplicates'}
    if token:
        headers['Authorization']='Bearer '+token
    c=http.client.HTTPSConnection(os.environ['SUPABASE_HOST'],timeout=7)
    try:
        c.request(method,path,json.dumps(body) if body is not None else None,headers)
        response=c.getresponse()
        data=response.read(131072)
        if response.status>=300:
            raise ValueError
        return json.loads(data) if data else {}
    finally:
        c.close()

def validate(library):
    from . import directory
    saved,groups,history=(library[k] for k in ('saved','collections','history'))
    if not isinstance(saved,dict) or not isinstance(groups,list) or not isinstance(history,list):
        raise ValueError
    if len(groups)>40 or len(history)>24 or not all(isinstance(g,str) and 0<len(g)<=40 for g in groups):
        raise ValueError
    if not all((k in db.CAT or directory.get(k) is not None) and (v=='' or v in groups) for k,v in saved.items()) or not all(k in db.CAT for k in history):
        raise ValueError
    return dict(saved=saved,collections=groups,history=history)

def handle(handler,op,d):
    if not enabled():
        return (200,dict(enabled=False)) if op=='status' else (503,{'message':'Sign-in is not configured.'})
    cookie=SimpleCookie()
    cookie.load(handler.headers.get('Cookie',''))
    sid=cookie['skip_session'].value if 'skip_session' in cookie else ''
    now=time.time()
    with LOCK:
        for key in list(SESSIONS):
            if SESSIONS[key]['expires']<=now:
                SESSIONS.pop(key)
        session=SESSIONS.get(sid,{})
    def replace(item,age):
        with LOCK:
            SESSIONS.pop(sid,None)
            new=secrets.token_urlsafe(32) if item else ''
            if item:
                SESSIONS[new]=dict(**item,expires=now+age)
        secure='; Secure' if os.getenv('SITE_URL','').startswith('https:') else ''
        handler.session_cookie=f'skip_session={new}; HttpOnly; Path=/; SameSite=Lax; Max-Age={age}'+secure
    if op=='google':
        verifier=secrets.token_urlsafe(48)
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        replace({'verifier':verifier},600)
        query=urlencode(dict(provider='google',redirect_to='http://'+handler.headers['Host']+'/auth/callback',code_challenge=challenge,code_challenge_method='s256'))
        return 200,{'url':'https://'+os.environ['SUPABASE_HOST']+'/auth/v1/authorize?'+query}
    if op=='email':
        email=d['email'].strip()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>254:
            raise ValueError
        call('/auth/v1/otp','POST',{'email':email,'create_user':True})
        replace({'email':email},600)
        return 200,{'sent':True}
    if op in ('verify','callback'):
        if op=='verify':
            data=call('/auth/v1/verify','POST',dict(type='email',email=session['email'],token=d['code']))
        else:
            data=call('/auth/v1/token?grant_type=pkce','POST',dict(auth_code=d['code'],code_verifier=session['verifier']))
        replace(dict(token=data['access_token'],uid=data['user']['id']),min(3600,int(data['expires_in'])))
        return 200,{'authenticated':True}
    if op=='logout':
        replace({},0)
        if 'token' in session:
            try:
                call('/auth/v1/logout?scope=local','POST',{},session['token'])
            except Exception:
                pass
        return 200,{}
    if 'token' not in session:
        return (200,{'enabled':True}) if op=='status' else (401,{'message':'Please sign in again.'})
    token=session['token']
    table='/rest/v1/skip_libraries'
    own=table+'?owner=eq.'+session['uid']
    if op=='status':
        rows=call(own+'&select=library',token=token)
        return 200,dict(enabled=True,authenticated=True,library=validate(rows[0]['library']) if rows else None)
    if op=='sync':
        call(table,'POST',{'owner':session['uid'],'library':validate(d['library'])},token)
        return 200,{'synced':True}
    if op=='delete':
        from . import personalize
        call(own,'DELETE',token=token)
        personalize.clear(personalize.owner(handler),True)
        replace({},0)
        return 200,{'deleted':True}
    raise ValueError
