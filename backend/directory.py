"""Indexed, paginated discovery. External popularity stays source-specific."""
import difflib,json,math,re,time
from . import db
CATEGORY={'ai':'AI Tools','development':'Developer Tools','games':'Games','apps':'Applications','websites':'Websites','open-source':'Open Source','design':'Design','education':'Education'}
def get(key,slug=False):
    with db.connection() as c:
        row=c.execute('SELECT payload FROM discovery_records WHERE '+('slug' if slug else 'id')+'=? AND status="verified"',(key,)).fetchone()
    return json.loads(row[0]) if row else None

def query(params):
    def p(key,default=''):return params.get(key,[default])[0]
    q=p('q')[:180]; category=p('category'); source=p('source'); pricing=p('pricing'); platform=p('platform'); sort=p('sort','name')
    days=int(p('days','7'));limit=max(1,min(48,int(p('limit','12'))));offset=max(0,min(100000,int(p('offset','0'))))
    if days not in (1,7,30):raise ValueError
    now=time.time(); clauses=["d.status='verified'"];args=[]
    if category:
        cats={'Developer Tools':['Developer Tools','GitHub Repositories'],'Open Source':['Open Source'],'Applications':['Applications','Android Applications','iOS Applications']}.get(category,[category])
        clauses.append('d.category IN ('+','.join('?' for _ in cats)+')');args+=cats
    if pricing=='Has free tier':clauses.append("d.pricing IN ('Free','Free option','Free and paid')")
    elif pricing:clauses.append('coalesce(d.pricing,\'Unknown\')=?');args.append(pricing)
    if platform:clauses.append("EXISTS(SELECT 1 FROM json_each(d.payload,'$.platforms') WHERE value=?)");args.append(platform)
    if source:
        if source=='curated':clauses.append("json_extract(d.payload,'$.origin')='curated'")
        else:clauses.append('EXISTS(SELECT 1 FROM source_evidence WHERE resource=d.id AND source=?)');args.append(source)
    tokens=[x for x in re.findall(r'\w+',q.lower()) if x not in {'best','for','the','tools','to','of','a','useful','trending','with','and'}][:10]
    join=''
    if tokens:
        join=' JOIN directory_fts f ON f.id=d.id '
        clauses.append('directory_fts MATCH ?');args.append(' OR '.join('"'+x+'"*' for x in tokens))
    where=' AND '.join(clauses)
    # Only currently observed ranks contribute. No comparison of raw source units.
    rank="""(SELECT max((1.0/(1+e.position))*exp(-max(0,?-e.observed)/?)) FROM source_evidence e WHERE e.resource=d.id AND e.position IS NOT NULL AND e.observed>=?)"""
    # SQLite bundled builds may lack math functions; use rational time decay.
    rank=rank.replace('exp(-max(0,?-e.observed)/?)','(1.0/(1+max(0,?-e.observed)/?))')
    rankargs=[now,days*86400,now-days*86400]
    if source and source!='curated':
        rank=rank[:-1]+' AND e.source=?)'
        rankargs.append(source)
    order={'name':'d.name COLLATE NOCASE','new':'d.first_seen DESC','relevance':'bm25(directory_fts)' if join else 'd.name COLLATE NOCASE','trend':'ext_rank DESC,d.name COLLATE NOCASE'}.get(sort,'d.name COLLATE NOCASE')
    with db.connection() as c:
        n=c.execute('SELECT count(*) FROM discovery_records d'+join+' WHERE '+where,args).fetchone()[0]
        rows=c.execute('SELECT d.payload,'+rank+' AS ext_rank FROM discovery_records d'+join+' WHERE '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',rankargs+args+[limit,offset]).fetchall()
        if not n and tokens and len(tokens)==1:
            # Bounded fuzzy fallback, never scan all 100k rows.
            pool=c.execute("SELECT payload FROM discovery_records WHERE status='verified' AND substr(lower(name),1,1)=? LIMIT 500",(tokens[0][0],)).fetchall()
            if not (category or source or pricing or platform):
                matches=[x for x in pool if difflib.SequenceMatcher(None,tokens[0],json.loads(x[0])['name'].lower()).ratio()>=.72]
                n=len(matches);rows=[(x[0],None) for x in matches[offset:offset+limit]]
        result=[]
        for payload,score in rows:
            r=json.loads(payload);r['external_rank']=score
            r['source_evidence']=[dict(source=a,url=b,observed=t,metric=m,value=v,position=pos,stale=now-t>86400) for a,b,t,m,v,pos in c.execute('SELECT source,url,observed,metric,value,position FROM source_evidence WHERE resource=? ORDER BY source',(r['id'],))]
            result.append(r)
        states=[dict(source=x,last_success=y,error=z,next_run=n) for x,y,z,n in c.execute('SELECT id,last_success,error,next_run FROM discovery_sources ORDER BY id')]
    return dict(resources=result,total=n,offset=offset,limit=limit,sources=states)
