# Day-to-day commands. CI runs the same steps (.github/workflows/ci.yml).
.PHONY: up down logs test lint e2e load migration tf-test

up:  ## Full local stack on http://localhost:3000 (limiter raised: tests sign up from one IP)
	AUTH_RATE_LIMIT_PER_MINUTE=60 docker compose up --build --detach --wait

down:
	docker compose down

logs:
	docker compose logs --follow api worker

test:  ## API tests use Postgres and Valkey from compose
	docker compose up --detach --wait postgres redis
	cd apps/api && uv run pytest
	cd apps/web && npm test

lint:
	cd apps/api && uv run ruff check . && uv run ruff format --check . && uv run mypy app tests
	cd apps/web && npm run lint && npm run typecheck

e2e:  ## Against the running stack (make up)
	cd apps/web && npx playwright test

# Smoke by default. Real test: make load PROFILE=load VUS=200, against a target whose
# AUTH_RATE_LIMIT_PER_MINUTE is 0. k6 hands exported variables to the script.
load: export PROFILE ?= smoke
load:
	k6 run loadtest/create-account.js

migration:  ## make migration rev=0003 name="add product reviews"
	cd apps/api && uv run alembic revision --autogenerate --rev-id "$(rev)" -m "$(name)"

tf-test:
	terraform -chdir=infra/terraform/app init -backend=false -input=false
	terraform -chdir=infra/terraform/app test
