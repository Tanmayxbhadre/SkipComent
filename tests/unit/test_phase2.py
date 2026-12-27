import os, unittest, tempfile, time, json
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from backend import account, app, activity, db, routes, recognition
from tests.integration.bridge import request

class PhaseTwo(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        config=patch.dict(os.environ,{'SUPABASE_HOST':'','BRAVE_KEY':'','TREND_MIN':'3','VERIFY_LINKS':'0'})
        config.start()
        self.addCleanup(config.stop)
        path=patch.object(db,'FILE',Path(tmp.name)/'test.sqlite')
        path.start()
        self.addCleanup(path.stop)
        db.setup()
        app.REQUESTS.clear()
        account.SESSIONS.clear()
        self.handler=SimpleNamespace(headers={'Host':'127.0.0.1:8787'})

    def test_directory_and_metadata(self):
        db.setup()
        self.assertEqual(len(db.SLUGS),len(db.CAT))
        self.assertGreaterEqual(len(db.CAT),50)
        for slug in db.SLUGS:
            code,html,_=routes.page('/resource/'+slug,8787)
            self.assertEqual(code,200)
            self.assertIn(b'application/ld+json',html)
        self.assertNotIn(b'/results/',request('GET','/sitemap.xml')[1])
        self.assertIn(b'noindex',request('GET','/saved')[1])
        self.assertEqual(request('GET','/api/directory?days=9')[0],400)
        self.assertEqual(request('GET','/account.js')[0],404)

    def test_guest_isolation_and_deletion(self):
        def submit(user):
            return app.submit('text','figma.com gamma.app vercel.com supabase.com github.com',visitor=user)[1]['job_id']
        job=submit('a')
        self.assertEqual(job,submit('a'))
        self.assertNotEqual(job,submit('b'))
        for _ in range(200):
            if all(app.lookup('jobs',submit(u),u)[1]['status']=='completed' for u in ('a','b')):
                break
            time.sleep(.01)
        self.assertEqual(app.lookup('results',job,'b')[0],404)
        self.assertEqual(len(app.lookup('results',job,'a')[1]['resources']),5)
        with self.assertRaises(ValueError):
            activity.report('b',dict(result_id=job,resource_id='figma.com',correct=True),'browser')
        routes.action('/api/clear',{},'a','browser')
        self.assertEqual(app.lookup('results',job,'a')[0],404)

    @patch('backend.app.POOL.submit')
    def test_cancel_mocked_queue(self,worker):
        job=app.submit('text','hello',visitor='a')[1]['job_id']
        try:
            for user,code in [('b',409),('a',200)]:
                self.assertEqual(routes.action('/api/cancel',{'job_id':job},user,'browser')[0],code)
            with self.assertRaises(InterruptedError):
                db.stage(job,'resumed')
        finally:
            app.SLOTS.release()

    def test_trends(self):
        def current():
            return next(r for r in activity.directory() if r['id']=='figma.com')
        for i in range(5):
            activity.track('a','figma.com','save','Browser')
            activity.track(str(i),'figma.com','save','crawler')
        self.assertEqual(current()['saves'],1)
        self.assertEqual(current()['trend'],0)
        for user in ['b','c']:
            activity.track(user,'figma.com','save','Browser')
        self.assertGreater(current()['trend'],0)

    def test_auth_disabled(self):
        self.assertFalse(account.handle(self.handler,'status',{})[1]['enabled'])
        self.assertEqual(account.handle(self.handler,'sync',{})[0],503)
        with self.assertRaises(ValueError):
            account.validate(dict(saved={'wrong.example':''},history=[],collections=[]))

    @patch.dict(os.environ,{'SUPABASE_HOST':'example.supabase.co','SUPABASE_PUBLISHABLE_KEY':'placeholder'})
    @patch('backend.account.call')
    def test_pkce_and_session_mock(self,call):
        os.environ.update(SUPABASE_HOST='example.supabase.co',SUPABASE_PUBLISHABLE_KEY='placeholder')
        h=self.handler
        url=account.handle(h,'google',{})[1]['url']
        self.assertEqual(parse_qs(urlsplit(url).query)['code_challenge_method'],['s256'])
        h.headers['Cookie']=h.session_cookie.split(';')[0]
        call.return_value={'access_token':'mock-token','user':{'id':'owner-a'},'expires_in':300}
        account.handle(h,'callback',{'code':'test'})
        self.assertIn('HttpOnly',h.session_cookie)
        self.assertNotIn('mock-token',h.session_cookie)
        h.headers['Cookie']=h.session_cookie.split(';')[0]
        item={'saved':{'gamma.app':''},'collections':[],'history':[]}
        account.handle(h,'sync',{'library':item,'owner':'owner-b'})
        self.assertEqual(call.call_args.args[2]['owner'],'owner-a')
        account.handle(h,'logout',{})
        self.assertEqual(account.handle(h,'sync',{'library':item})[0],401)

    def test_context_only(self):
        for line in ['Ye website resume bana degi','video edit kar sakte ho','Hi website presentation banvayla madat karel','remove unwanted objects from a photo']:
            hits,options=recognition.rank([('description',line,None)])
            self.assertFalse(hits)
            self.assertTrue(options)
        self.assertFalse(recognition.rank([('description','Comment Canva and I will DM the link',None)])[0])

    def test_prior_evidence_is_private(self):
        def finish(job):
            for _ in range(200):
                code,data=app.lookup('results',job,'a')
                if code==200:
                    return data
                time.sleep(.01)
            self.fail('Timed out')
        old=app.submit('text','gamma.app',visitor='a')[1]['job_id']
        finish(old)
        self.assertEqual(app.submit('text','canva.com',visitor='b',prior=old)[0],404)
        new=app.submit('text','canva.com',visitor='a',prior=old)[1]['job_id']
        rows=finish(new)['resources']
        self.assertEqual({r['id'] for r in rows},{'gamma.app','canva.com'})
        self.assertTrue(any('Earlier input' in r['evidence'][0] for r in rows))

    def test_instagram_post_and_reel(self):
        for path,kind in [('p','post'),('reel','reel'),('reels','reel')]:
            url=f'https://www.instagram.com/{path}/DhcOuINDKQM/?igsh=example'
            code,body=request('POST','/api/analyze/url',json.dumps({'url':url}).encode(),
                              {'Content-Type':'application/json','X-Visitor':'a'*32})
            self.assertEqual(code,200)
            data=json.loads(body)
            self.assertEqual((data['status'],data['source_type'],data['video_id']),('needs_input',kind,'DhcOuINDKQM'))
            self.assertEqual(data['analysis_method'],'none')
            self.assertEqual(data['resources'],[])
        for path in ['p/','p/bad','p/ABC123/more']:
            with self.assertRaises(ValueError):
                app.submit('url','https://instagram.com/'+path)
