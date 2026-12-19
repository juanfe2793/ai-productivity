#!/usr/bin/env bash
# SessionStart: adds a short reminder of the plugin's workflow to Claude's context.
# The full rules live in the dev-workflow skill, which loads on demand.
cat <<'TXT'
ai-productivity plugin is enabled. For any non-trivial code, Terraform, YAML or docs change, follow the dev-workflow skill:
refiner (spec and acceptance criteria) -> coder (test-first) -> reviewer + security-reviewer -> qa -> the main session commits and pushes only with the user's OK -> ci-checker -> comment-triager when ci-checker reports unresolved review threads (show the verdicts to the user, send approved VALID items to coder, rerun reviewer, security-reviewer, qa and ci-checker, then commit and push only with the user's OK) -> deploy-verifier after merge.
Subagents never commit, push, open PRs or change remote systems. Run refiner before coder for anything beyond a one-line change; do not skip it because the request seems clear.
Cap review-fix loops at 2 rounds on the same file or finding, then ask the user to choose: fix it, or document it as a known limit.
Commands: /ai-productivity:ship <task>, /ai-productivity:refine <idea>, /ai-productivity:review [--deep] [PR or branch].
TXT
printf 'Rerun "%s/scripts/preflight.sh" before coder integration tests and before deploy-verifier. It only prints WARN lines and exits 0, so read its output; if a WARN says credentials expired, stop and tell the user the exact login command.\n' "$CLAUDE_PLUGIN_ROOT"
echo "Secrets: read API tokens from the macOS Keychain with \"${CLAUDE_PLUGIN_ROOT}/scripts/keychain-secret.sh\" (see the keychain-secrets skill). Only inside \$(...) or with 'run'; never print a value."
exit 0
