"use client";

import Link from "next/link";
import { useState } from "react";

import { type Account, api, type Subscription } from "@/lib/api";
import { formatDate } from "@/lib/pricing";

type Props = {
  account: Account;
  subscription: Subscription;
  onChanged: () => void;
};

export function PlanPanel({ account, subscription, onChanged }: Props) {
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const until = account.pro_until ? formatDate(account.pro_until) : null;

  async function cancel() {
    setError(null);
    try {
      await api.cancelSubscription();
      setConfirming(false);
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    }
  }

  if (subscription?.renews) {
    return (
      <>
        <p>
          <span className="badge pro">Pro monthly</span> Renews automatically. Paid through {until}.
        </p>
        {confirming ? (
          <div className="row">
            <span>Cancel? You keep Pro until {until} and won&apos;t be charged again.</span>
            <button type="button" onClick={cancel}>
              Cancel subscription
            </button>
            <button type="button" className="secondary" onClick={() => setConfirming(false)}>
              Keep subscription
            </button>
          </div>
        ) : (
          <button type="button" className="secondary" onClick={() => setConfirming(true)}>
            Cancel subscription
          </button>
        )}
        <p role="alert" className="error">
          {error}
        </p>
      </>
    );
  }
  if (account.plan === "pro") {
    return (
      <p>
        <span className="badge pro">Pro</span> Active until {until}. Nothing renews automatically.{" "}
        <Link href="/pricing">Add time or subscribe</Link>
      </p>
    );
  }
  return (
    <p>
      <span className="badge">Free plan</span> <Link href="/pricing">Compare plans</Link>
    </p>
  );
}
