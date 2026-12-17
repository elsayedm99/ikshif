#!/usr/bin/env bash
# Download a ready-to-run llamafile (model + runtime in one file) into ./models.
# Run this once, with internet. After that the box needs no connection.
#
#   ./scripts/get-model.sh            # default: Qwen3.5 4B, good Arabic, ~3.9 GB, 8 GB RAM box
#   ./scripts/get-model.sh small      # Qwen3.5 2B, ~2.9 GB, for 4-8 GB RAM
#   ./scripts/get-model.sh quality    # Gemma 4 E4B, ~6.7 GB, for 16 GB RAM
#
# Files come from Mozilla.ai's llamafile collection on Hugging Face:
# https://huggingface.co/mozilla-ai/llamafile_0.10
set -euo pipefail

BASE="https://huggingface.co/mozilla-ai/llamafile_0.10/resolve/main"
case "${1:-default}" in
  default) FILE="Qwen3.5-4B-Q5_K_S.llamafile" ;;
  small)   FILE="Qwen3.5-2B-Q8_0.llamafile" ;;
  quality) FILE="gemma-4-E4B-it-Q5_K_M.llamafile" ;;
  *) echo "Unknown profile '$1'. Use: default | small | quality" >&2; exit 1 ;;
esac

cd "$(dirname "$0")/.."
mkdir -p models
if [[ -f "models/$FILE" ]]; then
  echo "Already downloaded: models/$FILE"
else
  echo "Downloading $FILE (several GB; the download resumes if interrupted)..."
  curl -L --fail --continue-at - -o "models/$FILE.part" "$BASE/$FILE"
  mv "models/$FILE.part" "models/$FILE"
fi
chmod +x "models/$FILE"
ln -sf "$FILE" models/current.llamafile
sha256sum "models/$FILE" | tee "models/$FILE.sha256"
echo
echo "Done. Start the model with:  ./scripts/start-model.sh"
