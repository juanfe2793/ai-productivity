---
name: keychain-secrets
description: How to get an API token or other secret (GitHub, AWS, OpenAI, Supabase, Vercel, any service) from the user's macOS Keychain with the plugin's keychain-secret.sh script, without printing it into the conversation. Use whenever a command, script, curl call or CLI needs a token, key or password that is not already in the environment, or when the user asks to store, read, list, update or delete a secret on their Mac.
---

# Keychain secrets

Tokens live in the macOS Keychain as generic passwords named `claude.<NAME>` (for example `claude.GITHUB_TOKEN`). The plugin's script reads them. The session context gives its full path; below it is written as `KS`, so replace `KS` with that literal path in every command. Don't put the path in a shell variable: the guard hook can only check a literal path.

If the path isn't in your context, find it with:

```bash
find ~/.claude/plugins -name keychain-secret.sh -path '*ai-productivity*' 2>/dev/null | head -1
```

## Rules

- A secret's value must never reach your output. Read it only inside `$(...)`, or with `run`. Never `echo`, `printf`, `cat`, log, `set -x` or write it to a file, and never paste it into code, a commit, a PR or a message.
- To check that a secret loaded, print its length, not its value: `echo "${#TOKEN}"`.
- Don't add, change or delete Keychain items yourself. Give the user the command from the guide below so they type the value themselves. A value you pass on the command line ends up in shell history and in this conversation.
- A `PreToolUse` hook (`guard-keychain.sh`) blocks the common ways of printing a secret. It's a guardrail, not a boundary: follow the rules anyway.

## Usage

Prefer `run`: it stops before the command if any lookup fails.

```bash
KS list                                              # which NAMEs exist (never values)
KS run GH_TOKEN=GITHUB_TOKEN -- gh api user          # VAR=NAME: env var name differs from the Keychain name
KS run OPENAI_API_KEY -- python3 script.py           # NAME alone: env var has the same name
TOKEN="$(KS GITHUB_TOKEN)" && GH_TOKEN="$TOKEN" gh api user   # when you need the value in a shell variable
```

With `$(...)`, make the assignment its own command and chain with `&&`, as above. `GH_TOKEN="$(KS X)" gh ...` and `export X="$(KS X)"` hide a failed lookup and run the command with an empty token, which can fall back to another login.

Each Bash call runs in a fresh shell, so read the secret in the same call that uses it.

## When it fails

| Exit | Meaning | What to do |
| --- | --- | --- |
| 1 | No item `claude.<NAME>`, or it is empty (off macOS, no env var `<NAME>`) | Run `KS list` for the right name. If it's missing or empty, give the user the add or update command from the guide. |
| 2 | Bad name or usage | Names use letters, digits, `.`, `_`, `-`, and don't start with `.` or `-`. |
| 3 | Keychain locked or access denied | Ask the user to unlock the Mac or press **Always Allow** on the Keychain prompt, then retry. |

The first read of each item shows a macOS prompt asking whether `security` may use it. Tell the user to expect it and to choose **Always Allow**, so later reads are silent.

Off macOS (Linux, cloud sessions) the script reads an env var with the same NAME instead, so the same commands work wherever that var is exported.

Full setup guide for the user: `docs/keychain-secrets.md` in the plugin.
