import json
import os
import unittest
from unittest.mock import patch

from backend import providers


class YouTubeMetadataTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, YOUTUBE_API_KEY='test-only'))
        self.connect = self.enterContext(patch('http.client.HTTPSConnection'))
        self.response = self.connect.return_value.getresponse.return_value
        self.response.status = 200
        self.video_id = 'aB_s-123456'

    def metadata(self, video_id, title, channel):
        item = {'id': video_id, 'snippet': {'title': title, 'channelTitle': channel}}
        self.response.read.return_value = json.dumps({'items': [item]}).encode()
        return providers.source_metadata('youtube', self.video_id)

    def test_reject_invalid_id_before_request(self):
        for value in (None, 'short', self.video_id + '&other=1', 'a/bcdefghij'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                providers.source_metadata('youtube', value)
        self.connect.assert_not_called()

    def test_mismatched_video(self):
        self.assertEqual(self.metadata(self.video_id.lower(), 'Editor demo', 'Creator'),
                         {'status': 'unavailable'})
        self.connect.return_value.close.assert_called_once()

    def test_invalid_display_fields(self):
        for title, channel in ((None, 'Creator'), ('Demo', []), (123, 'Creator')):
            with self.subTest(title=title, channel=channel):
                self.assertEqual(self.metadata(self.video_id, title, channel), {'status': 'unavailable'})

    def test_display_limits(self):
        result = self.metadata(self.video_id, '演' * 301, 'é' * 201)
        self.assertEqual(result, {'status': 'available', 'title': '演' * 300, 'channel': 'é' * 200})
