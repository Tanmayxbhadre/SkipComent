#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
. scripts/python.sh
exec "${PYTHON:-python3}" -m backend.app
