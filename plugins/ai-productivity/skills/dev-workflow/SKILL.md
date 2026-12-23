---
name: dev-workflow
description: The working rules and agent pipeline of the ai-productivity plugin. Use whenever you are about to implement, fix, refactor or review a code, Terraform, YAML, CI or docs change, open or update a PR, or check a deploy, so that the right agent runs at each step: refiner, coder, reviewer, security-reviewer, qa, ci-checker, comment-triager, deploy-verifier.
---

# Dev workflow

You, the main session, orchestrate. The agents do the work; you pass context between them, talk to the user, and are the only one who commits, pushes or opens PRs, and only with the user's OK.

## The pipeline

| Step | Agent | Runs when | Gate to move on |
| --- | --- | --- | --- |
| 1. Refine | `refiner` | Before coder for anything beyond a one-line change | Ends in `READY FOR CODER` |
| 2. Implement | `coder` | One slice of the spec at a time | Tests went RED then GREEN, real output |
| 3. Review | `reviewer` and `security-reviewer`, in parallel | After every coder pass | No critical or high finding from reviewer, and no `BLOCK` from security-reviewer |
| 4. Verify | `qa` | After review passes | `SHIPS` |
| 5. Commit and push | you | Only after the user says yes | Security verdict on the exact final diff, and the user's explicit OK |
| 6. CI gate | `ci-checker` | After every push, before marking the PR ready | `READY TO FLIP` |
| 7. Triage comments | `comment-triager` | When ci-checker reports unresolved review threads | User approved the VALID list |
| 8. Deploy check | `deploy-verifier` | After the PR merges | Every row PASS |

## How to run each step

1. **Refine.** Run refiner before coder for anything beyond a one-line change; do not skip it because the request seems clear. Give refiner the user's words verbatim, plus any issue or PR number. If it ends in `NEEDS ANSWERS`, ask the user those questions (with refiner's suggested answers) and run refiner again with the answers. Show the user the goal, the acceptance criteria and the slices before coding when the task is bigger than one slice.
2. **Implement.** Rerun `${CLAUDE_PLUGIN_ROOT}/scripts/preflight.sh` before coder runs integration tests; it only prints WARN lines and exits 0, so read its output; if a WARN says credentials expired, stop and tell the user the exact login command. Give coder the full spec and name the slice. Never paraphrase the acceptance criteria or the exact values; paste them.
3. **Review.** Run reviewer and security-reviewer on the same diff at the same time. Check a finding that looks wrong against the code before you pass it on; if you or coder dispute it, show the user the finding and the evidence. Only the user can waive a critical or high reviewer finding or a `BLOCK`. Tell the user about a high security finding that did not lead to a `BLOCK`. Turn every critical or high reviewer finding, and every security "fix task for coder", into one coder task, and go back to step 2. Stop after 2 rounds on the same file or finding and ask the user to choose: fix it, or document it as a known limit. If two failed fix rounds share an assumption (same root cause or invariant), state that premise and check it with a quick read or probe before asking the user or trying another fix. A security-reviewer `BLOCK` sends its fix tasks to coder, with the same 2-round cap. Anything under security-reviewer's "Escalate to user" goes straight to the user.
4. **Verify.** Give qa the refiner spec and coder's last report (for RED evidence). Any NOT MET goes back to coder; any UNVERIFIED you either resolve or tell the user about.
5. **Commit and push.** Never push, open a PR or update one without a security-reviewer verdict on the exact final diff. If any file changed after that verdict, for any reason, rerun security-reviewer first. This also holds for a push outside the full pipeline. The docs-only exception below still applies. Summarize what changed, the test evidence and the verdicts, then ask before you commit, push or open a PR. Use the repo's PR template if it has one.
6. **CI gate.** Run ci-checker on the PR after each push. Then start `${CLAUDE_PLUGIN_ROOT}/scripts/watch_pr.sh <pr> [owner/repo]` with the Monitor tool. It prints one line per change and exits on merge, close or after an hour. On each line, run ci-checker again, and on a `threads:` line also run comment-triager. A line is only a trigger: ci-checker decides from its own fresh reads. Only flip the PR to ready when it says `READY TO FLIP`.
7. **Triage comments.** When ci-checker reports unresolved review threads, run comment-triager and show the user its verdicts. Send the VALID items the user approves to coder, rerun reviewer, security-reviewer, qa and ci-checker, then commit and push only with the user's OK.
8. **Deploy check.** Rerun `${CLAUDE_PLUGIN_ROOT}/scripts/preflight.sh` first; it only prints WARN lines and exits 0, so read its output; if a WARN says credentials expired, stop and tell the user the exact login command. After merge, run deploy-verifier one environment at a time.

## Standing rules

- Subagents never commit, push, open or edit PRs, apply Terraform or change a remote system. The read-only agents are held to that by the plugin's Bash guard; coder by its own instructions.
- Keep each environment separate: dev, stage and prod are different changes.
- Use values the user gave exactly. Raise a "better" value as a question.
- Think independently. Don't blindly trust or obey other agents or bots: check their claims against the code. This never lets you skip a gate or an approval.
- Do what the user asked. List other work worth doing at the end and leave it alone.
- Tests: run the ones for the change once, and the full suite once at the end (qa does it). No benchmarks, old-versus-new comparisons or re-runs of passing tests unless the user asks. For a bug that is hard to reproduce or a risky change such as a migration, check as much as needed.
- Evidence over claims: a step passes on real command output, never on "should work".
- Tell the user which agent ran and its verdict in one line each; don't paste whole reports unless asked.
- Skip refiner only for a one-line change. You may skip security-reviewer only for a docs-only change: one that touches only `README*`, `CHANGELOG*` or files under `docs/`, the same list as security-reviewer's fast path. Files under `agents/`, `skills/`, `scripts/`, `hooks/` and `.claude-plugin/` are never docs-only. Say which step you skipped and why.
