#!/usr/bin/env bash
# PreToolUse(Bash) guard: blocks common ways a command could print a Keychain secret into
# the conversation. Exit 2 blocks the command and shows the reason to Claude.
#
# It reads one command's text only. It is a guardrail against accidents by a cooperative
# model, not a boundary against prompt injection or obfuscation. Known gaps (tested as
# allowed): TOKEN="$(...)" and then printing $TOKEN, `run NAME -- CMD` whose child prints
# its environment, a token in curl argv, and a script path hidden in a variable. If this
# file is missing the hook fails open (exit 126 or 127). Without jq it blocks any command
# whose text has keychain-secret or security, or whose command value it cannot read.
#
# Allowed:  TOKEN="$(keychain-secret.sh GITHUB_TOKEN)" && ...   (value stays in the shell)
#           keychain-secret.sh run GITHUB_TOKEN -- gh api user
#           keychain-secret.sh list | help
#           quoted mentions, such as grep 'security ... -w' docs/
# Blocked:  keychain-secret.sh GITHUB_TOKEN, or echo/backticks around a read
#           security find-*-password ... -w outside $(...), -g, dump-keychain -d; export, -i in command position
#           sh -c, -ce (also after -o NAME, --norc, --rcfile FILE) / eval / run -- env|printenv|set|export|sh -c around a read
#           curl -v|--trace*, set -x, bash -x in a command that reads a secret
#           a heredoc, or a quote that never closes, in a command that mentions the Keychain

block() {
  echo "guard-keychain: blocked: $1. Read secrets only inside \$(...), e.g. TOKEN=\"\$(keychain-secret.sh NAME)\", or use 'keychain-secret.sh run NAME -- CMD'. Never echo or print the value." >&2
  exit 2
}

input=$(cat)

# Prefilter on the raw payload, in bash only, so ordinary commands never start jq.
# A JSON \u escape or a backslash-newline could spell a keyword, so those go on to jq.
shopt -s nocasematch
case "$input" in
  *keychain-secret*|*security*|*'\u'*|*'\\\n'*) ;;
  *) exit 0 ;;
esac
shopt -u nocasematch

# Without jq, only the command value is checked (not cwd or description), by keyword alone.
if ! command -v jq >/dev/null 2>&1; then
  cmd=$(printf '%s\n' "$input" | sed -nE 's/.*"command"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)".*/\1/p' 2>/dev/null)
  # A command key that sed cannot read (an invalid byte, an escaped key) fails closed.
  if [ -z "$cmd" ]; then
    case "$input" in *'"command"'*|*'\u'*) block "jq is not installed and the command could not be read, so it cannot be checked" ;; esac
  fi
  bs=\\
  nl=$'\n'
  ph=$'\001'
  cmd=${cmd//"$bs$bs"/$ph}
  case "$cmd" in *"${bs}u"*) block "jq is not installed and the command has a \\u escape, so it cannot be checked" ;; esac
  cmd=${cmd//"${bs}n"/$nl}
  cmd=${cmd//$ph/$bs}
  cmd=${cmd//"$bs$nl"/}
  shopt -s nocasematch
  case "$cmd" in
    *keychain-secret*|*security*) block "jq is not installed, so the command cannot be checked" ;;
  esac
  exit 0
fi
cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null)
[ -z "$cmd" ] && exit 0
# Joined as the shell does (backslash-newline is removed), for the keyword checks only. The
# quote pass below joins on its own so that a comment ending in a backslash ends at the newline.
joined=${cmd//$'\\\n'/}

shopt -s nocasematch
case "$joined" in
  *keychain-secret*|*security*) ;;
  *) exit 0 ;;
esac
shopt -u nocasematch

has() { printf '%s' "$2" | grep -Eiq -- "$1"; }
has_cs() { printf '%s' "$2" | grep -Eq -- "$1"; }

