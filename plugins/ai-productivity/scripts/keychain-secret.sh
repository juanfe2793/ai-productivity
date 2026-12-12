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
# Exit codes: 0 found, 1 not found, 2 usage error, 3 Keychain access denied or locked.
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

valid_name() {
  printf '%s' "$1" | grep -Eq '^[A-Za-z0-9._-]+$'
}

valid_var() {
  printf '%s' "$1" | grep -Eq '^[A-Za-z_][A-Za-z0-9_]*$'
}

# Prints the secret for $1 on stdout. Exits non-zero (with a message on stderr) on failure.
read_secret() {
  name="$1"
  valid_name "$name" || die 2 "invalid name '$name' (use letters, digits, '.', '_' or '-')"

  if ! command -v security >/dev/null 2>&1; then
    # Not macOS: fall back to an env var with the same name.
    valid_var "$name" || die 1 "'$name' not found: no macOS Keychain here and the name is not a valid env var"
    eval "value=\${$name-}"
    [ -n "$value" ] || die 1 "'$name' not found: no macOS Keychain here and \$$name is not set"
    printf '%s\n' "$value"
    return 0
  fi

  service="${PREFIX}${name}"
  err_file="$(mktemp)" || die 3 "could not create a temp file"
  if [ -n "$ACCOUNT" ]; then
    value="$(security find-generic-password -s "$service" -a "$ACCOUNT" -w 2>"$err_file")"
  else
    value="$(security find-generic-password -s "$service" -w 2>"$err_file")"
  fi
  status=$?
  err="$(cat "$err_file")"
  rm -f "$err_file"

  if [ "$status" -eq 0 ]; then
    printf '%s\n' "$value"
    return 0
  fi
  case "$status:$err" in
    44:*|*"could not be found"*)
      die 1 "no Keychain item with service '$service'${ACCOUNT:+ and account '$ACCOUNT'}. Add it with: security add-generic-password -a \"\$USER\" -s '$service' -w" ;;
    *)
      die 3 "could not read '$service' from the Keychain (security exit $status). The Keychain may be locked or access was denied." ;;
  esac
}

list_names() {
  command -v security >/dev/null 2>&1 || die 1 "no macOS Keychain here (the 'security' command is missing)"
  # dump-keychain without -d prints attributes only, never secret data.
  security dump-keychain 2>/dev/null \
    | sed -n 's/^[[:space:]]*"svce"<blob>="\(.*\)"[[:space:]]*$/\1/p' \
    | while IFS= read -r svc; do
        case "$svc" in
          "$PREFIX"?*) printf '%s\n' "${svc#"$PREFIX"}" ;;
        esac
      done \
    | sort -u
}

run_with_secrets() {
  pairs=""
  while [ $# -gt 0 ] && [ "$1" != "--" ]; do
    pairs="$pairs $1"
    shift
  done
  [ "${1:-}" = "--" ] || die 2 "run: missing '--' before the command. Usage: $ME run [VAR=]NAME... -- CMD [ARGS...]"
  shift
  [ $# -gt 0 ] || die 2 "run: no command after '--'"
  [ -n "$pairs" ] || die 2 "run: name at least one secret before '--'"

  for pair in $pairs; do
    case "$pair" in
      *=*) var="${pair%%=*}"; name="${pair#*=}" ;;
      *)   var="$pair";       name="$pair" ;;
    esac
    valid_var "$var" || die 2 "run: '$var' is not a valid env var name"
    value="$(read_secret "$name")" || exit $?
    export "$var=$value"
  done
  unset value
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
