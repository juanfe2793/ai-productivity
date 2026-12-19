#!/usr/bin/env bash
# PreToolUse(Bash) guard for the plugin's read-only subagents. Exit 2 blocks the command.
# A guardrail against accidents, not a security boundary.
# Known limit: quoted text is opaque unless it follows `sh|bash|eval -c`, so a command
# passed as a string to python -c, ssh, awk, watch and the like is not scanned.
#
# Plugin agents can't carry their own hooks, so this runs as a plugin-wide hook
# and only acts when the call comes from one of the read-only agents below.
# The main session and the coder agent pass through untouched.

# Byte semantics for awk, sed and grep: a stray UTF-8 byte must not make them fail.
export LC_ALL=C

read_only_agent() {
  case "$1" in
    refiner|reviewer|security-reviewer|qa|ci-checker|deploy-verifier|comment-triager) ;;
    *:refiner|*:reviewer|*:security-reviewer|*:qa|*:ci-checker|*:deploy-verifier|*:comment-triager) ;;
    *) return 1 ;;
  esac
}

input=$(cat)

if ! command -v jq >/dev/null 2>&1; then
  # Without jq, read agent_type with grep, and block only a read-only agent.
  agent=$(printf '%s' "$input" | grep -oE '"agent_type"[[:space:]]*:[[:space:]]*"[^"]*"' | sed -E 's/.*"([^"]*)"$/\1/')
  read_only_agent "$agent" || exit 0
  echo "readonly-bash: blocked (jq is not installed, so the command cannot be checked) for agent '$agent'." >&2
  exit 2
fi

agent=$(printf '%s' "$input" | jq -r '.agent_type // empty' 2>/dev/null) || {
  echo "readonly-bash: blocked (hook input is not valid JSON)." >&2
  exit 2
}
read_only_agent "$agent" || exit 0

block() {
  echo "readonly-bash: blocked ($1) for agent '$agent'. This agent is read-only; report what you would run instead." >&2
  exit 2
}

cmd=$(printf '%s' "$input" | jq -r '.tool_input.command // empty' 2>/dev/null) || block "hook input is not valid JSON"
[ -z "$cmd" ] && exit 0
[ "${#cmd}" -gt 8192 ] && block "command too long to check"

# Join \<newline> and turn the other newlines into ;, in awk because ${x//$nl/;} is quadratic in bash 3.2.
oneline=$(printf '%s' "$cmd" | awk 'NR > 1 && !cont { printf ";" } { cont = sub(/\\$/, ""); printf "%s", $0 }') ||
  block "awk failed"
[ -z "$oneline" ] && block "awk printed nothing"

# grep -oE over $1. No match is fine; a grep error blocks. Call as x=$(grep_o ...) || exit 2.
grep_o() {
  local out rc
  out=$(printf '%s' "$1" | grep -oE -- "$2")
  rc=$?
  [ "$rc" -gt 1 ] && block "grep failed"
  printf '%s' "$out"
}

# sed -E over $1. A sed error, or output that does not end in the x sed appends to the last line,
# blocks. The x also keeps the newlines sed printed, so an empty result line still counts as output.
sed_or_block() {
  [ -z "$1" ] && return 0
  local out
  out=$(printf '%s\n' "$1" | sed -E -e "$2" -e '$s/$/x/') || block "sed failed"
  [ "${out#"${out%?}"}" = x ] || block "sed printed no sentinel"
  out=${out%x}
  printf '%s' "$out"
}

# grep -Eq: true on a match, false on none, and a grep error blocks.
has() {
  local rc
  printf '%s' "$1" | grep -Eq ${3:+"$3"} -- "$2"
  rc=$?
  [ "$rc" -gt 1 ] && block "grep failed"
  return "$rc"
}

S='[[:space:]]'
# flatten_quotes leaves Q where a quote closed, so a quoted word such as "tee" is not a bare verb.
Q=$'\037'
# End of a verb: whitespace, end of input, a command separator or a closing quote.
E="(${S}|\$|[;&|)\"'${Q}])"
# Start of a command word.
B="(^|[;&|(]|${S})"

