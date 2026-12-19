---
name: review
description: Read-only review of a PR, branch or the current diff with the reviewer, security-reviewer and qa agents in parallel, combined into one verdict. Posts nothing to GitHub.
argument-hint: "[PR number, URL or branch; empty for the current branch]"
disable-model-invocation: true
---

Review this target. If it is empty, review the current branch against its default branch:

$ARGUMENTS

1. Run the `reviewer`, `security-reviewer` and `qa` agents in parallel on the same target, plus `comment-triager` when a PR is given. Give qa the PR body or linked issue as the requirements.
2. Combine their reports into one answer:
   - The overall verdict first: **ship**, **ship with nits** or **changes needed**. Any critical or high finding, a `BLOCK`, `FALLS SHORT` or an ESCALATE triager item means changes needed. Any VALID triager item means at least ship with nits.
   - Then the findings, deduplicated and ranked critical to low, each with `file:line` and the fix.
   - Then qa's NOT MET and UNVERIFIED items.
3. Don't edit files, push, comment on or approve the PR. Ask me whether to hand the fixes to `coder`.
