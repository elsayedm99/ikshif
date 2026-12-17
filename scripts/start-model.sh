#!/usr/bin/env bash
# Start the local model as an OpenAI-compatible server on 127.0.0.1:8081.
# It listens only on the box itself; staff devices talk to Ikshif, never to the model directly.
set -euo pipefail
cd "$(dirname "$0")/.."

PORT="${IKSHIF_MODEL_PORT:-8081}"
CTX="${IKSHIF_MODEL_CTX:-4096}"
THREADS="${IKSHIF_MODEL_THREADS:-$(nproc 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)}"
MODEL="${IKSHIF_MODEL_FILE:-}"
if [[ -z "$MODEL" ]]; then
  if [[ -e models/current.llamafile ]]; then MODEL=models/current.llamafile
  elif [[ -e models/current.gguf ]]; then MODEL=models/current.gguf
  else echo "No model found. Run ./scripts/get-model.sh first." >&2; exit 1
  fi
fi

echo "Starting $MODEL on 127.0.0.1:$PORT (context $CTX, $THREADS threads)"
if [[ "$MODEL" == *.gguf ]]; then
  # Plain weights need a runtime: llamafile (preferred) or llama.cpp's llama-server.
  if command -v llamafile >/dev/null; then
    exec llamafile -m "$MODEL" --server --host 127.0.0.1 --port "$PORT" -c "$CTX" -t "$THREADS"
  elif command -v llama-server >/dev/null; then
    exec llama-server -m "$MODEL" --host 127.0.0.1 --port "$PORT" -c "$CTX" -t "$THREADS"
  fi
  echo "A .gguf model needs llamafile or llama-server on your PATH." >&2
  exit 1
fi
# A .llamafile carries its own runtime. If your version rejects a flag, run "$MODEL --help".
exec "$MODEL" --server --host 127.0.0.1 --port "$PORT" -c "$CTX" -t "$THREADS"
