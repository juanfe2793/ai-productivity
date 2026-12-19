import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parent.parent / "plugins" / "ai-productivity" / "scripts" / "guard-keychain.sh"
BASH = shutil.which("bash")
KS = "/opt/plugin/scripts/keychain-secret.sh"


@pytest.fixture
def needs_jq():
    if shutil.which("jq") is None:
        if os.environ.get("CI"):
            pytest.fail("guard-keychain.sh needs jq, and CI must have it")
        pytest.skip("guard-keychain.sh needs jq")


BLOCKED = [
    "keychain-secret.sh GITHUB_TOKEN",
    f"{KS} GITHUB_TOKEN",
    f'"{KS}" GITHUB_TOKEN',
    f"{KS} get GITHUB_TOKEN",
    f"ls; {KS} GITHUB_TOKEN",
    f"{KS} GITHUB_TOKEN | pbcopy",
    f"sudo {KS} GITHUB_TOKEN",
    f"TOKEN=x {KS} GITHUB_TOKEN",
    f'echo "$({KS} GITHUB_TOKEN)"',
    f"echo $({KS} GITHUB_TOKEN)",
    "printf '%s' \"$(security find-generic-password -s claude.X -w)\"",
    "security find-generic-password -s claude.X -w",
    "security find-generic-password -w -s claude.X",
    "security find-internet-password -s host -w",
    "/usr/bin/security find-generic-password -s claude.X -w",
    '"/usr/bin/security" find-generic-password -s claude.X -w',
    "security find-generic-password \\\n  -s claude.X -w",
    "security find-generic-password -s claude.X -g",
    "security find-internet-password -s host -g",
    'TOKEN="$(security find-generic-password -s claude.X -g)"',
    "security dump-keychain -d",
    "security dump-keychain -ad",
    # Backtick substitution reads a secret just like $(...).
    f"echo `{KS} GITHUB_TOKEN`",
    f"TOKEN=`{KS} GITHUB_TOKEN`",
    "X=`security find-generic-password -s claude.X -w`",
    # A nested shell or eval hides the command text from the checks below.
    f"sh -c '{KS} GITHUB_TOKEN'",
    "bash -c 'security find-generic-password -s claude.X -w'",
    f"zsh -lc 'TOKEN=$({KS} X); echo $TOKEN'",
    "eval \"security find-generic-password -s claude.X -w\"",
    f"eval $({KS} GITHUB_TOKEN)",
    # run whose child prints its environment.
    f"{KS} run GITHUB_TOKEN -- env",
    f"{KS} run GITHUB_TOKEN -- printenv GITHUB_TOKEN",
    f"{KS} run GITHUB_TOKEN -- set",
    f"{KS} run GITHUB_TOKEN -- export",
    f"{KS} run GITHUB_TOKEN -- sh -c 'echo $GITHUB_TOKEN'",
    f"{KS} run GITHUB_TOKEN -- bash -c 'echo $GITHUB_TOKEN'",
    f"{KS} run GITHUB_TOKEN -- /bin/zsh -c 'echo $GITHUB_TOKEN'",
    # Export and interactive mode.
    "security export -k login.keychain -t identities -f pkcs12 -o out.p12",
    "security -i",
    # Tracing or verbose output next to a secret read.
    f'TOKEN="$({KS} X)" && curl -v -H "Authorization: Bearer $TOKEN" https://x',
    f'TOKEN="$({KS} X)" && curl --verbose https://x',
    f'TOKEN="$({KS} X)" && curl --trace-ascii - https://x',
    f'set -x; TOKEN="$({KS} X)"',
    f'bash -x script.sh "$({KS} X)"',
    f"sh -x -c 'true' && {KS} list",
    # Real invocations stay blocked after quoted text is stripped.
    "security find-generic-password -s claude.X -aw",
    "security find-generic-password -s \"my item\" -w",
    "'/usr/bin/security' find-generic-password -s claude.X -w",
    '"security" find-generic-password -s claude.X -w',
    f'"/opt/my plugin/scripts/keychain-secret.sh" GITHUB_TOKEN',
    # Case does not hide the command.
    "/usr/bin/SECURITY find-generic-password -s claude.X -w",
    "Security find-generic-password -s claude.X -w",
    "KEYCHAIN-SECRET.SH GITHUB_TOKEN",
    # An apostrophe in a comment or heredoc body must not hide a later read.
    f"# user's token\n{KS} X",
    f"# don't print\necho $({KS} X)",
    f"cat <<EOF\nit's a note\nEOF\n{KS} X",
    "echo it's\nsecurity find-generic-password -s claude.X -w",
    # Open quote is the only cause here: nothing else in the command is blocked.
    f"echo it's; {KS} list",
    # security in command position.
    "/usr/bin/security export -k login.keychain",
    "sudo security -i",
    'X="$(security export -k login.keychain)"',
    # A redirect with & or a quoted ; inside one word does not split the command.
    # Redirect removal is the only cause here: without it the & ends the -w search.
    "security find-generic-password -s claude.X 2>&1 -w",
    # Regression row: the command-word check blocks this with or without redirect removal.
    f"{KS} X 2>&1",
    "security find-generic-password -s 'a;b' -w",
    # Shell keywords and prefix options before the command word.
    f"if {KS} X; then echo ok; fi",
    f"if true; then {KS} X; fi",
    f'for n in A B; do {KS} "$n"; done',
    f"while {KS} X; do :; done",
    "if security -i; then :; fi",
    "if security export -k x; then :; fi",
    f"env -u A {KS} X",
    f"sudo -u me {KS} X",
    # A heredoc in a command that mentions the Keychain fails closed.
    f"cat <<EOF\ndon't\nEOF\n{KS} X\ncat <<EOF\ncan't\nEOF",
    f"cat <<EOF\ndon't\nEOF\n{KS} X  # it's fine",
    f"cat <<EOF\n$({KS} X)\nEOF",
    "cat <<EOF\nsecurity find-generic-password -w\nEOF",
    # Prefix commands: options with a value are skipped with their value.
    f"command -p {KS} X",
    f"time -p {KS} X",
    f"exec -a n {KS} X",
    f"sudo --user me {KS} X",
    f"env --unset A {KS} X",
    # An option the table does not know, in a command that reads a secret, fails closed.
    f"sudo -Z zz {KS} list",
    # security -i after an option with a value.
    'echo "find-generic-password -s x -w" | security -p foo -i',
    # Backslash-newline joins with nothing, and never continues a comment.
    f"echo a #c\\\n{KS} X",
    "keychain-\\\nsecret.sh X",
    # security behind a prefix command and its option value is still in command position.
    "sudo -u me security find-generic-password -s claude.X\ncat <<EOF\nx\nEOF",
    "X=1 security find-generic-password -s claude.X && bash -x t.sh",
    # A nested shell after options that take a value (-o NAME, +o NAME, --rcfile FILE) or long options.
    f"sh -o errexit -c '{KS} X'",
    "bash --norc -c 'security find-generic-password -s claude.X -w'",
    f"bash --noprofile --norc -c '{KS} X'",
    f"bash --rcfile x.rc -c '{KS} X'",
    f"zsh +o nomatch -c '{KS} X'",
    f"{KS} run X -- sh -o pipefail -c 'echo $X'",
    f"{KS} run X -- bash --norc -c 'echo $X'",
    f"{KS} run X -- bash --rcfile x.rc -c 'echo $X'",
    # Only the command-word check sees -c with a flag after it (-ce) once -o NAME is skipped.
    f"{KS} run X -- sh -o pipefail -ce 'echo $X'",
    # Documented limit: a heredoc line starting with security and a hyphenated word reads as a command.
    "git commit -F - <<EOF\nsecurity follow-ups\nEOF",
    # An unescaped backtick inside double quotes still runs.
    'git commit -m "Document `keychain-secret.sh FOO` usage"',
    # security with a known read subcommand is a read wherever it starts a word, so wrappers
    # and quoted payloads still turn on the nested shell, eval, curl -v and tracing checks.
    'eval "A=1 security find-generic-password -s claude.X -w"',
    'eval "sudo security find-generic-password -s claude.X -w"',
    'sh -c "timeout 5 security find-generic-password -s x -w"',
    "bash -lc 'security find-generic-password -s x -w'",
    "x=$(timeout 5 security find-generic-password -s x -w); set -x; echo $x",
    "nice security find-generic-password -s x; bash -x t.sh",
    'curl -v https://x -H "A: $(xargs security find-generic-password -s claude.X -w)"',
    'timeout 5 sh -c "security find-generic-password -s x -w"',
    "A='x y' security find-generic-password -s x; bash -x t.sh",
    "\\security find-generic-password -s x; bash -x t.sh",
    # A flag joined after -c is still a nested shell.
    f"sh -ce '{KS} X'",
    "bash -ce 'security find-generic-password -s x -w'",
    f'sh -c "{KS} list"',
    # security global flags (-q, -v, -h) before a known read subcommand still make it a read.
    "x=$(timeout 5 security -q find-generic-password -s X -w); set -x; echo $x",
    "timeout 5 bash -c 'security -q find-generic-password -s X -w'",
    'eval "nice security -v find-generic-password -s X -g"',
    'curl -v https://x -H "A: $(xargs security -h find-generic-password -w)"',
    # Each known read subcommand is a read behind a wrapper the prefix list does not know.
    "x=$(timeout 5 security dump-keychain); set -x; echo $x",
    "x=$(timeout 5 security import k.p12); set -x; echo $x",
    "x=$(timeout 5 security cms -D -i f); set -x; echo $x",
    "nice security leaks; bash -x t.sh",
    "nice security authorize -u right; bash -x t.sh",
    "x=$(timeout 5 security find-internet-password -s h -w); set -x; echo $x",
    pytest.param('echo "security export done" | bash -x t.sh', id="accepted-false-positive-security-export-prose"),
    # A heredoc commit or PR body that names security and a read subcommand fails closed.
    "git commit -m \"$(cat <<'EOF'\nfix security leaks in logs\nEOF\n)\"",
    # The nested-shell -c flag is case-sensitive, lowercase c still counts in joined flags.
    "bash -lc 'security find-generic-password -s x -w'; bash -C t.sh",
    # Shell names and eval still match in any case (macOS file names are case-insensitive).
    f"BASH -c '{KS} X'",
    f"Eval '{KS} X'",
    # A security flag that takes a value (-p PROMPT) still counts behind an unknown wrapper.
    'set -x; TOKEN=$(timeout 5 security -p x find-generic-password -s T -w)',
    'eval "timeout 5 security -p x find-generic-password -s T -w"',
    'bash -c "nice security -p x find-generic-password -s T -w"',
    'curl -v https://x -H "A: $(timeout 5 security -p x find-generic-password -s T -w)"',
    'eval "arch -arm64 security -p x find-generic-password -s T -w"',
]

