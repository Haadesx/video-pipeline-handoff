"""Command line interface for the Video Factory (TASKS.md T1)."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from . import config
from . import manifest as mf
from . import stages as st
from .config import ConfigError, load_config, run_doctor

EXIT_OK = 0
EXIT_ERROR = 1

# Populated by the stage implementations (T2+). Empty in T1: `vf run` reports
# NOT_IMPLEMENTED for the first stage that actually needs to execute.
RUNNERS: dict = {}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vf",
        description="Video Factory — local-first video production",
        epilog=f"stages: {' -> '.join(config.STAGE_ORDER)}",
    )
    parser.add_argument("--version", action="version", version=f"vf {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="check external dependencies").set_defaults(func=_cmd_doctor)

    episode = sub.add_parser("episode", help="episode operations")
    episode_sub = episode.add_subparsers(dest="episode_command", required=True)
    new = episode_sub.add_parser("new", help="create an episode")
    new.add_argument("slug")
    new.add_argument("--topic", default="")
    new.set_defaults(func=_cmd_episode_new)

    status = sub.add_parser("status", help="show the stage table")
    status.add_argument("slug")
    status.add_argument("--cost", action="store_true", help="show per-episode and cumulative cost")
    status.set_defaults(func=_cmd_status)

    run = sub.add_parser("run", help="run stages")
    run.add_argument("slug")
    run.add_argument("--dry-run", action="store_true", dest="dry_run")
    run.add_argument("--from", dest="from_stage", metavar="STAGE")
    run.add_argument("--force", action="append", default=[], metavar="STAGE")
    run.add_argument("--preset", choices=("draft", "final"))
    run.set_defaults(func=_cmd_run)
    return parser


def main(argv=None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ConfigError, mf.ManifestError, st.StageError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR


# --- commands -------------------------------------------------------------


def _cmd_doctor(args) -> int:
    results = run_doctor()
    width = max(len(result.name) for result in results)
    for result in results:
        flag = "ok" if result.ok else ("FAIL" if result.required else "warn")
        print(f"{flag:<5} {result.name:<{width}}  {result.detail}")

    missing = [r.name for r in results if r.required and not r.ok]
    if missing:
        print(f"missing required: {', '.join(missing)}", file=sys.stderr)
        return EXIT_ERROR

    required = sum(1 for result in results if result.required)
    optional_missing = [result.name for result in results if not result.required and not result.ok]
    summary = f"{required} required dependencies present"
    if optional_missing:
        summary += f"; optional missing: {', '.join(optional_missing)}"
    print(summary)
    return EXIT_OK


def _cmd_episode_new(args) -> int:
    cfg = load_config()
    path, _ = mf.create_episode(
        cfg.episodes_dir,
        args.slug,
        args.topic or "",
        cfg.stages,
        spec=mf.default_spec(fps=cfg.fps),
        schema=mf.load_schema(cfg.schema_path),
    )
    print(f"created {path / mf.MANIFEST_NAME}")
    print(f"stages: {' -> '.join(cfg.stages)}")
    return EXIT_OK


def _cmd_status(args) -> int:
    cfg = load_config()
    episode, manifest = _open_episode(cfg, args.slug)
    try:
        with mf.EpisodeLock(episode):
            transitions = mf.refresh(episode, manifest, order=cfg.stages, timeout_s=cfg.stage_timeout_s)
            if transitions:
                mf.save_manifest(episode, manifest)
    except mf.EpisodeLocked:
        # A run owns the episode: report from memory, do not write behind its back.
        mf.refresh(episode, manifest, order=cfg.stages, timeout_s=cfg.stage_timeout_s)

    print(f"episode: {manifest['slug']}  topic: {manifest['topic'] or '-'}")
    print(f"preset: {manifest['spec']['preset']} ({cfg.preset_quality(manifest['spec']['preset'])})")
    print()
    print(f"{'STAGE':<10} {'STATUS':<9} {'ATTEMPTS':>8}  {'ARTIFACT':<30} {'COST':>9}")
    for stage, entry in manifest["stages"].items():
        artifact = entry.get("artifact") or "-"
        cost = float(entry.get("cost_usd") or 0.0)
        print(f"{stage:<10} {entry['status']:<9} {entry['attempts']:>8}  {artifact:<30} ${cost:>8.4f}")

    total = mf.spend(manifest)
    print()
    print(f"spend: ${total:.4f}  remaining budget: ${st.remaining_budget(cfg, total):.4f} of ${cfg.budget_per_video:.2f}")
    if args.cost:
        cumulative = mf.cumulative_spend(cfg.episodes_dir)
        print(f"cumulative across episodes: ${cumulative:.4f}  mode: {cfg.mode}")
    return EXIT_OK


def _cmd_run(args) -> int:
    cfg = load_config()
    episode, manifest = _open_episode(cfg, args.slug)
    report = st.run_episode(
        cfg,
        episode,
        manifest,
        RUNNERS,
        start=args.from_stage,
        force=tuple(args.force),
        preset=args.preset,
        dry_run=args.dry_run,
    )
    _print_plan(cfg, manifest, report, dry_run=args.dry_run)
    return EXIT_OK


# --- helpers --------------------------------------------------------------


def _open_episode(cfg, slug: str):
    episode = cfg.episodes_dir / slug
    if not episode.is_dir():
        raise mf.ManifestError(
            f"unknown episode {slug!r}: {episode} does not exist "
            f"(create it with: vf episode new {slug})"
        )
    return episode, mf.load_manifest(episode, schema=mf.load_schema(cfg.schema_path))


def _print_plan(cfg, manifest: dict, report: st.RunReport, *, dry_run: bool) -> None:
    print(f"episode: {manifest['slug']}  preset: {manifest['spec']['preset']} "
          f"({cfg.preset_quality(manifest['spec']['preset'])})")
    print(f"{'STAGE':<10} {'ACTION':<7} {'STATUS':<9} {'PROVIDER':<22} {'EST. COST':>10}")
    for row in report.rows:
        print(f"{row.stage:<10} {row.action:<7} {row.status:<9} {row.provider:<22} ${row.estimated_cost_usd:>9.4f}")
    print(f"estimated cost: ${report.estimated_cost_usd:.4f}   "
          f"remaining budget: ${st.remaining_budget(cfg, mf.spend(manifest)):.4f}")
    if dry_run:
        print("dry run: no stage executed; only manifest.json written")
    else:
        print(f"executed: {', '.join(report.executed) or '-'}")
        print(f"skipped (already done): {len(report.skipped)}")