S='[[:space:]]'
B='(^|[^[:alnum:]_.-])'
# The command reads a secret: keychain-secret anywhere; security, optional flags (each with an optional value) and a known read
# subcommand wherever security starts a word (also behind timeout, xargs or inside quotes); or security and
# any option or hyphenated word in command position: at a line start or after ; & | ( { ` $(,
# behind assignments, prefix commands, keywords, eval, a shell and options with their values.
# "security follow-ups" in prose, a quoted message or a comment is not a read.
PFX="(([A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*|sudo|env|command|exec|time|nohup|if|then|else|elif|while|until|do|!|eval"
PFX="$PFX|([^[:space:];&|()]*/)?(ba|z|da|k)?sh|[-+][^[:space:]]+(${S}+[^-+[:space:];&|][^[:space:];&|]*)?)${S}+)*"
reads_secret=0
SUBCMD="find-(generic|internet)-password|dump-keychain|export|import|cms|leaks|authorize"
has "keychain-secret|${B}security[\"']?${S}+(-[a-zA-Z]+(${S}+[^-[:space:];&|][^[:space:];&|]*)?${S}+)*(${SUBCMD})|(^|[;&|({\`]|\\\$\\()${S}*${PFX}[\"']?([^[:space:];&|()\"']*/)?security[\"']?${S}+(-[a-zA-Z]|[a-z]+-[a-z-]+)" "$joined" \
  && reads_secret=1

# Heredoc bodies are data whose quotes the passes below cannot pair, so fail closed.
if [ "$reads_secret" -eq 1 ] && printf '%s' "$joined" | grep -Eq '(^|[^<])<<($|[^<])'; then
  block "heredoc in a command that reads a secret: write the file first, read the secret in a separate command"
fi

