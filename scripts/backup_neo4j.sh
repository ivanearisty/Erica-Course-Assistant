#!/usr/bin/env bash
set -euo pipefail

OUT_DIR="${1:-backups/neo4j}"
mkdir -p "$OUT_DIR"

echo "Exporting Neo4j graph (requires cypher-shell in PATH and NEO4J_AUTH)..."
cypher-shell "CALL apoc.export.graphml.all('$OUT_DIR/graph.graphml', {})"

echo "Done. Graph exported to $OUT_DIR/graph.graphml"
