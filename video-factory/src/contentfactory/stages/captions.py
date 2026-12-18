"""Captions stage — whisper alignment, frame timeline, caption cues.

Mirrors ``scripts/rebuild_episode.sh`` exactly: one ``whisper-cli -oj -ml 1``
pass per scene, then the proven 48 kHz integer-frame timeline and the
ASR/script reconciliation in ``videofactory.audio.captions``.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

from videofactory.audio import captions as caption_module
from videofactory.audio import timeline

from ..contracts import StageContext, StageError, StageResult

REPO_ROOT = Path(__file__).resolve().parents[3]
WHISPER_TIMEOUT_S = 600
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe(scene_id: str) -> str:
    cleaned = _SAFE.sub("-", scene_id).strip("-")
    return cleaned or "scene"


def whisper_binary() -> str:
    return os.environ.get("WHISPER_BIN") or "whisper-cli"


def whisper_model() -> Path:
    """``$WHISPER_MODEL`` → repo cache → Homebrew default; fail closed."""
    explicit = os.environ.get("WHISPER_MODEL")
    if explicit:
        return Path(explicit)

    cached = REPO_ROOT / ".cache" / "whisper" / "ggml-base.en.bin"
    if cached.is_file():
        return cached

    homebrew = Path("/opt/homebrew/share/whisper-cpp/models/ggml-base.en.bin")
    if homebrew.is_file():
        return homebrew

    raise StageError(
        "captions: whisper model not found; set WHISPER_MODEL or place "
        f"ggml-base.en.bin in {cached.parent}"
    )


def whisper_command(
    *,
    model: str | Path,
    wav: str | Path,
    out_prefix: str | Path,
    prompt: str,
    binary: str | None = None,
) -> list[str]:
    """Exact argv used by the proven recipe (``-ml 1`` word-level JSON)."""
    return [
        binary or whisper_binary(),
        "-m",
        str(model),
        "-f",
        str(wav),
        "-oj",
        "-of",
        str(out_prefix),
        "-ml",
        "1",
        "--no-prints",
        "--prompt",
        prompt,
    ]


def whisper_env() -> dict[str, str]:
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    return env


def run_whisper(command: list[str], timeout: int = WHISPER_TIMEOUT_S) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        env=whisper_env(),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _tail(text: str, limit: int = 12) -> str:
    lines = [line for line in (text or "").strip().splitlines() if line.strip()]
    return "\n".join(lines[-limit:])


def _scenes(document: Any) -> list[dict]:
    if not isinstance(document, dict):
        raise StageError("captions: scenes.json must be a JSON object")
    scenes = document.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise StageError("captions: scenes.json has no 'scenes' list")
    return scenes


def _caption_profile(document: Any) -> str:
    """A 9:16 episode uses the portrait safe box and character budget."""
    aspect = str(document.get("aspect") or "").strip() if isinstance(document, dict) else ""
    return "portrait" if aspect == "9:16" else "landscape"


def run(ctx: StageContext) -> StageResult:
    document = ctx.require("scenes.json")
    scenes = _scenes(document)
    model = whisper_model()

    build_dir = ctx.path("build")
    asr_dir = ctx.path("artifacts", "asr")
    asr_dir.mkdir(parents=True, exist_ok=True)

    timeline_scenes: list[dict] = []
    asr_by_scene: dict[str, Any] = {}
    asr_files: list[str] = []

    for index, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            raise StageError(f"captions: scenes[{index}] must be an object")
        scene_id = str(scene.get("id") or "").strip()
        if not scene_id:
            raise StageError(f"captions: scenes[{index}] has no id")

        wav = ctx.path("artifacts", f"{_safe(scene_id)}.wav")
        if not wav.is_file() or wav.stat().st_size == 0:
            raise StageError(f"captions: missing narration WAV {wav} — run the narrate stage first")

        narration = scene.get("narration")
        if not isinstance(narration, str) or not narration.strip():
            raise StageError(f"captions: scene {scene_id!r} has no narration path")
        try:
            script = ctx.path(narration).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise StageError(f"captions: cannot read script for {scene_id!r}: {exc}") from exc
        if not script:
            raise StageError(f"captions: script for {scene_id!r} is empty")

        prefix = asr_dir / _safe(scene_id)
        command = whisper_command(model=model, wav=wav, out_prefix=prefix, prompt=script)
        ctx.log(f"captions: whisper {scene_id} ({len(script.split())} script words)")
        completed = run_whisper(command)
        if completed.returncode != 0:
            raise StageError(
                f"captions: whisper failed for {scene_id} ({completed.returncode}):\n"
                f"{_tail(completed.stderr or completed.stdout)}"
            )

        asr_path = prefix.with_suffix(".json")
        if not asr_path.is_file():
            raise StageError(f"captions: whisper wrote no JSON for {scene_id} ({asr_path})")
        try:
            asr_by_scene[scene_id] = json.loads(asr_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise StageError(f"captions: whisper JSON for {scene_id} is invalid: {exc}") from exc

        asr_files.append(str(asr_path.relative_to(ctx.episode_dir)))
        timeline_scenes.append(
            {"scene_id": scene_id, "wav_path": str(wav), "script": script}
        )

    try:
        timings = timeline.build_timeline(timeline_scenes, build_dir)
    except timeline.TimelineError as exc:
        raise StageError(f"captions: cannot build the frame timeline: {exc}") from exc

    try:
        captions_document = caption_module.build_captions(
            timings, asr_by_scene, profile=_caption_profile(document)
        )
        caption_module.write_captions(captions_document, build_dir / "captions.json")
    except caption_module.CaptionError as exc:
        raise StageError(f"captions: caption reconciliation failed: {exc}") from exc

    report = caption_module.coverage_report(captions_document, timings)
    overall = report["overall"]
    metrics = {
        "scenes": len(captions_document["scenes"]),
        "cues": int(overall.get("presentation_cues", 0))
        or sum(len(scene["cues"]) for scene in captions_document["scenes"]),
        "coverage": float(overall.get("coverage") or 0.0),
        "text_coverage": float(overall.get("text_coverage") or 0.0),
        "precision": captions_document.get("precision"),
        "asr_files": len(asr_files),
    }
    ctx.log(
        f"captions: {metrics['cues']} cue(s), coverage {metrics['coverage']:.3f}, "
        f"text {metrics['text_coverage']:.3f} ({metrics['precision']})"
    )

    return StageResult(
        artifact="build/captions.json",
        outputs=("build/timings.json", "build/captions.json", *asr_files),
        metrics=metrics,
    )


__all__ = [
    "REPO_ROOT",
    "run",
    "run_whisper",
    "whisper_binary",
    "whisper_command",
    "whisper_env",
    "whisper_model",
]
