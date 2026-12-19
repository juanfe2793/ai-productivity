import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / "plugins" / "ai-productivity" / "scripts" / "preflight.sh"
BASE_TOOLS = ("mktemp", "rm", "cat", "env")


def fake(bin_dir, name, code):
    """A fake CLI that records its arguments and exits with code."""
    path = bin_dir / name
    path.write_text(f'#!/bin/sh\necho "$*" >> "{bin_dir}/{name}.calls"\nexit {code}\n')
    path.chmod(0o755)


@pytest.fixture
def home(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in BASE_TOOLS:
        (bin_dir / tool).symlink_to(shutil.which(tool))
    return tmp_path


def run_preflight(home, **env_extra):
    env = {"PATH": str(home / "bin"), "HOME": str(home), **env_extra}
    return subprocess.run([shutil.which("bash"), str(HOOK)], capture_output=True, text=True, env=env)


def test_preflight_quiet_without_gh_or_aws(home):
    r = run_preflight(home)
    assert r.returncode == 0, r.stderr
    assert r.stdout == ""


def test_preflight_warns_when_gh_has_no_login(home):
    fake(home / "bin", "gh", 1)
    r = run_preflight(home)
    assert r.returncode == 0
    assert "WARN: gh has no saved login for github.com" in r.stdout


def test_preflight_quiet_when_gh_login_is_valid(home):
    fake(home / "bin", "gh", 0)
    assert run_preflight(home).stdout == ""


def test_preflight_warns_on_invalid_github_token(home):
    fake(home / "bin", "gh", 1)
    r = run_preflight(home, GITHUB_TOKEN="bad")
    assert "WARN: GITHUB_TOKEN is set but invalid" in r.stdout
    assert "bad" not in r.stdout


def test_preflight_skips_aws_without_profile_or_config(home):
    fake(home / "bin", "aws", 1)
    r = run_preflight(home)
    assert r.stdout == ""
    assert not (home / "bin" / "aws.calls").exists()


@pytest.mark.parametrize("setup", ["profile", "config_dir"])
def test_preflight_warns_on_expired_aws(home, setup):
    fake(home / "bin", "aws", 255)
    env = {}
    if setup == "profile":
        env["AWS_PROFILE"] = "dev"
    else:
        (home / ".aws").mkdir()
    r = run_preflight(home, **env)
    assert r.returncode == 0
    assert "WARN: AWS credentials invalid or SSO expired" in r.stdout
