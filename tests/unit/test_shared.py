import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from backend import app, db, shared


class SharedDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old=db.FILE
        db.FILE=Path(self.tmp.name)/'shared.sqlite'
        self.addCleanup(setattr,db,'FILE',self.old)
        db.setup()

    def finish(self,job,visitor):
        for _ in range(500):
            code,result=app.lookup('results',job,visitor)
            if code==200:return result
            time.sleep(.01)
        self.fail('Analysis did not finish')

    def test_opt_in_reuses_across_visitors_and_name(self):
        _,first=app.submit('text','figma.com',visitor='alice',share=True)
        self.finish(first['job_id'],'alice')
        _,second=app.submit('text','figma.com',visitor='bob')
        self.assertTrue(second['shared_cache'])
        self.assertNotEqual(first['job_id'],second['job_id'])
        result=self.finish(second['job_id'],'bob')
        self.assertEqual(result['resources'][0]['official_url'],'https://www.figma.com')
        self.assertTrue(result['shared_cache'])
        self.assertEqual(app.lookup('results',first['job_id'],'bob')[0],404)
        _,named=app.submit('text','Figma',visitor='carol')
        self.assertTrue(named['shared_cache'])
        self.assertEqual(self.finish(named['job_id'],'carol')['resources'][0]['name'],'Figma')

    def test_no_share_and_context_never_published(self):
        _,first=app.submit('text','figma.com',visitor='alice')
        self.finish(first['job_id'],'alice')
        _,second=app.submit('text','figma.com',visitor='bob',share=True,context='private context')
        self.finish(second['job_id'],'bob')
        with db.connection() as c:
            self.assertEqual(c.execute('SELECT count(*) FROM shared_results').fetchone()[0],0)

    def test_canonical_url_and_private_evidence(self):
        _,first=app.submit('text','figma.com',visitor='alice')
        self.finish(first['job_id'],'alice')
        key=shared.request_key('url','https://youtu.be/abcdefghijk?si=tracking')
        with db.connection() as c:
            self.assertTrue(shared.publish(c,first['job_id'],key))
            row=c.execute('SELECT payload FROM shared_results').fetchone()[0]
            self.assertNotIn('figma.com ·',row)
            self.assertNotIn('description · domain',row)
        _,second=app.submit('url','https://www.youtube.com/shorts/abcdefghijk',visitor='bob')
        self.assertTrue(second['shared_cache'])
        result=self.finish(second['job_id'],'bob')
        self.assertEqual(result['source_url'],'https://www.youtube.com/watch?v=abcdefghijk')

    def test_visual_requires_ocr_and_close_image(self):
        sig=('a'*64,'0'*64,'01'*48)
        self.assertTrue(shared.similar(sig,sig))
        self.assertFalse(shared.similar(sig,('b'*64,sig[1],sig[2])))
        self.assertFalse(shared.similar(sig,(sig[0],'f'*64,sig[2])))
        self.assertFalse(shared.similar(sig,(sig[0],sig[1],'1f'*48)))
        _,first=app.submit('text','figma.com',visitor='alice')
        self.finish(first['job_id'],'alice')
        key=shared.request_key('image',b'\x89PNG\r\n\x1a\nfirst')
        with db.connection() as c:self.assertTrue(shared.publish(c,first['job_id'],key,sig))
        with patch.object(shared,'image_signature',return_value=sig):
            _,second=app.submit('image',b'\x89PNG\r\n\x1a\nsecond',visitor='bob')
        self.assertTrue(second['shared_cache'])

    def test_expired_entries_are_not_served(self):
        _,first=app.submit('text','figma.com',visitor='alice',share=True)
        self.finish(first['job_id'],'alice')
        with db.connection() as c:c.execute('UPDATE shared_results SET expires=0')
        self.assertIsNone(shared.find(shared.request_key('text','figma.com')))
        self.assertIsNone(shared.find_name('Figma'))
        db.purge()
        with db.connection() as c:self.assertEqual(c.execute('SELECT count(*) FROM shared_results').fetchone()[0],0)

    def test_linked_upload_is_labelled_and_reusable(self):
        from backend import gemini
        with patch.dict('os.environ',{'GEMINI_API_KEY':'test','BRAVE_KEY':''}), \
             patch.object(gemini,'analyse',return_value=[{'name':'Figma','evidence':'Private caption'}]), \
             patch.object(shared,'image_signature',return_value=None):
            _,first=app.submit('image',b'\x89PNG\r\n\x1a\nexample',visitor='alice',
                               source_url='https://www.instagram.com/reel/ABC1234/',share=True)
            self.finish(first['job_id'],'alice')
            _,second=app.submit('url','https://instagram.com/reel/ABC1234/',visitor='bob')
            self.assertTrue(second['shared_cache'])
            result=self.finish(second['job_id'],'bob')
            self.assertEqual(result['shared_basis'],'user_linked_upload')
            self.assertNotIn('Private caption',json.dumps(result))
            self.assertEqual(result['resources'][0]['name'],'Figma')

    def test_publisher_match_is_preserved_without_private_evidence(self):
        _,first=app.submit('text','hello',visitor='alice')
        self.finish(first['job_id'],'alice')
        with db.connection() as c:
            payload=json.loads(c.execute('SELECT payload FROM results WHERE id=?',(first['job_id'],)).fetchone()[0])
            payload['publisher_matches']=[dict(name='Example',official_url='https://example.com/?token=private',
                verification='Website name and page title match',logo_data=None)]
            c.execute('UPDATE results SET payload=? WHERE id=?',(json.dumps(payload),first['job_id']))
            self.assertTrue(shared.publish(c,first['job_id'],shared.request_key('text','example input')))
        found=shared.find(shared.request_key('text','example input'))
        self.assertEqual(found['publisher_matches'][0]['official_url'],'https://example.com/')
        self.assertNotIn('private',json.dumps(found))

    def test_instagram_cache_keys_preserve_post_identity(self):
        reel = shared.request_key('url', 'https://instagram.com/reel/AbC_123/')
        for url in ('https://www.instagram.com/reels/AbC_123/?igsh=token',
                    'https://m.instagram.com/reel/AbC_123?utm_source=copy#fragment'):
            with self.subTest(url=url):
                self.assertEqual(shared.request_key('url', url), reel)
        for path in ('p/AbC_123', 'reel/abc_123', 'reel/AbC_124'):
            with self.subTest(path=path):
                self.assertNotEqual(shared.request_key('url', 'https://instagram.com/'+path), reel)

    def test_direct_media_cache_keys_require_approved_hosts(self):
        url = 'https://media.example.com/demo.mp4'
        with patch.dict('os.environ', {'MEDIA_HOSTS': 'media.example.com,cdninstagram.com'}):
            self.assertIsNotNone(shared.request_key('url', url))
            self.assertIsNone(shared.request_key('url', 'https://other.example.com/demo.mp4'))
            self.assertIsNone(shared.request_key('url', 'https://cdninstagram.com/demo.mp4'))
        with patch.dict('os.environ', {'MEDIA_HOSTS': ''}):
            self.assertIsNone(shared.request_key('url', url))

    def test_reel_cache_hit_skips_caption_provider(self):
        url = 'https://www.instagram.com/reel/AbC1234/'
        with patch('backend.providers.instagram_caption',
                   return_value={'status': 'available', 'caption': 'Try figma.com'}) as caption:
            _, first = app.submit('url', url, visitor='alice', share=True)
            self.finish(first['job_id'], 'alice')
            _, second = app.submit('url', url+'?igsh=private', visitor='bob')
            self.assertTrue(second['shared_cache'])
            result = self.finish(second['job_id'], 'bob')
            caption.assert_called_once_with('AbC1234')
        self.assertEqual(result['source_url'], 'https://instagram.com/reel/AbC1234')
        self.assertEqual(result['estimated_api_usd'], 0)
        self.assertEqual(result['resources'][0]['id'], 'figma.com')

    def test_custom_caption_bypasses_and_preserves_shared_answer(self):
        url = 'https://instagram.com/reel/AbC1234/'
        with patch('backend.providers.instagram_caption',
                   return_value={'status': 'available', 'caption': 'Try figma.com'}):
            _, first = app.submit('url', url, visitor='alice', share=True)
            self.finish(first['job_id'], 'alice')
        _, second = app.submit('url', url, visitor='bob', context='Try gamma.app', share=True)
        result = self.finish(second['job_id'], 'bob')
        self.assertEqual([r['id'] for r in result['resources']], ['gamma.app'])
        original = shared.find(shared.request_key('url', url))
        self.assertEqual([r['id'] for r in original['resources']], ['figma.com'])

    def test_unresolved_input_is_not_published(self):
        text = 'An unnamed resource in this video'
        _, start = app.submit('text', text, visitor='alice', share=True)
        result = self.finish(start['job_id'], 'alice')
        self.assertFalse(result['resources'])
        self.assertIsNone(shared.find(shared.request_key('text', text)))
        with db.connection() as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM shared_names').fetchone()[0], 0)

    def test_changed_publisher_url_invalidates_both_indexes(self):
        _, start = app.submit('text', 'figma.com', visitor='alice', share=True)
        self.finish(start['job_id'], 'alice')
        key = shared.request_key('text', 'figma.com')
        self.assertIsNotNone(shared.find(key))
        self.assertIsNotNone(shared.find_name('Figma'))
        with patch.dict(db.CAT['figma.com'], {'official_url': 'https://new.example.com'}):
            self.assertIsNone(shared.find(key))
            self.assertIsNone(shared.find_name('Figma'))

    def test_only_identified_results_at_threshold_can_be_shared(self):
        record = dict(db.public(db.CAT['figma.com']), confidence_score=70, match_type='identified')
        for score, kind, expected in ((69, 'identified', 0), (70, 'identified', 1),
                                      (100, 'possible', 0)):
            with self.subTest(score=score, kind=kind):
                candidate = dict(record, confidence_score=score, match_type=kind)
                self.assertEqual(len(shared.safe_resources({'resources': [candidate]})), expected)

    def test_ambiguous_publisher_name_has_no_single_answer(self):
        for suffix in ('com', 'org'):
            _, start = app.submit('text', 'Example input '+suffix, visitor='alice')
            self.finish(start['job_id'], 'alice')
            match = dict(name='Example', official_url='https://example.'+suffix+'/',
                         verification='Website name and page title match')
            with db.connection() as conn:
                conn.execute('UPDATE results SET payload=? WHERE id=?',
                             (json.dumps({'publisher_matches': [match]}), start['job_id']))
                self.assertTrue(shared.publish(conn, start['job_id'], shared.request_key('text', suffix)))
            if suffix == 'com':
                self.assertIsNotNone(shared.find_name('EXAMPLE'))
        self.assertIsNone(shared.find_name('Example'))

    def test_near_duplicate_signature_boundaries(self):
        original = ('same text', '0'*64, '00'*48)
        def close(bits, colors):
            return shared.similar(original, (original[0], bits.zfill(64), colors.ljust(96, '0')))
        self.assertTrue(close('3', '02'*12))
        self.assertFalse(close('7', '00'))
        self.assertFalse(close('0', '03'))
        self.assertFalse(close('0', '02'*12+'01'))
