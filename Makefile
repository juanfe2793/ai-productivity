PYTHON ?= python3

.PHONY: venv lint lint-sh lint-agents test

venv: .venv/bin/pytest

.venv/bin/pytest: Makefile
	$(PYTHON) -m venv .venv
	.venv/bin/pip install -q pytest==8.4.2
	touch $@

lint: lint-sh lint-agents

lint-sh:
	shellcheck plugins/ai-productivity/scripts/*.sh

lint-agents:
	$(PYTHON) scripts/lint_agents.py

test: venv
	.venv/bin/pytest -q
