#!/usr/bin/env bash
set -euo pipefail

OUT_DIR="${1:-backups/mongo}"
mkdir -p "$OUT_DIR"

echo "Dumping MongoDB (requires mongodump in PATH)..."
mongodump --uri="${MONGO_URI:-mongodb://localhost:27017}" --db="${MONGO_DB:-erica}" --out="$OUT_DIR"

echo "Done. Backup at $OUT_DIR"
