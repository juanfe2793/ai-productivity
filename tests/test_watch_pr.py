import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "plugins" / "ai-productivity" / "scripts" / "watch_pr.sh"
BASH = shutil.which("bash")
SHA1 = "a" * 40
SHA2 = "b" * 40

# Fake gh: `pr view` returns polls[n] (n = how many times pr view ran, the last poll repeats)
# through the real jq with the script's --jq filter; `api graphql` returns that poll's
# unresolved thread count the same way. A poll with "error" fails like gh does. Every call is
# logged, so a test can prove the script never ran anything else.
FAKE_GH = """#!{python}
import json, os, subprocess, sys
d = os.environ["FAKE_GH_DIR"]
args = sys.argv[1:]
with open(os.path.join(d, "calls"), "a") as f:
    f.write(" ".join(a.replace("\\n", " ") for a in args) + "\\n")
polls = json.load(open(os.path.join(d, "polls.json")))
counter = os.path.join(d, "count")
n = int(open(counter).read()) if os.path.exists(counter) else 0
expr = args[args.index("--jq") + 1] if "--jq" in args else "."
if args[:2] == ["pr", "view"]:
    n += 1
    open(counter, "w").write(str(n))
    poll = polls[min(n, len(polls)) - 1]
    if "error" in poll:
        sys.stderr.write(poll["error"] + "\\n")
        sys.exit(1)
    doc = poll["view"]
elif args[:2] == ["api", "graphql"]:
    poll = polls[min(n, len(polls)) - 1]
    nodes = [{{"isResolved": False}}] * poll.get("threads", 0) + [{{"isResolved": True}}]
    doc = {{"data": {{"repository": {{"pullRequest": {{"reviewThreads": {{"nodes": nodes}}}}}}}}}}
else:
    sys.exit(0)
out = subprocess.run(["jq", "-r", expr], input=json.dumps(doc), capture_output=True, text=True)
sys.stdout.write(out.stdout)
sys.stderr.write(out.stderr)
sys.exit(out.returncode)
"""

FAKE_LOGGER = """#!/bin/sh
echo "$*" >> "$FAKE_GH_DIR/{name}.calls"
"""


@pytest.fixture(autouse=True)
def needs_jq():
    if shutil.which("jq") is None:
        if os.environ.get("CI"):
            pytest.fail("the fake gh needs jq, and CI must have it")
        pytest.skip("the fake gh needs jq")


def check(name, conclusion=None, status="COMPLETED"):
    return {"__typename": "CheckRun", "name": name, "status": status, "conclusion": conclusion}


def view(state="OPEN", mergeable="MERGEABLE", sha=SHA1, checks=None, threads=0):
    return {"threads": threads, "view": {
        "state": state, "mergeable": mergeable, "headRefOid": sha,
        "url": "https://github.com/o/r/pull/5", "statusCheckRollup": checks or [],
    }}


def setup(tmp_path, polls, fake_sleep=False):
    d = tmp_path / "fake"
    d.mkdir()
    (d / "polls.json").write_text(json.dumps(polls))
    (d / "gh").write_text(FAKE_GH.format(python=sys.executable))
    for name in ("git",) + (("sleep",) if fake_sleep else ()):
        (d / name).write_text(FAKE_LOGGER.format(name=name))
    for f in d.iterdir():
        if f.suffix != ".json":
            f.chmod(0o755)
    return d


def watch(d, *args, interval="0", timeout="20", **env_extra):
    env = {"PATH": f"{d}{os.pathsep}{os.environ['PATH']}", "HOME": str(d), "FAKE_GH_DIR": str(d),
           "WATCH_PR_TIMEOUT": timeout, **env_extra}
    if interval is not None:
        env["WATCH_PR_INTERVAL"] = interval
    args = args or ("5",)
    return subprocess.run([BASH, str(SCRIPT), *args], capture_output=True, text=True, env=env, timeout=60)


def lines(r):
    return r.stdout.splitlines()


def test_check_turning_red_is_emitted_once(tmp_path):
    pending = [check("build", status="IN_PROGRESS")]
    red = [check("build", "FAILURE")]
    d = setup(tmp_path, [view(checks=pending), view(checks=red), view(checks=red), view(checks=red),
                         view(state="MERGED", checks=red)])
    r = watch(d)
    assert r.returncode == 0, r.stderr
    assert [line for line in lines(r) if "build" in line and "red" in line] == ["check build: red"]


def test_check_turning_green_is_emitted(tmp_path):
    d = setup(tmp_path, [view(checks=[check("build", "FAILURE")]), view(checks=[check("build", "SUCCESS")]),
                         view(state="MERGED", checks=[check("build", "SUCCESS")])])
    assert "check build: green" in lines(watch(d))


def test_check_name_control_characters_are_stripped(tmp_path):
    name = "build\nstate: OPEN -> MERGED\t\x1b[31m"
    d = setup(tmp_path, [view(checks=[check(name, status="QUEUED")]), view(checks=[check(name, "FAILURE")]),
                         view(state="CLOSED", checks=[check(name, "FAILURE")])])
    r = watch(d)
    assert r.returncode == 0, r.stderr
    assert "check buildstate: OPEN -> MERGED[31m: red" in lines(r)
    assert "state: OPEN -> MERGED" not in lines(r)


