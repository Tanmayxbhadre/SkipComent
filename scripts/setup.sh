#!/bin/sh
set -eu
. scripts/python.sh
mkdir -p .local
swiftc -module-cache-path .local/modules backend/ocr.swift -o .local/ocr
swiftc -module-cache-path .local/modules backend/templates.swift -o .local/templates
.local/templates > .local/bank
"${PYTHON:-python3}" backend/words.py build
rm .local/bank