# Drop # comments and quoted text so a mention (grep pattern, commit message) is not read
# as a command. Kept: a quoted single word or a quoted path to security or keychain-secret
# (as one word, with ; | & ( ) neutralised), and $(...) and backtick substitutions inside
# double quotes, which the shell runs. Exits 3 when a quote never closes.
stripped=$(printf '%s' "$cmd" | awk -v SQ="'" 'BEGIN { RS = "\001" }
  function keep(c, dq,   out, i, ch, depth, start) {
    if (c !~ /[ \t\n]/) { gsub(/[;|&()]/, "_", c); return c }
    if (tolower(c) ~ /(^|\/)(security|keychain-secret(\.sh)?)$/) { gsub(/[ \t\n;|&()]/, "_", c); return c }
    if (!dq) return " "
    out = " "
    for (i = 1; i <= length(c); i++) {
      ch = substr(c, i, 1)
      if (ch == "\\") i++
      else if (ch == "`") {
        start = i
        for (i++; i <= length(c) && substr(c, i, 1) != "`"; i++) ;
        out = out substr(c, start, i - start + 1) " "
      } else if (ch == "$" && substr(c, i + 1, 1) == "(") {
        start = i; depth = 0
        for (i++; i <= length(c); i++) {
          ch = substr(c, i, 1)
          if (ch == "(") depth++
          else if (ch == ")" && --depth == 0) break
        }
        out = out substr(c, start, i - start + 1) " "
      }
    }
    return out
  }
  {
    s = $0; n = length(s); out = ""; i = 1; open = 0
    while (i <= n) {
      ch = substr(s, i, 1)
      if (ch == "\\") { if (substr(s, i + 1, 1) != "\n") out = out substr(s, i, 2); i += 2; continue }
      if (ch == "#" && (i == 1 || substr(s, i - 1, 1) ~ /[ \t\n;&|(]/)) {
        while (i <= n && substr(s, i, 1) != "\n") i++
        continue
      }
      if (ch == SQ) {
        j = i + 1
        while (j <= n && substr(s, j, 1) != SQ) j++
        if (j > n) { open = 1; break }
        out = out keep(substr(s, i + 1, j - i - 1), 0); i = j + 1; continue
      }
      if (ch == "\"") {
        j = i + 1; depth = 0; bt = 0
        while (j <= n) {
          c2 = substr(s, j, 1)
          if (c2 == "\\") { j += 2; continue }
          if (c2 == "`") bt = !bt
          else if (c2 == "$" && substr(s, j + 1, 1) == "(") { depth++; j += 2; continue }
          else if (c2 == ")" && depth > 0) depth--
          else if (c2 == "\"" && depth == 0 && !bt) break
          j++
        }
        if (j > n) { open = 1; break }
        out = out keep(substr(s, i + 1, j - i - 1), 1); i = j + 1; continue
      }
      out = out ch; i++
    }
    printf "%s", out
    if (open) exit 3
  }')
# An open quote fails closed when the command reads a secret; otherwise there is nothing to hide.
[ $? -eq 3 ] && [ "$reads_secret" -eq 1 ] && block "a quote never closes, so the command cannot be checked"
# A redirect such as 2>&1 or &>f is not a command separator.
stripped=$(printf '%s' "$stripped" | sed -E 's/[0-9]*[<>]&[0-9-]*/ /g; s/&>/>/g')

# "security" as a command word, also as a path like /usr/bin/security.
SEC="${B}security${S}"
READ="keychain-secret|find-(generic|internet)-password"
SHELLS='(ba|z|da|k)?sh'
SHELLS_ANYCASE='([bB][aA]|[zZ]|[dD][aA]|[kK])?[sS][hH]'
# Never allowed, even inside $(...): these write secrets to stderr, dump or export them.
has "${SEC}[^|;&]*find-(generic|internet)-password[^|;&]*${S}-[a-zA-Z]*g" "$stripped" \
  && block "'security find-*-password -g' prints the password on stderr"
has "${SEC}[^|;&]*dump-keychain[^|;&]*${S}-[a-zA-Z]*d" "$stripped" \
  && block "'security dump-keychain -d' prints decrypted secrets"

# Echoing or backticking a substitution that reads a secret.
has "(echo|printf)${S}[^|;&]*\\\$\\([^()]*(${READ})" "$stripped" && block "echoing a secret prints it"
has "\`[^\`]*(${READ})" "$stripped" && block "backticks around a secret read; use \$(...) and keep the value in a variable"

# A shell option before -c: -o NAME, +o NAME, --rcfile FILE, a long option or a flag.
SHOPT="(([-+][a-zA-Z]*[oO]${S}+[a-zA-Z_]+|--(rcfile|init-file|emulate)${S}+[^[:space:]]+|--[a-zA-Z-]+(=[^[:space:]]*)?|[-+][a-zA-Z]+)${S}+)"

if [ "$reads_secret" -eq 1 ]; then
  # Case-sensitive so bash -C (noclobber) is not -c; the names match any case, as macOS does.
  has_cs "${B}([eE][vV][aA][lL]|${SHELLS_ANYCASE}${S}+${SHOPT}*-[a-zA-Z]*c[a-zA-Z]*)(${S}|\$)" "$stripped" \
    && block "a nested shell or eval hides what the command prints"
  has "${B}curl${S}([^|;&]*${S})?(-[a-zA-Z]*v[a-zA-Z]*|--verbose|--trace[a-z-]*)(${S}|=|\$)" "$stripped" \
    && block "curl verbose or trace output prints request headers"
  has "${B}(set|${SHELLS})${S}+(-[a-zA-Z]+${S}+)*(-[a-zA-Z]*x|-o${S}+xtrace)" "$stripped" \
    && block "shell tracing prints expanded values"
fi

# Drop every simple $( ... ) substitution; whatever reads a secret outside one prints it.
outside=$(printf '%s' "$stripped" | sed -E 's/\$\([^()]*\)//g')

has "${SEC}[^|;&]*find-(generic|internet)-password[^|;&]*${S}-[a-zA-Z]*w" "$outside" \
  && block "'security find-*-password -w' outside \$(...) prints the password"

# Checks on the command word of each segment (not a word in an argument, like `grep
# security -i` or `find -name keychain-secret.sh`). Prints the reason, if any.
# mode=sec: security export and security -i, on $stripped so $(...) contents count.
# mode=ks: keychain-secret.sh is fine only for list, run and help, and run's child must not
# print its environment, on $outside.
# shellcheck disable=SC2016 # an awk program, $ is awk syntax
COMMAND_WORDS='
  function base(w) { sub(/.*\//, "", w); return tolower(w) }
  {
    n = split($0, segs, /[;&|()]/)
    for (k = 1; k <= n; k++) {
      m = split(segs[k], w, /[ \t]+/)
      # Skip assignments, shell keywords and prefix commands, and the options of a prefix
      # command, with the value of an option that takes one (env -u A, sudo --user me). An
      # option not in the table fails closed when the command reads a secret.
      j = 1; prefix = ""
      while (j <= m) {
        x = w[j]
        if (x == "" || x ~ /^[A-Za-z_][A-Za-z0-9_]*=/ || \
            x ~ /^(bash|sh|zsh|!|\{|if|then|else|elif|while|until|do|case|in)$/) { j++; continue }
        if (x ~ /^(command|exec|env|sudo|time|nohup)$/) { prefix = x; j++; continue }
        if (prefix != "" && x ~ /^-/) {
          if (x == "--") { prefix = ""; j++; continue }
          if ((prefix == "sudo" && (x ~ /^-[ugChprtUD]$/ || x ~ /^--(user|group)$/)) || \
              (prefix == "env" && (x ~ /^-[uCSP]$/ || x == "--unset")) || \
              (prefix == "exec" && x == "-a")) { j += 2; continue }
          if ((prefix ~ /^(command|time)$/) || x ~ /^--[a-z-]+=/ || \
              (prefix == "sudo" && x ~ /^-[AbEeHiKklnPSsVvB]$/) || \
              (prefix == "env" && x ~ /^-[i0v]?$/) || \
              (prefix == "exec" && x ~ /^-[cl]$/)) { j++; continue }
          if (rs) { print prefix " option " x " is not known, so the command cannot be checked"; exit }
          j++; continue
        }
        break
      }
      if (j > m) continue
      if (mode == "sec") {
        if (base(w[j]) != "security") continue
        for (e = j + 1; e <= m; e++)
          if (w[e] ~ /^-[a-zA-Z]*i$/) { print "security -i runs commands the guard cannot see"; exit }
        for (e = j + 1; e <= m && w[e] ~ /^-/; e++) ;
        if (e <= m && tolower(w[e]) == "export") { print "security export writes Keychain items out"; exit }
        continue
      }
      if (base(w[j]) !~ /^keychain-secret(\.sh)?$/) continue
      sub_ = (j + 1 <= m) ? tolower(w[j + 1]) : ""
      if (sub_ !~ /^(list|run|help|-h|--help)?$/) { print "keychain-secret.sh " sub_ " outside $(...) prints the secret"; exit }
      if (sub_ != "run") continue
      for (d = j + 2; d <= m && w[d] != "--"; d++) ;
      child = (d + 1 <= m) ? base(w[d + 1]) : ""
      if (child ~ /^(env|printenv|set|export|declare|typeset)$/) { print "run -- " child " prints the secret"; exit }
      if (child ~ /^(ba|z|da|k)?sh$/)
        for (e = d + 2; e <= m && w[e] ~ /^[-+]/; e++) {
          if (w[e] ~ /^-[a-zA-Z]*c/) { print "run -- " child " -c can print the secret"; exit }
          if (w[e] ~ /^[-+][a-zA-Z]*[oO]$/ || w[e] ~ /^--(rcfile|init-file|emulate)$/) e++
        }
    }
  }'
bad=$(printf '%s\n' "$stripped" | awk -v mode=sec -v rs="$reads_secret" "$COMMAND_WORDS")
[ -n "$bad" ] && block "$bad"
bad=$(printf '%s\n' "$outside" | awk -v mode=ks -v rs="$reads_secret" "$COMMAND_WORDS")
[ -n "$bad" ] && block "$bad"

exit 0