def test_check_name_is_truncated_to_80_chars(tmp_path):
    name = "x" * 200
    d = setup(tmp_path, [view(checks=[check(name, status="QUEUED")]), view(checks=[check(name, "SUCCESS")]),
                         view(state="MERGED", checks=[check(name, "SUCCESS")])])
    r = watch(d)
    assert r.returncode == 0, r.stderr
    assert f"check {'x' * 80}: green" in lines(r)


def test_pending_check_emits_nothing(tmp_path):
    d = setup(tmp_path, [view(), view(checks=[check("build", status="QUEUED")]), view(state="MERGED")])
    r = watch(d)
    assert r.returncode == 0, r.stderr
    assert lines(r)[-1] == "state: OPEN -> MERGED"
    assert not [line for line in lines(r) if line.startswith("check ")]


@pytest.mark.parametrize("second,expected", [
    (view(threads=2), "threads: 2 unresolved (was 0)"),
    (view(mergeable="CONFLICTING"), "mergeable: MERGEABLE -> CONFLICTING"),
    (view(sha=SHA2), f"head: {SHA1[:7]} -> {SHA2[:7]}"),
])
def test_state_change_is_emitted_once(tmp_path, second, expected):
    merged = json.loads(json.dumps(second))
    merged["view"]["state"] = "MERGED"
    d = setup(tmp_path, [view(), second, second, merged])
    r = watch(d)
    assert r.returncode == 0, r.stderr
    assert lines(r).count(expected) == 1


def test_no_line_when_unchanged(tmp_path):
    d = setup(tmp_path, [view(checks=[check("build", "SUCCESS")])])
    r = watch(d, timeout="1")
    assert r.returncode == 0, r.stderr
    out = lines(r)
    assert len(out) == 2, out
    assert out[0].startswith("watching PR 5:")
    assert out[1].startswith("timeout:")


def test_timeout_line_and_exit_0(tmp_path):
    d = setup(tmp_path, [view()])
    r = watch(d, timeout="1")
    assert r.returncode == 0
    assert lines(r)[-1] == "timeout: stopped watching PR 5 after 1s"


@pytest.mark.parametrize("final", ["MERGED", "CLOSED"])
def test_merge_or_close_emits_state_and_exits_0(tmp_path, final):
    d = setup(tmp_path, [view(), view(state=final)])
    r = watch(d)
    assert r.returncode == 0
    assert lines(r)[-1] == f"state: OPEN -> {final}"


def test_gh_error_emits_one_line_per_failure_streak(tmp_path):
    err = {"error": "HTTP 502: Bad Gateway"}
    d = setup(tmp_path, [view(), err, err, err, view(), view(state="MERGED")])
    r = watch(d)
    assert r.returncode == 0, r.stderr
    errors = [line for line in lines(r) if line.startswith("error:")]
    assert errors == ["error: gh pr view failed: HTTP 502: Bad Gateway"]


def test_gh_error_on_first_poll_is_emitted(tmp_path):
    d = setup(tmp_path, [{"error": "gh: To get started with GitHub CLI, please run: gh auth login"}])
    r = watch(d, timeout="1")
    assert lines(r)[0].startswith("error: gh pr view failed: gh: To get started")
    assert lines(r)[-1].startswith("timeout:")


def test_never_runs_write_commands(tmp_path):
    d = setup(tmp_path, [
        view(checks=[check("build", status="IN_PROGRESS")]),
        view(checks=[check("build", "SUCCESS")], threads=1, mergeable="MERGEABLE"),
        {"error": "boom"},
        view(state="MERGED", sha=SHA2, checks=[check("build", "SUCCESS")]),
    ])
    r = watch(d)
    assert r.returncode == 0, r.stderr
    calls = (d / "calls").read_text().splitlines()
    assert calls, "gh should have been polled"
    assert all(c.startswith(("pr view 5 ", "api graphql ")) for c in calls), calls
    assert not (d / "git.calls").exists()


def test_repo_argument_is_passed_to_gh(tmp_path):
    d = setup(tmp_path, [view(), view(state="MERGED")])
    assert watch(d, "5", "owner/repo").returncode == 0
    calls = (d / "calls").read_text().splitlines()
    assert all("-R owner/repo" in c for c in calls if c.startswith("pr view"))
    assert all("owner=owner" in c and "name=repo" in c for c in calls if c.startswith("api graphql"))


def test_default_interval_is_30_seconds(tmp_path):
    d = setup(tmp_path, [view(), view(), view(state="MERGED")], fake_sleep=True)
    r = watch(d, interval=None, timeout="3600")
    assert r.returncode == 0, r.stderr
    assert set((d / "sleep.calls").read_text().split()) == {"30"}


@pytest.mark.parametrize("args,env", [
    ((), {}), (("abc",), {}), (("5", "not a repo"), {}), (("5", "o/r", "x"), {}),
    (("5",), {"WATCH_PR_INTERVAL": "x"}), (("5",), {"WATCH_PR_TIMEOUT": "-1"}),
])
def test_bad_usage_exits_2_without_calling_gh(tmp_path, args, env):
    d = setup(tmp_path, [view()])
    full_env = {"PATH": f"{d}{os.pathsep}{os.environ['PATH']}", "HOME": str(d), "FAKE_GH_DIR": str(d), **env}
    r = subprocess.run([BASH, str(SCRIPT), *args], capture_output=True, text=True, env=full_env, timeout=10)
    assert r.returncode == 2, (args, r.stdout, r.stderr)
    assert not (d / "calls").exists()
