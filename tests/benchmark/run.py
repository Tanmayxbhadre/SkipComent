import json,math,os,resource,statistics,tempfile,time,sys
from pathlib import Path
from backend import app,db
os.environ.update(BRAVE_KEY='',VISION_MODEL='',OCR='template',SPEECH='whisper',SPEECH_MODEL='tiny')
folder=Path('tests/benchmark')
truth=json.loads((folder/'truth.json').read_text())
samples=Path('.local/samples')
rows=[]

def analyze(kind,data,context):
    t=time.perf_counter()
    code,start=app.submit(kind,data,context)
    if 'job_id' not in start:
        return start,False,time.perf_counter()-t
    job=start['job_id']
    while True:
        status=app.lookup('jobs',job)[1]
        if status['status'] in ('failed','completed'):
            break
        time.sleep(.02)
    result=app.lookup('results',job)[1] if status['status']=='completed' else status
    return result,start['cached'],time.perf_counter()-t

def measure(kind,i,data,truth,context=''):
    result,hit,elapsed=analyze(kind,data,context)
    assert not hit
    row=dict(kind=kind,index=i,truth=truth,status=result['status'],seconds=round(elapsed,5),notes=result.get('notes',[]))
    for key in ['resources','alternatives']:
        row[key]=[r['official_url'] for r in result.get(key,[])]
    if result['status']=='completed':
        _,hit,cached=analyze(kind,data,context)
        row.update(cache_hit=hit,repeat_seconds=round(cached,5))
    rows.append(row)
    if kind!='url':
        print(kind,i,row['status'],row['resources'],row['seconds'],flush=True)

def metrics(group):
    completed=[r for r in group if r['status']=='completed']
    times=[r['seconds'] for r in group]
    summary=dict(n=len(group),completed=len(completed),mean=round(statistics.mean(times),5),p95=sorted(times)[math.ceil(.95*len(times))-1])
    if group[0]['kind']=='url':
        return summary
    positives=[r for r in group if r['truth']]
    negatives=[r for r in group if not r['truth']]
    multi=[r for r in group if len(r['truth'])>1]
    def correct(items):
        return sum(len(set(r['resources'])&set(r['truth'])) for r in items)
    def returned(items):
        return sum(len(r['resources']) for r in items)
    summary.update(exact=[sum(set(r['resources'])==set(r['truth']) for r in positives),len(positives)],
                   correct_links=[correct(group),returned(group)],
                   top3_any=[sum(bool(set((r['resources']+r['alternatives'])[:3])&set(r['truth'])) for r in positives),len(positives)],
                   false_positives=[sum(bool(r['resources']) for r in negatives),len(negatives)],
                   abstentions=[sum(not r['resources'] and r in completed for r in negatives),len(negatives)],
                   multi_precision=[correct(multi),returned(multi)],multi_recall=[correct(multi),sum(len(r['truth']) for r in multi)],
                   repeats=sum(r['cache_hit'] for r in completed),cache_mean=statistics.mean(r['repeat_seconds'] for r in completed) if completed else None)
    return summary

with tempfile.TemporaryDirectory() as tmp:
    db.FILE=Path(tmp)/'bench.sqlite'
    db.setup()
    for i,r in enumerate(json.loads((folder/'routes.json').read_text())):
        measure('url',i,r['url'],None)
    for i,(_,link) in enumerate(truth['commands']):
        measure('image',i,(samples/f'{i}.png').read_bytes(),[link])
    for i,(ids,style) in enumerate(truth['videos']):
        measure('video',i,(samples/f'{i}.mp4').read_bytes(),[truth['commands'][n][1] for n in ids],'This is Canva' if style=='misleading' else '')
    for i,(text,*links) in enumerate(truth['texts']):
        measure('text',i,text,links)
    app.POOL.shutdown()
summary={k:metrics([r for r in rows if r['kind']==k]) for k in ['url','image','video','text']}
summary['combined_media']=metrics([r for r in rows if r['kind'] in ('image','video')])
summary['peak_rss_bytes_macos']=[resource.getrusage(w).ru_maxrss for w in [resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN]]
print(summary)
(folder/('results'+(sys.argv[1] if len(sys.argv)>1 else '')+'.json')).write_text(json.dumps(dict(summary=summary,rows=rows),indent=2)+'\n')
