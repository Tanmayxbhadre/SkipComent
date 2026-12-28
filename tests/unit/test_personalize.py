import tempfile,unittest,time
from pathlib import Path
from backend import db,personalize as p,account
from tests.integration.bridge import request

class Personalization(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.old=db.FILE
        db.FILE=Path(self.tmp.name)/'test.sqlite';db.setup()
    def tearDown(self):
        db.FILE=self.old;self.tmp.cleanup()
    def test_consent_and_isolation(self):
        self.assertFalse(p.interaction('alice','figma.com','save'))
        p.update('alice',{'consent':True,'interests':['Python']})
        self.assertTrue(p.interaction('alice','figma.com','save'))
        p.interaction('alice','figma.com','save')
        with db.connection() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM interactions').fetchone()[0],1)
        self.assertEqual(p.prefs('bob')['interests'],[])
        p.update('alice',{'consent':False})
        with db.connection() as c:self.assertEqual(c.execute('SELECT count(*) FROM interactions').fetchone()[0],0)
    def test_rank_hide_undo(self):
        p.update('alice',{'interests':['UI/UX Design']})
        rows=p.recommend('alice',{'limit':['12']})['resources']
        self.assertTrue(any('Matches your interest' in w for r in rows for w in r['reasons']))
        p.feedback('alice','figma.com','hide')
        self.assertNotIn('figma.com',[r['id'] for r in p.recommend('alice',{'limit':['48']})['resources']])
        p.feedback('alice','figma.com','undo')
        self.assertIn('figma.com',[r['id'] for r in p.recommend('alice',{'limit':['48']})['resources']])
        p.update('alice',{'enabled':False})
        self.assertFalse(p.recommend('alice',{})['enabled'])
    def test_invalid_and_search(self):
        with self.assertRaises(ValueError):p.update('alice',{'interests':['health condition']})
        with self.assertRaises(ValueError):p.feedback('alice','bad','hide')
        self.assertEqual(p.search_params('Free AI tools for making PPT')['pricing'],['Has free tier'])
        self.assertEqual(p.search_params('Multiplayer games in Web')['platform'],['Web'])
    def test_http_guests(self):
        import json
        code,body=request('GET','/api/preferences')
        self.assertEqual(code,401)
        code,body=request('GET','/api/recommendations')
        self.assertTrue(json.loads(body)['guest'])
        code,body=request('GET','/api/search?q=Python')
        self.assertEqual(code,200);self.assertGreater(json.loads(body)['total'],0)
    def test_authenticated_http_and_sharing(self):
        import json, secrets
        sid=secrets.token_urlsafe(32)
        with account.LOCK:account.SESSIONS[sid]={'uid':'test-account','token':'mock','expires':time.time()+60}
        headers={'Cookie':'skip_session='+sid,'Content-Type':'application/json','X-Visitor':'a'*32}
        try:
            code,body=request('POST','/api/preferences',json.dumps({'interests':['Python'],'consent':True}).encode(),headers)
            self.assertEqual(code,200)
            code,body=request('GET','/api/recommendations?limit=3',headers=headers)
            self.assertEqual(code,200);self.assertEqual(len(json.loads(body)['resources']),3)
            code,body=request('POST','/api/collections',json.dumps({'title':'Design','resources':['figma.com'],'consent':True}).encode(),headers)
            self.assertEqual(code,200);token=json.loads(body)['token']
            code,body=request('GET','/api/shared/'+token)
            self.assertEqual(code,200);self.assertEqual(json.loads(body)['title'],'Design')
            request('POST','/api/collections',json.dumps({'action':'revoke','token':token}).encode(),headers)
            self.assertEqual(request('GET','/api/shared/'+token)[0],404)
        finally:
            with account.LOCK:account.SESSIONS.pop(sid,None)
