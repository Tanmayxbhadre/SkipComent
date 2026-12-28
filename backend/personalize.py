"""Consent-based, account-scoped recommendations. No external inference."""
import json, time, math, secrets, re
from collections import Counter
from http.cookies import SimpleCookie
from . import db, directory, account

INTERESTS=['Artificial Intelligence','Web Development','Mobile Development','Python','Java','JavaScript','Cybersecurity','Data Science','UI/UX Design','Gaming','Education','Productivity','Business','Open Source']
TERMS=[['ai','llm','machine learning','generative'],['web','react','javascript','frontend'],['android','ios','mobile'],['python'],['java'],['javascript','typescript','node'],['security','password','cybersecurity'],['data','analytics','science','numpy'],['design','figma','interface','ui'],['games','game','gaming'],['education','student','learn'],['productivity','workflow','notes'],['business','commerce'],['open source','github repositories']]
PREFS=['Free resources','Open-source resources','Paid tools','Mobile-friendly tools','Beginner-friendly resources','Advanced developer tools']
WEIGHTS={'view':1,'save':4,'unsave':-3,'open':1,'analysis':3,'useful':5,'more':5,'fewer':-5,'irrelevant':-5}
DEFAULT={'interests':[],'preferences':[],'consent':False,'enabled':True,'onboarded':False,'followed':[],'dismissed':[]}

def owner(handler):
    cookie=SimpleCookie()
    try:cookie.load(handler.headers.get('Cookie',''))
    except Exception:return None
    sid=cookie['skip_session'].value if 'skip_session' in cookie else ''
    with account.LOCK:
        session=account.SESSIONS.get(sid,{})
        if session.get('expires',0)<=time.time() or 'uid' not in session:return None
        import hashlib
        return hashlib.sha256(session['uid'].encode()).hexdigest()

def prefs(uid):
    with db.connection() as c:
        row=c.execute('SELECT preferences FROM personalization WHERE owner=?',(uid,)).fetchone()
    return DEFAULT| (json.loads(row[0]) if row else {})

def valid_resource(key):
    return isinstance(key,str) and len(key)<=120 and directory.get(key) is not None

def update(uid,d):
    p=prefs(uid)
    for k,allowed in [('interests',INTERESTS),('preferences',PREFS),('followed',db.CATEGORIES),('dismissed',db.CATEGORIES)]:
        if k in d:
            v=d[k]
            if not isinstance(v,list) or len(v)>len(allowed) or any(x not in allowed for x in v):raise ValueError
            p[k]=list(dict.fromkeys(v))
    for k in ('consent','enabled','onboarded'):
        if k in d:
            if type(d[k])!=bool:raise ValueError
            p[k]=d[k]
    with db.connection() as c:
        c.execute('INSERT OR REPLACE INTO personalization VALUES(?,?,?)',(uid,json.dumps(p),time.time()))
        if not p['consent'] or not p['enabled']:c.execute('DELETE FROM interactions WHERE owner=?',(uid,))
    return p

