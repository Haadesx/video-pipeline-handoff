#!/usr/bin/env bash
# G2 — Kokoro narration synthesis through the pinned HyperFrames CLI.
set -euo pipefail

VF=/Volumes/Auxilary/Hermes/video-factory
export HYPERFRAMES_CACHE_DIR="$VF/.cache/hyperframes"
export HYPERFRAMES_PYTHON="$VF/.venvs/tts/bin/python"

cd "$VF/verification/g2"

echo "=== start $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
echo "PYTHON=$HYPERFRAMES_PYTHON"
echo "CACHE=$HYPERFRAMES_CACHE_DIR"

/usr/bin/time -p npx --yes hyperframes@0.7.63 tts \
  "$VF/verification/g2/tts-script.txt" \
  --output narration-test.wav \
  --voice af_heart \
  --json

echo "=== files ==="
ls -la "$VF/verification/g2"
echo "=== tts cache (CLI 0.7.63 ignores HYPERFRAMES_CACHE_DIR; real path is ~/.cache/hyperframes/tts, symlinked to the external volume) ==="
for d in "$HYPERFRAMES_CACHE_DIR/tts" "$HOME/.cache/hyperframes/tts"; do
  if [ -d "$d" ]; then
    find -L "$d" -type f -exec ls -la {} \; 2>/dev/null | head -10
    du -shL "$d" 2>/dev/null || true
    break
  fi
done
echo "=== done $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
