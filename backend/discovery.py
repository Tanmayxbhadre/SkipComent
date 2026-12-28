"""Bounded official-source ingestion. No discovered destination is fetched."""
import datetime, hashlib, http.client, json, os, re, secrets, ssl, time
from urllib.parse import quote,urlsplit,urlencode
from . import db
MAX_BYTES=2*1024*1024
INTERVALS={'github':10800,'hackernews':1800,'npm':21600,'pypi':43200,'huggingface':21600}
HOSTS={'api.github.com','hacker-news.firebaseio.com','registry.npmjs.org','pypi.org','huggingface.co'}

class Throttle(Exception):
    def __init__(self,seconds=1800):self.seconds=seconds

def fetch(host,path):
    if host not in HOSTS or not path.startswith('/') or path.startswith('//'):
        raise ValueError('Unknown provider')
    conn=http.client.HTTPSConnection(host,timeout=8,context=ssl.create_default_context())
    headers={'Accept':'application/json','User-Agent':'SkipComment/3.0 (limited discovery)'}
    # No paid credentials or authorization implied by a source URL.
    try:
        conn.request('GET',path,headers=headers)
        r=conn.getresponse()
        if r.status==429 or (r.status==403 and r.getheader('X-RateLimit-Remaining')=='0'):
            retry=r.getheader('Retry-After') or '1800'
            raise Throttle(min(86400,max(60,int(retry))) if retry.isdigit() else 1800)
        if r.status!=200:
            raise ValueError('Provider HTTP '+str(r.status))
        data=r.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES:
            raise ValueError('Provider payload too large')
        return json.loads(data)
    finally:conn.close()

def clean(s,n):
    return re.sub(r'[\x00-\x1f\x7f]',' ',s if isinstance(s,str) else '').strip()[:n]

def candidate(source,item,name,url,description,category,**extra):
    return dict(source=source,item=str(item),name=clean(name,120),official_url=url,description=clean(description,300),
                category=category,**extra)

def github():
    query='stars:>50 pushed:>='+str(datetime.date.today()-datetime.timedelta(days=30))
    data=fetch('api.github.com','/search/repositories?'+urlencode({'q':query,'sort':'stars','per_page':25}))
    for i,r in enumerate(data['items']):
        full=r['full_name']
        if not re.fullmatch(r'[\w.-]+/[\w.-]+',full) or r.get('private') or r.get('archived') or r.get('disabled') or r.get('fork'):
            continue
        license=(r.get('license') or {}).get('spdx_id')
        yield candidate('github',full,full,'https://github.com/'+full,r.get('description'),'GitHub Repositories',
            tags=[r.get('language') or '',*(r.get('topics') or [])],metric='stars',value=r.get('stargazers_count'),position=i+1,license=license,
            created=r.get('created_at'),updated=r.get('pushed_at'),platforms=[])

def npm():
    data=fetch('registry.npmjs.org','/-/v1/search?'+urlencode({'text':'keywords:javascript','size':25}))
    for i,entry in enumerate(data['objects']):
        r=entry['package']; name=r['name']
        if not re.fullmatch(r'(?:@[a-z0-9_.-]+/)?[a-z0-9_.-]+',name):continue
        # Registry listing establishes package identity, not the safety of its code.
        yield candidate('npm',name,name,'https://www.npmjs.com/package/'+name,r.get('description'),'Developer Tools',
                        tags=['javascript','library',*(r.get('keywords') or [])],position=i+1,platforms=[])

def pypi():
    for name in ('fastapi','pydantic','httpx','ruff','uv','numpy','pandas','polars','pytest','streamlit'):
        data=fetch('pypi.org','/pypi/'+name+'/json')['info']
        yield candidate('pypi',name,data['name'],'https://pypi.org/project/'+name+'/',data.get('summary'),'Developer Tools',tags=['python','library'],platforms=[])

