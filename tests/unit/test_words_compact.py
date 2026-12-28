import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import media, words_compact


class CompactWordsTests(unittest.TestCase):
    def test_runs_merge_only_within_gap(self):
        self.assertEqual(list(words_compact.runs([0, 1, 0, 1, 0, 0, 1], 1)),
                         [(1, 4), (6, 7)])

    def test_shape_and_matching_on_local_pgm(self):
        width, height = 40, 16
        rows = [bytes(int(3 <= x < 35 and (x < 9 or y < 5 or y > 11))
                      for x in range(width)) for y in range(height)]
        ratio, mask = words_compact.shape(rows, 3, 0, 32, 16)
        pixels = bytes(255 * value for row in rows for value in row)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.pgm'
            path.write_bytes(b'P5\n40 16\n255\n' + pixels)
            with patch.object(words_compact, 'bank', return_value=[('Example', ratio, mask)]):
                self.assertEqual(words_compact.read(path), ['Example'])

    def test_rejects_truncated_pgm(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'bad.pgm'
            path.write_bytes(b'P5\n40 16\n255\nshort')
            with self.assertRaises(ValueError):
                words_compact.read(path)
