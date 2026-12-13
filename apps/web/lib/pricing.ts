const AVERAGE_MONTH_DAYS = 365.25 / 12;

export function formatUsd(cents: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: cents % 100 === 0 ? 0 : 2,
  }).format(cents / 100);
}

/** How much cheaper one 30-ish-day period of the subscription is than the pass, in %. */
export function savingsPercent(monthlyCents: number, passCents: number): number {
  return Math.max(0, Math.round((1 - monthlyCents / passCents) * 100));
}

/** Price per day, for "about $0.49 a day" framing. Rounds to the cent. */
export function perDay(cents: number, recurring: boolean, days: number): string {
  const perDayCents = Math.round(cents / (recurring ? AVERAGE_MONTH_DAYS : days));
  return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(
    perDayCents / 100,
  );
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
}
