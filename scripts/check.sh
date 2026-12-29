#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/python.sh
export LINKLENS_TEST=1
export GEMINI_API_KEY=""
export INSTAGRAM_USER_ID="" INSTAGRAM_ACCESS_TOKEN=""
export INSTAGRAM_UNIFIED_USER_ID="" INSTAGRAM_UNIFIED_ACCESS_TOKEN=""
export INSTAGRAM_DISCOVERY_USER_ID="" INSTAGRAM_FACEBOOK_ACCESS_TOKEN=""
export BRAVE_KEY="" YOUTUBE_API_KEY="" VISION_MODEL="" OCR=template
"$PYTHON" -m unittest discover -v
"$PYTHON" -m tests.benchmark.generate
node tests/integration/client.mjs .local/samples/0.png .local/samples/0.mp4
