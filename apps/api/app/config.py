from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """All runtime configuration comes from environment variables (12-factor).

    Defaults target the local docker-compose stack; staging/production values are
    injected by the ECS task definition (see infra/terraform/modules/stack/ecs.tf).
    """

    app_env: Literal["local", "test", "staging", "production"] = "local"
    app_version: str = "dev"
    log_level: str = "INFO"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "app"
    postgres_user: str = "app"
    postgres_password: SecretStr = SecretStr("app")
    # Per process. Connections used = tasks * WEB_CONCURRENCY * (pool + overflow)
    # (+ workers); keep well under the database's max_connections. See docs/capacity.md.
    db_pool_size: int = 5
    db_max_overflow: int = 5

    redis_url: str = "redis://localhost:6379/0"

    session_ttl_seconds: int = 60 * 60 * 24 * 7
    # Signup + login attempts per client IP per minute. 0 disables the limiter.
    auth_rate_limit_per_minute: int = 10
    # Number of proxies that append to X-Forwarded-For in front of the app.
    # 0 = trust the socket peer (local). Production: CloudFront + ALB = 2.
    trusted_proxy_hops: int = 0

    # ---- Agents (Claude) ----
    # "stub" returns a canned build-out without calling the API: local dev and CI
    # exercise the whole pipeline (queue -> worker -> DB -> Slack -> UI) for free.
    # The Anthropic SDK reads ANTHROPIC_API_KEY from the environment itself.
    agent_backend: Literal["anthropic", "stub"] = "anthropic"
    agent_model: str = "claude-opus-5-5"
    agent_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    agent_runs_per_day_free: int = 3
    agent_runs_per_day_pro: int = 50
    worker_max_jobs: int = 10  # concurrent jobs per worker task (LLM calls are I/O-bound)
    metrics_namespace: str = "app"  # CloudWatch namespace for worker queue metrics

    # ---- Billing (USD: Stripe's crypto payments require it) ----
    # Monthly is priced below the pass on purpose: it is the plan we recommend, and the
    # pricing page computes the saving from these two numbers. Plan lengths: billing/plans.py.
    pass_price_cents: int = 2000
    monthly_price_cents: int = 1500
    public_url: str = "http://localhost:3000"  # where payment pages send the buyer back

    # ---- Integrations: an empty value disables that integration ----
    slack_webhook_url: SecretStr = SecretStr("")

    stripe_secret_key: SecretStr = SecretStr("")
    stripe_webhook_secret: SecretStr = SecretStr("")
    # Pricing-page copy only; Stripe Checkout shows whatever the account has enabled.
    # USDC for one-time payments is enabled in the Dashboard; for subscriptions it is
    # a preview you request from Stripe.
    stripe_crypto: Literal["off", "pass", "all"] = "off"

    paypal_client_id: str = ""
    paypal_client_secret: SecretStr = SecretStr("")
    paypal_webhook_id: str = ""
    # A monthly plan created once in PayPal. Each subscription overrides its price with
    # monthly_price_cents, so the price lives only here. Empty: PayPal sells the pass only.
    paypal_monthly_plan_id: str = ""
    paypal_api_base: str = "https://api-m.sandbox.paypal.com"  # live: https://api-m.paypal.com

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://{self.postgres_user}:"
            f"{self.postgres_password.get_secret_value()}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def secure_cookies(self) -> bool:
        return self.app_env in ("staging", "production")


@lru_cache
def get_settings() -> Settings:
    return Settings()
