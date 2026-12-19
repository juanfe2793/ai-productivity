#!/usr/bin/env bash
# Read a secret from the macOS Keychain without writing it anywhere but stdout.
#
#   keychain-secret.sh NAME                      print the secret (use inside $(...))
#   keychain-secret.sh get NAME                  same as above
#   keychain-secret.sh run [VAR=]NAME... -- CMD  run CMD with the secrets as env vars
#   keychain-secret.sh list                      list the stored NAMEs (never values)
#   keychain-secret.sh help
#
# Naming convention: NAME is stored as a generic password whose service is
# "${CLAUDE_KEYCHAIN_PREFIX}NAME" (default prefix "claude."), e.g. claude.GITHUB_TOKEN.
# Set CLAUDE_KEYCHAIN_ACCOUNT to match one account only (default: any account).
#
# Off macOS (no `security` command) it falls back to an env var called NAME, so the
# same call works in Linux and cloud sessions where the secret is already exported.
#
# An empty Keychain item exits 1 and a locked or denied Keychain exits 3; neither falls
# back to the env var.
#
# Exit codes: 0 found, 1 not found or empty, 2 usage error, 3 Keychain access denied or locked.
# Bash 3.2 compatible (the macOS system bash). Never enable `set -x` in this file.

set -o pipefail

PREFIX="${CLAUDE_KEYCHAIN_PREFIX-claude.}"
ACCOUNT="${CLAUDE_KEYCHAIN_ACCOUNT:-}"
ME="$(basename "$0")"

usage() {
  awk 'NR > 1 && /^#/ { sub(/^# ?/, ""); print; next } NR > 1 { exit }' "$0"
}

die() {
  echo "$ME: $2" >&2
  exit "$1"
}

err_file=""
cleanup() { [ -n "$err_file" ] && rm -f "$err_file"; }
trap cleanup EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

# Whole-string checks: [[ =~ ]] anchors to the full value, so a newline never slips through.
valid_name() {
  [[ "$1" =~ ^[A-Za-z0-9_][A-Za-z0-9._-]*$ ]]
}

# Checked before any lookup, so neither value can become a `security` option or break the
# add command printed on a miss.
check_settings() {
  [[ "$PREFIX" =~ ^([A-Za-z0-9._/][A-Za-z0-9._/-]*)?$ ]] \
    || die 2 "CLAUDE_KEYCHAIN_PREFIX is not valid (use letters, digits, '.', '_', '/', '-', not starting with '-')"
  [[ "$ACCOUNT" =~ ^([A-Za-z0-9._@][A-Za-z0-9._@-]*)?$ ]] \
    || die 2 "CLAUDE_KEYCHAIN_ACCOUNT is not valid (use letters, digits, '.', '_', '@', '-', not starting with '-')"
}

valid_var() {
  [[ "$1" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]
}

# Prints the secret for $1 on stdout. Exits non-zero (with a message on stderr) on failure.
read_secret() {
  name="$1"
  valid_name "$name" || die 2 "invalid name '$name' (use letters, digits, '.', '_' or '-', not starting with '.' or '-')"
  check_settings

  if ! command -v security >/dev/null 2>&1; then
    # Not macOS: fall back to an env var with the same name.
    valid_var "$name" || die 1 "'$name' not found: no macOS Keychain here and the name is not a valid env var"
    value="$(printenv "$name")" || value=""
    [ -n "$value" ] || die 1 "'$name' not found: no macOS Keychain here and \$$name is not set"
    printf '%s\n' "$value"
    return 0
  fi

  service="${PREFIX}${name}"
  err_file="$(mktemp "${TMPDIR:-/tmp}/keychain-secret.XXXXXX")" || die 3 "could not create a temp file"
  if [ -n "$ACCOUNT" ]; then
    value="$(security find-generic-password -s "$service" -a "$ACCOUNT" -w 2>"$err_file")"
  else
    value="$(security find-generic-password -s "$service" -w 2>"$err_file")"
  fi
  status=$?
  err="$(cat "$err_file")"
  rm -f "$err_file"
  err_file=""

  # The add/update hint names the account literally when one is set, else "$USER" for the user to expand.
  acct_arg="\"\$USER\""
  acct_desc=""
  if [ -n "$ACCOUNT" ]; then acct_arg="'$ACCOUNT'"; acct_desc=" and account '$ACCOUNT'"; fi

  if [ "$status" -eq 0 ]; then
    [ -n "$value" ] || die 1 "Keychain item with service '$service'$acct_desc is empty. Update it with: security add-generic-password -U -a $acct_arg -s '$service' -w"
    printf '%s\n' "$value"
    return 0
  fi
  case "$status:$err" in
    44:*|*"could not be found"*)
      die 1 "no Keychain item with service '$service'$acct_desc. Add it with: security add-generic-password -a $acct_arg -s '$service' -w" ;;
    *)
      die 3 "could not read '$service' from the Keychain (security exit $status). The Keychain may be locked or access was denied." ;;
  esac
}

