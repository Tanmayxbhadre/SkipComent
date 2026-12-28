#!/bin/sh
set -eu
cd "$(dirname "$0")"
. scripts/python.sh
if [ ! -f .local/templates-compact.jsonl ] && [ ! -f .local/templates.npz ] && ! command -v tesseract >/dev/null; then
    scripts/setup.sh
fi
exec scripts/run.sh
