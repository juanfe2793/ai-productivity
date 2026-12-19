import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
LINT = ROOT / "scripts" / "lint_agents.py"

HOOK = """#!/usr/bin/env bash
read_only_agent() {
  case "$1" in
    qa|reviewer) ;;
    *:qa|*:reviewer) ;;
    *) return 1 ;;
  esac
}
"""

GOOD = {
    "qa": "---\nname: qa\ndescription: Read-only verifier. Use before declaring work done to check it.\n"
          "model: sonnet\ntools: Read, Grep, Bash\n---\nBody.\n",
    "coder": "---\nname: coder\ndescription: Implementer. Use to implement one scoped change with tests.\n"
             "model: opus\ntools: Read, Edit, Write, Bash\n---\nBody.\n",
}


def make_root(tmp_path, agents=None, hook=HOOK):
    plugin = tmp_path / "plugins" / "ai-productivity"
    (plugin / "agents").mkdir(parents=True)
    (plugin / "scripts").mkdir()
    (plugin / "scripts" / "readonly-bash.sh").write_text(hook)
    for name, text in {**GOOD, **(agents or {})}.items():
        (plugin / "agents" / f"{name}.md").write_text(text)
    return tmp_path


def run_lint(root):
    return subprocess.run([sys.executable, str(LINT), "--root", str(root)], capture_output=True, text=True)


def test_lint_passes_on_good_fixture(tmp_path):
    r = run_lint(make_root(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr


def test_lint_passes_on_this_repo():
    r = run_lint(ROOT)
    assert r.returncode == 0, r.stdout + r.stderr


BROKEN = [
    ("no frontmatter", {"qa": "name: qa\n"}, "LNT-01"),
    ("unclosed frontmatter", {"qa": "---\nname: qa\nmodel: sonnet\n"}, "LNT-01"),
    ("not key value", {"qa": "---\nname qa\n---\n"}, "LNT-01"),
    ("short description",
     {"qa": "---\nname: qa\ndescription: Use it.\nmodel: sonnet\ntools: Read\n---\n"}, "LNT-02"),
    ("missing description", {"qa": "---\nname: qa\nmodel: sonnet\ntools: Read\n---\n"}, "LNT-02"),
    ("bad model",
     {"qa": "---\nname: qa\ndescription: Read-only verifier. Use before declaring work done.\n"
            "model: gpt\ntools: Read\n---\n"}, "LNT-03"),
    ("missing model",
     {"qa": "---\nname: qa\ndescription: Read-only verifier. Use before declaring work done.\n"
            "tools: Read\n---\n"}, "LNT-03"),
    ("read-only with Edit",
     {"qa": "---\nname: qa\ndescription: Read-only verifier. Use before declaring work done.\n"
            "model: sonnet\ntools: Read, Edit\n---\n"}, "READ-ONLY"),
    ("read-only with Write list",
     {"qa": "---\nname: qa\ndescription: Read-only verifier. Use before declaring work done.\n"
            "model: sonnet\ntools:\n  - Read\n  - Write\n---\n"}, "READ-ONLY"),
    ("read-only with NotebookEdit",
     {"qa": "---\nname: qa\ndescription: Read-only verifier. Use before declaring work done.\n"
            "model: sonnet\ntools: Read, NotebookEdit\n---\n"}, "READ-ONLY"),
    ("read-only without tools inherits all",
     {"qa": "---\nname: qa\ndescription: Read-only verifier. Use before declaring work done.\n"
            "model: sonnet\n---\n"}, "READ-ONLY"),
    ("read-only not in case list",
     {"triager": "---\nname: triager\ndescription: Read-only triager. Use when comments need checking.\n"
                 "model: sonnet\ntools: Read\n---\n"}, "READ-ONLY"),
]


@pytest.mark.parametrize("label,agents,rule", BROKEN, ids=[b[0] for b in BROKEN])
def test_lint_fails_on_broken_agent(tmp_path, label, agents, rule):
    r = run_lint(make_root(tmp_path, agents))
    assert r.returncode == 1, r.stdout + r.stderr
    assert f": {rule}: " in r.stdout, r.stdout


@pytest.mark.parametrize("line", ["    qa|reviewer) ;;\n", "    *:qa|*:reviewer) ;;\n"])
def test_lint_fails_when_agent_missing_from_one_case_line(tmp_path, line):
    hook = HOOK.replace(line, line.replace("qa|", "").replace("*:qa|", ""))
    assert hook != HOOK
    r = run_lint(make_root(tmp_path, hook=hook))
    assert r.returncode == 1, r.stdout + r.stderr
    assert "qa.md: READ-ONLY: " in r.stdout


def test_lint_exits_2_on_invalid_root(tmp_path):
    r = run_lint(tmp_path)
    assert r.returncode == 2, r.stdout + r.stderr
    assert "lint_agents: invalid root" in r.stderr
