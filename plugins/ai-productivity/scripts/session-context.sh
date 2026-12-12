#!/usr/bin/env bash
# SessionStart: adds a short reminder of the plugin's workflow to Claude's context.
# The full rules live in the dev-workflow skill, which loads on demand.
cat <<'TXT'
ai-productivity plugin is enabled. For any non-trivial code, Terraform, YAML or docs change, follow the dev-workflow skill:
refiner (spec and acceptance criteria) -> coder (test-first) -> reviewer + security-reviewer -> qa -> the main session commits and pushes only with the user's OK -> ci-checker -> deploy-verifier after merge.
Subagents never commit, push, open PRs or change remote systems. Skip refiner only for one-line or fully specified changes, and say so.
Commands: /ai-productivity:ship <task>, /ai-productivity:refine <idea>, /ai-productivity:review [PR or branch].
TXT
echo "Secrets: read API tokens from the macOS Keychain with \"${CLAUDE_PLUGIN_ROOT}/scripts/keychain-secret.sh\" (see the keychain-secrets skill). Only inside \$(...) or with 'run'; never print a value."
exit 0
