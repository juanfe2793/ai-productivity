#!/usr/bin/env python3
"""Lint plugins/ai-productivity/agents/*.md. Stdlib only.

Prints `path: RULE: message` per violation and exits 1 if any, 2 on an invalid root.
"""
import argparse
import re
import sys
from pathlib import Path

PLUGIN = Path("plugins") / "ai-productivity"
MODELS = {"opus", "sonnet", "haiku"}
WRITE_TOOLS = {"Edit", "Write", "NotebookEdit"}
# Agents allowed to change files. Every other agent is read-only.
WRITE_AGENTS = {"coder"}
CASE_LINE = re.compile(r"^\s*([A-Za-z0-9_*:|-]+)\)\s*;;\s*$")
MAP_ITEM = re.compile(r"^[\w-]+:(\s|$)")


class FrontmatterError(ValueError):
    pass


def _scalar(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    return text


# Indentation-based parser for the YAML subset agents use: mappings, block lists,
# lists of mappings (`- key: value` with sibling keys indented two more) and scalars.
def _block(lines, i, ind):
    if lines[i][1].startswith("-"):
        return _list(lines, i, ind)
    return _map(lines, i, ind)


def _map(lines, i, ind):
    out = {}
    while i < len(lines) and lines[i][0] == ind and not lines[i][1].startswith("-"):
        key, sep, rest = lines[i][1].partition(":")
        if not sep or not key.strip():
            raise FrontmatterError(f"expected `key: value`, got {lines[i][1]!r}")
        if key.strip() in out:
            raise FrontmatterError(f"duplicate key {key.strip()!r}")
        i += 1
        if rest.strip():
            out[key.strip()] = _scalar(rest)
        elif i < len(lines) and lines[i][0] > ind:
            out[key.strip()], i = _block(lines, i, lines[i][0])
        else:
            out[key.strip()] = ""
    if i < len(lines) and lines[i][0] > ind:
        raise FrontmatterError(f"unexpected indentation at {lines[i][1]!r}")
    return out, i


def _list(lines, i, ind):
    out = []
    while i < len(lines) and lines[i][0] == ind and lines[i][1].startswith("-"):
        item = lines[i][1][1:].strip()
        if MAP_ITEM.match(item):
            lines[i] = (ind + 2, item)
            value, i = _map(lines, i, ind + 2)
        elif item:
            value, i = _scalar(item), i + 1
        elif i + 1 < len(lines) and lines[i + 1][0] > ind:
            value, i = _block(lines, i + 1, lines[i + 1][0])
        else:
            value, i = "", i + 1
        out.append(value)
    return out, i


def parse_frontmatter(text):
    raw = text.splitlines()
    if not raw or raw[0].strip() != "---":
        raise FrontmatterError("file does not start with a --- frontmatter block")
    try:
        end = next(n for n in range(1, len(raw)) if raw[n].strip() == "---")
    except StopIteration:
        raise FrontmatterError("frontmatter block is not closed with ---") from None
    lines = []
    for line in raw[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = line[: len(line) - len(line.lstrip())]
        if "\t" in indent:
            raise FrontmatterError("tab in indentation")
        lines.append((len(indent), line.strip()))
    if not lines:
        raise FrontmatterError("frontmatter is empty")
    data, i = _block(lines, 0, lines[0][0])
    if i != len(lines) or not isinstance(data, dict):
        raise FrontmatterError("frontmatter is not a mapping")
    return data


def guarded_names(hook_text):
    """(bare, prefixed): agent names in the hook's `name|name) ;;` and `*:name|*:name) ;;` case lines."""
    bare, prefixed = set(), set()
    for line in hook_text.splitlines():
        m = CASE_LINE.match(line)
        if not m:
            continue
        for pattern in m.group(1).split("|"):
            if pattern.startswith("*:"):
                prefixed.add(pattern[2:])
            elif "*" not in pattern:
                bare.add(pattern)
    return bare, prefixed


def _tools(fm):
    tools = fm.get("tools")
    if isinstance(tools, list):
        return {str(t).strip() for t in tools}
    return {t.strip() for t in str(tools or "").split(",") if t.strip()}


def lint_agent(path, rel, bare, prefixed):
    try:
        fm = parse_frontmatter(path.read_text())
    except FrontmatterError as e:
        return [f"{rel}: LNT-01: {e}"]
    out = []
    desc = fm.get("description", "")
    if not isinstance(desc, str) or len(desc) < 40:
        out.append(f"{rel}: LNT-02: description missing or shorter than 40 chars")
    if fm.get("model") not in MODELS:
        out.append(f"{rel}: LNT-03: model {fm.get('model')!r} not in {sorted(MODELS)}")
    if path.stem in WRITE_AGENTS:
        return out
    tools = _tools(fm)
    if not tools:
        out.append(f"{rel}: READ-ONLY: no tools field, so the agent inherits every tool")
    bad = sorted(tools & WRITE_TOOLS)
    if bad:
        out.append(f"{rel}: READ-ONLY: read-only agent has write tools {', '.join(bad)}")
    if path.stem not in bare or path.stem not in prefixed:
        out.append(f"{rel}: READ-ONLY: {path.stem!r} is not in both case lines of scripts/readonly-bash.sh")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Lint the plugin's agent files.")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    args = ap.parse_args(argv)
    try:
        hook_text = (args.root / PLUGIN / "scripts" / "readonly-bash.sh").read_text()
    except OSError as e:
        print(f"lint_agents: invalid root {args.root}: {e}", file=sys.stderr)
        return 2
    bare, prefixed = guarded_names(hook_text)
    problems = []
    for f in sorted((args.root / PLUGIN / "agents").glob("*.md")):
        problems += lint_agent(f, f.relative_to(args.root).as_posix(), bare, prefixed)
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
