#!/usr/bin/env bash
# Fire a consult once the chatgpt-ask lock is free.
# The bridge serialises asks behind a lock; a second consult fired while the first
# is still generating exits 2 instantly and is lost. This waits for the owner to
# exit, then runs the standard chain, so the request cannot be dropped.
set -uo pipefail

MSG="${1:?usage: consult_after_lock.sh <message.txt> <label> <out-dir> [max-wait-s]}"
LABEL="${2:?label}"
OUT="${3:?out dir}"
MAX="${4:-900}"

mkdir -p "$OUT"
LOG="$OUT/queue.log"
: > "$LOG"

waited=0
while pgrep -f "chatgpt_ask.py ask" > /dev/null 2>&1; do
  if [ "$waited" -ge "$MAX" ]; then
    echo "{\"stage\":\"queue-timeout\",\"waited_s\":$waited}" > "$OUT/${LABEL}_status.json"
    echo "timeout after ${MAX}s; lock still held" >> "$LOG"
    exit 3
  fi
  sleep 5
  waited=$((waited + 5))
done

echo "lock free after ${waited}s" >> "$LOG"
~/.hermes/scripts/consult_fire_new.sh "$MSG" "$LABEL" "$OUT" >> "$LOG" 2>&1
echo "chain exit=$?" >> "$LOG"
