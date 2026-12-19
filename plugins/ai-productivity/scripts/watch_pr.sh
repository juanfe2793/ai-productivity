#!/usr/bin/env bash
# Watch a pull request for the Monitor tool: prints one line per change, nothing otherwise.
#
#   watch_pr.sh PR_NUMBER [OWNER/REPO]
#
# Lines: a "watching PR" baseline, then "check NAME: red|green", "threads: N unresolved (was M)",
# "mergeable: OLD -> NEW", "head: OLD -> NEW", "state: OPEN -> MERGED|CLOSED", one "error: ..."
# per run of failed gh calls, and "timeout: ...". Exits 0 on merge, close or timeout, 2 on bad usage.
#
# Read only: it runs `gh pr view` and a `gh api graphql` query, never a write.
# Counts unresolved threads among the first 100 review threads only (no pagination).
# Env: WATCH_PR_INTERVAL seconds between polls (default 30), WATCH_PR_TIMEOUT (default 3600).

usage() {
  echo "usage: watch_pr.sh PR_NUMBER [OWNER/REPO]" >&2
  exit 2
}

[ $# -ge 1 ] && [ $# -le 2 ] || usage
pr="$1"
repo="${2:-}"
[[ "$pr" =~ ^[0-9]+$ ]] || usage
[ -z "$repo" ] || [[ "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || usage
interval="${WATCH_PR_INTERVAL:-30}"
timeout="${WATCH_PR_TIMEOUT:-3600}"
[[ "$interval" =~ ^[0-9]+$ ]] || { echo "watch_pr.sh: WATCH_PR_INTERVAL must be whole seconds" >&2; exit 2; }
[[ "$timeout" =~ ^[0-9]+$ ]] || { echo "watch_pr.sh: WATCH_PR_TIMEOUT must be whole seconds" >&2; exit 2; }

tmp="$(mktemp -d "${TMPDIR:-/tmp}/watch_pr.XXXXXX")" || exit 1
trap 'rm -rf "$tmp"' EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

repo_args=()
[ -n "$repo" ] && repo_args=(-R "$repo")

# One "key<TAB>value" line per field; each check becomes green, red or pending.
# A check name loses its control characters (a newline would forge a line) and keeps 80 characters.
# shellcheck disable=SC2016 # a jq program, $ is not shell syntax here
VIEW_JQ='"state\t\(.state)", "mergeable\t\(.mergeable)", "head\t\(.headRefOid)", "url\t\(.url)",
  ((.statusCheckRollup // [])[] | "check:\((.name // .context // "") | gsub("[[:cntrl:]]"; "") | .[0:80])\t\(
    if .__typename == "StatusContext" then
      (if .state == "SUCCESS" then "green" elif (.state == "FAILURE" or .state == "ERROR") then "red" else "pending" end)
    elif .status != "COMPLETED" then "pending"
    elif (.conclusion == "SUCCESS" or .conclusion == "NEUTRAL" or .conclusion == "SKIPPED") then "green"
    else "red" end)")'
# shellcheck disable=SC2016 # GraphQL variables, not shell expansions
THREADS_QUERY='query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) { pullRequest(number: $number) {
    reviewThreads(first: 100) { nodes { isResolved } } } } }'
THREADS_JQ='[.data.repository.pullRequest.reviewThreads.nodes[] | select(.isResolved | not)] | length'

erroring=0
fail() {
  status=$1
  what=$2
  msg="$(head -n 1 "$tmp/err" | tr -d '\r')"
  [ -n "$msg" ] || msg="exit $status"
  [ "$erroring" -eq 1 ] || echo "error: $what failed: $msg"
  erroring=1
  return 1
}

# Writes the current snapshot to $tmp/cur. Returns 1 (after reporting) when a gh call fails.
poll() {
  gh pr view "$pr" "${repo_args[@]}" --json state,mergeable,headRefOid,url,statusCheckRollup \
    --jq "$VIEW_JQ" >"$tmp/cur" 2>"$tmp/err" || fail $? "gh pr view" || return 1
  if [ -n "$repo" ]; then
    slug="$repo"
  else
    url="$(awk -F '\t' '$1 == "url" { print $2 }' "$tmp/cur")"
    slug="${url#*://*/}"
    slug="${slug%/pull/*}"
  fi
  threads="$(gh api graphql -f owner="${slug%%/*}" -f name="${slug#*/}" -F number="$pr" \
    -f query="$THREADS_QUERY" --jq "$THREADS_JQ" 2>"$tmp/err")" || fail $? "gh api graphql" || return 1
  printf 'threads\t%s\n' "$threads" >>"$tmp/cur"
  erroring=0
}

baseline() {
  awk -F '\t' -v pr="$pr" '
    $1 == "state" { state = $2 } $1 == "mergeable" { merge = $2 } $1 == "head" { head = substr($2, 1, 7) }
    $1 == "threads" { threads = $2 } $1 ~ /^check:/ { n[$2]++ }
    END { printf "watching PR %s: %s, mergeable %s, head %s, checks %d green %d red %d pending, %d unresolved threads\n",
          pr, state, merge, head, n["green"], n["red"], n["pending"], threads }' "$tmp/cur"
}

# Prints one line per change from $tmp/prev to $tmp/cur. A check counts only once it is green or red.
changes() {
  awk -F '\t' '
    NR == FNR { prev[$1] = $2; next }
    $1 == "url" { next }
    $1 == "state" { if (prev[$1] != $2) state = "state: " prev[$1] " -> " $2; next }
    $1 ~ /^check:/ { if (($2 == "green" || $2 == "red") && prev[$1] != $2) print "check " substr($1, 7) ": " $2; next }
    $1 == "head" { if (prev[$1] != $2) print "head: " substr(prev[$1], 1, 7) " -> " substr($2, 1, 7); next }
    $1 == "threads" { if (prev[$1] != $2) print "threads: " $2 " unresolved (was " prev[$1] ")"; next }
    { if (prev[$1] != $2) print $1 ": " prev[$1] " -> " $2 }
    END { if (state != "") print state }' "$tmp/prev" "$tmp/cur"
}

start=$SECONDS
have_prev=0
while :; do
  if poll; then
    if [ "$have_prev" -eq 0 ]; then baseline; else changes; fi
    mv "$tmp/cur" "$tmp/prev"
    have_prev=1
    case "$(awk -F '\t' '$1 == "state" { print $2 }' "$tmp/prev")" in
      MERGED|CLOSED) exit 0 ;;
    esac
  fi
  elapsed=$((SECONDS - start))
  if [ "$elapsed" -ge "$timeout" ]; then
    echo "timeout: stopped watching PR $pr after ${timeout}s"
    exit 0
  fi
  remaining=$((timeout - elapsed))
  if [ "$remaining" -lt "$interval" ]; then sleep "$remaining"; else sleep "$interval"; fi
done