ALLOWED = [
    "ls -la",
    "git status",
    f'TOKEN="$({KS} GITHUB_TOKEN)" && GH_TOKEN="$TOKEN" gh api user',
    f"{KS} run GH_TOKEN=GITHUB_TOKEN -- gh api user",
    f"{KS} run OPENAI_API_KEY -- python3 script.py",
    f"{KS} list",
    f"{KS} help",
    f"{KS} --help",
    'TOKEN="$(security find-generic-password -s claude.X -w)" && curl -H "Authorization: Bearer $TOKEN" https://x',
    'echo "${#TOKEN}"',
    "find . -name keychain-secret.sh",
    "cat skills/keychain-secrets/SKILL.md",
    "shellcheck plugins/ai-productivity/scripts/keychain-secret.sh",
    "security find-generic-password -s claude.X",
    "security dump-keychain",
    "grep -rn security docs/",
    # A quoted mention is text, not a command.
    "grep -rn 'security find-generic-password -s x -w' docs/",
    'git commit -m "docs: never run security find-generic-password -w or dump-keychain -d"',
    "echo 'security find-generic-password -s claude.X -w'",
    f'echo "{KS} GITHUB_TOKEN prints the secret"',
    "rg 'security dump-keychain -d' plugins/ai-productivity/scripts/",
    'gh pr comment 5 --body "blocked: security find-generic-password -g"',
    "curl -v https://example.com/security-advisories",
    # Apostrophes in comments or heredocs, with no secret read.
    f"# user's token\n{KS} list",
    f"echo $# && {KS} list",
    f'TOKEN="$({KS} X)"; echo ${{#TOKEN}}',
    "# don't use security -w here\nls",
    # No Keychain mention, so the heredoc is not inspected.
    "cat <<EOF\nit's a note\nEOF",
    # A heredoc with security only as text is not a secret read.
    "git commit -m \"$(cat <<'EOF'\nfix security thing\nEOF\n)\"",
    "cat > notes.md <<EOF\nreviewed plugins/ai-productivity/agents/security-reviewer.md\nEOF",
    "echo $((1<<2)) security",
    # An unclosed quote with security only as text is not a secret read.
    "echo it's the security-reviewer",
    "cat <<EOF\nit's the security-reviewer\nEOF",
    'git commit -m "it\'s about security"',
    "git commit -m 'it's about security'",
    "echo 'it's about security",
    # An unknown prefix option is skipped when nothing reads a secret.
    "sudo -Z zz grep -rn security docs",
    # security as an argument, not a command.
    "grep security -rni docs",
    "rg security -i src",
    "echo security export done",
    "git log | grep security export",
    # security followed by a hyphenated word in prose, not in command position, is not a read.
    "git commit -F - <<'EOF'\nAddress security follow-ups\nEOF",
    'gh pr create --body "Address security follow-ups"',
    'echo "Address security follow-ups" | bash -x t.sh',
    "bash -x ./t.sh # security follow-ups",
    # An escaped backtick or $( inside double quotes is literal text, not a substitution.
    'git commit -m "Document \\`keychain-secret.sh run\\` usage"',
    'echo "Use \\$(keychain-secret.sh X) in a variable"',
    # Shell options with a value and no -c, or no secret read.
    "sh -o errexit -c 'echo hi'",
    'sh -ce "echo hi"',
    f'TOKEN="$({KS} X)" && sh -o errexit script.sh',
    f'TOKEN="$({KS} X)" && bash --rcfile x.rc script.sh',
    # security as a word in an option or argument is not a read.
    "git log --grep=security",
    "grep -i security",
    "rg security",
    "npm audit --security -x",
    f"{KS} run X -- sh -o errexit script.sh",
    f"{KS} run X -- bash --rcfile x.rc script.sh",
    # Global flags before a subcommand that is not a read, or no subcommand, are not a read.
    "grep -rn 'security -q' docs",
    "rg security -i",
    # bash -C (noclobber) is not -c, even in a command that reads a secret.
    f'TOKEN="$({KS} X)" && bash -C script.sh',
    f'TOKEN="$({KS} X)" && sh -C -e script.sh',
]

