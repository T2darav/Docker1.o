# SDLC playbook: the guide's nine phases in this repo

Each phase lists what to produce and where it lives. Phases overlap; a feature goes
through 4-8 many times after launch.

## 1. Idea and requirements
Open a **Feature** issue (`.github/ISSUE_TEMPLATE/feature.yml`): problem, users, success
metric, security or data concerns. Business model decisions that change code (plans,
prices, quotas) go in `apps/api/app/config.py`, nowhere else.

## 2. UX/UI design
Write the user journey as steps in the issue before building screens. Each journey becomes
a Playwright test in `apps/web/e2e/` (see `create-account.spec.ts`); axe checks run on every
page those tests visit. Wireframes or prototypes, if you make them, link from the issue.

## 3. Architecture and planning
Record decisions that are expensive to reverse as short ADRs in `docs/decisions/`
(context, decision, consequences). Plan schema changes as expand/contract
(`docs/rollout-runbook.md`). Size the change against `docs/capacity.md`. Split into tickets
small enough for one pull request each.

## 4. Frontend and backend development
Branch from `main` (`feat/...`, `fix/...`). Local stack: `make up`. API code is organised by
feature (`app/accounts`, `app/agents`, `app/billing`: models, schemas, router, jobs);
the web app mirrors it (`app/<route>/page.tsx`, `components/`, `lib/api.ts`).
Slow work (model calls, email) goes to the worker as an idempotent arq job.

## 5. Testing and quality assurance
| Check | Where | Runs in |
|---|---|---|
| API unit + integration (real Postgres/Valkey) | `apps/api/tests/` | `make test`, CI `api` |
| Web unit | `apps/web/lib/*.test.ts` | `make test`, CI `web` |
| End-to-end + accessibility | `apps/web/e2e/` | `make e2e`, CI `e2e`, staging acceptance |
| Lint, types, formatting | ruff, mypy, eslint, tsc | `make lint`, CI |
| Security | pip-audit, npm audit, grype image scan; CodeQL and dependency review on public repos or with GitHub Code Security | CI |
| Performance | `loadtest/create-account.js` (k6) | CI smoke, `load-test.yml` |

## 6. CI/CD automation
`.github/workflows/ci.yml`: every pull request runs all checks. A merge to `main` builds
versioned images (tag = commit SHA), scans them, pushes to ECR and deploys staging, once
deploys are turned on (`docs/github-setup.md`, step 4).
Infrastructure changes go through Terraform in `infra/terraform/` (plan tests run in CI).

## 7. Staging and release approval
Staging runs the same topology at `size = "small"`. After each deploy, `deploy.yml` runs the
smoke check, the e2e suite and a k6 smoke against it. Production waits for a reviewer to
approve the `production` environment in GitHub. Before the first launch, work through
`docs/go-live-checklist.md`.

## 8. Production rollout
Canary: ECS sends 10% of traffic to the new version for 5 minutes, then the rest, and rolls
back on its own if the latency or 5xx alarms fire. Details, rollback and the staged
launch plan: `docs/rollout-runbook.md`.

## 9. Operate and improve
CloudWatch alarms email the on-call address (`alarms.tf`). Dependabot opens weekly update
PRs. Watch the monthly bill and token spend (`docs/capacity.md`). Incidents get a short
write-up in an issue: what happened, impact, fix, follow-ups.
