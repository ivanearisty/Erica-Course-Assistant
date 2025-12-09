#!/usr/bin/env bash
set -uo pipefail

limit=${GRAPH_BUILD_LOOP_LIMIT:-10}
workers=${GRAPH_BUILD_LOOP_WORKERS:-30}
sleep_s=${GRAPH_BUILD_LOOP_SLEEP:-1}
max_runs=${GRAPH_BUILD_LOOP_MAX_RUNS:-0} # 0 = unlimited
max_docs=${GRAPH_BUILD_LOOP_MAX_DOCS:-0} # 0 = unlimited

run_count=0
docs_processed=0
while true; do
  if [ "${max_docs}" -gt 0 ]; then
    remaining=$((max_docs - docs_processed))
    if [ "${remaining}" -le 0 ]; then
      echo "Reached max docs (${max_docs}); stopping loop."
      break
    fi
    effective_limit=$(( remaining < limit ? remaining : limit ))
  else
    effective_limit=${limit}
  fi

  run_count=$((run_count + 1))
  python scripts/graph_construct.py --limit "${effective_limit}" --workers "${workers}"
  status=$?
  if [ ${status} -eq 1 ]; then
    echo "No more documents to process; stopping loop."
    break
  elif [ ${status} -ne 0 ]; then
    echo "graph_construct.py exited with status ${status}; stopping loop."
    break
  fi
  docs_processed=$((docs_processed + effective_limit))
  if [ "${max_runs}" -gt 0 ] && [ "${run_count}" -ge "${max_runs}" ]; then
    echo "Reached max runs (${max_runs}); stopping loop."
    break
  fi
  # Optional: sleep briefly to avoid hammering services
  sleep "${sleep_s}"
done
