#!/usr/bin/env bash
# Rebuild one episode end to end from its directed narration.
# Deliberately boring: each step is the same command the stages will eventually run.
set -euo pipefail
EP="${1:?usage: rebuild_episode.sh episodes/<slug>}"
cd "$(dirname "$0")/.."
. ./scripts/env.sh

echo "== transcribe (whisper) =="
mkdir -p "$EP/artifacts/asr"
for sid in $(python3 -c "import json,sys;print(' '.join(s['id'] for s in json.load(open('$EP/scenes.json'))['scenes']))"); do
  whisper-cli -m "$WHISPER_MODEL" -f "$EP/artifacts/$sid.wav" -oj -of "$EP/artifacts/asr/$sid" -ml 1 --no-prints --prompt "$(cat "$EP/scenes/$sid.txt")" >/dev/null 2>&1
done

echo "== timeline + captions =="
env PYTHONPATH=src python3 - "$EP" <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "src")
from videofactory.audio import timeline as tl, captions as cap
EP = Path(sys.argv[1]); BUILD = EP / "build"; BUILD.mkdir(parents=True, exist_ok=True)
spec = json.loads((EP / "scenes.json").read_text())
scenes = [{"scene_id": s["id"], "wav_path": str(EP / "artifacts" / f"{s['id']}.wav"),
           "script": (EP / s["narration"]).read_text().strip()} for s in spec["scenes"]]
t = tl.build_timeline(scenes, BUILD)
(BUILD / "timings.json").write_text(json.dumps(t, indent=2))
asr = {s["id"]: json.loads((EP / "artifacts/asr" / f"{s['id']}.json").read_text()) for s in spec["scenes"]}
c = cap.build_captions(t, asr)
cap.write_captions(c, BUILD / "captions.json")
print("frames", t["total_frames"], "seconds", round(t["total_frames"]/30, 3),
      "cues", sum(len(s["cues"]) for s in c["scenes"]))
PY

echo "== compose + check =="
env PYTHONPATH=src python3 -c "
from pathlib import Path
from videofactory.render.compose import compose_episode
compose_episode(Path('$EP'))"
( cd "$EP/build/composition" && npx --yes hyperframes@0.7.63 check )

echo "== render + mux =="
( cd "$EP/build/composition" && npx --yes hyperframes@0.7.63 render --quality high --output "../../artifacts/pilot-video.mp4" )
printf "file '%s'\n" "$PWD/$EP"/build/resampled/*.wav > "$EP/build/concat.txt"
ffmpeg -v error -y -f concat -safe 0 -i "$EP/build/concat.txt" -c:a pcm_s16le -ar 48000 -ac 1 "$EP/build/narration-raw.wav"
env -u PYTHONPATH python3 verification/g2/g2_check.py master "$EP/build/narration-raw.wav" "$EP/artifacts/narration-mastered.wav" > /dev/null
# the AAC encode overshoots true peak by up to ~1.5 dB: limit before encoding so the
# delivered file stays inside the gate the WAV passed
ffmpeg -v error -y -i "$EP/artifacts/pilot-video.mp4" -i "$EP/artifacts/narration-mastered.wav" \
  -af "alimiter=limit=0.70:level=disabled" \
  -c:v copy -c:a aac -b:a 192k -ar 48000 -movflags +faststart -shortest "$EP/artifacts/final.mp4"

echo "== verify =="
env -u PYTHONPATH python3 verification/g5_check.py | tail -20
env -u PYTHONPATH python3 verification/voice_dynamics.py "$EP/artifacts/narration-mastered.wav" \
  --timings "$EP/build/timings.json" --out verification/results/voice-dynamics.json > /dev/null
python3 -c "
import json; d=json.load(open('verification/results/voice-dynamics.json'))
print('sections:', [(s['id'], s['rms_db'], s['crest'], s['pause_count']) for s in d['sections']])
print('spread:', d['spread'])"
