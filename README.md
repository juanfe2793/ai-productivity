# ai-productivity

[![CI](https://github.com/juanfe2793/ai-productivity/actions/workflows/ci.yml/badge.svg)](https://github.com/juanfe2793/ai-productivity/actions/workflows/ci.yml)
[![Plugin Version](https://img.shields.io/badge/plugin-v0.7.0-blue.svg)](./plugins/ai-productivity/.claude-plugin/plugin.json)
[![Claude Code Plugin](https://img.shields.io/badge/Claude%20Code-Plugin-6f42c1.svg)](./.claude-plugin/marketplace.json)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)

A structured **refine → code → review → verify → ship** agent pipeline for [Claude Code](https://docs.anthropic.com/en/docs/claude-code), built for software and infrastructure engineers. Ships as a single installable Claude Code plugin with **8 specialized subagents**, **5 workflow skills**, **enforced read-only review guards**, and a **macOS Keychain secret helper**.

Inside any Claude Code session:

```text
/plugin marketplace add juanfe2793/ai-productivity
/plugin install ai-productivity@dev-agents
```


---

## Why This Architecture?

Instead of one monolithic prompt that writes code, reviews its own work, and pushes unverified changes, `ai-productivity` separates responsibilities with hard gates:

- **One orchestrator, 8 specialists:** The main Claude Code session orchestrates, passes context between subagents, and is the **only** actor that commits, pushes, or opens PRs — and only after your explicit approval.
- **Read-only by default:** 7 of the 8 subagents cannot edit files and are constrained by a `PreToolUse` Bash guard (`readonly-bash.sh`). Only `coder` edits code.
- **Evidence over claims:** `coder` must show tests going **RED → GREEN**; `reviewer`, `security-reviewer`, and `qa` require real command output rather than "looks good."
- **Right model per role:** Opus handles spec refinement, implementation, code review, and security review; Sonnet handles the checklist work: QA, CI, comment triage, and deploy verification.
- **No push without a security verdict:** `security-reviewer` must review the exact final diff before any push or PR. If a file changes afterwards, it runs again.

---

## How the Agents Work

```mermaid
flowchart LR
    U["User Request"] --> R["1. refiner<br/>(Opus · read-only)"]
    R -- "NEEDS ANSWERS" --> U
    R -- "READY FOR CODER" --> C["2. coder<br/>(Opus · TDD RED→GREEN)"]
    C --> REV["3a. reviewer<br/>(Opus · read-only)"]
    C --> SEC["3b. security-reviewer<br/>(Opus · read-only)"]
    REV -- "Critical / High" --> C
    SEC -- "BLOCK / fix tasks" --> C
    REV -- "APPROVE" --> QA["4. qa<br/>(Sonnet · read-only)"]
    SEC -- "PASS" --> QA
    QA -- "FALLS SHORT" --> C
    QA -- "SHIPS" --> OK{"5. User OK?<br/>(commit & push)"}
    OK -- "Approved" --> CI["6. ci-checker<br/>(Sonnet · read-only)"]
    CI -- "Unresolved threads" --> CT["7. comment-triager<br/>(Sonnet · read-only)"]
    CT -- "Approved VALID fixes" --> C
    CI -- "READY TO FLIP" --> M["Merge PR"]
    M --> DV["8. deploy-verifier<br/>(Sonnet · read-only)"]
```

### Agent Roster

Invoke any agent directly via `@agent-ai-productivity:<name>`, or let the `dev-workflow` skill orchestrate them automatically.

| Step | Agent | Model | Access | Responsibility | Exit Gate |
| --- | --- | --- | --- | --- | --- |
| 1 | **`refiner`** | Opus (`medium`) | Read-only | Turns a rough request or issue into a testable spec (scope, acceptance criteria, slices, test plan, open questions) | `READY FOR CODER` or `NEEDS ANSWERS` |
| 2 | **`coder`** | Opus (`medium`) | Read / Write | Implements one spec slice at a time using mandatory TDD. Never commits, pushes, or applies infra | Tests verified **RED → GREEN** |
| 3a | **`reviewer`** | Opus (`medium`) | Read-only | Reviews diff, callers, and tests for correctness, edge cases, readability, and performance | `APPROVE`, `APPROVE WITH NITS`, or `REQUEST CHANGES` |
| 3b | **`security-reviewer`** | Opus (`medium`) | Read-only | Reviews the exact change, committed or not, with [Cloudflare's diff-review method](https://github.com/cloudflare/security-audit-skill), plus free local scanners (`gitleaks`, `osv-scanner`, `semgrep`, `trivy`) | `PASS`, `PASS WITH NOTES`, or `BLOCK` |
| 4 | **`qa`** | Sonnet | Read-only | Verifies every acceptance criterion, test evidence, and diff scope against the spec | `SHIPS` or `FALLS SHORT` |
| 6 | **`ci-checker`** | Sonnet | Read-only | Confirms required CI checks are green on the head SHA, PR is mergeable, and no review threads remain unresolved | `READY TO FLIP` or `NOT READY` |
| 7 | **`comment-triager`** | Sonnet | Read-only | Evaluates human and bot PR comments against code, drafts replies, and builds coder fix tasks without posting | `VALID`, `INVALID`, `NEEDS-HUMAN`, or `ESCALATE` |
| 8 | **`deploy-verifier`** | Sonnet | Read-only | Verifies post-merge CI/CD runs and live cloud resources one environment at a time | Pass/fail verification matrix |

> **Review loop protection:** If `reviewer` or `security-reviewer` flags issues on the same file twice, the pipeline stops after 2 rounds and asks you whether to fix or document it as a known limitation.

---

## Quick Start

### 1. Install the plugin

Inside any Claude Code session:

```text
/plugin marketplace add juanfe2793/ai-productivity
/plugin install ai-productivity@dev-agents
```

Or from your terminal:

```bash
claude plugin marketplace add juanfe2793/ai-productivity
claude plugin install ai-productivity@dev-agents
```

Start a new session or run `/reload-plugins`. Update anytime with:

```bash
claude plugin update ai-productivity@dev-agents
```

### 2. Prerequisites & optional security scanners

- **Required:** `jq` (used by the plugin's `PreToolUse` hooks).
- **Optional CLIs:** `node` (builds the security review packet), `gh` (GitHub PR/CI checks), `aws` (deploy checks).
- **Recommended free security scanners** (auto-detected by `security-reviewer`; never auto-installed):

```bash
brew install gitleaks osv-scanner semgrep trivy
```

Without these installed, `security-reviewer` still runs its manual threat review and clearly reports each scanner as `NOT AVAILABLE`.

---

## Usage: Skills & Commands

| Command / Skill | Trigger | What it does |
| --- | --- | --- |
| `/ai-productivity:ship <task>` | Slash command | Runs the full pipeline (`refiner → coder → reviewer + security-reviewer → qa`) and stops for your approval before committing or pushing |
| `/ai-productivity:refine <idea>` | Slash command | Runs only `refiner` to produce a spec and open questions — writes no code |
| `/ai-productivity:review [--deep] [PR\|branch]` | Slash command | Runs `reviewer`, `security-reviewer`, and `qa` in parallel (plus `comment-triager` for PRs) and returns one combined verdict; posts nothing. `--deep` asks `reviewer` for repros and can execute the code under review (only for your own change or with your OK) |
| `dev-workflow` | Automatic | Loads on code, Terraform, YAML, CI, or docs work to enforce agent order, gates, and human approval rules |
| `keychain-secrets` | Automatic | Injects API tokens from the macOS Keychain via `scripts/keychain-secret.sh` without exposing secret values to the conversation ([setup guide](./plugins/ai-productivity/docs/keychain-secrets.md)) |

---

## Guardrails & Hooks

Because Claude Code plugin agents cannot declare per-agent hooks in frontmatter, guardrails are enforced plugin-wide in [`hooks/hooks.json`](./plugins/ai-productivity/hooks/hooks.json) and scoped by `agent_type`:

- **`readonly-bash.sh` (`PreToolUse` on Bash):** Blocks mutating commands (`git push/commit/checkout`, `gh pr merge/comment`, `terraform apply`, `kubectl apply/delete`, write redirects outside `$TMPDIR`, etc.) inside all 7 read-only agents. The main session and `coder` pass through untouched.
- **`guard-keychain.sh` (`PreToolUse` on Bash):** Blocks commands that would print Keychain secrets directly into conversation output.
- **`session-context.sh` & `preflight.sh` (`SessionStart`):** Loads compact workflow context and warns about stale `GITHUB_TOKEN`, missing `gh` auth, or expired AWS credentials.
- **`record_start_time.sh` & `notify_if_long_task.sh` (`UserPromptSubmit` / `Stop`):** Sends a macOS notification when a run exceeds 5 minutes (configurable via `CLAUDE_LONG_TASK_SECONDS`).

Full component reference and implementation notes live in [`plugins/ai-productivity/README.md`](./plugins/ai-productivity/README.md).

---

## Repository Structure

```text
.
├── .claude-plugin/
│   └── marketplace.json            # Marketplace catalog ("dev-agents")
├── plugins/ai-productivity/
│   ├── .claude-plugin/plugin.json  # Plugin manifest (v0.7.0)
│   ├── agents/                     # 8 subagent definitions (refiner, coder, reviewer, ...)
│   ├── skills/                     # 5 skills (dev-workflow, ship, refine, review, keychain-secrets)
│   ├── hooks/hooks.json            # SessionStart, PreToolUse, Stop hook bindings
│   ├── scripts/                    # Guardrails, preflight, watch_pr, Keychain helper
│   ├── vendor/                     # Pinned, unmodified files from cloudflare/security-audit-skill
│   └── docs/keychain-secrets.md    # macOS Keychain token setup guide
├── scripts/lint_agents.py          # Enforces read-only agent invariants
├── tests/                          # Pytest suite for hooks, guards, and scripts
└── Makefile                        # Local lint & test targets
```

---

## Local Development

```bash
# Test local plugin edits in an isolated session (no install required)
claude --plugin-dir ./plugins/ai-productivity

# Validate marketplace and plugin manifests
claude plugin validate .
claude plugin validate ./plugins/ai-productivity

# Run shellcheck, agent invariant linter, and pytest suite
make venv     # one-time setup
make lint
make test
```

---

## Contributing

See [CONTRIBUTING.md](./CONTRIBUTING.md) and [CLAUDE.md](./CLAUDE.md) for guidelines on adding agents, skills, and hook tests.

## License

MIT — see [LICENSE](./LICENSE). The files in `plugins/ai-productivity/vendor/security-audit-skill/` come from Cloudflare, also under MIT ([license](./plugins/ai-productivity/vendor/security-audit-skill/LICENSE)).
