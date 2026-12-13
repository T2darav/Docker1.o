# Go-live checklist

The guide's 14 items, each with where this repo provides the evidence. Copy this into
the launch issue and tick items only with a link or screenshot as proof.

## Application readiness
- [ ] **Core user journeys work end to end.** `apps/web/e2e/` passes against staging
  (`deploy.yml` acceptance job). Add a spec for every new journey.
- [ ] **Unit, integration, and end-to-end tests pass.** CI `api`, `web`, `e2e` jobs green on
  the release commit.
- [ ] **Security and dependency scans are reviewed.** CodeQL alerts, Dependabot alerts,
  grype results on the image (CI `images`) triaged: fixed or written down as accepted.
- [ ] **Authentication, authorization, and input validation are tested.**
  `tests/test_accounts.py` (sessions, rate limit), `test_agents.py` (one account can't read
  another's runs), `test_billing.py` (webhook signatures, no double billing), 422 tests.

## Infrastructure readiness
- [ ] **Production DNS and HTTPS are configured.** `terraform apply` with
  `production.tfvars`; `curl -I https://<domain>/api/health/live` returns 200.
- [ ] **Secrets are stored outside source code.** Database password managed by RDS;
  integrations in `<project>-production/integrations` (`secrets.tf`) filled with live keys;
  GitHub secret scanning on (a private repository needs GitHub Secret Protection). `.env`
  is git-ignored.
- [ ] **Database backups and recovery procedures are tested.** Restore the latest automated
  snapshot to a new instance, point a staging deploy at it, run the smoke test. Record how
  long it took (that is your real recovery time).
- [ ] **Monitoring, logging, alerts, and health checks are configured.** Alarm emails
  confirmed (SNS subscription); `/api/health/ready` behind the ALB; JSON logs in CloudWatch.
- [ ] **Load tests meet agreed latency and error-rate targets.** `load-test.yml` against
  staging at production size: p95 < 500 ms, errors < 1% (procedure in
  `docs/rollout-runbook.md`).

## Release readiness
- [ ] **Staging deployment has been approved.** The release SHA ran on staging and a
  reviewer approved the `production` environment.
- [ ] **Database migrations are backward-compatible where needed.** Every migration since the
  last release is expand-only, or its contract step ships in a later release.
- [ ] **Rollback or roll-forward procedures are documented.** `docs/rollout-runbook.md`;
  rehearse one rollback on staging.
- [ ] **Support and incident ownership are assigned.** Names in `.github/CODEOWNERS` and an
  on-call email in `alarm_email`.
- [ ] **Release notes and user communications are ready.** Draft in the GitHub release.

## Added for this app
- [ ] Payments in live mode: live Stripe and PayPal keys and webhooks, one real purchase of
  each plan refunded, cancel tested (`docs/payments.md`).
- [ ] Token cost per agent run measured on staging and plan prices checked against it
  (`docs/capacity.md`).
- [ ] Terms of service, privacy policy and refund policy published and linked from pricing.
