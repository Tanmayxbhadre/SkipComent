import hashlib,json,logging,os,re,secrets,shutil,threading,time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from . import db,media,providers,recognition,verify,routes,account,personalize

os.umask(0o077)
if Path('.env').exists() and os.getenv("LINKLENS_TEST")!="1":
    for line in Path('.env').read_text().splitlines():
        if line.strip() and not line.startswith('#') and '=' in line:
            k,v=line.split('=',1)
            os.environ.setdefault(k.strip(),v.strip())
POOL=ThreadPoolExecutor(1)
LOCK=threading.Lock()
SLOTS=threading.BoundedSemaphore(4)
BODIES=threading.BoundedSemaphore(3)
REQUESTS=[]
PORT=int(os.getenv('PORT','8787'))
FALLBACK='URL analysis unavailable. Provide an authorised screenshot, video or description.'
MIME={'image':{'image/jpeg','image/png','image/webp'},'video':{'video/mp4','video/webm','video/quicktime'}}
LOG=logging.getLogger('skipcomment')
ANALYSIS_PROTOCOL=3

def process(job,kind,platform,data,context,previous=None):
    def stage(label):
        db.stage(job,label)
    try:
        stage('Reading source')
        notes=[]
        signals=[]
        method='authorized_instagram_caption' if platform=='instagram' and kind=='text' else {'text':'user_description','url':'approved_direct_video','image':'user_uploaded_screenshot','video':'user_uploaded_video'}[kind]
        if kind=='url':
            data=providers.download(data)
        stage('Analysing video' if kind in ('url','video') else 'Reading available information')
        if kind!='text':
            signals=media.extract(data,kind!='image',stage,notes)
            if not signals and not context:
                raise ValueError
        if context:
            signals.append(('description',context,None))
        if any(recognition.suspicious(raw) for _,raw,_ in signals):
            notes.append('A potentially misleading address was omitted. Only reviewed publisher links are shown.')
        stage("Detecting websites and applications")
        hits,options=recognition.rank(signals)
        if os.getenv('BRAVE_KEY') and (options or any(r['confidence_score']<90 for r in hits)):
            stage('Searching the internet')
            try:
                with db.connection() as c:
                    c.execute("INSERT INTO usage VALUES(?,'brave',1,0.005)",(job,))
                verified=providers.search(hits+options)
                hits,options=recognition.rank(signals,verified)
                with db.connection() as c:
                    c.execute("INSERT INTO searches VALUES(?,'brave',?)",(job,len(verified)))
            except Exception:
                notes.append('Search unavailable. Used the reviewed catalogue.')
        if previous:
            hits,options=recognition.combine(previous,hits,options)
            notes.append('Includes earlier evidence from this analysis. Repeating a clue does not raise its score.')
        stage('Verifying resources')
        for r in hits+options:
            if r['official_url']!=db.CAT[r['id']]['official_url'] or urlsplit(r['official_url']).scheme!='https':
                raise ValueError
        if os.getenv('VERIFY_LINKS')=='1':
            for r in hits[:3]:
                status=verify.check(r['id'])
                r['verification']='Publisher reachable' if 200<=status<300 else 'Live destination unconfirmed'
        stage('Preparing results')
        with db.connection() as c:
            estimate=c.execute('SELECT coalesce(sum(estimated_usd),0) FROM usage WHERE job=?',(job,)).fetchone()[0]
        db.finish(job,dict(estimated_api_usd=estimate,id=job,status='completed',source_platform=platform,analysis_method=method,notes=notes,
                           resources=hits,alternatives=options,message='' if hits else recognition.FAIL))
    except InterruptedError:
        pass
    except Exception as exc:
        LOG.warning('analysis_failed kind=%s error=%s',kind,type(exc).__name__)
        try:
            db.stage(job,FALLBACK if kind=='url' else 'Unable to process input. Check format, size, duration and installed tools.','failed')
        except InterruptedError:
            pass
    finally:
        SLOTS.release()

