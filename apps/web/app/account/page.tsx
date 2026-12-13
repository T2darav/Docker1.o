"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";

import { NewRunForm } from "@/components/NewRunForm";
import { PlanPanel } from "@/components/PlanPanel";
import { RunList } from "@/components/RunList";
import { type Account, type AgentRun, api, ApiError, type Subscription } from "@/lib/api";

const POLL_MS = 2000;

const fetchDashboard = () => Promise.all([api.me(), api.subscription(), api.runs()]);

function Dashboard() {
  const router = useRouter();
  const params = useSearchParams();
  const welcome = params.has("welcome");
  const checkout = params.get("checkout"); // set by the payment provider's return URL
  const [account, setAccount] = useState<Account | null>(null);
  const [subscription, setSubscription] = useState<Subscription>(null);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [error, setError] = useState<string | null>(null);

  const show = useCallback(([me, sub, list]: Awaited<ReturnType<typeof fetchDashboard>>) => {
    setAccount(me);
    setSubscription(sub);
    setRuns(list);
  }, []);
  const fail = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) router.replace("/login");
      else setError(e instanceof Error ? e.message : "Something went wrong.");
    },
    [router],
  );
  const load = useCallback(() => fetchDashboard().then(show, fail), [show, fail]);

  useEffect(() => {
    fetchDashboard().then(show, fail);
  }, [show, fail]);

  // Refresh while the agent works, and while a just-paid upgrade waits for its webhook.
  const working = runs.some((r) => r.status === "queued" || r.status === "running");
  const awaitingPayment = checkout === "success" && account?.plan === "free";
  useEffect(() => {
    if (!working && !awaitingPayment) return;
    const timer = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(timer);
  }, [working, awaitingPayment, load]);

  async function signOut() {
    await api.signOut();
    router.replace("/login");
  }

  if (error) return <p role="alert" className="error">{error}</p>;
  if (!account) return <p>Loading…</p>;
  return (
    <>
      <h1>{welcome ? `Welcome, ${account.display_name}!` : account.display_name}</h1>
      {welcome && <p role="status">Your account was created.</p>}
      {checkout === "success" && (
        <p role="status" className="notice">
          {awaitingPayment
            ? "Payment received. Pro turns on as soon as the provider confirms it (USDC can take a few minutes)."
            : "You're on Pro. Thanks for upgrading!"}
        </p>
      )}
      {checkout === "cancelled" && (
        <p role="status" className="notice">
          Checkout cancelled. You weren&apos;t charged.
        </p>
      )}

      <section aria-labelledby="new-run">
        <h2 id="new-run">New store build-out</h2>
        <NewRunForm onStarted={(run) => setRuns((current) => [run, ...current])} />
      </section>

      <section aria-labelledby="runs">
        <h2 id="runs">Your build-outs</h2>
        <RunList runs={runs} />
      </section>

      <section aria-labelledby="plan">
        <h2 id="plan">Plan</h2>
        <PlanPanel account={account} subscription={subscription} onChanged={() => void load()} />
      </section>

      <section aria-labelledby="account">
        <h2 id="account">Account</h2>
        <p>Signed in as {account.email}</p>
        <button type="button" className="secondary" onClick={signOut}>
          Sign out
        </button>
      </section>
    </>
  );
}

export default function AccountPage() {
  return (
    <Suspense>
      <Dashboard />
    </Suspense>
  );
}