def huggingface():
    data=fetch('huggingface.co','/api/models?sort=likes&direction=-1&limit=25')
    for i,r in enumerate(data):
        key=r['id']
        if not re.fullmatch(r'[\w.-]+/[\w.-]+',key) or r.get('private') or r.get('gated'):continue
        task=clean(r.get('pipeline_tag'),80)
        yield candidate('huggingface',key,key,'https://huggingface.co/'+key,'Model listing'+(' for '+task.replace('-',' ') if task else ''),'AI Tools',
                        tags=['model',task],metric='likes',value=r.get('likes'),position=i+1,platforms=[])

def hackernews():
    ids=fetch('hacker-news.firebaseio.com','/v0/topstories.json')[:15]
    for i,key in enumerate(ids):
        if type(key)!=int:continue
        r=fetch('hacker-news.firebaseio.com',f'/v0/item/{key}.json')
        if not r or r.get('type')!='story' or r.get('deleted') or r.get('dead') or not r.get('url'):continue
        yield candidate('hackernews',key,r['title'],r['url'],'','Websites',metric='points',value=r.get('score'),position=i+1,platforms=[])

ADAPTERS={x:globals()[x] for x in INTERVALS}

def validate(r):
    try:
        u=urlsplit(r['official_url']); host=u.hostname
        if u.scheme!='https' or u.username or u.password or u.port or u.query or u.fragment:return False
    except (TypeError,ValueError):return False
    patterns={'github':r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+','npm':r'(?:@[a-z0-9_.-]+/)?[a-z0-9_.-]+','pypi':r'[A-Za-z0-9_.-]+','huggingface':r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+'}
    if r['source'] not in patterns or not re.fullmatch(patterns[r['source']],r['item']):return False
    if any(x in ('.','..') for x in r['item'].split('/')):return False
    checks={'github':('github.com','/'+r['item']),'npm':('www.npmjs.com','/package/'+r['item']),
            'pypi':('pypi.org','/project/'+r['item']+'/'),'huggingface':('huggingface.co','/'+r['item'])}
    return bool(r['name'] and r['description'] and r['source'] in checks and (host,u.path)==checks[r['source']] and u.netloc==host and re.fullmatch(r'[A-Za-z0-9_.@/-]+',u.path) and '..' not in u.path)

def index(c,r):
    if c.execute('SELECT 1 FROM directory_fts WHERE id=?',(r['id'],)).fetchone():c.execute('DELETE FROM directory_fts WHERE id=?',(r['id'],))
    c.execute('INSERT INTO directory_fts VALUES(?,?,?)',(r['id'],r['name'],' '.join([r['description'],r['category'],*r.get('tags',[]),*r.get('aliases',[]),r['official_url']])))

def seed():
    with db.connection() as c:
        for source,interval in INTERVALS.items():c.execute('INSERT OR IGNORE INTO discovery_sources(id,interval_seconds) VALUES(?,?)',(source,interval))
        for key,r in db.CAT.items():
            if c.execute('SELECT 1 FROM discovery_records WHERE id=?',(key,)).fetchone():continue
            item=dict(r)
            c.execute('INSERT INTO discovery_records VALUES(?,?,?,?,?,?,?,?,?,?)',(key,r['official_url'],r['slug'],r['name'],r['category'],r['pricing'],json.dumps(item),'verified',time.time(),time.time()))
            index(c,item)

