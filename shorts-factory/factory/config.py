"""Which settings file the factory runs on, read once at start.

Order: the file named by the environment variable SF_CONFIG, else config.local.json, else config.json (both next to ./sf).
A file may say "extends": "other.json" (or a list of them): it is read on top of those, key by key, nested blocks merged,
and a key set to null is removed. Relative paths are read from the file's own folder first, then from the factory's.
"""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ConfigError(RuntimeError):
    """The settings are wrong. Waiting will not fix it, so nothing retries it."""


def chosen():
    """The settings file this run reads."""
    named = os.environ.get("SF_CONFIG")
    if named:
        path = Path(named).expanduser()
        path = path if path.is_absolute() else Path.cwd() / path
        if not path.exists() and (ROOT / named).exists():
            path = ROOT / named
        if not path.exists():
            raise ConfigError(f"SF_CONFIG names {named}, which does not exist")
        return path.resolve()
    for name in ("config.local.json", "config.json"):
        if (ROOT / name).exists():
            return ROOT / name
    raise ConfigError(f"no settings: set SF_CONFIG, or put config.json in {ROOT}")


def merge(base, over):
    """over on top of base: nested blocks merged, anything else replaced, null removes the key."""
    out = dict(base)
    for k, v in over.items():
        if v is None:
            out.pop(k, None)
        elif isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


def read(path, seen=()):
    """One settings file with everything it extends folded in."""
    path = Path(path).resolve()
    if path in seen:
        raise ConfigError(f"settings extend each other in a circle: {' -> '.join(map(str, (*seen, path)))}")
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        raise ConfigError(f"settings file {path} does not exist") from None
    except ValueError as e:
        raise ConfigError(f"settings file {path} is not valid JSON: {e}") from None
    parents = data.pop("extends", None) or []
    base = {}
    for parent in [parents] if isinstance(parents, str) else parents:
        p = Path(os.path.expandvars(parent)).expanduser()
        if not p.is_absolute():
            p = path.parent / p if (path.parent / p).exists() else ROOT / p
        base = merge(base, read(p, (*seen, path)))
    return merge(base, data)


SOURCE = chosen()
CFG = read(SOURCE)  # one dict for the whole run; every module reads this same object
