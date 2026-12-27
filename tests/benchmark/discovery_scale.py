"""Synthetic scale workload, distinct from live source coverage."""
import json,resource,tempfile,time,statistics
from pathlib import Path
from backend import db,directory

def run():
    previous=db.FILE;results=[]
    try:
        with tempfile.TemporaryDirectory() as folder:
            db.FILE=Path(folder)/'scale.sqlite';db.setup()
            for n in (100,1000,10000,100000):
                with db.connection() as c:
                    start=time.perf_counter()
                    existing=c.execute("SELECT count(*) FROM discovery_records WHERE id LIKE 'synthetic-%'").fetchone()[0]
                    for i in range(existing,n):
                        key=f'synthetic-{i:06}';name=f'Synthetic widget {i:06}';url='https://example.invalid/'+key
                        r=dict(id=key,slug=key,name=name,official_url=url,description='Synthetic benchmark only',category='Developer Tools',pricing=None,tags=['widget'],platforms=[])
                        c.execute('INSERT INTO discovery_records VALUES(?,?,?,?,?,?,?,?,?,?)',(key,url,key,name,r['category'],None,json.dumps(r),'verified',time.time(),time.time()))
                        c.execute('INSERT INTO directory_fts VALUES(?,?,?)',(key,name,'synthetic benchmark widget'))
                    insert=time.perf_counter()-start
                times={}
                for label,p in [('first_page',{}),('exact',{'q':['synthetic 000001'],'sort':['relevance']}),('filter',{'category':['Developer Tools']}),('rank',{'sort':['trend']})]:
                    sample=[]
                    for _ in range(8):
                        start=time.perf_counter();directory.query(p);sample.append((time.perf_counter()-start)*1000)
                    times[label]={'median_ms':round(statistics.median(sample),2),'max_ms':round(max(sample),2)}
                results.append({'synthetic_records':n,'insert_seconds':round(insert,2),'queries':times,'db_bytes':db.FILE.stat().st_size})
    finally:db.FILE=previous
    return dict(synthetic_only=True,peak_rss_raw=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,results=results)

if __name__=='__main__':
    data=run()
    Path('research/discovery-scale-results.json').write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps(data,indent=2))
