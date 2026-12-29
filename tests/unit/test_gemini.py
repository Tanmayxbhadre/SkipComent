import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock
from backend import app, db, gemini


class GeminiTests(unittest.TestCase):
    def test_request_and_structured_response(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            'steps': [{'type':'thought'}, {'type':'model_output', 'content': [
                {'type':'text', 'text':json.dumps({'resources':[{'name':'Figma','evidence':'Editor shown'}]})}
            ]}]
        }).encode()
        with patch.dict(os.environ, {'GEMINI_API_KEY':'test-only'}), \
             patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value = response
            self.assertEqual(gemini.analyse('youtube','https://youtu.be/abcdefghijk')[0]['name'],'Figma')
            req = opener.return_value.open.call_args.args[0]
            body = json.loads(req.data)
            self.assertFalse(body['store'])
            self.assertEqual(body['input'][0]['uri'],'https://www.youtube.com/watch?v=abcdefghijk')
            self.assertNotIn('test-only',req.full_url)

    def test_rejects_instagram_and_malformed_response(self):
        with patch.dict(os.environ, {'GEMINI_API_KEY':'test-only'}), \
             patch('urllib.request.build_opener') as opener:
            with self.assertRaises(ValueError):
                gemini.analyse('youtube','https://instagram.com/p/ABC1234/')
            opener.assert_not_called()
            opener.return_value.open.return_value.__enter__.return_value.read.return_value=b'{}'
            with self.assertRaises(ValueError):
                gemini.analyse('youtube','https://youtu.be/abcdefghijk')

    def test_youtube_result_uses_reviewed_links_only(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(db,'FILE',Path(temp)/'test.sqlite'), \
             patch.dict(os.environ, {'GEMINI_API_KEY':'test-only'}), \
             patch('backend.gemini.analyse',return_value=[
                 {'name':'Figma','evidence':'Editor shown'},
                 {'name':'UnknownProduct','evidence':'Name spoken'}]):
            db.setup()
            code,start=app.submit('url','https://www.youtube.com/shorts/abcdefghijk')
            self.assertEqual(code,202)
            for _ in range(300):
                code,result=app.lookup('results',start['job_id'])
                if code==200:break
                time.sleep(.01)
            self.assertEqual(code,200)
            self.assertEqual(result['resources'][0]['official_url'],db.CAT['figma.com']['official_url'])
            self.assertEqual(result['unverified_names'],['UnknownProduct'])
            self.assertEqual(result['analysis_method'],'gemini_video')

    def test_failed_youtube_analysis_explains_fallback(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(db,'FILE',Path(temp)/'test.sqlite'), \
             patch.dict(os.environ, {'GEMINI_API_KEY':'test-only'}), \
             patch('backend.gemini.analyse',side_effect=ValueError):
            db.setup()
            code,start=app.submit('url','https://youtu.be/abcdefghijk')
            self.assertEqual(code,202)
            for _ in range(300):
                code,result=app.lookup('results',start['job_id'])
                if code==200:break
                time.sleep(.01)
            self.assertEqual(code,200)
            self.assertEqual(result['resources'],[])
            self.assertTrue(any('Gemini analysis was unavailable' in n for n in result['notes']))

    def test_upload_uses_gemini_when_configured(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(db,'FILE',Path(temp)/'test.sqlite'), \
             patch.dict(os.environ, {'GEMINI_API_KEY':'test-only'}), \
             patch('backend.gemini.analyse',return_value=[{'name':'Figma','evidence':'Editor shown'}]) as analyse:
            db.setup()
            code,start=app.submit('image',b'\x89PNG\r\n\x1a\n')
            self.assertEqual(code,202)
            for _ in range(300):
                code,result=app.lookup('results',start['job_id'])
                if code==200:break
                time.sleep(.01)
            self.assertEqual(code,200)
            self.assertEqual(result['resources'][0]['id'],'figma.com')
            analyse.assert_called_once()
