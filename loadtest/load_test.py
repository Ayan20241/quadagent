"""Dependency-light load test (httpx) for environments without k6.
Demo mode only. Usage:
  python loadtest/load_test.py --base http://localhost:8000 --users 20 --seconds 30
Reports throughput + latency percentiles from real measured requests."""
import argparse
import asyncio
import statistics
import time

import httpx


async def worker(client, base, deadline, latencies, errors, counter):
    while time.time() < deadline:
        t0 = time.time()
        try:
            r = await client.post(f"{base}/research", json={
                "question": f"Load probe {counter[0]}: UPI market share?",
                "demo": True}, timeout=30)
            counter[0] += 1
            if r.status_code == 200:
                latencies.append((time.time() - t0) * 1000)
            else:
                errors.append(r.status_code)
        except Exception as exc:  # noqa: BLE001
            errors.append(type(exc).__name__)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--seconds", type=int, default=30)
    args = ap.parse_args()
    latencies, errors, counter = [], [], [0]
    deadline = time.time() + args.seconds
    async with httpx.AsyncClient() as client:
        await asyncio.gather(*[
            worker(client, args.base, deadline, latencies, errors, counter)
            for _ in range(args.users)])
    latencies.sort()
    def pct(p):
        return round(latencies[min(len(latencies) - 1, int(p / 100 * len(latencies)))], 1) if latencies else None
    print(f"users={args.users} seconds={args.seconds} ok={len(latencies)} "
          f"errors={len(errors)} {errors[:5]}")
    print(f"throughput={len(latencies)/args.seconds:.1f} req/s "
          f"p50={pct(50)}ms p95={pct(95)}ms p99={pct(99)}ms "
          f"avg={round(statistics.mean(latencies),1) if latencies else None}ms")


if __name__ == "__main__":
    asyncio.run(main())
