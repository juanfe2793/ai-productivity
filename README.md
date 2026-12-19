# ai-productivity

A curated collection of Claude Code tooling to increase developer productivity, primarily for software infrastructure engineers. Everything ships as one installable Claude Code plugin.

## Install the plugin

Inside any Claude Code session:

```
/plugin marketplace add juanfe2793/ai-productivity
/plugin install ai-productivity@dev-agents
```

Then start a new session or run `/reload-plugins`.

Upgrading from the old marketplace name `juanfe-ai-productivity`:

```bash
claude plugin uninstall ai-productivity@juanfe-ai-productivity
claude plugin marketplace remove juanfe-ai-productivity
claude plugin marketplace add juanfe2793/ai-productivity
claude plugin install ai-productivity@dev-agents
``` Full details, the agent list and the workflow are in [plugins/ai-productivity/README.md](./plugins/ai-productivity/README.md).

## What's here

| Path | What it is |
| --- | --- |
| [`.claude-plugin/marketplace.json`](./.claude-plugin/marketplace.json) | Makes this repo a plugin marketplace named `dev-agents` |
| [`plugins/ai-productivity/`](./plugins/ai-productivity/) | The plugin: 8 agents (refiner, coder, reviewer, security-reviewer, qa, ci-checker, comment-triager, deploy-verifier), 5 skills, hooks, and a macOS Keychain helper for API tokens |

## Develop

```bash
claude plugin validate .                      # marketplace + plugin
claude --plugin-dir ./plugins/ai-productivity # try local changes in one session
```

## Contributing

See [CONTRIBUTING.md](./CONTRIBUTING.md).

## License

MIT — see [LICENSE](./LICENSE).
