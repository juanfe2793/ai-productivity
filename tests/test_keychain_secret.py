import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "plugins" / "ai-productivity" / "scripts" / "keychain-secret.sh"
BASH = shutil.which("bash")
SECRET = "s3cr3t-Value-42"

# Fake `security`: items/<service>/<account> holds a password. A `locked` file makes every call
# fail like a locked Keychain, and each call's arguments are appended to calls. Without -a the
# first account of the service matches, as `security` does.
MOCK_SECURITY = """#!/bin/sh
dir="$MOCK_KEYCHAIN"
echo "$*" >> "$dir/calls"
if [ -e "$dir/locked" ]; then
  echo "security: SecKeychainSearchCopyNext: User interaction is not allowed." >&2
  exit 36
fi
case "$1" in
  find-generic-password)
    shift
    while [ $# -gt 0 ]; do
      case "$1" in -s) service="$2"; shift ;; -a) account="$2"; shift ;; esac
      shift
    done
    if [ -e "$dir/slow" ]; then touch "$dir/started"; sleep 5; fi
    if [ -n "$account" ]; then item="$dir/items/$service/$account"
    else item="$(ls -d "$dir/items/$service"/* 2>/dev/null | head -n 1)"; fi
    if [ -n "$item" ] && [ -f "$item" ]; then cat "$item"; exit 0; fi
    echo "security: SecKeychainSearchCopyNext: The specified item could not be found in the keychain." >&2
    exit 44 ;;
  dump-keychain)
    cat "$dir/dump" ;;
esac
"""

DUMP = """keychain: "/k/login.keychain-db"
class: "genp"
attributes:
    "acct"<blob>="me"
    "svce"<blob>="claude.GITHUB_TOKEN"
keychain: "/k/login.keychain-db"
class: "genp"
attributes:
    "acct"<blob>="other"
    "svce"<blob>="claude.OPENAI_API_KEY"
keychain: "/k/login.keychain-db"
class: "genp"
attributes:
    "acct"<blob>="me"
    "svce"<blob>="work.WORK_TOKEN"
"""

# Everything the script uses except `security`, so a PATH of only these is "not macOS".
TOOLS = ("basename", "mktemp", "cat", "rm", "printenv", "awk", "sort", "sh", "printf", "env",
         "test", "touch", "sleep", "ls", "head")


def add_item(keychain, name, value, account="me", prefix="claude."):
    path = keychain / "items" / f"{prefix}{name}" / account
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value)


@pytest.fixture
def keychain(tmp_path):
    root = tmp_path / "keychain"
    root.mkdir()
    add_item(root, "GITHUB_TOKEN", SECRET + "\n")
    add_item(root, "OPENAI_API_KEY", "openai-" + SECRET + "\n", account="other")
    (root / "dump").write_text(DUMP)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in TOOLS:
        (bin_dir / tool).symlink_to(shutil.which(tool))
    (bin_dir / "security").write_text(MOCK_SECURITY)
    (bin_dir / "security").chmod(0o755)
    return root


def run(keychain, *args, env_extra=None, security=True):
    bin_dir = keychain.parent / "bin"
    if not security:
        (bin_dir / "security").unlink(missing_ok=True)
    env = {"PATH": str(bin_dir), "HOME": str(keychain.parent), "MOCK_KEYCHAIN": str(keychain), "USER": "me"}
    env.update(env_extra or {})
    return subprocess.run([BASH, str(SCRIPT), *args], capture_output=True, text=True, env=env)


def calls(keychain):
    path = keychain / "calls"
    return path.read_text().splitlines() if path.exists() else []


@pytest.mark.parametrize("args", [("GITHUB_TOKEN",), ("get", "GITHUB_TOKEN")])
def test_get_reads_claude_prefixed_service(keychain, args):
    r = run(keychain, *args)
    assert r.returncode == 0, r.stderr
    assert r.stdout == SECRET + "\n"
    assert calls(keychain) == ["find-generic-password -s claude.GITHUB_TOKEN -w"]


def test_name_with_dot_reads_keychain(keychain):
    add_item(keychain, "team.TOKEN", "team\n")
    r = run(keychain, "team.TOKEN")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "team\n"


def test_prefix_override(keychain):
    add_item(keychain, "GITHUB_TOKEN", "work\n", prefix="work.")
    r = run(keychain, "GITHUB_TOKEN", env_extra={"CLAUDE_KEYCHAIN_PREFIX": "work."})
    assert r.stdout == "work\n"
    assert calls(keychain) == ["find-generic-password -s work.GITHUB_TOKEN -w"]


