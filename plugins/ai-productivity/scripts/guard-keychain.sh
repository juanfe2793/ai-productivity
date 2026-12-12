#!/usr/bin/env bash
# PreToolUse(Bash) guard: blocks commands that would print a Keychain secret into the
# conversation. Exit 2 blocks the command and shows the reason to Claude.
# A guardrail against accidents, not a security boundary.
#
# Allowed:  TOKEN="$(keychain-secret.sh GITHUB_TOKEN)" ...   (value stays in the shell)
#           keychain-secret.sh run GITHUB_TOKEN -- gh api user
#           keychain-secret.sh list | help
# Blocked:  keychain-secret.sh GITHUB_TOKEN                   (value goes to stdout = transcript)
#           security find-generic-password ... -w             (outside $(...))
#           security find-generic-password ... -g             (prints the password on stderr)
#           security dump-keychain -d                         (dumps decrypted secrets)

input=$(cat)
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty')
[ -z "$cmd" ] && exit 0

# Fast exit for the common case.
case "$cmd" in
  *keychain-secret*|*security*) ;;
  *) exit 0 ;;
esac

block() {
  echo "guard-keychain: blocked: $1. Read secrets only inside \$(...), e.g. TOKEN=\"\$(keychain-secret.sh NAME)\", or use 'keychain-secret.sh run NAME -- CMD'. Never echo or print the value." >&2
  exit 2
}

S='[[:space:]]'

# Never allowed, even inside $(...): these write secrets to stderr or dump them all.
if printf '%s' "$cmd" | grep -Eq "security${S}[^|;&]*find-(generic|internet)-password[^|;&]*${S}-[a-zA-Z]*g"; then
  block "'security find-*-password -g' prints the password on stderr"
fi
if printf '%s' "$cmd" | grep -Eq "security${S}[^|;&]*dump-keychain[^|;&]*${S}-[a-zA-Z]*d"; then
  block "'security dump-keychain -d' prints decrypted secrets"
fi

# Echoing a substitution that reads a secret prints it too.
if printf '%s' "$cmd" | grep -Eq "(echo|printf)${S}[^|;&]*\\\$\\([^()]*(keychain-secret|find-(generic|internet)-password)"; then
  block "echoing a secret prints it"
fi

# Drop every simple $( ... ) substitution; whatever reads a secret outside one prints it.
outside=$(printf '%s' "$cmd" | sed -E 's/\$\([^()]*\)//g')

if printf '%s' "$outside" | grep -Eq "security${S}[^|;&]*find-(generic|internet)-password[^|;&]*${S}-[a-zA-Z]*w"; then
  block "'security find-*-password -w' outside \$(...) prints the password"
fi

# keychain-secret.sh outside $(...) is fine only for list, run and help.
rest="$outside"
while :; do
  case "$rest" in
    *keychain-secret*) rest="${rest#*keychain-secret}" ;;
    *) break ;;
  esac
  rest="${rest#.sh}"
  rest="${rest#\"}"
  rest="${rest#\'}"
  sub=$(printf '%s' "$rest" | sed -E 's/^[[:space:]]+//' | awk '{ print $1; exit }')
  case "$sub" in
    list|run|help|-h|--help|"") ;;
    *) block "'keychain-secret.sh $sub' outside \$(...) prints the secret" ;;
  esac
done

exit 0
