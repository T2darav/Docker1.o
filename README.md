# Software factory template

A full-stack starting point built from the "From Idea to Launch" DevOps guide: an AI
agent dashboard where users describe a store and a Claude agent plans its build-out, with
Slack notifications and paid plans (monthly subscription or 30-day pass; cards, USDC and
PayPal). It covers local dev, CI, and a canary rollout on AWS sized for 5,000 registered
users. The apps and the local stack are tested end to end; the AWS infrastructure is checked
with offline Terraform plan tests and has not yet been applied to a real account.

```
Browser ── CloudFront + WAF ── ALB ─┬─ web    (Next.js 16, React 19)
                                    └─ api    (FastAPI) ── PostgreSQL 17 (RDS)
                                                 │      └─ Valkey (ElastiCache): sessions, rate limits, queue
                                       worker (arq) ── Claude API, Slack
                         Stripe / PayPal webhooks ──> api
```

## Run it locally

Needs Docker, plus `uv` and Node 26 for tests outside containers.

```sh
cp .env.example .env    # optional: every integration is off until you fill it in
make up                 # http://localhost:3000, API docs at http://localhost:8000/api/docs
make test lint e2e
```

Locally the agent uses canned output (`AGENT_BACKEND=stub`). For real Claude runs, see
`.env.example`: put an API key in `.env`, or run the worker on your machine after
`ant auth login`.

## What's where

| Path | What |
|---|---|
| `apps/api/app/accounts` | Sign up, sessions (httpOnly cookie, server-side in Valkey), rate limiting |
| `apps/api/app/agents` | Store build-out runs: queued by the API, run by the worker, structured output from Claude |
| `apps/api/app/billing` | Plans, Stripe and PayPal adapters, payment ledger, Pro access |
| `apps/api/migrations` | Alembic migrations (expand/contract, see the runbook) |
| `apps/web` | Sign up, sign in, dashboard, pricing; Playwright + axe e2e tests in `e2e/` |
| `infra/terraform/bootstrap` | State bucket, ECR, GitHub OIDC deploy roles (once per account) |
| `infra/terraform/app` | Everything else, one state per environment; `sizing.tf` holds the presets |
| `.github/workflows` | `ci.yml` (checks, images, staging, approved production), `deploy.yml` (also rollback), `load-test.yml` |
| `loadtest` | k6 journey with the guide's targets: p95 < 500 ms, errors < 1% |
| `docs` | Playbook and runbooks, listed below |

## Docs

- [SDLC playbook](docs/sdlc-playbook.md): the guide's nine phases mapped to this repo
- [GitHub setup](docs/github-setup.md): environments, variables, branch rules
- [Capacity](docs/capacity.md): registered vs concurrent users, connection budget, token cost per run
- [Payments](docs/payments.md): plans, Stripe and PayPal setup, pricing-page rules
- [Go-live checklist](docs/go-live-checklist.md) and [rollout runbook](docs/rollout-runbook.md)
- [Decisions](docs/decisions/)

## Adapting it

Rename `APP_NAME` in `apps/web/lib/brand.ts` and the Terraform `project`. Prices, quotas and
the model live in `apps/api/app/config.py`. New features follow `app/agents`: models,
schemas, router, jobs, a migration, API tests, and an e2e spec for the journey.
