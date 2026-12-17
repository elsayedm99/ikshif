#!/usr/bin/env bash
# Start the local model as an OpenAI-compatible server on 127.0.0.1:8081.
# It listens only on the box itself; staff devices talk to Ikshif, never to the model directly.
set -euo pipefail
cd "$(dirname "$0")/.."

MODEL="${IKSHIF_MODEL_FILE:-models/current.llamafile}"
PORT="${IKSHIF_MODEL_PORT:-8081}"
CTX="${IKSHIF_MODEL_CTX:-4096}"
THREADS="${IKSHIF_MODEL_THREADS:-$(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)}"

if [[ ! -x "$MODEL" ]]; then
  echo "No model at $MODEL. Run ./scripts/get-model.sh first." >&2
  exit 1
fi

echo "Starting $MODEL on 127.0.0.1:$PORT (context $CTX, $THREADS threads)"
# llamafile's --server mode runs the llama.cpp server. If your llamafile version
# rejects a flag, run "$MODEL --help" and adjust; Ikshif only needs the
# OpenAI-compatible /v1/chat/completions endpoint.
exec "$MODEL" --server --host 127.0.0.1 --port "$PORT" -c "$CTX" -t "$THREADS"
