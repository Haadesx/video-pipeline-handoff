# Source this before any factory command: `. scripts/env.sh`
# Keeps every cache, model and venv on the external volume and pins the renderer.
export VF_ROOT="/Volumes/Auxilary/Hermes/video-factory"

# Hermes' PM venv (python3.14) leaks into every child through PYTHONPATH and
# shadows numpy inside the TTS venv; the CLI then misreports it as
# "kokoro-onnx is not installed". Clear it for every factory process.
unset PYTHONPATH

export HYPERFRAMES_CACHE_DIR="$VF_ROOT/.cache/hyperframes"
export HYPERFRAMES_PYTHON="$VF_ROOT/.venvs/tts/bin/python"
export HYPERFRAMES_CLI_PIN="0.7.63"
export WHISPER_MODEL="$VF_ROOT/.cache/whisper/ggml-base.en.bin"
export WHISPER_BIN="$(command -v whisper-cli || echo whisper-cli)"
# Never render through the global binary: the global CLI self-updates.
export VF_HF="npx --yes hyperframes@${HYPERFRAMES_CLI_PIN}"
