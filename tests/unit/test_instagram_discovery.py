import json
import os
import unittest
from unittest.mock import patch
from backend import app, providers
from tests.integration.bridge import request

CONFIG={'INSTAGRAM_DISCOVERY_USER_ID':'123456','INSTAGRAM_FACEBOOK_ACCESS_TOKEN':'test-token'}

class InstagramDiscoveryTests(unittest.TestCase):
    def test_unconfigured_and_invalid_input_never_connect(self):
        with patch.dict(os.environ,dict.fromkeys(CONFIG,'')),patch('backend.providers._meta_connection') as conn:
            self.assertEqual(providers.instagram_discovery_caption('ABC1234','creator')['status'],'not_configured')
            for name in ['bad){media','a'*31,'@creator','']:
                with self.assertRaises(ValueError):
                    providers.instagram_discovery_caption('ABC1234',name)
            conn.assert_not_called()

    @patch('backend.providers._meta_connection')
    def test_matches_only_requested_permalink_and_bounds_pagination(self,conn):
        response=conn.return_value.getresponse.return_value
        response.status=200
        response.read.side_effect=[
            json.dumps({'business_discovery':{'media':{'data':[
                {'permalink':'https://instagram.com/p/OTHER12/','caption':'Other'}],
                'paging':{'cursors':{'after':'cursor_1'}}}}}).encode(),
            json.dumps({'business_discovery':{'media':{'data':[
                {'permalink':'https://www.instagram.com/reel/ABC1234/','caption':'Try Figma'}]}}}).encode()]
        with patch.dict(os.environ,CONFIG):
            self.assertEqual(providers.instagram_discovery_caption('ABC1234','creator'),
                             {'status':'available','caption':'Try Figma'})
        self.assertEqual(conn.call_args.args[0],'graph.facebook.com')
        path=conn.return_value.request.call_args.args[1]
        self.assertIn('after%28cursor_1%29',path)
        self.assertNotIn('test-token',path)

    @patch('backend.providers._meta_connection')
    def test_failure_and_hostile_cursor_do_not_follow_urls(self,conn):
        response=conn.return_value.getresponse.return_value
        response.status=200
        response.read.return_value=json.dumps({'business_discovery':{'media':{
            'data':[{'permalink':'https://instagram.com.evil.org/p/ABC1234/','caption':'Fake'}],
            'paging':{'cursors':{'after':'x){evil'},'next':'https://evil.example/'}}}}).encode()
        with patch.dict(os.environ,CONFIG):
            self.assertEqual(providers.instagram_discovery_caption('ABC1234','creator')['status'],'not_found')
            response.status=403
            self.assertEqual(providers.instagram_discovery_caption('ABC1234','creator')['status'],'unavailable')
        self.assertEqual(conn.call_count,2)

    def test_request_rejects_invalid_username(self):
        code,_=request('POST','/api/analyze/url',json.dumps({
            'url':'https://instagram.com/p/ABC1234/','instagram_username':'bad){media'
        }).encode(),{'Content-Type':'application/json','X-Visitor':'a'*32})
        self.assertEqual(code,400)
