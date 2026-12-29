import json
import os
import unittest
from unittest.mock import patch
from backend import providers

class UnifiedInstagramTests(unittest.TestCase):
    def test_video_cdn_validation(self):
        self.assertTrue(providers.instagram_media_url('https://scontent.cdninstagram.com/video.mp4?sig=abc'))
        for url in ['http://scontent.cdninstagram.com/video.mp4',
                    'https://cdninstagram.com.evil.org/video.mp4',
                    'https://127.0.0.1/video.mp4',
                    'https://user@scontent.cdninstagram.com/video.mp4',
                    'https://scontent.cdninstagram.com:443/video.mp4']:
            self.assertFalse(providers.instagram_media_url(url))

    @patch('backend.providers._meta_connection')
    def test_authorized_video_is_returned_only_for_matching_permalink(self,conn):
        response=conn.return_value.getresponse.return_value
        response.status=200
        response.read.return_value=json.dumps({'data':[{
            'permalink':'https://www.instagram.com/reel/ABC1234/',
            'media_type':'VIDEO','media_url':'https://scontent.cdninstagram.com/video.mp4?sig=abc'
        }]}).encode()
        with patch.dict(os.environ,{'INSTAGRAM_UNIFIED_USER_ID':'12345',
                                    'INSTAGRAM_UNIFIED_ACCESS_TOKEN':'test-token'}):
            result=providers.instagram_caption('ABC1234')
            self.assertEqual(result['status'],'available')
            self.assertIn('video_url',result)
            self.assertEqual(providers.instagram_caption('OTHER123')['status'],'not_found')
    @patch('backend.providers.proxy_bypass',return_value=False)
    @patch('backend.providers.getproxies',return_value={'https':'http://proxy.example:8080'})
    @patch('http.client.HTTPSConnection')
    def test_meta_connection_uses_connect_tunnel(self,conn,proxies,bypass):
        result=providers._meta_connection('graph.facebook.com',timeout=4)
        self.assertIs(result,conn.return_value)
        conn.assert_called_once_with('proxy.example',8080,timeout=4)
        conn.return_value.set_tunnel.assert_called_once_with('graph.facebook.com',443,headers={})

    @patch('backend.providers.proxy_bypass',return_value=True)
    @patch('backend.providers.getproxies',return_value={'https':'http://proxy.example:8080'})
    @patch('http.client.HTTPSConnection')
    def test_proxy_bypass_uses_fixed_host(self,conn,proxies,bypass):
        providers._meta_connection('graph.facebook.com',timeout=4)
        conn.assert_called_once_with('graph.facebook.com',timeout=4)
        with self.assertRaises(ValueError):
            providers._meta_connection('evil.example',timeout=4)

    @patch('backend.providers._meta_connection')
    def test_meta_block_is_reported_without_raw_error(self,conn):
        response=conn.return_value.getresponse.return_value
        response.status=400
        response.read.return_value=json.dumps({'error':{'code':200,'error_subcode':5258005,
                                                       'message':'sensitive'}}).encode()
        with patch.dict(os.environ,{'INSTAGRAM_UNIFIED_USER_ID':'12345',
                                   'INSTAGRAM_UNIFIED_ACCESS_TOKEN':'test-token'}):
            self.assertEqual(providers.instagram_caption('ABC1234'),{'status':'blocked'})

    @patch('backend.providers._meta_connection')
    def test_token_permission_and_timeout_are_distinguished(self,conn):
        response=conn.return_value.getresponse.return_value
        response.status=400
        with patch.dict(os.environ,{'INSTAGRAM_UNIFIED_USER_ID':'12345',
                                   'INSTAGRAM_UNIFIED_ACCESS_TOKEN':'test-token'}):
            for code,status in [(190,'token_invalid'),(200,'permission_required')]:
                response.read.return_value=json.dumps({'error':{'code':code}}).encode()
                self.assertEqual(providers.instagram_caption('ABC1234')['status'],status)
            conn.side_effect=TimeoutError()
            self.assertEqual(providers.instagram_caption('ABC1234')['status'],'timeout')

    @patch('backend.providers._meta_connection')
    def test_unified_token_uses_facebook_graph_and_matches_permalink(self, conn):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({'data': [
            {'permalink': 'https://www.instagram.com/p/ABC1234/', 'caption': 'Try Figma'}
        ]}).encode()
        with patch.dict(os.environ, {'INSTAGRAM_UNIFIED_USER_ID': '12345',
                                     'INSTAGRAM_UNIFIED_ACCESS_TOKEN': 'test-token'}):
            self.assertEqual(providers.instagram_caption('ABC1234'),
                             {'status': 'available', 'caption': 'Try Figma'})
        self.assertEqual(conn.call_args.args[0], 'graph.facebook.com')
        request = conn.return_value.request.call_args
        self.assertTrue(request.args[1].startswith('/v27.0/12345/media?'))
        self.assertNotIn('test-token', request.args[1])
        self.assertEqual(request.kwargs['headers']['Authorization'], 'Bearer test-token')

    @patch('backend.providers._meta_connection')
    def test_partial_unified_config_does_not_fall_back_to_another_account(self, conn):
        with patch.dict(os.environ, {'INSTAGRAM_UNIFIED_USER_ID': '12345',
                                     'INSTAGRAM_UNIFIED_ACCESS_TOKEN': '',
                                     'INSTAGRAM_USER_ID': '67890',
                                     'INSTAGRAM_ACCESS_TOKEN': 'other-token'}):
            self.assertEqual(providers.instagram_caption('ABC1234')['status'], 'not_configured')
        conn.assert_not_called()
