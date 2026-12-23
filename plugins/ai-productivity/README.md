# ai-productivity plugin

A refine → code → review → verify workflow for Claude Code, with the agents ready to use in any session.

## Install

Inside Claude Code:

```
/plugin marketplace add juanfe2793/ai-productivity
/plugin install ai-productivity@dev-agents
```

Or from your shell:

```bash
claude plugin marketplace add juanfe2793/ai-productivity
claude plugin install ai-productivity@dev-agents
```

Start a new session (or run `/reload-plugins`). To try it without installing, clone the repo and run `claude --plugin-dir ./plugins/ai-productivity`.

Update later with `claude plugin update ai-productivity@dev-agents`. Bump `version` in `.claude-plugin/plugin.json` on every release, or users stay on the old copy.

## What's inside

### Agents

Invoke one directly with `@agent-ai-productivity:<name>`, or let the main session delegate by description.

| Agent | Model | Role |
| --- | --- | --- |
| `refiner` | opus | Read-only. Turns a request into a spec: scope, acceptance criteria, test plan, open questions. `READY FOR CODER` or `NEEDS ANSWERS`. |
| `coder` | opus | Implements one slice test-first. Never commits or pushes. |
| `reviewer` | opus | Read-only code review, ranked findings. |
| `security-reviewer` | opus | Read-only security review of the exact change, committed or not, with Cloudflare's diff-review method plus free scanners when installed. Required before every push or PR. `BLOCK`, `PASS WITH NOTES` or `PASS`. |
| `qa` | sonnet | Read-only check of each requirement: MET, NOT MET or UNVERIFIED. |
| `ci-checker` | sonnet | Read-only gate: required checks green on the head SHA, PR mergeable, no unresolved review threads. |
| `comment-triager` | sonnet | Read-only triage of PR review comments: VALID, INVALID, NEEDS-HUMAN or ESCALATE, a coder task and reply drafts. Posts nothing. |
| `deploy-verifier` | sonnet | Read-only post-merge check of the pipeline run and cloud resources. |

### Skills

| Skill | How it runs | What it does |
| --- | --- | --- |
| `dev-workflow` | Loads on its own for code work | The pipeline and standing rules: which agent runs when, the gates, and that only the main session commits or pushes, with your OK. |
| `/ai-productivity:ship <task>` | You type it | Runs the whole pipeline on a task and stops before anything is pushed. |
| `/ai-productivity:refine <idea>` | You type it | Just the refiner: a spec, no code. |
| `/ai-productivity:review [--deep] [PR or branch]` | You type it | reviewer, security-reviewer and qa in parallel, one combined verdict. Posts nothing. |
| `keychain-secrets` | Loads on its own when a command needs a token | Reads API tokens from the macOS Keychain with `scripts/keychain-secret.sh`, only inside `$(...)` or with `run`, so values never reach the conversation. Setup: [docs/keychain-secrets.md](./docs/keychain-secrets.md). |

### Hooks

| Event | Script | What it does |
| --- | --- | --- |
| `SessionStart` | `session-context.sh` | Adds a short reminder of the workflow, and the path of `keychain-secret.sh`, to Claude's context. This is the plugin's always-on instruction, since plugins can't ship a `CLAUDE.md`. |
| `SessionStart` | `preflight.sh` | Warns about a stale `GITHUB_TOKEN`, a missing `gh` login, or expired AWS credentials. Each check runs only when its tool is installed. |
| `PreToolUse` (Bash) | `readonly-bash.sh` | Blocks mutating shell commands, but only inside the read-only agents. The main session and `coder` are not affected. |
| `PreToolUse` (Bash) | `guard-keychain.sh` | Blocks commands that would print a Keychain secret into the conversation, such as calling `keychain-secret.sh NAME` bare or `security find-generic-password -w` outside `$(...)`. |
| `UserPromptSubmit` + `Stop` | `record_start_time.sh`, `notify_if_long_task.sh` | macOS only: a notification with sound when a task took 5 minutes or more. Set `CLAUDE_LONG_TASK_SECONDS` to change the threshold. |

## The pipeline

```
refiner ──► coder ──► reviewer + security-reviewer ──► qa ──► (you approve) commit + push ──► ci-checker (──► comment-triager) ──► merge ──► deploy-verifier
              ▲                    │                    │
              └──── findings ──────┴──── NOT MET ───────┘
```

## Notes

- Plugin agents can't carry their own `hooks` in frontmatter, so the read-only guard is a plugin-wide `PreToolUse` hook that checks `agent_type`. It is a guardrail against accidents, not a security boundary.
- Read-only agents can't check out branches. To review a PR that isn't checked out, they read `gh pr diff`; working-tree scanners report NOT AVAILABLE.
- `coder` has a few infra defaults (Go, Python, Terraform; no `slow_start` on NLB/TCP). Edit `agents/coder.md` if your stack differs.
- Secrets: store tokens in the macOS Keychain as `claude.<NAME>` and Claude reads them with `scripts/keychain-secret.sh`. See [docs/keychain-secrets.md](./docs/keychain-secrets.md) for adding, updating and deleting them. Off macOS the script reads an env var of the same name instead.
- `security-reviewer` uses files from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT), copied unmodified at a pinned commit into [vendor/security-audit-skill](./vendor/security-audit-skill/UPSTREAM.md). A script builds the review packet and picks the attack classes that fit the change. It needs Node; without it the agent uses the written method only and says so.
- Requires `jq` for the hooks. `node`, `gh` and `aws` are optional.