def ingest(c,r,now=None):
    now=time.time() if now is None else now
    if not validate(r):
        # HN stories aren't proof of publisher ownership.
        c.execute('INSERT OR REPLACE INTO discovery_review VALUES(?,?,?,?,?)',(r['source'],r['item'][:240],json.dumps(r)[:4000],'Publisher identity or description unconfirmed',now))
        return False
    url=r['official_url']
    existing=c.execute('SELECT id,payload FROM discovery_records WHERE url=?',(url,)).fetchone()
    key=existing[0] if existing else 'ext-'+hashlib.sha256(url.encode()).hexdigest()[:24]
    if existing and r.get('manual'):
        if c.execute('SELECT 1 FROM source_evidence WHERE source=? AND item=?',(r['source'],r['item'])).fetchone():return True
    if existing and not key.startswith('ext-'):item=json.loads(existing[1])
    else:
        tags=[clean(x,60) for x in r.get('tags',[])[:12] if isinstance(x,str) and x]
        item=dict(id=key,slug=key,name=r['name'],official_url=url,category=r['category'],description=r['description'],tags=tags,pricing=None,platforms=r.get('platforms',[]),
                  reviewed=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).date().isoformat(),verification='Publisher page reviewed' if r.get('manual') else 'Registry identity verified',origin='curated research' if r.get('manual') else 'discovered',
                  license=clean(r.get('license'),60),created=r.get('created'),updated=r.get('updated'))
        if item['license'] and item['license']!='NOASSERTION':item['tags'].append('license:'+item['license'])
        c.execute('INSERT INTO discovery_records VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,name=excluded.name,category=excluded.category,checked=excluded.checked,status=excluded.status',
                  (key,url,key,item['name'],item['category'],None,json.dumps(item),'verified',now,now))
        index(c,item)
    metric=r.get('metric');value=r.get('value')
    position=r.get('position')
    if type(position)!=int or not 1<=position<=1000:position=None
    if type(value) not in (int,float) or not 0<=value<=10**12:metric=value=None
    if r.get('manual') and c.execute('SELECT 1 FROM source_evidence WHERE source=? AND item=?',(r['source'],r['item'])).fetchone():return True
    c.execute('INSERT OR REPLACE INTO source_evidence VALUES(?,?,?,?,?,?,?,?)',(key,r['source'],r['item'],url,now,metric,value,position))
    if metric:c.execute('INSERT OR REPLACE INTO metric_days VALUES(?,?,?,?,?)',(key,r['source'],int(now//86400),metric,value))
    c.execute('INSERT OR IGNORE INTO verification_history VALUES(?,?,?,?,?)',(key,r['source'],now,'verified',url))
    return True

def refresh(source,force=False):
    now=time.time(); lease=secrets.token_hex(16)
    with db.connection() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT next_run,lease_until,failures FROM discovery_sources WHERE id=?',(source,)).fetchone()
        if not row or row[1]>now or (not force and row[0]>now):return None
        c.execute('UPDATE discovery_sources SET lease_until=?,lease_id=? WHERE id=?',(now+600,lease,source))
    accepted=reviewed=0;error=None;retry=0
    try:
        for r in ADAPTERS[source]():
            with db.connection() as c:
                if c.execute('SELECT lease_id FROM discovery_sources WHERE id=?',(source,)).fetchone()[0]!=lease:raise RuntimeError('Lease lost')
                if ingest(c,r):accepted+=1
                else:reviewed+=1
    except Exception as e:
        error=type(e).__name__;retry=e.seconds if isinstance(e,Throttle) else min(21600,60*2**min(row[2]+1,8))
    with db.connection() as c:
        c.execute('UPDATE discovery_sources SET lease_until=0,lease_id=NULL,next_run=?,failures=?,last_success=CASE WHEN ? IS NULL THEN ? ELSE last_success END,error=? WHERE id=? AND lease_id=?',
                  (time.time()+(retry or INTERVALS[source]),row[2]+1 if error else 0,error,time.time(),error,source,lease))
        c.execute('INSERT INTO sync_runs(source,started,finished,status,accepted,reviewed,error) VALUES(?,?,?,?,?,?,?)',(source,now,time.time(),'failed' if error else 'completed',accepted,reviewed,error))
    return dict(source=source,accepted=accepted,reviewed=reviewed,error=error)

def tick():
    for source in os.getenv('DISCOVERY_SOURCES','').split(','):
        if source in ADAPTERS:refresh(source)