# Quoted text in an argument becomes one opaque word: the quotes go, and whitespace and shell
# metacharacters inside turn into _, so `grep "git push"` or `grep "a>b"` match nothing.
# In command position (start, after ; & | ( ) newline, $( or a backtick, after assignments and
# prefixes such as env or sudo) only the quote characters go, so "git" push is git push.
# An unquoted # that starts a word outside ${...} drops the rest of the line, before \<newline>
# joins lines. Quote, ${, arithmetic and array (x=( ) state carry across lines, where << is not a
# heredoc, and an open quote or heredoc at the end of the input exits 3. Heredoc bodies are
# skipped, unless ip=1 (an interpreter is
# named in the command): then they are scanned, and must close their quotes before the
# terminator. A delimiter with $, a backtick or \<newline> exits 3. With pl=1 (payloads) each
# line stands alone.
flatten_quotes() {
  printf '%s' "$1" | LC_ALL=C awk -v pl="${2:-0}" -v ip="${3:-0}" '
  function word() { if (!inw) { inw = 1; wcp = cp } }
  function put(x) { word(); out = out x; wd = wd x }
  function endw(  w) {
    if (!inw) return
    inw = 0; w = wd; wd = ""
    if (!wcp) { cp = 0; return }
    if (rt) { rt = 0; cp = 1 }
    else if (w ~ /^[0-9]*[<>]/) { cp = 1; rt = (w ~ /[<>&]$/) }
    else if (w ~ /^[A-Za-z_][A-Za-z0-9_]*[+]?=/) cp = 1
    else if (pre && w ~ /^-/) cp = 1
    else if (w ~ /^(env|sudo|command|exec|time|nohup|nice|xargs|builtin)$/) { cp = 1; pre = 1 }
    else if (w ~ /^(!|[{]|if|then|else|elif|do|while|until)$/) cp = 1
    else { cp = 0; pre = 0 }
  }
  function sep() { endw(); cp = 1; pre = 0; rt = 0 }
  BEGIN { cp = 1 }
  {
    s = $0; n = length(s); out = ""
    if (pl) { q = ""; dp = 0; ar = 0; sb = 0; inw = 0; wd = ""; cp = 1; pre = 0; rt = 0; cont = 0 }
    else if (hb) {
      t = s
      if (hs[hi]) sub(/^\t+/, "", t)
      if (t == ht[hi]) {
        if (ip && (q != "" || cont || dp || ar || sb)) bad = 1
        if (++hi > hn) { hb = 0; hn = 0 }
        next
      }
      if (!ip) next
    }
    if (!cont && q == "") ws = 1
    cont = 0
    for (i = 1; i <= n; i++) {
      c = substr(s, i, 1)
      if (q != "") {
        if ((c == "\047" && q == "$") || c == q) { q = ""; if (!wcp) out = out "\037" }
        else if ((q == "\"" || q == "$") && c == "\\") {
          if (i == n && q == "\"") cont = 1
          else { put("_"); i++ }
        }
        else if (index(" \t<>;&|()", c)) put("_")
        else put(c)
        continue
      }
      if (c == "#" && ws && dp == 0) break
      ws = index(" \t;&|(", c) > 0
      c2 = substr(s, i + 1, 1)
      if (c == " " || c == "\t") { endw(); out = out c }
      else if (c == "$" && c2 == "\047") { word(); q = "$"; i++ }
      else if (c == "\047" || c == "\"") { word(); q = c }
      else if (c == "\\") {
        if (i == n) cont = 1
        else { put(c2); i++ }
      }
      else if (c == "$" && c2 == "{") { dp++; put("${"); i++ }
      else if (dp && (c == "{" || c == "}")) { dp += (c == "{") ? 1 : -1; put(c) }
      else if (c == "$" && c2 == "[") { sb++; put("$["); i++ }
      else if (c == "[" && inw && wd ~ /^[A-Za-z_][A-Za-z0-9_]*$/) { sb++; put(c) }
      else if (sb && (c == "[" || c == "]")) { sb += (c == "[") ? 1 : -1; put(c) }
      else if ((c == "$" && substr(s, i + 1, 2) == "((") || (c == "(" && c2 == "(" && (!inw || wd ~ /^(for|if|elif|while|until|then|else|do|time|!|[{])$/) && !ar)) {
        ar += 2; sep()
        if (c == "$") { out = out "$(("; i += 2 } else { out = out "(("; i++ }
      }
      else if (c == "(" && inw && wd ~ /^[A-Za-z_][A-Za-z0-9_]*[+]?=$/) { sa = 1; sep(); out = out c }
      else if (index(";&|()`", c)) {
        if (ar && c == "(") ar++
        else if (ar && c == ")") ar--
        sep(); out = out c
      }
      else if (c == "<" && c2 == "<" && !pl && !ar && !dp && !sb) {
        if (substr(s, i + 2, 1) == "<") { put("<<<"); i += 2; continue }
        if (hb || sa) bad = 1
        j = i + 2; strip = 0; w = ""
        if (substr(s, j, 1) == "-") { strip = 1; j++ }
        while (j <= n && index(" \t", substr(s, j, 1))) j++
        while (j <= n) {
          d = substr(s, j, 1)
          if (index(" \t;&|()<>", d)) break
          if (d == "$" || d == "`" || (d == "\\" && j == n)) bad = 1
          if (d == "\047" || d == "\"") {
            k = index(substr(s, j + 1), d)
            if (k == 0) { bad = 1; j = n + 1; break }
            if (index(substr(s, j + 1, k - 1), "$") || index(substr(s, j + 1, k - 1), "`")) bad = 1
            w = w substr(s, j + 1, k - 1); j += k + 1
          }
          else if (d == "\\") { w = w substr(s, j + 1, 1); j += 2 }
          else { w = w d; j++ }
        }
        if (w == "") { put("<<"); i++; continue }
        ht[++hn] = w; hs[hn] = strip
        put("<<" w); i = j - 1
      }
      else put(c)
    }
    if (q != "") { if (!cont) put("_") }
    else if (!cont) { sep(); out = out ";"; if (hn && !hb) { hb = 1; hi = 1 } }
    printf "%s", out
  }
  END { exit ((!pl && (q != "" || hn || bad)) ? 3 : 0) }'
}

# Code that runs even though it is quoted: sh -c / bash -c / eval payloads, $(...) and backticks.
# A quoted here-string straight after a shell name is a payload too: bash <<<'git push'.
SHELLS='((ba|z|da|k|c|tc|a|mk|rba)?sh|fish)'
p1=$(grep_o "$oneline" "((eval|(ba|z|da)?sh${S}+(-[A-Za-z]+${S}+)*-[A-Za-z]*c)${S}*|${SHELLS}${S}*<<<${S}*)('[^']*'|\"[^\"]*\")") || exit 2
p1=$(sed_or_block "$p1" "s/^[^'\"]*['\"]//; s/['\"]\$//") || exit 2
# shellcheck disable=SC2016  # literal $( and backticks are intended
p2=$(grep_o "$oneline" '\$\([^()]*\)|`[^`]*`') || exit 2
# shellcheck disable=SC2016
p2=$(sed_or_block "$p2" 's/^(\$\(|`)//; s/(\)|`)$//') || exit 2
payloads=$p1
[ -n "$p2" ] && payloads=${payloads:+$payloads$'\n'}$p2
pscan=$(flatten_quotes "$payloads" 1) || block "awk failed"
[ -n "$payloads" ] && [ -z "$pscan" ] && block "awk printed nothing"
# A heredoc body is data unless an interpreter, xargs, ssh, eval or source could run it.
ip=0
has "$cmd" "(^|[^A-Za-z0-9_.-])(${SHELLS}|source|eval|exec|xargs|ssh|env)([^A-Za-z0-9_.-]|\$)" && ip=1
has "$cmd" "(^|[[:space:];&|()\`\"'])\.(\$|[[:space:];&|()\`\"'])" && ip=1
cscan=$(flatten_quotes "$cmd" 0 "$ip") || block "unterminated quote or heredoc"
[ -z "$cscan" ] && block "awk printed nothing"
scan="$pscan;$cscan"
scan=$(sed_or_block "$scan" "s/(logs${S}+)start-query/\1query/g") || exit 2
# The scan without redirects, for the checks that read arguments word by word.
words=$(sed_or_block "$scan" "s/[0-9]*(&>>?|>[>|&]?|<<?)${S}*[^[:space:];&|()<>]*//g") || exit 2

# git (bare or by path), then its leading options (-C dir, -c key=value, --opt[=v], -x), then the subcommand.
# The separate-value options are every one git.c accepts; git rejects any other option before
# running a subcommand, so a subcommand cannot hide behind an option missing from this list.
GIT="(^|[;&|(/]|${S})git(${S}+(-[Cc]${S}+[^[:space:];&|)]+|--(git-dir|work-tree|namespace|super-prefix|config-env|shallow-file|attr-source)${S}+[^[:space:];&|)]+|-[^[:space:];&|)]+))*${S}+"
# aws options (--opt, --opt value, --opt=value), allowed both before the service and before the verb.
AOPT="(${S}+--[A-Za-z-]+((=|${S}+)[^-[:space:];&|)][^[:space:];&|)]*)?)*${S}+"
# aws (bare or by path), then its global options, then the service.
AWS="(^|[;&|(/]|${S})aws${AOPT}"
# curl short options that take no value, so they can sit before X, d, G or o in one word.
CB='[0-9sSLvikfgGNnqjJlMpRBZ#]'
# Options before a subcommand: -n x, --context x, --namespace=x, --debug, -I{}.
OPTS="(${S}+-{1,2}[A-Za-z0-9][^[:space:];&|)=]*((=|${S}+)[^-[:space:];&|)][^[:space:];&|)]*)?)*${S}+"
# Prefix options that take the next word as their value (sudo -u, env -u, timeout -s ...).
OV="(-[ugskC]|--(user|group|signal|kill-after|unset|chdir))${S}+[^-[:space:];&|)][^[:space:];&|)]*"
# start of a command: separator, then prefixes, assignments or keywords
CMD="(^|[;&|(\`])${S}*(((/[^[:space:];&|)]*/)?(sudo|env|command|exec|time|nohup|nice|setsid|stdbuf|coproc|builtin|timeout)|!|[{]|if|then|else|elif|do|while|until|[A-Za-z_][A-Za-z0-9_]*=[^[:space:];&|)]*|[0-9][^[:space:];&|)]*)(${S}+(${OV}|-[^[:space:];&|)]*)(${S}+[0-9][^[:space:];&|)]*)?)*${S}+)*"
KILL="(/[^[:space:];&|)]*/)?(kill|pkill|killall)(${E}|[<>])"

deny=(
  "${GIT}(push|commit|merge|rebase|reset|restore|clean|cherry-pick|am|apply|pull)${E}"
  "${GIT}(checkout|switch|add|revert|clone|init)${E}"
  "${GIT}remote(${S}+-[^[:space:];&|)]+)*${S}+(add|remove|rm|set-url|rename)${E}"
  "gh[^|;&]*${S}(pr|issue)${S}+(edit|comment|ready|merge|close|reopen|review|create|lock|unlock|checkout)${E}"
  "gh[^|;&]*${S}(release|repo|workflow|run|secret|variable)${S}+(create|delete|edit|rename|archive|run|rerun|cancel|set|remove)${E}"
  "gh${S}+api[^|;&]*(-X${S}*|--method[ =])(POST|PUT|PATCH|DELETE)"
  "gh${S}+api[^|;&]*--input"
  "(terraform|tofu)(${S}+-[^[:space:]]+)*${S}+(apply|destroy|import|taint|untaint|force-unlock|state${S}+(rm|mv|push))"
  "kubectl${OPTS}(apply|create|delete|patch|edit|scale|replace|rollout|drain|cordon|label|annotate|exec|run|port-forward|config${S}+use-context)${E}"
  "helm${OPTS}(install|upgrade|uninstall|rollback)${E}"
  "${AWS}s3${AOPT}(cp|mv|rm|sync|rb|mb)${E}"
  "${AWS}[a-z0-9][a-z0-9-]*${AOPT}((create|delete|put|update|modify|terminate|run|start|stop|reboot|attach|detach|associate|disassociate|register|deregister|tag|untag|invoke|send|publish|authorize|revoke|deploy|execute|rotate|change|assume)(-[a-z0-9-]+)?|batch-(write|delete)-[a-z0-9-]+)${E}"
  "curl[^|;&]*(${S}-${CB}*X${S}*|--request(=|${S}+))(POST|PUT|PATCH|DELETE)"
  "curl[^|;&]*${S}(-F|--form|-T|--upload-file|--json)(${S}|=)"
  "wget[^|;&]*${S}--(post-data|post-file|body-data|body-file|method)(${S}|=)"
  "find[^|;&]*${S}-delete${E}"
  "wizcli${S}+(auth|install|uninstall|tag)${E}"
  "snyk${S}+(monitor|auth|config|ignore|code|container${S}+monitor)${E}"
  "(^|[;&|(/]|${S})sed(${S}+[^[:space:];&|)]+)*${S}+(-[a-zA-Z]*i|--in-place)"
  "${B}(mv|rsync|truncate|dd|chmod|chown|ln)${S}"
  "${B}xargs${OPTS}(rm|mv|cp|rsync|tee|truncate|dd|chmod|chown|ln)${E}"
)

for pattern in "${deny[@]}"; do
  has "$scan" "$pattern" && block "matches /$pattern/"
done

# kill, pkill, killall: checked on a scan where command -v/-V only names a verb, so only these rules see that change.
kill_deny=(
  "${CMD}${KILL}"
  "(^|[;&|(/]|${S})xargs(${S}+((-[A-Za-z0-9]*[nPIELsdaJRS]|--(max-args|max-procs|max-lines|max-chars|arg-file|delimiter|eof|process-slot-var))${S}+[^-[:space:];&|)][^[:space:];&|)]*|-[^[:space:];&|)]*))*${S}+((/[^[:space:];&|)]*/)?(sudo|env|nice|nohup)(${S}+(${OV}|-[^[:space:];&|)]*))*${S}+)?${KILL}"
)
kscan=$(sed_or_block "$scan" "s/command${S}+-[vV]${S}+/command_v_/g") || exit 2
for pattern in "${kill_deny[@]}"; do
  has "$kscan" "$pattern" && block "matches /$pattern/"
done

# git stash is read-only only as list/show, git worktree only as list.
x=$(grep_o "$words" "${GIT}(stash|worktree)(${S}+[^[:space:];&|)]+)?${E}") || exit 2
x=$(sed_or_block "$x" "s/[;&|)]\$//; s/.*${S}(stash|worktree)(${S}|\$)/\1 /") || exit 2
while IFS= read -r inv; do
  [ -z "$inv" ] && continue
  read -r verb arg _ <<<"$inv"
  case "$verb $arg" in
    'stash list' | 'stash show' | 'worktree list') ;;
    *) block "git $verb $arg" ;;
  esac
