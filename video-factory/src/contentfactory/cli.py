"""`cf` command line: doctor, new, run, status, list, approvals, bench, report.

Exit codes are part of the contract: 0 ok, 2 blocked by policy, 3 failed.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from .config import ConfigError, CredentialError, load, load_channel, repo_root, resolve_key
from .contracts import CFError, PolicyError, STAGES
from . import pilot
from .pipeline import PipelineError, run_episode
from .state import Store, utcnow

# Late-bound probes keep `cf doctor` testable without executing anything.
which = shutil.which


@dataclass(frozen=True)
class Check:
    name: str
    status: str  # "ok" | "warn" | "FAIL"
    detail: str


def _one_line(value: Any) -> str:
    return " ".join(str(value).split())[:300]


def _write_json(path: Path, document: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(document, indent=2, ensure_ascii=False, default=str) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _run(cmd: list[str], timeout: int = 30) -> tuple[int, str]:
    try:
        completed = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, _one_line(exc)
    return completed.returncode, _one_line(completed.stdout or completed.stderr or "")


def _http_ok(url: str, timeout: float = 2.0) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            body = response.read(2000).decode("utf-8", "replace")
            return True, _one_line(body) or f"HTTP {response.status}"
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return False, _one_line(exc)


def _tailnet_ok(cfg: Mapping[str, Any]) -> tuple[bool, str]:
    provider = ((cfg.get("providers") or {}).get("ollama") or {})
    url = provider.get("base_url") if isinstance(provider, Mapping) else None
    if not url:
        return False, "no ollama provider configured"
    parsed = urllib.parse.urlsplit(str(url))
    if not parsed.hostname:
        return False, f"cannot parse {url!r}"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        with socket.create_connection((parsed.hostname, port), timeout=1.5):
            return True, f"{parsed.hostname}:{port} reachable"
    except OSError as exc:
        return False, _one_line(exc)


def _key_len(entry: Mapping[str, Any]) -> int:
    key = resolve_key(entry)
    return len(key) if key else 0


def _find_kokoro() -> Path | None:
    candidates: list[Path] = []
    explicit = os.environ.get("KOKORO_MODEL")
    if explicit:
        candidates.append(Path(explicit).expanduser())
    caches = [Path.home() / ".cache" / "hyperframes"]
    configured = os.environ.get("HYPERFRAMES_CACHE_DIR")
    if configured:
        caches.insert(0, Path(configured).expanduser())
    try:
        caches.append(repo_root() / ".cache" / "hyperframes")
    except CFError:
        pass
    for cache in caches:
        candidates.append(cache / "kokoro-v1.0.onnx")
        candidates.append(cache / "tts" / "models" / "kokoro-v1.0.onnx")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _disk_free(root: Path) -> int:
    return shutil.disk_usage(root).free


def doctor_checks(cfg: Mapping[str, Any]) -> list[Check]:
    checks: list[Check] = []

    checks.append(Check("python", "ok", f"{sys.version.split()[0]} ({sys.executable})"))

    for name in ("ffmpeg", "node", "yt-dlp"):
        path = which(name)
        checks.append(Check(name, "ok" if path else "FAIL", path or "not found on PATH"))

    code, output = _run(["npx", "--yes", "hyperframes@0.7.63", "--version"], timeout=120)
    pinned = code == 0 and "0.7.63" in output
    checks.append(
        Check("hyperframes", "ok" if pinned else "FAIL", output if output else f"exit {code}")
    )

    whisper = which("whisper-cli")
    if not whisper and Path("/opt/homebrew/bin/whisper-cli").is_file():
        whisper = "/opt/homebrew/bin/whisper-cli"
    checks.append(Check("whisper-cli", "ok" if whisper else "FAIL", whisper or "not found"))

    kokoro = _find_kokoro()
    checks.append(Check("kokoro", "ok" if kokoro else "warn", str(kokoro) if kokoro else "model not found"))

    hindsight = (cfg.get("hindsight") or {}).get("base_url", "http://127.0.0.1:8888")
    healthy, detail = _http_ok(str(hindsight).rstrip("/") + "/health")
    checks.append(Check("hindsight", "ok" if healthy else "warn", detail))

    providers = cfg.get("providers") or {}
    default = providers.get("default")
    entry = providers.get(default) if isinstance(providers, Mapping) else None
    try:
        length = _key_len(entry) if isinstance(entry, Mapping) else 0
        status = "ok" if length else "warn"
        detail = f"{length} chars" if length else "keyless"
    except CFError as exc:
        status, detail = "FAIL", _one_line(exc)
    checks.append(Check(f"{default} token", status, detail))

    telegram = os.environ.get("CF_TELEGRAM_BOT_TOKEN")
    checks.append(
        Check(
            "telegram token",
            "ok" if telegram else "warn",
            f"{len(telegram)} chars" if telegram else "not set (optional)",
        )
    )

    reachable, detail = _tailnet_ok(cfg)
    checks.append(Check("ai-rig tailnet", "ok" if reachable else "warn", detail))

    try:
        free = _disk_free(Path(cfg.get("root", ".")))
    except OSError as exc:
        checks.append(Check("disk", "warn", _one_line(exc)))
    else:
        gib = free / 1024**3
        checks.append(
            Check("disk", "ok" if gib >= 5 else "warn", f"{gib:.1f} GiB free at {cfg.get('root', '.')}")
        )
    return checks


# --- commands -------------------------------------------------------------


def cmd_doctor(args: argparse.Namespace) -> int:
    cfg = load()
    checks = doctor_checks(cfg)
    for check in checks:
        print(f"{check.status:<5} {check.name:<16} {check.detail}")
    return 3 if any(check.status == "FAIL" for check in checks) else 0


def cmd_new(args: argparse.Namespace) -> int:
    cfg = load()
    channel = load_channel(args.channel)
    renderer = args.renderer or (cfg.get("render") or {}).get("default") or "hyperframes"
    allowed = ((channel.get("renderers") or {}).get("order") or [])
    if allowed and renderer not in allowed:
        raise ConfigError(
            f"renderer {renderer!r} is not supported by channel {args.channel!r}; "
            f"choose one of: {', '.join(allowed)}"
        )
    fmt = channel.get("format") or {}
    spec = {key: fmt[key] for key in ("aspect", "fps", "width", "height", "min_seconds", "max_seconds") if key in fmt}
    store = Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])
    try:
        episode = store.create_episode(
            args.slug,
            args.channel,
            args.topic,
            renderer,
            spec,
            force_topic=args.force_topic,
        )
    finally:
        store.close()
    print(f"created episode {episode['slug']} ({episode['channel']}, {renderer}) at {episode['episode_dir']}")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    report = run_episode(args.slug, from_stage=args.from_stage, force=args.force or (), dry_run=args.dry_run)
    if args.dry_run:
        return 0
    executed = ", ".join(report["executed"]) or "-"
    skipped = ", ".join(report["skipped"]) or "-"
    print(f"executed: {executed}")
    print(f"skipped:  {skipped}")
    print(f"cost:     ${report['cost']:.4f}")
    if report["failed"]:
        print(f"error: failed stage(s): {', '.join(report['failed'])}", file=sys.stderr)
        return 3
    return 0


def _print_episode_table(episode: Mapping[str, Any], history: list[Mapping[str, Any]]) -> None:
    latest: dict[str, Mapping[str, Any]] = {}
    for row in history:
        latest[row["stage"]] = row
    print(f"{episode['slug']}  channel={episode['channel']}  status={episode['status']}  renderer={episode['renderer']}")
    print(f"{'stage':<12}{'status':<12}{'attempt':>8}{'cost':>10}  artifact")
    for stage in STAGES:
        row = latest.get(stage)
        status = row["status"] if row else "pending"
        attempt = row["attempt"] if row else 0
        cost = float(row["cost_usd"]) if row else 0.0
        artifact = (row.get("artifact") if row else None) or "-"
        print(f"{stage:<12}{status:<12}{attempt:>8}{cost:>10.4f}  {artifact}")


def cmd_status(args: argparse.Namespace) -> int:
    if not args.slug:
        return cmd_list(args)
    cfg = load()
    store = Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])
    try:
        episode = store.get(args.slug)
        history = store.history(args.slug)
    finally:
        store.close()
    _print_episode_table(episode, history)
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    cfg = load()
    store = Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])
    try:
        episodes = store.list_episodes()
    finally:
        store.close()
    if not episodes:
        print("no episodes")
        return 0
    print(f"{'slug':<24}{'channel':<20}{'status':<12}topic")
    for episode in episodes:
        print(f"{episode['slug']:<24}{episode['channel']:<20}{episode['status']:<12}{episode['topic']}")
    return 0


def _approval_module():
    try:
        return importlib.import_module("contentfactory.approval")
    except ModuleNotFoundError as exc:
        if exc.name and exc.name.startswith("contentfactory.approval"):
            return None
        raise


def _decide(args: argparse.Namespace, decision: str) -> int:
    cfg = load()
    store = Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])
    try:
        store.get(args.slug)  # fail early with a useful message
        module = _approval_module()
        decide = getattr(module, "decide", None) if module is not None else None
        if callable(decide):
            # contentfactory.approval owns the request.json receipt; its signature
            # is decide(episode_dir, approve: bool, note: str).
            decide(store.episode_dir(args.slug), decision == "approved", note=args.note or "")
        else:
            video_sha = args.video_sha
            if video_sha is None:
                pending = store.latest_approval(args.slug)
                video_sha = pending["video_sha"] if pending else ""
            if not store.latest_approval(args.slug):
                store.request_approval(args.slug, video_sha, note=args.note)
            store.decide_approval(args.slug, video_sha, decision, note=args.note)
            _write_json(
                store.episode_dir(args.slug) / "approval" / "decision.json",
                {
                    "slug": args.slug,
                    "video_sha": video_sha,
                    "status": decision,
                    "note": args.note,
                    "decided_at": utcnow(),
                },
            )
    finally:
        store.close()
    print(f"{decision}: {args.slug}")
    return 0


def cmd_approve(args: argparse.Namespace) -> int:
    return _decide(args, "approved")


def cmd_reject(args: argparse.Namespace) -> int:
    return _decide(args, "rejected")


def _wall_seconds(row: Mapping[str, Any]) -> float:
    start, end = row.get("started_at"), row.get("finished_at")
    if not start or not end:
        return 0.0
    try:
        first = datetime.fromisoformat(str(start).replace("Z", "+00:00"))
        last = datetime.fromisoformat(str(end).replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if first.tzinfo is None:
        first = first.replace(tzinfo=timezone.utc)
    if last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    return round(max((last - first).total_seconds(), 0.0), 3)


def cmd_bench(args: argparse.Namespace) -> int:
    cfg = load()
    store = Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])
    try:
        if args.slug:
            episodes = [store.get(args.slug)]
        else:
            episodes = store.list_episodes()
        stages: list[dict[str, Any]] = []
        for episode in episodes:
            llm = store.llm_by_stage(episode["slug"])
            for row in store.history(episode["slug"]):
                usage = llm.get(row["stage"], {})
                stages.append(
                    {
                        "episode": episode["slug"],
                        "stage": row["stage"],
                        "attempt": row["attempt"],
                        "status": row["status"],
                        "wall_s": _wall_seconds(row),
                        "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                        "completion_tokens": int(usage.get("completion_tokens", 0)),
                        "cost_usd": float(row["cost_usd"]),
                        "artifact": row.get("artifact"),
                    }
                )
        report = {
            "generated_at": utcnow(),
            "episode": args.slug,
            "stages": stages,
            "total_cost_usd": round(sum(item["cost_usd"] for item in stages), 6),
        }
        if args.slug:
            target = store.episode_dir(args.slug) / "bench" / "report.json"
        else:
            target = Path(cfg["factory"]["data_dir"]) / "bench" / "report.json"
        _write_json(target, report)
    finally:
        store.close()

    print(f"{'stage':<12}{'status':<10}{'wall_s':>9}{'prompt':>9}{'completion':>12}{'cost':>9}")
    for item in stages:
        print(
            f"{item['stage']:<12}{item['status']:<10}{item['wall_s']:>9.3f}"
            f"{item['prompt_tokens']:>9}{item['completion_tokens']:>12}{item['cost_usd']:>9.4f}"
        )
    print(f"report: {target}")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    cfg = load()
    store = Store(cfg["factory"]["db_path"], episodes_dir=cfg["factory"]["episodes_dir"])
    try:
        limit = float((cfg.get("budget") or {}).get("per_video_usd", 0.0))
        if args.slug:
            episode = store.get(args.slug)
            history = store.history(args.slug)
            spent = store.budget_spent(args.slug)
            statuses: dict[str, int] = {}
            for row in history:
                statuses[row["status"]] = statuses.get(row["status"], 0) + 1
            print(f"episode: {episode['slug']}")
            print(f"channel: {episode['channel']}")
            print(f"status:  {episode['status']}")
            print(f"topic:   {episode['topic']}")
            print(f"stages:  {', '.join(f'{key}={value}' for key, value in sorted(statuses.items())) or '-'}")
            print(f"budget:  ${spent:.4f} of ${limit:.2f} (hard_stop={bool((cfg.get('budget') or {}).get('hard_stop'))})")
            print(f"cost:    ${sum(float(row['cost_usd']) for row in history):.4f}")
        else:
            episodes = store.list_episodes()
            counts: dict[str, int] = {}
            for episode in episodes:
                counts[episode["status"]] = counts.get(episode["status"], 0) + 1
            print(f"episodes: {len(episodes)}")
            print(f"statuses: {', '.join(f'{key}={value}' for key, value in sorted(counts.items())) or '-'}")
            print(f"budget:   ${limit:.2f} per video")
    finally:
        store.close()
    return 0


def cmd_pilot(args: argparse.Namespace) -> int:
    report = pilot.run(args.slug, args.channel, args.renderer, args.research)
    print(f"pilot {args.slug}: {len(report['executed'])} executed, {len(report['skipped'])} reused")
    print(f"request: {report['request']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cf", description="Content Factory autonomous layer")
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor = subparsers.add_parser("doctor", help="check local dependencies")
    doctor.set_defaults(func=cmd_doctor)

    new = subparsers.add_parser("new", help="create an episode")
    new.add_argument("slug")
    new.add_argument("--channel", default="tech-explainers")
    new.add_argument("--renderer", default=None)
    new.add_argument("--topic", required=True)
    new.add_argument("--force-topic", action="store_true", dest="force_topic")
    new.set_defaults(func=cmd_new)

    run = subparsers.add_parser("run", help="run an episode")
    run.add_argument("slug")
    run.add_argument("--from", dest="from_stage", choices=STAGES, default=None)
    run.add_argument("--force", action="append", choices=STAGES, default=[])
    run.add_argument("--dry-run", action="store_true", dest="dry_run")
    run.set_defaults(func=cmd_run)

    status = subparsers.add_parser("status", help="show stage state")
    status.add_argument("slug", nargs="?")
    status.set_defaults(func=cmd_status)

    listing = subparsers.add_parser("list", help="list episodes")
    listing.set_defaults(func=cmd_list)

    approve = subparsers.add_parser("approve", help="approve an episode")
    approve.add_argument("slug")
    approve.add_argument("--note", default=None)
    approve.add_argument("--video-sha", default=None, dest="video_sha")
    approve.set_defaults(func=cmd_approve)

    reject = subparsers.add_parser("reject", help="reject an episode")
    reject.add_argument("slug")
    reject.add_argument("--note", default=None)
    reject.add_argument("--video-sha", default=None, dest="video_sha")
    reject.set_defaults(func=cmd_reject)

    bench = subparsers.add_parser("bench", help="write a benchmark report")
    bench.add_argument("slug", nargs="?")
    bench.set_defaults(func=cmd_bench)

    report = subparsers.add_parser("report", help="print an episode summary")
    report.add_argument("slug", nargs="?")
    report.set_defaults(func=cmd_report)

    pilot_cmd = subparsers.add_parser("pilot", help="run a local-only pilot through verification and local review")
    pilot_cmd.add_argument("slug")
    pilot_cmd.add_argument("--channel", default="tech-explainers")
    pilot_cmd.add_argument("--renderer", default="hyperframes")
    pilot_cmd.add_argument("--research", default=None, metavar="PATH")
    pilot_cmd.set_defaults(func=cmd_pilot)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except pilot.PilotHeld as exc:
        print(f"held: {_one_line(exc)}", file=sys.stderr)
        return 2
    except PolicyError as exc:
        print(f"blocked: {_one_line(exc)}", file=sys.stderr)
        return 2
    except (CFError, PipelineError, CredentialError) as exc:
        print(f"error: {_one_line(exc)}", file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
