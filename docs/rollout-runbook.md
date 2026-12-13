# Rollout runbook

## How a release reaches production

1. Merge to `main`. CI builds images tagged with the commit SHA and deploys staging.
2. `deploy.yml` on staging: migrate, roll out, smoke test, e2e suite, k6 smoke.
3. A reviewer approves the `production` environment in the GitHub run.
4. `scripts/deploy.sh` on production:
   1. registers task definitions for the new image;
   2. runs migrations as a one-off task (`python -m app.migrate`) and stops if they fail;
   3. updates the worker, then the API and web services;
   4. ECS canary: 10% of traffic for 5 minutes, then 100%, then a 5-minute bake.
      If `alb-p95-latency` or `alb-5xx-rate` alarms during this, ECS rolls back by itself;
   5. waits for the services to settle and checks that the new revision is the one running.
5. `scripts/smoke.sh` confirms `/api/health/live` reports the new version.

## Database migrations: expand, then contract

Old and new code run side by side during the canary, and a rollback brings the old code
back against the migrated schema. So every migration must work with the previous release:

- **Expand** (safe any time): add tables, nullable columns, indexes (`CREATE INDEX
  CONCURRENTLY` for big tables).
- **Contract** (a later release, once nothing reads the old shape): drop or rename columns,
  add `NOT NULL`.
- Renames are add new + backfill + switch reads + drop old, over several releases.

Rolling back the app never rolls back the schema. When an older image is deployed,
`app.migrate` sees a database revision it doesn't know and skips migrating instead of
failing. Use `alembic downgrade` only by hand, after checking it won't lose data.

## Rolling back

- Automatic: the canary alarms (above).
- Manual: Actions > deploy > Run workflow, choose the environment and the previous good image
  tag (the SHA of the last good deploy, in the run history). It reruns the same steps with
  that image.
- Feature-level: if only one feature is broken, a fix-forward PR is often faster than a
  rollback; decide within 15 minutes.

## Staged launch (the guide's five stages)

| Stage | How, in this setup |
|---|---|
| 1. Internal testing | Production is up but unannounced; only the team signs up. |
| 2. Small release | Invite a small group, or keep pricing unlinked. Each code release still canaries at 10%. |
| 3. Monitor | The metrics behind `alarms.tf` (latency, 5xx, CPU, memory, DB, cache, queue backlog) plus failed build-outs in Logs Insights: `filter msg = "agent run failed"`. |
| 4. Expand | Widen invitations in steps while alarms stay quiet for a full day. |
| 5. Full launch | Announce; keep someone watching alarms for the first week. |

Stop and roll back if a critical journey (sign up, sign in, build-out, checkout) fails or
an alarm stays red.

## Load test before launch

1. In `staging.tfvars` set `size = "moderate"` and `auth_rate_limit_per_minute = 0`; apply.
2. Actions > load-test > Run workflow: `profile = load`, `vus = 200` (the target tier).
   Then `profile = spike` to check recovery.
3. Pass when: k6 thresholds hold (p95 < 500 ms on the measured endpoints, errors < 1%, checks
   > 99%), CPU stays under 85%, DB connections under the alarm, and autoscaling adds tasks
   during the spike and removes them after.
4. Stop one API task during the load profile: errors must stay under 1%.
5. Revert `staging.tfvars` and apply. Leaving the rate limit at 0 disables brute-force
   protection.

## Changing secrets

Update `<project>-<env>/integrations` in Secrets Manager (keep every key), then run the
deploy workflow with the current image tag so new tasks read the new values.
