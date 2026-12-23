import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "plugins" / "ai-productivity" / "vendor" / "security-audit-skill"
BUILDER = VENDOR / "diff-review" / "build-packet.cjs"
OUR_FILES = {"SHA256SUMS", "UPSTREAM.md"}
NOTHING_TO_REVIEW = 10


@pytest.fixture
def needs_node():
    if shutil.which("node") is None:
        if os.environ.get("CI"):
            pytest.fail("build-packet.cjs needs node, and CI must have it")
        pytest.skip("build-packet.cjs needs node")


class Repo:
    def __init__(self, tmp_path):
        self.dir = tmp_path / "repo"
        self.packet_path = tmp_path / "packet.md"
        self.meta_path = tmp_path / "meta.json"
        home = tmp_path / "home"
        home.mkdir()
        self.dir.mkdir()
        self.env = {
            "PATH": os.environ["PATH"], "HOME": str(home), "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com",
        }
        self.git("init", "-q", "-b", "main")
        self.write("app.py", "print('old')\n")
        self.write("README.md", "old\n")
        self.write("agents/a.md", "old\n")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "base")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.dir, env=self.env, check=True, capture_output=True)

    def write(self, name, text):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def build(self, *extra):
        return subprocess.run(
            ["node", str(BUILDER), "--base", "main", "--head", "WORKTREE",
             "--out", str(self.packet_path), "--meta", str(self.meta_path), *extra],
            cwd=self.dir, env=self.env, capture_output=True, text=True,
        )

    @property
    def packet(self):
        return self.packet_path.read_text()

    @property
    def meta(self):
        return json.loads(self.meta_path.read_text())


@pytest.fixture
def repo(needs_node, tmp_path):
    return Repo(tmp_path)


def test_packet_holds_uncommitted_and_untracked_changes(repo):
    repo.write("app.py", "print('tracked-change')\n")
    repo.write("new.py", "print('untracked-change')\n")
    r = repo.build()
    assert r.returncode == 0, r.stderr
    assert "tracked-change" in repo.packet
    assert "untracked-change" in repo.packet
    assert repo.meta["coverage"]["complete"] is True


# The builder treats agent files as documentation; security-reviewer has to read them itself.
@pytest.mark.parametrize("path", ["README.md", "agents/a.md"])
def test_markdown_only_change_has_nothing_to_review(repo, path):
    repo.write(path, "new\n")
    r = repo.build()
    assert r.returncode == NOTHING_TO_REVIEW, r.stderr
    assert not repo.packet_path.exists()


def test_agent_file_diff_is_left_out_while_coverage_is_complete(repo):
    repo.write("app.py", "print('new')\n")
    repo.write("agents/a.md", "agent-change\n")
    r = repo.build()
    assert r.returncode == 0, r.stderr
    row = next(line for line in repo.packet.splitlines() if line.startswith("- agents/a.md "))
    assert "not shown (doc)" in row
    assert "agent-change" not in repo.packet
    entry = next(f for f in repo.meta["files"] if f["path"] == "agents/a.md")
    assert (entry["role"], entry["included"]) == ("low", "no")
    assert repo.meta["coverage"]["complete"] is True


def test_change_over_the_diff_budget_is_reported_as_incomplete(repo):
    repo.write("app.py", "".join(f"print('line {i}')\n" for i in range(500)))
    r = repo.build("--max-diff-bytes", "3000")
    assert r.returncode == 0, r.stderr
    assert repo.meta["coverage"]["complete"] is False
    assert repo.meta["coverage"]["missing_lines"] > 0


def test_vendored_files_match_sha256sums():
    listed = {}
    for line in (VENDOR / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ", 1)
        listed[name.removeprefix("./")] = digest
    actual = {
        p.relative_to(VENDOR).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in VENDOR.rglob("*") if not p.is_dir()
    }
    assert OUR_FILES <= actual.keys()
    assert listed == {name: digest for name, digest in actual.items() if name not in OUR_FILES}


def _edit(vendor):
    with (vendor / "diff-review" / "gate.cjs").open("a") as f:
        f.write("// edited\n")


def _remove(vendor):
    (vendor / "LICENSE").unlink()


def _add(vendor):
    (vendor / "diff-review" / "extra file.cjs").write_text("")


def _lint_vendor(vendor):
    return subprocess.run(
        ["make", "-s", "lint-vendor", f"VENDOR_DIR={vendor}"], cwd=ROOT, capture_output=True, text=True,
    )


def test_lint_vendor_is_quiet_on_an_unmodified_copy(tmp_path):
    vendor = shutil.copytree(VENDOR, tmp_path / "vendor")
    r = _lint_vendor(vendor)
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")


@pytest.mark.parametrize("change, name", [(_edit, "gate.cjs"), (_remove, "LICENSE"), (_add, "extra file.cjs")])
def test_lint_vendor_fails_on_a_changed_copy(tmp_path, change, name):
    vendor = shutil.copytree(VENDOR, tmp_path / "vendor")
    change(vendor)
    r = _lint_vendor(vendor)
    assert r.returncode != 0
    assert name in r.stdout


# File names come from the change under review, so a name such as --report-path=x must stay an operand.
@pytest.mark.parametrize("scanner", ["gitleaks", "semgrep"])
def test_documented_scan_commands_never_read_a_file_name_as_an_option(tmp_path, scanner):
    agent = (ROOT / "plugins" / "ai-productivity" / "agents" / "security-reviewer.md").read_text()
    commands = re.findall(rf"^- `(.*xargs.*{scanner} .*?)`", agent, re.M)
    assert len(commands) == 1
    repo = Repo(tmp_path)
    name = "--report-path=victim.json"
    repo.write(name, "x\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "args"
    stub = bin_dir / scanner
    stub.write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" >> "{log}"\n')
    stub.chmod(0o755)
    env = {**repo.env, "PATH": f"{bin_dir}:{repo.env['PATH']}"}
    subprocess.run(["bash", "-c", commands[0].replace("<base>", "main")], cwd=repo.dir, env=env, check=True)
    args = log.read_text().splitlines()
    assert "--" in args[: args.index(name)]