list_names() {
  command -v security >/dev/null 2>&1 || die 1 "no macOS Keychain here (the 'security' command is missing)"
  check_settings
  # dump-keychain without -d prints attributes only, never secret data.
  dump="$(security dump-keychain 2>/dev/null)" \
    || die 3 "could not list the Keychain (security exit $?). It may be locked or access was denied."
  # One record per item (each starts with "keychain:"); keep its service only when the
  # account matches CLAUDE_KEYCHAIN_ACCOUNT, if set.
  printf '%s\n' "$dump" \
    | awk -v want="$ACCOUNT" '
        function flush() { if (svc != "" && (want == "" || acct == want)) print svc; svc = ""; acct = "" }
        /^keychain:/ { flush(); next }
        /^[[:space:]]*"acct"<blob>="/ { acct = $0; sub(/^[[:space:]]*"acct"<blob>="/, "", acct); sub(/"[[:space:]]*$/, "", acct); next }
        /^[[:space:]]*"svce"<blob>="/ { svc = $0; sub(/^[[:space:]]*"svce"<blob>="/, "", svc); sub(/"[[:space:]]*$/, "", svc); next }
        END { flush() }' \
    | while IFS= read -r svc; do
        case "$svc" in
          "$PREFIX"?*) printf '%s\n' "${svc#"$PREFIX"}" ;;
        esac
      done \
    | sort -u
}

run_with_secrets() {
  # Arrays keep argument boundaries and avoid globbing (bash 3.2 has indexed arrays).
  _ks_has_sep=0
  _ks_has_cmd=0
  for _ks_arg in "$@"; do
    [ "$_ks_has_sep" -eq 1 ] && _ks_has_cmd=1 && break
    [ "$_ks_arg" = "--" ] && _ks_has_sep=1
  done
  [ "$_ks_has_sep" -eq 1 ] || die 2 "run: missing '--' before the command. Usage: $ME run [VAR=]NAME... -- CMD [ARGS...]"
  [ "$_ks_has_cmd" -eq 1 ] || die 2 "run: no command after '--'"
  _ks_vars=()
  _ks_vals=()
  while [ $# -gt 0 ] && [ "$1" != "--" ]; do
    case "$1" in
      *=*) _ks_var="${1%%=*}"; _ks_name="${1#*=}" ;;
      *)   _ks_var="$1";       _ks_name="$1" ;;
    esac
    valid_var "$_ks_var" || die 2 "run: '$_ks_var' is not a valid env var name"
    case "$_ks_var" in _ks_*) die 2 "run: env var names starting with '_ks_' are reserved" ;; esac
    case "$_ks_var" in
      PATH|BASH_ENV|ENV|IFS|SHELLOPTS|PS4|LD_*|DYLD_*) die 2 "run: '$_ks_var' changes how the command runs, use another env var name" ;;
    esac
    _ks_val="$(read_secret "$_ks_name")" || exit $?
    _ks_vars[${#_ks_vars[@]}]="$_ks_var"
    _ks_vals[${#_ks_vals[@]}]="$_ks_val"
    shift
  done
  unset _ks_val
  shift
  [ ${#_ks_vars[@]} -gt 0 ] || die 2 "run: name at least one secret before '--'"

  # Export only after every lookup, so a destination like PREFIX can't change later lookups.
  _ks_i=0
  while [ "$_ks_i" -lt ${#_ks_vars[@]} ]; do
    export "${_ks_vars[$_ks_i]}=${_ks_vals[$_ks_i]}"
    _ks_i=$((_ks_i + 1))
  done
  unset _ks_vals
  exec "$@"
}

case "${1:-}" in
  "") usage >&2; exit 2 ;;
  -h|--help|help) usage ;;
  get)  [ $# -eq 2 ] || die 2 "usage: $ME get NAME"; read_secret "$2" ;;
  list) [ $# -eq 1 ] || die 2 "usage: $ME list"; list_names ;;
  run)  shift; run_with_secrets "$@" ;;
  -*)   die 2 "unknown option '$1'. Run '$ME help'." ;;
  *)    [ $# -eq 1 ] || die 2 "usage: $ME NAME"; read_secret "$1" ;;
esac
