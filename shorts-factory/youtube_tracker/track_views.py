#!/usr/bin/env python3
"""YouTube view tracker for the Shorts Factory channel (dummy account).

Polls the channel's uploaded videos and appends a row to ledger.csv.
Uses curl for youtube.googleapis.com (its frontend 403s Python's TLS
fingerprint) and urllib for oauth2.googleapis.com (not filtered).

Credentials come from ~/.hermes/.env:
  YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN

Run: python3 track_views.py   (exit 0 = success, 1 = failure)
"""
import csv
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ENV_PATH = os.path.expanduser("~/.hermes/.env")
TOKEN_CACHE = os.path.join(HERE, "token_cache.json")
LEDGER = os.path.join(HERE, "ledger.csv")
SNAPSHOT = os.path.join(HERE, "latest_snapshot.json")
LOG = os.path.join(HERE, "logs", "track_views.log")
YT_API = "https://www.googleapis.com/youtube/v3"


def log(msg):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(LOG, "a") as f:
        f.write(f"{stamp} {msg}\n")


def read_env():
    env = {}
    with open(ENV_PATH) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k] = v
    return env


def save_refresh_token(new_token):
    """Persist a rotated refresh token back to ~/.hermes/.env (unattended
    self-heal: if Google rotates the refresh token, keep the newest one)."""
    if not new_token:
        return
    field = "YOUTUBE_REFRESH_TOKEN"
    with open(ENV_PATH) as f:
        lines = f.read().splitlines()
    replaced = False
    for i, line in enumerate(lines):
        if line.startswith(field + "="):
            lines[i] = field + "=" + new_token
            replaced = True
            break
    if not replaced:
        lines.append(field + "=" + new_token)
    with open(ENV_PATH, "w") as f:
        f.write("\n".join(lines) + "\n")
    os.chmod(ENV_PATH, 0o600)
    log("refresh token rotated and saved to .env")


def curl_get(url, token):
    r = subprocess.run(
        ["curl", "-s", "-w", "\n%{http_code}", "-H", "Authorization: Bearer " + token, url],
        capture_output=True, text=True, timeout=60,
    )
    body, _, code = r.stdout.rpartition("\n")
    if code.strip() != "200":
        raise RuntimeError(f"HTTP {code.strip()} for {url.split('?')[0]}: {body[:200]}")
    return json.loads(body)


def get_access_token(env):
    # use cached token if still valid (with 5 min margin)
    if os.path.exists(TOKEN_CACHE):
        try:
            with open(TOKEN_CACHE) as f:
                cache = json.load(f)
            if cache.get("expires_at", 0) > time.time() + 300:
                return cache["access_token"]
        except (json.JSONDecodeError, KeyError):
            pass
    data = urllib.parse.urlencode({
        "client_id": env["YOUTUBE_CLIENT_ID"],
        "client_secret": env["YOUTUBE_CLIENT_SECRET"],
        "refresh_token": env["YOUTUBE_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data)
    with urllib.request.urlopen(req, timeout=30) as resp:
        tok = json.loads(resp.read())
    save_refresh_token(tok.get("refresh_token"))
    cache = {
        "access_token": tok["access_token"],
        "expires_at": time.time() + tok.get("expires_in", 3599),
    }
    with open(TOKEN_CACHE, "w") as f:
        json.dump(cache, f)
    os.chmod(TOKEN_CACHE, 0o600)
    return cache["access_token"]


def main():
    env = read_env()
    for key in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"):
        if key not in env:
            log(f"FATAL missing {key} in {ENV_PATH}")
            return 1
    token = get_access_token(env)

    # 1. channel + uploads playlist
    chan = curl_get(f"{YT_API}/channels?part=snippet,contentDetails,statistics&mine=true", token)
    channels = chan.get("items", [])
    if not channels:
        log("FATAL no channel for this account")
        return 1
    ch = channels[0]
    channel_id = ch["id"]
    uploads_playlist = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    log(f"channel {channel_id} ({ch['snippet']['title']}) uploads={uploads_playlist}")

    # 2. video ids from the uploads playlist
    items = curl_get(
        f"{YT_API}/playlistItems?part=contentDetails&playlistId={uploads_playlist}&maxResults=50",
        token,
    ).get("items", [])
    video_ids = [it["contentDetails"]["videoId"] for it in items]
    log(f"{len(video_ids)} video(s) on channel")
    if not video_ids:
        log("nothing to track yet")
        return 0

    # 3. statistics (chunked by 50 ids)
    rows = []
    snapshot = {"checked_at": datetime.now(timezone.utc).isoformat(),
                "channel_id": channel_id, "channel_title": ch["snippet"]["title"], "videos": []}
    for i in range(0, len(video_ids), 50):
        chunk = ",".join(video_ids[i:i + 50])
        vids = curl_get(f"{YT_API}/videos?part=snippet,status,statistics&id={chunk}", token)
        for v in vids.get("items", []):
            st = v.get("statistics", {})
            sn = v.get("snippet", {})
            vs = v.get("status", {})
            rows.append({
                "checked_at_utc": snapshot["checked_at"],
                "video_id": v["id"],
                "title": sn.get("title", ""),
                "privacy": vs.get("privacyStatus", ""),
                "upload_status": vs.get("uploadStatus", ""),
                "views": st.get("viewCount", "0"),
                "likes": st.get("likeCount", "0"),
                "comments": st.get("commentCount", "0"),
            })
            snapshot["videos"].append(rows[-1])

    # 4. append to ledger (create header if new)
    new_file = not os.path.exists(LEDGER)
    with open(LEDGER, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        if new_file:
            w.writeheader()
        w.writerows(rows)

    # 5. latest snapshot
    with open(SNAPSHOT, "w") as f:
        json.dump(snapshot, f, indent=1)

    total_views = sum(int(r["views"]) for r in rows)
    log(f"OK tracked {len(rows)} video(s), total views={total_views}")
    print(f"tracked {len(rows)} video(s); total views={total_views}")
    return 0


if __name__ == "__main__":
    sys.exit(main())