done <<<"$x"

set -f
# git branch only lists: listing options, and a name only with --list.
check_git_branch() {
  local w list='' named='' next=''
  for w in $1; do
    if [ -n "$next" ]; then
      next=''
      continue
    fi
    case "$w" in
      --list) list=1 ;;
      --all | --remotes | --show-current | --verbose | --quiet | --ignore-case | --no-color | --no-column | \
        --no-abbrev | --omit-empty | --color* | --column* | --abbrev=* | --sort=* | --format=* | \
        --contains=* | --no-contains=* | --merged=* | --no-merged=* | --points-at=*) ;;
      --sort | --format | --contains | --no-contains | --merged | --no-merged | --points-at) next=1 ;;
      --*) block "git branch $w" ;;
      -*)
        case "${w#-}" in *[!arvqil]*) block "git branch $w" ;; esac
        case "$w" in *l*) list=1 ;; esac
        ;;
      *) named=1 ;;
    esac
  done
  [ -n "$named" ] && [ -z "$list" ] && block "git branch with a name creates a branch"
  return 0
}

# git tag only lists: listing options, and a name only with an option that implies --list.
check_git_tag() {
  local w list='' named='' next=''
  for w in $1; do
    if [ -n "$next" ]; then
      next=''
      continue
    fi
    case "$w" in
      -l | --list | --contains | --no-contains | --merged | --no-merged | --points-at | \
        --contains=* | --no-contains=* | --merged=* | --no-merged=* | --points-at=*) list=1 ;;
      -n*)
        case "${w#-n}" in *[!0-9]*) block "git tag $w" ;; esac
        list=1
        ;;
      --sort=* | --format=* | --) ;;
      --sort | --format) next=1 ;;
      -*) block "git tag $w" ;;
      *) named=1 ;;
    esac
  done
  [ -n "$named" ] && [ -z "$list" ] && block "git tag with a name creates a tag"
  return 0
}

