.DEFAULT_GOAL := help
SHELL := /bin/bash

PYTHON := .venv/bin/python
UV     := uv
# CPU-only PyTorch: sentence-transformers needs no GPU, and the CUDA wheels add gigabytes.
TORCH_INDEX := https://download.pytorch.org/whl/cpu
# Add the GPU override only when Docker has the nvidia runtime.
COMPOSE := docker compose -f docker-compose.yml \
	$(if $(shell docker info 2>/dev/null | grep -q nvidia && echo y),-f docker-compose.gpu.yml)

.PHONY: help setup lock lint format typecheck test test-unit test-integration coverage \
        serve analyze eval up down logs laws docker-eval graph signoz-dashboard openapi frontend clean

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-18s\033[0m %s\n", $$1, $$2}'

setup: ## Create the virtualenv (Python 3.12) and install pinned deps + the project
	$(UV) venv --python 3.12 .venv
	$(UV) pip install --python $(PYTHON) --index-strategy unsafe-best-match -r requirements.lock
	$(UV) pip install --python $(PYTHON) --no-deps -e ".[dev]"

lock: ## Freeze the current environment into requirements.lock
	{ echo "--extra-index-url $(TORCH_INDEX)"; \
	  $(UV) pip freeze --python $(PYTHON) --exclude-editable; } > requirements.lock

lint: ## Ruff + Black (check only) + mypy
	$(PYTHON) -m ruff check src tests
	$(PYTHON) -m black --check src tests
	$(PYTHON) -m mypy

format: ## Auto-fix with Ruff and format with Black
	$(PYTHON) -m ruff check --fix src tests
	$(PYTHON) -m black src tests

typecheck: ## mypy only
	$(PYTHON) -m mypy

test: ## Run the full test suite (excluding tests that need the network)
	$(PYTHON) -m pytest -m "not network"

test-unit: ## Run unit tests only
	$(PYTHON) -m pytest -m unit

test-integration: ## Run integration tests only
	$(PYTHON) -m pytest -m integration

coverage: ## Run tests with a coverage report
	$(PYTHON) -m pytest -m "not network" --cov --cov-report=term-missing --cov-report=xml

serve: ## Run the API on :8000 with auto-reload (frontend: cd frontend && npm run dev)
	$(PYTHON) -m var_agent.cli serve --reload

analyze: ## Analyze the sample incident (override with FILE=path.json)
	$(PYTHON) -m var_agent.cli analyze $(or $(FILE),examples/sample_incident.json)

eval: ## Run the evaluation harness (agent vs baselines)
	$(PYTHON) -m var_agent.cli eval

up: ## Start the stack (ollama, model pull, api, SigNoz) and wait until healthy
	$(COMPOSE) up -d --build --wait

down: ## Stop the stack
	$(COMPOSE) down

logs: ## Tail the stack logs
	$(COMPOSE) logs -f

EVAL_ARGS ?= --split test --models llama3.2:3b,qwen2.5:7b --save
laws: ## Download the IFAB Laws of the Game PDF and build the official law corpus
	$(COMPOSE) run --rm --build --no-deps laws var-agent laws

docker-eval: ## Run the evaluation inside the stack (EVAL_ARGS="--split dev ...")
	$(COMPOSE) --profile eval run --rm --build eval var-agent eval $(EVAL_ARGS)

graph: ## Generate docs/graph/agent.mmd from the code and render it to PNG
	mkdir -p docs/graph
	$(COMPOSE) run --rm --no-deps -T api var-agent graph > docs/graph/agent.mmd
	docker run --rm -u $$(id -u):$$(id -g) -v "$$PWD/docs/graph":/data minlag/mermaid-cli \
		-i /data/agent.mmd -o /data/agent.png -s 2 -b white

openapi: ## Export docs/openapi.json and regenerate the frontend's types from it
	$(PYTHON) -m var_agent.cli openapi > docs/openapi.json
	cd frontend && npm run -s gen:types

frontend: ## Install, typecheck, test and build the UI
	cd frontend && npm ci --no-audit --no-fund && npm run typecheck && npm test && npm run build

signoz-dashboard: ## Import observability/signoz/dashboards/*.json into the running SigNoz
	python3 observability/signoz/import_dashboards.py

clean: ## Remove caches and the local database
	rm -rf .pytest_cache .ruff_cache .mypy_cache .coverage coverage.xml data/var_agent.db
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
