---
name: ship
description: Run the full ai-productivity pipeline on a task, from refinement to a pushed PR, stopping for the user's OK before anything leaves the machine.
argument-hint: "<task, issue number or idea>"
disable-model-invocation: true
---

Ship this task with the dev-workflow pipeline:

$ARGUMENTS

Follow the dev-workflow skill step by step:

1. Run the `refiner` agent on the task above, even if it seems clear; skip it only for a one-line change. If it ends in `NEEDS ANSWERS`, ask me its open questions, with its suggested answers, and stop until I reply.
2. Show me the goal, the acceptance criteria and the slices in a few lines. Then rerun `${CLAUDE_PLUGIN_ROOT}/scripts/preflight.sh` (it only prints WARN lines and exits 0, so read its output; if a WARN says credentials expired, stop and tell me the exact login command) and run `coder` on the first slice.
3. Run `reviewer` and `security-reviewer` in parallel on the result. Send `reviewer`'s critical and high findings, and `security-reviewer`'s fix tasks, back to `coder`. Tell me about a high security finding that did not lead to a `BLOCK`. After 2 rounds on the same file or finding, stop and ask me to choose: fix it, or document it as a known limit. If two failed fix rounds share an assumption (same root cause or invariant), state that premise and check it with a quick read or probe before asking the user or trying another fix.
4. Run `qa` with the spec and coder's report.
5. Repeat steps 2 to 4 for each remaining slice.
6. Give me a short summary: files changed, tests, each agent's verdict, anything unverified. If any file changed after the last `security-reviewer` verdict, rerun it first: never push, or open or update a PR, without a verdict on the exact final diff, except for a docs-only change (`README*`, `CHANGELOG*`, `docs/`). Only I can waive a `BLOCK`. Ask me before you commit, push or open a PR.
7. After I approve and you push, run `ci-checker` and tell me whether the PR is ready to flip.
8. If `ci-checker` reports unresolved review threads, run `comment-triager` and show me its verdicts. Send the VALID items I approve to `coder`, rerun `reviewer`, `security-reviewer`, `qa` and `ci-checker`, then commit and push only with my OK.
