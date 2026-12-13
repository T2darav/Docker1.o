# Capacity: what "5,000 users" means here

## Registered is not concurrent

| | Registered users | Concurrently active | Requests/sec (1 request per 10 s each) |
|---|---|---|---|
| This template's target (`size = "moderate"`) | 5,000 | 50-200 | 5-20 steady, plan for 3x peaks (~60) |
| A different tier | (any) | 5,000 | ~500 |

The guide's arithmetic: requests/sec = concurrent users / seconds between requests.
`loadtest/create-account.js` uses the same model (one virtual user = one active person,
`THINK_SECONDS=10`), so `VUS=200` reproduces the target tier and `VUS=5000` the other one.

5,000 *concurrent* users needs more than bigger presets: more API tasks (scale `max`),
a larger database class plus RDS Proxy or PgBouncer, and a load test at that level
before you trust it.

## Presets (`infra/terraform/app/sizing.tf`)

| | small (staging) | moderate (production) |
|---|---|---|
| API tasks | 1-2 x 1 vCPU / 2 GB | 2-6 x 2 vCPU / 4 GB, CPU target 60% |
| Web tasks | 1-2 x 0.5 vCPU / 1 GB | 2-4 x 1 vCPU / 2 GB |
| Worker tasks | 1-2 x 0.5 vCPU / 1 GB | 2-4 x 1 vCPU / 2 GB, scaled on queue backlog |
| Postgres 17 | db.t4g.medium, single-AZ | db.m7g.large (2 vCPU / 8 GB), Multi-AZ |
| Valkey | 1 x cache.t4g.micro | 2 x cache.t4g.medium (automatic failover) |

These are starting points. The load test decides.

## Database connection budget

Each API and worker process holds up to `DB_POOL_SIZE + DB_MAX_OVERFLOW` connections
(5 + 5). API tasks run `WEB_CONCURRENCY=2` processes.

At moderate max scale: 6 API tasks x 2 processes x 10 + 4 workers x 1 x 10 + 1 migrate
= 161 connections, against roughly 850 that db.m7g.large allows. The `db-connections-high`
alarm fires at ~80% of that. Raise pool sizes only with this sum in mind.

## AI agent runs: the cost that grows with usage

Every build-out is one Claude call (`AGENT_MODEL`, default `claude-opus-5-5`, at
`AGENT_EFFORT=medium`). Claude Opus 5.5 lists at $4 per million input tokens and $20 per
million output tokens; thinking counts as output. Each run records its real usage:

```sql
SELECT count(*), avg(input_tokens), avg(output_tokens),
       sum(input_tokens) * 4e-6 + sum(output_tokens) * 20e-6 AS usd
FROM agent_runs WHERE status = 'succeeded' AND created_at > now() - interval '7 days';
```

Check the plan prices against that number. Example, with assumed averages of 1,500 input
and 6,000 output tokens: $0.006 + $0.12 = about $0.13 per run. A Pro subscriber who uses all
50 runs every day for a month would cost about $190 in tokens against a $15 price. Most
won't, but measure in staging and adjust `AGENT_RUNS_PER_DAY_PRO`, `AGENT_EFFORT`, or
the prices before launch.

Throughput is capped by your Anthropic organization's rate limits (requests and tokens per
minute, shown in the Claude Console), not by worker count. The `worker-backlog-high` alarm
fires when every worker is busy at max scale; if raising `size.worker.max` doesn't clear it,
the rate limit is the ceiling. The k6 tests don't call the model, so they never spend tokens.

## Monthly cost

The guide estimates roughly $290-$1,150 a month for infrastructure at this tier. Price
the exact presets for your region in the AWS Pricing Calculator; the largest items are
the Multi-AZ database, NAT gateways and Fargate tasks. Add model tokens (above) and payment
provider fees.