def submit(kind,body,context='',visitor='local',prior=None,instagram_username=None):
    previous=None
    if prior:
        if kind=='url' or not re.fullmatch('[a-f0-9]{32}',prior):
            raise ValueError
        code,previous=lookup('results',prior,visitor)
        if code!=200:
            return 404,{'message':'Earlier evidence expired. Clear the input to start a new analysis.'}
    if instagram_username is not None and (not isinstance(instagram_username,str) or
            not re.fullmatch(r'[A-Za-z0-9._]{1,30}',instagram_username)):
        raise ValueError
    if not isinstance(context,str) or len(context)>3000:
        raise ValueError
    platform='upload'
    if kind=='url':
        platform,vid,body=providers.parse(body)
        if platform=='instagram':
            caption=(providers.instagram_discovery_caption(vid,instagram_username)
                     if instagram_username else providers.instagram_caption(vid))
            LOG.info('instagram_caption status=%s',caption['status'])
            if caption['status']=='available':
                kind='text'
                body=caption['caption']
                context=body
        if kind=='url' and platform!='direct':
            metadata=providers.source_metadata(platform,vid)
            source_type=('post' if urlsplit(body).path.startswith('/p/') else 'reel') if platform=='instagram' else 'video'
            LOG.info('source_metadata platform=%s type=%s status=%s',platform,source_type,metadata['status'])
            if platform=='instagram':
                metadata=caption
                reason={'not_configured':'No Instagram professional account is connected.',
                        'not_found':'This post was not found in the accessible recent media.',
                        'no_caption':'The connected post has no caption.',
                        'unavailable':'The connected Instagram account could not be reached.'}.get(caption['status'],'Instagram content is unavailable.')
                message=reason+' Paste a caption or upload a screenshot or video you can share.'
            elif metadata['status']=='available':
                message='The video title and channel are available for display. To identify a resource, paste the caption or upload a screenshot or video you can share.'
            else:
                message='The video could not be analysed from this link alone. Paste the caption or upload a screenshot or video you can share.'
            return 200,dict(status='needs_input',source_platform=platform,source_type=source_type,
                            video_id=vid,analysis_method='none',resources=[],metadata=metadata,message=message)
        if kind=='url' and not providers.approved(body):
            return 200,dict(status='needs_input',source_platform=platform,video_id=vid,analysis_method='none',message=FALLBACK,resources=[])
    if kind=='text':
        if not isinstance(body,str) or not body.strip() or len(body)>5000:
            raise ValueError
        if platform!='instagram':
            platform='text'
        context=body
    elif kind!='url':
        media.format_of(body,kind=='video')
    settings=[os.getenv(k) for k in ('OCR','OCR_LANG','VISION_MODEL','SPEECH','SPEECH_MODEL','LANGUAGE_HINT')]
    digest=hashlib.sha256(json.dumps(['phase2.2',visitor,prior,platform,kind,context,settings,bool(os.getenv('BRAVE_KEY'))]).encode()+(body if isinstance(body,bytes) else body.encode())).hexdigest()
    now=time.time()
    with LOCK,db.connection() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute("SELECT id,status FROM jobs WHERE source=? AND status IN ('queued','running','completed') AND expires>? ORDER BY created DESC LIMIT 1",(digest,now)).fetchone()
        if row:
            return 200,dict(job_id=row[0],status=row[1],cached=row[1]=='completed')
        job=secrets.token_hex(16)
        c.execute('INSERT OR IGNORE INTO sources VALUES(?,?,?)',(digest,platform,now))
        c.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?)',(job,digest,'queued','Waiting for worker',now,now+max(900,min(86400,int(os.getenv('TTL_SECONDS','3600'))))))
        c.execute('INSERT INTO owners VALUES(?,?)',(job,visitor))
        if not SLOTS.acquire(False):
            c.rollback()
            return 503,{'message':'Queue full. Try again shortly.'}
    POOL.submit(process,job,kind,platform,body,context,previous)
    return 202,dict(job_id=job,status='queued',cached=False)

