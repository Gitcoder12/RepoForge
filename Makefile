.PHONY: install test lint format format-check docs smoke

PYTHON ?= python

install:
	$(PYTHON) -m pip install -e ".[dev]"

test:
	$(PYTHON) -m pytest -q

lint:
	ruff check src tests

format:
	ruff format src tests

format-check:
	ruff format --check src tests

docs:
	$(PYTHON) -c "from pathlib import Path; files = ['README.md', 'START_HERE.md', 'docs/SUPPORTED_SURFACE.md', 'docs/LEGACY.md', 'docs/MIGRATION.md', 'docs/OPERATION_GATES.md']; missing = [f for f in files if not Path(f).is_file()]; print('Missing documentation:', ', '.join(missing)) if missing else print('Required documentation files present'); raise SystemExit(bool(missing))"

smoke:
	repoforge --help
	repoforge version
	repoforge providers
