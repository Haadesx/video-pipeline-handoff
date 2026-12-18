"""The only door to the model. Every stage calls ask(), ask_json() or look().

Swapping the model means editing config.json, never a stage.
"""
import base64
import json
import random
import re
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
CFG = json.loads((ROOT / "config.json").read_text())
PAID = ROOT / "logs/balance-charged"  # written when the provider drew on the owner's own money. Only the owner deletes it.


class ModelError(RuntimeError):
    pass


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
        price = CFG["model"]["usd_per_million"]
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
_key = {"value": None, "until": 0}
_key_lock = threading.Lock()
_slots = threading.BoundedSemaphore(CFG["model"]["parallel"])


def use_ledger(path, cap):
    global ledger
    ledger = Ledger(path, cap)


def _token():
    with _key_lock:
        if time.time() > _key["until"]:
            try:
                done = subprocess.run(CFG["model"]["key_cmd"], capture_output=True, text=True, timeout=60)
                _key.update(value=json.loads(done.stdout)["access_token"], until=time.time() + 600)
            except (subprocess.TimeoutExpired, OSError, ValueError, KeyError) as e:  # an outage like any other; never show its output
                raise ModelError(f"the model sign-in command failed ({type(e).__name__}); run it by hand to see why") from None
        return _key["value"]


def _stream(messages, max_tokens, temperature, effort, limit):
    """One request, streamed, so a long think never trips an idle timeout."""
    m = CFG["model"]
    body = dict(model=m["name"], messages=messages, max_tokens=max_tokens, temperature=temperature,
                stream=True, stream_options={"include_usage": True})
    if effort:
        body["reasoning_effort"] = effort
    headers = {**m["headers"], "Authorization": f"Bearer {_token()}"}
    text, usage, finish, began, heard = [], {}, None, time.time(), 0
    # 150 s is the longest silence allowed between chunks, not the length of the reply
    with requests.post(m["base_url"] + "/chat/completions", json=body, headers=headers,
                       stream=True, timeout=(20, 150)) as r:
        if r.status_code != 200:
            if r.status_code == 401:
                _key["until"] = 0
            raise ModelError(f"HTTP {r.status_code}: {r.text[:300]}")
        r.encoding = "utf-8"
        for line in r.iter_lines(decode_unicode=True):
            if time.time() - began > limit:  # keep-alive lines can otherwise hold a dead request open all night
                late = ModelError(f"no finished reply after {limit} s")
                late.usage = {"completion_tokens": round(heard / 2.9)}  # it was still paid for; measured, 2.9 characters make a token
                raise late
            if not line or not line.startswith("data:") or line.strip() == "data: [DONE]":
                continue
            event = json.loads(line[5:])
            if event.get("error"):
                raise ModelError(str(event["error"])[:300])
            usage = event.get("usage") or usage
            for choice in event.get("choices") or []:
                said = choice.get("delta") or {}
                heard += len(said.get("content") or "") + len(said.get("reasoning_content") or "")
                text.append(said.get("content") or "")
                finish = choice.get("finish_reason") or finish
    return "".join(text).strip(), usage, finish


def down(error):
    """Is it the provider and not this film? Asked after a failure, because stages turn a dead line into "no usable take"."""
    if not isinstance(error, ModelError) or isinstance(error, BudgetSpent):
        return False
    try:
        usage = _stream([{"role": "user", "content": "Say OK."}], 1000, 0, "none", 60)[1]
        ledger.add("probe", usage, 0)
        return False
    except (requests.RequestException, ModelError, ValueError):
        return True


def serious(error):
    """Raises again what no stage can heal: the money is spent, or the line is dead. Anything else is one reply's trouble."""
    if isinstance(error, BudgetSpent) or down(error):
        raise error


def used_up():
    """Which limit of the plan is reached and until when, or "". The meter is free; a reply that costs real money is noticed too, but only after it did."""
    try:
        r = requests.get(CFG["model"]["base_url"] + "/usage", headers={**CFG["model"]["headers"], "Authorization": f"Bearer {_token()}"}, timeout=30)
        full = [(datetime.fromisoformat(m["resetsAt"]).astimezone(), name) for name, m in r.json()["usage"].items() if m["status"] != "ok"]
    except (requests.RequestException, ModelError, ValueError, KeyError, TypeError, AttributeError):
        return ""
    if not full:
        return ""
    when, name = max(full)
    return f"your plan's {name.replace('rolling', '5-hour')} limit is reached until {when:%A %d %B, %H:%M}"


def ask(stage, prompt, system="", images=(), max_tokens=32000, temperature=0.6, effort=None, tries=4, limit=900):
    """Return the model's reply text. Retries hiccups; raises ModelError only when all tries fail."""
    content = prompt
    if images:
        content = [{"type": "text", "text": prompt}]
        for p in images:
            kind = "jpeg" if str(p).endswith((".jpg", ".jpeg")) else "png"
            data = base64.b64encode(Path(p).read_bytes()).decode()
            content.append({"type": "image_url", "image_url": {"url": f"data:image/{kind};base64,{data}"}})
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": content}]
    error, attempt, asked = None, 0, time.time()
    while attempt < tries:
        attempt += 1
        start = time.time()
        try:
            with _slots:
                ledger.check()  # asked after the queue: the money may have run out while this call waited
                text, usage, finish = _stream(messages, max_tokens, temperature, effort, limit)
        except BudgetSpent:
            raise
        except (requests.RequestException, ModelError, ValueError) as e:
            error = e
            if getattr(e, "usage", None):
                ledger.add(stage, e.usage, time.time() - start)
            if "HTTP 429" in str(e) and time.time() - asked < 900:  # busy is not broken: the plan allows 20 calls at once, so wait for a turn
                attempt -= 1
                time.sleep(random.uniform(4, 15))
            else:
                time.sleep(min(60, 2 * 2 ** attempt))
            continue
        ledger.add(stage, usage, time.time() - start)
        if text and finish != "length":
            return text
        error = ModelError(f"empty or cut-off reply ({finish})")
        max_tokens = min(64000, max_tokens * 2)
    raise ModelError(f"{stage}: {error}")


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
    """ask() for data. `check(value)` may raise ValueError; the message goes back to the model once or twice. `rows`: a list is wanted, also when it has one row."""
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
