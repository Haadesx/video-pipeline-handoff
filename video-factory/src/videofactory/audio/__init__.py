"""Audio timeline, caption reconciliation and semantic phrase captions (G3)."""

from __future__ import annotations

from . import phrases, srt
from .captions import (
    MAX_CUE_SECONDS,
    AsrParseError,
    CaptionError,
    Violation,
    build_captions,
    coverage_report,
    load_captions,
    parse_asr,
    shift_audio,
    validate_cues,
    write_captions,
)
from .directed import (
    DirectedError,
    PerformanceError,
    SynthesisError,
    load_performance,
    synthesize,
)
from .phrases import CaptionCue, PhraseError, PhraseViolation
from .srt import SubtitleError, to_srt, to_vtt, write_srt, write_vtt
from .timeline import (
    AudioSpec,
    ProbeError,
    ResampleError,
    TimelineError,
    TimelineValidationError,
    build_timeline,
    load_timings,
    probe_wav,
    resample_wav,
    validate_timings,
)

__all__ = [
    "MAX_CUE_SECONDS",
    "AsrParseError",
    "AudioSpec",
    "CaptionCue",
    "CaptionError",
    "DirectedError",
    "PerformanceError",
    "PhraseError",
    "PhraseViolation",
    "ProbeError",
    "ResampleError",
    "SubtitleError",
    "SynthesisError",
    "TimelineError",
    "TimelineValidationError",
    "Violation",
    "build_captions",
    "build_timeline",
    "coverage_report",
    "load_captions",
    "load_performance",
    "load_timings",
    "parse_asr",
    "phrases",
    "probe_wav",
    "resample_wav",
    "shift_audio",
    "srt",
    "synthesize",
    "to_srt",
    "to_vtt",
    "validate_cues",
    "validate_timings",
    "write_captions",
    "write_srt",
    "write_vtt",
]
