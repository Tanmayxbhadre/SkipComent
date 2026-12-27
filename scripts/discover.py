"""Run bounded sync or inspect the review queue locally."""
import argparse,json
from backend import db,discovery
p=argparse.ArgumentParser()
p.add_argument('source',choices=[*discovery.ADAPTERS,'all','review','status'])
p.add_argument('--force',action='store_true')
a=p.parse_args()
# Do not call db.setup() on a running worker DB: it resets interrupted jobs.
with db.connection() as c:
    if c.execute('PRAGMA user_version').fetchone()[0]!=3:
        raise SystemExit('Start the updated app once to migrate the database.')
if a.source in ('review','status'):
    with db.connection() as c:
        print(json.dumps(c.execute('SELECT * FROM '+('discovery_review' if a.source=='review' else 'discovery_sources')+' LIMIT 100').fetchall(),indent=2))
else:
    for s in discovery.ADAPTERS if a.source=='all' else [a.source]:print(discovery.refresh(s,a.force))
