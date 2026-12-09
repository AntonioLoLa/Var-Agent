.PHONY: install test lint serve eval analyze clean

install:
	python3 -m venv .venv
	. .venv/bin/activate && pip install --upgrade pip && pip install -e ".[dev]"

test:
	. .venv/bin/activate && pytest -q

lint:
	. .venv/bin/activate && ruff check src tests

serve:
	. .venv/bin/activate && var-agent serve --reload

eval:
	. .venv/bin/activate && var-agent eval

clean:
	rm -rf .venv .pytest_cache .ruff_cache **/__pycache__ data/var_agent.db
