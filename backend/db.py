import csv, json, sqlite3, time
from contextlib import contextmanager
from pathlib import Path

BASE=Path('.local')
BASE.mkdir(exist_ok=True,mode=0o700)
FILE=BASE/'linklens.sqlite'
CATEGORIES='AI Tools|Developer Tools|Websites|Android Applications|iOS Applications|Games|Productivity|Design|Education|Student Resources|Open Source|GitHub Repositories|Browser Extensions|Business Tools|Entertainment|Other'.split('|')
CAT={}
with open('backend/catalog.tsv') as f:
    for name,host,category,description,aliases,features in csv.reader(f,delimiter='\t'):
        domain=host.removeprefix('www.')
        CAT[domain]=dict(id=domain,name=name,official_url='https://'+host,category=category,
                         description=description,pricing='Free and paid' if name=='Gamma' else None,
                         platforms=['Web'] if category not in ('Developer Tools','Open Source') or name=='GitHub' else ['macOS'] if name!='Visual Studio Code' else ['macOS','Linux','Windows'],
                         reviewed='2026-12-27',aliases=[name]+list(filter(None,aliases.split('|'))),features=features.split('|'))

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
        c.executescript(Path('backend/001.sql').read_text())
        c.executemany('INSERT OR IGNORE INTO categories VALUES(?)',[(x,) for x in CATEGORIES])
        for key,r in CAT.items():
            c.execute('INSERT INTO resources VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,official_url=excluded.official_url,category=excluded.category,description=excluded.description,pricing=excluded.pricing,platforms=excluded.platforms,reviewed=excluded.reviewed',
                      (key,r['name'],r['official_url'],r['category'],r['description'],r['pricing'],json.dumps(r['platforms']),r['reviewed']))
            c.execute('DELETE FROM aliases WHERE resource=?',(key,))
            c.executemany('INSERT OR IGNORE INTO aliases VALUES(?,?)',[(x.casefold(),key) for x in r['aliases']])
        c.execute("DELETE FROM jobs WHERE status!='completed'")
    purge()

def purge():
    with connection() as c:
        c.execute('DELETE FROM jobs WHERE expires<?',(time.time(),))
        c.execute('DELETE FROM sources WHERE NOT EXISTS(SELECT 1 FROM jobs WHERE source=digest)')

def stage(job,label,status='running'):
    with connection() as c:
        c.execute('UPDATE jobs SET stage=?,status=? WHERE id=?',(label,status,job))

def finish(job,data):
    with connection() as c:
        c.execute('INSERT INTO results VALUES(?,?)',(job,json.dumps(data)))
        for item in data['resources']+data['alternatives']:
            c.executemany('INSERT INTO evidence VALUES(?,?,?)',[(job,item['id'],s) for s in item['evidence']])
        c.execute("UPDATE jobs SET stage='Finished',status='completed' WHERE id=?",(job,))