# Known gaps: the guard reads one command's text, so these still print a secret. They are
# pinned here so the limits are tested and documented, not hidden.
DOCUMENTED_ALLOWED = [
    f'TOKEN="$({KS} X)" && echo "$TOKEN"',
    f'TOKEN="$({KS} X)"; printf "%s" "$TOKEN"',
    f'TOKEN="$({KS} X)" && echo "$TOKEN" > out.txt',
    f"{KS} run X -- python3 -c 'import os; print(os.environ[\"X\"])'",
    f"{KS} run X -- node -e 'console.log(process.env.X)'",
    f'ks={KS}; "$ks" X',
    f'TOKEN="$({KS} X)" && curl -H "Authorization: Bearer $TOKEN" https://x',
    f'cat <<< "$({KS} X)"',
    "echo 'security find-generic-password -s claude.X -w' | sh",
    "bash <<< 'security find-generic-password -s claude.X -w'",
    f'ls "$({KS} X)"',
    f'export T="$({KS} X)"; env',
    f"{KS} run T -- sudo env",
    f"{KS} run T -- ps eww",
    f"timeout 5 {KS} X",
    f"xargs {KS} X",
    f"V=a; echo ${{V// #/}}; {KS} X",
    # security export and security -i count only in command position after the listed prefixes.
    "timeout 5 security export -k login",
    "xargs security export",
    "nice -n5 security export",
    "timeout 5 security -i",
]


