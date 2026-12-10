# Contributing

Everything lives in the `ai-productivity` plugin under `plugins/ai-productivity/`.

## Add an agent

1. Add `plugins/ai-productivity/agents/<kebab-name>.md` with `name`, `description` (say when to use it), `model` and `tools` in the frontmatter.
2. If it must not change anything, give it no Edit or Write tool and add its name to the `case` list in `scripts/readonly-bash.sh`.
3. If it belongs in the pipeline, add it to `skills/dev-workflow/SKILL.md`.
4. Add it to the agent table in `plugins/ai-productivity/README.md`.

## Add a skill

Add `plugins/ai-productivity/skills/<kebab-name>/SKILL.md` with a `description` that says when to use it. Set `disable-model-invocation: true` for skills only the user should start. List it in the plugin README.

## Add a hook

Put the script in `plugins/ai-productivity/scripts/`, make it executable, and register it in `hooks/hooks.json` as `"\"${CLAUDE_PLUGIN_ROOT}/scripts/<file>\""`. Plugin hooks fire in every session where the plugin is enabled, so keep them fast and quiet when they have nothing to say.

## Release

Bump `version` in `plugins/ai-productivity/.claude-plugin/plugin.json`, then run:

```bash
claude plugin validate .
claude plugin validate ./plugins/ai-productivity
```

Open a pull request against `main` with a short description of what changed and why.
