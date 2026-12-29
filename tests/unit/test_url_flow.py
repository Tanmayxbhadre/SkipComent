import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from backend import app, db, providers, recognition
from tests.integration.bridge import request


class URLFlowTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict('os.environ', {'INSTAGRAM_USER_ID': '', 'INSTAGRAM_ACCESS_TOKEN': ''})
        env.start()
        self.addCleanup(env.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr, db, 'FILE', db.FILE)
        db.FILE = Path(tmp.name) / 'flow.sqlite'
        db.setup()
        app.REQUESTS.clear()

    def post(self, kind, value):
        code, raw = request('POST', '/api/analyze/' + kind,
                            json.dumps({kind: value}).encode(),
                            {'Content-Type': 'application/json', 'X-Visitor': 'a' * 32})
        return code, json.loads(raw)

    def result_for(self, start):
        visitor = app.hashlib.sha256(('a' * 32).encode()).hexdigest()
        for _ in range(300):
            status = app.lookup('jobs', start['job_id'], visitor)[1]
            if status['status'] == 'completed':
                return app.lookup('results', start['job_id'], visitor)[1]
            if status['status'] == 'failed':
                self.fail(status['stage'])
            time.sleep(.01)
        self.fail('Job did not complete')

    @patch('backend.providers.instagram_caption', side_effect=AssertionError('unexpected Meta call'))
    def test_link_with_caption_uses_supplied_evidence(self, caption):
        code, raw = request('POST', '/api/analyze/url', json.dumps({
            'url': 'https://www.instagram.com/reel/ABC1234/?igsh=test',
            'context': 'Try gamma.app'
        }).encode(), {'Content-Type': 'application/json', 'X-Visitor': 'a' * 32})
        self.assertEqual(code, 202)
        result = self.result_for(json.loads(raw))
        self.assertEqual(result['analysis_method'], 'user_description')
        self.assertEqual(result['source_url'], 'https://instagram.com/reel/ABC1234')
        self.assertEqual([r['id'] for r in result['resources']], ['gamma.app'])
        caption.assert_not_called()

    @patch('backend.media.extract', return_value=[('OCR', 'Figma', None)])
    def test_upload_keeps_validated_reference(self, extract):
        from urllib.parse import quote
        code, raw = request('POST', '/api/analyze/image', b'\x89PNG\r\n\x1a\n', {
            'Content-Type': 'image/png', 'X-Visitor': 'a' * 32,
            'X-Source-Url': quote('https://www.instagram.com/p/ABC1234/')
        })
        self.assertEqual(code, 202)
        result = self.result_for(json.loads(raw))
        self.assertEqual(result['source_platform'], 'instagram')
        self.assertEqual(result['source_url'], 'https://instagram.com/p/ABC1234')
        self.assertEqual(result['analysis_method'], 'user_uploaded_screenshot')
        self.assertEqual([r['id'] for r in result['resources']], ['figma.com'])

    def test_reference_rejects_unsafe_url(self):
        with self.assertRaises(ValueError):
            app.submit('text', 'Figma', source_url='https://instagram.com@127.0.0.1/p/ABC1234/')

    def test_registry_link_survives_analysis_without_catalogue_entry(self):
        from backend import discovery
        item=discovery.candidate('github','sample/unique','UniqueWidget',
                                 'https://github.com/sample/unique','A widget framework','Developer Tools')
        with db.connection() as c:self.assertTrue(discovery.ingest(c,item))
        code,start=self.post('text','Try https://github.com/sample/unique and https://example.org/tool')
        self.assertEqual(code,202)
        result=self.result_for(start)
        self.assertEqual(result['resources'][0]['name'],'UniqueWidget')
        self.assertEqual(len(result['reference_links']),2)

    @patch('backend.media.extract',return_value=[('OCR','Figma',1.0)])
    @patch('backend.providers.download_instagram_video',return_value=b'video')
    @patch('backend.providers.instagram_caption',return_value={
        'status':'available','caption':'','video_url':'https://scontent.cdninstagram.com/video.mp4'})
    def test_authorized_reel_uses_video_evidence(self,caption,download,extract):
        code,start=self.post('url','https://www.instagram.com/reel/ABC1234/')
        self.assertEqual(code,202)
        result=self.result_for(start)
        self.assertEqual(result['analysis_method'],'authorized_instagram_video')
        self.assertEqual(result['resources'][0]['id'],'figma.com')
        download.assert_called_once()

    @patch('backend.providers.download_instagram_video',side_effect=OSError())
    @patch('backend.providers.instagram_caption',return_value={
        'status':'available','caption':'Try gamma.app','video_url':'https://scontent.cdninstagram.com/video.mp4'})
    def test_authorized_video_failure_uses_caption(self,caption,download):
        code,start=self.post('url','https://www.instagram.com/reel/ABC1234/')
        self.assertEqual(code,202)
        result=self.result_for(start)
        self.assertEqual(result['analysis_method'],'authorized_instagram_caption')
        self.assertEqual(result['resources'][0]['id'],'gamma.app')

    @patch('backend.providers.download', side_effect=AssertionError('unexpected download'))
    def test_instagram_never_downloads(self, download):
        for path, kind in [('p', 'post'), ('reel', 'reel'), ('reels', 'reel')]:
            code, result = self.post('url', f'https://www.instagram.com/{path}/DhcOuINDKQM/?igsh=test')
            self.assertEqual(code, 200)
            self.assertEqual(result['source_type'], kind)
            self.assertEqual(result['metadata']['status'], 'not_configured')
            self.assertEqual(result['resources'], [])
        download.assert_not_called()

    @patch('backend.providers._meta_connection')
    def test_connected_instagram_caption(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({'data': [
            {'permalink': 'https://www.instagram.com/p/DhcOuINDKQM/', 'caption': 'Try gamma.app'}
        ]}).encode()
        with patch.dict('os.environ', {'INSTAGRAM_USER_ID': '12345', 'INSTAGRAM_ACCESS_TOKEN': 'test-token'}):
            code, result = self.post('url', 'https://www.instagram.com/p/DhcOuINDKQM/?img_index=1')
        self.assertEqual(code, 202)
        self.assertEqual(conn.call_args.args[0], 'graph.instagram.com')
        self.assertTrue(conn.return_value.request.call_args.args[1].startswith('/v27.0/12345/media?'))
        import hashlib
        visitor = hashlib.sha256(('a' * 32).encode()).hexdigest()
        for _ in range(300):
            status = app.lookup('jobs', result['job_id'], visitor)[1]
            if status['status'] == 'completed':
                break
            time.sleep(.01)
        else:
            self.fail('Job did not complete')
        final = app.lookup('results', result['job_id'], visitor)[1]
        self.assertEqual(final['analysis_method'], 'authorized_instagram_caption')
        self.assertEqual([r['id'] for r in final['resources']], ['gamma.app'])

    @patch('backend.providers._meta_connection')
    def test_instagram_pagination_and_failure(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.side_effect = [
            json.dumps({'data': [], 'paging': {'next': 'https://evil.example/', 'cursors': {'after': 'cursor'}}}).encode(),
            json.dumps({'data': [{'permalink': 'https://instagram.com/reel/ABC1234/', 'caption': 'Figma'}]}).encode()
        ]
        with patch.dict('os.environ', {'INSTAGRAM_USER_ID': '12345', 'INSTAGRAM_ACCESS_TOKEN': 'test-token'}):
            self.assertEqual(providers.instagram_caption('ABC1234')['caption'], 'Figma')
            self.assertEqual(conn.call_args.args[0], 'graph.instagram.com')
            self.assertIn('after=cursor', conn.return_value.request.call_args.args[1])
            response.status = 401
            response.read.side_effect = None
            response.read.return_value = b''
            self.assertEqual(providers.instagram_caption('ABC1234')['status'], 'unavailable')

    def test_invalid_and_spoofed_urls(self):
        for url in ['http://instagram.com/p/ABC123/', 'https://instagram.com.evil.org/p/ABC123/',
                    'https://instagram.com@evil.org/p/ABC123/', 'https://127.0.0.1/a.mp4',
                    'https://instagram.com/p/', 'https://youtube.com/shorts/bad',
                    'file:///etc/passwd', 'https://example.org/unknown']:
            self.assertEqual(self.post('url', url)[0], 400, url)

    def test_shorts_without_key(self):
        with patch.dict('os.environ', {'YOUTUBE_API_KEY': ''}):
            code, result = self.post('url', 'https://www.youtube.com/shorts/abcdefghijk?si=test')
        self.assertEqual(code, 200)
        self.assertEqual(result['source_platform'], 'youtube')
        self.assertEqual(result['metadata']['status'], 'not_configured')
        self.assertEqual(result['resources'], [])

    def test_health_exposes_analysis_protocol(self):
        code, raw = request('GET', '/api/health')
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(raw)['analysis_protocol'], app.ANALYSIS_PROTOCOL)

    @patch('http.client.HTTPSConnection')
    def test_youtube_display_metadata(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({'items': [
            {'id': 'abcdefghijk', 'snippet': {'title': 'Figma tutorial', 'channelTitle': 'Creator'}}
        ]}).encode()
        with patch.dict('os.environ', {'YOUTUBE_API_KEY': 'test-key'}):
            code, result = self.post('url', 'https://www.youtube.com/shorts/abcdefghijk')
        self.assertEqual(code, 200)
        self.assertEqual(result['metadata']['title'], 'Figma tutorial')
        self.assertEqual(result['resources'], [])  # display metadata is not identification evidence
        self.assertEqual(conn.call_args.args[0], 'youtube.googleapis.com')
        self.assertTrue(conn.return_value.request.call_args.args[1].startswith('/youtube/v3/videos?'))

    @patch('http.client.HTTPSConnection')
    def test_provider_errors_fall_back(self, conn):
        response = conn.return_value.getresponse.return_value
        with patch.dict('os.environ', {'YOUTUBE_API_KEY': 'test-key'}):
            for status, raw in [(403, b''), (200, b'not json'), (200, b'{"items":[]}'),
                                (200, b'x' * 65537)]:
                response.status, response.read.return_value = status, raw
                self.assertEqual(self.post('url', 'https://youtu.be/abcdefghijk')[1]['metadata']['status'], 'unavailable')
            conn.return_value.getresponse.side_effect = OSError()
            self.assertEqual(self.post('url', 'https://youtu.be/abcdefghijk')[1]['metadata']['status'], 'unavailable')

    def test_source_domains_are_not_publisher_warnings(self):
        self.assertFalse(recognition.suspicious('https://www.instagram.com/p/DhcOuINDKQM/'))
        self.assertFalse(recognition.suspicious('https://example.org/page'))
        self.assertTrue(recognition.suspicious('https://gamma.app.evil.org/'))
        self.assertTrue(recognition.suspicious('https://user@evil.org/'))
        self.assertFalse(recognition.rank([('description', 'https://gamma.app.evil.org/', None)])[0])

    def test_social_never_approved_as_direct_media(self):
        with patch.dict('os.environ', {'MEDIA_HOSTS': 'instagram.com, cdninstagram.com, files.example.org'}):
            self.assertFalse(providers.approved('https://instagram.com/a.mp4'))
            self.assertFalse(providers.approved('https://cdninstagram.com/a.mp4'))
            self.assertTrue(providers.approved('https://files.example.org/a.mp4'))

    def test_caption_and_unknown_results(self):
        for text, expected in [('Try gamma.app', ['gamma.app']), ('An unknown private tool', [])]:
            code, start = self.post('text', text)
            self.assertEqual(code, 202)
            for _ in range(300):
                status = app.lookup('jobs', start['job_id'], app.hashlib.sha256(('a' * 32).encode()).hexdigest())[1]
                if status['status'] == 'completed':
                    break
                time.sleep(.01)
            else:
                self.fail('Analysis did not complete')
            result = app.lookup('results', start['job_id'], app.hashlib.sha256(('a' * 32).encode()).hexdigest())[1]
            self.assertEqual([r['id'] for r in result['resources']], expected)
