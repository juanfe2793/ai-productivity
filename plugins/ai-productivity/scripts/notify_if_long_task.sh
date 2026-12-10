#!/usr/bin/env bash
set -euo pipefail

INPUT=$(cat)

# The notification uses osascript, so it only works on macOS.
[[ "$(uname -s)" == "Darwin" ]] || exit 0
SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // "unknown"')
TIMESTAMP_FILE="/tmp/claude_task_start_${SESSION_ID}"

if [[ ! -f "$TIMESTAMP_FILE" ]]; then
  exit 0
fi

START_TIME=$(cat "$TIMESTAMP_FILE")
NOW=$(date +%s)
ELAPSED=$(( NOW - START_TIME ))
rm -f "$TIMESTAMP_FILE"

if [[ "$ELAPSED" -ge "${CLAUDE_LONG_TASK_SECONDS:-300}" ]]; then
  osascript -e 'display notification "Task complete!" with title "Claude Code" sound name "Glass"' &>/dev/null &
fi

exit 0
