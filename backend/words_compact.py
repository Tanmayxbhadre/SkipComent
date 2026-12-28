"""Offline, conservative catalogue word matching for grayscale PGM frames."""
import base64
from functools import lru_cache
import json
from pathlib import Path
import sys

@lru_cache(maxsize=1)
def bank():
    rows = []
    with Path('.local/templates-compact.jsonl').open() as f:
        for line in f:
            item = json.loads(line)
            rows.append((item['word'], item['ratio'], int.from_bytes(base64.b64decode(item['bits']), 'little')))
    return rows

def runs(values, gap=0):
    start = last = None
    for i, value in enumerate(values):
        if not value:
            continue
        if start is None:
            start = i
        elif i-last > gap+1:
            yield start, last+1
            start = i
        last = i
    if start is not None:
        yield start, last+1

def shape(rows, left, top, width, height):
    bits = bytearray(288)
    for y in range(24):
        row = rows[top+int((y+.5)*height/24)]
        for x in range(96):
            if row[left+int((x+.5)*width/96)]:
                i = y*96+x
                bits[i//8] |= 1 << (i%8)
    return width/height, int.from_bytes(bits, 'little')

def read(path):
    with open(path, 'rb') as f:
        if f.readline() != b'P5\n':
            raise ValueError('Unsupported image')
        w, h = map(int, f.readline().split())
        if f.readline() != b'255\n' or not 0 < w*h <= 12_000_000:
            raise ValueError('Unsupported image size')
        pixels = f.read(w*h)
    if len(pixels) != w*h:
        raise ValueError('Incomplete image')
    found = set()
    templates = bank()
    for threshold in (bytes(int(i>150) for i in range(256)), bytes(int(i<105) for i in range(256))):
        data = pixels.translate(threshold)
        rows = [data[y*w:(y+1)*w] for y in range(h)]
        active = [int(1 in row) for row in rows]
        limit = 400
        for top, bottom in runs(active):
            height = bottom-top
            if not 9 <= height <= 130:
                continue
            columns = bytearray(w)
            for row in rows[top:bottom]:
                for x, value in enumerate(row):
                    if value:
                        columns[x] = 1
            for left, right in runs(columns, int(height*.34)):
                width = right-left
                if width < height or limit <= 0:
                    continue
                limit -= 1
                ratio, mask = shape(rows, left, top, width, height)
                best, name = 0, None
                for word, target_ratio, target in templates:
                    if abs(target_ratio/ratio-1) >= .1:
                        continue
                    union = (target | mask).bit_count()
                    score = (target & mask).bit_count()/union if union else 0
                    if score > best:
                        best, name = score, word
                if best >= .71 and name:
                    found.add(name)
    return sorted(found)

if __name__ == '__main__':
    for path in sys.argv[1:]:
        print(json.dumps(read(path)))
