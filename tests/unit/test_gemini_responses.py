import json
import os
import unittest
from unittest.mock import patch

from backend import gemini


class GeminiResponseTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, GEMINI_API_KEY='test-only', GEMINI_PUBLISHER_SEARCH='1'))
        builder = self.enterContext(patch('urllib.request.build_opener'))
        self.open = builder.return_value.open
        self.read = self.open.return_value.__enter__.return_value.read

    def reply(self, *parts, steps=()):
        output = {'type': 'model_output', 'content': [{'type': 'text', 'text': p} for p in parts]}
        self.read.return_value = json.dumps({'steps': [*steps, output]}).encode()

    def analyse(self):
        return gemini.analyse('youtube', 'https://youtube.com/shorts/abcdefghijk')

    def test_split_response(self):
        self.reply('{"resources":[{"name":"Fig', 'ma","evidence":"editor","website_hint":"figma.com"}]}')
        self.assertEqual(self.analyse(), [
            {'name': 'Figma', 'evidence': 'editor', 'website_hint': 'figma.com'}
        ])

    def test_ignore_intermediate_steps(self):
        thought = {'type': 'thought', 'content': [
            {'type': 'text', 'text': '{"resources":[{"name":"Distractor"}]}'}
        ]}
        self.reply('{"resources":[]}', steps=[thought])
        self.assertEqual(self.analyse(), [])

    def test_skip_bad_rows(self):
        self.reply(json.dumps({'resources': [
            None, 3, {}, {'name': '   '}, {'name': ['invalid']},
            {'name': 'Example', 'evidence': 'title', 'website_hint': ['untrusted']},
        ]}))
        self.assertEqual(self.analyse(), [{'name': 'Example', 'evidence': 'title'}])

    def test_limit_resource_fields(self):
        row = {'name': 'n' * 101, 'evidence': 'e' * 301, 'website_hint': 'h' * 2049}
        self.reply(json.dumps({'resources': [row] * 9}))
        self.assertEqual(self.analyse(), [
            {'name': 'n' * 100, 'evidence': 'e' * 300, 'website_hint': 'h' * 2048}
        ] * 8)

    def test_oversized_response(self):
        self.reply('{"resources":[]}')
        limit = 1024 * 1024
        self.read.return_value = self.read.return_value.ljust(limit + 1)
        with self.assertRaisesRegex(ValueError, '^Gemini analysis unavailable$'):
            self.analyse()
        self.read.assert_called_once_with(limit + 1)

    def test_transport_error_redaction(self):
        self.open.side_effect = TimeoutError('private request details')
        with self.assertRaisesRegex(ValueError, '^Gemini analysis unavailable$') as caught:
            self.analyse()
        self.assertTrue(caught.exception.__suppress_context__)

    def test_ungrounded_publisher(self):
        self.reply('{"Example":"https://example.org/"}')
        self.assertEqual(gemini.publisher_search(['Example']), {})

    def test_grounded_publisher_scope(self):
        names = ['Alpha', 'Beta', 'Gamma', 'UnsentProduct']
        self.reply(json.dumps({'Alpha': 'https://alpha.example/', 'Beta': None,
                               'UnsentProduct': 'https://other.example/', 'Extra': 'invented'}),
                   steps=[{'type': 'google_search_result'}])
        self.assertEqual(gemini.publisher_search(names), {'Alpha': 'https://alpha.example/'})
        request = json.loads(self.open.call_args.args[0].data)
        self.assertNotIn(names[-1], request['input'])
        self.assertFalse(request['store'])
