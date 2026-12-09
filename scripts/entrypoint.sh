#!/bin/sh
set -e
if [ ! -f /app/data/chroma/manifest.json ]; then
  cd /app && python scripts/index_docs.py
fi
exec "$@"