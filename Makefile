SHELL := /bin/bash
ROOT_DIR := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))

# Keep tool caches inside the repository so local checks do not litter the host environment.
UV_CACHE_DIR ?= $(ROOT_DIR)/.tmp/uv-cache
NPM_CACHE_DIR ?= $(ROOT_DIR)/.tmp/npm-cache
NPM_LOGS_DIR ?= $(ROOT_DIR)/.tmp/npm-logs

export UV_CACHE_DIR
export UV_PYTHON_DOWNLOADS := never
export UV_LINK_MODE := copy
export npm_config_cache := $(NPM_CACHE_DIR)
export npm_config_logs_dir := $(NPM_LOGS_DIR)
export npm_config_update_notifier := false
export NEXT_TELEMETRY_DISABLED := 1

.PHONY: help env setup setup-api setup-web up down logs ps compose-config dev-api dev-web \
	test test-api test-mongo test-web lint lint-api lint-web typecheck typecheck-api \
	typecheck-web format format-check build build-web check check-api check-web clean-tmp

help:
	@echo "IntegrAI development commands"
	@echo ""
	@echo "  make env             Create .env from .env.example if it does not exist"
	@echo "  make setup           Install backend and frontend dependencies"
	@echo "  make up              Build and start MongoDB, API and web with Docker Compose"
	@echo "  make down            Stop the Compose stack (keeps the MongoDB volume)"
	@echo "  make logs            Follow Compose logs"
	@echo "  make ps              Show Compose service status"
	@echo "  make compose-config  Validate docker-compose.yml"
	@echo "  make dev-api         Run the API locally with uv"
	@echo "  make dev-web         Run the web app locally with npm"
	@echo "  make check-api       Backend format, lint, typing and tests"
	@echo "  make check-web       Frontend format, lint, typing, tests and production build"
	@echo "  make check           All local checks plus Compose validation"
	@echo "  make test-mongo      Run the live MongoDB test (requires INTEGRAI_TEST_MONGODB_URI)"
	@echo "  make format          Auto-format both applications"
	@echo "  make build-web       Production build of the web application"
	@echo "  make clean-tmp       Remove local tool caches under .tmp (not .env or data)"

env:
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo "Created .env from .env.example. Review placeholder credentials before use."; \
	else \
		echo ".env already exists; leaving it unchanged."; \
	fi

setup: setup-api setup-web

setup-api:
	cd apps/api && uv sync --frozen

setup-web:
	cd apps/web && npm ci --no-audit --no-fund

up: env
	docker compose up --build -d

down:
	docker compose down

logs:
	docker compose logs -f

ps:
	docker compose ps

compose-config:
	docker compose config --quiet
	@echo "Compose configuration is valid."

dev-api:
	cd apps/api && uv run python -m integrai_api

dev-web:
	cd apps/web && npm run dev

test: test-api test-web

test-api:
	cd apps/api && uv run pytest

test-mongo:
	cd apps/api && uv run pytest -m integration

test-web:
	cd apps/web && npm test

lint: lint-api lint-web

lint-api:
	cd apps/api && uv run ruff check .

lint-web:
	cd apps/web && npm run lint

typecheck: typecheck-api typecheck-web

typecheck-api:
	cd apps/api && uv run mypy src tests

typecheck-web:
	cd apps/web && npm run typecheck

format:
	cd apps/api && uv run ruff format . && uv run ruff check --fix .
	cd apps/web && npm run format

format-check:
	cd apps/api && uv run ruff format --check .
	cd apps/web && npm run format:check

build: build-web

build-web:
	cd apps/web && npm run build

check: check-api check-web compose-config

check-api:
	cd apps/api && uv run ruff format --check .
	cd apps/api && uv run ruff check .
	cd apps/api && uv run mypy src tests
	cd apps/api && uv run pytest

check-web:
	cd apps/web && npm run format:check
	cd apps/web && npm run lint
	cd apps/web && npm run typecheck
	cd apps/web && npm test
	cd apps/web && npm run build

clean-tmp:
	rm -rf .tmp
