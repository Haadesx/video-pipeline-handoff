"""Checks for the reference instrument.

Every acceptance number in the readiness plan comes out of `kai_metrics.measure`, so the
instrument itself is tested against a synthetic clip whose answer is known in advance: two
constant 5 s blocks separated by one hard cut. If it cannot count that, its verdicts on real
renders mean nothing.
"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "verification"))

from kai_metrics import FPS, measure  # noqa: E402


@pytest.fixture(scope="module")
def two_block_clip(tmp_path_factory):
    """10 s at 10 fps: black for 5 s, then white for 5 s. Exactly one cut, no other change."""
    out = tmp_path_factory.mktemp("clip") / "blocks.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y",
         "-f", "lavfi", "-i", f"color=c=black:s=192x108:r={FPS}:d=5",
         "-f", "lavfi", "-i", f"color=c=white:s=192x108:r={FPS}:d=5",
         "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0,format=yuv420p",
         "-c:v", "libx264", "-preset", "ultrafast", str(out)],
        check=True,
    )
    return out


def test_counts_the_one_real_cut(two_block_clip):
    result = measure(two_block_clip)
    assert result["per_minute"]["cut"] == pytest.approx(6.0, abs=1.0), result["per_minute"]


def test_constant_blocks_read_as_still(two_block_clip):
    result = measure(two_block_clip)
    # 99 of 100 frame pairs are identical; only the cut differs
    assert result["share"]["still"] >= 0.95, result["share"]
    assert result["per_minute"]["micro"] <= 1.0, result["per_minute"]


def test_holds_span_the_constant_blocks(two_block_clip):
    result = measure(two_block_clip)
    assert result["hold_s"]["longest"] >= 4.5, result["hold_s"]
    assert result["hold_s"]["median"] >= 4.5, result["hold_s"]


def test_negative_control_a_small_change_is_not_a_cut(tmp_path):
    """A 50x50 patch on one frame is ~12 % of the frame: an element, never a cut.

    The first version of this control brightened the whole frame, which *is* a full-frame
    change and correctly scored as a cut — the test was wrong, not the instrument.
    """
    out = tmp_path / "patch.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
         "-i", f"color=c=black:s=192x108:r={FPS}:d=5",
         "-vf", "drawbox=x=70:y=30:w=50:h=50:color=white:t=fill:enable='eq(n\\,25)'",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(out)],
        check=True,
    )
    result = measure(out)
    assert result["per_minute"]["cut"] == 0, result["per_minute"]
    assert result["per_minute"]["element"] >= 1, result["per_minute"]
    assert result["share"]["still"] >= 0.90, result["share"]
