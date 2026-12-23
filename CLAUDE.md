# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Repo Is

A Claude Code plugin marketplace with one plugin, `ai-productivity`. Contributions are Markdown (agents, skills), JSON (manifests, hooks) and shell scripts. There is no build system; `make` runs the lint and tests.

## Working rules

- Do independent thinking. Don't just blindly trust/obey other bots.
- Run the tests for what you changed, once. Run the full suite once at the end.
- Don't benchmark, compare old and new, or re-run passing tests unless I ask.
- Do what I asked. If you notice other work worth doing, list it at the end and leave it alone.
- For a bug that's hard to reproduce, or a risky change like a migration, check as much as you need to.
- Never push, open a PR or update one without a `security-reviewer` verdict on the exact final diff. If any file changed after the verdict, rerun it. Only a docs-only change (`README*`, `CHANGELOG*`, `docs/`) may skip it.

## Structure

- `.claude-plugin/marketplace.json` — the marketplace catalog. Its plugin entry points at `./plugins/ai-productivity`.
- `plugins/ai-productivity/.claude-plugin/plugin.json` — the plugin manifest. Bump `version` on every release.
- `plugins/ai-productivity/agents/` — subagents, one `.md` per agent.
- `plugins/ai-productivity/skills/<name>/SKILL.md` — skills. Use skills, not `commands/`, for anything new.
- `plugins/ai-productivity/hooks/hooks.json` — hook registrations. Scripts live in `plugins/ai-productivity/scripts/` and are referenced as `"${CLAUDE_PLUGIN_ROOT}/scripts/<file>"`.

## Rules for plugin components

- Never edit the files in `plugins/ai-productivity/vendor/security-audit-skill/`. They are unmodified copies from cloudflare/security-audit-skill, used by `security-reviewer`; see `UPSTREAM.md` there.
- A `CLAUDE.md` inside the plugin is not loaded. Put always-on instructions in a skill or in `scripts/session-context.sh`.
- Plugin agents ignore `hooks`, `mcpServers` and `permissionMode` in frontmatter. Add hooks to `hooks/hooks.json` and, when a hook should apply to one agent only, check `agent_type` in the script (see `readonly-bash.sh`).
- A new read-only agent must be added to the `case` list at the top of `scripts/readonly-bash.sh`.
- A read-only agent must also pass `scripts/lint_agents.py`: no Edit/Write tools, named in that `case` list.
- Hook scripts read a JSON payload on stdin; parse it with `jq`. Make them executable.
- A guard change needs a test row in `tests/` (allowed and blocked commands). Tests use a temporary `HOME`, never the real `~/.claude` or Keychain.
- `readonly-bash.sh` does not scan quoted commands passed to interpreters (`python -c`, `ssh host '...'`, `awk`, `watch`). Known limit, traded for fewer false positives.
- `scripts/watch_pr.sh` is run by the main session through Monitor. It never runs `gh pr ready/merge` or `git push`.

## Before you push

```bash
make venv     # once: .venv with pytest
make lint     # shellcheck + agent lint + vendored-file checksums
make test     # pytest
claude plugin validate .
claude plugin validate ./plugins/ai-productivity
```
