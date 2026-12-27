"""Import publisher pages previously inspected on 2026-12-27; no popularity observations."""
import csv,datetime
from backend import db,discovery

def run():
    now=datetime.datetime(2026,12,27,tzinfo=datetime.timezone.utc).timestamp()
    count=0
    with db.connection() as c, open('research/reviewed-repositories.tsv') as f:
        for key,description,tags in csv.reader(f,delimiter='\t'):
            cat='AI Tools' if 'ai' in tags.split('|') else 'Developer Tools' if 'game development' in tags else 'GitHub Repositories'
            r=discovery.candidate('github',key,key,'https://github.com/'+key,description,cat,tags=tags.split('|'),manual=True)
            count+=discovery.ingest(c,r,now)
    return count

if __name__=='__main__':print('Reviewed listings processed:',run())