# git config reads: one key, a --get/--list mode, or the get/list subcommand.
check_git_config() {
  local w get='' pos=0 next=''
  for w in $1; do
    if [ -n "$next" ]; then
      next=''
      continue
    fi
    case "$w" in
      --get | --get-all | --get-regexp | --get-urlmatch | --get-color | --get-colorbool | -l | --list) get=1 ;;
      --global | --system | --local | --worktree | --includes | --no-includes | --show-origin | --show-scope | \
        --name-only | -z | --null | --bool | --int | --bool-or-int | --path | --expiry-date | \
        --file=* | --blob=* | --type=* | --default=*) ;;
      -f | --file | --blob | --type | --default) next=1 ;;
      -*) block "git config $w" ;;
      *)
        pos=$((pos + 1))
        if [ "$pos" = 1 ]; then
          case "${w//$Q/}" in
            get | list) return 0 ;;
            set | unset | rename-section | remove-section | edit) block "git config $w" ;;
          esac
        fi
        ;;
    esac
  done
  [ -z "$get" ] && [ "$pos" -gt 1 ] && block "git config with a value sets it"
  return 0
}

x=$(grep_o "$words" "${GIT}branch(${S}+[^[:space:];&|)]+)*") || exit 2
x=$(sed_or_block "$x" "s#${GIT}branch##") || exit 2
while IFS= read -r inv; do
  check_git_branch "$inv"
