import base64
import socket
import unittest
from unittest.mock import patch
from backend import publishers, gemini


class PublisherTests(unittest.TestCase):
    def test_rejects_unsafe_urls(self):
        for url in ('http://example.com','https://127.0.0.1','https://localhost',
                    'https://example.com:8443','https://example.com@evil.org',
                    'https://xn--example.com','https://example.local'):
            with self.subTest(url=url), self.assertRaises(ValueError):
                publishers.clean_url(url)

    def test_private_or_mixed_dns_is_rejected(self):
        for addr in ('127.0.0.1','10.0.0.1','169.254.169.254','::1','::ffff:127.0.0.1'):
            family=socket.AF_INET6 if ':' in addr else socket.AF_INET
            entries=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('8.8.8.8',443)),
                     (family,socket.SOCK_STREAM,6,'',(addr,443))]
            with self.subTest(addr=addr), patch('socket.getaddrinfo',return_value=entries), self.assertRaises(ValueError):
                publishers.public_address('example.com')

    def test_matches_only_name_and_homepage_title(self):
        page=b'<html><head><title>TryBingo | Play games</title><link rel="icon" href="/icon.png"></head></html>'
        with patch.object(publishers,'fetch',return_value=('https://trybingo.me/','text/html',page)) as fetch, \
             patch.object(publishers,'logo_data',return_value='data:image/png;base64,AAAA'), \
             patch.object(publishers,'search',return_value=[]):
            matches,missing=publishers.resolve(['TryBingo','Other'],
                hints={'TryBingo':'https://trybingo.me/','Other':'https://other.example.com/'})
        self.assertEqual(missing,['Other'])
        self.assertEqual(matches[0]['official_url'],'https://trybingo.me/')
        self.assertEqual(fetch.call_count,1)

    def test_wrong_title_and_deceptive_subdomain_do_not_match(self):
        with patch.object(publishers,'fetch',return_value=('https://example.com/','text/html',b'<title>Unrelated</title>')), \
             patch.object(publishers,'search',return_value=[]):
            matches,missing=publishers.resolve(['Example'],hints={'Example':'https://example.com/'},
                links=[{'url':'https://example.com.evil.org/'}])
        self.assertEqual(matches,[])
        self.assertEqual(missing,['Example'])

    def test_svg_rejects_scripts_and_external_references(self):
        for raw in (b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
                    b'<svg xmlns="http://www.w3.org/2000/svg"><path fill="url(https://evil.org)" d="M0 0"/></svg>',
                    b'<!DOCTYPE svg><svg/>'):
            with self.subTest(raw=raw), patch.object(publishers,'fetch',return_value=('', 'image/svg+xml',raw)):
                self.assertIsNone(publishers.logo_data('https://example.com/icon.svg','example.com'))
        raw=b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M0 0L1 1"/></svg>'
        with patch.object(publishers,'fetch',return_value=('', 'image/svg+xml',raw)):
            data=publishers.logo_data('https://example.com/icon.svg','example.com')
            self.assertTrue(data.startswith('data:image/svg+xml;base64,'))
            self.assertIn(b'path',base64.b64decode(data.split(',')[1]))

    def test_grounding_is_opt_in(self):
        with patch.dict('os.environ',{'GEMINI_API_KEY':'test','GEMINI_PUBLISHER_SEARCH':'0'}), \
             patch('urllib.request.build_opener') as opener:
            self.assertEqual(gemini.publisher_search(['Example']),{})
            opener.assert_not_called()

    def test_grounded_response_requires_search_result(self):
        from unittest.mock import MagicMock
        response=MagicMock()
        response.__enter__.return_value.read.return_value=b'{"steps":[{"type":"model_output","content":[{"type":"text","text":"{}"}]}]}'
        with patch.dict('os.environ',{'GEMINI_API_KEY':'test','GEMINI_PUBLISHER_SEARCH':'1'}), \
             patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=response
            self.assertEqual(gemini.publisher_search(['Example']),{})

    def test_analysis_returns_direct_publisher_match(self):
        import tempfile
        import time
        from pathlib import Path
        from backend import app, db
        match={'name':'UnlistedExample','official_url':'https://unlistedexample.me/',
               'logo_data':None,'verification':'Website name and page title match'}
        with tempfile.TemporaryDirectory() as temp, patch.object(db,'FILE',Path(temp)/'test.sqlite'), \
             patch.dict('os.environ',{'GEMINI_API_KEY':'test','GEMINI_PUBLISHER_SEARCH':'0','BRAVE_KEY':''}), \
             patch.object(gemini,'analyse',return_value=[{'name':'UnlistedExample','evidence':'Logo shown',
                                                        'website_hint':'https://unlistedexample.me/'}]), \
             patch.object(publishers,'resolve',return_value=([match],[])) as resolve:
            db.setup()
            code,start=app.submit('image',b'\x89PNG\r\n\x1a\n')
            self.assertEqual(code,202)
            for _ in range(300):
                code,result=app.lookup('results',start['job_id'])
                if code==200:break
                time.sleep(.01)
            self.assertEqual(code,200)
            self.assertEqual(result['publisher_matches'],[match])
            self.assertEqual(result['unverified_names'],[])
            self.assertEqual(resolve.call_args.args[2]['UnlistedExample'],'https://unlistedexample.me/')

    def test_icon_fallback_uses_final_homepage_origin(self):
        html = b'<title>Example</title><link rel="icon" href="logo.png">'
        page = ('https://www.example.com/en/', 'text/html', html)
        with patch.object(publishers, 'fetch', return_value=page), \
             patch.object(publishers, 'logo_data', side_effect=[None, 'icon']) as logo:
            matches, missing = publishers.resolve(['Example'], hints={'Example': 'https://example.com/'})
        self.assertFalse(missing)
        self.assertEqual(matches[0]['logo_data'], 'icon')
        self.assertEqual([c.args for c in logo.call_args_list],
                         [('https://www.example.com/en/logo.png', 'example.com'),
                          ('https://www.example.com/favicon.ico', 'example.com')])

    def test_duplicate_candidates_share_one_homepage_fetch(self):
        page = ('https://example.com/', 'text/html', b'<title>Different product</title>')
        with patch.object(publishers, 'fetch', return_value=page) as fetch, \
             patch.object(publishers, 'search', return_value=['https://example.com/search']):
            matches, missing = publishers.resolve(
                ['Example'], links=[{'url': 'https://example.com/docs'}],
                hints={'Example': 'https://example.com/?ref=demo'})
        self.assertEqual(matches, [])
        self.assertEqual(missing, ['Example'])
        fetch.assert_called_once_with('https://example.com/', publishers.MAX_PAGE, 'example.com')
