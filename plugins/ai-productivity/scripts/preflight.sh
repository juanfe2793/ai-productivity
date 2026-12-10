#!/usr/bin/env bash
# SessionStart preflight: prints WARN lines (added to session context) for stale auth. Never blocks.
# Each check runs only when its tool is installed, so the plugin stays quiet on machines without gh or aws.

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

if command -v gh >/dev/null 2>&1; then
  if [ -n "${GITHUB_TOKEN:-}" ]; then
    (gh auth status --hostname github.com >/dev/null 2>&1 || echo "WARN: GITHUB_TOKEN is set but invalid for github.com. Run: unset GITHUB_TOKEN" >"$tmp/token") &
  fi
  (env -u GITHUB_TOKEN gh auth status --hostname github.com >/dev/null 2>&1 || echo "WARN: gh has no saved login for github.com. Run: gh auth login --hostname github.com" >"$tmp/gh") &
fi

# Only check AWS when this machine is set up for it.
if command -v aws >/dev/null 2>&1 && { [ -n "${AWS_PROFILE:-}" ] || [ -d "$HOME/.aws" ]; }; then
  (aws sts get-caller-identity --cli-connect-timeout 3 --cli-read-timeout 3 >/dev/null 2>&1 || echo "WARN: AWS credentials invalid or SSO expired (profile: ${AWS_PROFILE:-default}). Run: aws sso login" >"$tmp/aws") &
fi

wait
cat "$tmp"/* 2>/dev/null
exit 0
