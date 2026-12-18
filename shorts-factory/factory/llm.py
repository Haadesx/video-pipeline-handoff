"""The only door to the model. Every stage calls ask(), ask_json() or look().

Which model answers is chosen in the settings (factory/backends.py, docs/BACKENDS.md), never in a stage.
"""
import base64
import json
import random
import re
import threading
import time
from datetime import datetime
from pathlib import Path

import requests

from . import backends
from .backends import ModelError, Offline
from .config import CFG, ROOT, SOURCE  # noqa: F401  (stages import CFG and ROOT from here)

PAID = ROOT / "logs/balance-charged"  # written when the provider drew on the owner's own money. Only the owner deletes it.


class BudgetSpent(ModelError):
    """The film's spending cap is reached. Callers finish with what they have."""


class RealMoney(BaseException):
    """The plan is used up and the owner's balance pays. Not an Exception on purpose: no stage may carry on past it."""


def charged():
    """What the owner must hear when their own money was taken, or ""."""
    return f"OpenCode took ${float(PAID.read_text()):.2f} from your own balance, so nothing runs until you delete {PAID}" if PAID.exists() else ""


def save(path, value):
    part = path.with_suffix(path.suffix + ".part")
    part.write_text(json.dumps(value, ensure_ascii=False, indent=1, default=str))
    part.replace(path)  # a half-written file never looks finished
    return value


def load(path):
    """What a file holds, or None when it is missing or damaged."""
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, ValueError):
        return None


def rows(path):
    """Every whole line of a .jsonl file. A line cut short by a kill or a full disk is skipped, never fatal."""
    found = []
    for line in path.read_text(errors="replace").splitlines() if path.exists() else []:
        try:
            found.append(json.loads(line))
        except ValueError:
            continue
    return found


def append(path, row):
    torn = path.exists() and path.read_bytes()[-1:] not in (b"", b"\n")  # do not glue a good row to a broken one
    with path.open("a") as f:
        f.write("\n" * torn + json.dumps(row, ensure_ascii=False) + "\n")


class Ledger:
    """What one film has cost so far, at list price, even when a subscription pays."""

    def __init__(self, path=None, cap=None):
        self.path, self.cap, self.lock = path, cap, threading.Lock()
        self.usd = self.calls = 0
        for row in rows(path) if path else []:  # a resumed film keeps its earlier spend
            self.usd += row["usd"]
            self.calls += 1

    def check(self):
        if PAID.exists():
            raise RealMoney(charged())
        if self.cap and self.usd >= self.cap:
            raise BudgetSpent(f"film reached its ${self.cap:.2f} cap")

    def add(self, stage, usage, seconds):
        price = backends.spec("llm").get("usd_per_million") or dict(input=0, cached=0, output=0)  # a server of your own costs nothing per token
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        fresh = (usage.get("prompt_tokens") or 0) - cached
        out = usage.get("completion_tokens") or 0
        usd = (usage.get("opencode") or {}).get("list_cost")  # the provider's own figure, which knows the hours when it charges double
        if usd is None:
            usd = (fresh * price["input"] + cached * price["cached"] + out * price["output"]) / 1e6
        row = dict(stage=stage, seconds=round(seconds, 1), fresh=fresh, cached=cached, out=out, usd=round(usd, 6))
        with self.lock:
            self.usd += usd
            self.calls += 1
            if usage.get("cost"):  # a file, because the next film, the next night and ./sf resume must all know
                PAID.write_text(str((float(PAID.read_text()) if PAID.exists() else 0) + usage["cost"]))
            if self.path:
                append(self.path, row)


ledger = Ledger()
_slots, _slots_lock = {}, threading.Lock()


def slots(backend):
    """How many requests may wait on one backend at once: its own "parallel" setting."""
    with _slots_lock:
        return _slots.setdefault(id(backend), threading.BoundedSemaphore(int(getattr(backend, "parallel", 4))))


def use_ledger(path, cap):
    global ledger
    ledger = Ledger(path, cap)


def model_name():
    """Which model wrote this film, for its report."""
    try:
        return backends.llm().label()
    except Exception:  # a report is never lost over its label
        return "unknown"


def _token():
    return backends.llm().token()


def down(error):
    """Is it the provider and not this film? Asked after a failure, because stages turn a dead line into "no usable take"."""
    if not isinstance(error, ModelError) or isinstance(error, (BudgetSpent, Offline)):
        return False
    b = backends.llm()
    try:
        usage = b.complete("probe", [{"role": "user", "content": "Say OK."}], 1000, 0, "none", 60, _token())[1]
        ledger.add("probe", usage, 0)
        return False
    except Offline:
        return False
    except (requests.RequestException, ModelError, ValueError, backends.ConfigError):
        return True


