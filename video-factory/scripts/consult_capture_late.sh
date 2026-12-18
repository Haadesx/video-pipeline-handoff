#!/usr/bin/env bash
# Capture a consult whose chain window expired while GPT was still generating.
# Polls the conversation tab until the composer stops streaming, then extracts the
# reply and cleans it. Detached, so a turn ending cannot lose the answer.
set -uo pipefail

CONV="${1:?usage: consult_capture_late.sh <conversation-id> <out-dir> [max-wait-s]}"
OUT="${2:?out dir}"
MAX="${3:-1200}"
SCRIPTS="$HOME/.hermes/skills/autonomous-ai-agents/chatgpt-consult/scripts"
mkdir -p "$OUT"
LOG="$OUT/late_capture.log"
: > "$LOG"

waited=0
while [ "$waited" -lt "$MAX" ]; do
  probe=$(osascript "$SCRIPTS/probe_by_conversation.applescript" "$CONV" "$SCRIPTS/probe_tab.js" 2>/dev/null)
  # A consult is done when the composer stops OR the response-end marker appears.
  # The stop flag alone is not reliable: a finished reply can still report
  # stop=False, which is how a 20-minute capture loop can time out on a reply
  # that was complete the whole time.
  stop=$(printf '%s' "$probe" | python3 -c "import json,sys
try:
    d = json.load(sys.stdin)
    tail = d.get('tail') or ''
    print('True' if (d.get('stop') is True or 'HERMES_V1_RESPONSE_END' in tail) else 'False')
except Exception:
    print('None')")
  echo "$(date +%H:%M:%S) stop=$stop waited=${waited}s" >> "$LOG"
  if [ "$stop" = "True" ]; then
    osascript "$SCRIPTS/probe_by_conversation.applescript" "$CONV" "$SCRIPTS/extract_last_reply.js" > "$OUT/gpt_reply_raw.txt" 2>/dev/null
    python3 - "$OUT" <<'PY'
import re, pathlib, sys, json
out = pathlib.Path(sys.argv[1])
raw = (out / "gpt_reply_raw.txt").read_text()
lines, cleaned, blank = [l.rstrip() for l in raw.splitlines()], [], 0
for line in lines:
    if not line.strip():
        blank += 1
        if blank > 1:
            continue
        cleaned.append("")
    else:
        blank = 0
        cleaned.append(line)
text = "\n".join(cleaned)
(out / "reply_clean.md").write_text(text)
(out / f"{out.name}_status.json").write_text(json.dumps(
    {"stage": "captured-late", "chars": len(text), "lines": len(cleaned)}))
print(f"captured {len(text)} chars")
PY
    exit 0
  fi
  sleep 20
  waited=$((waited + 20))
done

echo "{\"stage\":\"capture-timeout\",\"waited_s\":$waited}" > "$OUT/${OUT##*/}_status.json"
exit 3
