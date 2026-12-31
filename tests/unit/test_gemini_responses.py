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