def test_account_filter(keychain):
    r = run(keychain, "GITHUB_TOKEN", env_extra={"CLAUDE_KEYCHAIN_ACCOUNT": "me"})
    assert r.stdout == SECRET + "\n"
    assert calls(keychain) == ["find-generic-password -s claude.GITHUB_TOKEN -a me -w"]


@pytest.mark.parametrize("prefix", ["a'b", "a;b", "a b", "a\nb", "-svc", "x$y"])
def test_bad_prefix_exits_2(keychain, prefix):
    r = run(keychain, "GITHUB_TOKEN", env_extra={"CLAUDE_KEYCHAIN_PREFIX": prefix})
    assert r.returncode == 2, r.stderr
    assert r.stdout == ""
    assert calls(keychain) == []
    assert "CLAUDE_KEYCHAIN_PREFIX" in r.stderr


@pytest.mark.parametrize("account", ["a'b", "a;b", "a\nb", "-x", "x$y"])
def test_bad_account_exits_2(keychain, account):
    r = run(keychain, "GITHUB_TOKEN", env_extra={"CLAUDE_KEYCHAIN_ACCOUNT": account})
    assert r.returncode == 2, r.stderr
    assert calls(keychain) == []
    assert "CLAUDE_KEYCHAIN_ACCOUNT" in r.stderr


def test_missing_item_exits_1_with_add_command(keychain):
    r = run(keychain, "MISSING")
    assert r.returncode == 1
    assert r.stdout == ""
    assert "security add-generic-password -a \"$USER\" -s 'claude.MISSING' -w" in r.stderr


def test_missing_item_with_account_names_the_account(keychain):
    r = run(keychain, "MISSING", env_extra={"CLAUDE_KEYCHAIN_ACCOUNT": "me"})
    assert r.returncode == 1
    assert "and account 'me'" in r.stderr
    assert "security add-generic-password -a 'me' -s 'claude.MISSING' -w" in r.stderr


def test_empty_keychain_value_exits_1_without_printing(keychain):
    add_item(keychain, "EMPTY", "")
    r = run(keychain, "EMPTY")
    assert r.returncode == 1
    assert r.stdout == ""
    assert "empty" in r.stderr


def test_run_with_empty_keychain_value_exits_1(keychain, tmp_path):
    add_item(keychain, "EMPTY", "")
    marker = tmp_path / "ran"
    r = run(keychain, "run", "EMPTY", "--", "sh", "-c", f"echo > {marker}")
    assert r.returncode == 1
    assert not marker.exists()


@pytest.mark.parametrize("args", [("GITHUB_TOKEN",), ("list",), ("run", "GITHUB_TOKEN", "--", "true")])
def test_locked_keychain_exits_3(keychain, args):
    (keychain / "locked").write_text("")
    r = run(keychain, *args)
    assert r.returncode == 3, r.stderr
    assert "locked" in r.stderr


def test_locked_keychain_does_not_fall_back_to_env(keychain):
    (keychain / "locked").write_text("")
    r = run(keychain, "GITHUB_TOKEN", env_extra={"GITHUB_TOKEN": "from-env"})
    assert r.returncode == 3
    assert r.stdout == ""


def test_env_var_not_used_when_security_exists(keychain):
    r = run(keychain, "NEW_TOKEN", env_extra={"NEW_TOKEN": "from-env"})
    assert r.returncode == 1
    assert r.stdout == ""
    assert "from-env" not in r.stderr


@pytest.mark.parametrize("args", [
    ("bad name",), ("x\ny",), ("",), ("get",), ("get", "A", "B"), ("A", "B"),
    ("get", "-GITHUB_TOKEN"), ("get", "-a"), (".x",), ("run", "T=-GITHUB_TOKEN", "--", "true"),
    ("list", "x"), ("-x",), (), ("run", "GITHUB_TOKEN"), ("run", "GITHUB_TOKEN", "--"),
    ("run", "--", "true"), ("run", "1BAD=GITHUB_TOKEN", "--", "true"), ("run", "_ks_x=GITHUB_TOKEN", "--", "true"),
])
def test_bad_name_or_usage_exits_2_before_any_lookup(keychain, args):
    r = run(keychain, *args)
    assert r.returncode == 2, (args, r.stderr)
    assert calls(keychain) == []


def test_env_fallback_without_security(keychain):
    r = run(keychain, "GITHUB_TOKEN", env_extra={"GITHUB_TOKEN": "from-env"}, security=False)
    assert r.returncode == 0, r.stderr
    assert r.stdout == "from-env\n"


