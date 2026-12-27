#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/python.sh
export LINKLENS_TEST=1
export BRAVE_KEY="" VISION_MODEL="" OCR=template
"$PYTHON" -m unittest discover -v
"$PYTHON" -m tests.benchmark.generate
node tests/integration/client.mjs .local/samples/0.png .local/samples/0.mp4
