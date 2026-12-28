import json
import os
import unittest
from unittest.mock import patch
from backend import providers

class UnifiedInstagramTests(unittest.TestCase):
    @patch('http.client.HTTPSConnection')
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

    @patch('http.client.HTTPSConnection')
    def test_partial_unified_config_does_not_fall_back_to_another_account(self, conn):
        with patch.dict(os.environ, {'INSTAGRAM_UNIFIED_USER_ID': '12345',
                                     'INSTAGRAM_UNIFIED_ACCESS_TOKEN': '',
                                     'INSTAGRAM_USER_ID': '67890',
                                     'INSTAGRAM_ACCESS_TOKEN': 'other-token'}):
            self.assertEqual(providers.instagram_caption('ABC1234')['status'], 'not_configured')
        conn.assert_not_called()
