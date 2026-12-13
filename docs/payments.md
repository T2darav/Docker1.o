# Payments: plans, providers, setup

## What customers can buy

| Plan | Price (Settings) | Gives | Renews | Payment methods |
|---|---|---|---|---|
| Pro monthly | `MONTHLY_PRICE_CENTS` = $15 | Pro while paid, 31 days per charge | Monthly until cancelled | Card via Stripe; PayPal (needs `PAYPAL_MONTHLY_PLAN_ID`); USDC if Stripe enabled it for subscriptions |
| Pro 30-day pass | `PASS_PRICE_CENTS` = $20 | 30 days of Pro, added to any time left | Never | Card or USDC via Stripe; PayPal |

Pro raises the daily agent build-out quota (`AGENT_RUNS_PER_DAY_FREE` / `_PRO`).
Prices and quotas live only in `apps/api/app/config.py`; the pricing page reads them from
`GET /api/v1/billing/pricing`, so copy can't drift from what is charged.

Rules the code enforces (tests in `apps/api/tests/test_billing.py`):

- Pro starts only when a verified webhook confirms the money, never on the redirect back.
- Every provider payment is stored once in `payments`; webhook retries change nothing.
- A subscriber can't start a second subscription or buy a pass (no double billing).
- Subscribing with more than 2 days of pass time left delays the first charge until the pass
  ends (Stripe `trial_end`, PayPal `start_time`).
- Cancel is one click on the dashboard. Renewal stops; paid time is kept.

## How it fits together

`apps/api/app/billing/`: `plans.py` (what is sold), `providers.py` (one adapter per
provider), `service.py` (ledger and Pro time), `router.py` (HTTP). Adding a provider means
one adapter class that turns its webhooks into three events: `Subscribed`, `Paid`, `Ended`.

PayPal is integrated directly because Stripe only offers PayPal to businesses in the EU,
UK and Switzerland. Prices are in USD because Stripe's stablecoin payments require USD prices.

## Stripe (cards, Apple Pay / Google Pay, USDC)

1. Dashboard > Developers > API keys: put the secret key in `STRIPE_SECRET_KEY`.
2. Webhook endpoint `https://<domain>/api/v1/billing/webhooks/stripe` with events
   `checkout.session.completed`, `checkout.session.async_payment_succeeded`,
   `invoice.paid`, `customer.subscription.deleted`. Its signing secret goes in
   `STRIPE_WEBHOOK_SECRET`. Locally: `stripe listen --forward-to localhost:8000/api/v1/billing/webhooks/stripe`.
3. Payment methods: turn on cards and wallets in Settings > Payment methods. Checkout shows
   whatever is enabled; no code lists them.
4. USDC: for the pass, enable "Stablecoins and Crypto" (US businesses). For subscriptions,
   request the stablecoin-subscriptions preview from Stripe. Then set `stripe_crypto` (Terraform)
   / `STRIPE_CRYPTO` (local) to `pass` or `all` so the pricing page says so. It only changes copy.

## PayPal

1. developer.paypal.com > Apps & Credentials: one app per environment (sandbox for
   staging, live for production). Client ID and secret go in `PAYPAL_CLIENT_ID` and
   `PAYPAL_CLIENT_SECRET`. Terraform points production at the live API, staging at sandbox.
2. Add a webhook to the app: `https://<domain>/api/v1/billing/webhooks/paypal` with
   `CHECKOUT.ORDER.APPROVED`, `PAYMENT.CAPTURE.COMPLETED`, `BILLING.SUBSCRIPTION.ACTIVATED`,
   `PAYMENT.SALE.COMPLETED`, `BILLING.SUBSCRIPTION.CANCELLED`, `BILLING.SUBSCRIPTION.EXPIRED`.
   Its ID goes in `PAYPAL_WEBHOOK_ID`.
3. Monthly plan (once per environment): create a product, then a plan with one monthly
   `REGULAR` billing cycle in USD (Catalog Products API and Plans API, or the PayPal
   dashboard). Its ID (`P-...`) goes in `PAYPAL_MONTHLY_PLAN_ID`. The plan's own price
   doesn't matter: each subscription overrides it with `MONTHLY_PRICE_CENTS`.

## Where the keys go

- Local: `.env` (copy `.env.example`).
- Staging and production: the `<project>-<env>/integrations` secret in Secrets Manager,
  created empty by Terraform (`infra/terraform/app/secrets.tf`). Fill every key, then deploy
  so tasks pick the values up. An empty value turns that integration off.

## Pricing page principles

The page uses ordinary, honest conversion tactics: the recommended plan is the one that
really is cheaper per month, the saving and "about $0.49 a day" are computed from the
prices, quotas come from config, cancel terms sit next to the price, and the 429 for an
exhausted free quota links to the plans. It has no countdown timers, fake scarcity,
invented "most popular" labels, pre-checked add-ons, or cancellation friction. Keep it that
way: automatic-renewal laws (California's, for example) restrict exactly these patterns.
