import tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from backend import db,discovery,directory,recognition
from scripts.import_reviewed import run

class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.old=db.FILE
        db.FILE=Path(self.temp.name)/'test.sqlite';db.setup()
    def tearDown(self):
        db.FILE=self.old;self.temp.cleanup()
    def item(self,**changes):
        r=discovery.candidate('github','sample/unique','UniqueWidget','https://github.com/sample/unique','A widget framework','Developer Tools',tags=['widget'],metric='stars',value=200,position=2)
        return r|changes
    def test_ingest_and_search(self):
        with db.connection() as c:
            self.assertTrue(discovery.ingest(c,self.item()))
            self.assertTrue(discovery.ingest(c,self.item(value=300)))
        result=directory.query({'q':['UniqueWidget']})
        self.assertEqual(result['total'],1)
        r=result['resources'][0];self.assertEqual(r['source_evidence'][0]['value'],300)
        self.assertAlmostEqual(r['external_rank'],1/3,places=4)
        self.assertIsNone(r['pricing']);self.assertNotIn(r['id'],db.CAT)
        self.assertEqual(directory.get(r['slug'],True)['name'],'UniqueWidget')
    def test_reject_untrusted(self):
        with db.connection() as c:
            for url in ['https://github.com.evil.com/sample/unique','https://github.com:abc/sample/unique','https://github.com@evil.com/sample/unique','https://github.com/sample/unique?tracking=1']:
                self.assertFalse(discovery.ingest(c,self.item(official_url=url)))
            self.assertFalse(discovery.ingest(c,self.item(source='hackernews')))
            self.assertEqual(c.execute('SELECT count(*) FROM discovery_records').fetchone()[0],len(db.CAT))
            self.assertEqual(c.execute('SELECT count(*) FROM discovery_review').fetchone()[0],2)
    def test_analysis_uses_verified_registry_and_keeps_unverified_links_separate(self):
        with db.connection() as c:discovery.ingest(c,self.item())
        signals=[('description','Try https://github.com/sample/unique and https://example.org/tool',None)]
        links=recognition.references(signals)
        hits,options=recognition.registry_matches(signals,links)
        self.assertEqual([r['name'] for r in hits],['UniqueWidget'])
        self.assertEqual(len(links),2)
        self.assertFalse(options)
        self.assertFalse(recognition.references([('description','https://127.0.0.1/ https://gamma.app.evil.org/',None)]))
    def test_name_only_registry_match_remains_possible(self):
        with db.connection() as c:discovery.ingest(c,self.item())
        signals=[('description','Try UniqueWidget today',None)]
        hits,options=recognition.registry_matches(signals,[])
        self.assertFalse(hits)
        self.assertEqual(options[0]['name'],'UniqueWidget')
    def test_old_rank_and_filters(self):
        with db.connection() as c:discovery.ingest(c,self.item(),time.time()-3*86400)
        p={'source':['github'],'days':['1'],'category':['Developer Tools']}
        self.assertIsNone(directory.query(p)['resources'][0]['external_rank'])
        p['days']=['7'];self.assertGreater(directory.query(p)['resources'][0]['external_rank'],0)
        p['pricing']=['Free'];self.assertEqual(directory.query(p)['total'],0)
    def test_scheduler(self):
        def broken():raise discovery.Throttle(120)
        with patch.dict(discovery.ADAPTERS,github=broken):
            self.assertEqual(discovery.refresh('github')['error'],'Throttle')
            self.assertIsNone(discovery.refresh('github'))
        with patch.dict(discovery.ADAPTERS,github=lambda: iter([self.item()])):
            self.assertEqual(discovery.refresh('github',True)['accepted'],1)
        with db.connection() as c:
            self.assertEqual(c.execute("SELECT failures FROM discovery_sources WHERE id='github'").fetchone()[0],0)
            c.execute("UPDATE discovery_sources SET lease_until=? WHERE id='github'",(time.time()+500,))
        self.assertIsNone(discovery.refresh('github',True))
    def test_manual_no_ranks(self):
        self.assertEqual(run(),40);run()
        r=directory.query({'source':['github'],'sort':['trend'],'limit':['48']})
        self.assertEqual(r['total'],40)
        self.assertTrue(all(x['external_rank'] is None for x in r['resources']))
        self.assertTrue(all(x['origin']=='curated research' for x in r['resources']))
    def test_pagination_and_fuzzy(self):
        r=directory.query({'limit':['10'],'offset':['0']})
        s=directory.query({'limit':['10'],'offset':['10']})
        self.assertFalse(set(x['id'] for x in r['resources'])&set(x['id'] for x in s['resources']))
        self.assertGreater(directory.query({'q':['figmaa']})['total'],0)
