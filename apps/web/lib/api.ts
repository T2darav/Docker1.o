// Types mirror the API's response models (apps/api/app/**/schemas.py, billing/router.py).
export type Account = {
  id: string;
  email: string;
  display_name: string;
  plan: "free" | "pro";
  pro_until: string | null;
  created_at: string;
};

export type StoreBuildout = {
  store_name: string;
  tagline: string;
  target_customer: string;
  products: { name: string; description: string; price_usd: number }[];
  storefront_sections: string[];
  launch_checklist: string[];
};

export type AgentRun = {
  id: string;
  kind: string;
  status: "queued" | "running" | "succeeded" | "failed";
  brief: string;
  output: StoreBuildout | null;
  error: string | null;
  created_at: string;
  finished_at: string | null;
};

export type PlanId = "monthly" | "pass";
export type PaymentMethod = { provider: string; label: string };
export type PlanOption = {
  id: PlanId;
  name: string;
  price_cents: number;
  recurring: boolean;
  days: number;
  payment_methods: PaymentMethod[];
};
export type Pricing = {
  currency: string;
  agent_runs_per_day: { free: number; pro: number };
  plans: PlanOption[];
  deferred_start_min_days: number;
};
export type Subscription = { provider: string; renews: boolean } | null;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

// FastAPI returns {detail: string} for handled errors and {detail: [{msg}]} for 422s.
export function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && typeof detail[0]?.msg === "string") return detail[0].msg;
  return status >= 500 ? "Something went wrong. Please try again." : `Request failed (${status}).`;
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "same-origin",
  });
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, errorMessage(response.status, data));
  return data as T;
}

export const api = {
  createAccount: (input: { email: string; password: string; display_name: string }) =>
    request<Account>("POST", "/accounts", input),
  signIn: (input: { email: string; password: string }) => request<null>("POST", "/sessions", input),
  signOut: () => request<null>("DELETE", "/sessions/current"),
  me: () => request<Account>("GET", "/accounts/me"),

  startRun: (brief: string) => request<AgentRun>("POST", "/agent-runs", { brief }),
  runs: () => request<AgentRun[]>("GET", "/agent-runs"),

  pricing: () => request<Pricing>("GET", "/billing/pricing"),
  checkout: (plan: PlanId, provider: string) =>
    request<{ redirect_url: string }>("POST", "/billing/checkout", { plan, provider }),
  subscription: () => request<Subscription>("GET", "/billing/subscription"),
  cancelSubscription: () => request<null>("POST", "/billing/subscription/cancel"),
};
