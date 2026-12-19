# Keychain secrets for Claude Code

Keep API tokens in the macOS Keychain instead of in `.env` files or your shell profile, and let Claude read them with `scripts/keychain-secret.sh` only when a command needs them.

In the commands below, `keychain-secret.sh` means the script's full path inside the installed plugin. Find it with `find ~/.claude/plugins -name keychain-secret.sh -path '*ai-productivity*'`, or link it into your `PATH` as shown at the end.

## Naming convention

Each secret is a **generic password** whose **service** is `claude.<NAME>`, where `<NAME>` is usually the env var the tool expects:

| Keychain service | Read with |
| --- | --- |
| `claude.GITHUB_TOKEN` | `keychain-secret.sh GITHUB_TOKEN` |
| `claude.OPENAI_API_KEY` | `keychain-secret.sh OPENAI_API_KEY` |
| `claude.SUPABASE_SERVICE_ROLE_KEY` | `keychain-secret.sh SUPABASE_SERVICE_ROLE_KEY` |

Names may use letters, digits, `.`, `_` and `-`, and cannot start with `.` or `-`. The account is your macOS user (`$USER`). An empty item counts as missing (exit 1).

To use another prefix, set `CLAUDE_KEYCHAIN_PREFIX` (for example `export CLAUDE_KEYCHAIN_PREFIX=work.`). To match only one account, set `CLAUDE_KEYCHAIN_ACCOUNT`.

## Add a secret (Terminal)

```bash
security add-generic-password -a "$USER" -s claude.GITHUB_TOKEN -w
```

Leaving `-w` as the **last** argument with no value makes `security` prompt for the password twice, so the token never lands in your shell history or in `ps`. Paste it at the prompt and press Enter. Never write `-w <token>` on the command line.

Optional extras: `-l "GitHub token for Claude"` sets a readable label, and `-j "comment"` adds a note.

## Update a secret

```bash
security add-generic-password -U -a "$USER" -s claude.GITHUB_TOKEN -w
```

`-U` updates the item if it exists instead of failing with "already exists".

## List your secrets

```bash
keychain-secret.sh list
```

It prints only the names under the prefix, never values. To see one item's attributes, also without the value:

```bash
security find-generic-password -s claude.GITHUB_TOKEN
```

## Read a secret yourself

```bash
security find-generic-password -s claude.GITHUB_TOKEN -w
```

This prints the value in your terminal. Don't run it inside a Claude session: there, use `keychain-secret.sh` inside `$(...)`.

## Delete a secret

```bash
security delete-generic-password -a "$USER" -s claude.GITHUB_TOKEN
```

## Using the Keychain Access app instead

1. Open **Keychain Access** (Spotlight: "Keychain Access" / "Acceso a Llaveros").
2. Pick the **login** keychain, then **File > New Password Item…**
3. **Keychain Item Name:** `claude.GITHUB_TOKEN` (this becomes the service).
4. **Account Name:** your macOS user name (run `whoami` if unsure).
5. **Password:** paste the token, then **Add**.

To update it, double-click the item, tick **Show password**, change it and **Save Changes**. To delete it, right-click it and choose **Delete**.

## The first-read prompt

The first time `security` reads an item, macOS asks whether it may use that item and may ask for your Mac password. Choose **Always Allow** so later reads by Claude are silent. **Allow** works for that one read only, and **Deny** makes the script exit with code 3.

Items you create with `security add-generic-password` in Terminal usually let `security` read them without a prompt. Items created in Keychain Access usually prompt once. You can review who may read an item in Keychain Access: open it, then the **Access Control** tab.

If a read fails with code 3 while you're away from the Mac (screen locked, SSH session), unlock the login keychain with `security unlock-keychain` and retry.

## How Claude uses it

The plugin's `keychain-secrets` skill tells Claude to read secrets only inside `$(...)` or with `run`, for example:

```bash
keychain-secret.sh run GH_TOKEN=GITHUB_TOKEN -- gh api user
TOKEN="$(keychain-secret.sh GITHUB_TOKEN)" && GH_TOKEN="$TOKEN" gh api user
```

Both stop if the lookup fails. Avoid `GH_TOKEN="$(keychain-secret.sh GITHUB_TOKEN)" gh api user` and `export X="$(...)"`: they ignore a failed lookup and run the command with an empty token.

A `PreToolUse` hook (`guard-keychain.sh`) blocks the usual ways a value could end up in the conversation: calling the script bare, `echo`ing the result, `security find-generic-password -w` outside `$(...)`, `-g`, and `dump-keychain -d`. It's a guardrail against accidents, not a security boundary.

## Use the script outside Claude

To call it from your own shell, link it into your `PATH`:

```bash
ln -s "$(find ~/.claude/plugins -name keychain-secret.sh -path '*ai-productivity*' | head -1)" ~/.local/bin/keychain-secret
keychain-secret run GH_TOKEN=GITHUB_TOKEN -- gh repo list
```
