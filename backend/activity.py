"""First-party activity, one event per visitor, resource, UTC day and action."""
import os,time,math,re
from collections import defaultdict
from . import db

WEIGHTS={'discover':4,'search':1,'save':3,'click':1,'positive':2}
REASONS={'correct','incorrect','wrong website','resource missing','broken link','suggest correction'}

def track(visitor,key,kind,agent=''):
    if key not in db.CAT or kind not in WEIGHTS:
        raise ValueError
    if not agent or re.search('bot|crawl|spider|headless',agent,re.I):
        return
    now=time.time()
    with db.connection() as c:
        c.execute('INSERT OR IGNORE INTO events VALUES(?,?,?,?,?)',(visitor,key,kind,int(now//86400),now))
        if kind=='discover':
            c.execute('UPDATE profiles SET first_discovery=coalesce(first_discovery,?) WHERE resource=?',(now,key))

def report(visitor,d,agent):
    rid,key=d['result_id'],d['resource_id']
    reason=d.get('reason')
    if reason is None and type(d.get('correct'))==bool:
        reason='correct' if d['correct'] else 'incorrect'
    note=d.get('suggestion','')
    if reason not in REASONS or key not in db.CAT or not isinstance(note,str) or len(note)>240:
        raise ValueError
    note=re.sub(r'\S+@\S+|\d{7,}|https?://\S+','[redacted]',note)
    with db.connection() as c:
        if not c.execute('SELECT 1 FROM evidence JOIN jobs ON result=id JOIN owners ON job=id WHERE result=? AND resource=? AND visitor=? AND expires>?',(rid,key,visitor,time.time())).fetchone():
            raise ValueError
        c.execute('INSERT OR REPLACE INTO reports VALUES(?,?,?,?,?,?)',(rid,key,visitor,reason,note,time.time()))
        c.execute('INSERT OR REPLACE INTO feedback VALUES(?,?,?)',(rid,key,int(reason=='correct')))
        if reason!='correct':
            c.execute("DELETE FROM events WHERE resource=? AND visitor=? AND action='positive'",(key,visitor))
    if reason=='correct':
        track(visitor,key,'positive',agent)
    return 200,{'saved':True}

def directory(days=7):
    now=time.time()
    period=days*86400
    scores=defaultdict(float)
    previous=defaultdict(float)
    visitors=defaultdict(set)
    counts=defaultdict(lambda:defaultdict(set))
    weights={k:float(os.getenv('WEIGHT_'+k.upper(),v)) for k,v in WEIGHTS.items()}
    with db.connection() as c:
        for key,action,at,user in c.execute('SELECT resource,action,at,visitor FROM events WHERE at>?',(now-62*86400,)):
            counts[key][action].add(user)
            age=now-at
            if age<period:
                scores[key]+=weights[action]*math.exp(-2*age/period)
                visitors[key].add(user)
            elif age<2*period:
                previous[key]+=weights[action]*math.exp(-2*(age-period)/period)
        first=dict(c.execute('SELECT resource,first_discovery FROM profiles'))
    rows=[]
    for k,r in db.CAT.items():
        growth=max(0,scores[k]-previous[k])
        trend=round(scores[k]+.25*growth,3) if len(visitors[k])>=max(2,int(os.getenv('TREND_MIN','3'))) else 0
        rows.append(dict(**db.public(r),trend=trend,discovered=first.get(k),saves=len(counts[k]['save']),clicks=len(counts[k]['click']),discoveries=len(counts[k]['discover'])))
    return rows
