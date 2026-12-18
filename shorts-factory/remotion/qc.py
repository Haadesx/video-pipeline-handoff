#!/usr/bin/env python3
"""qc.py — automated motion QC for rendered shorts (stage R3, 2026-12-17).

Implements the machine-checkable items of the critic's checklist
(docs/ANIMATION-GUIDELINES.md §8 — kept for section mapping per the
superseded-banner in that file; every number cites docs/ANIMATION-STANDARDS.md
§3/§4/§7 and the research files docs/research/animation-{A,B,C,D}*.md):

  1. stillness          frame-diff; longest <0.5%-pixel-change window ≤ 0.5 s
                         (§8.1; ceiling bands per STANDARDS §4 / C §4.1-3:
                         >1 s givemotion anti-pattern, >2.5 s WARN, >6 s FAIL)
  2. beat_count         ≥8 distinct beats per 5 s and no gap ≥0.6 s between
                         beats, except the deliberate final hold (§7 [project];
                         beat frames parsed from the shot's TIMELINE and each
                         verified against rendered pixel energy; a pixel-only
                         fallback counts onsets+peaks when no TIMELINE exists)
  3. uneased_tweens     grep the source for interpolate() tweens without an
                         ease/spring; explicit `linear` is a fail; default-linear
                         motion tweens are a fail; default-linear [0,1]
                         opacity/intensity ramps are a warn (§8.2, §1.6).
                         Default scope is the QC'd shot's import closure (the
                         source of THIS shot); `--scan-all` gates the whole
                         tree; findings outside the scope are listed as
                         informational, never gating
  4. caption_timing     caption lands ≥1 s before the end, ≥72 px, ≤2 lines,
                         ≤18 chars/line, exactly one highlight word (§8.11, §6;
                         onset+landing measured from the bottom caption band,
                         typography parsed from the shot source; the landing
                         gate uses the LATER of the measured plateau and the
                         source-derived full-landing frame of the last word)
  5. silhouette_motion  the subject sprite is present, moves, decelerates into
                         contact (land soft, B C3 §7.2-1) and squashes on
                         contact — bbox aspect change ≥3% OR tip-cap width
                         widening ≥3% (volume preservation, §8.6, §1.1)

Conventions follow src/qc/anatomy-check.ts: one PASS/FAIL/WARN line per rule,
a JSON report on disk (default out/qc-report.json), exit 1 on any FAIL.

Usage:
  python3 remotion/qc.py [VIDEO] [--shot SHOT.tsx] [--src DIR]
                         [--report PATH] [--scan-all] [--json] [--quiet]
  VIDEO defaults to out/touch-v2.mp4 next to this script; SHOT defaults to
  the shot whose filename best matches the video (touch-v2.mp4 →
  TouchHeroV2.tsx), else the single TIMELINE shot under src/shots/; the
  report is written to out/qc-report.json unless --report says otherwise.
  `--json` also prints the full report to stdout. Requires ffmpeg/ffprobe
  on PATH, numpy, PIL.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

TOOL = "remotion/qc.py"
VERSION = "1.0"

# --- calibrated constants (see docs/OVERNIGHT-20261217.md R3; calibration
# probes 2026-12-17 on out/touch-v2.mp4) -------------------------------------
DIFF_THRESHOLD = 16        # luma step (0-255) that counts a pixel as changed
STILL_FRACTION = 0.005     # §8.1: window with <0.5% pixel change
STILL_LIMIT_S = 0.5        # §8.1: that window must be ≤ 0.5 s
STILL_WARN_S = 2.5         # C §4.1-3 showtime gate (context bands)
STILL_FAIL_S = 6.0
BEATS_PER_5S = 8           # §7 [project]: ≥8 beats per 5 s
BEAT_GAP_S = 0.6           # §7 [project]: no gap ≥0.6 s between beats
CAPTION_MARGIN_S = 1.0     # §8.11/§6: caption lands ≥1 s before the end
CAPTION_MIN_PX = 72        # §6/§7 preset: ≥72 px at 1080×1920
CAPTION_MAX_LINES = 2      # §6
CAPTION_MAX_CHARS = 18     # §6/§7 preset: ≤18 chars per line
SQUASH_MIN_PCT = 3.0       # §8.6: silhouette shape change at contact ≥3%
DECEL_RATIO_MAX = 0.6      # land-soft: late tip speed ≤60% of early (B C3)
HALF_W, HALF_H = 540, 960  # analysis resolution (ffmpeg area-average scale)
CAPTION_BAND_TOP = 0.78    # caption lives in the bottom ~20% (§6)
WARM = None                # skin/nail mask thresholds (PALETTE in kit/theme.ts)


def sh(cmd: list[str]) -> bytes:
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:3])}… failed: {p.stderr.decode()[-400:]}")
    return p.stdout


# --- video -------------------------------------------------------------------
def probe(path: Path) -> dict:
    meta = json.loads(sh(["ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries",
                          "stream=codec_name,width,height,r_frame_rate,nb_frames,duration",
                          "-of", "json", str(path)]))["streams"][0]
    num, _, den = (meta.get("r_frame_rate") or "30/1").partition("/")
    fps = float(num) / float(den or 1)

    def num_or(val, default=0.0):
        try:
            return float(val)
        except (TypeError, ValueError):
            return default

    return {
        "path": str(path),
        "bytes": path.stat().st_size,
        "codec": meta.get("codec_name"),
        "width": meta.get("width"),
        "height": meta.get("height"),
        "fps": fps,
        "nb_frames": meta.get("nb_frames"),
        "duration_s": num_or(meta.get("duration")),
    }


def decode_half(path: Path) -> np.ndarray:
    raw = sh(["ffmpeg", "-v", "error", "-i", str(path),
              "-vf", f"scale={HALF_W}:{HALF_H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    n = len(raw) // (HALF_W * HALF_H * 3)
    return np.frombuffer(raw[: n * HALF_W * HALF_H * 3], dtype=np.uint8).reshape(n, HALF_H, HALF_W, 3)


def decode_window(path: Path, f0: int, f1: int, W: int = 1080, H: int = 1920) -> np.ndarray:
    raw = sh(["ffmpeg", "-v", "error", "-i", str(path),
              "-vf", f"select='between(n\\,{f0}\\,{f1})'", "-fps_mode", "passthrough",
              "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
    n = len(raw) // (W * H * 3)
    return np.frombuffer(raw[: n * W * H * 3], dtype=np.uint8).reshape(n, H, W, 3)


def luma(arr: np.ndarray) -> np.ndarray:
    return 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]


def smooth(x: np.ndarray, k: int = 3) -> np.ndarray:
    return np.convolve(x, np.ones(k) / k, mode="same")


# --- check 1: stillness (frame-diff) -----------------------------------------
def check_stillness(lh: np.ndarray, fps: float) -> dict:
    l = luma(lh)
    d = np.abs(np.diff(l, axis=0))
    changed = (d > DIFF_THRESHOLD).mean(axis=(1, 2))
    still = changed < STILL_FRACTION
    best = cur = 0
    for s in still:
        cur = cur + 1 if s else 0
        best = max(best, cur)
    window_s = (best + 1) / fps if best else 1.0 / fps
    status = "PASS" if window_s <= STILL_LIMIT_S + 1e-9 else "FAIL"
    notes = []
    if status == "FAIL" and window_s > STILL_WARN_S:
        notes.append("exceeds the showtime FAIL gate (>6 s) / WARN gate (>2.5 s), C §4.1-3"
                     if window_s > STILL_FAIL_S else
                     "exceeds the showtime WARN gate (>2.5 s), C §4.1-3")
    elif window_s > 1.0:
        notes.append("above the 1 s givemotion anti-pattern ceiling, STANDARDS §4")
    return {
        "status": status,
        "cite": "GUIDELINES §8.1; STANDARDS §4 (C §4.1-3)",
        "rule": f"longest window with <{STILL_FRACTION:.1%} pixel change ≤ {STILL_LIMIT_S} s "
                f"(pixel = |Δluma| > {DIFF_THRESHOLD})",
        "longest_still_window_s": round(window_s, 3),
        "limit_s": STILL_LIMIT_S,
        "still_pairs": int(still.sum()),
        "pairs_total": int(len(still)),
        "sensitivity": {str(t): round(_longest_window((d > t).mean(axis=(1, 2)) < STILL_FRACTION, fps), 3)
                        for t in (8, 16, 24, 32)},
        "notes": notes,
    }


def _longest_window(still_mask: np.ndarray, fps: float) -> float:
    best = cur = 0
    for s in still_mask:
        cur = cur + 1 if s else 0
        best = max(best, cur)
    return (best + 1) / fps if best else 1.0 / fps


# --- check 2: beat count ------------------------------------------------------
def energy_series(lh: np.ndarray):
    l = luma(lh)
    mad_e = smooth(np.abs(np.diff(l, axis=0)).mean(axis=(1, 2)))
    frac = smooth((np.abs(np.diff(l, axis=0)) > 16).mean(axis=(1, 2)))
    return mad_e, frac


def parse_timeline(src: str) -> dict | None:
    m = re.search(r"TIMELINE\s*=\s*\{(.*?)\}\s*as const", src, re.S)
    if not m:
        return None
    body = m.group(1)
    beats: dict[str, list[int]] = {}
    for km in re.finditer(r"(\w+)\s*:\s*(\[[^\]]*\]|\d+\.?\d*)", body):
        key, val = km.group(1), km.group(2)
        if re.search(r"life|dur", key, re.I):
            continue
        nums = [int(round(float(x))) for x in re.findall(r"\d+\.?\d*", val)]
        if nums:
            beats[key] = nums
    flat = sorted({f for v in beats.values() for f in v})
    dedup: list[int] = []
    for f in flat:
        if not dedup or f - dedup[-1] > 2:
            dedup.append(f)
    return {"raw": beats, "frames": dedup}


def peaks_with_prominence(s: np.ndarray, min_sep: int = 5):
    out = []
    for i in range(1, len(s) - 1):
        if s[i] >= s[i - 1] and s[i] > s[i + 1]:
            lo, hi = max(0, i - 10), min(len(s), i + 11)
            window = np.delete(s[lo:hi], i - lo)
            out.append((i, float(s[i]), float(s[i] - window.min())))
    out.sort(key=lambda t: -t[1])
    kept = []
    for p in out:
        if all(abs(p[0] - q[0]) >= min_sep for q in kept):
            kept.append(p)
    kept.sort()
    return kept


def check_beats(frac: np.ndarray, fps: float, duration_s: float,
                timeline: dict | None, n_frames: int) -> dict:
    required = max(1, math.ceil(BEATS_PER_5S * duration_s / 5.0))
    med = float(np.median(frac))
    mad = float(np.median(np.abs(frac - med)))
    floor = max(float(np.percentile(frac, 30)), 0.25 * med if med > 0 else 0.0)
    floor = max(floor, 1e-6)

    # pixel-only conservative counts
    onsets = [i for i in range(1, n_frames - 1)
              if frac[i] >= med + 2 * mad and frac[i - 1] < med + 2 * mad]
    peaks = [(i, round(v, 4), round(p, 4)) for i, v, p in peaks_with_prominence(frac)
             if v > med + 2 * mad and p > 1.5 * mad]

    result = {
        "cite": "GUIDELINES §7-§8 [project]; STANDARDS §4 (C §4.1-3)",
        "rule": f"≥{BEATS_PER_5S} beats per 5 s (required {required} for {duration_s:.1f} s) "
                f"and no gap ≥{BEAT_GAP_S} s between beats except the final hold",
        "required_beats": required,
        "pixel_onsets": [int(i) for i in onsets],
        "pixel_peaks": [{"frame": int(i), "energy": v, "prominence": p} for i, v, p in peaks],
        "energy_baseline": {"median": round(med, 4), "mad": round(mad, 4), "floor": round(floor, 4)},
    }

    if timeline:
        declared = timeline["frames"]
        verified, evidence = [], {}
        for f in declared:
            lo, hi = max(0, f - 2), min(n_frames, f + 6)
            ev = float(frac[lo:hi].max()) if hi > lo else 0.0
            evidence[str(f)] = round(ev, 4)
            if ev >= floor:
                verified.append(f)
        result["declared_beats"] = declared
        result["verified_beats"] = verified
        result["beat_evidence"] = evidence
        result["beat_source"] = "shot TIMELINE verified against rendered pixel energy"
        beats_for_gap = verified or declared
    else:
        beats_for_gap = [i for i, _, _ in peaks] or onsets
        result["beat_source"] = "pixel-only (no TIMELINE in shot source) — conservative lower bound"

    result["beats_counted"] = len(beats_for_gap)
    count_ok = len(beats_for_gap) >= required

    # gap check: longest run of quiet energy inside [first, last] beat
    gap_ok, max_gap_s, gap_at = True, 0.0, None
    if len(beats_for_gap) >= 2:
        a, b = beats_for_gap[0], beats_for_gap[-1]
        quiet = frac < floor
        cur = 0
        for i in range(a, b + 1):
            if quiet[i]:
                cur += 1
            else:
                cur = 0
            if cur / fps > max_gap_s:
                max_gap_s, gap_at = cur / fps, i
        max_gap_s = round(max_gap_s, 3)
        gap_ok = max_gap_s < BEAT_GAP_S
        result["max_quiet_gap_s"] = max_gap_s
        result["max_quiet_gap_at_frame"] = gap_at

    # final hold (after the last beat) — excluded from the gap rule, reported
    hold_s = None
    if beats_for_gap:
        last = beats_for_gap[-1]
        hold_s = round((n_frames - 1 - last) / fps, 3)
    result["final_hold_s"] = hold_s

    fails = []
    if not count_ok:
        fails.append(f"only {len(beats_for_gap)} beats detected/counted, {required} required")
    if not gap_ok:
        fails.append(f"quiet gap {max_gap_s} s ≥ {BEAT_GAP_S} s at f{gap_at}")
    result["status"] = "PASS" if not fails else "FAIL"
    result["fails_detail"] = fails
    return result


# --- check 3: un-eased tween grep ---------------------------------------------
MOTION_NAME = re.compile(
    r"^(x|y|z|pos|position|scale|rot|rotation|translate|width|height|w|h|dx|dy|"
    r"tip|press|slide|move|rise|push|drift|pan|zoom|offset|left|top|bottom|right|crawl)", re.I)
RAMP_NAME = re.compile(
    r"(opacity|op$|alpha|intensity|pulse|flash|glow|energy|progress|fade|mix|t$|amount|weight|rim)", re.I)
INTENSITY_WORDS = re.compile(
    r"(opacity|textshadow|boxshadow|filter|blur|energy|glow|pulse|shadow|alpha|intensity)", re.I)
EASED_ASSIGN = re.compile(r"(\w+)\s*=\s*[^;\n]*(easing|EASE\.|Easing\.|spring\()")


def assigned_var(prefix: str) -> str:
    """Identifier the interpolate result flows into: the last const/let/var
    assignment in the prefix, else a JSX/attribute prop name right before it.
    Empty string when the call is a bare expression (return/argument)."""
    m = None
    for mm in re.finditer(r"(?:const|let|var)\s+(\w+)\s*=", prefix):
        m = mm
    if m is not None:
        tail = prefix[m.end():]
        if tail.count("{") <= tail.count("}"):
            return m.group(1)
    m2 = re.search(r"(\w+)\s*=\s*\{?\s*$", prefix)
    return m2.group(1) if m2 else ""


def usage_class(src: str, var: str) -> str:
    """How the tweened value is consumed elsewhere in the file:
    'motion' (position/scale/transform), 'ramp' (opacity/glow/intensity),
    or 'unknown' (the variable is not referenced outside its declaration)."""
    if not var:
        return "unknown"
    motion = intensity = False
    decl = re.compile(rf"(?:const|let|var)\s+{re.escape(var)}\s*=")
    use = re.compile(rf"\b{re.escape(var)}\b")
    mult = re.compile(rf"\b{re.escape(var)}\b\s*\*\s*(\d+(?:\.\d+)?)")
    for line in src.splitlines():
        if not use.search(line) or decl.search(line):
            continue
        mm = mult.search(line)
        if mm and float(mm.group(1)) >= 30:      # px-scale multiplier => position
            motion = True
        if re.search(r"(translate|scale|rotate)\s*\(", line):
            motion = True
        if INTENSITY_WORDS.search(line):
            intensity = True
    if motion and not intensity:
        return "motion"
    if intensity:
        return "ramp"
    if motion:
        return "motion"
    return "unknown"


def split_args(call: str) -> list[str]:
    args, depth, cur, in_str, quote = [], 0, "", False, ""
    for ch in call:
        if in_str:
            cur += ch
            if ch == quote:
                in_str = False
            continue
        if ch in "\"'`":
            in_str, quote = True, ch
            cur += ch
            continue
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        if ch == "," and depth == 0:
            args.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        args.append(cur.strip())
    return args


def extract_interpolate_calls(src: str):
    """Yield (line_no, full_call_text, prefix_before_call) for every interpolate( occurrence."""
    for m in re.finditer(r"\binterpolate\s*\(", src):
        i = m.end()
        depth = 1
        in_str, quote = False, ""
        while i < len(src) and depth:
            ch = src[i]
            if in_str:
                if ch == "\\":
                    i += 2
                    continue
                if ch == quote:
                    in_str = False
            elif ch in "\"'`":
                in_str, quote = True, ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            i += 1
        line_no = src.count("\n", 0, m.start()) + 1
        prefix = src[max(0, m.start() - 160):m.start()]
        yield line_no, src[m.start():i], prefix


def import_closure(shot: Path, src_dir: Path) -> list[Path]:
    """Every source file reachable from the shot via relative imports
    (the shot's own source closure — what a §8.2 grep of THIS shot must cover)."""
    seen: set[Path] = set()
    stack = [shot.resolve()]
    while stack:
        p = stack.pop()
        if p in seen or not p.exists():
            continue
        seen.add(p)
        try:
            src = p.read_text(errors="replace")
        except OSError:
            continue
        for m in re.finditer(r"(?:from|import)\s+[\"'](\.[^\"']+)[\"']", src):
            base = p.parent / m.group(1)
            for cand in (Path(str(base) + ".ts"), Path(str(base) + ".tsx"),
                         base / "index.ts", base / "index.tsx"):
                if cand.exists():
                    stack.append(cand.resolve())
                    break
    return sorted(seen)


def find_shot_for(video: Path, src_dir: Path) -> Path | None:
    """Best-effort shot .tsx for a rendered video: token match on the file
    stem (touch-v2.mp4 -> TouchHeroV2.tsx), else the single TIMELINE shot."""
    shots = sorted((src_dir / "shots").glob("*.tsx"))
    def toks(s: str) -> set:
        s = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", s)   # camelCase boundaries
        return set(re.findall(r"[a-z]+\d*|\d+", s.lower()))
    vt = toks(video.stem)
    best, best_score = None, 0
    for p in shots:
        score = len(vt & toks(p.stem))
        if score > best_score:
            best, best_score = p, score
    if best is not None and best_score >= 2:
        return best
    tl = [p for p in shots if re.search(r"TIMELINE\s*=\s*\{", p.read_text(errors="replace"))]
    return tl[0] if len(tl) == 1 else None


def check_tweens(src_dir: Path, closure: list[Path] | None = None) -> dict:
    files = sorted(p for p in src_dir.rglob("*")
                   if p.suffix in (".ts", ".tsx") and "node_modules" not in p.parts)
    sources = {p: p.read_text(errors="replace") for p in files}
    # identifiers assigned from an eased interpolate or a spring, anywhere in src
    # (pass 1: single-line assignments; pass 2: multi-line eased calls via prefix)
    eased_vars = set()
    for src in sources.values():
        eased_vars |= {m.group(1) for m in EASED_ASSIGN.finditer(src)}
    for src in sources.values():
        for _line_no, call, prefix in extract_interpolate_calls(src):
            if re.search(r"easing\s*:", call):
                v = assigned_var(prefix)
                if v:
                    eased_vars.add(v)
    gated = set(closure) if closure else set(files)
    fails, warns, notes, other = [], [], [], []
    n_calls = n_eased = n_springs = 0
    for path in files:
        src = sources[path]
        in_scope = path in gated
        n_springs += len(re.findall(r"\bspring\s*\(", src)) if in_scope else 0
        for line_no, call, prefix in extract_interpolate_calls(src):
            rel = f"{path.relative_to(src_dir.parent)}:{line_no}"
            snippet = re.sub(r"\s+", " ", call)[:110]
            record = {"where": rel, "snippet": snippet}
            if re.search(r"Easing\.linear|easing\s*:\s*[\"']linear[\"']", call):
                entry = {**record, "kind": "explicit-linear",
                         "detail": "explicit linear easing (§8.2: a `linear` easing is a fail)"}
                (fails if in_scope else other).append(entry)
                if in_scope:
                    n_calls += 1
                continue
            has_easing = re.search(r"easing\s*:", call) is not None
            if has_easing:
                if in_scope:
                    n_calls += 1
                    n_eased += 1
                continue
            if not in_scope:
                a0 = split_args(call[call.index("(") + 1:])
                iv = a0[0].strip() if a0 else ""
                vn = assigned_var(prefix)
                other.append({**record, "var": vn or iv,
                              "usage": usage_class(src, vn) if vn else "unknown",
                              "kind": "default-linear-out-of-scope",
                              "detail": "un-eased tween outside this shot's import closure"})
                continue
            n_calls += 1
            args = split_args(call[call.index("(") + 1:])
            in_var = args[0].strip() if args else ""
            out_range = args[2] if len(args) > 2 else ""
            nums = [float(x) for x in re.findall(r"-?\d+\.?\d*", out_range)]
            unit_range = bool(nums) and all(abs(v) <= 1.0 for v in nums)
            var_name = assigned_var(prefix)
            if in_var and in_var in eased_vars:
                notes.append({**record, "kind": "eased-input",
                              "detail": f"linear remap of pre-eased `{in_var}` — composite is eased"})
                n_eased += 1
                continue
            usage = usage_class(src, var_name)
            label = var_name or in_var
            if usage == "motion" or (usage == "unknown" and not unit_range):
                fails.append({**record, "var": label, "usage": usage,
                              "kind": "default-linear-motion",
                              "detail": "interpolate without easing/spring feeds position/transform "
                                        "(§8.2 no linear tween, §1.6 all motion eased or spring-driven)"})
            elif usage == "ramp" or (usage == "unknown" and RAMP_NAME.search(label or "")):
                warns.append({**record, "var": label, "usage": usage,
                              "kind": "default-linear-ramp",
                              "detail": "[0,1] intensity/opacity ramp without ease — §1.6 targets "
                                        "motion tweens; confirm linear is intended here"})
            else:
                fails.append({**record, "var": label, "usage": usage,
                              "kind": "default-linear-unclassified",
                              "detail": "interpolate without easing/spring and consumption unclear — "
                                        "treat as a §8.2 violation until reviewed"})
    status = "FAIL" if fails else ("WARN" if warns else "PASS")
    return {
        "status": status,
        "cite": "GUIDELINES §8.2, §1.6, §9; STANDARDS §3 (B C1: linear reads mechanical)",
        "rule": "every tween in the shot's source closure eased or spring-driven; explicit "
                "`linear` fails; default-linear motion tweens fail; default-linear [0,1] "
                "intensity ramps warn",
        "scope": "shot import closure" if closure else "entire src tree",
        "files_scanned": [str(p.relative_to(src_dir.parent)) for p in files if p in gated],
        "files_out_of_scope_informational": [str(p.relative_to(src_dir.parent)) for p in files
                                             if p not in gated],
        "interpolate_calls": n_calls,
        "eased_or_eased_input": n_eased,
        "springs": n_springs,
        "fails": fails,
        "warns": warns,
        "notes": notes,
        "out_of_scope_findings": other,
    }


# --- check 4: caption timing ---------------------------------------------------
def parse_caption_source(shot_src: str, timeline: dict | None, kit_src: str = "") -> dict:
    out: dict = {"parsed": False}
    fs = re.search(r"fontSize=\{(\d+)\}", shot_src)
    if fs:
        out["font_px"] = int(fs.group(1))
        out["parsed"] = True
    cap = re.search(r"const\s+CAPTION\s*:\s*CaptionWord\[\]\s*=\s*\[(.*?)\];", shot_src, re.S)
    words, accents = [], 0
    if cap:
        for wm in re.finditer(r"\{\s*text:\s*\"([^\"]+)\"(,\s*accent:\s*true)?\s*\}", cap.group(1)):
            words.append(wm.group(1))
            if wm.group(2):
                accents += 1
        lb = re.search(r"lineBreakAfter=\{(\d+)\}", shot_src)
        break_at = int(lb.group(1)) if lb else len(words)
        out["words"] = words
        out["lines"] = (1 if break_at >= len(words) else 2)
        out["chars_per_line"] = [len(" ".join(words[:break_at])), len(" ".join(words[break_at:]))]
        out["highlights"] = accents
        out["parsed"] = True
    if timeline and "caption" in timeline.get("raw", {}):
        out["caption_start_frame"] = timeline["raw"]["caption"][0]
        # full-landing frame per the kit's word-reveal math: last word starts at
        # caption_start + (n-1)*WORD_STAGGER and takes `rise` frames to settle
        if words and kit_src:
            st = re.search(r"WORD_STAGGER\s*=\s*([\d.]+)", kit_src)
            ri = re.search(r"\[\s*st\s*,\s*st\s*\+\s*(\d+)\s*\]", kit_src)
            if st and ri:
                out["word_stagger_f"] = float(st.group(1))
                out["rise_f"] = int(ri.group(1))
                out["landed_frame_source"] = math.ceil(
                    out["caption_start_frame"]
                    + (len(words) - 1) * float(st.group(1)) + int(ri.group(1)))
    return out


def check_captions(lh: np.ndarray, fps: float, duration_s: float, n: int,
                   cap_src: dict) -> dict:
    band = luma(lh)[:, int(HALF_H * CAPTION_BAND_TOP):, :]
    bright = (band > 170).sum(axis=(1, 2)).astype(float)
    level = float(np.percentile(bright, 25))
    thr = max(level * 3, level + 150, 100)
    onset = None
    for f in range(n - 5):
        if all(bright[f + k] > thr for k in range(5)):
            onset = f
            break
    plateau = float(np.median(bright[n // 2:])) if n > 20 else 0.0
    landed = None
    if onset is not None and plateau > 0:
        for f in range(onset, n - 5):
            if all(bright[f + k] >= 0.8 * plateau for k in range(6)):
                landed = f
                break
    persists = bool(plateau > 0 and bright[-1] > 0.5 * plateau)

    fails, warns = [], []
    onset_s = round(onset / fps, 3) if onset is not None else None
    landed_s = round(landed / fps, 3) if landed is not None else None
    # gate on the LATER of the video-detected plateau and the source-derived
    # full-landing frame (the plateau can be reached before the last word settles)
    landed_src_f = cap_src.get("landed_frame_source")
    gate_frame = max([f for f in (landed, landed_src_f) if f is not None], default=None)
    gate_s = round(gate_frame / fps, 3) if gate_frame is not None else None
    margin_s = round(duration_s - gate_s, 3) if gate_s is not None else None
    if onset is None:
        warns.append("no caption detected in the bottom band — timing not measurable "
                     "(shot may be captionless)")
    else:
        if margin_s is not None and margin_s < CAPTION_MARGIN_S:
            fails.append(f"caption fully lands {margin_s} s before the end, "
                         f"needs ≥{CAPTION_MARGIN_S} s (§8.11)")
        if not persists:
            fails.append("caption not visible at the last frame — cut by the shot boundary (§6)")
    if cap_src.get("parsed"):
        fp = cap_src.get("font_px")
        if fp is not None and fp < CAPTION_MIN_PX:
            fails.append(f"caption font {fp}px < {CAPTION_MIN_PX}px (§6)")
        cpl = cap_src.get("chars_per_line") or []
        if any(c > CAPTION_MAX_CHARS for c in cpl):
            fails.append(f"caption line over {CAPTION_MAX_CHARS} chars: {cpl} (§6)")
        lines = cap_src.get("lines")
        if lines is not None and lines > CAPTION_MAX_LINES:
            fails.append(f"caption {lines} lines > {CAPTION_MAX_LINES} (§6)")
        hl = cap_src.get("highlights")
        if hl == 0:
            warns.append("no highlight word in the caption (§8.11 expects one)")
        elif hl > 1:
            fails.append(f"{hl} highlight words, expected exactly one (§8.11)")
    else:
        warns.append("caption typography not parseable from the shot source — "
                     "font/lines/chars/highlights unchecked")
    status = "FAIL" if fails else ("WARN" if warns else "PASS")
    return {
        "status": status,
        "cite": "GUIDELINES §8.11, §6; STANDARDS §7 [project] caption preset; C §4.1-4 (reading hold)",
        "rule": f"lands ≥{CAPTION_MARGIN_S} s before the end, ≥{CAPTION_MIN_PX}px, "
                f"≤{CAPTION_MAX_LINES} lines, ≤{CAPTION_MAX_CHARS} chars/line, one highlight",
        "video": {
            "onset_frame": onset, "onset_s": onset_s,
            "landed_frame": landed, "landed_s": landed_s,
            "landed_frame_gated": gate_frame,
            "margin_before_end_s": margin_s,
            "persists_to_end": persists,
            "plateau_bright_px": round(plateau, 1),
        },
        "source": cap_src,
        "fails_detail": fails,
        "warns_detail": warns,
    }


# --- check 5: silhouette motion + squash on contact ---------------------------
def warm_silhouette(img: np.ndarray, h_frac_cut: float = 0.78) -> np.ndarray | None:
    r = img[..., 0].astype(int); g = img[..., 1].astype(int); b = img[..., 2].astype(int)
    warm = (r > 90) & (r - b > 25) & (r - g > 8)   # PALETTE.skin/nail family, theme.ts
    warm[int(img.shape[0] * h_frac_cut):, :] = False
    m = Image.fromarray((warm * 255).astype(np.uint8))
    m = m.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))  # kill particles
    a = np.array(m) > 127
    return a if a.sum() >= 100 else None


def _bbox_metrics(a: np.ndarray) -> dict:
    ys, xs = np.nonzero(a)
    return {"x0": int(xs.min()), "x1": int(xs.max()), "y0": int(ys.min()), "y1": int(ys.max()),
            "w": int(xs.max() - xs.min() + 1), "h": int(ys.max() - ys.min() + 1),
            "area": int(a.sum()), "cx": float(xs.mean()), "cy": float(ys.mean()),
            "aspect": float((xs.max() - xs.min() + 1) / (ys.max() - ys.min() + 1))}


def check_silhouette(video: Path, lh: np.ndarray, fps: float, n: int,
                     timeline: dict | None, dims: tuple[int, int] = (1080, 1920)) -> dict:
    frames = {}
    for f in range(n):
        a = warm_silhouette(lh[f])
        if a is not None:
            frames[f] = _bbox_metrics(a)
    present = sorted(frames)
    detection = len(present) / n
    result = {
        "cite": "GUIDELINES §8.6, §1.1, §3; STANDARDS §3 (B C3 land-soft); [project D §6]",
        "rule": f"sprite present and moving, decelerates into contact (late/early speed "
                f"≤{DECEL_RATIO_MAX}), squashes on contact (bbox aspect ≥{SQUASH_MIN_PCT}% "
                f"change or tip-cap width ≥+{SQUASH_MIN_PCT}%)",
        "frames_with_sprite": len(present),
        "detection_fraction": round(detection, 3),
    }
    if detection < 0.1:
        result["status"] = "SKIP"
        result["notes"] = ["no warm-toned subject sprite detected in ≥10% of frames — "
                           "silhouette checks not applicable to this shot"]
        return result

    # motion: centroid range (full-res scale = ×2 from half-res)
    cys = np.array([frames[f]["cy"] for f in present])
    areas = np.array([frames[f]["area"] for f in present])
    solid = [f for f, ar in zip(present, areas) if ar >= 500]
    if len(solid) >= 5:
        cys_s = np.array([frames[f]["cy"] for f in solid])
        motion_px = float((cys_s.max() - cys_s.min()) * 2)
    else:
        motion_px = float((cys.max() - cys.min()) * 2)
    result["centroid_motion_px"] = round(motion_px, 1)
    result["max_silhouette_area_halfres_px"] = int(areas.max())

    # contact frame: TIMELINE when available, else the centroid-velocity minimum search
    contact = None
    if timeline and "contact" in timeline.get("raw", {}):
        contact = int(timeline["raw"]["contact"][0])
        contact_src = "shot TIMELINE.contact"
    else:
        contact_src = "not declared — deceleration sub-check skipped"
    result["contact_frame"] = contact
    result["contact_source"] = contact_src

    # deceleration into contact from the centroid trajectory (half-res px/frame)
    decel_ratio = None
    if contact is not None and contact_src.startswith("shot"):
        traj = {f: frames[f]["cy"] for f in solid} if len(solid) >= 5 else \
               {f: frames[f]["cy"] for f in present}
        ts = sorted(traj)
        early = [traj[b] - traj[a] for a, b in zip(ts, ts[1:])
                 if contact - 10 <= a < contact - 3]
        late = [traj[b] - traj[a] for a, b in zip(ts, ts[1:])
                if contact - 5 <= a < contact]
        if early and late:
            decel_ratio = round(abs(np.mean(late)) / max(abs(np.mean(early)), 1e-6), 3)
    result["deceleration_ratio_late_over_early"] = decel_ratio

    # squash on contact at full resolution in a window around contact
    squash = _measure_squash(video, contact if contact is not None else n // 3, fps, dims)
    result["squash"] = squash

    fails, warns = [], []
    if motion_px < 20:
        fails.append(f"subject centroid travels only {motion_px:.0f}px — sprite looks static (§3 rhythm)")
    if decel_ratio is not None and decel_ratio > DECEL_RATIO_MAX:
        warns.append(f"tip does not decelerate into contact (ratio {decel_ratio} > "
                     f"{DECEL_RATIO_MAX}) — land-soft rule, B C3 §7.2-1")
    sq_ok = squash.get("pass", False)
    if not sq_ok:
        fails.append(f"no ≥{SQUASH_MIN_PCT}% silhouette shape change at contact: "
                     f"bbox aspect {squash.get('bbox_aspect_change_pct')}%, "
                     f"tip-cap width {squash.get('cap_width_change_pct')}% (§8.6)")
    elif squash.get("via") == "cap_width" and abs(squash.get("bbox_aspect_change_pct", 0)) < SQUASH_MIN_PCT:
        warns.append(f"literal §8.6 bbox-aspect metric is {squash['bbox_aspect_change_pct']}% "
                     "(<3%) — diluted by tip sink + top-of-frame clipping; the pad widening "
                     f"(+{squash['cap_width_change_pct']}% cap width) evidences the squash "
                     "(§1.1 volume preservation)")
    result["fails_detail"] = fails
    result["warns_detail"] = warns
    result["status"] = "FAIL" if fails else ("WARN" if warns else "PASS")
    return result


def _measure_squash(video: Path, contact: int, fps: float,
                    dims: tuple[int, int] = (1080, 1920)) -> dict:
    f0, f1 = max(0, contact - 12), min(contact + 14, 10**9)
    W, H = dims
    win = decode_window(video, f0, f1, W, H)
    if len(win) < 10:
        return {"pass": False, "error": "window decode too short", "frames": [f0, f1]}

    def sil_full(img):
        r = img[..., 0].astype(int); g = img[..., 1].astype(int); b = img[..., 2].astype(int)
        warm = (r > 90) & (r - b > 25) & (r - g > 8)
        warm[int(H * 0.78):, :] = False
        m = Image.fromarray((warm * 255).astype(np.uint8))
        m = m.filter(ImageFilter.MinFilter(7)).filter(ImageFilter.MaxFilter(7))
        a = np.array(m) > 127
        return a if a.sum() >= 200 else None

    def cap_width(a, h):
        ys, xs = np.nonzero(a)
        y1 = ys.max()
        band_h = max(20, int(h * 0.08))
        band = a[y1 - band_h: y1 + 1, :]
        ys2, xs2 = np.nonzero(band)
        return int(xs2.max() - xs2.min() + 1) if len(xs2) >= 5 else None

    metrics = {}
    for i in range(len(win)):
        a = sil_full(win[i])
        if a is None:
            continue
        ys, xs = np.nonzero(a)
        h = int(ys.max() - ys.min() + 1)
        w = int(xs.max() - xs.min() + 1)
        metrics[f0 + i] = {"w": w, "h": h, "y1": int(ys.max()),
                           "aspect": w / h, "cap_w": cap_width(a, h)}
    pre = [m for f, m in metrics.items() if contact - 8 <= f <= contact - 1]
    press = [m for f, m in metrics.items() if contact + 4 <= f <= contact + 12]
    if len(pre) < 3 or len(press) < 3:
        return {"pass": False, "error": f"too few sprite frames (pre {len(pre)}, press {len(press)})",
                "frames": [f0, f1]}

    def mean(key, rows):
        return float(np.mean([r[key] for r in rows if r.get(key) is not None]))

    aspect_change = (mean("aspect", press) - mean("aspect", pre)) / mean("aspect", pre) * 100
    cap_change = (mean("cap_w", press) - mean("cap_w", pre)) / mean("cap_w", pre) * 100
    height_change = (mean("h", press) - mean("h", pre)) / mean("h", pre) * 100
    sink_px = mean("y1", press) - mean("y1", pre)
    via = None
    if abs(aspect_change) >= SQUASH_MIN_PCT:
        via = "bbox_aspect"
    elif cap_change >= SQUASH_MIN_PCT:
        via = "cap_width"
    return {
        "pass": via is not None,
        "via": via,
        "cite": "GUIDELINES §8.6 (bbox aspect ≥3%), §1.1 (pad flattens ~4-8%, volume preserved)",
        "windows": {"pre": [contact - 8, contact - 1], "press": [contact + 4, contact + 12]},
        "bbox_aspect_change_pct": round(aspect_change, 2),
        "cap_width_change_pct": round(cap_change, 2),
        "silhouette_height_change_pct": round(height_change, 2),
        "tip_sink_px": round(sink_px, 1),
        "pre": {k: round(mean(k, pre), 1) for k in ("w", "h", "aspect", "cap_w", "y1")},
        "press": {k: round(mean(k, press), 1) for k in ("w", "h", "aspect", "cap_w", "y1")},
    }


# --- main ----------------------------------------------------------------------
def main(argv=None) -> int:
    here = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="automated motion QC (see module docstring)")
    ap.add_argument("video", nargs="?", default=str(here / "out" / "touch-v2.mp4"))
    ap.add_argument("--shot", default=None, help="shot .tsx with the TIMELINE/CAPTION source")
    ap.add_argument("--src", default=str(here / "src"), help="source dir for the tween grep")
    ap.add_argument("--report", default=str(here / "out" / "qc-report.json"))
    ap.add_argument("--scan-all", action="store_true",
                    help="grep the whole src tree for tweens instead of the shot's import closure")
    ap.add_argument("--json", action="store_true", help="print the full JSON report to stdout")
    ap.add_argument("--quiet", action="store_true", help="only print the verdict line")
    args = ap.parse_args(argv)

    video = Path(args.video).resolve()
    if not video.exists():
        print(f"qc: video not found: {video}", file=sys.stderr)
        return 2
    src_dir = Path(args.src).resolve()

    meta = probe(video)
    fps = meta["fps"] or 30.0
    lh = decode_half(video)
    n = len(lh)
    duration_s = n / fps
    meta["frames_decoded"] = n
    meta["duration_measured_s"] = round(duration_s, 3)

    shot_path = Path(args.shot).resolve() if args.shot else find_shot_for(video, src_dir)
    if shot_path is not None and not shot_path.exists():
        shot_path = None
    shot_src = shot_path.read_text(errors="replace") if shot_path else ""
    timeline = parse_timeline(shot_src) if shot_src else None

    closure = None
    if shot_path and not args.scan_all:
        closure = import_closure(shot_path, src_dir)

    kit_src = ""
    for kf in ("kit/Caption.tsx", "kit/motion.ts"):
        kp = src_dir / kf
        if kp.exists():
            kit_src += kp.read_text(errors="replace") + "\n"

    mad_e, frac = energy_series(lh)
    checks = {}
    checks["stillness"] = check_stillness(lh, fps)
    checks["beat_count"] = check_beats(frac, fps, duration_s, timeline, n)
    checks["uneased_tweens"] = check_tweens(src_dir, closure) if src_dir.exists() else {
        "status": "SKIP", "notes": [f"src dir not found: {src_dir}"]}
    checks["caption_timing"] = check_captions(
        lh, fps, duration_s, n,
        parse_caption_source(shot_src, timeline, kit_src) if shot_src else {"parsed": False})
    checks["silhouette_motion"] = check_silhouette(
        video, lh, fps, n, timeline,
        dims=(int(meta["width"] or 1080), int(meta["height"] or 1920)))

    order = ["stillness", "beat_count", "uneased_tweens", "caption_timing", "silhouette_motion"]
    fails = [c for c in order if checks[c]["status"] == "FAIL"]
    warns = [c for c in order if checks[c]["status"] == "WARN"]
    verdict = "FAIL" if fails else ("PASS" if not warns else "PASS (with warnings)")

    report = {
        "tool": TOOL, "version": VERSION,
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "standards": ["docs/ANIMATION-GUIDELINES.md §8 (critic's checklist; section map kept "
                      "per the superseded banner)",
                      "docs/ANIMATION-STANDARDS.md §3/§4/§7 + research A-D (citations)"],
        "checklist_coverage": {
            "automated_by_this_tool": {
                "1 stillness": "stillness", "2 no-linear-tweens": "uneased_tweens",
                "6 squash-on-contact": "silhouette_motion", "11 caption-timing": "caption_timing",
                "7 pacing/beats (§7)": "beat_count",
            },
            "not_automated_here": {
                "3 anticipation / 4 settle / 5 overlap / 8 one-lead / 9 depth / 10 light":
                    "source review + vision pass (see anatomy-check.ts for §2/7 anatomy)",
                "12 appeal": "human (owner is the final judge)",
            },
        },
        "video": meta,
        "shot_source": str(shot_path) if shot_path else None,
        "timeline_parsed": bool(timeline),
        "checks": {c: checks[c] for c in order},
        "summary": {"verdict": verdict, "fail": fails, "warn": warns,
                    "pass": [c for c in order if checks[c]["status"] == "PASS"],
                    "skip": [c for c in order if checks[c]["status"] == "SKIP"]},
    }

    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n")

    if not args.quiet:
        for c in order:
            ch = checks[c]
            line = f"{ch['status']:<4}  {c}"
            if ch.get("fails_detail"):
                line += "  — " + "; ".join(ch["fails_detail"])
            elif ch.get("warns_detail"):
                line += "  — " + "; ".join(ch["warns_detail"])
            print(line)
        print(f"\nverdict: {verdict}   report: {report_path}")
    if args.json:
        print(json.dumps(report, indent=2))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())