done <<<"$x"

x=$(grep_o "$words" "${GIT}tag(${S}+[^[:space:];&|)]+)*") || exit 2
x=$(sed_or_block "$x" "s#${GIT}tag##") || exit 2
while IFS= read -r inv; do
  check_git_tag "$inv"
done <<<"$x"

x=$(grep_o "$words" "${GIT}config(${S}+[^[:space:];&|)]+)*") || exit 2
x=$(sed_or_block "$x" "s#${GIT}config##") || exit 2
while IFS= read -r inv; do
  check_git_config "$inv"
done <<<"$x"

# True when the path is under a temp dir and has no .. segment.
under_tmp() {
  set -- "${1//$Q/}"
  case "$1" in
    .. | ../* | */.. | */../*) return 1 ;;
  esac
  # shellcheck disable=SC2016  # literal $TMPDIR is intended
  case "$1" in
    /tmp/* | /private/tmp/* | /var/folders/* | /private/var/folders/*) return 0 ;;
    '$TMPDIR/'* | '${TMPDIR}/'*) return 0 ;;
  esac
  return 1
}

x=$(grep_o "$words" "${B}rm(${S}+[^[:space:];&|)]+)*") || exit 2
x=$(sed_or_block "$x" "s/^[;&|(]//") || exit 2
while IFS= read -r inv; do
  for arg in ${inv#*rm}; do
    case "$arg" in -*) continue ;; esac
    under_tmp "$arg" || block "rm outside \$TMPDIR: $arg"
  done
done <<<"$x"

# tee and cp may only write under a temp dir: every tee file, and cp's last argument without -t.
x=$(grep_o "$words" "${B}(tee|cp)(${S}+[^[:space:];&|)]+)*(${S}|\$|[;&|)])") || exit 2
x=$(sed_or_block "$x" "s/^[;&|(]//; s/[;&|)]\$//") || exit 2
while IFS= read -r inv; do
  # shellcheck disable=SC2086  # word splitting is intended, globbing is off
  set -- $inv
  verb=${1:-}
  [ "$verb" = tee ] || [ "$verb" = cp ] || continue
  shift
  last=''
  for arg in "$@"; do
    case "$arg" in
      --t*) block "$verb --target-directory" ;;
      --*) continue ;;
      -*t*) block "$verb -t" ;;
      -*) continue ;;
    esac
    if [ "$verb" = tee ]; then
      under_tmp "$arg" || block "tee outside \$TMPDIR: $arg"
    fi
    last=$arg
  done
  if [ "$verb" = cp ] && { [ "$#" -lt 2 ] || ! under_tmp "$last"; }; then
    block "cp outside \$TMPDIR: ${last:-no target}"
  fi
done <<<"$x"

curl_output() {
  case "${1//$Q/}" in
    - | /dev/null) ;;
    *) under_tmp "$1" || block "curl output to $1" ;;
  esac
}

# curl: data without -G implies POST; -o must name a temp path; -O writes to the current dir.
check_curl() {
  local w flags c next=''
  if has "$1" "${S}(-${CB}*d|--data[a-z-]*(${S}|=))"; then
    has "$1" "${S}(-${CB}*G${CB}*|--get)${E}" || block "curl with data implies POST"
  fi
  for w in ${1#curl}; do
    if [ -n "$next" ]; then
      [ "$next" = o ] && curl_output "$w"
      next=''
      continue
    fi
    case "$w" in
      --output=*) curl_output "${w#--output=}" ;;
      --output) next=o ;;
      --remote-name | --remote-name-all) block "curl -O writes to the current directory" ;;
      --*) ;;
      -?*)
        flags=${w#-}
        while [ -n "$flags" ]; do
          c=${flags:0:1}
          flags=${flags:1}
          case "$c" in
            [0-9sSLvikfgGNnqjJlMpRBZ#]) continue ;;
            O) block "curl -O writes to the current directory" ;;
            o) [ -n "$flags" ] && curl_output "$flags" ;;
          esac
          # o or another option that takes a value: the rest of the word or the next word is it.
          [ -z "$flags" ] && next=$c
          break
        done
        ;;
    esac
  done
}

x=$(grep_o "$scan" "curl[^|;&]*") || exit 2
while IFS= read -r inv; do
  check_curl "$inv"
done <<<"$x"

# gh api sends -f/-F fields as a POST body unless the endpoint is graphql or the method is GET.
x=$(grep_o "$scan" "gh${S}+api[^|;&]*") || exit 2
while IFS= read -r inv; do
  has "$inv" "${S}(-[fF]|--(raw-)?field)" || continue
  has "$inv" "^gh${S}+api${OPTS}graphql${E}" && continue
  has "$inv" "${S}(-X${S}*|--method(=|${S}+))GET${E}" -i && continue
  block "gh api with fields implies POST"
done <<<"$x"

x=$(grep_o "$scan" "(^|[;&|(])${S}*((sudo|env|command|exec|time|nohup|xargs|[A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*)${S}+)*jf(rog)?${S}+[^[:space:];&|)]+(${S}+[^[:space:];&|)-][^[:space:];&|)]*)?") || exit 2
x=$(sed_or_block "$x" "s/^[;&|(]?${S}*//") || exit 2
while IFS= read -r inv; do
  [ -z "$inv" ] && continue
  inv=${inv/jfrog /jf }
  case "$inv" in
    'jf audit'* | 'jf scan'* | 'jf curation-audit'* | 'jf docker scan'* | 'jf build-scan'* | 'jf --version'* | 'jf version'*) ;;
    *) block "jf command outside the read-only allowlist: $inv" ;;
  esac
