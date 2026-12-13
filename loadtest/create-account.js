// k6 load test for the Create Account journey + the authenticated read path.
//
//   k6 run loadtest/create-account.js                          # load profile vs localhost
//   PROFILE=smoke BASE_URL=https://staging.example.com k6 run loadtest/create-account.js
//
// Each virtual user (VU) is one concurrently active person: signs up once, then
// makes one request every THINK_SECONDS (default 10s, the guide's assumption).
// So requests/sec ~= VUs / THINK_SECONDS. 200 VUs ~= 20 rps; 5,000 VUs ~= 500 rps.
//
// The target must have AUTH_RATE_LIMIT_PER_MINUTE=0 (or high): all VUs share one
// source IP, so the per-IP limiter would otherwise turn signups into 429s.
import http from "k6/http";
import { check, sleep } from "k6";
import exec from "k6/execution";

const BASE_URL = __ENV.BASE_URL || "http://localhost:3000";
const THINK_SECONDS = Number(__ENV.THINK_SECONDS || 10);
const VUS = Number(__ENV.VUS || 200);

const profiles = {
  smoke: [{ duration: "30s", target: 2 }],
  load: [
    { duration: "2m", target: VUS },
    { duration: "10m", target: VUS },
    { duration: "1m", target: 0 },
  ],
  // Sudden 3x burst, then back: checks recovery and autoscaling reaction.
  spike: [
    { duration: "1m", target: VUS },
    { duration: "30s", target: VUS * 3 },
    { duration: "3m", target: VUS * 3 },
    { duration: "30s", target: VUS },
    { duration: "3m", target: VUS },
  ],
};

export const options = {
  noCookiesReset: true, // keep each VU signed in across iterations
  scenarios: {
    users: { executor: "ramping-vus", stages: profiles[__ENV.PROFILE || "load"] },
  },
  // Acceptance criteria from docs/go-live-checklist.md. k6 exits non-zero if any fail.
  thresholds: {
    http_req_failed: ["rate<0.01"],
    "http_req_duration{endpoint:signup}": ["p(95)<500"],
    "http_req_duration{endpoint:me}": ["p(95)<500"],
    checks: ["rate>0.99"],
  },
};

const json = { headers: { "Content-Type": "application/json" } };

export default function () {
  if (exec.vu.iterationInScenario === 0) {
    const email = `load-${exec.vu.idInTest}-${Date.now()}@example.com`;
    const res = http.post(
      `${BASE_URL}/api/v1/accounts`,
      JSON.stringify({ email, password: "load-test-password", display_name: "Load Test" }),
      { ...json, tags: { endpoint: "signup" } },
    );
    check(res, { "signup 201": (r) => r.status === 201 });
  } else {
    // The VU's cookie jar holds its session cookie from signup.
    const res = http.get(`${BASE_URL}/api/v1/accounts/me`, { tags: { endpoint: "me" } });
    check(res, { "me 200": (r) => r.status === 200 });
  }
  sleep(THINK_SECONDS * (0.5 + Math.random()));
}
