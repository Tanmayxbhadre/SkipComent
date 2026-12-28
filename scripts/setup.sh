#!/bin/sh
set -eu
. scripts/python.sh
mkdir -p .local
swiftc -module-cache-path .local/modules backend/ocr.swift -o .local/ocr
swiftc -O -module-cache-path .local/modules backend/templates_compact.swift -o .local/templates-compact
.local/templates-compact > .local/templates-compact.tmp
test -s .local/templates-compact.tmp
mv .local/templates-compact.tmp .local/templates-compact.jsonl
