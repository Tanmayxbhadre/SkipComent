import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from backend import providers


class InstagramResponseTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, INSTAGRAM_UNIFIED_USER_ID='123',
                                     INSTAGRAM_UNIFIED_ACCESS_TOKEN='test-only'))
        self.connect = self.enterContext(patch.object(providers, '_meta_connection'))
        self.conn = self.connect.return_value
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.post = {'permalink': 'https://www.instagram.com/p/AbC_123/?img_index=1',
                     'caption': 'Editor shown'}

    def lookup(self, *pages):
        self.response.read.side_effect = [json.dumps(page).encode() for page in pages]
        return providers.instagram_caption('AbC_123')

    def test_skip_unrelated_entries(self):
        rows = [None, {'permalink': 5},
                {'permalink': 'https://instagram.com/reel/abc_123/', 'caption': 'Wrong post'},
                {'permalink': 'https://other.example/p/AbC_123/', 'caption': 'Wrong site'},
                self.post]
        self.assertEqual(self.lookup({'data': rows}), {'status': 'available', 'caption': 'Editor shown'})

    def test_caption_only_for_bad_video_origin(self):
        self.post.update(media_type='VIDEO', media_url='https://video.example/movie.mp4')
        self.assertEqual(self.lookup({'data': [self.post]}),
                         {'status': 'available', 'caption': 'Editor shown'})

    def test_video_without_caption(self):
        url = 'https://video.cdninstagram.com/clip.mp4?token=test'
        self.post.update(media_type='VIDEO', media_url=url, caption=None)
        self.assertEqual(self.lookup({'data': [self.post]}),
                         {'status': 'available', 'caption': '', 'video_url': url})

    def test_no_usable_caption(self):
        for caption in (' \n ', None, ['invalid']):
            with self.subTest(caption=caption):
                self.post['caption'] = caption
                self.assertEqual(self.lookup({'data': [self.post]}), {'status': 'no_caption'})

    def test_cursor_only_pagination(self):
        cursor = 'a+b&c=1'
        page = {'data': [], 'paging': {'next': 'https://other.example/', 'cursors': {'after': cursor}}}
        self.assertEqual(self.lookup(page, {'data': [self.post]})['status'], 'available')
        self.assertEqual([call.args[0] for call in self.connect.call_args_list],
                         ['graph.facebook.com', 'graph.facebook.com'])
        target = urlsplit(self.conn.request.call_args.args[1])
        self.assertFalse(target.netloc)
        self.assertEqual(target.path, '/v27.0/123/media')
        self.assertEqual(parse_qs(target.query)['after'], [cursor])

    def test_repeated_cursor(self):
        page = {'data': [], 'paging': {'next': 'next', 'cursors': {'after': 'same'}}}
        self.assertEqual(self.lookup(page, page), {'status': 'not_found'})
        self.assertEqual(self.connect.call_count, 2)
        self.assertEqual(self.conn.close.call_count, 2)

    def test_pagination_budget(self):
        pages = [{'data': [], 'paging': {'next': 'next', 'cursors': {'after': str(i)}}}
                 for i in range(3)]
        self.assertEqual(self.lookup(*pages, {'data': [self.post]}), {'status': 'not_found'})
        self.assertEqual(self.connect.call_count, 3)

    def test_invalid_media_list(self):
        for data in (None, self.post, 'unexpected'):
            with self.subTest(data=data):
                self.assertEqual(self.lookup({'data': data}), {'status': 'unavailable'})
