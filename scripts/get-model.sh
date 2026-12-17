#!/usr/bin/env bash
# Download a model for Ikshif into ./models. Run once, with internet; after that the box needs no connection.
#
#   ./scripts/get-model.sh                 # default: Qwen3.5 4B llamafile, ~3.9 GB, 8 GB RAM box
#   ./scripts/get-model.sh small           # Qwen3.5 2B, ~2.9 GB, for 4-8 GB RAM
#   ./scripts/get-model.sh quality         # Gemma 4 E4B, ~6.7 GB, for 16 GB RAM
#   ./scripts/get-model.sh large           # Qwen3.8 27B, ~19 GB, for 32 GB RAM
#   ./scripts/get-model.sh <URL or path>   # any newer model: a .llamafile, or a .gguf file
#
# Profiles come from Mozilla.ai's llamafile collection on Hugging Face:
# https://huggingface.co/mozilla-ai/llamafile_0.10
# A .gguf file needs a runtime to serve it: llamafile or llama.cpp's llama-server on your PATH.
# Whatever you choose, run `ikshif eval` on your own hardware before staff use it.
set -euo pipefail

BASE="https://huggingface.co/mozilla-ai/llamafile_0.10/resolve/main"
SOURCE=""
case "${1:-default}" in
  default) FILE="Qwen3.5-4B-Q5_K_S.llamafile" ;;
  small)   FILE="Qwen3.5-2B-Q8_0.llamafile" ;;
  quality) FILE="gemma-4-E4B-it-Q5_K_M.llamafile" ;;
  large)   FILE="Qwen3.8-27B-UD-Q4_K_XL.llamafile" ;;
  http://*|https://*|*.llamafile|*.gguf)
    SOURCE="$1"
    FILE="$(basename "${1%%\?*}")"
    case "$FILE" in
      *.llamafile|*.gguf) ;;
      *) echo "The file name must end in .llamafile or .gguf: $FILE" >&2; exit 1 ;;
    esac ;;
  *) echo "Unknown profile '$1'. Use: default | small | quality | large | a URL or path to a .llamafile or .gguf" >&2; exit 1 ;;
esac

cd "$(dirname "$0")/.."
mkdir -p models
if [[ -f "models/$FILE" ]]; then
  echo "Already downloaded: models/$FILE"
elif [[ -n "$SOURCE" && -f "$SOURCE" ]]; then
  cp "$SOURCE" "models/$FILE"
else
  URL="${SOURCE:-$BASE/$FILE}"
  echo "Downloading $FILE (several GB; the download resumes if interrupted)..."
  curl -L --fail --continue-at - -o "models/$FILE.part" "$URL"
  mv "models/$FILE.part" "models/$FILE"
fi
[[ "$FILE" == *.llamafile ]] && chmod +x "models/$FILE"
ln -sf "$FILE" "models/current.${FILE##*.}"
# Keep only one "current" model, so start-model.sh knows which to run.
[[ "$FILE" == *.gguf ]] && rm -f models/current.llamafile || rm -f models/current.gguf
if command -v sha256sum >/dev/null; then sha256sum "models/$FILE"; else shasum -a 256 "models/$FILE"; fi | tee "models/$FILE.sha256"
echo
echo "Done. Start the model with:  ./scripts/start-model.sh"