done <<<"$x"

x=$(grep_o "$scan" "wizcli[^|;&]*") || exit 2
while IFS= read -r inv; do
  has "$inv" "^wizcli${OPTS}((dir|docker|iac)${S}+)?scan${E}" || continue
  has "$inv" "${S}--no-publish${E}" || block "wizcli scan without --no-publish"
done <<<"$x"

# gh api graphql: only a literal read query. Checked on the raw line, so a quoted or piped
# call counts too, and text that could hide a mutation (a file, substitution, base64) blocks.
# shellcheck disable=SC2016  # literal $( ${ and backticks are intended
if has "$oneline" "gh${S}.*api${S}.*graphql"; then
  has "$oneline" 'mutation' -i && block "graphql mutation"
  has "$oneline" 'query=@' && block "graphql query read from a file"
  has "$oneline" '\$\(|\$\{|`' && block "graphql with a shell substitution"
  has "$oneline" 'base64' -i && block "graphql with base64"
fi

# Redirects: > >> >| &> &>> >&. Only >&N or >&- may name a file descriptor.
# A <name> placeholder (pr=<n>) with nothing after its > is not a redirect.
x=$(sed_or_block "$scan" 's/\(\([^()]*\)\)/_/g; s/<[A-Za-z_][A-Za-z0-9_-]*>([[:space:];&|)]|$)/_\1/g') || exit 2
x=$(grep_o "$x" "(&>>?|>[>|&]?)${S}*[^[:space:]&|;<>()]*") || exit 2
while IFS= read -r redirect; do
  op=${redirect%%[!&>|]*}
  target=${redirect#"$op"}
  target=${target#"${target%%[![:space:]]*}"}
  target=${target//$Q/}
  [ -z "$target" ] && continue
  case "$op:$target" in
    '>&:'[0-9] | '>&:-' | *:/dev/null) continue ;;
  esac
  under_tmp "$target" || block "write redirect to $target"
done <<<"$x"

exit 0
