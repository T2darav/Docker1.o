"use client";

import Link from "next/link";
import { type FormEvent, useState } from "react";

import { type AgentRun, api, ApiError } from "@/lib/api";
import { BRIEF_MAX_LENGTH, BRIEF_MIN_LENGTH } from "@/lib/validation";

export function NewRunForm({ onStarted }: { onStarted: (run: AgentRun) => void }) {
  const [error, setError] = useState<{ message: string; upgrade: boolean } | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const brief = String(new FormData(form).get("brief")).trim();
    if (brief.length < BRIEF_MIN_LENGTH) {
      setError({ message: `Describe your store in at least ${BRIEF_MIN_LENGTH} characters.`, upgrade: false });
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      onStarted(await api.startRun(brief));
      form.reset();
    } catch (e) {
      setError({
        message: e instanceof Error ? e.message : "Something went wrong.",
        upgrade: e instanceof ApiError && e.status === 429,
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={onSubmit} noValidate>
      <label>
        What do you want to sell?
        <span id="brief-hint" className="hint">
          Who it is for, what you make, price range. The agent plans products, storefront and a
          launch checklist.
        </span>
        <textarea
          name="brief"
          rows={4}
          maxLength={BRIEF_MAX_LENGTH}
          aria-describedby="brief-hint"
          aria-invalid={error && !error.upgrade ? true : undefined}
        />
      </label>
      <p role="alert" className="error">
        {error?.message} {error?.upgrade && <Link href="/pricing">See Pro plans</Link>}
      </p>
      <button type="submit" disabled={submitting}>
        {submitting ? "Starting…" : "Build my store plan"}
      </button>
    </form>
  );
}
