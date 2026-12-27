"""Re-evaluate locally supplied previews, never download or distribute source images."""
import hashlib,json,statistics,tempfile,time,resource,os
from pathlib import Path
from backend import db,app
os.environ.update(OCR='template',BRAVE_KEY='',VISION_MODEL='')
folder=Path('tests/benchmark')
rows=[]
baseline=json.loads((folder/'real-results.json').read_text())['rows']
with tempfile.TemporaryDirectory() as tmp:
    db.FILE=Path(tmp)/'real.sqlite'
    db.setup()
    for i,item in enumerate(json.loads((folder/'screenshots.json').read_text())):
        file=Path('.local/real')/f'{i}.png'
        data=file.read_bytes()
        if hashlib.sha256(data).hexdigest()!=baseline[i]['sha256']:
            raise ValueError(f'Source preview {i} differs from baseline')
        t=time.perf_counter()
        _,start=app.submit('image',data)
        job=start['job_id']
        while app.lookup('jobs',job)[1]['status'] in ('queued','running'):
            time.sleep(.02)
        _,result=app.lookup('results',job)
        seconds=time.perf_counter()-t
        predicted=[r['official_url'] for r in result['resources']]
        top=[r['official_url'] for r in (result['resources']+result['alternatives'])[:3]]
        rows.append(dict(index=i,sha256=hashlib.sha256(data).hexdigest(),expected=item['truth'],predicted=predicted,top3=top,seconds=round(seconds,5)))
    app.POOL.shutdown()
stats=dict(exact=sum(x['expected']==x['predicted'] for x in rows),returned=sum(len(x['predicted']) for x in rows),top3=sum(x['expected'][0] in x['top3'] for x in rows),mean=statistics.mean(x['seconds'] for x in rows),p95=max(x['seconds'] for x in rows))
print(stats)
(folder/'real-results-phase2.json').write_text(json.dumps(dict(stats=stats,rows=rows),indent=2)+'\n')
