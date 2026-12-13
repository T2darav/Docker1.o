"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { type Account, api, type PlanId, type PlanOption, type Pricing, type Subscription } from "@/lib/api";
import { formatDate, formatUsd, perDay, savingsPercent } from "@/lib/pricing";

// Honest conversion: the recommended plan really is the cheaper one per month, every number
// on this page comes from the API's settings, and cancelling is one click on the dashboard.

type Viewer = { account: Account | null; subscription: Subscription };

function Checkout({ plan, viewer }: { plan: PlanOption; viewer: Viewer | null }) {
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!viewer) return null; // still loading who is looking
  if (!viewer.account) {
    return (
      <Link className="button" href="/">
        Create a free account to upgrade
      </Link>
    );
  }
  if (viewer.subscription?.renews) {
    return <p className="muted">{plan.recurring ? "You're subscribed." : "Included in your subscription."}</p>;
  }
  if (!plan.payment_methods.length) {
    return <p className="muted">Payments aren&apos;t set up in this environment yet.</p>;
  }

  async function pay(provider: string) {
    setBusy(provider);
    setError(null);
    try {
      const { redirect_url } = await api.checkout(plan.id, provider);
      window.location.assign(redirect_url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
      setBusy(null);
    }
  }

  return (
    <>
      {plan.payment_methods.map((m) => (
        <button key={m.provider} type="button" disabled={busy !== null} onClick={() => pay(m.provider)}>
          {busy === m.provider ? "Opening checkout…" : `Pay with ${m.label}`}
        </button>
      ))}
      <p role="alert" className="error">
        {error}
      </p>
    </>
  );
}

export default function PricingPage() {
  const [pricing, setPricing] = useState<Pricing | null>(null);
  const [viewer, setViewer] = useState<Viewer | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.pricing().then(setPricing, (e: unknown) =>
      setError(e instanceof Error ? e.message : "Something went wrong."),
    );
    Promise.all([api.me(), api.subscription()]).then(
      ([account, subscription]) => setViewer({ account, subscription }),
      () => setViewer({ account: null, subscription: null }),
    );
  }, []);

  if (error) return <p role="alert" className="error">{error}</p>;
  if (!pricing) return <p>Loading…</p>;

  const byId = Object.fromEntries(pricing.plans.map((p) => [p.id, p])) as Record<PlanId, PlanOption>;
  const { monthly, pass } = byId;
  const runs = pricing.agent_runs_per_day;
  const savings = savingsPercent(monthly.price_cents, pass.price_cents);
  const account = viewer?.account;
  const methods = (plan: PlanOption) => plan.payment_methods.map((m) => m.label).join(", ");

  return (
    <>
      <h1>Plans</h1>
      <p>
        Start free. Upgrade when you want the agent building more stores: Pro gives you{" "}
        {runs.pro} store build-outs a day instead of {runs.free}.
      </p>
      {account?.plan === "pro" && account.pro_until && !viewer?.subscription && (
        <p className="notice">You have Pro until {formatDate(account.pro_until)}.</p>
      )}

      <div className="plans">
        <section className="plan" aria-labelledby="plan-free">
          <h2 id="plan-free">Free</h2>
          <p className="price">$0</p>
          <ul>
            <li>{runs.free} AI store build-outs a day</li>
            <li>Full plans: products, storefront, launch checklist</li>
          </ul>
          {viewer && !account && (
            <Link className="button" href="/">
              Start free
            </Link>
          )}
          {account?.plan === "free" && <p className="muted">Your current plan</p>}
        </section>

        <section className="plan featured" aria-labelledby="plan-monthly">
          {savings > 0 && <span className="badge pro">Best value · save {savings}%</span>}
          <h2 id="plan-monthly">{monthly.name}</h2>
          <p className="price">
            {formatUsd(monthly.price_cents)} <small>/ month</small>
          </p>
          <p className="muted">About {perDay(monthly.price_cents, true, monthly.days)} a day.</p>
          <ul>
            <li>{runs.pro} AI store build-outs a day</li>
            <li>Cancel anytime in one click; Pro stays on until the end of the month you paid for</li>
          </ul>
          <Checkout plan={monthly} viewer={viewer} />
        </section>

        <section className="plan" aria-labelledby="plan-pass">
          <h2 id="plan-pass">{pass.name}</h2>
          <p className="price">
            {formatUsd(pass.price_cents)} <small>once</small>
          </p>
          <p className="muted">No subscription. Back to Free after {pass.days} days.</p>
          <ul>
            <li>{runs.pro} AI store build-outs a day</li>
            <li>Buy again any time to add {pass.days} more days</li>
          </ul>
          <Checkout plan={pass} viewer={viewer} />
        </section>
      </div>

      <section aria-labelledby="compare">
        <h2 id="compare">Compare</h2>
        <table>
          <thead>
            <tr>
              <td />
              <th scope="col">Free</th>
              <th scope="col">{monthly.name}</th>
              <th scope="col">{pass.name}</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <th scope="row">Price</th>
              <td>$0</td>
              <td>{formatUsd(monthly.price_cents)} a month</td>
              <td>{formatUsd(pass.price_cents)} per {pass.days} days</td>
            </tr>
            <tr>
              <th scope="row">Store build-outs a day</th>
              <td>{runs.free}</td>
              <td>{runs.pro}</td>
              <td>{runs.pro}</td>
            </tr>
            <tr>
              <th scope="row">Renews automatically</th>
              <td>-</td>
              <td>Yes, until you cancel</td>
              <td>No</td>
            </tr>
            <tr>
              <th scope="row">Pay with</th>
              <td>-</td>
              <td>{methods(monthly) || "-"}</td>
              <td>{methods(pass) || "-"}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <section aria-labelledby="faq">
        <h2 id="faq">Questions</h2>
        <details>
          <summary>How do I cancel the monthly plan?</summary>
          <p>
            On your dashboard, under Plan, choose Cancel subscription. There are no extra steps and
            no fee. You keep Pro until the end of the month you already paid for.
          </p>
        </details>
        <details>
          <summary>I still have pass time. What happens if I subscribe?</summary>
          <p>
            If more than {pricing.deferred_start_min_days} days of your pass are left, the first
            monthly charge waits until the pass ends. The checkout page shows the exact date.
          </p>
        </details>
        <details>
          <summary>Which payment methods can I use?</summary>
          <p>
            The buttons on each plan show what this store accepts. Cards (Visa, Mastercard and
            others) go through Stripe; PayPal opens PayPal. USDC appears where it is enabled.
          </p>
        </details>
      </section>
    </>
  );
}
