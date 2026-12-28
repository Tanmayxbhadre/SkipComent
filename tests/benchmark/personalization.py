"""Small hand-labelled pilot. Measures ranking against explicit catalogue labels."""
import json,time,tempfile,statistics,resource
from pathlib import Path
from backend import db,personalize as p,directory

CASES=[
 ('Python',{'python'}),
 ('UI/UX Design',{'figma','canva','penpot','framer'}),
 ('Artificial Intelligence',{'gamma','chatgpt','claude','perplexity','huggingface'}),
 ('Gaming',{'lichess','chess-com','godot'}),
 ('Education',{'duolingo','freecodecamp','khan-academy'}),
 ('Open Source',{'libreoffice','audacity','obs-studio','excalidraw'})
]

def run():
    results=[];old=db.FILE
    try:
        with tempfile.TemporaryDirectory() as tmp:
            db.FILE=Path(tmp)/'benchmark.sqlite';db.setup()
            for interest,slugs in CASES:
                p.update('benchmark',{'interests':[interest]})
                start=time.perf_counter();data=p.recommend('benchmark',{'limit':['5']})
                elapsed=(time.perf_counter()-start)*1000
                known={r['slug'] for r in db.CAT.values()} & slugs
                top=[r['slug'] for r in data['resources']]
                hits=len(set(top)&known)
                results.append(dict(interest=interest,labels=sorted(known),top=top,precision_at_5=hits/5,
                    recall_at_5=hits/len(known) if known else None,latency_ms=round(elapsed,2)))
            start=time.perf_counter()
            for _ in range(20):directory.query({'q':['python'],'limit':['12']})
            search_ms=(time.perf_counter()-start)*1000/20
    finally:db.FILE=old
    return dict(note='Small manually labelled catalogue subset; not user-validated relevance.',cases=results,
      mean_precision_at_5=statistics.mean(x['precision_at_5'] for x in results),
      mean_recall_at_5=statistics.mean(x['recall_at_5'] for x in results if x['recall_at_5'] is not None),
      coverage=len({r for x in results for r in x['top']})/len(db.CAT),
      mean_latency_ms=statistics.mean(x['latency_ms'] for x in results),
      search_mean_ms=round(search_ms,2),peak_rss_raw=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
if __name__=='__main__':
    data=run();Path('research/personalization-results.json').write_text(json.dumps(data,indent=2)+'\n')
    print(json.dumps(data,indent=2))
