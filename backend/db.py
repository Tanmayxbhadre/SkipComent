import re, csv, json, sqlite3, time
from contextlib import contextmanager
from pathlib import Path

BASE=Path('.local')
BASE.mkdir(exist_ok=True,mode=0o700)
FILE=BASE/'linklens.sqlite'
CATEGORIES='Applications|AI Tools|Developer Tools|Websites|Android Applications|iOS Applications|Games|Productivity|Design|Education|Student Resources|Open Source|GitHub Repositories|Browser Extensions|Business Tools|Entertainment|Other'.split('|')
CAT={}
with open('backend/catalog.tsv') as f:
    for name,host,category,description,aliases,features in csv.reader(f,delimiter='\t'):
        domain=host.removeprefix('www.')
        CAT[domain]=dict(id=domain,name=name,official_url='https://'+host,category=category,
                         description=description,pricing='Free and paid' if name=='Gamma' else None,
                         platforms=['Web'] if category not in ('Developer Tools','Open Source') or name=='GitHub' else ['macOS'] if name!='Visual Studio Code' else ['macOS','Linux','Windows'],
                         reviewed='2026-12-27',aliases=[name]+list(filter(None,aliases.split('|'))),features=features.split('|'))

for key,item in CAT.items():
    item.update(slug=re.sub('[^a-z0-9]+','-',item['name'].lower()).strip('-'),
                tags=item['features'],verification='Publisher reviewed',origin='curated')
    if key in ('freecodecamp.org','obsproject.com','audacityteam.org','libreoffice.org','lichess.org','pexels.com'):
        item['pricing']='Free'
    if key in ('cleanup.pictures','framer.com','descript.com','chess.com'):
        item['pricing']='Free option'
    if key in ('obsproject.com','audacityteam.org','libreoffice.org','firefox.com'):
        item['platforms']=['macOS','Windows','Linux']
    if key in ('capcut.com','signal.org','bitwarden.com','duolingo.com'):
        item['platforms']=['Android','iOS']+([] if key=='signal.org' else ['Web'])
    if key=='raycast.com':
        item['platforms']=['macOS']
    if key=='excalidraw.com':
        item['repository']='https://github.com/excalidraw/excalidraw'
SLUGS={r['slug']:k for k,r in CAT.items()}
if len(SLUGS)!=len(CAT):
    raise ValueError('Duplicate slug')

def public(item):
    return {k:v for k,v in item.items() if k not in ('features','aliases')}

@contextmanager
def connection():
    c=sqlite3.connect(FILE,timeout=8)
    c.execute('PRAGMA foreign_keys=ON')
    try:
        with c:
            yield c
    finally:
        c.close()

def setup():
    with connection() as c:
        version=c.execute('PRAGMA user_version').fetchone()[0]
        if version>5:
            raise RuntimeError('Newer database version')
        for n in range(version+1,6):
            c.executescript('BEGIN;'+Path(f'backend/{n:03}.sql').read_text()+'COMMIT;')
        c.execute("CREATE INDEX IF NOT EXISTS discovery_name_fold ON discovery_records(lower(name)) WHERE status='verified'")
        c.executemany('INSERT OR IGNORE INTO categories VALUES(?)',[(x,) for x in CATEGORIES])
        for key,r in CAT.items():
            c.execute('INSERT INTO resources VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,official_url=excluded.official_url,category=excluded.category,description=excluded.description,pricing=excluded.pricing,platforms=excluded.platforms,reviewed=excluded.reviewed',
                      (key,r['name'],r['official_url'],r['category'],r['description'],r['pricing'],json.dumps(r['platforms']),r['reviewed']))
            c.execute('INSERT INTO profiles(resource,slug,tags,verified) VALUES(?,?,?,?) ON CONFLICT(resource) DO UPDATE SET slug=excluded.slug,tags=excluded.tags,verified=excluded.verified',(key,r['slug'],json.dumps(r['tags']),r['reviewed']))
            c.execute('DELETE FROM aliases WHERE resource=?',(key,))
            c.executemany('INSERT OR IGNORE INTO aliases VALUES(?,?)',[(x.casefold(),key) for x in r['aliases']])
        for alias,key in c.execute('SELECT alias,resource FROM corrections'):
            if key in CAT and alias not in CAT[key]['aliases']:
                CAT[key]['aliases'].append(alias)
        c.execute("DELETE FROM jobs WHERE status!='completed'")
    from .discovery import seed
    seed()
    purge()

def purge():
    with connection() as c:
        now=time.time()
        c.execute('DELETE FROM interactions WHERE at<?',(now-90*86400,))
        c.execute('DELETE FROM metric_days WHERE day<?',(int(now//86400)-90,))
        c.execute('DELETE FROM sync_runs WHERE started<?',(now-90*86400,))
        c.execute('DELETE FROM verification_history WHERE checked<?',(now-90*86400,))
        c.execute('DELETE FROM discovery_review WHERE updated<?',(now-30*86400,))
        c.execute('DELETE FROM events WHERE at<?',(time.time()-62*86400,))
        c.execute('DELETE FROM jobs WHERE expires<?',(time.time(),))
        c.execute('DELETE FROM shared_results WHERE expires<?',(now,))
        c.execute('DELETE FROM sources WHERE NOT EXISTS(SELECT 1 FROM jobs WHERE source=digest)')

def stage(job,label,status='running'):
    with connection() as c:
        if not c.execute("UPDATE jobs SET stage=?,status=? WHERE id=? AND status IN ('running','queued')",(label,status,job)).rowcount:
            raise InterruptedError

def finish(job,data,shared_key=None,signature=None,associated_key=None):
    with connection() as c:
        if not c.execute("UPDATE jobs SET stage='Preparing results' WHERE id=? AND status='running'",(job,)).rowcount:
            return
        c.execute('INSERT INTO results VALUES(?,?)',(job,json.dumps(data)))
        for item in data['resources']+data['alternatives']:
            if item['id'] in CAT:
                c.executemany('INSERT INTO evidence VALUES(?,?,?)',[(job,item['id'],s) for s in item['evidence']])
        c.execute("UPDATE jobs SET stage='Finished',status='completed' WHERE id=?",(job,))
        if shared_key:
            from . import shared
            c.execute('SAVEPOINT shared_cache')
            try:
                shared.publish(c,job,shared_key,signature)
                if associated_key:
                    shared.publish(c,job,associated_key,basis='user_linked_upload')
            except (ValueError,TypeError,KeyError,sqlite3.Error):
                c.execute('ROLLBACK TO shared_cache')
            finally:
                c.execute('RELEASE shared_cache')
