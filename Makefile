PYTHON ?= python3
VENDOR_DIR ?= plugins/ai-productivity/vendor/security-audit-skill

.PHONY: venv lint lint-sh lint-agents lint-vendor test

venv: .venv/bin/pytest

.venv/bin/pytest: Makefile
	$(PYTHON) -m venv .venv
	.venv/bin/pip install -q pytest==8.4.2
	touch $@

lint: lint-sh lint-agents lint-vendor

lint-sh:
	shellcheck plugins/ai-productivity/scripts/*.sh

lint-agents:
	$(PYTHON) scripts/lint_agents.py

# Any line printed is a vendored file that was edited, removed or added.
lint-vendor:
	@cd "$(VENDOR_DIR)" && find . ! -type d ! -path ./SHA256SUMS ! -path ./UPSTREAM.md \
		-exec shasum -a 256 {} + | LC_ALL=C sort -k 2 | diff SHA256SUMS -

test: venv
	.venv/bin/pytest -q
