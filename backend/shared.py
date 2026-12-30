"""Shared, expiring discovery results. Never store uploaded media or captions."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from . import db, media, providers

VERSION='shared-v1'
TTL=7*86400

def digest(kind,value):
    raw=value if isinstance(value,bytes) else value.encode('utf-8')
    return hashlib.sha256((VERSION+':'+kind+':').encode()+raw).hexdigest()

def normalized_name(s):
    return ' '.join(re.findall(r'\w+',s.casefold()))

def request_key(kind,body):
    if kind=='url':
        platform,_,canonical=providers.parse(body)
        if platform=='direct' and not providers.approved(canonical):return None
        return ('url',digest('url',canonical))
    if kind in ('image','video'):
        media.format_of(body,kind=='video')
        return (kind,digest(kind,body))
    if kind=='text' and isinstance(body,str) and body.strip() and len(body)<=5000:
        return ('text',digest('text',' '.join(body.split())))
    return None

def image_signature(data):
    """Require matching OCR and near-identical visual structure for fuzzy reuse."""
    if len(data)>8*1024**2:return None
    try:
        fmt=media.format_of(data,False)
        if not shutil.which('ffmpeg'):return None
        cmd=['ffmpeg','-nostdin','-v','error','-threads','1','-max_pixels','12000000',
             '-protocol_whitelist','pipe','-f',fmt,'-i','pipe:0','-vf',
             'scale=17:16:force_original_aspect_ratio=decrease,pad=17:16:(ow-iw)/2:(oh-ih)/2,format=rgb24',
             '-frames:v','1','-f','rawvideo','pipe:1']
        p=subprocess.run(cmd,input=data,capture_output=True,timeout=6,check=True)
        rgb=p.stdout
        if len(rgb)!=17*16*3:return None
        words=''
        if shutil.which('tesseract'):
            p=subprocess.run(['tesseract','stdin','stdout','-l',os.getenv('OCR_LANG','eng')],
                             input=data,capture_output=True,timeout=6,check=True)
            words=p.stdout.decode('utf-8','replace')
        elif Path('.local/ocr').is_file():
            with tempfile.TemporaryDirectory(dir='.local',prefix='media-') as folder:
                f=Path(folder)/('input.'+{'png_pipe':'png','jpeg_pipe':'jpg','webp_pipe':'webp'}[fmt])
                f.write_bytes(data)
                p=subprocess.run(['.local/ocr',str(f)],capture_output=True,timeout=6,check=True)
                words=' '.join(' '.join(json.loads(line)) for line in p.stdout.decode().splitlines())
        tokens=re.findall(r'\w+',words.casefold())
        if len(tokens)<3 or sum(map(len,tokens))<16:return None
        luma=[(77*rgb[i]+150*rgb[i+1]+29*rgb[i+2])>>8 for i in range(0,len(rgb),3)]
        if max(luma)-min(luma)<32:return None
        bits=0
        for y in range(16):
            for x in range(16):
                bits=(bits<<1)|int(luma[y*17+x]>luma[y*17+x+1])
        colors=[]
        for y in range(0,16,4):
            for x in range(0,16,4):
                for channel in range(3):
                    avg=sum(rgb[(yy*17+xx)*3+channel] for yy in range(y,y+4) for xx in range(x,x+4))//16
                    colors.append(avg//8)
        return (digest('ocr',' '.join(tokens)),f'{bits:064x}',bytes(colors).hex())
    except (OSError,ValueError,TypeError,subprocess.SubprocessError):
        return None

def similar(a,b):
    if not a or not b or a[0]!=b[0]:return False
    try:
        if (int(a[1],16)^int(b[1],16)).bit_count()>2:return False
        x,y=bytes.fromhex(a[2]),bytes.fromhex(b[2])
        return len(x)==len(y)==48 and max(abs(i-j) for i,j in zip(x,y))<=2 and sum(abs(i-j) for i,j in zip(x,y))<=24
    except (TypeError,ValueError):
        return False

def current_resource(r):
    key=r.get('id')
    if not isinstance(key,str):return None
    if key in db.CAT:return db.public(db.CAT[key])
    if key.startswith('ext-'):
        from . import directory
        return directory.get(key)
    return None

def safe_resources(payload):
    out=[]
    for r in payload.get('resources',[])[:8]:
        if not isinstance(r,dict) or r.get('match_type')!='identified' or r.get('confidence_score',0)<70:continue
        record=current_resource(r)
        if not record or record['official_url']!=r.get('official_url'):continue
        # Rebuild from the current registry. Evidence can contain private text.
        out.append(dict(record,confidence_score=r['confidence_score'],
                        confidence_label='Previously identified',match_type='identified',
                        timestamp=None,evidence=['Previously identified in a shared discovery.']))
    return out

def safe_publishers(payload):
    # Only results produced by the server's checked publisher resolver qualify.
    from . import publishers
    out=[]
    for r in payload.get('publisher_matches',[])[:8]:
        if not isinstance(r,dict) or r.get('verification')!='Website name and page title match':continue
        try:
            u=publishers.clean_url(r.get('official_url'))
            name=r.get('name','')
            if not isinstance(name,str) or not 1<=len(name)<=100:continue
            labels=u.hostname.removeprefix('www.').split('.')
            count=3 if u.hostname.endswith(('.co.in','.co.uk','.com.au','.co.jp','.com.br','.co.nz','.co.za')) else 2
            if len(labels)!=count or publishers.normal(name)!=publishers.normal(labels[0]):continue
            icon=r.get('logo_data')
            if not isinstance(icon,str) or len(icon)>90000 or not re.fullmatch(
                r'data:image/(?:png|jpeg|webp|x-icon|svg\+xml);base64,[A-Za-z0-9+/]+=*',icon):icon=None
            out.append(dict(name=name,official_url=u._replace(query='',fragment='').geturl(),logo_data=icon,verification=r['verification']))
        except (ValueError,TypeError):
            continue
    return out

def clean_payload(payload):
    if isinstance(payload,list):payload={'resources':payload}
    return dict(resources=safe_resources(payload),publisher_matches=safe_publishers(payload))

def identities(clean):
    return ([(normalized_name(r['name']),r['id']) for r in clean['resources']] +
            [(normalized_name(r['name']),'web-'+digest('publisher',r['official_url'])) for r in clean['publisher_matches']])

def publish(c,job,key,signature=None,basis="analysis"):
    if not key:return False
    row=c.execute("SELECT payload FROM results JOIN jobs USING(id) WHERE id=? AND status='completed'",(job,)).fetchone()
    if not row:return False
    payload=json.loads(row[0])
    clean=clean_payload(payload)
    if not clean['resources'] and not clean['publisher_matches']:return False
    clean['basis']=basis
    kind,cache_key=key
    now=time.time()
    sig=signature if kind=='image' and signature else (None,None,None)
    c.execute('INSERT OR REPLACE INTO shared_results VALUES(?,?,?,?,?,?,?,?)',
              (cache_key,kind,json.dumps(clean),*sig,now,now+TTL))
    c.execute('DELETE FROM shared_names WHERE cache_key=?',(cache_key,))
    for name,resource in identities(clean):
        c.execute('INSERT OR IGNORE INTO shared_names VALUES(?,?,?)',(name,resource,cache_key))
    return True

def find(key,signature=None):
    if not key:return None
    kind,cache_key=key
    now=time.time()
    with db.connection() as c:
        row=c.execute('SELECT payload FROM shared_results WHERE cache_key=? AND kind=? AND expires>?',
                      (cache_key,kind,now)).fetchone()
        if not row and kind=='image' and signature:
            rows=c.execute('SELECT payload,visual_text,visual_hash,color_hash FROM shared_results '
                           'WHERE kind=? AND visual_text=? AND expires>? ORDER BY created DESC LIMIT 64',
                           (kind,signature[0],now)).fetchall()
            row=next((r for r in rows if similar(signature,r[1:])),None)
        if not row:return None
        # Recheck the registry on every hit, so removed or changed links are not served.
        stored=json.loads(row[0])
    clean=clean_payload(stored)
    clean['basis']=stored.get('basis','analysis') if isinstance(stored,dict) else 'analysis'
    return clean if clean['resources'] or clean['publisher_matches'] else None

def find_name(text):
    name=normalized_name(text)
    if not name or len(name)>120:return None
    with db.connection() as c:
        rows=c.execute('SELECT DISTINCT n.resource,r.payload FROM shared_names n JOIN shared_results r USING(cache_key) '
                       'WHERE n.name=? AND r.expires>? LIMIT 64',(name,time.time())).fetchall()
    matches={}
    for resource,payload in rows:
        clean=clean_payload(json.loads(payload))
        for r in clean['resources']:
            if r['id']==resource:matches[resource]=dict(resources=[r],publisher_matches=[])
        for r in clean['publisher_matches']:
            if 'web-'+digest('publisher',r['official_url'])==resource:
                matches[resource]=dict(resources=[],publisher_matches=[r])
    return list(matches.values())[0] if len(matches)==1 else None

def has_images():
    with db.connection() as c:
        return bool(c.execute("SELECT 1 FROM shared_results WHERE kind='image' AND visual_text IS NOT NULL AND expires>? LIMIT 1",
                              (time.time(),)).fetchone())

def deliver(clean,visitor,platform,source_url=None):
    """Create a fresh private job for the requesting visitor, never expose another job ID."""
    import secrets
    job=secrets.token_hex(16)
    now=time.time()
    data=dict(id=job,status='completed',source_platform=platform,analysis_method='shared_discovery',
              source_url=source_url,notes=['Reused a previously identified discovery.'],
              resources=clean['resources'],alternatives=[],publisher_matches=clean['publisher_matches'],reference_links=[],
              unverified_names=[],shared_cache=True,shared_basis=clean.get('basis','analysis'),
              estimated_api_usd=0,message='')
    with db.connection() as c:
        c.execute('INSERT INTO jobs VALUES(?,NULL,?,?,?,?)',(job,'completed','Finished',now,now+3600))
        c.execute('INSERT INTO owners VALUES(?,?)',(job,visitor))
        c.execute('INSERT INTO results VALUES(?,?)',(job,json.dumps(data)))
    return 200,dict(job_id=job,status='completed',cached=True,shared_cache=True)