def run_hook(command=None, raw=None, env=None):
    payload = raw if raw is not None else json.dumps({"tool_input": {"command": command}})
    return subprocess.run([BASH, str(HOOK)], input=payload, capture_output=True, text=True, env=env)


@pytest.mark.parametrize("command", BLOCKED)
def test_guard_keychain_blocks_printing_a_secret(needs_jq, command):
    r = run_hook(command)
    assert r.returncode == 2, r.stderr
    assert "guard-keychain: blocked" in r.stderr


@pytest.mark.parametrize("command", ALLOWED)
def test_guard_keychain_allows_safe_command(needs_jq, command):
    r = run_hook(command)
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("command", DOCUMENTED_ALLOWED)
def test_guard_keychain_known_gap_is_allowed(needs_jq, command):
    r = run_hook(command)
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("raw", ["{}", '{"tool_input": {}}', ""])
def test_guard_keychain_allows_payload_without_command(needs_jq, raw):
    assert run_hook(raw=raw).returncode == 0


def tools_without_jq(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("cat", "grep", "sed", "awk"):
        (bin_dir / tool).symlink_to(shutil.which(tool))
    return {"PATH": str(bin_dir), "HOME": str(tmp_path)}


def test_guard_keychain_without_jq_blocks_keychain_command(tmp_path):
    r = run_hook("security find-generic-password -s claude.X -w", env=tools_without_jq(tmp_path))
    assert r.returncode == 2, r.stderr
    assert "guard-keychain: blocked" in r.stderr


def test_guard_keychain_without_jq_allows_unrelated_command(tmp_path):
    assert run_hook("git status", env=tools_without_jq(tmp_path)).returncode == 0


# Without jq only the command value is checked, so a keyword in another field is not a match.
NO_JQ_ALLOWED_PAYLOADS = [
    {"cwd": "/x/security-tools", "tool_input": {"command": "ls -la"}},
    {"tool_input": {"command": "git status", "description": "Check keychain-secret docs"}},
    {"tool_input": {"description": "security", "command": "echo \"a \\\" b\" c:\\\\d"}},
    {"tool_input": {"description": "security"}},
    # An escaped quote in another field does not end the command value early.
    {"cwd": "/x/a\"security\"b", "tool_input": {"command": "ls", "description": "say \"security\" here"}},
]

NO_JQ_BLOCKED_PAYLOADS = [
    {"cwd": "/x", "tool_input": {"command": "keychain-secret.sh FOO"}},
    {"tool_input": {"command": "echo \"x\" && SECURITY find-generic-password -w", "description": "y"}},
    {"tool_input": {"command": "keychain-\\\nsecret.sh X"}},
    # A \u escape cannot be decoded without jq, so the command cannot be checked.
    {"tool_input": {"command": "\\u0073ecurity find-generic-password -w"}},
    {"tool_input": {"description": "a \"b\" security", "command": "security find-generic-password -s x -w"}},
]


@pytest.mark.parametrize("payload", NO_JQ_ALLOWED_PAYLOADS)
def test_guard_keychain_without_jq_checks_only_the_command(tmp_path, payload):
    r = run_hook(raw=json.dumps(payload), env=tools_without_jq(tmp_path))
    assert r.returncode == 0, r.stderr


@pytest.mark.parametrize("payload", NO_JQ_BLOCKED_PAYLOADS)
def test_guard_keychain_without_jq_blocks_keychain_command_value(tmp_path, payload):
    raw = json.dumps(payload).replace("\\\\u0073", "\\u0073")
    r = run_hook(raw=raw, env=tools_without_jq(tmp_path))
    assert r.returncode == 2, r.stderr
    assert "guard-keychain: blocked" in r.stderr


# sed in a UTF-8 locale cannot match a line with an invalid byte, so the command value comes
# out empty; the guard must block instead of letting the unchecked command through.
def test_guard_keychain_without_jq_blocks_command_it_cannot_extract(tmp_path):
    env = tools_without_jq(tmp_path) | {"LC_ALL": "C.UTF-8"}
    raw = b'{"tool_input": {"command": "\xff security find-generic-password -s x -w"}}'
    r = subprocess.run([BASH, str(HOOK)], input=raw, capture_output=True, env=env)
    assert r.returncode == 2, r.stderr
    assert b"cannot be checked" in r.stderr


def counting_jq(tmp_path):
    """PATH whose jq records each call, then runs the real jq."""
    bin_dir = tmp_path / "jqbin"
    bin_dir.mkdir()
    marker = tmp_path / "jq-called"
    (bin_dir / "jq").write_text(f'#!/bin/sh\necho x >> "{marker}"\nexec "{shutil.which("jq")}" "$@"\n')
    (bin_dir / "jq").chmod(0o755)
    return {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "HOME": str(tmp_path)}, marker


def test_guard_keychain_ordinary_command_does_not_run_jq(needs_jq, tmp_path):
    env, marker = counting_jq(tmp_path)
    assert run_hook("git status", env=env).returncode == 0
    assert not marker.exists()


def test_guard_keychain_keychain_command_runs_jq(needs_jq, tmp_path):
    env, marker = counting_jq(tmp_path)
    assert run_hook("/usr/bin/SECURITY find-generic-password -s claude.X -w", env=env).returncode == 2
    assert marker.exists()


def test_guard_keychain_without_jq_blocks_uppercase_keychain_command(tmp_path):
    r = run_hook("/usr/bin/SECURITY find-generic-password -s claude.X -w", env=tools_without_jq(tmp_path))
    assert r.returncode == 2, r.stderr
