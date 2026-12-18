"""Shot plan: the editorial layer between the script and the composition.

The measured failure this addresses: a 63.6 s piece with 23 beats still holds one framing per
scene, which the motion gate reads as a 7.4 s static run. A beat changes *what you know*; a
shot changes *how you are looking at it*. Without a shot list the renderer has nothing to
change but the content, so long holds are unavoidable.

A plan is built from the caption cues (the only trustworthy time source) and must satisfy:
every shot has a narrative purpose, shots tile the scene exactly with no gap or overlap,
each shot is long enough to read (>= MIN_SHOT_S), and each camera move is bounded so a
framing change cannot push content off the safe box.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

MIN_SHOT_S = 1.7
MAX_SCALE = 1.06
MIN_SCALE = 0.94


@dataclass(frozen=True)
class Framing:
    """A camera state. Values are multipliers/offsets applied to the primary layer."""

    scale: float = 1.0
    x_pct: float = 0.0
    y_pct: float = 0.0

    def validate(self) -> None:
        if not MIN_SCALE <= self.scale <= MAX_SCALE:
            raise ValueError(f"scale {self.scale} outside [{MIN_SCALE}, {MAX_SCALE}]")
        if abs(self.x_pct) > 6.0 or abs(self.y_pct) > 6.0:
            raise ValueError(f"offset ({self.x_pct}, {self.y_pct}) outside ±6 %")


@dataclass(frozen=True)
class Shot:
    index: int
    start_s: float
    end_s: float
    purpose: str
    framing_from: Framing
    framing_to: Framing
    elements: tuple[str, ...] = field(default_factory=tuple)

    @property
    def duration_s(self) -> float:
        return round(self.end_s - self.start_s, 3)


def build_plan(cues, scene_start_s: float, scene_end_s: float, purposes=None) -> list[Shot]:
    """Tile a scene with shots cut on cue edges.

    `cues` are caption cues carrying absolute `start_s`/`end_s`. Cuts land only on cue edges,
    so a camera move never fires mid-word. A tail shorter than MIN_SHOT_S merges into its
    predecessor rather than flashing.
    """
    edges = [scene_start_s]
    for cue in cues:
        start = float(_attr(cue, "start_s"))
        if scene_start_s < start < scene_end_s:
            edges.append(round(start, 3))
    edges.append(scene_end_s)
    edges = sorted(set(edges))

    # merge boundaries that would create a shot shorter than MIN_SHOT_S
    merged = [edges[0]]
    for edge in edges[1:-1]:
        if edge - merged[-1] >= MIN_SHOT_S and scene_end_s - edge >= MIN_SHOT_S:
            merged.append(edge)
    merged.append(scene_end_s)

    shots: list[Shot] = []
    for index in range(len(merged) - 1):
        purpose = purposes[index] if purposes and index < len(purposes) else f"shot {index + 1}"
        shots.append(
            Shot(
                index=index,
                start_s=merged[index],
                end_s=merged[index + 1],
                purpose=purpose,
                framing_from=Framing(),
                framing_to=Framing(),
            )
        )
    return shots


def coverage_errors(shots: list[Shot], scene_start_s: float, scene_end_s: float) -> list[str]:
    errors: list[str] = []
    if not shots:
        return ["no shots"]
    if abs(shots[0].start_s - scene_start_s) > 1e-6:
        errors.append(f"plan starts at {shots[0].start_s}, scene starts at {scene_start_s}")
    if abs(shots[-1].end_s - scene_end_s) > 1e-6:
        errors.append(f"plan ends at {shots[-1].end_s}, scene ends at {scene_end_s}")
    for prev, nxt in zip(shots, shots[1:]):
        if abs(prev.end_s - nxt.start_s) > 1e-6:
            errors.append(f"gap/overlap between shot {prev.index} and {nxt.index}")
    for shot in shots:
        if shot.duration_s + 1e-9 < MIN_SHOT_S:
            errors.append(f"shot {shot.index} is {shot.duration_s}s < {MIN_SHOT_S}s")
    return errors


def to_json(shots: list[Shot]) -> str:
    return json.dumps([asdict(shot) for shot in shots], indent=2)


def _attr(cue, name):
    return cue[name] if isinstance(cue, dict) else getattr(cue, name)
