# Supabase setup — shareable links, cloud history, watch topics

Zero cost (Supabase free tier). ~10 minutes, one time. Until this is
done, those features stay hidden in the UI and everything else works.

## 1. Create the project
1. Go to https://supabase.com → **Start your project** → sign in with GitHub.
2. **New project** → name: `quadagent` → set a database password
   (save it somewhere safe) → region: **Mumbai (ap-south-1)** → **Create**.
3. Wait ~2 minutes for provisioning.

## 2. Create the tables
Left sidebar → **SQL Editor** → **New query** → paste exactly this → **Run**:

```sql
create table if not exists reports (
  id text primary key,
  question text not null,
  payload jsonb not null,
  created_at timestamptz default now()
);

create table if not exists watch_topics (
  id text primary key,
  question text not null,
  last_result jsonb,
  last_checked timestamptz,
  created_at timestamptz default now()
);

-- Row Level Security ON, no public policies: only the secret key
-- (held server-side on Render) can read/write. Browsers never see it.
alter table reports enable row level security;
alter table watch_topics enable row level security;

-- REQUIRED on new Supabase projects: the secret key acts as the
-- service_role, which needs explicit table privileges (without these
-- grants every request fails 403 / 42501 "permission denied").
grant select, insert, update, delete on public.reports to service_role;
grant select, insert, update, delete on public.watch_topics to service_role;
```

> Already created the tables without the grants? Just run the two
> `grant ...` lines above in the SQL Editor — no redeploy needed.

## 3. Copy the two values
Left sidebar → **Settings → API**:
- **Project URL** → looks like `https://abcdefgh.supabase.co`
- **Secret key** (`sb_secret_…`, under "Secret keys" in the new
  dashboard; older projects show a **service_role** JWT under
  "Project API keys" — either works, the backend detects the format).
  ⚠️ This key is powerful. It goes ONLY into Render env vars — never
  into GitHub, chat, or the frontend.

## 4. Add env vars on Render
Render dashboard → **quadagent-api** → **Environment** → add:
- `SUPABASE_URL` = the Project URL
- `SUPABASE_KEY` = the **secret** key (`sb_secret_…`) — never the publishable key, never commit it

**Save Changes** → wait for redeploy **Live**.

## 5. Verify
Open https://quadagent-api.onrender.com/health — it should now show
`"persistence": true`. The app will show a **Share** button on reports
and watch-topic controls automatically.

## Watch-topic scheduling (optional, free)
`POST /watch/{id}/check` re-runs a watched question and reports claim
changes. Trigger it weekly from any free scheduler, e.g.
https://cron-job.org (free) pointing at that URL.
