.PHONY: help install test test-all lint fmt check render export docs serve viewer clean

help:  ## Show targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install:  ## Install deps + git hooks
	uv sync
	uv run pre-commit install

test:  ## Fast tests (parallel)
	uv run pytest -n auto -m "not slow"

test-all:  ## All tests incl. slow
	uv run pytest -n auto

lint:  ## Ruff lint + format check
	uv run ruff check .
	uv run ruff format --check .

fmt:  ## Auto-fix lint + format
	uv run ruff check --fix .
	uv run ruff format .

check:  ## Check every part and assembly x variant
	@for p in $$(uv run -q mod3l list --json | uv run -q python -c "import json,sys; d=json.load(sys.stdin); print(' '.join([*d['parts'], *d['assemblies']]))"); do \
		uv run -q mod3l check $$p --all-variants || exit 1; echo; done

render:  ## Render one part: make render PART=l-bracket
	uv run mod3l render $(PART)

export:  ## Export every part x variant to build/exports
	uv run mod3l export --all

docs:  ## Build docs site into site/
	uv run mod3l docs
	uv run mkdocs build

serve:  ## Live docs at http://127.0.0.1:8000
	uv run mod3l docs
	uv run mkdocs serve

viewer:  ## Standalone OCP CAD Viewer at http://127.0.0.1:3939/viewer
	uv run python -m ocp_viewer

clean:  ## Remove generated output
	rm -rf build site docs/parts .pytest_cache .ruff_cache
