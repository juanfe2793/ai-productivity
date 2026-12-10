---
name: ship
description: Run the full ai-productivity pipeline on a task, from refinement to a pushed PR, stopping for the user's OK before anything leaves the machine.
argument-hint: "<task, issue number or idea>"
disable-model-invocation: true
---

Ship this task with the dev-workflow pipeline:

$ARGUMENTS

Follow the dev-workflow skill step by step:

1. Run the `refiner` agent on the task above. If it ends in `NEEDS ANSWERS`, ask me its open questions, with its suggested answers, and stop until I reply.
2. Show me the goal, the acceptance criteria and the slices in a few lines. Then run `coder` on the first slice.
3. Run `reviewer` and `security-reviewer` in parallel on the result. Send critical and high findings back to `coder`, at most 3 loops.
4. Run `qa` with the spec and coder's report.
5. Repeat steps 2 to 4 for each remaining slice.
6. Give me a short summary: files changed, tests, each agent's verdict, anything unverified. Ask me before you commit, push or open a PR.
7. After I approve and you push, run `ci-checker` and tell me whether the PR is ready to flip.
