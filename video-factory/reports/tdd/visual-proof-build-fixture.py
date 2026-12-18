import json
import shutil
import sys
from pathlib import Path

ROOT = Path("/Volumes/Auxilary/Hermes/video-factory")
PROOF = ROOT / ".cache" / "visual-proof"
EP = PROOF / "episodes" / "wifi-airtime-visual"
BUILD = EP / "build"


def main() -> None:
    sys.path.insert(0, str(ROOT / "src"))
    from videofactory.render.compose import compose_episode

    if EP.exists():
        raise SystemExit(f"{EP} already exists; this builder never deletes or reuses a proof path")
    BUILD.mkdir(parents=True)
    spec = json.loads((ROOT / "episodes/wifi-airtime/scenes.json").read_text())
    (EP / "scenes.json").write_text(json.dumps(spec, indent=2))
    shutil.copytree(ROOT / "episodes/wifi-airtime/scenes", EP / "scenes")

    FPS = 30
    FRAMES = 150
    total = 0
    scenes = []
    for scene in spec["scenes"]:
        scenes.append({"scene_id": scene["id"], "script": "", "script_hash": "0"*64, "audio_hash": "1"*64,
                       "audio_samples": FRAMES*1600, "sample_rate": 48000, "start_frame": total,
                       "duration_frames": FRAMES, "residual_samples": 0,
                       "resampled_wav": f"resampled/{scene['id']}.wav"})
        total += FRAMES
    (BUILD / "timings.json").write_text(json.dumps({"schema": 1, "sample_rate": 48000, "samples_per_frame": 1600,
                                                    "fps": FPS, "total_frames": total, "scenes": scenes}, indent=2))
    texts = {
     "beat-01": ["At eight pm", "your video call freezes", "while the speed test", "still reads full bars"],
     "beat-02": ["Your router shares", "one 5 GHz channel", "with every neighbour", "in the building"],
     "beat-03": ["Wi-Fi is a single radio", "one talker at a time", "routers listen", "then wait", "then talk"],
     "beat-04": ["At eight pm", "your router is queued", "behind a dozen neighbours", "one radio at a time"],
     "beat-05": ["Each extra streamer", "adds frames", "to every queue", "your paid bandwidth", "buys position", "not speed"],
     "beat-06": ["The bandwidth you pay for", "buys a place in line", "not speed", "the line was long"],
    }
    entries = []
    for scene in scenes:
        sid = scene["scene_id"]
        lines = texts[sid]
        step = FRAMES / (len(lines) + 1)
        cues = []
        for i, text in enumerate(lines):
            start = scene["start_frame"] + round((i + 0.3) * step)
            end = scene["start_frame"] + round((i + 1.2) * step)
            cues.append({"start_s": round(start/FPS, 6), "end_s": round(end/FPS, 6),
                         "start_frame": start, "end_frame": end, "text": text})
        entries.append({"scene_id": sid, "coverage": 1.0, "precision": "phrase", "cues": cues})
    (BUILD / "captions.json").write_text(json.dumps({"schema": 1, "precision": "phrase", "fps": FPS,
                                                     "total_frames": total, "max_cue_seconds": 12.0,
                                                     "scenes": entries}, indent=2))
    result = compose_episode(EP, build_dir=BUILD, out_dir=BUILD / "composition")
    print(json.dumps({"composition": str(result.index_html), "scenes": result.scene_count, "duration_s": result.duration_s}, indent=2))


if __name__ == "__main__":
    main()
