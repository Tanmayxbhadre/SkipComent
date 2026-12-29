import re
import json
from difflib import SequenceMatcher
from urllib.parse import urlsplit
from .db import CAT,public
from .context import expand

FAIL="We couldn't confidently identify this resource. Upload a clearer screenshot or provide additional information."
DOMAIN=re.compile(r'(?<![\w.-])(?:[a-z0-9-]+\.)+[a-z]{2,24}(?![\w-]|\.\w)')
def suspicious(raw):
    # An unreviewed domain is not automatically suspicious. Only flag deceptive
    # forms; publisher eligibility is checked separately against the catalogue.
    domains=DOMAIN.findall(raw.casefold())
    return bool(re.search(r'https?://[^/\s]*@|xn--',raw,re.I)) or any(
        any(d.startswith(key+'.') or d.startswith('www.'+key+'.') for key in CAT)
        for d in domains if d not in CAT and d.removeprefix('www.') not in CAT)

def normalize(s):
    s=re.sub(r'\s+(dot|डॉट)\s+','.',s.casefold())
    s=re.sub(r'\b(?:comment|reply|dm)\s+(?:with\s+)?[\x22\x27]?\w+[\x22\x27]?\s+(?:and|for|to|below|karo)\b',' ',s)
    s=re.sub(r'\S+@\S+|\b\d{7,}\b|https?://[^\s/]+@\S+',' ',s)
    # A repository URL identifies a repository, not GitHub itself.
    s=re.sub(r'(?:https?://)?(?:www\.)?github\.com/[^\s]+',' ',s)
    # Ignore brand names embedded in another site's URL path.
    s=re.sub(r'https?://([^/\s?#]+)[^\s]*',r' \1 ',s)
    return re.sub(r'\s+',' ',s)

def contains(text,term):
    return re.search(r'(?<![\w.-])'+re.escape(term.casefold())+r'(?!\w|[.-]\w)',text)

def references(signals):
    """Return explicit, safe-to-display HTTPS links without fetching them."""
    found={}
    for source,raw,_ in signals:
        for match in re.finditer(r'https://[^\s<>"\x27]+',raw[:12000],re.I):
            url=match.group().rstrip('.,;:!?)]}，।')
            try:
                u=urlsplit(url)
                host=u.hostname or ''
                if (len(url)>500 or u.scheme!='https' or u.username or u.password or u.port
                    or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,24}',host)
                    or host.endswith(('.local','.internal','.localhost','.test','.invalid'))
                    or any(host==d or host.endswith('.'+d) for d in ('instagram.com','youtube.com','youtu.be','facebook.com','tiktok.com'))
                    or suspicious(url)):
                    continue
                found.setdefault(url,dict(url=url,source=source))
            except ValueError:
                continue
            if len(found)>=8:return list(found.values())
    return list(found.values())

def registry_matches(signals,links):
    """Match explicit names or links against previously verified registry records."""
    from . import db
    names=set()
    for _,raw,_ in signals:
        words=re.findall(r'[a-z0-9@][a-z0-9@._/-]*',raw[:12000].lower())
        for i in range(min(len(words),160)):
            for size in range(1,min(5,len(words)-i)+1):
                name=' '.join(words[i:i+size]).strip(' .')
                if len(name)>=4:names.add(name)
    def key(url):
        u=urlsplit(url)
        return (u.hostname.removeprefix('www.'),u.path.rstrip('/'))
    link_keys={key(x['url']) for x in links}
    candidates={}
    with db.connection() as c:
        # Name lookups use a bounded batch and the verified-name index.
        terms=sorted(names)[:600]
        for i in range(0,len(terms),150):
            batch=terms[i:i+150]
            sql="SELECT payload FROM discovery_records WHERE status='verified' AND id LIKE 'ext-%' AND lower(name) IN ("+','.join('?' for _ in batch)+')'
            for (payload,) in c.execute(sql,batch):
                r=json.loads(payload);candidates[r['id']]=r
        for link in links:
            u=urlsplit(link['url'])
            host=u.hostname.removeprefix('www.')
            for variant in (host,'www.'+host):
                url='https://'+variant+u.path.rstrip('/')
                for (payload,) in c.execute("SELECT payload FROM discovery_records WHERE status='verified' AND id LIKE 'ext-%' AND url IN (?,?)",
                                           (url,url+'/')):
                    r=json.loads(payload);candidates[r['id']]=r
    hits=[];options=[]
    for r in candidates.values():
        exact=key(r['official_url']) in link_keys
        score=92 if exact else 62
        row=dict(r,confidence_score=score,confidence_label='Strong match' if exact else 'Possible match',
                 match_type='identified' if exact else 'possible',timestamp=None,
                 evidence=['Explicit link matches a verified registry listing' if exact else 'Name matches a verified registry listing'])
        (hits if exact else options).append(row)
    return hits[:8],options[:4]

