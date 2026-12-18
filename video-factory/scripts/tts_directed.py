#!/usr/bin/env python3
"""Render a directed performance (performance.json) into per-scene 48 kHz WAVs.

    python3 scripts/tts_directed.py episodes/retry-loop-pilot --dry-run
    python3 scripts/tts_directed.py episodes/retry-loop-pilot
    python3 scripts/tts_directed.py episodes/retry-loop-pilot --only scene-02 --force

The performance file lives at ``<episode>/performance.json``; the WAVs land in
``<episode>/artifacts/<scene_id>.wav`` and the machine-readable report in
``<episode>/build/directed-manifest.json``.
"""

from __future__ import annotations

import argparse
import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from videofactory.audio import directed  # noqa: E402


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tts_directed.py",
        description=(
            "Synthesise one episode's performance.json in directed chunks "
            "(per-chunk speed, exact inserted pauses, content-addressed cache)."
        ),
        epilog=(
            "examples:\n"
            "  tts_directed.py episodes/retry-loop-pilot --dry-run\n"
            "  tts_directed.py episodes/retry-loop-pilot/performance.json --only scene-01\n"
            "  tts_directed.py episodes/retry-loop-pilot --force\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "target",
        help="episode directory, or the path to a performance.json",
    )
    parser.add_argument(
        "--only",
        action="append",
        metavar="SCENE",
        help="render only this scene_id (repeatable)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="re-synthesise every chunk and allow overwriting existing scene WAVs",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the exact npx commands and cache hits; write nothing",
    )
    parser.add_argument(
        "--engine",
        default=directed.HYPERFRAMES_ENGINE,
        help=f"engine name (registered: {', '.join(sorted(directed.ENGINES))})",
    )
    parser.add_argument(
        "--engine-pin",
        default=None,
        help=f"HyperFrames CLI pin (default: $HYPERFRAMES_CLI_PIN or {directed.DEFAULT_ENGINE_PIN})",
    )
    parser.add_argument(
        "--cache-dir",
        default=None,
        help="chunk cache directory (default: <repo>/.cache/tts-chunks)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print the manifest or dry-run plan as JSON instead of a summary",
    )
    return parser


def _resolve_target(parser: argparse.ArgumentParser, raw: str) -> tuple[Path, Path]:
    target = Path(raw)
    if target.is_dir():
        performance = target / "performance.json"
        episode = target
    elif target.is_file():
        performance = target
        episode = target.parent
    else:
        parser.error(f"target not found: {target}")
    if not performance.is_file():
        parser.error(f"performance manifest not found: {performance}")
    return performance, episode


def _print_dry_run(plan: dict) -> None:
    print("DRY RUN — no files will be written")
    print(
        f"episode: {plan['episode']}  voice: {plan['voice']}  "
        f"rate: {plan['sample_rate']} Hz  engine: {plan['engine']}"
    )
    for scene in plan["scenes"]:
        print(f"\n{scene['scene_id']}  ({len(scene['chunks'])} chunks)")
        for chunk in scene["chunks"]:
            state = "HIT " if chunk["cache_hit"] else "MISS"
            print(
                f"  chunk {chunk['index']:>2}  {state}  key {chunk['cache_key'][:12]}  "
                f"speed {chunk['speed']:.2f}  {len(chunk['text'].split())} words"
            )
            print(f"    {json.dumps(chunk['text'], ensure_ascii=False)}")
            print("    " + shlex.join(chunk["command"]))
    total = sum(len(scene["chunks"]) for scene in plan["scenes"])
    hits = sum(1 for scene in plan["scenes"] for chunk in scene["chunks"] if chunk["cache_hit"])
    print(f"\n{total} chunks: {hits} cache hits, {total - hits} would synthesise")


def _print_result(document: dict) -> None:
    for scene in document["scenes"]:
        print(
            f"{scene['scene_id']}: {len(scene['chunks'])} chunks, "
            f"{scene['cache_hits']} hit / {scene['cache_misses']} miss, "
            f"{scene['duration_s']:.3f} s -> {scene['wav']}"
        )
    totals = document["totals"]
    print(
        f"wrote {directed.BUILD_DIR}/{directed.MANIFEST_NAME}: "
        f"{totals['scenes']} scene(s), {totals['chunks']} chunks, "
        f"{totals['total_seconds']:.3f} s, "
        f"{totals['cache_hits']} hit / {totals['cache_misses']} miss"
    )


def main(argv=None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)

    performance_path, episode = _resolve_target(parser, args.target)
    try:
        performance = directed.load_performance(performance_path)
        document = directed.synthesize(
            performance,
            episode,
            engine=args.engine,
            cache_dir=args.cache_dir,
            force=args.force,
            dry_run=args.dry_run,
            only=args.only,
            engine_pin=args.engine_pin,
        )
    except directed.DirectedError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    for warning in document.get("warnings", []):
        print(f"warning: {warning}", file=sys.stderr)

    if args.json:
        print(json.dumps(document, indent=2, ensure_ascii=False))
    elif document.get("dry_run"):
        _print_dry_run(document)
    else:
        _print_result(document)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