def interaction(uid,key,action):
    if action not in WEIGHTS or not valid_resource(key):raise ValueError
    p=prefs(uid)
    if not p['consent'] or not p['enabled']:return False
    now=time.time()
    with db.connection() as c:
        c.execute('INSERT OR IGNORE INTO interactions VALUES(?,?,?,?,?)',(uid,key,action,int(now//3600),now))
    return True

def feedback(uid,key,choice):
    if not valid_resource(key) or choice not in ('useful','irrelevant','hide','more','fewer','undo'):raise ValueError
    with db.connection() as c:
        if choice=='undo':c.execute('DELETE FROM rec_feedback WHERE owner=? AND resource=?',(uid,key))
        else:c.execute('INSERT OR REPLACE INTO rec_feedback VALUES(?,?,?,?)',(uid,key,choice,time.time()))

def clear(uid,all_data=False):
    with db.connection() as c:
        for table in ('interactions','rec_feedback'):c.execute('DELETE FROM '+table+' WHERE owner=?',(uid,))
        if all_data:
            for table in ('personalization','shared_collections'):c.execute('DELETE FROM '+table+' WHERE owner=?',(uid,))

def words(r):
    return set(re.findall(r'[a-z0-9]+',' '.join([r['name'],r['category'],r['description'],*r.get('tags',[]),*r.get('platforms',[])]).lower()))

def interest_match(r,interest):
    text=' '.join([r['name'],r['category'],r['description'],*r.get('tags',[])]).lower()
    return any(re.search(r'\b'+re.escape(t)+r'\b',text) for t in TERMS[INTERESTS.index(interest)])

def similar(a,b):
    x,y=words(a),words(b)
    return len(x&y)/max(1,len(x|y)) + .35*(a['category']==b['category']) + .1*bool(set(a.get('platforms',[]))&set(b.get('platforms',[])))

def recommend(uid,params):
    p=prefs(uid) if uid else DEFAULT
    if not p['enabled']:return {'resources':[],'total':0,'enabled':False}
    now=time.time()
    with db.connection() as c:
        events=c.execute('SELECT resource,action,at FROM interactions WHERE owner=? AND at>? ORDER BY at DESC LIMIT 500',(uid,now-90*86400)).fetchall() if uid and p['consent'] else []
        choices=dict(c.execute('SELECT resource,choice FROM rec_feedback WHERE owner=?',(uid,))) if uid else {}
    signals=[]
    for key,action,at in events:
        r=directory.get(key)
        if r:signals.append((r,WEIGHTS[action]*math.exp(-(now-at)/(14*86400))))
    for key,choice in choices.items():
        if choice in ('more','fewer'):
            r=directory.get(key)
            if r:signals.append((r,4 if choice=='more' else -4))
    # Bound candidate work for local pilot. The indexed directory handles filters.
    rows=[];offset=0
    filters={k:v for k,v in params.items() if k in ('category','platform','pricing')}
    while offset<5000:
        page=directory.query(filters|{'limit':['48'],'offset':[str(offset)]})
        rows.extend(page['resources']);offset+=48
        if offset>=page['total']:break
    prepared=[(other,w,words(other),set(other.get('platforms',[]))) for other,w in signals[:100]]
    ranked=[]
    for r in rows:
        rw=words(r);rp=set(r.get('platforms',[]))
        choice=choices.get(r['id'])
        if choice in ('hide','irrelevant') or r['category'] in p['dismissed']:continue
        matches=[i for i in p['interests'] if interest_match(r,i)]
        score=3*len(matches);why=['Matches your interest in '+i for i in matches[:2]]
        if r['category'] in p['followed']:score+=3;why.append('Category you follow')
        for pref in p['preferences']:
            match=(pref=='Free resources' and r.get('pricing')=='Free') or (pref=='Paid tools' and r.get('pricing')=='Free and paid') or (pref=='Open-source resources' and r['category'] in ('Open Source','GitHub Repositories')) or (pref=='Mobile-friendly tools' and bool(set(r.get('platforms',[]))&{'Android','iOS'})) or (pref=='Beginner-friendly resources' and 'beginner' in words(r)) or (pref=='Advanced developer tools' and r['category']=='Developer Tools' and 'advanced' in words(r))
            if match:score+=1;why.append('Matches '+pref.lower())
        best=0;best_name=''
        for other,w,ow,op in prepared:
            if other['id']==r['id']:continue
            similarity=len(rw&ow)/max(1,len(rw|ow)) + .35*(r['category']==other['category']) + .1*bool(rp&op)
            v=similarity*w
            score+=v
            if v>best:best=v;best_name=other['name']
        if best>.2:why.append('Similar to '+best_name)
        if r.get('external_rank') is not None:
            score+=r['external_rank'];why.append('Recently ranked by a source')
        ranked.append((score,r,why or ['Curated discovery pick']))
    ranked.sort(key=lambda x:(-x[0],x[1]['name'].lower()))
    start=max(0,min(5000,int(params.get('offset',['0'])[0])));limit=max(1,min(48,int(params.get('limit',['12'])[0])))
    return {'resources':[r|{'reasons':why} for _,r,why in ranked[start:start+limit]],'total':len(ranked),'enabled':True}

def search_params(q):
    q=q[:180].lower()
    out={}
    if re.search(r'\bfree\b',q):out['pricing']=['Has free tier']
    # Search both repository and project listings for open-source queries.
    q=q.replace('open-source','open source')
    for platform in ('Android','iOS','Web','Windows','Linux','macOS'):
        if re.search(r'\b'+platform.lower()+r'\b',q):out['platform']=[platform]
    q=re.sub(r'\b(making|using|build|create)\b',' ',q)
    replacements={'ppt':'presentation','presentations':'presentation','browser games':'games web','multiplayer':'multiplayer'}
    for a,b in replacements.items():q=q.replace(a,b)
    q=re.sub(r'\b(free|best|open.source|for|tools|tool|beginner|beginners|alternatives|to|that|run|in|the)\b',' ',q)
    q=re.sub(r'\b(ai tools|ai)\b','ai',q)
    out['q']=[' '.join(q.split())]
    return out

def handle(path,handler,data=None):
    from urllib.parse import urlsplit,parse_qs
    u=urlsplit(path);route=u.path;params=parse_qs(u.query)
    uid=owner(handler)
    if route=='/api/recommendations' and data is None:
        return 200,recommend(uid,params) if uid else {'resources':[],'total':0,'enabled':False,'guest':True}
    if route.startswith('/api/recommendations/similar/') and data is None:
        key=route.rsplit('/',1)[-1];base=directory.get(key)
        if not base:return 404,{'message':'Resource unavailable'}
        with db.connection() as c: rows=[json.loads(x[0]) for x in c.execute("SELECT payload FROM discovery_records WHERE status='verified' AND id!=? LIMIT 5000",(key,))]
        rows.sort(key=lambda r:-similar(base,r))
        return 200,{'resources':[r|{'reasons':['Similar category or features']} for r in rows[:6] if similar(base,r)>0]}
    if route=='/api/search' and data is None:
        q=params.get('q',[''])[0]
        parsed=search_params(q)
        target=re.search(r'alternatives to (.+)',q.lower())
        if target:
            name=target.group(1).strip()
            with db.connection() as c:
                row=c.execute("SELECT category FROM discovery_records WHERE lower(name)=? OR lower(slug)=? LIMIT 1",(name,name)).fetchone()
            if row:parsed['category']=[row[0]];parsed['q']=['']
        parsed.update({k:v for k,v in params.items() if k in ('limit','offset')})
        return 200,directory.query(parsed|{'sort':['relevance']})
    if not uid:return 401,{'message':'Sign in to manage personalization.'}
    if route=='/api/recommendations/feedback' and data is None:
        with db.connection() as c:rows=c.execute('SELECT resource,choice FROM rec_feedback WHERE owner=?',(uid,)).fetchall()
        return 200,{'feedback':[dict(resource=k,choice=v) for k,v in rows]}
    if route=='/api/preferences' and data is None:return 200,{'preferences':prefs(uid),'interests':INTERESTS,'options':PREFS}
    if route=='/api/preferences' and data is not None:return 200,{'preferences':update(uid,data)}
    if route=='/api/interactions' and data is not None:return 200,{'recorded':interaction(uid,data['resource_id'],data['action'])}
    if route=='/api/recommendations/feedback' and data is not None:
        feedback(uid,data['resource_id'],data['choice']);return 200,{'saved':True}
    if route=='/api/personalization/clear' and data is not None:
        clear(uid,data.get('all') is True);return 200,{'cleared':True}
    if route=='/api/collections' and data is None:
        with db.connection() as c:rows=c.execute('SELECT token,title,resources FROM shared_collections WHERE owner=?',(uid,)).fetchall()
        return 200,{'shares':[dict(token=t,title=n,resources=json.loads(r)) for t,n,r in rows]}
    if route=='/api/collections' and data is not None:
        if data.get('action')=='revoke':
            with db.connection() as c:c.execute('DELETE FROM shared_collections WHERE owner=? AND token=?',(uid,data['token']))
            return 200,{'revoked':True}
        title=data.get('title','');keys=data.get('resources',[])
        if data.get('consent') is not True or not isinstance(title,str) or not 1<=len(title.strip())<=40 or not isinstance(keys,list) or not 1<=len(keys)<=100 or not all(valid_resource(k) for k in keys):raise ValueError
        token=secrets.token_urlsafe(24)
        with db.connection() as c:c.execute('INSERT INTO shared_collections VALUES(?,?,?,?,?)',(token,uid,title.strip(),json.dumps(list(dict.fromkeys(keys))),time.time()))
        return 200,{'token':token}
    return 404,{'message':'Not found'}

def shared(token):
    with db.connection() as c:row=c.execute('SELECT title,resources FROM shared_collections WHERE token=?',(token,)).fetchone()
    if not row:return None
    return {'title':row[0],'resources':[r for key in json.loads(row[1]) if (r:=directory.get(key))]}