def rank(signals,verified=()):
    rows=[]
    prepared=[(source,normalize(raw[:12000]),t) for source,raw,t in signals]
    for key,item in CAT.items():
        proof=[]; types=set(); moments=[]; features=set()
        for source,s,t in prepared:
            if source in ('speech','description'):
                s=re.sub(r'\b(?:not|isn.t|except|unlike|instead of)\s+(?:the )?[\w.-]+',' ',s)
            domains=DOMAIN.findall(s)
            has_domain=any(d in (key,'www.'+key) for d in domains)
            words=DOMAIN.sub(' ',s)
            hit=any(contains(words,x) for x in item['aliases'] if '.' not in x)
            # Dotted product names that aren't hostnames, e.g. Node.js
            hit=hit or any('.' in x and contains(s,x) for x in item['aliases'])
            semantic=words+' '+expand(words)
            clues={f for f in item['features'] if contains(semantic,f)}
            if source!='vision':
                features.update(clues)
            near=False
            if source in ('speech','OCR') and not hit and not has_domain and len(item['name'])>=5:
                near=any(SequenceMatcher(None,item['name'].lower(),w).ratio()>=.84 for w in re.findall('[a-z]{4,25}',words)[:150] if abs(len(w)-len(item['name']))<3)
            if not (has_domain or hit or near):
                continue
            stamp='' if t is None else f' at {int(t//60):02}:{t%60:04.1f}'
            kind='domain' if has_domain else 'similar spelling' if near else 'name'
            if source in ('vision','logo','interface','template'):
                kind='visual suggestion' if source in ('vision','logo','interface') else 'word shape'
            if source not in types or (kind=='domain' and kind not in types):
                proof.append(f'{source} · {kind} · {key if has_domain else item["name"]}'+stamp)
            if t is not None:
                moments.append(t)
            types.add(source)
            if source not in ('vision','logo','interface','template'):
                types.add(kind)
        f=len(features)
        if f:
            proof.append('Matching terms · '+', '.join(sorted(features)))
        if 'domain' in types:
            score=96
        elif 'name' in types:
            score=78 if 'speech' in types and not types.intersection({'OCR','description'}) else 83
            if key in ('linear.app','signal.org','postman.com','curl.se','git-scm.com','www.ruby-lang.org','ruby-lang.org','python.org','gamma.app','notion.com','brew.sh','jqlang.org') and not f and types=={'description','name'}:
                score=58
        elif 'template' in types:
            score=72
        elif 'similar spelling' in types or types.intersection({'vision','logo','interface'}):
            score=52
        elif f>=2 or 'video edit' in features:
            score=49+min(15,3*f)
        else:
            continue
        if types:
            score+=min(6,f*3)
        if 'speech' in types and types.intersection({'template','OCR'}):
            score+=10
        if key in verified:
            proof.append('Search returned the reviewed publisher domain')
            score+=4
        if not types.intersection({'name','domain','template'}):
            score=min(69,score)
        score=min(100,score)
        label='Strong match' if score>=90 else 'Probable match' if score>=70 else 'Possible match'
        rows.append(dict(**public(item),confidence_score=score,confidence_label=label,evidence=proof,
                         timestamp=round(min(moments),2) if moments else None))
    # A description alone should not override contrary primary media.
    if any(any(e.startswith(('OCR ','template ','speech ')) for e in row['evidence']) and row['confidence_score']>=70 for row in rows):
        for row in rows:
            if row['evidence'][0].startswith('description ') and ' · domain · ' not in row['evidence'][0]:
                row.update(confidence_score=min(row['confidence_score'],65),confidence_label='Possible match')
                row['evidence'].append('Context only, not corroborated by media')
    for row in rows:
        row['match_type']='identified' if row['confidence_score']>=70 else 'possible'
    rows.sort(key=lambda r:(-r['confidence_score'],r['name']))
    return [r for r in rows if r['confidence_score']>=70],[r for r in rows if r['confidence_score']<70][:4]

def combine(previous,hits,options):
    """Carry reviewed evidence forward without promoting repeat submissions."""
    unique={r['id']:r for r in hits+options}
    for old in previous['resources']+previous['alternatives']:
        key=old['id']
        from . import discovery
        record=CAT.get(key) or (discovery.get(key) if key.startswith('ext-') else None)
        if not record or old['official_url']!=record['official_url']:
            continue
        now=unique.get(key)
        row=dict(old if not now or old['confidence_score']>now['confidence_score'] else now)
        prior=[e if e.startswith('Earlier input · ') else 'Earlier input · '+e for e in old['evidence']]
        row['evidence']=list(dict.fromkeys((now['evidence'] if now else [])+prior))[:12]
        unique[key]=row
    ordered=sorted(unique.values(),key=lambda r:-r['confidence_score'])
    return [r for r in ordered if r['confidence_score']>=70],[r for r in ordered if r['confidence_score']<70][:4]
