# Redis cache (optional, Maalik ~3 min)
Code-ready: set on Render and the shared cache activates; unset = in-memory.
1. https://upstash.com → sign in with GitHub → Create Redis database (free, region near Singapore/Mumbai).
2. Copy **REST URL** and **REST Token** from the database page.
3. Render → quadagent-api → Environment → add
   `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN` → Save (redeploys).
Verify: `/features` shows `"redis_cache": true`, `/metrics` shows hit rate.