@pytest.mark.parametrize("name", ["GITHUB_TOKEN", "team.TOKEN", "my-token"])
def test_env_fallback_missing_exits_1(keychain, name):
    r = run(keychain, name, env_extra={"team.TOKEN": "x", "my-token": "x"}, security=False)
    assert r.returncode == 1
    assert r.stdout == ""


def test_env_fallback_empty_value_exits_1(keychain):
    r = run(keychain, "GITHUB_TOKEN", env_extra={"GITHUB_TOKEN": ""}, security=False)
    assert r.returncode == 1
    assert r.stdout == ""


def test_env_fallback_run(keychain):
    r = run(keychain, "run", "GH_TOKEN=GITHUB_TOKEN", "--", "sh", "-c", 'printf %s "${#GH_TOKEN}"',
            env_extra={"GITHUB_TOKEN": "from-env"}, security=False)
    assert r.stdout == str(len("from-env"))


def test_run_exports_secret_to_command(keychain):
    r = run(keychain, "run", "GH_TOKEN=GITHUB_TOKEN", "OPENAI_API_KEY", "--",
            "sh", "-c", 'printf "%s %s" "${#GH_TOKEN}" "${#OPENAI_API_KEY}"')
    assert r.returncode == 0, r.stderr
    assert r.stdout == f"{len(SECRET)} {len('openai-' + SECRET)}"


def test_run_stops_before_command_when_a_lookup_fails(keychain, tmp_path):
    marker = tmp_path / "ran"
    r = run(keychain, "run", "GITHUB_TOKEN", "MISSING", "--", "sh", "-c", f"echo > {marker}")
    assert r.returncode == 1
    assert not marker.exists()
    assert SECRET not in r.stdout + r.stderr


@pytest.mark.parametrize("var", ["PATH", "BASH_ENV", "ENV", "IFS", "SHELLOPTS", "PS4",
                                 "LD_PRELOAD", "LD_LIBRARY_PATH", "DYLD_INSERT_LIBRARIES"])
def test_run_rejects_dangerous_env_var(keychain, var):
    r = run(keychain, "run", f"{var}=GITHUB_TOKEN", "--", "true")
    assert r.returncode == 2, r.stderr
    assert calls(keychain) == []


def test_list_prints_names_under_the_prefix(keychain):
    r = run(keychain, "list")
    assert r.returncode == 0, r.stderr
    assert r.stdout == "GITHUB_TOKEN\nOPENAI_API_KEY\n"
    assert calls(keychain) == ["dump-keychain"]


def test_list_honours_prefix_and_account(keychain):
    assert run(keychain, "list", env_extra={"CLAUDE_KEYCHAIN_PREFIX": "work."}).stdout == "WORK_TOKEN\n"
    assert run(keychain, "list", env_extra={"CLAUDE_KEYCHAIN_ACCOUNT": "other"}).stdout == "OPENAI_API_KEY\n"


@pytest.mark.parametrize("args,code", [
    (("GITHUB_TOKEN",), 0), (("get", "GITHUB_TOKEN"), 0), (("list",), 0), (("MISSING",), 1),
    (("run", "GITHUB_TOKEN", "--", "sh", "-c", "exit 7"), 7),
    (("run", "GITHUB_TOKEN", "1BAD=OPENAI_API_KEY", "--", "true"), 2),
    (("run", "GITHUB_TOKEN", "--", "sh", "-c", "set -x; true"), 0),
])
def test_secret_never_in_stderr(keychain, args, code):
    r = run(keychain, *args)
    assert r.returncode == code, r.stderr
    assert SECRET not in r.stderr


def test_help_prints_usage(keychain):
    r = run(keychain, "help")
    assert r.returncode == 0
    assert "claude." in r.stdout


def test_temp_file_removed_when_killed(keychain, tmp_path):
    tmp = tmp_path / "tmp"
    tmp.mkdir()
    (keychain / "slow").write_text("")
    bin_dir = keychain.parent / "bin"
    env = {"PATH": str(bin_dir), "HOME": str(tmp_path), "MOCK_KEYCHAIN": str(keychain), "TMPDIR": str(tmp)}
    proc = subprocess.Popen([BASH, str(SCRIPT), "GITHUB_TOKEN"], env=env, start_new_session=True,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    deadline = time.time() + 5
    while not (keychain / "started").exists() and time.time() < deadline:
        time.sleep(0.05)
    assert list(tmp.iterdir()), "mktemp file should exist while security runs"
    os.killpg(proc.pid, signal.SIGTERM)
    proc.communicate(timeout=10)
    assert list(tmp.iterdir()) == []
