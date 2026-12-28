from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from html import escape
import json,os,re,time
from . import db,activity,directory

STATIC={'style.css':'text/css','app.js':'text/javascript','mark.svg':'image/svg+xml','sw.js':'text/javascript','manifest.webmanifest':'application/manifest+json'}
STATIC.update({f"geist-{weight}.woff2":"font/woff2" for weight in [400,500,600,700]})
def page(path,port):
    url=urlsplit(path)
    route=url.path
    root=os.getenv('SITE_URL','http://127.0.0.1:'+str(port)).rstrip('/')
    if route=='/api/discovery':
        return 200,directory.query(parse_qs(url.query))
    if route.startswith('/api/discovered/'):
        item=directory.get(route.removeprefix('/api/discovered/'),slug=True)
        return (200,item) if item else (404,{'message':'Resource unavailable'})
    if route=='/api/directory':
        days=int(parse_qs(url.query).get('days',['7'])[0])
        if days not in (1,7,30):
            raise ValueError
        return 200,{'resources':activity.directory(days),'categories':db.CATEGORIES}
    if route[1:] in STATIC:
        return 200,Path('frontend',route[1:]).read_bytes(),STATIC[route[1:]]
    if route=='/robots.txt':
        return 200,('User-agent: *\nDisallow: /api/\nDisallow: /saved\nDisallow: /results/\nDisallow: /auth/\nSitemap: '+root+'/sitemap.xml\n').encode(),'text/plain'
    if route=='/sitemap.xml':
        paths=['/','/explore','/trending']
        with db.connection() as c:
            paths+=['/resource/'+s for s, in c.execute("SELECT slug FROM discovery_records WHERE status='verified' ORDER BY slug LIMIT 40000")]
        for slug,category in directory.CATEGORY.items():
            if directory.query({'category':[category],'limit':['1']})['total']:paths.append('/trending/'+slug)
        return 200,('<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<url><loc>'+escape(root+p)+'</loc></url>' for p in paths)+'</urlset>').encode(),'application/xml'
    public=route in ('/','/explore','/trending') or route.removeprefix('/trending/') in directory.CATEGORY and route.startswith('/trending/')
    title={'/':'SkipComment — Skip the comment. Get the link.','/explore':'Explore apps and tools · SkipComment','/trending':'Internet trends · SkipComment'}.get(route,'Private workspace · SkipComment')
    description='Find the websites, apps and tools you see in videos.'
    structured=''
    fallback=''
    if route.startswith('/resource/') and (r:=directory.get(route[10:],slug=True)):
        public=True
        title=r['name']+' · '+r['category']+' | SkipComment'
        description=r['description']
        info={'@context':'https://schema.org','@type':'WebPage','name':r['name'],'url':root+route,'description':description,'about':{'@type':'Thing','name':r['name'],'url':r['official_url']}}
        structured='<script type="application/ld+json">'+json.dumps(info).replace('<','\\u003c')+'</script>'
        fallback=f"""<h1>{escape(r['name'])}</h1><p>{escape(description)}</p><a href="{escape(r['official_url'])}">Official website</a>"""
    elif not public and route not in ('/saved','/share','/auth/callback','/for-you','/settings','/interests','/collections') and not re.fullmatch(r'/(results/[0-9a-f]{32}|shared/[A-Za-z0-9_-]{32})',route):
        return None
    if route.startswith('/trending/') and route.removeprefix('/trending/') in directory.CATEGORY:
        category=directory.CATEGORY[route.removeprefix('/trending/')]
        title=category+' trends · SkipComment'
        description='Explore '+category.lower()+' and observed source rankings.'
        records=directory.query({'category':[category],'limit':['12'],'sort':['trend']})
        public=bool(records['total'])
        fallback='<h1>'+escape(title)+'</h1><p>'+escape(description)+'</p><ul>'+''.join('<li><a href="/resource/'+escape(r['slug'])+'">'+escape(r['name'])+'</a></li>' for r in records['resources'])+'</ul>'
    if url.query:
        public=False
    meta='<title>'+escape(title)+'</title><meta name="description" content="'+escape(description)+'">'
    if public:
        meta+=f'<link rel="canonical" href="{escape(root+route)}"><meta property="og:url" content="{escape(root+route)}"><meta property="og:title" content="{escape(title)}"><meta property="og:description" content="{escape(description)}"><meta property="og:type" content="website"><meta property="og:image" content="{escape(root)}/mark.svg">'+structured
    else:
        meta+='<meta name="robots" content="noindex,nofollow">'
    html=Path('frontend/index.html').read_text().replace('<!--meta-->',meta).replace('<!--fallback-->',fallback)
    return 200,html.encode(),'text/html'

def action(path,d,user,agent):
    if path=='/api/feedback':
        return activity.report(user,d,agent)
    if path=='/api/cancel':
        with db.connection() as c:
            n=c.execute("UPDATE jobs SET status='cancelled',stage='Cancelled' WHERE id=? AND status IN ('queued','running') AND id IN (SELECT job FROM owners WHERE visitor=?)",(d['job_id'],user)).rowcount
        return (200,{'cancelled':True}) if n else (409,{'message':'Job already ended or unavailable.'})
    if path=='/api/clear':
        with db.connection() as c:
            c.execute('DELETE FROM jobs WHERE id IN (SELECT job FROM owners WHERE visitor=?)',(user,))
            c.execute('DELETE FROM events WHERE visitor=?',(user,))
        return 200,{'cleared':True}
    if path=='/api/event':
        key,kind=d['resource_id'],d['action']
        if kind=='discover':
            with db.connection() as c:
                r=c.execute('SELECT payload FROM results JOIN owners ON id=job WHERE job=? AND visitor=?',(d['result_id'],user)).fetchone()
                if not r or not any(x['id']==key for x in json.loads(r[0])['resources']):
                    raise ValueError
        elif kind not in ('search','click','save'):
            raise ValueError
        activity.track(user,key,kind,agent)
        return 200,{'ok':True}
    raise ValueError
