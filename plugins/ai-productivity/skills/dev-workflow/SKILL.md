---
name: dev-workflow
description: The working rules and agent pipeline of the ai-productivity plugin. Use whenever you are about to implement, fix, refactor or review a code, Terraform, YAML, CI or docs change, open or update a PR, or check a deploy, so that the right agent runs at each step: refiner, coder, reviewer, security-reviewer, qa, ci-checker, deploy-verifier.
---

# Dev workflow

You, the main session, orchestrate. The agents do the work; you pass context between them, talk to the user, and are the only one who commits, pushes or opens PRs, and only with the user's OK.

## The pipeline

| Step | Agent | Runs when | Gate to move on |
| --- | --- | --- | --- |
| 1. Refine | `refiner` | Before any coding, unless the change is one line or already a full spec | Ends in `READY FOR CODER` |
| 2. Implement | `coder` | One slice of the spec at a time | Tests went RED then GREEN, real output |
| 3. Review | `reviewer` and `security-reviewer`, in parallel | After every coder pass | No critical or high finding, and not `BLOCK` |
| 4. Verify | `qa` | After review passes | `SHIPS` |
| 5. Commit and push | you | Only after the user says yes | User's explicit OK |
| 6. CI gate | `ci-checker` | After every push, before marking the PR ready | `READY TO FLIP` |
| 7. Deploy check | `deploy-verifier` | After the PR merges | Every row PASS |

## How to run each step

1. **Refine.** Give refiner the user's words verbatim, plus any issue or PR number. If it ends in `NEEDS ANSWERS`, ask the user those questions (with refiner's suggested answers) and run refiner again with the answers. Show the user the goal, the acceptance criteria and the slices before coding when the task is bigger than one slice.
2. **Implement.** Give coder the full spec and name the slice. Never paraphrase the acceptance criteria or the exact values; paste them.
3. **Review.** Run reviewer and security-reviewer on the same diff at the same time. Turn every critical or high finding, and every security "fix task for coder", into one coder task, and go back to step 2. Stop after 3 loops on the same finding and ask the user. Anything under security-reviewer's "Escalate to user" goes straight to the user.
4. **Verify.** Give qa the refiner spec and coder's last report (for RED evidence). Any NOT MET goes back to coder; any UNVERIFIED you either resolve or tell the user about.
5. **Commit and push.** Summarize what changed, the test evidence and the verdicts, then ask before you commit, push or open a PR. Use the repo's PR template if it has one.
6. **CI gate.** Run ci-checker on the PR after each push. Only flip the PR to ready when it says `READY TO FLIP`.
7. **Deploy check.** After merge, run deploy-verifier one environment at a time.

## Standing rules

- Subagents never commit, push, open or edit PRs, apply Terraform or change a remote system. The read-only agents are held to that by the plugin's Bash guard; coder by its own instructions.
- Keep each environment separate: dev, stage and prod are different changes.
- Use values the user gave exactly. Raise a "better" value as a question.
- Evidence over claims: a step passes on real command output, never on "should work".
- Tell the user which agent ran and its verdict in one line each; don't paste whole reports unless asked.
- For a tiny change you may skip refiner, and for docs-only changes you may skip security-reviewer. Say which step you skipped and why.
