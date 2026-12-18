import subprocess

from factory.package import flat_stretches


def test_one_colour_stretch_is_found(tmp_path):
    out = tmp_path / "f.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y",
                    "-f", "lavfi", "-i", "testsrc2=s=180x320:r=30:d=1",
                    "-f", "lavfi", "-i", "color=c=0xF2C45A:s=180x320:r=30:d=0.5",
                    "-f", "lavfi", "-i", "testsrc2=s=180x320:r=30:d=1",
                    "-filter_complex", "[0][1][2]concat=n=3:v=1:a=0", str(out)], check=True)
    found = flat_stretches(out)
    assert len(found) == 1
    start, length = found[0]
    assert abs(start - 1.0) < 0.07 and abs(length - 0.5) < 0.07


def test_busy_picture_has_none(tmp_path):
    out = tmp_path / "b.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=180x320:r=30:d=2", str(out)], check=True)
    assert flat_stretches(out) == []
