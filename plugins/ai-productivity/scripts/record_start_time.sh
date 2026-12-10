#!/usr/bin/env bash
set -euo pipefail

INPUT=$(cat)

# Only the macOS notifier reads this file, so skip it elsewhere.
[[ "$(uname -s)" == "Darwin" ]] || exit 0
SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // "unknown"')
date +%s > "/tmp/claude_task_start_${SESSION_ID}"
exit 0
