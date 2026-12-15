// k6 load test — demo mode only (never burn live quota).
// Usage: k6 run -e BASE=https://quadagent-api.onrender.com loadtest/k6.js
import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  stages: [
    { duration: "30s", target: 10 },
    { duration: "60s", target: 25 },
    { duration: "30s", target: 0 },
  ],
  thresholds: { http_req_failed: ["rate<0.05"] },
};

const BASE = __ENV.BASE || "http://localhost:8000";

export default function () {
  const health = http.get(`${BASE}/health`);
  check(health, { "health 200": (r) => r.status === 200 });
  const res = http.post(
    `${BASE}/research`,
    JSON.stringify({ question: "What is the current market share of UPI in India?", demo: true }),
    { headers: { "Content-Type": "application/json" } }
  );
  check(res, { "research 200": (r) => r.status === 200 });
  sleep(1);
}
