# 0001: Template stack and hosting

**Status:** accepted

**Context.** A first production app for about 5,000 registered users (50-200 concurrent), run
by a small team, following the "From Idea to Launch" guide: React/Next.js, Python/FastAPI,
PostgreSQL, GitHub, managed cloud services.

**Decision.**
- One FastAPI service and one Next.js app in a monorepo, not microservices.
- AWS: ECS Fargate behind ALB and CloudFront with WAF, RDS PostgreSQL 17, ElastiCache Valkey.
- Background jobs on Valkey with arq rather than SQS, so local and cloud run the same queue.
- Native ECS canary deployments with alarm-based rollback, instead of CodeDeploy.
- Terraform for all infrastructure; one state per environment.
- Payments through Stripe (cards, USDC) and PayPal directly, behind one adapter interface.

**Consequences.** Few moving parts and identical local/cloud topology. AWS-specific
infrastructure: moving clouds means rewriting `infra/`, not the apps. Revisit the single API
service if one feature's load or release cadence diverges from the rest.
