#!/usr/bin/env bash
# PreToolUse(Bash) guard: blocks commands that would print a Keychain secret into the
# conversation. Exit 2 blocks the command and shows the reason to Claude.
# A guardrail against accidents, not a security boundary.
#
# Allowed:  TOKEN="$(keychain-secret.sh GITHUB_TOKEN)" && ... (value stays in the shell)
#           keychain-secret.sh run GITHUB_TOKEN -- gh api user
#           keychain-secret.sh list | help
# Blocked:  keychain-secret.sh GITHUB_TOKEN                   (value goes to stdout = transcript)
#           security find-generic-password ... -w             (outside $(...))
#           security find-generic-password ... -g             (prints the password on stderr)
#           security dump-keychain -d                         (dumps decrypted secrets)

input=$(cat)
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty')
[ -z "$cmd" ] && exit 0
# Join backslash-newline continuations, as the shell does, so a split command is checked whole.
cmd=${cmd//$'\\\n'/ }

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
# "security" as a command word, also when written as a quoted path like "/usr/bin/security".
SEC="security[\"']?${S}"

# Never allowed, even inside $(...): these write secrets to stderr or dump them all.
if printf '%s' "$cmd" | grep -Eq "${SEC}[^|;&]*find-(generic|internet)-password[^|;&]*${S}-[a-zA-Z]*g"; then
  block "'security find-*-password -g' prints the password on stderr"
fi
if printf '%s' "$cmd" | grep -Eq "${SEC}[^|;&]*dump-keychain[^|;&]*${S}-[a-zA-Z]*d"; then
  block "'security dump-keychain -d' prints decrypted secrets"
fi

# Echoing a substitution that reads a secret prints it too.
if printf '%s' "$cmd" | grep -Eq "(echo|printf)${S}[^|;&]*\\\$\\([^()]*(keychain-secret|find-(generic|internet)-password)"; then
  block "echoing a secret prints it"
fi

# Drop every simple $( ... ) substitution; whatever reads a secret outside one prints it.
outside=$(printf '%s' "$cmd" | sed -E 's/\$\([^()]*\)//g')

if printf '%s' "$outside" | grep -Eq "${SEC}[^|;&]*find-(generic|internet)-password[^|;&]*${S}-[a-zA-Z]*w"; then
  block "'security find-*-password -w' outside \$(...) prints the password"
fi

# keychain-secret.sh run as a command (not just named in an argument, like `find -name
# keychain-secret.sh` or a path to the keychain-secrets skill) is fine only for list, run
# and help. Prints the offending subcommand, if any.
bad=$(printf '%s\n' "$outside" | awk -v SQ="'" '
  # Keep quoted words whole: blank out spaces inside quotes.
  function protect(str,   out, i, c, q) {
    out = ""; q = ""
    for (i = 1; i <= length(str); i++) {
      c = substr(str, i, 1)
      if (q == "" && (c == "\"" || c == SQ)) q = c
      else if (c == q) q = ""
      else if (q != "" && c ~ /[ \t]/) c = "\001"
      out = out c
    }
    return out
  }
  function unquote(w) { gsub("[\"" SQ "]", "", w); return w }
  {
    line = protect($0)
    n = split(line, segs, /[;&|()]/)
    for (k = 1; k <= n; k++) {
      m = split(segs[k], w, /[ \t]+/)
      j = 1
      while (j <= m && (w[j] == "" || w[j] ~ /^[A-Za-z_][A-Za-z0-9_]*=/ || \
             w[j] ~ /^(command|exec|env|sudo|time|nohup|bash|sh|zsh|!|\{)$/)) j++
      if (j > m) continue
      if (unquote(w[j]) !~ /(^|\/)keychain-secret(\.sh)?$/) continue
      sub_ = (j + 1 <= m) ? unquote(w[j + 1]) : ""
      if (sub_ !~ /^(list|run|help|-h|--help)?$/) { print sub_; exit }
    }
  }')
[ -n "$bad" ] && block "'keychain-secret.sh $bad' outside \$(...) prints the secret"

exit 0
