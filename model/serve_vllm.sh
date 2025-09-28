#!/usr/bin/env bash
set -euo pipefail
MODEL=${1:-"meta-llama/Meta-Llama-3.1-8B-Instruct"}
EXTRA_ARGS=${2:-""}
PORT=${PORT:-8000}
echo "Serving $MODEL on http://localhost:$PORT"
python -m vllm.entrypoints.openai.api_server \
  --model "$MODEL" \
  --dtype auto \
  --host 0.0.0.0 \
  --port $PORT \
  $EXTRA_ARGS
