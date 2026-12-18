import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(os.environ.get("VF_ROOT", "/Volumes/Auxilary/Hermes/video-factory"))
PROOF = Path(os.environ.get("VF_LAYOUT_PROOF", ROOT / ".cache" / "layout-proof"))
LEGACY = PROOF / "episodes" / "wifi-airtime-layout"
CLEAN = PROOF / "episodes" / "wifi-airtime-clean"
SOURCE = ROOT / "episodes" / "wifi-airtime"

CLEAN_SCENES = [
    {"id": "beat-01", "component": "KineticText", "narration": "scenes/beat-01.txt",
     "props": {"lines": ["Full bars", "Call freezes"]}},
    {"id": "beat-02", "component": "FlowDiagram", "narration": "scenes/beat-02.txt",
     "props": {"nodes": [{"id": "router", "label": "Your router"},
                         {"id": "channel", "label": "One channel"},
                         {"id": "neighbours", "label": "Neighbours"}],
               "edges": [{"from": "router", "to": "channel", "label": "shares"},
                         {"from": "neighbours", "to": "channel", "label": "shares"}]}},
    {"id": "beat-03", "component": "FlowDiagram", "narration": "scenes/beat-03.txt",
     "props": {"nodes": [{"id": "listen", "label": "Listen"},
                         {"id": "wait", "label": "Wait"},
                         {"id": "talk", "label": "Talk"}],
               "edges": [{"from": "listen", "to": "wait", "label": "busy"},
                         {"from": "wait", "to": "talk", "label": "silence"}]}},
    {"id": "beat-04", "component": "TerminalPanel", "narration": "scenes/beat-04.txt",
     "props": {"title": "8pm queue",
               "lines": [{"time": "20:00", "kind": "info", "text": "queue full"},
                         {"time": "20:00", "kind": "warn", "text": "one radio"},
                         {"time": "20:00", "kind": "fail", "text": "your turn waits"}],
               "counter": {"label": "radio at a time", "to": 1}}},
    {"id": "beat-05", "component": "FlowDiagram", "narration": "scenes/beat-05.txt",
     "props": {"nodes": [{"id": "streamer", "label": "Streamer"},
                         {"id": "queue", "label": "Queue"},
                         {"id": "router", "label": "Router"}],
               "edges": [{"from": "streamer", "to": "queue", "label": "adds"},
                         {"from": "queue", "to": "router", "label": "waits"}]}},
    {"id": "beat-06", "component": "KineticText", "narration": "scenes/beat-06.txt",
     "props": {"lines": ["Place in line", "Not speed"]}},
]


def _copy_episode(target: Path, spec: dict) -> None:
    target.mkdir(parents=True)
    (target / "scenes.json").write_text(json.dumps(spec, indent=2))
    shutil.copytree(SOURCE / "scenes", target / "scenes")
    (target / "build").mkdir()
    shutil.copy2(SOURCE / "build" / "timings.json", target / "build" / "timings.json")
    shutil.copy2(SOURCE / "build" / "captions.json", target / "build" / "captions.json")


def main() -> None:
    sys.path.insert(0, str(ROOT / "src"))
    from videofactory.render.compose import compose_episode

    for target in (LEGACY, CLEAN):
        if target.exists():
            raise SystemExit(f"{target} already exists; this builder never deletes or reuses a proof path")

    legacy_spec = json.loads((SOURCE / "scenes.json").read_text())
    _copy_episode(LEGACY, legacy_spec)
    clean_spec = {
        "schema": legacy_spec["schema"],
        "episode": legacy_spec["episode"],
        "aspect": legacy_spec["aspect"],
        "fps": legacy_spec["fps"],
        "scenes": CLEAN_SCENES,
    }
    _copy_episode(CLEAN, clean_spec)

    for episode in (LEGACY, CLEAN):
        result = compose_episode(episode, build_dir=episode / "build", out_dir=episode / "build" / "composition")
        print(json.dumps({"composition": str(result.index_html), "scenes": result.scene_count,
                          "duration_s": result.duration_s}, indent=2))


if __name__ == "__main__":
    main()