def serious(error):
    """Raises again what no stage can heal: the money is spent, or the line is dead. Anything else is one reply's trouble."""
    if isinstance(error, BudgetSpent) or down(error):
        raise error


def used_up():
    """Which limit of the plan is reached and until when, or "". Only a backend with usage_meter has a meter (OpenCode's, free to ask).
    A reply that costs real money is noticed too, but only after it did."""
    try:
        s = backends.spec("llm")
        if not s.get("usage_meter"):
            return ""
        b = backends.llm()
        r = requests.get(b.base_url + "/usage", headers=b.auth(_token()), timeout=30)
        full = [(datetime.fromisoformat(m["resetsAt"]).astimezone(), name) for name, m in r.json()["usage"].items() if m["status"] != "ok"]
    except (requests.RequestException, ModelError, ValueError, KeyError, TypeError, AttributeError, backends.ConfigError):
        return ""
    if not full:
        return ""
    when, name = max(full)
    return f"your plan's {name.replace('rolling', '5-hour')} limit is reached until {when:%A %d %B, %H:%M}"


def ask(stage, prompt, system="", images=(), max_tokens=32000, temperature=0.6, effort=None, tries=4, limit=900):
    """Return the model's reply text. With images it goes to the vision backend, else to the text one.
    Retries hiccups; raises ModelError only when all tries fail, at once when the backend cannot answer here (Offline)."""
    content = prompt
    if images:
        content = [{"type": "text", "text": prompt}]
        for p in images:
            kind = "jpeg" if str(p).endswith((".jpg", ".jpeg")) else "png"
            data = base64.b64encode(Path(p).read_bytes()).decode()
            content.append({"type": "image_url", "image_url": {"url": f"data:image/{kind};base64,{data}"}})
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": content}]
    b = backends.vision() if images else backends.llm()
    tries = int(getattr(b, "retries", None) or tries)
    error, attempt, asked = None, 0, time.time()
    while attempt < tries:
        attempt += 1
        start = time.time()
        try:
            with slots(b):
                ledger.check()  # asked after the queue: the money may have run out while this call waited
                text, usage, finish = b.complete(stage, messages, max_tokens, temperature, effort, limit, b.token())
        except (BudgetSpent, Offline, backends.ConfigError):
            raise
        except (requests.RequestException, ModelError, ValueError) as e:
            error = e
            if getattr(e, "usage", None):
                ledger.add(stage, e.usage, time.time() - start)
            if "HTTP 429" in str(e) and time.time() - asked < 900:  # busy is not broken: wait for a turn
                attempt -= 1
                time.sleep(random.uniform(4, 15))
            elif attempt < tries:
                time.sleep(min(60, 2 * 2 ** attempt))
            continue
        ledger.add(stage, usage, time.time() - start)
        if text and finish != "length":
            return text
        error = ModelError(f"empty or cut-off reply ({finish})")
        max_tokens = min(64000, max_tokens * 2)
    raise ModelError(f"{stage}: {error}")


def look(stage, prompt, images, **kw):
    """ask() with pictures: the critic. Goes to backends.vision; when that is none it raises Offline at once."""
    return ask(stage, prompt, images=images, **kw)


def _parse(text):
    text = re.sub(r"^```\w*\n|\n```$", "", text.strip())
    at = min((i for i in (text.find("{"), text.find("[")) if i >= 0), default=-1)
    if at < 0:
        raise ValueError("no JSON in reply")
    found = []
    while not found or text[at:at + 1] == "{":  # what follows in other brackets is a remark
        value, end = json.JSONDecoder(strict=False).raw_decode(text, at)
        found.append(value)
        at = re.compile(r"[\s,]*").match(text, end).end()
    return found if len(found) > 1 else found[0]  # half the time the model writes a list row by row and forgets the brackets


def many(v):
    """A list, also when the model sent its only item without the brackets."""
    return [v] if isinstance(v, (dict, str)) else v or []


def ask_json(stage, prompt, check=None, rows=False, **kw):
    """ask() for data. `check(value)` may raise ValueError; the message goes back to the model once or twice. `rows`: a list is wanted, also when it has one row.
    With images=... it is a look() and goes to the vision backend."""
    note = ""
    for _ in range(3):
        reply = ask(stage, prompt + "\n\nReply with JSON only." + note, **kw)
        try:
            value = _parse(reply)
            if rows:
                value = many(value)
            if check:
                check(value)
            return value
        except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
            note = f"\n\nYour previous reply could not be used: {type(e).__name__}: {e}. Return the corrected JSON, complete."
    raise ModelError(f"{stage}: unusable JSON after 3 replies ({note[-200:]})")