def lookup(kind,key,visitor='local'):
    if kind=='resources' and key in db.CAT:
        return 200,db.public(db.CAT[key])
    with db.connection() as c:
        row=c.execute('SELECT status,stage FROM jobs JOIN owners ON id=job WHERE id=? AND expires>? AND visitor=?',(key,time.time(),visitor)).fetchone()
        if row and kind=='jobs':
            return 200,dict(status=row[0],stage=row[1],result_id=key if row[0]=='completed' else None)
        if row and kind=='results' and row[0]=='completed':
            return 200,json.loads(c.execute('SELECT payload FROM results WHERE id=?',(key,)).fetchone()[0])
    return 404,{'message':'Not found or expired.'}

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(12)

    def log_message(self,*args):
        pass

    def reply(self,status,data,mime='application/json'):
        raw=data if isinstance(data,bytes) else json.dumps(data).encode()
        self.send_response(status)
        if getattr(self,'session_cookie',None):
            self.send_header('Set-Cookie',self.session_cookie)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Permissions-Policy','camera=(), microphone=(), geolocation=()')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(raw)

    def user(self):
        token=self.headers.get('X-Visitor','')
        if not re.fullmatch('[0-9a-f]{32}',token):
            raise ValueError
        return hashlib.sha256(token.encode()).hexdigest()

    def valid(self):
        host=self.headers.get('Host')
        return host in (f'127.0.0.1:{PORT}',f'localhost:{PORT}') and self.headers.get('Origin') in (None,'http://'+host)

    def do_GET(self):
        if not self.valid():
            return self.reply(403,{})
        try:
            if self.path.split('?')[0] in ('/api/preferences','/api/recommendations','/api/search','/api/collections','/api/recommendations/feedback') or self.path.startswith('/api/recommendations/similar/'):
                return self.reply(*personalize.handle(self.path,self))
            if re.fullmatch(r'/api/shared/[A-Za-z0-9_-]{32}',self.path):
                result=personalize.shared(self.path.rsplit('/',1)[-1])
                return self.reply(200,result) if result else self.reply(404,{'message':'Collection unavailable'})
            if self.path=='/api/account/status':
                try:
                    return self.reply(*account.handle(self,'status',{}))
                except Exception:
                    return self.reply(503,{'message':'Library service unavailable.'})
            page=routes.page(self.path,PORT)
            if page:
                return self.reply(*page)
        except (TypeError,ValueError):
            return self.reply(400,{})
        if self.path=='/api/health':
            return self.reply(200,dict(status='ok',analysis_protocol=ANALYSIS_PROTOCOL,catalogue=len(db.CAT),search=bool(os.getenv('BRAVE_KEY')),ffmpeg=bool(shutil.which('ffmpeg')),instagram_discovery=providers.instagram_discovery_configured()))
        match=re.fullmatch('/api/(jobs|results|resources)/([a-z0-9.-]{1,100})',self.path)
        try:
            self.reply(*(lookup(*match.groups(),visitor=self.user() if match[1]!='resources' else None) if match else (404,{})))
        except ValueError:
            self.reply(403,{})

    def do_POST(self):
        if not BODIES.acquire(False):
            return self.reply(503,{'message':'Busy. Try again shortly.'})
        try:
            self.post()
        finally:
            BODIES.release()

    def post(self):
        try:
            if not self.valid():
                return self.reply(403,{})
            with LOCK:
                now=time.monotonic()
                REQUESTS[:]=[t for t in REQUESTS if now-t<60]
                if len(REQUESTS)>=30:
                    return self.reply(429,{'message':'Please wait a minute.'})
                REQUESTS.append(now)
            if self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:
                raise ValueError
            size=int(self.headers['Content-Length'])
            match=re.fullmatch('/api/analyze/(image|video|url|text)',self.path)
            if not match and not self.path.startswith('/api/account/') and self.path not in ('/api/feedback','/api/clear','/api/event','/api/cancel','/api/preferences','/api/interactions','/api/recommendations/feedback','/api/personalization/clear','/api/collections'):
                return self.reply(404,{})
            kind=match[1] if match else 'feedback'
            if not 0<size<=({'image':8*1024**2,'video':providers.MAX}.get(kind,24000)):
                return self.reply(413,{'message':'Empty input or size limit exceeded.'})
            if self.headers.get_content_type() not in MIME.get(kind,{'application/json'}):
                raise ValueError
            data=self.rfile.read(size)
            if len(data)!=size:
                raise ValueError
            if kind in MIME:
                from urllib.parse import unquote
                result=submit(kind,data,unquote(self.headers.get('X-Context','')),self.user(),self.headers.get('X-Prior'))
            else:
                d=json.loads(data)
                if self.path in ('/api/preferences','/api/interactions','/api/recommendations/feedback','/api/personalization/clear','/api/collections'):
                    return self.reply(*personalize.handle(self.path,self,d))
                if self.path.startswith('/api/account/'):
                    try:
                        return self.reply(*account.handle(self,self.path.split('/')[-1],d))
                    except Exception:
                        return self.reply(400,{'message':'Account request failed. Check setup or try a new code.'})
                result=routes.action(self.path,d,self.user(),self.headers.get('User-Agent','')) if kind=='feedback' else submit(kind,d[kind],visitor=self.user(),prior=self.headers.get('X-Prior'),instagram_username=d.get('instagram_username') if kind=='url' else None)
            self.reply(*result)
        except (ValueError,KeyError,TypeError,RecursionError):
            self.reply(400,{'message':'Check the input. Use an HTTPS video link or a supported file.'})
        except Exception:
            self.reply(500,{'message':'Request failed.'})

def start():
    logging.basicConfig(level=logging.INFO,format='%(levelname)s %(name)s %(message)s')
    server=ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    db.setup()
    from . import discovery
    def sync():
        while True:
            discovery.tick()
            time.sleep(60)
    if os.getenv('DISCOVERY_SOURCES'):
        threading.Thread(target=sync,daemon=True).start()
    for folder in db.BASE.glob('media-*'):
        if folder.is_dir() and not folder.is_symlink():
            shutil.rmtree(folder)
    def cleanup():
        while True:
            time.sleep(60)
            db.purge()
    threading.Thread(target=cleanup,daemon=True).start()
    print(f'SkipComment at http://127.0.0.1:{PORT}',flush=True)
    server.serve_forever()

if __name__=='__main__':
    start()
